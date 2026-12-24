"""Reads the words in scanned pages with the reader that is part of Windows (Reader.exe talks to it) and writes them as
invisible text over the picture, so the page can be searched and copied. Nothing leaves the computer."""
import base64
import math
import os
import re
import statistics
import struct
import subprocess
import sys
import threading
import zlib

from .textutil import clean, is_rtl

NAME = "WaraqaRead"
PATIENCE = 20                  # seconds for one picture
TOP = 9990                     # the biggest side of a picture the reader takes, in pixels
# a font with one empty letter, half as wide as it is high; which letter it stands for is in the ToUnicode table
BLANK = "eNqVUbtKA0EUPXdnjTEERYig3SIRLHyAhVoIFkZLhVik1CFZk2LXPEwgVmonaJEP8QNSWFj6B5aKWPgBsY5nJhMlwcaz3Dv3nLl79+wMBEAK11AIjo7XN3Kvex1AlqmeFmNdQxoH5PfkK+Xo8gwW8mhSJdSl7Fz6jfUDY7NCQS3KGusPRrYSN9vSs/23TH5ULWr3ftfwWLdr8PhAkuTBuY7D5P7WAvkT+U2tetGkL8LLmXkwXhndl7vVk5mdLyj1aXbfrwa2hquDMpMHnyMJ+tsser/KCGQ428HDOJT0pIMJ+Pgndgk3wnpQAZ7HWoIfZ571DWSYxa4+5q1uHfX7NkbdJ3DoFOFNDv/CwySZuI6UnSv+FJUMZl3tYRpLrk4YvaAbuq7zvNd8WG5FuoECNBqMOiOPkLlk1zJaiOzen6c1frr4BjlMQJk="
FLIP = str.maketrans("()[]{}<>«»", ")(][}{><»«")


def tool():
    if getattr(sys, "frozen", False):
        return os.path.join(os.path.dirname(sys.executable), "Reader.exe")
    return os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "build", "Reader.exe")


def _run(*args, **kw):
    return subprocess.Popen([tool(), *args], stdin=subprocess.PIPE, stdout=subprocess.PIPE, creationflags=subprocess.CREATE_NO_WINDOW, **kw)


def languages():
    """['ar-SA', 'en-US'] or whatever this Windows can read."""
    p = _run("list")
    try:
        out = p.communicate(timeout=20)[0].decode("utf-8", "replace").split()
    except subprocess.TimeoutExpired:
        p.kill()
        raise
    return out[1:]


def choose(have, want="both"):
    """The languages to read with: at most one Arabic and one other."""
    ar = next((t for t in have if t.lower().startswith("ar")), None)
    en = next((t for t in have if t.lower() == "en-us"), None) or next((t for t in have if t.lower().startswith("en")), None)
    en = en or next((t for t in have if t != ar), None)
    use = [t for t, w in ((ar, "ar"), (en, "en")) if t and want in ("both", w)]
    return use or [t for t in (ar, en) if t][:1]


class Lost(Exception):
    """The reader did not come back from a picture (a sheet covered in scribble, say)."""


class Reader:
    def __init__(self):
        self.p = _run()

    def close(self):
        for f in (self.p.stdin, self.p.stdout):
            try:
                f.close()
            except OSError:
                pass
        try:
            self.p.wait(3)
        except subprocess.TimeoutExpired:
            self.p.kill()

    def read(self, w, h, gray, lang):
        """Returns (slope of the lines in radians, [[(x, y, w, h, text), ...] per line]) in pixels."""
        watch = threading.Timer(PATIENCE, self.p.kill)        # a picture the reader gets lost in must not hold up the file
        watch.start()
        try:
            return self._read(w, h, gray, lang)
        except (OSError, EOFError):
            self.close()
            self.p = _run()
            raise Lost from None
        finally:
            watch.cancel()

    def _read(self, w, h, gray, lang):
        t = lang.encode()
        self.p.stdin.write(struct.pack("<iii", w, h, len(t)) + t)
        self.p.stdin.write(gray)
        self.p.stdin.flush()
        turn, lines, last = 0.0, [], None
        while True:
            s = self.p.stdout.readline()
            if not s:
                raise EOFError
            s = s.decode("utf-8", "replace").rstrip("\n")
            if s == ".":
                return turn, lines
            if s[:1] == "!":
                raise RuntimeError(s[2:])
            f = s.split("\t")
            if f[0] == "a":
                turn = math.radians(float(f[1]))
                continue
            if f[0] != last:
                lines.append([])
                last = f[0]
            lines[-1].append((*map(float, f[1:5]), clean(f[5]).strip()))


