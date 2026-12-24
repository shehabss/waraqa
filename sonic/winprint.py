"""Windows printing in a separate process, so a slow driver can never freeze the window."""
import ctypes as C
import os
import traceback
from ctypes import wintypes as W

gdi, spool, user, kernel = C.windll.gdi32, C.WinDLL("winspool.drv"), C.windll.user32, C.windll.kernel32


class DEVMODE(C.Structure):
    _fields_ = [("dmDeviceName", W.WCHAR * 32), ("dmSpecVersion", W.WORD), ("dmDriverVersion", W.WORD),
                ("dmSize", W.WORD), ("dmDriverExtra", W.WORD), ("dmFields", W.DWORD),
                ("dmOrientation", C.c_short), ("dmPaperSize", C.c_short), ("dmPaperLength", C.c_short),
                ("dmPaperWidth", C.c_short), ("dmScale", C.c_short), ("dmCopies", C.c_short),
                ("dmDefaultSource", C.c_short), ("dmPrintQuality", C.c_short), ("dmColor", C.c_short),
                ("dmDuplex", C.c_short), ("dmYResolution", C.c_short), ("dmTTOption", C.c_short),
                ("dmCollate", C.c_short), ("dmFormName", W.WCHAR * 32), ("dmLogPixels", W.WORD),
                ("dmBitsPerPel", W.DWORD), ("dmPelsWidth", W.DWORD), ("dmPelsHeight", W.DWORD),
                ("dmDisplayFlags", W.DWORD), ("dmDisplayFrequency", W.DWORD), ("dmICMMethod", W.DWORD),
                ("dmICMIntent", W.DWORD), ("dmMediaType", W.DWORD), ("dmDitherType", W.DWORD),
                ("dmReserved1", W.DWORD), ("dmReserved2", W.DWORD), ("dmPanningWidth", W.DWORD),
                ("dmPanningHeight", W.DWORD)]


class PINFO4(C.Structure):
    _fields_ = [("name", W.LPWSTR), ("server", W.LPWSTR), ("attr", W.DWORD)]


class DOCINFO(C.Structure):
    _fields_ = [("cbSize", C.c_int), ("name", W.LPCWSTR), ("output", W.LPCWSTR), ("dtype", W.LPCWSTR), ("fw", W.DWORD)]


class BMIH(C.Structure):
    _fields_ = [("biSize", W.DWORD), ("biWidth", W.LONG), ("biHeight", W.LONG), ("biPlanes", W.WORD),
                ("biBitCount", W.WORD), ("biCompression", W.DWORD), ("biSizeImage", W.DWORD),
                ("x", W.LONG), ("y", W.LONG), ("used", W.DWORD), ("imp", W.DWORD), ("pal", W.DWORD * 256)]


gdi.CreateDCW.restype = W.HDC
gdi.CreateDCW.argtypes = [W.LPCWSTR, W.LPCWSTR, W.LPCWSTR, C.c_void_p]
for f, at in (("ResetDCW", [W.HDC, C.c_void_p]), ("StartDocW", [W.HDC, C.c_void_p]), ("StartPage", [W.HDC]),
              ("EndPage", [W.HDC]), ("EndDoc", [W.HDC]), ("AbortDoc", [W.HDC]), ("DeleteDC", [W.HDC]),
              ("GetDeviceCaps", [W.HDC, C.c_int]), ("SetStretchBltMode", [W.HDC, C.c_int]),
              ("StretchDIBits", [W.HDC] + [C.c_int] * 8 + [C.c_void_p, C.c_void_p, W.UINT, W.DWORD])):
    getattr(gdi, f).argtypes = at
gdi.ResetDCW.restype = W.HDC
spool.OpenPrinterW.argtypes = [W.LPCWSTR, C.POINTER(W.HANDLE), C.c_void_p]
spool.ClosePrinter.argtypes = [W.HANDLE]
spool.DocumentPropertiesW.argtypes = [W.HWND, W.HANDLE, W.LPCWSTR, C.c_void_p, C.c_void_p, W.DWORD]
spool.DocumentPropertiesW.restype = W.LONG
spool.DeviceCapabilitiesW.argtypes = [W.LPCWSTR, W.LPCWSTR, W.WORD, C.c_void_p, C.c_void_p]
spool.DeviceCapabilitiesW.restype = C.c_int


