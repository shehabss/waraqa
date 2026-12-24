"""Render helper process. Works only on immutable source files, never edits."""
import math
import time
from array import array
from collections import OrderedDict

HEAVY_MS = 120          # a page that takes longer than this to interpret is "heavy"
MAX_BASE_PX = 5_000_000


class Sources:
    def __init__(self, fitz):
        self.fitz = fitz
        self.docs = OrderedDict()
        self.dls = OrderedDict()

    def doc(self, src, layers=()):
        key = (src, layers)
        d = self.docs.get(key)
        if d is None:
            d = self.fitz.open(src)
            if layers:
                for n in layers:
                    d.set_layer_ui_config(n, 2)
            self.docs[key] = d
            while len(self.docs) > 8:
                old, od = self.docs.popitem(last=False)
                for k in [k for k in self.dls if k[0] == old[0] and k[3] == old[1]]:
                    del self.dls[k]
                od.close()
        else:
            self.docs.move_to_end(key)
        return d

    def dl(self, src, idx, skip, layers):
        key = (src, idx, skip, layers)
        e = self.dls.get(key)
        if e is None:
            t = time.perf_counter()
            dl = build_dl(self.fitz, self.doc(src, layers), idx, skip)
            e = (dl, (time.perf_counter() - t) * 1000)
            self.dls[key] = e
            while len(self.dls) > 8:
                self.dls.popitem(last=False)
        else:
            self.dls.move_to_end(key)
        return e

    def forget(self, prefix):
        for k in [k for k in self.dls if k[0].startswith(prefix)]:
            del self.dls[k]
        for k in [k for k in self.docs if k[0].startswith(prefix)]:
            self.docs.pop(k).close()


def build_dl(fitz, doc, idx, skip):
    page = doc[idx]
    if not skip:
        return page.get_displaylist()
    m = fitz.mupdf
    skip = set(skip)
    dl = m.FzDisplayList(m.fz_bound_page(page.this))
    dev = m.fz_new_list_device(dl)
    ctm = m.FzMatrix()
    ck = m.FzCookie()
    m.fz_run_page_contents(page.this, dev, ctm, ck)
    pp = m.pdf_page_from_fz_page(page.this)
    a = m.pdf_first_annot(pp)
    while a.m_internal:
        if m.pdf_to_num(m.pdf_annot_obj(a)) not in skip:
            m.pdf_run_annot(a, dev, ctm, ck)
        a = m.pdf_next_annot(a)
    m.fz_run_page_widgets(page.this, dev, ctm, ck)
    m.fz_close_device(dev)
    return fitz.DisplayList(dl)


MIRROR = dict(zip("()[]{}<>«»", ")(][}{><»«"))      # drawn flipped inside Arabic


def _kind(c):
    o = ord(c)
    if 0x590 <= o <= 0x8FF and not 0x660 <= o <= 0x669 and not 0x6F0 <= o <= 0x6F9 or 0xFB1D <= o <= 0xFEFC:
        return "R"
    return "L" if c.isalnum() else "N"


def reading_order(chars, boxes, s, e, dx, dy):
    """Arabic lines: work out the real letter order from where the letters sit on the page.
    Programs store it in all sorts of ways, the position is the only thing they agree on."""
    kinds = [_kind(c) for c in chars[s:e]]
    r = kinds.count("R")
    if not r:
        return
    base = "R" if r >= kinds.count("L") * .5 else "L"
    pos = []
    for k in range(s, e):
        j = k * 4
        pos.append((boxes[j] + boxes[j + 2]) / 2 * dx + (boxes[j + 1] + boxes[j + 3]) / 2 * dy)
    vis = sorted(range(e - s), key=pos.__getitem__)            # left to right as seen
    kv = [kinds[i] for i in vis]
    i = 0
    while i < len(kv):                                         # spaces and signs join their neighbours
        if kv[i] == "N":
            j = i
            while j < len(kv) and kv[j] == "N":
                j += 1
            a, b = kv[i - 1] if i else base, kv[j] if j < len(kv) else base
            for n in range(i, j):
                kv[n] = a if a == b else base
            i = j
        else:
            i += 1
    runs = []
    for v, k in zip(vis, kv):
        if runs and runs[-1][0] == k:
            runs[-1][1].append(v)
        else:
            runs.append((k, [v]))
    out = []
    for k, run in reversed(runs) if base == "R" else runs:
        if k == "R":
            # equal positions (vowel marks, split ligatures): follow the direction the run was stored in
            back = -1 if pos[max(run)] > pos[min(run)] else 1
            out += sorted(run, key=lambda i: (-round(pos[i], 2), back * i))
        else:
            out += run
    flip = {i for i, k in zip(vis, kv) if k == "R" and chars[s + i] in MIRROR}
    if flip or out != list(range(e - s)):
        cs = [MIRROR[chars[s + i]] if i in flip else chars[s + i] for i in out]
        bs = [tuple(boxes[(s + i) * 4:(s + i) * 4 + 4]) for i in out]
        chars[s:e] = cs
        for n, b in enumerate(bs):
            for q in range(4):
                boxes[(s + n) * 4 + q] = b[q]


