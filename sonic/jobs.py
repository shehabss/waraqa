"""Long jobs (save, export, compress, compare...) in their own process."""
import os
import shutil
import stat
import time
import traceback
import zlib


from .limits import real_dpi


def _replace(tmp, dst, force=False):
    """Put the finished file in place of the old one. Another program that only looks at it does not stop us."""
    try:
        old = os.stat(dst).st_mode if os.path.exists(dst) else None
        if old is not None and not old & stat.S_IWRITE:
            if not force:
                raise RuntimeError("readonly")
            os.chmod(dst, old | stat.S_IWRITE)
        for wait in (0, .1, .2, .4, .6):
            time.sleep(wait)
            try:
                return os.replace(tmp, dst)
            except OSError:
                pass
        if old is None:
            raise RuntimeError("busy")
        _overwrite(tmp, dst)
    finally:
        if os.path.exists(tmp):
            try:
                os.remove(tmp)
            except OSError:
                pass


def _overwrite(tmp, dst):
    """The file cannot be swapped (someone holds it open, or the folder takes no new files), but it can be written into.
    The old contents are kept until the new ones are safely in."""
    with open(dst, "rb") as f:
        before = f.read()
    with open(tmp, "rb") as f:
        new = f.read()
    try:
        h = open(dst, "r+b")
    except OSError:
        raise RuntimeError("busy")
    with h:
        try:
            _fill(h, new)
        except OSError:
            _fill(h, before)
            raise RuntimeError("busy")


def _fill(h, data):
    h.seek(0)
    h.write(data)
    h.truncate()
    h.flush()
    os.fsync(h.fileno())


def tight(fitz, d):
    """How to save without carrying anything twice. Equal fonts and pictures become one, which is what makes a file grow when
    pages of another file are added. Comments and page drawings that happen to be equal stay separate: changing one must not change the other."""
    n = d.xref_length()
    marks, seen, forms = [], set(), {}
    if n > 60000:
        return {"garbage": 1, "deflate": True, "use_objstms": 1}
    for page in d:
        for x, kind, _ in page.annot_xrefs():
            k = kind, d.xref_get_key(x, "Rect")[1]
            marks.append(x) if k in seen else seen.add(k)
        if len(seen) + len(marks) > 3000:
            return {"garbage": 1, "deflate": True, "use_objstms": 1}
    for i, x in enumerate(marks):
        d.xref_set_key(x, "NM", f"(wq{i}-{x})")
    own = {x for page in d for x in page.get_contents()}
    own.update(x for x in range(1, n) if d.xref_is_stream(x) and d.xref_get_key(x, "Subtype")[1] == "/Form")
    for x in own:
        forms.setdefault(d.xref_get_key(x, "Length")[1], []).append(x)
    for same in forms.values():
        if len(same) > 1:
            got = set()
            for x in same:
                h = zlib.crc32(d.xref_stream_raw(x) or b"")
                h in got and d.xref_set_key(x, "WaraqaCopy", str(x))
                got.add(h)
    return {"garbage": 4, "deflate": True, "use_objstms": 1}


def _enc_args(fitz, enc):
    if not enc:
        return {"encryption": fitz.PDF_ENCRYPT_NONE}
    user, owner, perms = enc
    return {"encryption": fitz.PDF_ENCRYPT_AES_256, "user_pw": user or "", "owner_pw": owner or user or "",
            "permissions": perms}


def save(fitz, a, progress):
    dst = a["dst"]
    d = fitz.open(a["file"])
    how = dict(tight(fitz, d), **_enc_args(fitz, a.get("enc")))
    tmp = dst + ".waraqa.tmp"
    try:
        d.save(tmp, **how)
    except Exception:
        if os.path.exists(tmp):
            os.remove(tmp)
        tmp = a["file"] + ".out.tmp"                # a folder that takes no new files
        d.save(tmp, **how)
    d.close()
    # never replace the user's file with something that does not open
    c = fitz.open(tmp, filetype="pdf")
    if c.needs_pass and a.get("enc"):
        c.authenticate(a["enc"][0] or a["enc"][1])
    n = c.page_count
    c.close()
    if n != a["pages"]:
        os.remove(tmp)
        raise RuntimeError("verification failed")
    _replace(tmp, dst, a.get("force", False))
    return {"dst": dst, "size": os.path.getsize(dst)}


