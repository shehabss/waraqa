"""Find, move, resize and remove things that are part of the page itself: pictures, tables, drawings, text.

MuPDF's content filter reports the box of every single thing a page paints and drops the ones we name. So a move is two
filtered copies of the page content: one without the chosen things, and one with nothing but them, placed somewhere else.
Nothing is covered up or turned into a picture."""
import re

from pymupdf import mupdf as m

IMAGE, GLYPH = m.FZ_CULL_IMAGE, m.FZ_CULL_GLYPH
CLIPS = {m.FZ_CULL_CLIP_PATH_DROP, m.FZ_CULL_CLIP_PATH_FILL, m.FZ_CULL_CLIP_PATH_STROKE, m.FZ_CULL_CLIP_PATH_FILL_STROKE, m.FZ_CULL_PATH_DROP}


def run_filter(doc, page, drop, dry=False):
    """drop(kind, x0, y0, x1, y1) -> True removes that thing. Boxes are in raw PDF page units (y goes up)."""
    fail = []

    class Opt(m.PdfSanitizeFilterOptions2):
        def __init__(self):
            super().__init__()
            self.use_virtual_culler()

        def culler(self, ctx, b, kind):
            try:
                return 1 if kind not in CLIPS and drop(kind, b.x0, b.y0, b.x1, b.y1) else 0
            except Exception as e:               # must not escape into C
                fail.append(e)
                return 0
    opt = Opt()

    class Factory(m.PdfFilterFactory2):
        def __init__(self):
            super().__init__()
            self.use_virtual_filter()

        def filter(self, ctx, pdf, chain, sp, tr, o):
            return m.ll_pdf_new_sanitize_filter(pdf, chain, sp, tr, o, opt.internal())
    fac = Factory()
    o = m.PdfFilterOptions()
    o.recurse, o.instance_forms, o.no_update = 1, 1, int(dry)
    o.add_factory(fac.internal())
    m.pdf_filter_page_contents(m.pdf_document_from_fz_document(doc.this), pdf_page(page), o)
    if fail:
        raise fail[0]


def pdf_page(page):
    return m.pdf_page_from_fz_page(page.this) if isinstance(page.this, m.FzPage) else page.this


def to_screen(page, fitz):
    """Raw PDF units -> what the user sees, with rotation and crop (page.transformation_matrix misses some crops)."""
    c = m.FzMatrix()
    m.pdf_page_transform(pdf_page(page), m.FzRect(), c)
    return fitz.Matrix(c.a, c.b, c.c, c.d, c.e, c.f)


PAINTS = re.compile(rb"(?:^|[\s)\]>}])(?:f|F|f\*|B|B\*|b|b\*|S|s|sh|Tj|TJ|'|\"|BI|EI)(?=\s|$)")
CALLS = re.compile(rb"/([^\s/<>\[\]()]+)\s+Do(?=\s|$)")


def _form(obj, name):
    """(the named drawing in the resources of obj, or None; the list it is in)"""
    x = m.pdf_dict_gets(m.pdf_dict_gets(obj, "Resources"), "XObject")
    f = m.pdf_dict_gets(x, name.decode("latin-1"))
    return (f if m.pdf_is_stream(f) and m.pdf_to_name(m.pdf_dict_gets(f, "Subtype")) == "Form" else None), x


def _stream(obj):
    return bytes(m.fz_buffer_extract_copy(m.pdf_load_stream(obj)))


def _empty(f, deep=0):
    """True for a drawing that paints nothing any more."""
    raw = _stream(f)
    if deep > 40 or len(raw) > 200_000 or PAINTS.search(raw):
        return False
    for n in set(CALLS.findall(raw)):
        g, _ = _form(f, n)
        if g is None or not _empty(g, deep + 1):
            return False
    return True