def _solid(line):
    """Dots and strokes that are no words are left out, unless they stand between words."""
    n = sum(any(c.isalnum() for c in w[4]) for w in line)
    return [w for w in line if w[4] and (n > 1 or any(c.isalnum() for c in w[4]))] if n else []


def _hit(a, b):
    """How much of a is covered by b."""
    x, y = min(a[0] + a[2], b[0] + b[2]) - max(a[0], b[0]), min(a[1] + a[3], b[1] + b[3]) - max(a[1], b[1])
    return x * y / (a[2] * a[3] or 1) if x > 0 and y > 0 else 0


def join(ar, en):
    """Arabic words from the Arabic reading, all others from the other one (which knows Latin letters better)."""
    lines = [list(l) for l in ar]
    arabic = [w for l in lines for w in l if is_rtl(w[4])]
    if not arabic:
        return en if sum(len(w[4]) for l in en for w in l) >= .6 * sum(len(w[4]) for l in ar for w in l) else ar
    left = []
    for l in en:
        keep = [w for w in l if not is_rtl(w[4]) and not any(_hit(w, a) > .25 or _hit(a, w) > .5 for a in arabic)]
        if keep:
            left.append(keep)
    out = []
    for l in lines:
        row = []
        for w in l:
            if is_rtl(w[4]) or not any(_hit(w, e) > .4 or _hit(e, w) > .5 for k in left for e in k):
                row.append(w)
        out.append(row)
    for k in left:
        for e in k:                                       # back into the line it was found in
            mid = e[1] + e[3] / 2
            best = max(range(len(lines)), key=lambda i: max((_hit(e, w) + _hit(w, e) for w in lines[i]), default=0), default=None)
            if best is not None and max((_hit(e, w) for w in lines[best]), default=0) > .2 and any(w[1] <= mid <= w[1] + w[3] for w in lines[best]):
                out[best].append(e)
            else:
                e_line = next((o for o in out if o and o[0][5:] == ("new", id(k))), None)
                if e_line is None:
                    out.append([(*e, "new", id(k))])
                else:
                    e_line.append((*e, "new", id(k)))
    return [sorted((w[:5] for w in l), key=lambda w: w[0]) for l in out if l]


def glue(line):
    """Numbers the reader cut in two ("1 ,250.75") become one word again; a sheet number such as A-IOI is A-101."""
    out = []
    for w in line:
        p = out[-1] if out else None
        if p and 0 <= w[0] - p[0] - p[2] < .4 * max(w[3], p[3]) and re.fullmatch(r"[\d.,:/]*\d", p[4]) and re.fullmatch(r"[.,:/]\d[\d.,:/]*", w[4]):
            y, b = min(p[1], w[1]), max(p[1] + p[3], w[1] + w[3])
            out[-1] = (p[0], y, w[0] + w[2] - p[0], b - y, p[4] + w[4])
        else:
            out.append(w)

    def fix(t):
        if re.fullmatch(r"[A-Z]{1,4}-[IOl\d]{2,}", t):
            return re.sub(r"(?<=-).*", lambda m: m[0].translate(str.maketrans("IlO", "110")), t)
        while re.search(r"\d[Oo](?![a-z])", t):            # 25Ox6OO
            t = re.sub(r"(?<=\d)[Oo](?![a-z])", "0", t)
        return t
    return [(*w[:4], fix(w[4])) for w in out]


def visual(t):
    """Letters from left to right, the way they stand on paper."""
    if not is_rtl(t):
        return t
    out, run = [], ""
    for c in reversed(t):
        if c.isascii() and c.isalnum() or run and c in ".,:/-" or "\u0660" <= c <= "\u0669":
            run = c + run
            continue
        out.append(run)
        run = ""
        out.append(c.translate(FLIP))
    return "".join(out) + run


USUAL = set("the of and to in for on is by with from this date no page project drawing drawn scale title sheet rev floor plan section elevation detail total name number "
            "note notes level area north ref contract company order all are be not as or at an it "
            "من في على إلى الى عن تم أو او مع هذا هذه رقم تاريخ بتاريخ شركة مشروع".split())