def page_text(fitz, doc, idx):
    """Characters + boxes in on-screen (rotated) space, plus lines for editing."""
    from .textutil import clean
    page = doc[idx]
    rot = page.rotation_matrix
    rotated = page.rotation != 0
    links = []
    try:
        for ln in page.get_links():
            r = ln["from"] * rot
            if ln.get("uri"):
                links.append((tuple(r), "uri", ln["uri"]))
            elif ln.get("page", -1) is not None and ln.get("page", -1) >= 0:
                links.append((tuple(r), "page", ln["page"]))
    except Exception:
        pass
    flags = fitz.TEXT_PRESERVE_WHITESPACE | fitz.TEXT_PRESERVE_LIGATURES | fitz.TEXT_MEDIABOX_CLIP
    raw = page.get_text("rawdict", flags=flags)
    chars, boxes, lines = [], array("f"), []
    Rect = fitz.Rect
    for b in raw["blocks"]:
        prev = None
        for l in b.get("lines", ()):
            start = len(chars)
            best = None
            for s in l["spans"]:
                n = 0
                for c in s["chars"]:
                    chars.append(c["c"])
                    x0, y0, x1, y1 = c["bbox"]
                    if rotated:
                        x0, y0, x1, y1 = Rect(x0, y0, x1, y1) * rot
                    boxes.extend((x0, y0, x1, y1))
                    if not c["c"].isspace():
                        n += 1
                if s["chars"] and (best is None or n > best[0]):
                    best = (n, s)
            if best is None:
                continue
            s = best[1]
            first = next((q for q in l["spans"] if q["chars"]), s)
            bb = tuple(l["bbox"])
            info = {"s": start, "e": len(chars), "bbox": tuple(Rect(bb) * rot), "raw": bb,
                    "origin": tuple(first["chars"][0]["origin"]), "dir": tuple(l["dir"]),
                    "font": s["font"], "size": s["size"], "color": s["color"], "flags": s["flags"]}
            # Glue pieces that sit on the same baseline right next to each other
            if prev is not None:
                dx, dy = info["dir"]
                ox = info["origin"][0] - prev["origin"][0]
                oy = info["origin"][1] - prev["origin"][1]
                off = abs(-dy * ox + dx * oy)
                same = abs(dx - prev["dir"][0]) < .01 and abs(dy - prev["dir"][1]) < .01
                A, B = prev["raw"], bb
                gap = max(B[0] - A[2], A[0] - B[2]) if abs(dx) > .7 else max(B[1] - A[3], A[1] - B[3])
                if same and off < .15 * s["size"] and gap < .6 * s["size"]:
                    prev["e"] = len(chars)
                    prev["raw"] = tuple(Rect(A) | Rect(B))
                    prev["bbox"] = tuple(Rect(prev["bbox"]) | Rect(info["bbox"]))
                    if (info["origin"][0] - prev["origin"][0]) * dx + (info["origin"][1] - prev["origin"][1]) * dy < 0:
                        prev["origin"] = info["origin"]
                    continue
            lines.append(info)
            prev = info
    for ln in lines:
        d = fitz.Point(ln["dir"]) * rot - fitz.Point(0, 0) * rot
        reading_order(chars, boxes, ln["s"], ln["e"], d.x, d.y)
        ln["text"] = clean("".join(chars[ln["s"]:ln["e"]])).rstrip()
    lines = [l for l in lines if l["text"].strip()]
    return chars, boxes, lines, links


