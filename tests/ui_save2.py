# the saving bar, pasted pictures that stay, the page list's glide
import json, os, time, pymupdf as fitz
from PySide6.QtGui import QImage, QColor, QWheelEvent
from PySide6.QtCore import QPoint, QPointF
from PySide6.QtWidgets import QApplication
from sonic import theme
f = O + "/save2.pdf"; d = fitz.open()
for i in range(40): d.new_page().insert_text((72, 100), f"page {i + 1}", fontsize=30)
d.save(f); w.open_files([f]); check("open", until(lambda: v().pages and v().cache[v().pages[0].uid].base is not None))
t = w.tab(); u = v().pages[0].uid
for n, c in (("t1", "#D02020"), ("t2", "#2040C0"), ("t3", "#108040")): im = QImage(300, 120, QImage.Format_RGB32); im.fill(QColor(c)); im.save(f"{O}/{n}.png")
got = []; ids = lambda: {i["xref"]: i for i in v().cache[u].items}
def seen(x, y):
    im = w.grab().toImage(); q = v().viewport().mapTo(w, P(0, x, y)); k = im.devicePixelRatio(); return im.pixelColor(int(q.x() * k), int(q.y() * k)).name()
def add(n, y): t.op("add_image", lambda r: got.append(r["xref"]), uid=u, rect=(60, y, 260, y + 80), path=f"{O}/{n}.png"); until(lambda: len(ids()) == len(got) and got, 5); wait(.3)
add("t1", 150); v().select_annot((u, got[0]))
t.op("set_annot_rect", uid=u, xref=got[0], rect=(200, 150, 400, 230)); wait(.4); add("t2", 260); add("t3", 370)
v().select_annot(None) if hasattr(v(), "select_annot") else None; wait(.3); c = [seen(300, 190), seen(160, 300), seen(160, 410)]
check("three pasted tables all stay, in their colours", c == ["#d02020", "#2040c0", "#108040"], c); w.grab().save(O + "/save2_a.png")
# saving
chip = w.savew; check("no bar before", not chip.isVisible())
real = os.path.getsize; t.save(); check("saved says so", until(lambda: chip.isVisible() and "اتحفظ" in chip.l.text() or "Saved" in chip.l.text(), 6), chip.l.text()); wait(.4); w.grab().save(O + "/save2_b.png")
check("beside the zoom box", abs(chip.geometry().right() - w.zoomw.geometry().right()) <= 1 and not chip.geometry().intersects(w.zoomw.geometry()))
check("gone after two seconds", until(lambda: not chip.isVisible(), 4)); check("three are in the file", len(list(fitz.open(f)[0].annots())) == 3)
t.save(); check("nothing new: says so", until(lambda: chip.isVisible() and chip.ok, 5), chip.l.text()); until(lambda: not chip.isVisible(), 4)
# a slow one
chip.begin(f, 1 << 20); n = []
for k in range(8): open(f + ".waraqa.tmp", "ab").write(b"x" * (1 << 17)); wait(.12); n.append(chip.part)
w.grab().save(O + "/save2_c.png"); check("the bar only grows, and is never full early", n == sorted(n) and .5 < n[-1] <= .95 and "%" in chip.l.text(), n); os.remove(f + ".waraqa.tmp"); chip.stop(); check("a failed one leaves nothing", not chip.isVisible())
# the page list
if not w.side.isVisible(): w.toggle_side()
wait(.6); L = w.side.list; b = L.verticalScrollBar(); b.setValue(0)
def notch(y): p = QPointF(L.viewport().rect().center()); QApplication.sendEvent(L.viewport(), QWheelEvent(p, L.viewport().mapToGlobal(p), QPoint(), QPoint(0, y), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False))
notch(-120); s = []
for k in range(20): wait(.016); s.append(b.value())
check("one notch glides", s == sorted(s) and len(set(s)) >= 5 and s[-1] == 108, s)
for k in range(5): notch(-120); wait(.03)
wait(.4); check("fast notches add up", b.value() == 648, b.value()); notch(120); wait(.05); L.pick([20], True); y = b.value(); wait(.3); check("going to a page wins", b.value() == y and L.box(20).top() < L.viewport().height())
st.setValue("motion", "0"); b.setValue(0); notch(-120); check("motion off: at once", b.value() == 108); st.setValue("motion", "1")
b.setValue(0); w.grab().save(O + "/save2_d.png")