PLAIN = re.compile(r"[A-Z]?[a-z]+|[A-Z]+|[\u0621-\u064a]{2,}|\d+([.,:/-]\d+)*")


def score(lines):
    """How much of it looks like real words: letters in plain words, and a lot more for words that are in every document."""
    n = 0
    for l in lines:
        for w in l:
            t = w[4].strip(".,:;()،-")
            if PLAIN.fullmatch(t):
                n += (len(t) if len(t) > 2 else 0) + (12 if t.lower() in USUAL or len(t) > 4 and t.startswith("ال") else 0)
    return n


def write(lines, turn, to_pdf):
    """PDF drawing commands for the words of one page. to_pdf(x, y) -> point in the page's own space."""
    out = []
    dx, dy = math.cos(turn), math.sin(turn)
    for l in lines:
        l = sorted(l, key=lambda w: w[0] * dx + w[1] * dy)
        hs = [w[3] for w in l]
        size = min(max(hs), 1.5 * statistics.median(hs))
        mids = [(w[0] + w[2] / 2, w[1] + w[3] / 2) for w in l]
        lean = dy / dx if abs(dx) > .1 else 0
        base = statistics.median(y - lean * x for x, y in mids)
        for k, (x, y, w, h, t) in enumerate(l):
            t = visual(t)
            cy = lean * mids[k][0] + base
            if abs(cy - mids[k][1]) > size:
                cy = mids[k][1]
            start = (mids[k][0] - w / 2 * dx - .3 * size * dy, cy - w / 2 * dy + .3 * size * dx)     # .3 below the middle
            o, u, v = to_pdf(*start), to_pdf(start[0] + dx, start[1] + dy), to_pdf(start[0] + dy, start[1] - dx)
            m = (u[0] - o[0], u[1] - o[1], v[0] - o[0], v[1] - o[1])
            gap = l[k + 1][0] - x - w if k + 1 < len(l) else 0

            def show(s, wide):
                h16 = s.encode("utf-16-be").hex()
                return f"{wide / (len(h16) / 4 * .5 * size) * 100:.2f} Tz <{h16}> Tj"
            out.append(f"/{NAME} {size:.2f} Tf {m[0]:.5f} {m[1]:.5f} {m[2]:.5f} {m[3]:.5f} {o[0]:.2f} {o[1]:.2f} Tm {show(t, w)}"
                       + (f" {show(' ', gap)}" if gap > 0 else ""))
    return ("BT 3 Tr\n" + "\n".join(out) + "\nET\n").encode() if out else b""


def font(doc):
    """Puts the blank letters into a file. Returns the xref."""
    ttf = zlib.decompress(base64.b64decode(BLANK))

    def stream(data, head=""):
        x = doc.get_new_xref()
        doc.update_object(x, f"<<{head}>>")
        doc.update_stream(x, data, new=True, compress=True)
        return x

    def thing(s):
        x = doc.get_new_xref()
        doc.update_object(x, s)
        return x
    body, zero = stream(ttf, f"/Length1 {len(ttf)}"), stream(bytes(131072))
    uni = stream(b"/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CIDSystemInfo <</Registry (Adobe) /Ordering (UCS) /Supplement 0>> def\n"
                 b"/CMapName /Adobe-Identity-UCS def /CMapType 2 def\n1 begincodespacerange <0000> <FFFF> endcodespacerange\n"
                 + b"".join(b"%d beginbfrange\n" % min(100, 256 - a) + b"".join(b"<%04X> <%04X> <%04X>\n" % (r << 8, r << 8 | 255, r << 8) for r in range(a, min(256, a + 100)))
                            + b"endbfrange\n" for a in range(0, 256, 100))
                 + b"endcmap CMapName currentdict /CMap defineresource pop end end\n")
    about = thing(f"<</Type/FontDescriptor/FontName/{NAME}/Flags 5/FontBBox[0 -200 500 800]/ItalicAngle 0/Ascent 800/Descent -200/CapHeight 800/StemV 80/FontFile2 {body} 0 R>>")
    cid = thing(f"<</Type/Font/Subtype/CIDFontType2/BaseFont/{NAME}/CIDSystemInfo<</Registry(Adobe)/Ordering(Identity)/Supplement 0>>"
                f"/FontDescriptor {about} 0 R/DW 500/CIDToGIDMap {zero} 0 R>>")
    return thing(f"<</Type/Font/Subtype/Type0/BaseFont/{NAME}/Encoding/Identity-H/DescendantFonts[{cid} 0 R]/ToUnicode {uni} 0 R>>")