def extract(fitz, a, progress):
    d = fitz.open(a["file"])
    if a.get("each"):
        base = os.path.splitext(a["dst"])[0]
        out = []
        for k, i in enumerate(a["pages"]):
            o = fitz.open()
            o.insert_pdf(d, from_page=i, to_page=i)
            p = f"{base}_{i + 1:03d}.pdf"
            o.save(p, **tight(fitz, o))
            out.append(p)
            progress(k + 1, len(a["pages"]))
        return {"dst": os.path.dirname(a["dst"]), "count": len(out)}
    o = fitz.open()
    for k, i in enumerate(a["pages"]):
        o.insert_pdf(d, from_page=i, to_page=i, final=k == len(a["pages"]) - 1)
        progress(k + 1, len(a["pages"]))
    o.save(a["dst"], **tight(fitz, o))
    return {"dst": a["dst"]}


def merge(fitz, a, progress):
    o = fitz.open()
    toc = []
    for k, p in enumerate(a["paths"]):
        s = fitz.open(p)
        if s.needs_pass:
            raise RuntimeError("password: " + os.path.basename(p))
        if a.get("printing") and s.is_pdf and not s.permissions & fitz.PDF_PERM_PRINT:
            raise RuntimeError("no-print: " + os.path.basename(p))
        if not s.is_pdf:
            s = fitz.open(stream=s.convert_to_pdf())
        at = o.page_count
        toc.append([1, os.path.splitext(os.path.basename(p))[0], at + 1])
        toc += [[l + 1, t, pg + at] for l, t, pg in s.get_toc() if pg > 0]
        o.insert_pdf(s)
        progress(k + 1, len(a["paths"]))
    if len(a["paths"]) > 1:
        o.set_toc(toc)
    o.save(a["dst"], **tight(fitz, o))
    return {"dst": a["dst"]}


def _new(path):
    """A name nobody uses yet: "x.pdf", "x (2).pdf"... Nothing already there is ever written over."""
    base, ext = os.path.splitext(path)
    n = 2
    while os.path.exists(path):
        path, n = f"{base} ({n}){ext}", n + 1
    return path


