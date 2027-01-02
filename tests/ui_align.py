# pasted pictures: sides that stretch, edges that are easy to take hold of, lines that show when things are in line
import pymupdf
from PySide6.QtGui import QImage, QColor as QC
d = pymupdf.open(); d.new_page(width=600, height=800); d[0].insert_text((60, 60), "Report"); d[0].draw_rect(pymupdf.Rect(60, 600, 200, 700), color=(0, 0, 1), fill=(.8, .9, 1)); f = O + "/align.pdf"; d.save(f)
for n, c in (("a", "#4C8BF5"), ("b", "#F5A04C")):
    im = QImage(300, 200, QImage.Format_RGB32); im.fill(QC(c)); im.save(f"{O}/{n}.png")
w.open_files([f]); until(lambda: w.tab().ready and v().pages and v().cache[v().pages[0].uid].base is not None); v().fit("page"); wait(.4); t = w.tab(); uid = v().pages[0].uid; c = lambda: v().cache[uid]; vp = v().viewport()
def put(n, r):
    k = len(c().items); t.op("add_image", lambda q: v().select_annot((uid, q["xref"])), uid=uid, rect=r, path=f"{O}/{n}.png"); until(lambda: len(c().items) == k + 1 and v().annot_item() and v().annot_item().get("img"), 6); wait(.2); return v().sel_annot[1]
box = lambda x: next(i["rect"] for i in c().items if i["xref"] == x); near = lambda a, b, e=.15: all(abs(p - q) <= e for p, q in zip(a, b))
S_ = Qt.ShiftModifier; C_ = Qt.ControlModifier
def pull(a, b, mod=Qt.NoModifier, name=None, steps=6):
    a, b = QPointF(a), QPointF(b); QTest.mouseMove(vp, a.toPoint()); QTest.mousePress(vp, Qt.LeftButton, mod, a.toPoint())
    from PySide6.QtGui import QMouseEvent; from PySide6.QtCore import QEvent
    for k in range(1, steps + 1): q = a + (b - a) * k / steps; v().mouseMoveEvent(QMouseEvent(QEvent.MouseMove, q, vp.mapToGlobal(q), Qt.NoButton, Qt.LeftButton, mod)); app.processEvents()
    g = list((v().drag or {}).get("guides", []))
    if name: shot(name)
    QTest.mouseRelease(vp, Qt.LeftButton, mod, b.toPoint()); app.processEvents(); return g
def done(): wait(.5); until(lambda: all(i.get("k") is None for i in c().items), 5)
def hover(q):
    from PySide6.QtGui import QMouseEvent; from PySide6.QtCore import QEvent
    for a in (QPointF(5, 5), QPointF(q)): v().mouseMoveEvent(QMouseEvent(QEvent.MouseMove, a, a, Qt.NoButton, Qt.NoButton, Qt.NoModifier))
    return vp.cursor().shape()