def put(doc, page, data, xref):
    """Adds the words to a page. Its resources may be its own, shared, or inherited from the page tree."""
    if not page.is_wrapped:
        page.wrap_contents()
    at = page.xref
    kind, val = doc.xref_get_key(at, "Resources")
    up = at
    while kind == "null":
        k, p = doc.xref_get_key(up, "Parent")
        if k != "xref":
            break
        up = int(p.split()[0])
        kind, val = doc.xref_get_key(up, "Resources")
    if up != at and kind != "null":
        doc.xref_set_key(at, "Resources", val)
    key = "Resources"
    if kind == "xref":
        at, key = int(val.split()[0]), ""
    fonts = f"{key}/Font" if key else "Font"
    k, val = doc.xref_get_key(at, fonts)
    if k == "xref":
        at, fonts = int(val.split()[0]), ""
    doc.xref_set_key(at, f"{fonts}/{NAME}" if fonts else NAME, f"{xref} 0 R")
    x = doc.get_new_xref()
    doc.update_object(x, "<<>>")
    doc.update_stream(x, data, new=True)
    all_ = page.get_contents() + [x]
    doc.xref_set_key(page.xref, "Contents", "[" + " ".join(f"{c} 0 R" for c in all_) + "]")


def wipe(im, n):
    """Takes strokes of n pixels and more out of a drawing: the reader takes them for frames and loses the words between them."""
    from PIL import Image, ImageChops

    def shift(a, x, y):
        b = Image.new("L", a.size, 0)
        b.paste(a, (x, y))
        return b
    ink, gone = ImageChops.invert(im), None
    for dx, dy in ((1, 0), (0, 1)):
        a = ink
        for f, way in ((ImageChops.darker, -1), (ImageChops.lighter, 1)):      # what is left of the ink after n steps, then back to full length
            k = 1
            while k < n:
                m = min(k, n - k)
                a = f(a, shift(a, way * m * dx, way * m * dy))
                k += m
        gone = a if gone is None else ImageChops.lighter(gone, a)
    return ImageChops.lighter(im, gone.point(lambda v: 255 if v > 30 else 0))


def spot(x, y, deg, w, h):
    """A point in a picture that was turned before reading, in the picture as it was (w by h)."""
    return {0: (x, y), 90: (w - y, x), 180: (w - x, h - y), 270: (y, h - x)}[deg]