def menu(fitz, a, progress):
    """From the right click on files: the same thing done to each of them. One that fails does not stop the others."""
    made, bad, sizes, lowered, count, files = [], [], [0, 0], False, 0, a["files"]
    for k, f in enumerate(files):
        name = os.path.basename(f)
        stem = os.path.join(a["folder"] or os.path.dirname(f), os.path.splitext(name)[0])
        dst = ""
        progress(k, len(files))
        try:
            with fitz.open(f) as d:
                if d.needs_pass:
                    raise RuntimeError("password")
                n = d.page_count
                if a["verb"] == "each":
                    dst = _new(stem + ".pdf")
                    with fitz.open(stream=d.convert_to_pdf()) as o:
                        o.save(dst, garbage=3, deflate=True)
            if a["verb"] == "pics":
                if n > 1:                                # many pages: a folder of their own, not a hundred files among the others
                    dst = _new(stem)
                    os.mkdir(dst)
                    to, one = dst, os.path.basename(stem)
                else:
                    dst = _new(f"{stem}.{a['fmt']}")
                    to, one = os.path.dirname(dst), os.path.splitext(os.path.basename(dst))[0]
                r = export_images(fitz, {"file": f, "pages": range(n), "dpi": a["dpi"], "fmt": a["fmt"], "folder": to, "name": one, "number": n > 1},
                                  lambda i, m: progress(k * 1000 + i * 1000 // m, len(files) * 1000) if len(files) > 1 else progress(i, m))
                count += n
                lowered = min(lowered or r["lowered"], r["lowered"]) if r["lowered"] else lowered
                made.append(r["dst"])
                continue
            if a["verb"] == "small":
                dst = _new(stem + a["tail"] + ".pdf")
                r = compress(fitz, {"file": f, "dst": dst, "level": a["level"], "before": os.path.getsize(f)}, progress)
                sizes = [sizes[0] + r["before"], sizes[1] + r["after"]]
            made.append(dst)
            count += 1
        except Exception as e:
            traceback.print_exc()
            bad.append((name, str(e)))
            try:                                         # only what this very step had begun
                if os.path.isdir(dst):
                    shutil.rmtree(dst)
                elif dst and os.path.exists(dst):
                    os.remove(dst)
            except OSError:
                pass
    progress(len(files), len(files))
    return {"made": made, "bad": bad, "count": count, "lowered": lowered, "sizes": sizes if a["verb"] == "small" and made else None}


def compress(fitz, a, progress):
    d = fitz.open(a["file"])
    before = a["before"]
    dpi, q = {"high": (220, 85), "medium": (150, 70), "low": (100, 50)}[a["level"]]
    try:
        d.rewrite_images(dpi_threshold=int(dpi * 1.15), dpi_target=dpi, quality=q)
    except Exception:
        traceback.print_exc()
    try:
        d.subset_fonts()
    except Exception:
        pass
    d.save(a["dst"], garbage=4, deflate=True, clean=False, use_objstms=1)
    return {"dst": a["dst"], "before": before, "after": os.path.getsize(a["dst"])}


STRIP = 24e6                                              # pixels drawn at once: far above it MuPDF gives up on a page ("Overly large image") and leaves it white


def draw(fitz, page, z, gray, clip):
    """A pixmap that is whole: MuPDF only notes a limit it ran into and hands back what it has, so its notes are read."""
    fitz.TOOLS.mupdf_warnings()
    pm = page.get_pixmap(matrix=fitz.Matrix(z, z), colorspace=fitz.csGRAY if gray else fitz.csRGB, alpha=False, clip=clip)
    said = fitz.TOOLS.mupdf_warnings()
    return None if "limit error" in said or "malloc" in said else pm


def _band(a):
    """Render rows y0..y1 of a page straight into shared memory (runs in a helper process)."""
    import pymupdf as fitz
    from multiprocessing import shared_memory
    file, i, z, gray, y0, y1, X, Y, W, n, name, x0, x1 = a
    m = shared_memory.SharedMemory(name=name)
    fitz.TOOLS.set_graphics_min_line_width(1)
    page = fitz.open(file)[i]
    step, y = max(64, int(STRIP // W)), y0
    try:
        while y < y1:
            e = min(y1, y + step)
            pm = draw(fitz, page, z, gray, fitz.Rect(x0, y / z, x1, e / z))
            if pm is None:
                if step <= 64:
                    raise RuntimeError("too-big")
                step = max(64, step // 4)
                continue
            src, dx = pm.samples_mv, max(0, pm.x - X)
            w, skip = min(W - dx, pm.width) * n, max(0, X - pm.x) * n
            w = min(w, pm.stride - skip)
            for r in range(pm.height):
                if y <= pm.y + r < e:
                    o = ((pm.y + r - Y) * W + dx) * n
                    m.buf[o:o + w] = src[r * pm.stride + skip:r * pm.stride + skip + w]
            del src, pm
            y = e
    finally:
        m.close()


def heavy_image(fitz, file, i, rect, z, gray):
    """Split one dense or very large sheet between CPU cores. Returns a PIL image."""
    import multiprocessing as mp
    from multiprocessing import shared_memory

    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    r = (rect * fitz.Matrix(z, z)).irect
    W, H, n = r.width, r.height, 1 if gray else 3
    m = shared_memory.SharedMemory(create=True, size=W * H * n)
    try:
        k = min(5, max(2, (os.cpu_count() or 4) // 2))
        ys = [r.y0 + H * j // k for j in range(k + 1)]
        with mp.get_context("spawn").Pool(k) as pool:
            pool.map(_band, [(file, i, z, gray, ys[j], ys[j + 1], r.x0, r.y0, W, n, m.name, rect.x0, rect.x1) for j in range(k)])
        view = m.buf[:W * H * n]
        im = Image.frombytes("L" if gray else "RGB", (W, H), view)
        view.release()
        return im
    finally:
        m.close()
        m.unlink()


def export_images(fitz, a, progress):
    """a: file, pages, dpi, fmt png/jpg/tif, gray, folder, name, clip"""
    d = fitz.open(a["file"])
    dpi, fmt, gray = a["dpi"], a["fmt"], bool(a.get("gray"))
    fitz.TOOLS.set_aa_level(8)
    out, lowered = [], False
    for k, i in enumerate(a["pages"]):
        page = d[i]
        r = fitz.Rect(a["clip"]) & page.rect if a.get("clip") else page.rect
        use = real_dpi(r.width, r.height, dpi, gray)
        if use < dpi:
            lowered = min(lowered or use, use)
        name = a["name"] + (f"_{i + 1:0{len(str(d.page_count))}d}" if a.get("number", True) else "")
        p = os.path.join(a["folder"], f"{name}.{fmt}")
        if fmt == "jpg" and max(r.width, r.height) * use / 72 > 65000:
            raise RuntimeError("jpg-too-big")
        px = r.width * r.height * (use / 72) ** 2
        heavy = px > 2 * STRIP
        if not heavy and px > 12e6 and not a.get("clip"):
            t = time.perf_counter()
            page.get_displaylist()
            heavy = time.perf_counter() - t > .12
        pm = None if heavy else draw(fitz, page, use / 72, gray, r if a.get("clip") else None)
        if pm is None:
            im = heavy_image(fitz, a["file"], i, r, use / 72, gray)
            opt = {"png": {"compress_level": 1}, "jpg": {"quality": 95, "subsampling": 0}, "tif": {"compression": "tiff_lzw"}}[fmt]
            im.save(p, dpi=(use, use), **opt)
            out.append((p, im.width, im.height))
            del im
            progress(k + 1, len(a["pages"]))
            continue
        pm.set_dpi(use, use)
        if fmt == "jpg":
            pm.save(p, jpg_quality=95)
        elif fmt == "tif":
            from PIL import Image
            Image.MAX_IMAGE_PIXELS = None
            Image.frombuffer("L" if pm.n == 1 else "RGB", (pm.width, pm.height), pm.samples_mv, "raw",
                             "L" if pm.n == 1 else "RGB", pm.stride, 1).save(p, compression="tiff_lzw", dpi=(use, use))
        else:
            pm.save(p)
        out.append((p, pm.width, pm.height))
        del pm
        progress(k + 1, len(a["pages"]))
    return {"files": out, "lowered": lowered, "dst": out[0][0] if out else ""}


def to_text(fitz, a, progress):
    from .textutil import clean, is_rtl
    d = fitz.open(a["file"])
    with open(a["dst"], "w", encoding="utf-8-sig") as f:
        for i in range(d.page_count):
            t = clean(d[i].get_text(sort=False))
            if is_rtl(t):                                 # Arabic next to numbers: put every line in the order it is read in
                from .render_worker import page_text
                t = "\n".join(q["text"] for q in page_text(fitz, d, i)[2])
            f.write(t + "\n\n")
            progress(i + 1, d.page_count)
    return {"dst": a["dst"]}


def compare(fitz, a, progress):
    """Overlay two revisions: removed = red, added = blue, same = grey."""
    from io import BytesIO

    from PIL import Image, ImageChops
    Image.MAX_IMAGE_PIXELS = None
    A, B = fitz.open(a["old"]), fitz.open(a["file"])
    if A.needs_pass:
        raise RuntimeError("password")
    out = fitz.open()
    n = max(A.page_count, B.page_count)
    changed = []
    for i in range(n):
        R = B[i].rect if i < B.page_count else A[i].rect
        dpi = min(200, (28e6 / (R.width * R.height)) ** .5 * 72)
        z = dpi / 72
        W, H = round(R.width * z), round(R.height * z)

        def gray(d):
            if i >= d.page_count:
                return Image.new("L", (W, H), 255)
            pr = d[i].rect
            pm = d[i].get_pixmap(matrix=fitz.Matrix(W / pr.width, H / pr.height), colorspace=fitz.csGRAY, alpha=False)
            im = Image.frombytes("L", (pm.width, pm.height), pm.samples)
            return im if im.size == (W, H) else im.resize((W, H))
        x, y = gray(A), gray(B)
        diff = ImageChops.difference(x, y).point(lambda v: 255 if v > 90 else 0)
        if diff.getbbox():
            changed.append(i + 1)
        # ink only in old -> red, ink only in new -> blue, ink in both -> grey
        both = ImageChops.lighter(x, y).point(lambda v: 140 + v * 115 // 255)
        r = ImageChops.darker(both, y.point(lambda v: v))
        b = ImageChops.darker(both, x.point(lambda v: v))
        g = ImageChops.darker(r, b)
        common = ImageChops.lighter(x, y).point(lambda v: 0 if v > 128 else 255)
        im = Image.merge("RGB", (r, g, b))
        im.paste((150, 150, 150), mask=common)
        bio = BytesIO()
        im.save(bio, "PNG", compress_level=3)
        pg = out.new_page(width=R.width, height=R.height)
        pg.insert_image(pg.rect, stream=bio.getvalue())
        progress(i + 1, n)
    out.save(a["dst"], deflate=False)
    return {"dst": a["dst"], "changed": changed}


def read_words(fitz, a, progress):
    from .ocr import words
    return words(fitz, a, progress)


JOBS = {f.__name__: f for f in (save, extract, merge, menu, compress, export_images, to_text, compare, read_words)}


def main(conn):
    import warnings
    warnings.simplefilter("ignore")
    import pymupdf as fitz
    fitz.TOOLS.mupdf_display_errors(False)
    fitz.TOOLS.mupdf_display_warnings(False)
    fitz.TOOLS.set_graphics_min_line_width(1)            # same line thickness as on screen
    while True:
        try:
            m = conn.recv()
        except (EOFError, OSError):
            return
        jid = m["id"]

        def progress(i, n):
            conn.send({"id": jid, "progress": (i, n), "bin": False})
        try:
            conn.send({"id": jid, "res": JOBS[m["job"]](fitz, m["args"], progress), "bin": False})
        except Exception as e:
            conn.send({"id": jid, "err": str(e) or type(e).__name__, "trace": traceback.format_exc(), "bin": False})
