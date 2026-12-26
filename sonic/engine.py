"""Editing engine process: owns the live documents, applies edits, keeps undo snapshots."""
import gc
import json
import math
import os
import re
import shutil
import traceback

IMG_EXT = (".png", ".jpg", ".jpeg", ".bmp", ".tif", ".tiff", ".gif", ".webp")
DISK_CAP = 4 << 30
BIG = 3000              # a comment bigger than this on screen is drawn at this size, and sharp only where one looks


class UserError(Exception):
    pass


def number_list(t):
    """A PDF list of numbers, [1 .5 [-.2 3]], as JSON."""
    out = []
    for w in re.findall(r"[\[\]]|[^\s\[\]]+", t):
        if w != "]" and out and out[-1] != "[":
            out.append(",")
        out.append(w if w in "[]" else repr(float(w)))
    return "".join(out)


def walk(page):
    """The page's comments, each visited once. page.annots() searches from the start again for every one of them: minutes
    of silence on AutoCAD plots, which hide a comment behind every word (13,754 on one real sheet)."""
    doc, a = page.parent, page.first_annot
    while a:
        nxt = a.next
        if "SHX" not in doc.xref_get_key(a.xref, "T")[1]:
            yield a
        a = nxt


class bare:
    """The page without its comments and links while its drawing is being rewritten. MuPDF goes through all of them again
    and again there: 18 seconds instead of 2 on a plot with 13,754. The list itself is put back untouched."""

    def __init__(self, doc, i):
        self.doc, self.xref = doc, doc.page_xref(i)

    def __enter__(self):
        gc.collect()                                   # a page left over from an earlier step would keep them loaded
        self.was = self.doc.xref_get_key(self.xref, "Annots")
        if self.was[0] != "null":
            self.doc.xref_set_key(self.xref, "Annots", "null")

    def __exit__(self, *_):
        if self.was[0] != "null":
            self.doc.xref_set_key(self.xref, "Annots", self.was[1])