def sweep(doc, page, unwrap=False):
    """Filtering leaves drawings behind that have become empty, and copies them again each time: twice as many after every move.
    unwrap: where all that is left is one thing that was moved before, take it out of its wrapping, or each move adds another."""
    pdf, obj = m.pdf_document_from_fz_document(doc.this), pdf_page(page).obj()
    cs = m.pdf_dict_gets(obj, "Contents")
    if not m.pdf_is_stream(cs):
        return
    old = raw = _stream(cs)
    for n in set(CALLS.findall(raw)):
        f, x = _form(obj, n)
        if f is not None and _empty(f):
            raw = re.sub(rb"/" + re.escape(n) + rb"\s+Do(?=\s|$)", b"", raw)
            m.pdf_dict_dels(x, n.decode("latin-1"))
    for _ in range(60 if unwrap else 0):
        call = CALLS.findall(raw)
        if len(call) != 1 or len(raw) > 200_000 or re.sub(rb"(?:^|\s)(?:[-+.\d]+|q|Q|cm|re|W\*?|n)(?=\s|$)", b"", CALLS.sub(b"", raw)).strip():
            break
        f, _x = _form(obj, call[0])
        if f is None or m.pdf_dict_gets(f, "Group").m_internal or not m.pdf_dict_gets(f, "Resources").m_internal:
            break
        t, b = m.pdf_dict_get_matrix(f, m.pdf_new_name("Matrix")), m.pdf_dict_get_rect(f, m.pdf_new_name("BBox"))
        head = "q %.6f %.6f %.6f %.6f %.5f %.5f cm %.4f %.4f %.4f %.4f re W n\n" % (t.a, t.b, t.c, t.d, t.e, t.f, b.x0, b.y0, b.x1 - b.x0, b.y1 - b.y0)
        inside = head.encode() + _stream(f) + b"\nQ"
        raw = CALLS.sub(lambda _: inside, raw)
        m.pdf_dict_puts(obj, "Resources", m.pdf_dict_gets(f, "Resources"))
    if raw != old:
        m.pdf_update_stream(pdf, cs, m.fz_new_buffer_from_copied_data(raw), 0)


def raw_box(page, rect, fitz):
    return (fitz.Rect(rect) * ~to_screen(page, fitz)).normalize()


def screen_box(page, box, fitz):
    return tuple((fitz.Rect(box) * to_screen(page, fitz)).normalize())


def find(fitz, doc, page, cap=6000):
    """[(kind, rect)]: pictures, and groups of lines and fills (tables, charts, logos)."""
    whole = raw_box(page, page.rect, fitz)
    area = max(1, whole.width * whole.height)
    pics, paths, n = [], [], [0]

    def look(kind, x0, y0, x1, y1):
        if kind == IMAGE:
            pics.append((x0, y0, x1, y1))
        elif kind != GLYPH:
            n[0] += 1
            if n[0] <= cap and (x1 - x0) * (y1 - y0) < area * .6:
                paths.append((x0, y0, x1, y1))
        return False
    run_filter(doc, page, look, True)
    out = []
    for b in dict.fromkeys(pics):
        r = fitz.Rect(b) & whole
        if not r.is_empty and r.width * r.height < area * .85 and min(r.width, r.height) > 3:
            out.append(("image", screen_box(page, r, fitz)))
    if n[0] <= cap:
        for r in groups(paths, max(whole.width, whole.height) / 140):
            r = fitz.Rect(r) & whole
            if min(r.width, r.height) > 8 and r.width * r.height < area * .85:
                out.append(("group", screen_box(page, r, fitz)))
    return out