def printers():
    """Names only (level 4): answers from the registry, never contacts the printers."""
    need, n = W.DWORD(), W.DWORD()
    spool.EnumPrintersW(6, None, 4, None, 0, C.byref(need), C.byref(n))
    if not need.value:
        return [], ""
    buf = C.create_string_buffer(need.value)
    spool.EnumPrintersW(6, None, 4, buf, need, C.byref(need), C.byref(n))
    arr = C.cast(buf, C.POINTER(PINFO4))
    names = [arr[i].name for i in range(n.value)]
    size = W.DWORD(512)
    d = C.create_unicode_buffer(512)
    default = d.value if spool.GetDefaultPrinterW(d, C.byref(size)) else ""
    return sorted(names, key=str.lower), default or d.value


def devmode(name, dm=None, hwnd=None, prompt=False):
    h = W.HANDLE()
    if not spool.OpenPrinterW(name, C.byref(h), None):
        raise RuntimeError("printer offline")
    try:
        size = spool.DocumentPropertiesW(hwnd, h, name, None, None, 0)
        if size <= 0:
            raise RuntimeError("driver error")
        out = C.create_string_buffer(size + 64)
        mode = 2 | (8 if dm else 0) | (4 if prompt else 0)
        inp = C.create_string_buffer(bytes(dm), max(len(dm), size + 64)) if dm else None
        r = spool.DocumentPropertiesW(hwnd, h, name, out, inp, mode)
        if r == 2 or r < 0:
            return None
        return out.raw
    finally:
        spool.ClosePrinter(h)


def caps(name):
    def words(cap):
        n = spool.DeviceCapabilitiesW(name, None, cap, None, None)
        if n <= 0:
            return []
        b = (W.WORD * n)()
        spool.DeviceCapabilitiesW(name, None, cap, b, None)
        return list(b)
    ids = words(2)
    n = len(ids)
    papers = []
    if n:
        nb = C.create_unicode_buffer(64 * n)
        spool.DeviceCapabilitiesW(name, None, 16, nb, None)
        sz = (W.LONG * (2 * n))()
        spool.DeviceCapabilitiesW(name, None, 3, sz, None)
        for i in range(n):
            nm = C.wstring_at(C.addressof(nb) + 128 * i, 64).split("\0")[0]
            if sz[2 * i] > 0 and sz[2 * i + 1] > 0:
                papers.append((ids[i], nm, sz[2 * i] / 10, sz[2 * i + 1] / 10))
    raw = devmode(name)
    dm = DEVMODE.from_buffer_copy(raw)
    return {"papers": papers, "paper": dm.dmPaperSize, "duplex": spool.DeviceCapabilitiesW(name, None, 7, None, None) == 1,
            "color": spool.DeviceCapabilitiesW(name, None, 32, None, None) == 1, "is_color": dm.dmColor == 2,
            "dup": dm.dmDuplex, "copies": max(1, spool.DeviceCapabilitiesW(name, None, 18, None, None)),
            "devmode": raw}


def best_paper(papers, w_mm, h_mm):
    """Smallest paper that holds the page (either way round), else the largest."""
    a, b = sorted((w_mm, h_mm))
    fit = [p for p in papers if min(p[2:4]) >= a - 4 and max(p[2:4]) >= b - 4]
    if fit:
        return min(fit, key=lambda p: (round(p[2] * p[3] / 500), "transverse" in p[1].lower(), len(p[1])))
    return max(papers, key=lambda p: p[2] * p[3]) if papers else None


