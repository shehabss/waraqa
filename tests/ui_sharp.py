# what is on screen at rest must be the exact drawing (thin lines at least one pixel), at every zoom; FILE=pdf PAGE=n AT=x,y
import pymupdf as fitz
from PySide6.QtGui import QImage
from PIL import Image, ImageChops, ImageStat
F = os.environ.get("FILE", S + "/cad.pdf"); N = int(os.environ.get("PAGE", 0)); fitz.TOOLS.mupdf_display_errors(False)
w.open_files([F]); until(lambda: v().pages and v().cache[v().pages[0].uid].base, 15); v().goto(N); until(lambda: v().cache[v().pages[N].uid].base is not None, 15)
pg = v().pages[N]; c = lambda: v().cache[pg.uid]; dl = fitz.open(F)[N].get_displaylist(); fitz.TOOLS.set_graphics_min_line_width(1); fitz.TOOLS.set_aa_level(8)
X, Y = [float(k) for k in os.environ.get("AT", f"{pg.w / 2},{pg.h / 2}").split(",")]
def sharp():
    s = v().zoom * v().dpr(); t = v()._tiles(N, s)
    return not v().settle.isActive() and (all(k in c().tiles for k, _ in t) if t else abs(c().base_s - s) < 1e-6)
def pil(im): im = im.convertToFormat(QImage.Format_RGB888); return Image.frombuffer("RGB", (im.width(), im.height()), bytes(im.constBits()), "raw", "RGB", im.bytesPerLine(), 1)
worst = 0
for z in (1, 1.5, 2.2, 2.6, 4, 9, 20):
    v().set_zoom(z); app.processEvents(); q = v().page_rect(N); v().verticalScrollBar().setValue(int(v().verticalScrollBar().value() + q.y() + Y * z - 300)); v().horizontalScrollBar().setValue(int(v().horizontalScrollBar().value() + q.x() + X * z - 500))
    t = time.perf_counter(); ok = until(sharp, 12); t = time.perf_counter() - t; worst = max(worst, t); wait(.05)
    s = z * v().dpr(); q = v().page_rect(N); x, y = X * z - 150, Y * z - 150; got = pil(v().viewport().grab().toImage())
    a, b = round(q.x() + round(x)), round(q.y() + round(y)); got = got.crop((a, b, a + 300, b + 300)); x, y = round(x), round(y)
    pm = dl.get_pixmap(matrix=fitz.Matrix(z, z), alpha=False, clip=fitz.Rect(x / z, y / z, (x + 300) / z, (y + 300) / z)); ref = Image.frombytes("RGB", (pm.width, pm.height), pm.samples).crop((0, 0, 300, 300))
    d = sum(ImageStat.Stat(ImageChops.difference(got, ref)).mean) / 3; check(f"zoom {z} exact", ok and d < 2.5, round(d, 2)); print(f"zoom {z}: sharp after {t:.2f}s, difference {d:.2f}")
    if z == 9: got.save(O + "/sharp_got.png"); ref.save(O + "/sharp_ref.png")
print(f"slowest {worst:.2f}s")