def groups(rects, cell):
    """Union of boxes that touch or nearly touch, by dropping them on a grid."""
    up = list(range(len(rects)))

    def root(i):
        while up[i] != i:
            up[i] = up[up[i]]
            i = up[i]
        return i
    grid = {}
    for i, (x0, y0, x1, y1) in enumerate(rects):
        for gx in range(int(x0 // cell), int(x1 // cell) + 1):
            for gy in range(int(y0 // cell), int(y1 // cell) + 1):
                j = grid.setdefault((gx, gy), i)
                if j != i:
                    a, b = root(i), root(j)
                    if a != b:
                        up[a] = b
    box = {}
    for i, r in enumerate(rects):
        k = root(i)
        b = box.get(k)
        box[k] = r if b is None else (min(b[0], r[0]), min(b[1], r[1]), max(b[2], r[2]), max(b[3], r[3]))
    return list(box.values())


def move(fitz, doc, i, rect, to, kind="area"):
    """Move what is inside rect to the rect `to` (None: remove it). Returns False when there is nothing to take."""
    page = doc[i]
    x0, y0, x1, y1 = raw_box(page, rect, fitz)
    t = 1.2
    tally = {"full": 0, "ink": 0, "under": 0}
    # a scan has its (invisible) text layer on top of one big picture: there the picture is what has to be cut
    ghost = any(s["type"] == 3 and fitz.Rect(s["bbox"]).intersects(fitz.Rect(rect) * page.derotation_matrix) for s in page.get_texttrace()) \
        if kind == "area" and page.get_images() else False

    def full(k, a, b, c, d):
        if kind == "image":
            return k == IMAGE and abs(max(a, X0) - x0) < t and abs(max(b, Y0) - y0) < t and abs(min(c, X1) - x1) < t and abs(min(d, Y1) - y1) < t
        if k == GLYPH:                             # letters report the full line height, so their middle decides
            return x0 <= (a + c) / 2 <= x1 and y0 <= (b + d) / 2 <= y1
        if a >= x0 - t and b >= y0 - t and c <= x1 + t and d <= y1 + t:
            return True
        if k == IMAGE:                             # a cropped picture is bigger than what shows
            w, h = min(c, x1) - max(a, x0), min(d, y1) - max(b, y0)
            return w > 0 and h > 0 and w * h > .6 * (c - a) * (d - b)
        return False

    def touches(k, a, b, c, d):
        return a < x1 and c > x0 and b < y1 and d > y0
    X0, Y0, X1, Y1 = raw_box(page, page.rect, fitz)

    def count(k, a, b, c, d):
        if full(k, a, b, c, d):
            tally["full"] += 1
            tally["ink"] += k != GLYPH or not ghost
        elif k == IMAGE and touches(k, a, b, c, d):
            tally["under"] += 1
        return False
    quick = to is not None and (kind == "image" or not page.get_images(full=True))      # no scan to think about: count while copying
    if not quick:
        run_filter(doc, page, count, True)
    cut = kind == "area" and tally["under"] > 0 and not tally["ink"]
    if not quick and not tally["full"] and not cut:
        return False

    der = page.derotation_matrix
    box = (fitz.Rect(rect) * der).normalize()
    part = None
    if to is not None:
        part = fitz.open()
        part.insert_pdf(doc, from_page=i, to_page=i, annots=False, links=False, widgets=False)
        part[0].set_rotation(0)
        keep = (lambda *a: touches(*a) if a[0] == IMAGE else full(*a)) if cut else full

        def others(*a):
            k = keep(*a)
            tally["full"] += k
            return not k
        run_filter(part, part[0], others)
        if not tally["full"]:
            return False
        sweep(part, part[0], True)
    if cut:
        page.add_redact_annot(box, fill=(1, 1, 1), cross_out=False)
        page.apply_redactions(images=2, graphics=0, text=0)
    else:
        run_filter(doc, page, full)
        sweep(doc, page)
    if part:
        page = doc[i]
        pad = 0 if cut else 1.5
        new = (fitz.Rect(to) * der).normalize()
        kx, ky = new.width / max(.1, box.width), new.height / max(.1, box.height)
        clip = (box + (-pad, -pad, pad, pad)) & part[0].rect
        new = fitz.Rect(new.x0 + (clip.x0 - box.x0) * kx, new.y0 + (clip.y0 - box.y0) * ky, new.x1 + (clip.x1 - box.x1) * kx, new.y1 + (clip.y1 - box.y1) * ky)
        page.show_pdf_page(new, part, 0, clip=clip, keep_proportion=False)
    return True