class Doc:
    def __init__(self, fitz, did, path, workdir, password=None):
        self.fitz, self.id, self.path, self.dir = fitz, did, path, workdir
        os.makedirs(workdir, exist_ok=True)
        self.seq = 0
        self.uidc = 0
        self.ovc = 1
        self.skip = {}       # uid -> set of annot xrefs drawn live by the UI
        self.sv = {}         # uid -> bump when an original annot becomes live
        self.ov = {}         # uid -> overlay version
        self.enc = None      # (user_pw, owner_pw, permissions)
        self.locked = False
        self.unsaved_new = False
        self.pending = None
        f0 = self._file()
        ext = os.path.splitext(path)[1].lower()
        if ext == ".pdf" or not ext:
            shutil.copyfile(path, f0)
            d = fitz.open(f0, filetype="pdf")
        else:
            src = fitz.open(path)
            data = src.convert_to_pdf()
            with open(f0, "wb") as fh:
                fh.write(data)
            d = fitz.open(f0)
            self.unsaved_new = True
        if d.needs_pass:
            if password is None:
                raise UserError("password")
            auth = d.authenticate(password)
            if not auth:
                raise UserError("password")
            perms = d.permissions
            self.enc = (password, password, perms)
            self.locked = auth == 2 and not perms & fitz.PDF_PERM_MODIFY
            f0b = self._file()
            d.save(f0b, encryption=fitz.PDF_ENCRYPT_NONE)
            d.close()
            f0, d = f0b, fitz.open(f0b)
            self.perms = perms
        else:
            self.perms = d.permissions
            if (d.metadata or {}).get("encryption"):
                if password and d.authenticate(password) & 4:
                    self.enc = ("", password, self.perms)
                    self.perms = -1
                else:
                    self.locked = not self.perms & fitz.PDF_PERM_MODIFY
                    self.enc = ("", None, self.perms)
                f0b = self._file()
                d.save(f0b, encryption=fitz.PDF_ENCRYPT_NONE)
                d.close()
                f0, d = f0b, fitz.open(f0b)
        if d.page_count == 0:
            raise UserError("no pages")
        self.doc = d
        if d.is_repaired:
            f0b = self._file()
            d.save(f0b)
            d.close()
            f0, self.doc = f0b, fitz.open(f0b)
        self.pages = [self._page(f0, i) for i in range(self.doc.page_count)]
        self.hist = [{"file": f0, "pages": self._copy(), "label": ""}]
        self.pos = 0
        self.saved = -1 if self.unsaved_new else 0

    # ---- helpers -------------------------------------------------------
    def _file(self):
        self.seq += 1
        return os.path.join(self.dir, f"s{self.seq}.pdf")

    def _uid(self):
        self.uidc += 1
        return self.uidc

    def _page(self, src, i, uid=None):
        r = self.doc[i].rect
        return {"uid": uid or self._uid(), "src": src, "idx": i, "w": r.width, "h": r.height}

    def _copy(self):
        return [dict(p) for p in self.pages]

    def ix(self, uid):
        for i, p in enumerate(self.pages):
            if p["uid"] == uid:
                return i
        raise UserError("page is gone")

    def page(self, uid):
        return self.doc[self.ix(uid)]

    def bump(self, uid):
        self.ovc += 1
        self.ov[uid] = self.ovc

    def live(self, uid, xref):
        self.skip.setdefault(uid, set()).add(xref)

    def state(self):
        return {"pages": [(p["uid"], p["src"], p["idx"], p["w"], p["h"], self.ov.get(p["uid"], 0),
                           self.sv.get(p["uid"], 0), tuple(sorted(self.skip.get(p["uid"], ())))) for p in self.pages],
                "undo": self.hist[self.pos]["label"] if self.pos > 0 else None,
                "redo": self.hist[self.pos + 1]["label"] if self.pos + 1 < len(self.hist) else None,
                "dirty": self.pos != self.saved}

    # ---- history -------------------------------------------------------
    def commit(self, label, content=(), relabel=False):
        """content: uids whose page picture changed (or 'all')."""
        dead = self.hist[self.pos + 1:]
        del self.hist[self.pos + 1:]
        if self.saved > self.pos:
            self.saved = -1
        f = self._file()
        st = {"file": f, "pages": None, "label": label}
        self.hist.append(st)
        self.pos += 1
        self._dead = dead
        if content:
            want = None if content == "all" else set(content)
            self._write(st)
            for i, p in enumerate(self.pages):
                if want is None or p["uid"] in want:
                    self.pages[i] = self._page(f, i, p["uid"])
            st["pages"] = self._copy()
        else:
            st["pages"] = self._copy()
            self.pending = st      # written right after the UI got its answer

    def _write(self, st):
        self.doc.save(st["file"])

    def flush(self):
        if self.pending:
            st, self.pending = self.pending, None
            self._write(st)
        self._trim()

    def _trim(self):
        def used():
            u = {h["file"] for h in self.hist}
            for h in self.hist:
                u.update(p["src"] for p in h["pages"])
            u.update(p["src"] for p in self.pages)
            return u
        while len(self.hist) > 2 and self.pos > 0:
            size = sum(os.path.getsize(f) for f in used() if os.path.exists(f))
            if len(self.hist) <= 80 and size < DISK_CAP:
                break
            self.hist.pop(0)
            self.pos -= 1
            self.saved -= 1
        keep = {os.path.basename(f) for f in used()}
        if self.doc.name:
            keep.add(os.path.basename(self.doc.name))
        for f in os.listdir(self.dir):
            if f.startswith("s") and f.endswith(".pdf") and f not in keep:
                try:
                    os.remove(os.path.join(self.dir, f))
                except OSError:
                    pass

    def goto(self, pos):
        if not 0 <= pos < len(self.hist):
            return
        self.flush()
        old = self.doc
        st = self.hist[pos]
        self.doc = self.fitz.open(st["file"])
        old.close()
        self.pages = [dict(p) for p in st["pages"]]
        self.pos = pos
        for uid in self.skip:
            self.bump(uid)

    # ---- annotations ---------------------------------------------------
    def straight(self, a):
        """Highlights the way a real highlighter leaves them: straight ends and one even colour. The library draws them bulging at the sides."""
        fitz, doc = self.fitz, self.doc
        mark = a.type[0] == fitz.PDF_ANNOT_HIGHLIGHT
        if not mark and not (a.type[0] == fitz.PDF_ANNOT_INK and a.info.get("subject") == "Marker"):
            return
        kind, ap = doc.xref_get_key(a.xref, "AP/N")
        read = lambda k: json.loads(number_list(doc.xref_get_key(a.xref, k)[1]))
        if kind != "xref":
            return
        ap = int(ap.split()[0])
        try:
            col = " ".join(f"{c:.4g}" for c in read("C"))
            n = len(col.split())
            if mark:
                q = read("QuadPoints")
                body = [{1: f"{col} g", 3: f"{col} rg", 4: f"{col} k"}[n]]
                for i in range(0, len(q) - 7, 8):          # all in one go, so that lines that touch do not come out darker
                    k = [f"{c:.3f}" for c in q[i:i + 8]]
                    body.append(f"{k[0]} {k[1]} m {k[2]} {k[3]} l {k[6]} {k[7]} l {k[4]} {k[5]} l h")
                body.append("f")
            else:
                body = [{1: f"{col} G", 3: f"{col} RG", 4: f"{col} K"}[n], f"{a.border.get('width') or 1:.3f} w 0 J 1 j"]
                for l in read("InkList"):
                    p = [f"{l[i]:.3f} {l[i + 1]:.3f}" for i in range(0, len(l) - 1, 2)]
                    body.append(f"{p[0]} m " + " ".join(f"{x} l" for x in p[1:]) + " S")
        except (ValueError, KeyError, IndexError):
            return
        old = doc.xref_get_key(ap, "Resources/ExtGState/H")
        opacity = doc.xref_get_key(ap, "Resources/ExtGState/H/ca")
        ca = f"/ca {opacity[1]} /CA {opacity[1]}" if old[0] != "null" and opacity[0] in ("int", "real", "float") else ""
        doc.xref_set_key(ap, "Resources", f"<</ExtGState<</H<</BM/Multiply {ca}>>>>>>")
        doc.update_stream(ap, ("q /H gs\n" + "\n".join(body) + "\nQ").encode())

    def annots(self, uid, scale, clip=None, only=False):
        """clip: the part of the page on screen. Comments too big to draw whole at this zoom also come as a sharp part of just that.
        only: nothing but those parts."""
        page = self.page(uid)
        rot = page.rotation_matrix
        live = self.skip.get(uid, ())
        fitz = self.fitz
        items, blobs = [], []
        for a in walk(page):
            t = a.type[0]
            if t in (fitz.PDF_ANNOT_LINK, fitz.PDF_ANNOT_POPUP, fitz.PDF_ANNOT_WIDGET, fitz.PDF_ANNOT_REDACT):
                continue
            if only:
                if a.xref in live and max(a.rect.width, a.rect.height) * scale > BIG:
                    part, blob = self._part(a, scale, clip)
                    items.append({"xref": a.xref, "part": part})
                    blobs.append(blob)
                continue
            info = a.info
            if a.xref not in live:
                if len(items) > 400:
                    continue
            r = a.rect * rot
            it = {"xref": a.xref, "type": t, "rect": tuple(r), "text": info.get("content", ""),
                  "subject": info.get("subject", ""), "live": a.xref in live}
            if it["live"]:
                s = scale
                big = max(r.width, r.height) * s
                if big > BIG:
                    s *= BIG / big
                pm = fitz.DisplayList(fitz.mupdf.pdf_new_display_list_from_annot(a.this)).get_pixmap(matrix=fitz.Matrix(s, s), alpha=True)     # a.get_pixmap() dulls the colours
                it.update(w=pm.width, h=pm.height, x=pm.x / s, y=pm.y / s, s=s, stride=pm.stride,
                          mul=t == fitz.PDF_ANNOT_HIGHLIGHT or it["subject"] == "Marker")
                blobs.append(pm.samples)
                if big > BIG and clip:
                    it["part"], blob = self._part(a, scale, clip)
                    blobs.append(blob)
            items.append(it)
        return {"uid": uid, "ov": self.ov.get(uid, 0), "scale": scale, "items": items}, b"".join(blobs)

    def _part(self, a, s, clip):
        fitz = self.fitz
        dl = fitz.DisplayList(fitz.mupdf.pdf_new_display_list_from_annot(a.this))
        r = dl.rect & fitz.Rect(clip)
        if r.is_empty:
            return None, b""
        ox, oy = math.floor(r.x0 * s), math.floor(r.y0 * s)
        pm = dl.get_pixmap(matrix=fitz.Matrix(s, 0, 0, s, -ox, -oy), alpha=True, clip=r)
        return dict(w=pm.width, h=pm.height, x=(pm.x + ox) / s, y=(pm.y + oy) / s, s=s, stride=pm.stride), pm.samples

    def annot(self, page, xref):
        for a in walk(page):
            if a.xref == xref:
                return a
        raise UserError("annotation is gone")

    def add_annot(self, uid, kind, pts, style, text=""):
        fitz = self.fitz
        page = self.page(uid)
        der = page.derotation_matrix
        P = [fitz.Point(p) * der for p in pts]
        color, width = tuple(style["color"]), style.get("width", 1.5)
        op = style.get("opacity", 1)
        box = fitz.Rect(P[0], P[-1]).normalize() if len(P) > 1 else None
        fill = None
        if kind == "rect":
            a = page.add_rect_annot(box)
        elif kind == "ellipse":
            a = page.add_circle_annot(box)
        elif kind in ("line", "arrow"):
            a = page.add_line_annot(P[0], P[-1])
            if kind == "arrow":
                a.set_line_ends(fitz.PDF_ANNOT_LE_NONE, fitz.PDF_ANNOT_LE_CLOSED_ARROW)
                fill = color
        elif kind in ("pen", "marker"):
            a = page.add_ink_annot([[tuple(p) for p in P]])
            if kind == "marker":
                a.set_info(subject="Marker")
        elif kind == "cloud":
            a = page.add_polyline_annot(cloud_points(box, max(6, min(14, min(box.width, box.height) / 4))))
            a.set_info(subject="Cloud")
        elif kind in ("highlight", "underline", "strike"):
            quads = [fitz.Rect(r).quad * der for r in style["rects"] if not fitz.Rect(r).is_empty]
            if not quads:
                raise UserError("nothing selected")
            a = {"highlight": page.add_highlight_annot, "underline": page.add_underline_annot,
                 "strike": page.add_strikeout_annot}[kind](quads)
        elif kind == "note":
            a = page.add_text_annot(P[0], text, icon="Note")
        else:
            raise UserError(kind)
        if kind == "note":
            a.set_colors(stroke=color)
        else:
            a.set_colors(stroke=color, **({"fill": fill} if fill else {}))
            if kind not in ("highlight", "underline", "strike"):
                a.set_border(width=width)
        if op < 1:
            a.set_opacity(op)
        if text:
            a.set_info(content=text)
        a.update()
        self.straight(a)
        self.live(uid, a.xref)
        self.bump(uid)
        self.commit(kind)
        return {"xref": a.xref}

    def _form_stamp(self, page, rect, src, clip, rotate, info):
        """Stamp annotation whose look is a vector copy of src page 0."""
        fitz, doc = self.fitz, self.doc
        a = page.add_stamp_annot(rect)
        old = doc.xref_get_key(page.xref, "Contents")
        tight = fitz.open()
        w, h = (clip.width, clip.height) if rotate % 180 == 0 else (clip.height, clip.width)
        tp = tight.new_page(width=w, height=h)
        tp.show_pdf_page(tp.rect, src, 0, clip=clip, rotate=rotate)
        x = page.show_pdf_page(rect, tight, 0, keep_proportion=False)
        doc.xref_set_key(page.xref, "Contents", old[1] if old[0] != "null" else "null")
        doc.xref_set_key(a.xref, "AP", f"<</N {x} 0 R>>")
        doc.xref_set_key(a.xref, "Subj", fitz.get_pdf_str(info["subject"]))
        doc.xref_set_key(a.xref, "Contents", fitz.get_pdf_str(info["content"]))
        self._place(page, a, rect)
        return a

    def _place(self, page, a, rect):
        """Moves a stamp. Never with set_rect or set_info: after those the library may draw its own stamp, the word
        "Approved", over the picture or text as soon as anything else is added to the page."""
        r = (self.fitz.Rect(rect) * page.rotation_matrix * ~self._raw(page)).normalize()
        self.doc.xref_set_key(a.xref, "Rect", f"[{r.x0:.4f} {r.y0:.4f} {r.x1:.4f} {r.y1:.4f}]")

    def add_text(self, uid, pt, text, style, xref=None):
        """pt = top-left on screen (top-right for RTL)."""
        from . import fonts
        fitz = self.fitz
        page = self.page(uid)
        if xref:
            page.delete_annot(self.annot(page, xref))
            page = self.page(uid)
        if text.strip():
            tdoc, clip, _ = fonts.text_doc(fitz, text, style)
            x, y = pt
            r = fitz.Rect(x, y, x + clip.width, y + clip.height)
            if style.get("anchor") == "right":
                r += (-clip.width, 0, -clip.width, 0)
            r = (r * page.derotation_matrix).normalize()
            meta = {k: style.get(k) for k in ("family", "size", "color", "bold", "italic")}
            a = self._form_stamp(page, r, tdoc, clip, page.rotation, {"content": text, "subject": "SonicText:" + json.dumps(meta)})
            self.live(uid, a.xref)
            out = {"xref": a.xref}
        elif xref:
            out = {}
        else:
            return {}
        self.bump(uid)
        self.commit("text")
        return out

    def add_image(self, uid, rect, path):
        fitz = self.fitz
        page = self.page(uid)
        pm = fitz.Pixmap(path)
        w, h = pm.width, pm.height
        src = fitz.open()
        sp = src.new_page(width=w, height=h)
        sp.insert_image(sp.rect, filename=path)
        r = fitz.Rect(rect)
        k = min(r.width / w, r.height / h)
        cx, cy = (r.x0 + r.x1) / 2, (r.y0 + r.y1) / 2
        r = fitz.Rect(cx - w * k / 2, cy - h * k / 2, cx + w * k / 2, cy + h * k / 2)
        r = (r * page.derotation_matrix).normalize()
        a = self._form_stamp(page, r, src, sp.rect, page.rotation, {"content": "", "subject": "SonicImage"})
        self.live(uid, a.xref)
        self.bump(uid)
        self.commit("image")
        return {"xref": a.xref}

    def _promote(self, uid, xref):
        if xref not in self.skip.get(uid, ()):
            self.live(uid, xref)
            self.sv[uid] = self.sv.get(uid, 0) + 1

    def set_annot_rect(self, uid, xref, rect):
        fitz = self.fitz
        page = self.page(uid)
        a = self.annot(page, xref)
        new = (fitz.Rect(rect) * page.derotation_matrix).normalize()
        old = fitz.Rect(a.rect)
        t = a.type[0]
        self._promote(uid, xref)
        doc = self.doc
        geo = {fitz.PDF_ANNOT_LINE: "L", fitz.PDF_ANNOT_POLY_LINE: "Vertices", fitz.PDF_ANNOT_POLYGON: "Vertices",
               fitz.PDF_ANNOT_INK: "InkList", fitz.PDF_ANNOT_HIGHLIGHT: "QuadPoints",
               fitz.PDF_ANNOT_UNDERLINE: "QuadPoints", fitz.PDF_ANNOT_STRIKE_OUT: "QuadPoints",
               fitz.PDF_ANNOT_SQUIGGLY: "QuadPoints"}.get(t)
        if geo:
            sx = new.width / old.width if old.width > .1 else 1
            sy = new.height / old.height if old.height > .1 else 1
            from . import objects
            tm = page.rotation_matrix * ~objects.to_screen(page, fitz)
            o, n = (old * tm).normalize(), (new * tm).normalize()
            kind, val = doc.xref_get_key(a.xref, geo)
            nums = json.loads(number_list(val))

            def fix(v):
                if v and isinstance(v[0], list):
                    return [fix(q) for q in v]
                return [(n.x0 + (c - o.x0) * sx) if i % 2 == 0 else (n.y0 + (c - o.y0) * sy) for i, c in enumerate(v)]

            def fmt(v):
                return "[" + " ".join(fmt(q) if isinstance(q, list) else f"{q:.3f}" for q in v) + "]"
            doc.xref_set_key(a.xref, geo, fmt(fix(nums)))
            page = self.page(uid)                          # reload_page() refuses pages that hold comments
            a = self.annot(page, xref)
            a.update()
            self.straight(a)
        elif t == fitz.PDF_ANNOT_STAMP:
            self._place(page, a, new)
        else:
            a.set_rect(new)
            a.update()
        self.bump(uid)
        self.commit("move")
        return {"xref": xref}

    def style_annot(self, uid, xref, style):
        page = self.page(uid)
        a = self.annot(page, xref)
        self._promote(uid, xref)
        stamp = a.type[0] == self.fitz.PDF_ANNOT_STAMP     # its look stays as it is, see _place
        if "color" in style and not stamp:
            f = a.colors.get("fill")
            a.set_colors(stroke=tuple(style["color"]), **({"fill": tuple(style["color"])} if f else {}))
        if "width" in style and not stamp:
            a.set_border(width=style["width"])
        if "text" in style:
            if stamp:
                self.doc.xref_set_key(a.xref, "Contents", self.fitz.get_pdf_str(style["text"]))
            else:
                a.set_info(content=style["text"])
        if not stamp:
            a.update()
            self.straight(a)
        self.bump(uid)
        self.commit("style")

    def del_annot(self, uid, xref):
        page = self.page(uid)
        a = self.annot(page, xref)
        self._promote(uid, xref)
        page.delete_annot(a)
        self.bump(uid)
        self.commit("delete")

    # ---- page content --------------------------------------------------
    def _strip(self, ln):
        """Thin quad through the middle of a text line, so neighbours stay untouched."""
        fitz = self.fitz
        dx, dy = ln["dir"]
        ox, oy = ln["origin"]
        s = ln["size"]
        nx, ny = dy, -dx          # "up" for the text
        r = fitz.Rect(ln["raw"])
        us = [(c.x - ox) * dx + (c.y - oy) * dy for c in (r.tl, r.tr, r.bl, r.br)]
        if abs(dx) > .999 or abs(dy) > .999:
            u0, u1 = min(us), max(us)
        else:
            u0, u1 = 0, max(us)
        u0, u1 = u0 + min(.3, s * .05), u1 - min(.3, s * .05)
        lo, hi = s * .12, s * .38

        def pt(u, v):
            return fitz.Point(ox + dx * u + nx * v, oy + dy * u + ny * v)
        return fitz.Quad(pt(u0, hi), pt(u1, hi), pt(u0, lo), pt(u1, lo)), u0, u1

    def edit_line(self, uid, ln, text, style, move=(0, 0)):
        from . import fonts
        from .textutil import is_rtl
        fitz = self.fitz
        page = self.page(uid)
        quad, u0, u1 = self._strip(ln)
        emb = None
        if not style.get("changed_font") and not is_rtl(text):
            want = ln["font"].split("+")[-1]
            for f in page.get_fonts(full=True):
                if f[3].split("+")[-1] == want and f[0]:
                    try:
                        emb = self.doc.extract_font(f[0])[3] or None
                    except Exception:
                        emb = None
                    break
        page = None                                    # let go of it, so it is read again without the comments
        with bare(self.doc, self.ix(uid)):
            page = self.page(uid)
            page.add_redact_annot(quad, fill=False, cross_out=False)
            page.apply_redactions(images=0, graphics=0, text=0)
            page = None
        page = self.page(uid)
        if text.strip():
            tdoc, clip, base = fonts.text_doc(fitz, text, style, emb)
            dx, dy = ln["dir"]
            mv = fitz.Point(move) * page.derotation_matrix - fitz.Point(0, 0) * page.derotation_matrix
            o = fitz.Point(ln["origin"]) + mv
            left = u1 - clip.width if is_rtl(ln["text"]) else min(0, u0) if abs(u0) > 1 else 0
            up, down = base.y - clip.y0, clip.y1 - base.y
            nx, ny = dy, -dx
            c = [fitz.Point(o.x + dx * u + nx * v, o.y + dy * u + ny * v)
                 for u in (left, left + clip.width) for v in (up, -down)]
            r = fitz.Rect(min(p.x for p in c), min(p.y for p in c), max(p.x for p in c), max(p.y for p in c))
            ang = round(math.degrees(math.atan2(-dy, dx)), 2)
            page.show_pdf_page(r, tdoc, 0, clip=clip, rotate=int(ang) if ang == int(ang) else ang)
        self.commit("edit text", [uid])

    rubbed = None                                       # an eraser on its way: changes that are not in the history yet

    def rub(self, uid, pts, size, last=True):
        """The eraser goes over the marks (never over the page itself) and takes away the bit it touches. It comes in pieces while
        the hand moves; the last one makes it one step to undo. Writing goes whole, and only when nothing drawn lay in the way."""
        from . import objects, rub as R
        if not self.rubbed or self.rubbed["uid"] != uid:
            self.finish_rub()
            page = self.page(uid)                          # the page and its marks stay at hand: looking them up takes long on AutoCAD plots
            self.rubbed = {"uid": uid, "way": [], "hit": False, "page": page, "marks": self._drawn(page)}
        page, marks = self.rubbed["page"], self.rubbed["marks"]
        back = ~objects.to_screen(page, self.fitz)
        raw = [tuple(self.fitz.Point(p) * back) for p in pts]
        r = size / 2 * math.sqrt(abs(back.a * back.d - back.b * back.c))
        way = R.thick(raw, r / 4)
        self.rubbed["way"] += way
        area = R.bounds(way)
        hit = False
        for a in list(marks):
            left = self._rub(page, uid, a, way, area, r)
            if left is not None:                           # touched: what is left of it is in the list from now on
                hit, i = True, next(i for i, m in enumerate(marks) if m is a)
                marks[i:i + 1] = left
        if hit:
            self.rubbed["hit"] = True
        if last and not self.rubbed["hit"]:
            for a in reversed(self._drawn(page, True)):        # the one on top
                b = json.loads(number_list(self.doc.xref_get_key(a.xref, "Rect")[1]))
                if any(min(b[0], b[2]) - r / 2 <= p[0] <= max(b[0], b[2]) + r / 2 and min(b[1], b[3]) - r / 2 <= p[1] <= max(b[1], b[3]) + r / 2 for p in self.rubbed["way"]):
                    self._promote(uid, a.xref)
                    page.delete_annot(a)
                    self.rubbed["hit"] = hit = True
                    break
        if hit:
            self.bump(uid)
        done = self.rubbed["hit"]
        if last:
            page = marks = a = None
            self.finish_rub()
        return {"hit": done}

    def finish_rub(self):
        was, self.rubbed = self.rubbed, None
        if was:
            was["page"] = was["marks"] = None
        if was and was["hit"]:
            self.commit("rub")

    def _drawn(self, page, whole=False):
        """What the eraser can cut; whole: what it can only take away as one piece."""
        F, doc, out = self.fitz, self.doc, []
        for a in walk(page):
            t = a.type[0]
            if a.flags & (2 | 32 | 64 | 128):                  # hidden or locked
                continue
            solid = doc.xref_get_key(a.xref, "IC")[0] == "array" and doc.xref_get_key(a.xref, "IC")[1].strip("[ ]") != "" and t != F.PDF_ANNOT_LINE
            cut = t in (F.PDF_ANNOT_INK, F.PDF_ANNOT_LINE, F.PDF_ANNOT_HIGHLIGHT, F.PDF_ANNOT_UNDERLINE, F.PDF_ANNOT_STRIKE_OUT, F.PDF_ANNOT_SQUIGGLY) or (
                not solid and t in (F.PDF_ANNOT_SQUARE, F.PDF_ANNOT_CIRCLE, F.PDF_ANNOT_POLYGON, F.PDF_ANNOT_POLY_LINE))
            if whole:
                info = a.info
                cut = t in (F.PDF_ANNOT_TEXT, F.PDF_ANNOT_FREE_TEXT) or solid and not cut or (
                    t == F.PDF_ANNOT_STAMP and (info.get("subject", "").startswith("SonicText") or info.get("content", "").strip() != ""))
            if cut:
                out.append(a)
        return out

    def _rub(self, page, uid, a, way, area, r):
        """None when the eraser did not touch this mark, or what is left of it."""
        from . import rub as R
        F, doc, xref = self.fitz, self.doc, a.xref
        get = lambda k: json.loads(number_list(doc.xref_get_key(xref, k)[1]))
        fmt = lambda v: "[" + " ".join(fmt(q) if isinstance(q, (list, tuple)) else f"{q:.3f}" for q in v) + "]"
        try:
            b = get("Rect")
            b = min(b[0], b[2]), min(b[1], b[3]), max(b[0], b[2]), max(b[1], b[3])
        except (ValueError, IndexError):
            return None
        if area[0] - r > b[2] or area[2] + r < b[0] or area[1] - r > b[3] or area[3] + r < b[1]:
            return None
        t = a.type[0]
        w = a.border.get("width")
        w = 1 if w is None or w < 0 else w
        pairs = lambda v: [(v[i], v[i + 1]) for i in range(0, len(v) - 1, 2)]
        shape = None
        try:
            if t in (F.PDF_ANNOT_HIGHLIGHT, F.PDF_ANNOT_UNDERLINE, F.PDF_ANNOT_STRIKE_OUT, F.PDF_ANNOT_SQUIGGLY):
                q, left, hit = get("QuadPoints"), [], False
                for i in range(0, len(q) - 7, 8):
                    k = R.quad(q[i:i + 8], way, r)
                    hit = hit or k is not None
                    left += [q[i:i + 8]] if k is None else k
                if hit:
                    shape = "QuadPoints", [v for k in left for v in k]
            elif t == F.PDF_ANNOT_LINE:
                line = pairs(get("L"))
                left = R.stroke(line, w, way, r)
                if left is not None:
                    return self._cut_line(page, uid, a, line, left, w, fmt)
                return None
            else:
                if t == F.PDF_ANNOT_INK:
                    lines = [pairs(l) for l in get("InkList")]
                elif t in (F.PDF_ANNOT_SQUARE, F.PDF_ANNOT_CIRCLE):
                    m = get("RD") if doc.xref_get_key(xref, "RD")[0] == "array" else [0] * 4
                    e = 0 if any(m) else w / 2                 # with RD the line runs exactly there
                    x0, y0, x1, y1 = b[0] + m[0] + e, b[1] + m[1] + e, b[2] - m[2] - e, b[3] - m[3] - e
                    lines = [R.oval(x0, y0, x1, y1)] if t == F.PDF_ANNOT_CIRCLE else [[(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]]
                    if doc.xref_get_key(xref, "BE/S")[1] == "/C":
                        lines = [cloud_points(F.Rect(x0, y0, x1, y1), 4.5 * max(1, float(doc.xref_get_key(xref, "BE/I")[1] or 1)))]
                else:
                    v = pairs(get("Vertices"))
                    lines = [v + v[:1] if t == F.PDF_ANNOT_POLYGON else v]
                left, hit = [], False
                for l in lines:
                    k = R.stroke(l, w, way, r)
                    hit = hit or k is not None
                    left += [l] if k is None else k
                if hit:
                    shape = "InkList", [[v for p in l for v in p] for l in left]
        except (ValueError, IndexError, TypeError):
            return None
        if not shape:
            return None
        self._promote(uid, xref)
        if not shape[1]:
            page.delete_annot(a)
            return []
        if shape[0] == "InkList" and t != F.PDF_ANNOT_INK:     # a box with a gap in it is a drawn line from now on
            doc.xref_set_key(xref, "Subtype", "/Ink")
            for k in ("RD", "BE", "Vertices", "IC", "LE", "Subj", "IT"):
                if doc.xref_get_key(xref, k)[0] != "null":
                    doc.xref_set_key(xref, k, "null")
        doc.xref_set_key(xref, shape[0], fmt(shape[1]))
        a.update()
        self.straight(a)
        return [a]

    def _cut_line(self, page, uid, a, line, left, w, fmt):
        """A line or an arrow: what is left are lines too, and the head stays with its end."""
        F, doc, xref = self.fitz, self.doc, a.xref
        self._promote(uid, xref)
        if not left:
            page.delete_annot(a)
            return []
        ends, none = a.line_ends or (0, 0), F.PDF_ANNOT_LE_NONE
        near = lambda p, q: math.dist(p, q) < 1e-3
        heads = [(ends[0] if near(l[0], line[0]) else none, ends[1] if near(l[-1], line[-1]) else none) for l in left]
        keep = next((i for i, h in enumerate(heads) if h != (none, none)), 0)
        to_raw, new = page.rotation_matrix * ~self._raw(page), []
        for i, l in enumerate(left):
            if i != keep:
                n = page.add_line_annot(F.Point(l[0]) * ~to_raw, F.Point(l[-1]) * ~to_raw)
                col = {k: v for k, v in a.colors.items() if v}
                n.set_colors(stroke=col.get("stroke"), **({"fill": col["fill"]} if "fill" in col else {}))
                n.set_border(width=w)
                n.set_line_ends(*heads[i])
                if 0 <= a.opacity < 1:
                    n.set_opacity(a.opacity)
                n.update()
                self.live(uid, n.xref)
                new.append(n)
        doc.xref_set_key(xref, "L", fmt([*left[keep][0], *left[keep][-1]]))
        a.set_line_ends(*heads[keep])
        a.update()
        return [a, *new]

    def _raw(self, page):
        from . import objects
        return objects.to_screen(page, self.fitz)

    def erase(self, uid, rects, fill=(1, 1, 1)):
        fitz = self.fitz
        page = self.page(uid)
        der = page.derotation_matrix
        R = [(fitz.Rect(r) * der).normalize() for r in rects]
        for a in list(walk(page)):
            c = a.rect
            mid = fitz.Point((c.x0 + c.x1) / 2, (c.y0 + c.y1) / 2)
            if a.type[0] not in (fitz.PDF_ANNOT_WIDGET, fitz.PDF_ANNOT_LINK) and any(mid in r for r in R):
                self._promote(uid, a.xref)
                page.delete_annot(a)
        a = page = None
        with bare(self.doc, self.ix(uid)):
            page = self.page(uid)
            for r in R:
                page.add_redact_annot(r, fill=tuple(fill) if fill else False, cross_out=False)
            page.apply_redactions(images=2, graphics=1, text=0)
            page = None
        self.bump(uid)
        self.commit("erase", [uid])

    def objects(self, uid):
        from . import objects
        page = self.page(uid)
        return objects.find(self.fitz, self.doc, page)

    def move_area(self, uid, rect, to, kind="area"):
        from . import objects
        with bare(self.doc, self.ix(uid)):
            ok = objects.move(self.fitz, self.doc, self.ix(uid), rect, to, kind)
        if not ok:
            raise UserError("nothing-here")
        self.commit("move" if to else "erase", [uid])

    def widgets(self, uid):
        page = self.page(uid)
        rot = page.rotation_matrix
        return [{"xref": w.xref, "rect": tuple(w.rect * rot), "type": w.field_type, "value": w.field_value,
                 "name": w.field_name, "choices": w.choice_values, "ro": bool((w.field_flags or 0) & 1),
                 "multi": bool((w.field_flags or 0) & 4096)}
                for w in page.widgets() or ()]

    def set_widget(self, uid, xref, value):
        page = self.page(uid)
        for w in page.widgets() or ():
            if w.xref == xref:
                w.field_value = value
                w.update()
                break
        self.commit("form", "all" if len(self.pages) < 30 else [uid])

    # ---- pages ---------------------------------------------------------
    def rotate(self, uids, deg):
        for u in uids:
            p = self.page(u)
            p.set_rotation((p.rotation + deg) % 360)
            self.bump(u)
        self.commit("rotate", uids)

    def delete_pages(self, uids):
        ix = sorted(self.ix(u) for u in uids)
        if len(ix) >= len(self.pages):
            raise UserError("last page")
        self.doc.delete_pages(ix)
        s = set(uids)
        self.pages = [p for p in self.pages if p["uid"] not in s]
        self.commit("delete pages")

    def move_pages(self, uids, before):
        """Put the pages, in their current order, before page number `before`."""
        s = set(uids)
        order = [p for p in self.pages if p["uid"] in s]
        head = [p for p in self.pages[:before] if p["uid"] not in s]
        tail = [p for p in self.pages[before:] if p["uid"] not in s]
        target = head + order + tail
        if target == self.pages:
            return
        cur = list(self.pages)
        for i, p in enumerate(target):
            j = cur.index(p)
            if j != i:
                self.doc.move_page(j, i)
                cur.insert(i, cur.pop(j))
        self.pages = target
        self.commit("move pages")

    def insert_files(self, paths, at):
        fitz = self.fitz
        new = []
        for path in paths:
            src = fitz.open(path)
            if src.needs_pass:
                raise UserError("password")
            if not src.is_pdf:
                src = fitz.open(stream=src.convert_to_pdf())
            n = src.page_count
            self.doc.insert_pdf(src, start_at=at if at < len(self.pages) else -1)
            for i in range(n):
                p = {"uid": self._uid(), "src": "", "idx": 0, "w": 0, "h": 0}
                self.pages.insert(at + i, p)
                new.append(p["uid"])
            at += n
        self.commit("insert pages", new)
        return {"new": new}

    def take_pages(self, other, uids, at):
        """Copies of pages of another open file, as they are now, its unsaved changes included."""
        new, ix = [], [i for i, p in enumerate(other.pages) if p["uid"] in set(uids)]
        for k, i in enumerate(ix):
            self.doc.insert_pdf(other.doc, from_page=i, to_page=i, start_at=at + k if at + k < len(self.pages) else -1, final=k == len(ix) - 1)
            new.append(self._uid())
            self.pages.insert(at + k, {"uid": new[-1], "src": "", "idx": 0, "w": 0, "h": 0})
        self.commit("insert pages", new)
        return {"new": new}

    def insert_blank(self, at):
        ref = self.pages[max(0, at - 1)]
        self.doc.new_page(pno=at if at < len(self.pages) else -1, width=ref["w"], height=ref["h"])
        u = self._uid()
        self.pages.insert(at, {"uid": u, "src": "", "idx": 0, "w": 0, "h": 0})
        self.commit("blank page", [u])
        return {"new": [u]}

    def duplicate(self, uids):
        new = []
        for u in uids:
            i = self.ix(u)
            tmp = self.fitz.open()
            tmp.insert_pdf(self.doc, from_page=i, to_page=i)
            self.doc.insert_pdf(tmp, start_at=i + 1 if i + 1 < len(self.pages) else -1)
            n = self._uid()
            self.pages.insert(i + 1, {"uid": n, "src": "", "idx": 0, "w": 0, "h": 0})
            new.append(n)
        self.commit("duplicate", new)
        return {"new": new}

    def crop(self, uids, rect):
        fitz = self.fitz
        for u in uids:
            p = self.page(u)
            r = (fitz.Rect(rect) * p.derotation_matrix).normalize()
            r = r & fitz.Rect(0, 0, p.cropbox.width, p.cropbox.height)
            if r.width < 5 or r.height < 5:
                continue
            o = p.cropbox_position
            p.set_cropbox(r + (o.x, o.y, o.x, o.y))
            self.bump(u)
        self.commit("crop", uids)

    def overlay_text(self, text, style, where, uids, angle=0, opacity=1, start=1):
        """Watermark / header / footer / page numbers. {n} and {total} are replaced."""
        from . import fonts
        fitz = self.fitz
        total = len(self.pages)
        cache = {}
        for u in uids:
            i = self.ix(u)
            page = self.doc[i]
            t = text.replace("{n}", str(i + start)).replace("{total}", str(total + start - 1))
            if t not in cache:
                cache[t] = fonts.text_doc(fitz, t, style)
            tdoc, clip, _ = cache[t]
            R = page.rect
            w, h = clip.width, clip.height
            if where == "center":
                k = min(1, R.width * .9 / w)
                a = math.radians(angle)
                bw = (abs(math.cos(a)) * w + abs(math.sin(a)) * h) * k
                bh = (abs(math.sin(a)) * w + abs(math.cos(a)) * h) * k
                r = fitz.Rect(R.width / 2 - bw / 2, R.height / 2 - bh / 2, R.width / 2 + bw / 2, R.height / 2 + bh / 2)
            else:
                m = 24
                v, hz = where.split("-")
                y = m if v == "top" else R.height - m - h
                x = {"left": m, "center": (R.width - w) / 2, "right": R.width - m - w}[hz]
                r = fitz.Rect(x, y, x + w, y + h)
            r = (r * page.derotation_matrix).normalize()
            if not page.is_wrapped:
                page.wrap_contents()
            x = page.show_pdf_page(r, tdoc, 0, clip=clip, rotate=(angle + page.rotation) % 360)
            if opacity < 1:
                self._fade_last(page, opacity)
        self.commit("stamp text", uids)

    def _fade_last(self, page, opacity):
        doc = self.doc
        gs = doc.get_new_xref()
        doc.update_object(gs, f"<</Type/ExtGState/ca {opacity}/CA {opacity}>>")
        k, v = doc.xref_get_key(page.xref, "Resources")
        if k == "xref":
            doc.xref_set_key(int(v.split()[0]), "ExtGState/SonicGS", f"{gs} 0 R")
        else:
            doc.xref_set_key(page.xref, "Resources/ExtGState/SonicGS", f"{gs} 0 R")
        x = page.get_contents()[-1]
        doc.update_stream(x, b"q /SonicGS gs\n" + doc.xref_stream(x) + b"\nQ\n")

    def add_words(self, pages):
        """What was read in scanned pages, as invisible text over them. pages: {uid: drawing commands}"""
        from . import ocr
        have = {p["uid"] for p in self.pages}
        pages = {u: b for u, b in pages.items() if u in have}
        if pages:
            x = ocr.font(self.doc)
            for u, b in pages.items():
                ocr.put(self.doc, self.page(u), b, x)
            self.commit("read words", list(pages))
        return {"pages": len(pages)}

    def flatten(self):
        self.doc.bake(annots=True, widgets=True)
        for p in self.pages:
            if p["uid"] in self.skip:
                self.bump(p["uid"])
        self.commit("flatten", "all")

    def close(self):
        try:
            self.doc.close()
        finally:
            shutil.rmtree(self.dir, ignore_errors=True)


def cloud_points(r, rad):
    """Revision cloud outline made of small outward arcs."""
    pts = []

    def side(ax, ay, bx, by):
        L = math.hypot(bx - ax, by - ay)
        n = max(1, round(L / (rad * 1.7)))
        base = math.atan2(by - ay, bx - ax)
        for i in range(n):
            x0, y0 = ax + (bx - ax) * i / n, ay + (by - ay) * i / n
            x1, y1 = ax + (bx - ax) * (i + 1) / n, ay + (by - ay) * (i + 1) / n
            cx, cy, half = (x0 + x1) / 2, (y0 + y1) / 2, L / n / 2
            for s in range(9):
                t = math.pi - math.pi * s / 8
                u, v = half * math.cos(t), -half * .9 * math.sin(t)
                pts.append((cx + u * math.cos(base) - v * math.sin(base), cy + u * math.sin(base) + v * math.cos(base)))
    side(r.x0, r.y0, r.x1, r.y0)
    side(r.x1, r.y0, r.x1, r.y1)
    side(r.x1, r.y1, r.x0, r.y1)
    side(r.x0, r.y1, r.x0, r.y0)
    pts.append(pts[0])
    return pts


MUTATORS = {"add_annot", "add_text", "add_image", "set_annot_rect", "style_annot", "del_annot", "edit_line", "erase",
            "set_widget", "rotate", "delete_pages", "move_pages", "insert_files", "take_pages", "insert_blank", "duplicate", "crop",
            "overlay_text", "flatten", "move_area", "add_words", "rub"}


def handle(fitz, docs, m):
    op, did, a = m["op"], m.get("doc"), m.get("args", {})
    if op == "open":
        try:
            d = Doc(fitz, did, a["path"], a["dir"], a.get("password"))
        except Exception:
            raise
        docs[did] = d
        out = {"state": d.state(), "locked": d.locked, "form": bool(d.doc.is_form_pdf), "toc": d.doc.get_toc(),
               "layers": [(c["number"], c["text"], bool(c["on"])) for c in (d.doc.layer_ui_configs() or ())
                          if c.get("type") != "label"],
               "signed": d.doc.get_sigflags() == 3, "can_print": bool(d.perms & fitz.PDF_PERM_PRINT),
               "converted": d.unsaved_new, "encrypted": bool(d.enc)}
        return out, None
    if did not in docs:
        if op == "close":
            return {}, None
        raise UserError("crashed")
    d = docs[did]
    if d.rubbed and op != "rub" and (op in MUTATORS or op in ("undo", "redo", "snapshot")):
        d.finish_rub()
    if op in MUTATORS:
        if d.locked:
            raise UserError("locked")
        if op == "take_pages":
            if a["source"] not in docs:
                raise UserError("crashed")
            a = {"other": docs[a["source"]], "uids": a["uids"], "at": a["at"]}
        before = d.pos
        try:
            r = getattr(d, op)(**a) or {}
        except Exception:
            # put the live document back exactly as it was
            d.pending = d.rubbed = None
            if d.pos != before:
                d.hist.pop()
            d.goto(before)
            raise
        return {"state": d.state(), **r}, None
    if op == "undo" or op == "redo":
        d.goto(d.pos + (1 if op == "redo" else -1))
        return {"state": d.state()}, None
    if op == "annots":
        return d.annots(**a)
    if op == "objects":
        return {"items": d.objects(**a)}, None
    if op == "widgets":
        return {"items": d.widgets(**a)}, None
    if op == "toc":
        return {"toc": d.doc.get_toc()}, None
    if op == "snapshot":
        d.flush()
        return {"file": d.hist[d.pos]["file"], "pos": d.pos, "same": d.pos == d.saved, "enc": d.enc, "order": [p["uid"] for p in d.pages],
                "changed": d.pos != 0 or d.unsaved_new}, None
    if op == "saved":
        d.saved = a["pos"]
        if a.get("path"):
            d.path = a["path"]
        if "enc" in a:
            d.enc = a["enc"]
        return {"state": d.state()}, None
    if op == "close":
        docs.pop(did).close()
        return {}, None
    raise UserError(op)


def main(conn):
    import warnings
    warnings.simplefilter("ignore")
    import pymupdf as fitz
    fitz.TOOLS.mupdf_display_errors(False)
    fitz.TOOLS.mupdf_display_warnings(False)
    docs = {}
    while True:
        try:
            m = conn.recv()
        except (EOFError, OSError):
            break
        blob = None
        try:
            res, blob = handle(fitz, docs, m)
            out = {"id": m["id"], "res": res, "bin": blob is not None}
        except UserError as e:
            out = {"id": m["id"], "err": str(e), "bin": False}
        except Exception as e:
            out = {"id": m["id"], "err": f"{type(e).__name__}: {e}", "trace": traceback.format_exc(), "bin": False}
        try:
            conn.send(out)
            if blob is not None:
                conn.send_bytes(blob or b"\0")
        except (OSError, BrokenPipeError):
            break
        d = docs.get(m.get("doc"))
        if d and d.pending:
            try:
                d.flush()
            except Exception:
                traceback.print_exc()
    for d in docs.values():
        try:
            d.close()
        except Exception:
            pass
