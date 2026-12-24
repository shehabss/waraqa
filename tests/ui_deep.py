# very deep zoom: the exact drawing, quick, the number readable, own comments sharp, typing works
import pymupdf as fitz
from PySide6.QtGui import QImage, QFontMetrics
from PIL import Image, ImageChops, ImageStat
from sonic.view import ZOOM_MAX
F = os.environ.get("FILE", S + "/cad.pdf"); fitz.TOOLS.mupdf_display_errors(False)
w.open_files([F]); until(lambda: w.tab().ready and v().pages and v().cache[v().pages[0].uid].base, 20); until(lambda: v().cache[v().pages[0].uid].hq_ck or not v().cache[v().pages[0].uid].heavy, 10)
pg = v().pages[0]; c = lambda: v().cache[pg.uid]; dl = fitz.open(F)[0].get_displaylist(); fitz.TOOLS.set_graphics_min_line_width(1); fitz.TOOLS.set_aa_level(8)
def sharp():
    t = v()._tiles(0, v().zoom * v().dpr()); return not v().settle.isActive() and bool(t) and all(k in c().tiles for k, _ in t)
def go(X, Y, z):
    v().set_zoom(z); q = v().page_rect(0); vb, hb = v().verticalScrollBar(), v().horizontalScrollBar()
    vb.setValue(round(vb.value() + q.y() + Y * z - 400)); hb.setValue(round(hb.value() + q.x() + X * z - 600))
def pil(im): im = im.convertToFormat(QImage.Format_RGB888); return Image.frombuffer("RGB", (im.width(), im.height()), bytes(im.constBits()), "raw", "RGB", im.bytesPerLine(), 1)
def got(): return pil(v().viewport().grab().toImage())
worst = 0
for X, Y in ((pg.w * .9, pg.h * .93), (pg.w * .5, pg.h * .5)):
    for z in (40, 90, 180, ZOOM_MAX):
        t = time.perf_counter(); go(X, Y, z); ok = until(sharp, 12); t = time.perf_counter() - t; worst = max(worst, t); wait(.05)
        q = v().page_rect(0); x, y = round(-q.x()) + 500, round(-q.y()) + 300
        pm = dl.get_pixmap(matrix=fitz.Matrix(z, 0, 0, z, -x, -y), alpha=False, clip=fitz.Rect(x / z, y / z, (x + 300) / z, (y + 300) / z)); ref = Image.frombytes("RGB", (pm.width, pm.height), pm.samples).crop((-pm.x, -pm.y, 300 - pm.x, 300 - pm.y))
        d = sum(ImageStat.Stat(ImageChops.difference(got().crop((500, 300, 800, 600)), ref)).mean) / 3; check(f"{w.zoomb.text()} exact", ok and d < 2.5, (ok, round(d, 2))); print(f"  {w.zoomb.text()}: sharp after {t:.2f}s, difference {d:.2f}")