def words(fitz, a, progress):
    """a: file, all (also pages that have text), langs (tags). Returns {"pages": {index: commands}, "words": n, "skipped": pages that had text}"""
    from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
    import queue
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    TURN = {90: Image.Transpose.ROTATE_90, 180: Image.Transpose.ROTATE_180, 270: Image.Transpose.ROTATE_270}
    d = fitz.open(a["file"])
    crew, free = min(4, max(1, (os.cpu_count() or 2) // 2)), queue.SimpleQueue()
    readers = [Reader() for _ in range(crew)]
    for r in readers:
        free.put(r)

    def read(w, h, px, langs):
        r = free.get()
        try:
            got = [r.read(w, h, px, t) for t in langs]
        finally:
            free.put(r)
        got = [(turn, [glue(k) for k in map(_solid, l) if k]) for turn, l in got]
        if len(got) == 2:
            return (got[0] if got[0][1] else got[1])[0], join(got[0][1], got[1][1])
        return got[0]

    def job(w, h, px, langs, line):
        """Reads the picture as it stands; when that gives next to nothing, also turned on its side.
        line: this is a drawing, strokes longer than that are no letters. Returns [(degrees, width and height, lean, lines)]."""
        if line:
            return drawing(w, h, wipe(Image.frombytes("L", (w, h), px), line), langs)
        turn, lines = read(w, h, px, langs)
        best = score(lines), (0, w, h, turn, lines)
        if best[0] < max(40, .75 * sum(len(q[4]) for k in lines for q in k)):
            im = Image.frombytes("L", (w, h), px)
            for deg in (90, 270, 180):
                q = im.transpose(TURN[deg])
                turn, lines = read(q.width, q.height, q.tobytes(), langs)
                if score(lines) > 1.4 * best[0] + 8:
                    best = score(lines), (deg, w, h, turn, lines)
        return [best[1]]

    def drawing(w, h, im, langs):
        """A big sheet has words that run upwards too: read it both ways, and where the two overlap keep the better one."""
        found = []
        for deg in (0, 270):
            q = im.transpose(TURN[deg]) if deg else im
            turn, lines = read(q.width, q.height, q.tobytes(), langs)
            for l in lines:
                n = score([l])
                if deg and not n:
                    continue
                at = [spot(x, y, deg, w, h) for k in l for x, y in ((k[0], k[1]), (k[0] + k[2], k[1] + k[3]))]
                a, b = [p[0] for p in at], [p[1] for p in at]
                found.append((n + sum(len(k[4]) for k in l) * .1, (min(a), min(b), max(a) - min(a), max(b) - min(b)), (deg, w, h, turn, [l])))
        found.sort(key=lambda f: -f[0])
        keep = []
        for f in found:
            if not any(_hit(f[1], g[1]) > .3 or _hit(g[1], f[1]) > .3 for g in keep):
                keep.append(f)
        keep.sort(key=lambda f: (f[1][1] // 40, f[1][0]))
        return [f[2] for f in keep]
    out, total, skipped, done, n = {}, 0, 0, 0, d.page_count

    def finish(f, i, z, known, back):
        nonlocal total
        data = b""
        try:
            parts = f.result()
        except Lost:
            parts = []
        for deg, w, h, turn, lines in parts:
            def page_at(x, y):                            # as read -> picture -> page
                x, y = spot(x, y, deg, w, h)
                return x / z, y / z

            def to_pdf(x, y):
                p = fitz.Point(*page_at(x * z, y * z)) * back
                return p.x, p.y
            keep = []
            for l in lines:
                if known:
                    mids = [(q, page_at(q[0] + q[2] / 2, q[1] + q[3] / 2)) for q in l]
                    l = [q for q, (x, y) in mids if not any(r[0] <= x <= r[2] and r[1] <= y <= r[3] for r in known)]
                if l:
                    keep.append([(x / z, y / z, ww / z, hh / z, t) for x, y, ww, hh, t in l])
            data += write(keep, turn, to_pdf)
            total += sum(map(len, keep))
        if data:
            out[i] = data
    try:
        with ThreadPoolExecutor(crew) as pool:
            busy = {}

            def settle(all_=False):
                nonlocal done
                while busy and (all_ or len(busy) > crew):
                    for f in wait(busy, return_when=FIRST_COMPLETED)[0]:
                        finish(f, *busy.pop(f))
                        done += 1
                        progress(done, n)
            for i in range(n):
                page = d[i]
                known = [tuple(fitz.Rect(q[:4]) * page.rotation_matrix) for q in page.get_text("words")]
                if len(known) >= 10 and not a.get("all"):
                    skipped += 1
                    done += 1
                    progress(done, n)
                    continue
                r = page.rect
                plan = min(r.width, r.height) > 800       # bigger than A3: a drawing. Its thin lines get in the way when they are sharp
                dpi = min(200 if plan else 300, TOP / max(r.width, r.height) * 72)
                z = dpi / 72
                pm = page.get_pixmap(matrix=fitz.Matrix(z, z), colorspace=fitz.csGRAY, alpha=False, annots=False)
                px = pm.samples if pm.stride == pm.width else b"".join(pm.samples_mv[k * pm.stride:k * pm.stride + pm.width] for k in range(pm.height))
                if min(pm.width, pm.height) < 40 or px.count(px[:1]) == len(px):     # an empty page
                    done += 1
                    progress(done, n)
                    continue
                back = page.derotation_matrix * ~page.transformation_matrix
                busy[pool.submit(job, pm.width, pm.height, px, a["langs"], round(dpi * .37) if plan else 0)] = (i, z, known, back)
                del pm, px
                settle()
            settle(True)
    finally:
        for r in readers:
            r.close()
        d.close()
    return {"pages": out, "words": total, "skipped": skipped, "count": n}