def print_doc(fitz, a, progress, cancelled):
    """a: file,pages,printer,devmode,papers,paper('auto' or id),orient(auto/p/l),scale(fit/actual/number),
    copies,collate,duplex,color,mode(auto/vector/image),dpi,title,output"""
    raw = bytearray(a["devmode"])
    dm = DEVMODE.from_buffer(raw)

    def sel(field, bit, v):
        setattr(dm, field, v)
        dm.dmFields |= bit
    sel("dmColor", 0x800, 2 if a["color"] else 1)
    if a.get("duplex") is not None:
        sel("dmDuplex", 0x1000, a["duplex"])
    soft = a["copies"] > 1 and a.get("max_copies", 1) < a["copies"]
    sel("dmCopies", 0x100, 1 if soft else a["copies"])
    sel("dmCollate", 0x8000, 1 if a.get("collate", True) else 0)
    doc = fitz.open(a["file"])
    import pypdfium2.raw as P
    pdf = None

    def pdfium():
        nonlocal pdf
        if pdf is None:
            P.FPDF_InitLibrary()
            pdf = P.FPDF_LoadDocument(a["file"].encode("utf-8"), None)
            P.FPDF_SetPrintMode(P.FPDF_PRINTMODE_EMF)
        return pdf

    def setup(pno):
        r = doc[pno].rect
        w, h = r.width / 72 * 25.4, r.height / 72 * 25.4
        p = best_paper(a["papers"], w, h) if a["paper"] == "auto" else next((q for q in a["papers"] if q[0] == a["paper"]), None)
        if p:
            sel("dmPaperSize", 2, p[0])
            dm.dmFields &= ~(0x4 | 0x8 | 0x10000)
        land = w > h
        if p and a["orient"] == "auto" and p[2] > p[3]:      # paper defined sideways by the driver
            land = not land
        land = {"auto": land, "p": False, "l": True}[a["orient"]]
        sel("dmOrientation", 1, 2 if land else 1)
        return devmode(a["printer"], bytes(raw)) or bytes(raw)

    def is_complex(pno):
        n = 0
        for x in doc[pno].get_contents():
            try:
                n += len(doc.xref_stream(x) or b"")
            except Exception:
                pass
        for x in doc.get_page_xobjects(pno)[:40]:
            try:
                n += len(doc.xref_stream(x[0]) or b"")
            except Exception:
                pass
        return n > 1_500_000

    cur = setup(a["pages"][0])
    hdc = gdi.CreateDCW("WINSPOOL", a["printer"], None, cur)
    if not hdc:
        raise RuntimeError("cannot open printer")
    di = DOCINFO(C.sizeof(DOCINFO), a["title"], a.get("output"), None, 0)
    if gdi.StartDocW(hdc, C.byref(di)) <= 0:
        gdi.DeleteDC(hdc)
        raise RuntimeError("cancelled" if kernel.GetLastError() == 1223 else "StartDoc failed")
    seq = list(a["pages"])
    if soft:
        seq = seq * a["copies"] if a.get("collate", True) else [p for p in seq for _ in range(a["copies"])]
    try:
        for k, pno in enumerate(seq):
            if cancelled():
                gdi.AbortDoc(hdc)
                return {"cancelled": True}
            new = setup(pno)
            if new != cur:
                gdi.ResetDCW(hdc, new)
                cur = new
            if gdi.StartPage(hdc) <= 0:
                raise RuntimeError("StartPage failed")
            cap = lambda i: gdi.GetDeviceCaps(hdc, i)
            dx, dy = cap(88), cap(90)
            pw, ph, ox, oy, full_w, full_h = cap(8), cap(10), cap(112), cap(113), cap(110), cap(111)
            r = doc[pno].rect
            w, h = r.width / 72 * dx, r.height / 72 * dy
            if a["scale"] == "fit":
                z = min(pw / w, ph / h)
            elif a["scale"] == "shrink":
                z = min(1, pw / w, ph / h)
            else:
                z = 1 if a["scale"] == "actual" else a["scale"] / 100
            tw, th = w * z, h * z
            if a["scale"] in ("fit", "shrink"):
                x, y = (pw - tw) / 2, (ph - th) / 2
            else:
                x, y = (full_w - tw) / 2 - ox, (full_h - th) / 2 - oy
            mode = a["mode"]
            if mode == "auto":
                mode = "image" if is_complex(pno) else "vector"
            if mode == "vector":
                pg = P.FPDF_LoadPage(pdfium(), pno)
                P.FPDF_RenderPage(hdc, pg, round(x), round(y), round(tw), round(th), 0,
                                  P.FPDF_ANNOT | P.FPDF_PRINTING | (0 if a["color"] else P.FPDF_GRAYSCALE))
                P.FPDF_ClosePage(pg)
            else:
                raster(fitz, doc[pno], hdc, x, y, tw, th, dx, a)
            if gdi.EndPage(hdc) <= 0:
                raise RuntimeError("EndPage failed")
            progress(k + 1, len(seq))
        gdi.EndDoc(hdc)
    except Exception:
        gdi.AbortDoc(hdc)
        raise
    finally:
        gdi.DeleteDC(hdc)
        doc.close()
        if pdf is not None:
            P.FPDF_CloseDocument(pdf)
    return {"ok": True}