check("quick", worst < .8, worst)
v().set_zoom(9999); check("stops at 20000%", w.zoomb.text() == "20000%", w.zoomb.text()); wait(.1); shot("deep_bar")
def fits(): return w.zoomb.width() >= w.zoomb.sizeHint().width() and w.zoomw.width() >= w.zoomw.sizeHint().width() and w.zoomw.geometry().right() < w.stage.width()
check("number has room", fits(), (w.zoomb.width(), w.zoomb.sizeHint().width())); at = w.zoomb.geometry(); v().set_zoom(1); wait(.05); check("buttons stay put", at == w.zoomb.geometry())
# wheel in and out over one spot: it stays under the mouse
v().fit("page"); wait(.2); spot = QPointF(900, 330); i, a = v().at(spot); n = 0
while v().zoom < ZOOM_MAX - .01 and n < 60: v().set_zoom(v().zoom * 1.0017 ** 120, spot); app.processEvents(); n += 1
b = v().at(spot)[1]; check("spot kept all the way in", abs(a[0] - b[0]) * v().zoom < 3 and abs(a[1] - b[1]) * v().zoom < 3, (a, b)); print("  wheel notches from whole page to the end:", n)
slow = 0
for k in range(24): v().set_zoom(v().zoom / 1.0017 ** 120, spot); t = time.perf_counter(); v().viewport().repaint(); slow = max(slow, time.perf_counter() - t); wait(.03)
print(f"  slowest frame on the way out {slow * 1000:.0f} ms"); check("smooth on the way out", slow < .08, slow)
# own comments: sharp where one looks, also after scrolling along them
def ask(k, **a): r = []; w.tab().op(k, lambda x: r.append(x), **a); until(lambda: r, 10); until(lambda: c().ov_fly is None and c().ov_key and c().ov_key[0] == v().pages[0].ov, 5)
X, Y = pg.w * .42, pg.h * .5
ask("add_text", uid=pg.uid, pt=(X, Y), text="WARAQA deep zoom ورقة", style=dict(family="Segoe UI", size=14, color=(1, 0, 0), bold=False, italic=False))
def edge(): im = got().crop((0, 60, 1000, 700)); p = im.convert("L").tobytes(); W = im.width; return max(abs(p[k] - p[k + 1]) for k in range(len(p) - 1) if k % W != W - 1)
it = c().items[-1]; r = it["rect"]; z = ZOOM_MAX
go(r[0] + 6, (r[1] + r[3]) / 2, z); until(lambda: sharp() and c().ov_fly is None and c().items[-1].get("part"), 8); wait(.1); shot("deep_text")
p = c().items[-1].get("part"); check("comment sharp", p and abs(p["s"] - z * v().dpr()) < 1e-6, p and p["s"])
hb = v().horizontalScrollBar()
for k in range(12): hb.setValue(hb.value() + 700); app.processEvents(); wait(.02)
until(lambda: c().ov_fly is None, 5); wait(.1); q = v().page_rect(0); left = -q.x() / z; right = left + v().viewport().width() / z; p = c().items[-1].get("part")
check("sharp after scrolling along", p and p["x"] <= max(left, r[0]) + .1 and p["x"] + p["w"] / p["s"] >= min(right, r[2]) - .1, p and (p["x"], p["w"] / p["s"], left, right, r)); shot("deep_text2")
wait(.3); check("no endless asking", c().ov_fly is None)
v().select_annot((pg.uid, c().items[-1]["xref"])); t = time.perf_counter(); v().viewport().repaint(); t = time.perf_counter() - t; check("selected comment paints quickly", t < .06, t); v().select_annot(None)
# typing far zoomed in
w.set_tool("text"); go(pg.w * .3, pg.h * .3, z); until(sharp, 8); n = len(c().items); QTest.mouseClick(v().viewport(), Qt.LeftButton, Qt.NoModifier, QPoint(300, 300)); until(lambda: v().editor, 3); check("box opens", v().editor is not None)
if v().editor: v().editor.setPlainText("a longer note typed very far in"); wait(.1); t = time.perf_counter(); v().editor.finish(); t = time.perf_counter() - t; check("typing ends quickly", t < .5, t); until(lambda: len(c().items) > n, 8); check("note is there", len(c().items) > n)
wait(.3); shot("deep_typed"); w.set_tool("select")
# thousands of huge sheets: the scroll bar has a limit, so the zoom stops earlier instead of failing
d = fitz.open(); [d.new_page(width=2384, height=3370) for _ in range(3000)]; d.save(S + "/many_a0.pdf"); d.close()
w.open_files([S + "/many_a0.pdf"]); until(lambda: w.tab().ready and v().pages and len(v().pages) == 3000, 15); v().goto(2990); v().set_zoom(9999); wait(.2)
check("3000 big sheets zoom far too", v().zoom > 150 and v().verticalScrollBar().maximum() > 1.8e9 and v().cur >= 2989, (v().zoom, v().cur)); check("number still fits", fits()); v().goto(2999); wait(.1); check("last page reached", v().cur == 2999, v().cur)
w.set_flow("single"); v().set_zoom(9999); wait(.05); shot("deep_single"); check("one page at a time goes to the end", w.zoomb.text() == "20000%" and fits(), (w.zoomb.text(), w.zoomw.width(), w.zoomw.sizeHint().width())); w.set_flow("scroll"); wait(.1); check("back to continuous", v().verticalScrollBar().maximum() > 0)
