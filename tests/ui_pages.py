# the small pages: size, dragging far, into another file, another window. ui_probe.py OUT pages [lang=en]
import pymupdf
from PySide6.QtCore import QEvent
from PySide6.QtGui import QMouseEvent, QWheelEvent
W = O + "/pg_" + st.value("lang", "ar"); os.makedirs(W, exist_ok=True)
for n, k in (("a", 60), ("b", 5), ("c", 3)):
    d = pymupdf.open()
    for i in range(k):
        p = d.new_page(width=842 if i % 7 == 3 else 595, height=595 if i % 7 == 3 else 842); p.insert_text((60, 300), f"{n}{i + 1}", fontsize=150)
        i or n != "b" or p.add_rect_annot((50, 400, 200, 500))
    d.save(f"{W}/{n}.pdf"); d.close()
from PySide6.QtWidgets import QApplication
QApplication.topLevelAt = staticmethod(lambda g: next((m for m in sorted(w.hub.windows, key=lambda m: m is not w.hub.last) if m.isVisible() and m.geometry().contains(g)), None))     # other programs may cover the test
w.look(); w.resize(1300, 850); w.move(40, 30); w.open_files([f"{W}/{n}.pdf" for n in "abc"]); A_, B, C = w.docs; H = w.hub
check("open", until(lambda: all(t.ready for t in w.docs))); w.tabs.setCurrentIndex(0); w.toggle_side(); s = w.side; L = s.list
def names(t):
    r = []; t.snapshot(r.append); until(lambda: r, 8); d = pymupdf.open(r[0]["file"]); return [p.get_text().split()[0] for p in d]
def ev(x, kind, g, btn=Qt.LeftButton, held=Qt.LeftButton, mod=Qt.NoModifier): app.sendEvent(x, QMouseEvent(kind, QPointF(x.mapFromGlobal(g)), QPointF(g), btn, held, mod))
def spot(l, i, k=.5): b = l.box(i); return l.viewport().mapToGlobal(QPoint(b.center().x(), round(b.top() + b.height() * k)))
def pull(l, i, stops, mod=Qt.NoModifier, end=True):
    a = spot(l, i); vp = l.viewport(); ev(vp, QEvent.MouseButtonPress, a); g = a
    for to in stops:
        if callable(to): to(); continue
        for k in range(1, 7): ev(vp, QEvent.MouseMove, g + (to - g) * k / 6, Qt.NoButton, mod=mod); app.processEvents()
        g = to
    if end: ev(vp, QEvent.MouseButtonRelease, g, Qt.LeftButton, Qt.NoButton, mod); app.processEvents(); wait(.15)