def raster(fitz, page, hdc, x, y, tw, th, dx, a):
    """Send the page as picture bands. Vector-dense CAD sheets print far quicker this way."""
    zdev = tw / page.rect.width
    k = min(1, a["dpi"] / dx)
    z = zdev * k
    color = a["color"]
    fitz.TOOLS.set_aa_level(4)
    fitz.TOOLS.set_graphics_min_line_width(1)
    dl = page.get_displaylist()
    W_, H_ = max(1, round(page.rect.width * z)), max(1, round(page.rect.height * z))
    band = max(64, 48_000_000 // (W_ * (3 if color else 1)))
    gdi.SetStretchBltMode(hdc, 3)
    for y0 in range(0, H_, band):
        y1 = min(H_, y0 + band)
        pm = dl.get_pixmap(matrix=fitz.Matrix(z, z), alpha=False, colorspace=fitz.csRGB if color else fitz.csGRAY,
                           clip=fitz.Rect(0, y0 / z, page.rect.width, y1 / z))
        from PIL import Image
        md = "RGB" if color else "L"
        im = Image.frombuffer(md, (pm.width, pm.height), pm.samples_mv, "raw", md, pm.stride, 1)
        stride = (pm.width * (3 if color else 1) + 3) // 4 * 4
        data = im.tobytes("raw", "BGR" if color else "L", stride, 1)
        b = BMIH(40, pm.width, -pm.height, 1, 24 if color else 8, 0, len(data))
        if not color:
            b.used = 256
            for i in range(256):
                b.pal[i] = i * 0x10101
        d0, d1 = round(y + pm.y / k), round(y + (pm.y + pm.height) / k)
        x0, x1 = round(x + pm.x / k), round(x + (pm.x + pm.width) / k)
        gdi.StretchDIBits(hdc, x0, d0, x1 - x0, d1 - d0, 0, 0, pm.width, pm.height, data, C.byref(b), 0, 0x00CC0020)


def main(conn):
    try:
        C.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass
    fitz = None
    while True:
        try:
            m = conn.recv()
        except (EOFError, OSError):
            return
        jid = m["id"]

        def progress(i, n):
            try:
                conn.send({"id": jid, "progress": (i, n), "bin": False})
            except OSError:
                pass            # window was closed: keep printing

        def cancelled():
            return os.path.exists(m["args"]["file"] + ".cancel")
        try:
            op, a = m["job"], m["args"]
            if op == "caps":
                res = caps(a["printer"])
            elif op == "props":
                res = {"devmode": devmode(a["printer"], a["devmode"], a["hwnd"], True)}
                if res["devmode"]:
                    d = DEVMODE.from_buffer_copy(res["devmode"])
                    res.update(paper=d.dmPaperSize, dup=d.dmDuplex, is_color=d.dmColor == 2, copies=d.dmCopies)
            elif op == "print":
                if fitz is None:
                    import pymupdf as fitz
                    fitz.TOOLS.mupdf_display_errors(False)
                    fitz.TOOLS.mupdf_display_warnings(False)
                try:
                    res = print_doc(fitz, a, progress, cancelled)
                finally:
                    for f in (a["file"], a["file"] + ".cancel"):
                        if a.get("cleanup") and os.path.exists(f):
                            os.remove(f)
            conn.send({"id": jid, "res": res, "bin": False})
        except Exception as e:
            try:
                conn.send({"id": jid, "err": str(e) or type(e).__name__, "trace": traceback.format_exc(), "bin": False})
            except OSError:
                return
