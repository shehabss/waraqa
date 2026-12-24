import json
w.open_files([S + "/mv/s0.pdf"]); until(lambda: v().pages and v().cache[v().pages[0].uid].base is not None); v().fit("page"); wait(.5)
uid = lambda: v().pages[0].uid
def settle(): until(lambda: v().sel_obj, 6); until(lambda: v().ghost is None, 6); wait(.3)
w.actions_["move"].trigger(); check("finds things", until(lambda: len(v().objs.get(uid(), (0, []))[1]) >= 5, 5), v().objs); shot("mv_hint")
from PySide6.QtGui import QMouseEvent; from PySide6.QtCore import QEvent; q = QPointF(P(0, 200, 300)); v().mouseMoveEvent(QMouseEvent(QEvent.MouseMove, q, q, Qt.NoButton, Qt.NoButton, Qt.NoModifier)); check("hover table", v().hover and v().hover["kind"] == "area"); shot("mv_hover")
src = v().pages[0].src
vp = v().viewport(); QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, P(0, 120, 160))
for k in range(1, 6): QTest.mouseMove(vp, P(0, 120 + 40 * k, 160 + 80 * k)); app.processEvents()
shot("mv_drag"); QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, P(0, 320, 560)); settle()
so = v().sel_obj; check("picture moved, still selected", so and abs(so["rect"][0] - 260) < 2 and abs(so["rect"][1] - 490) < 2 and v().pages[0].src != src, so); shot("mv_done")
r = so["rect"]; drag(P(0, r[2], r[3]) + QPoint(3, 3), P(0, r[2] + 60, r[3] + 10) + QPoint(3, 3)); settle(); so = v().sel_obj
check("corner keeps shape", so and abs((so["rect"][2] - so["rect"][0]) / (so["rect"][3] - so["rect"][1]) - 1.5) < .03 and so["rect"][2] > r[2] + 30, so)
drag(P(0, 200, 300), P(0, 260, 720)); settle(); check("table dragged directly", v().sel_obj and abs(v().sel_obj["rect"][1] - 670) < 3, v().sel_obj); shot("mv_table")
v().pick(None); drag(P(0, 50, 405), P(0, 300, 426)); wait(.1); check("box around text", v().sel_obj and v().sel_obj["kind"] == "area"); drag(P(0, 150, 415), P(0, 150, 230)); settle(); shot("mv_text")
n = w.tab().can_undo; QTest.keyClick(v(), Qt.Key_Delete); wait(.8); check("delete", v().sel_obj is None and w.tab().can_undo is not None)
got = []; w.engine.call("snapshot", w.tab().did, {}, lambda r, _, e: got.append(r)); until(lambda: got); import pymupdf; pg = pymupdf.open(got[0]["file"])[0]
check("text really gone, table text really moved", "Paragraph" not in pg.get_text() and "r3c2" in pg.get_text("text", clip=(50, 660, 420, 780)), pg.get_text())
for _ in range(5): w.actions_["undo"].trigger(); wait(.35)
got.clear(); w.engine.call("snapshot", w.tab().did, {}, lambda r, _, e: got.append(r)); until(lambda: got); check("undo all", got[0]["pos"] == 0, got); wait(.4); shot("mv_undo")
drag(P(0, 470, 620), P(0, 560, 700)); drag(P(0, 500, 650), P(0, 500, 600)); wait(.6); check("empty box says so", w.toast_.isVisible() and v().ghost is None); shot("mv_empty")
w.set_tool("rect"); drag(P(0, 460, 250), P(0, 560, 330)); until(lambda: v().cache[uid()].items, 5); wait(.4); w.set_tool("move"); it = v().cache[uid()].items[0]["rect"]; drag(P(0, 460, 290), P(0, 430, 340)); wait(.6)
check("review box moves with this tool too", abs(v().cache[uid()].items[0]["rect"][1] - it[1] - 50) < 3, (it, v().cache[uid()].items[0]["rect"]))
w.set_tool("edit"); wait(.1); check("edit text untouched", v().sel_obj is None and v().tool == "edit")