z = v().zoom; A_ = put("a", (60, 100, 260, 233.33)); B_ = put("b", (300, 300, 450, 400)); check("its bar is there", w.caps.isVisible()); check("two pictures", near(box(B_), (300, 300, 450, 400)) and near(box(A_), (60, 100, 260, 233.33)), (box(A_), box(B_)))
# hold of it: every edge, along its whole length, and a little beside it
r = v().to_view(0, box(B_)).adjusted(-3, -3, 3, 3); m = r.center(); off = QPointF
got_ = [hover(off(*p).toPoint()) for p in ((r.left() - 7, m.y()), (r.right() + 7, m.y() + 20), (m.x() - 30, r.top() - 7), (m.x(), r.bottom() + 7), (r.left() - 5, r.top() - 5), (r.right() + 5, r.top() - 4), (m.x(), m.y()))]; want_ = [Qt.SizeHorCursor] * 2 + [Qt.SizeVerCursor] * 2 + [Qt.SizeFDiagCursor, Qt.SizeBDiagCursor, Qt.SizeAllCursor]; check("cursors", got_ == want_, got_); hover(off(r.right() + 2, m.y()).toPoint()); check("lit up", v().hot == 5); shot("al_hot"); check("leaves", hover(off(r.right() + 40, m.y()).toPoint()) == Qt.ArrowCursor and v().hot is None)
# sides: one way only
pull(off(r.right() + 3, m.y() + 12), off(r.right() + 3 + 31 * z, m.y() + 60), name="al_wide"); b = box(B_); check("wider only", near(b, (300, 300, 481, 400), .8), b); sharp = v().annot_item(); done(); check("same after the page is redrawn", near(box(B_), b, .05), box(B_)); shot("al_wide2")
r = v().to_view(0, b); pull(off(r.center().x(), r.top() - 5), off(r.center().x(), r.top() - 5 - 43 * z)); b = box(B_); check("taller only", near(b, (300, 257, 481, 400), .8), b); done()
r = v().to_view(0, b); pull(off(r.left() - 4, r.center().y()), off(r.right() + 90, r.center().y())); b2 = box(B_); check("never turned inside out", b2[2] - b2[0] >= 2.9 and abs(b2[2] - b[2]) < .1, b2); done(); w.actions_["undo"].trigger(); done(); check("undo", near(box(B_), b), box(B_)); v().select_annot((uid, B_)); wait(.1)
# corners: the shape stays, Shift lets go of it
q0 = (b[2] - b[0]) / (b[3] - b[1]); r = v().to_view(0, b); pull(r.bottomRight() + off(4, 4), r.bottomRight() + off(4 + 33 * z, 4 + 9 * z), C_); b = box(B_); check("corner keeps the shape", abs((b[2] - b[0]) / (b[3] - b[1]) - q0) < .01 and b[2] > 495, b); done()
r = v().to_view(0, b); pull(r.bottomRight() + off(4, 4), r.bottomRight() + off(4 - 50 * z, 4 + 37 * z), S_ | C_); n = box(B_); check("Shift: free", near(n, (b[0], b[1], b[2] - 50, b[3] + 37), .8), n); done(); b = n
# in line: left edges, and the blue box of the page itself
def go(to, mod=Qt.NoModifier, name=None): r = v().to_view(0, box(B_)); a = r.center(); g = pull(a, a + off((to[0] - box(B_)[0]) * z, (to[1] - box(B_)[1]) * z), mod, name); return g
g = go((60 + 3.5 / z, 270), name="al_left"); b = box(B_); check("left edges snap", abs(b[0] - 60) < .01 and any(q[0] == 0 and abs(q[1] - 60) < .01 for q in g), (b, g)); check("line reaches both", any(q[0] == 0 and q[2] <= 100.1 and q[3] >= b[3] - .1 for q in g), g); done()
g = go((60 + 4 / z, 290), C_); b = box(B_); check("Ctrl: free", abs(b[0] - 60 - 4 / z) < .6, (b, g)); done()
g = go((230, 100 - 3 / z), name="al_top"); b = box(B_); check("tops in line", abs(b[1] - 100) < .01 and any(q[0] == 1 and abs(q[1] - 100) < .01 for q in g), (b, g)); done()
W = b[2] - b[0]; g = go((300 - W / 2 + 3 / z, 450)); b = box(B_); check("middle of the page", abs((b[0] + b[2]) / 2 - 300) < .01 and any(q[4] and q[0] == 0 for q in g), (b, g)); done()
H = b[3] - b[1]; g = go((280, 600 - H + 3 / z)); b = box(B_); check("drawing of the page counts too", until(lambda: v().objs.get(uid, (0, []))[1], 2) and abs(b[3] - 600) < 1.2, (b, g, v().objs)); done()
# a side snaps as well: as wide as the one above
go((60, 300)); done(); b = box(B_); check("under the first", abs(b[0] - 60) < .01, b); r = v().to_view(0, b); g = pull(off(r.right() + 2, r.center().y()), off(r.right() + 2 + (260 - b[2]) * z + 4, r.center().y()), name="al_same"); b = box(B_); check("same width as the one above", abs(b[2] - 260) < .01 and g, (b, g)); done()
r = v().to_view(0, b); q0 = (b[2] - b[0]) / (b[3] - b[1]); pull(r.bottomRight() + off(3, 3), r.bottomRight() + off(3 + 190 * z, 3 + 190 * z / q0)); n = box(B_); check("corner snaps and keeps the shape", abs((n[2] - n[0]) / (n[3] - n[1]) - q0) < .01, n); done()
r = v().to_view(0, box(B_)); pull(r.bottomRight() + off(3, 3), P(0, 260, 480), S_ | C_); done()
# moving things of the page with the Move tool: the same
w.set_tool("move"); until(lambda: v().objs.get(uid, (0, []))[1], 5); v().select_annot(None); print("annots", [i["rect"] for i in c().items]); pull(P(0, 180, 690), P(0, 183, 730), name="al_mv"); until(lambda: v().sel_obj and v().ghost is None, 6); wait(.3); so = v().sel_obj; check("page thing snaps to a picture", so is not None and abs(so["rect"][0] - 60) < 1.5, so)
r = v().to_view(0, so["rect"]); pull(off(r.right() + 5, r.center().y()), off(r.right() + 5 + 77 * z, r.center().y()), C_, "al_obj"); until(lambda: v().ghost is None, 6); wait(.3); n = v().sel_obj["rect"]; check("its side too", abs(n[2] - so["rect"][2] - 77) < 1 and abs(n[3] - so["rect"][3]) < .1, (so, n))
# beside the paper's edge; written text only grows whole
w.set_tool("select"); C2 = put("a", (450, 700, 600, 800)); r = v().to_view(0, box(C2)); e = r.bottomRight() + off(6, 6); check("corner outside the paper", hover(e.toPoint()) == Qt.SizeFDiagCursor); pull(e, e - off(60 * z, 40 * z), C_); check("taken from there", abs(box(C2)[2] - 540) < 1, box(C2)); done()
k = len(c().items); t.op("add_text", uid=uid, pt=(320, 60), text="Hello", style=dict(w.styles["text"])); until(lambda: len(c().items) == k + 1, 5); wait(.3); it = c().items[-1]; v().select_annot((uid, it["xref"])); r = v().to_view(0, it["rect"]).adjusted(-3, -3, 3, 3); check("text: corners only", v().grip(r, off(r.right() + 4, r.center().y()), v().sides(it)) is None and v().grip(r, r.bottomRight(), v().sides(it)) == 2)
# saved as seen
got = []; w.engine.call("snapshot", t.did, {}, lambda r, _, e: got.append(r)); until(lambda: got); pg = pymupdf.open(got[0]["file"])[0]; rs = [tuple(a.rect) for a in pg.annots()]; check("saved in the same place", any(near(q, n_, .1) for q in rs for n_ in [box(B_)]), (rs, box(B_))); pg.get_pixmap(dpi=70).save(O + "/al_saved.png")
# many comments: still quick
import time; dd = {"i": 0, "uid": uid, "orig": (60, 100, 260, 233), "xref": 0, "handle": None}; c().items += [dict(c().items[0], xref=10 ** 6 + q, rect=(q % 500, q % 700, q % 500 + 30, q % 700 + 30)) for q in range(400)]; a = time.perf_counter()
for q in range(50): v()._dragged(dd, q, q, Qt.NoModifier)
a = (time.perf_counter() - a) / 50 * 1000; check("quick among 400", a < 8, a); print("ms a step", round(a, 2))