def drawn(l, t): return until(lambda: all((x := t.thumbs.get(t.view.pages[i].uid)) and x[2] >= l.page_w() * l.devicePixelRatioF() for i in range(*l.span())), 10)
check("drawn", drawn(L, A_)); base = L.page_w(); w0 = s.width()
# size: the edge, the buttons, the wheel
g = s.grip.mapToGlobal(QPoint(3, 300)); far = g + QPoint(-260 if s.isRightToLeft() else 260, 0)
ev(s.grip, QEvent.MouseButtonPress, g); [ev(s.grip, QEvent.MouseMove, g + (far - g) * k / 8, Qt.NoButton) or app.processEvents() for k in range(1, 9)]; ev(s.grip, QEvent.MouseButtonRelease, far, Qt.LeftButton, Qt.NoButton); wait(.1)
check("edge makes it larger", s.width() == w0 + 260 and L.page_w() == base + 260, (w0, s.width(), base, L.page_w())); check("drawn sharp again", drawn(L, A_)); w.grab().save(f"{O}/pg_big.png")
check("remembered", int(st.value("sidew")) == round((w0 + 260) / theme.U) if (theme := A.theme) else 0)
s.less.click(); s.less.click(); wait(.1); check("three beside each other", L.cols == 3 and L.box(0).y() == L.box(2).y() < L.box(3).y(), [L.box(i) for i in range(4)]); drawn(L, A_); w.grab().save(f"{O}/pg_three.png")
row, line = L.gap(L.viewport().mapFromGlobal(spot(L, 4))); check("gap in a row", row in (4, 5) and line.height() > line.width(), (row, line))
def wheel(d): p = QPointF(60, 200); app.sendEvent(L.viewport(), QWheelEvent(p, QPointF(L.viewport().mapToGlobal(p.toPoint())), QPoint(), QPoint(0, d), Qt.NoButton, Qt.ControlModifier, Qt.NoScrollPhase, False))
wheel(120); check("ctrl + wheel", L.cols == 2); wheel(120); check("one", L.cols == 1); x = s.width(); wheel(120); check("then the panel", s.width() == x + A.theme.px(70)); wheel(-120)
QTest.mouseDClick(s.grip, Qt.LeftButton); wait(.1); check("double click: as it was", s.width() == w0 and L.cols == 1, s.width())
w.resize(780, 700); s.set_width(900); check("never all the window", s.width() <= 780 * .63); w.resize(1300, 850); s.set_width(w0); wait(.1)
# near: drop on the lower half of page 3
before = names(A_); pull(L, 0, [spot(L, 2, .8)]); check("moved", until(lambda: A_.dirty, 5)); wait(.1); e = before[1:3] + before[:1] + before[3:]; check("to its place", names(A_) == e, names(A_)[:6]); check("stays picked", L.rows() == [2], L.rows())
A_.undo(); until(lambda: not A_.can_undo and A_.can_redo is not None, 5); check("undo", names(A_) == before)
pull(L, 1, [spot(L, 1, .9)]); wait(.1); check("on itself: nothing", names(A_) == before)
# far: held at the top edge, the list runs along
L.verticalScrollBar().setValue(L.verticalScrollBar().maximum()); app.processEvents(); last = 59; r = L.viewport().rect(); x = L.viewport().mapToGlobal(QPoint(r.center().x(), 0))
T1 = time.perf_counter()
def ride(): check("runs up to page 1", until(lambda: L.verticalScrollBar().value() == 0, 20)); L.drag.ghost.grab().save(f"{O}/pg_ghost.png"); w.grab().save(f"{O}/pg_ride.png")
pull(L, last, [x + QPoint(0, 60), x + QPoint(0, 8), ride]); print(f"60 pages up in {time.perf_counter()-T1:.1f}s"); wait(.2); check("last page now first", until(lambda: names(A_)[0] == "a60", 3), names(A_)[:3]); check("seen", L.rows() == [0] and A_.view.cur == 0)
y = L.viewport().mapToGlobal(QPoint(r.center().x(), r.height())); pull(L, 0, [y - QPoint(0, 60), y + QPoint(0, 30), lambda: check("runs down", until(lambda: L.verticalScrollBar().value() == L.verticalScrollBar().maximum(), 20))]); wait(.2); check("and back last", names(A_) == before)
# Esc
pull(L, L.span()[0] + 1, [spot(L, L.span()[0] + 2, .9), lambda: QTest.keyClick(L, Qt.Key_Escape)]); check("Esc", names(A_) == before and L.drag is None and L.line is None)
# into another file: hold on its tab, it opens, drop between its pages. The source has unsaved changes and page 7 is picked, not page 1
L.verticalScrollBar().setValue(0); app.processEvents(); A_.op("add_annot", uid=A_.view.pages[1].uid, kind="rect", pts=[(80, 380), (160, 400)], style=dict(w.styles["rect"])); until(lambda: A_.dirty, 5); wait(.1)
tabg = w.tabs.mapToGlobal(w.tabs.tabRect(1).center()); drop = {}
def there(): check("held on a tab: opens", until(lambda: w.tab() is B, 2)); wait(.1); L.drag and L.track(spot(L, 1, .9)); drop["line"] = L.line; L.drag.ghost.grab().save(f"{O}/pg_other.png")
a = spot(L, 1); vp = L.viewport(); pull(L, 1, [tabg, there], end=False); ev(vp, QEvent.MouseButtonRelease, spot(L, 1, .9), Qt.LeftButton, Qt.NoButton); wait(.2)
check("the right page, in the right place", until(lambda: names(B) == ["b1", "b2", "a2", "b3", "b4", "b5"], 4), names(B)); check("line was shown", bool(drop["line"])); check("source as it was", names(A_) == before and len(A_.view.pages) == 60)
r = []; B.snapshot(r.append); until(lambda: r, 5); q = pymupdf.open(r[0]["file"]); check("its marks came along", len(list(q[2].annots())) == 1 and len(list(q[0].annots())) == 1); check("shown and picked", B.view.cur == 2 and L.rows() == [2])
B.undo(); check("undo there", until(lambda: len(B.view.pages) == 5, 4))
# into another window, onto its small pages and onto the big page
w.send(C); wait(.4); n = H.windows[1]; n.resize(700, 700); n.move(w.x() + 640, 60); n.front(); wait(.3); H.last = n; w.tabs.setCurrentIndex(0); L.verticalScrollBar().setValue(0); wait(.2)
if not n.side.isVisible(): n.toggle_side()
wait(.2); N = n.side.list; pull(L, 2, [spot(N, 0, .9)]); check("another window", until(lambda: names(C) == ["c1", "a3", "c2", "c3"], 4), names(C)); check("only a copy", len(A_.view.pages) == 60)
n.toggle_side(); C.view.goto(0); wait(.2); big = C.view.viewport().mapToGlobal(QPoint(C.view.viewport().width() // 2, 30)); L.pick([4, 5]); pull(L, 4, [big]); check("two pages on the big page", until(lambda: names(C)[:3] == ["a5", "a6", "c1"], 4), names(C))
pull(L, 7, [big], Qt.ShiftModifier); check("shift moves", until(lambda: "a8" in names(C) and "a8" not in names(A_), 5), (names(C), names(A_)[5:9]))
# the menu
L.pick([0]); m = s.menu(None); check("menu copies too", any(x.menu() for x in m.actions())); before = names(A_); L.pick([0]); w.put_pages(B, B.uids([0, 4]), A_, 60); check("two at the end", until(lambda: names(A_)[-2:] == ["b1", "b5"], 4), names(A_)[-3:])
d = A.D.NumberDialog(w, "x", "y", 3, 9); check("number box", d.n.value() == 3); d.deleteLater()
A.D.NumberDialog.exec = lambda self: self.n.setValue(1) or 1; w.move_to([4]); check("to a number", until(lambda: names(A_)[0] == before[4], 4))
for m in list(H.windows): [setattr(x, "dirty", False) for x in m.docs]
n.close(); wait(.1)