def find_in(chars, boxes, needle):
    """Return hits; each hit is a list of rects."""
    from .textutil import fold
    hay, where = [], []
    last_space = True
    for i, c in enumerate(chars):
        for f in fold(c):
            sp = f.isspace()
            if sp and last_space:
                continue
            last_space = sp
            hay.append(" " if sp else f)
            where.append(i)
    hay = "".join(hay)
    hits, pos = [], 0
    while len(hits) < 2000:
        pos = hay.find(needle, pos)
        if pos < 0:
            break
        rects = []
        for i in sorted(set(where[pos:pos + len(needle)])):
            b = boxes[i * 4:i * 4 + 4]
            if rects:
                r = rects[-1]
                if abs(b[1] - r[1]) < 3 and abs(b[3] - r[3]) < 3:
                    rects[-1] = [min(r[0], b[0]), min(r[1], b[1]), max(r[2], b[2]), max(r[3], b[3])]
                    continue
            rects.append(list(b))
        hits.append(rects)
        pos += len(needle)
    return hits


def main(conn):
    import warnings
    warnings.simplefilter("ignore")
    import pymupdf as fitz
    fitz.TOOLS.mupdf_display_errors(False)
    fitz.TOOLS.mupdf_display_warnings(False)
    fitz.TOOLS.store_shrink(100)
    fitz.TOOLS.set_graphics_min_line_width(1)            # CAD hairlines: at least one pixel, or they fade to nothing
    src = Sources(fitz)
    texts = OrderedDict()

    def text(m):
        key = (m["src"], m["idx"])
        t = texts.get(key)
        if t is None:
            t = texts[key] = page_text(fitz, src.doc(m["src"]), m["idx"])
            while len(texts) > 40:
                texts.popitem(last=False)
        return t

    while True:
        try:
            m = conn.recv()
        except (EOFError, OSError):
            return
        out = {"id": m.get("id"), "k": m["k"]}
        payload = None
        try:
            k = m["k"]
            if k == "render":
                dl, ms = src.dl(m["src"], m["idx"], m.get("skip", ()), m.get("layers", ()))
                scale = m["scale"]
                heavy = ms > HEAVY_MS
                clip = m.get("clip")
                aa = 8
                if clip is None and m.get("auto"):
                    if heavy:
                        aa = 4                       # as quick as no smoothing at all, and lines stay whole
                    r = dl.rect
                    px = r.width * r.height * scale * scale
                    cap = 2_500_000 if heavy else MAX_BASE_PX
                    if px > cap:
                        scale *= (cap / px) ** .5
                fitz.TOOLS.set_aa_level(aa)
                ox = oy = 0
                if clip:                                 # count from the corner of the piece: far from zero MuPDF gets slow, and past a million pixels it drops lines
                    ox, oy = math.floor(clip[0]), math.floor(clip[1])
                    pm = dl.get_pixmap(matrix=fitz.Matrix(scale, 0, 0, scale, -ox, -oy), alpha=False, clip=fitz.Rect(*[v / scale for v in clip]))
                else:
                    pm = dl.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
                if m.get("dark"):                        # night: light and dark change places, colours stay themselves
                    fitz.mupdf.fz_invert_pixmap_luminance(pm.this)
                out.update(w=pm.width, h=pm.height, x=pm.x + ox, y=pm.y + oy, stride=pm.stride,
                           scale=scale, heavy=heavy, ms=ms, aa=aa)
                payload = pm.samples_mv
            elif k == "text":
                chars, boxes, lines, links = text(m)
                out.update(chars=chars, boxes=boxes, lines=lines, links=links)
            elif k == "find":
                chars, boxes, _, _ = text(m)
                out["hits"] = find_in(chars, boxes, m["needle"])
            elif k == "forget":
                src.forget(m["prefix"])
                for t in [t for t in texts if t[0].startswith(m["prefix"])]:
                    del texts[t]
        except Exception as e:
            out["err"] = f"{type(e).__name__}: {e}"
            payload = None
        out["bin"] = payload is not None
        try:
            conn.send(out)
            if payload is not None:
                conn.send_bytes(payload)
        except (OSError, BrokenPipeError):
            return
