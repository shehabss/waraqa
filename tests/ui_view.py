# continuous, one page, two pages, two continuous; turning by wheel and keys; tools still hit the right page; reading mode; page colours
import pymupdf
from PySide6.QtGui import QWheelEvent, QMouseEvent
from PySide6.QtCore import QPointF, QEvent
F = O + "/view7.pdf"; d = pymupdf.open()
for n, (a, b) in enumerate([(595, 842), (595, 842), (1191, 842), (595, 842), (420, 595), (595, 842), (595, 842)]):
    pg = d.new_page(width=a, height=b); pg.insert_text((60, 90), f"Page number {n + 1}", fontsize=26); pg.draw_rect((30, 30, a - 30, b - 30))
d.save(F); w.open_files([F]); until(lambda: v().pages and v().cache[v().pages[0].uid].text, 8); wait(.2)
V = v(); A_ = w.actions_; vis = lambda: [i + 1 for i in V.visible()]
def wheel(n, k=-120):
    for _ in range(n):
        e = QWheelEvent(QPointF(300, 300), QPointF(300, 300), QPoint(0, 0), QPoint(0, k), Qt.NoButton, Qt.NoModifier, Qt.NoScrollPhase, False); app.sendEvent(V.viewport(), e); wait(.25)
def fits(): r = [V.page_rect(i) for i in V.visible()]; return all(q.top() >= 0 and q.bottom() <= V.viewport().height() and q.left() >= 0 and q.right() <= V.viewport().width() for q in r)
check("starts continuous", V.flow == "scroll" and w.flowb.isVisible() and not w.turnb[0].isVisible())
A_["single"].trigger(); wait(.3); check("one page fits", vis() == [1] and fits(), vis()); check("arrows show", w.turnb[0].isVisible() and w.turnb[1].isVisible()); shot("v_single")
wheel(1); check("one notch, one page", vis() == [2] and V.cur == 1, vis()); wheel(2); check("two more", vis() == [4], vis()); wheel(1, 120); check("back", vis() == [3] and fits(), vis())
QTest.keyClick(V, Qt.Key_PageDown); check("PgDn", vis() == [4]); QTest.keyClick(V, Qt.Key_Left); check("Left", vis() == [3]); QTest.keyClick(V, Qt.Key_End); check("End", vis() == [7]); wheel(2); check("stays on the last", vis() == [7]); QTest.keyClick(V, Qt.Key_Home); check("Home", vis() == [1])
QTest.mouseClick(w.turnb[1], Qt.LeftButton); check("arrow button", vis() == [2] and w.pageb.text() == "2"); w.pageb.setText("5"); w.jump(); check("typed page number", vis() == [5] and fits())
V.goto(0); V.set_zoom(2.0); wait(.2); check("zoomed: scrolls first", V.verticalScrollBar().maximum() > 100 and vis() == [1]); wheel(1); check("still page 1", vis() == [1] and V.verticalScrollBar().value() > 0); wheel(14); check("then turns", V.cur >= 1, V.cur); V.goto(1); wheel(1, 120); check("back lands at the bottom", vis() == [1] and V.verticalScrollBar().value() == V.verticalScrollBar().maximum())
A_["two"].trigger(); V.fit("page"); V.goto(0); wait(.3); check("pair", vis() == [1, 2] and fits(), vis()); q = [V.page_rect(i) for i in (0, 1)]; check("side by side", q[0].right() < q[1].left() and abs(q[0].top() - q[1].top()) < 1); shot("v_two")
wheel(1); check("next pair, one is wide", vis() == [3, 4] and fits(), vis()); shot("v_two_mixed"); wheel(2); check("last alone, on its side", vis() == [7] and V.page_rect(6).right() < V.viewport().width() / 2 + 2, V.page_rect(6)); V.goto(0); wait(.2)
until(lambda: V.cache[V.pages[1].uid].text, 5); w.set_tool("rect"); n = len(V.cache[V.pages[1].uid].items); drag(P(1, 100, 300), P(1, 300, 400)); check("box lands on the right page", until(lambda: len(V.cache[V.pages[1].uid].items) == n + 1, 5) and not V.cache[V.pages[0].uid].items)
w.set_tool("edit"); QTest.mouseClick(V.viewport(), Qt.LeftButton, Qt.NoModifier, P(1, 120, 82)); wait(.15); check("edit opens on the right page", V.editor and V.editor.toPlainText() == "Page number 2"); V.editor and V.editor.setPlainText("Right side"); V.turn(1); check("turning keeps what was typed", V.editor is None and until(lambda: w.tab().can_undo == "edit text", 5)); w.set_tool("select")
A_["scroll2"].trigger(); V.fit("width"); V.goto(0); wait(.3); check("two, continuous", vis()[:2] == [1, 2] and V.verticalScrollBar().maximum() > 300, vis()); V.goto(3); check("clicked page stays current", V.cur == 3 and w.pageb.text() == "4", V.cur); shot("v_scroll2")
A_["delpage"].trigger(); until(lambda: len(V.pages) == 6, 5); check("delete a page", len(V.pages) == 6 and V.visible()); A_["undo"].trigger(); check("undo", until(lambda: len(V.pages) == 7, 5))
A_["single"].trigger(); V.goto(2); z = V.zoom; st0 = w.windowState(); A_["read"].trigger(); wait(.4); check("reading: only the page", w.isFullScreen() and not w.topw.isVisible() and not w.dock.isVisible() and vis() == [3] and fits()); shot("v_read"); wheel(1); check("reading: wheel turns", vis() == [4])
wait(2.8); check("page box leaves", not w.zoomw.isVisible()); app.sendEvent(V.viewport(), QMouseEvent(QEvent.MouseMove, QPointF(260, 320), QPointF(260, 320), Qt.NoButton, Qt.NoButton, Qt.NoModifier)); wait(.1); check("page box comes back", w.zoomw.isVisible(), (w.awake.isActive(), V.drag, V.space, w.reading, w.zoomw.geometry()))
QTest.keyClick(V, Qt.Key_Escape); wait(.3); check("Esc brings everything back", not w.isFullScreen() and w.topw.isVisible() and not w.reading and vis() == [4])
A_["read"].trigger(); wait(.2); A_["hl"].trigger(); wait(.2); check("a tool leaves reading", not w.reading and w.topw.isVisible()); w.set_tool("select")
for k in ("cream", "grey", "night", "black", "white"): A_["paper"].trigger(); wait(.1); shot("v_" + k); im = V.viewport().grab().toImage(); r = V.page_rect(V.visible()[0]); dp = V.dpr(); c = im.pixelColor(int((r.left() + 15) * dp), int((r.top() + 15) * dp)); check("paper " + k, V.paper == k and {"cream": 235 > c.blue() > 200, "grey": 225 > c.lightness() > 195, "night": 20 < c.lightness() < 45, "black": c.lightness() < 6, "white": c.lightness() == 255}[k], c.name())
check("remembered", st.value("flow") == "single"); k = len(w.all_tabs()); w.open_files([S + "/eng/in0.pdf"]); until(lambda: len(w.all_tabs()) == k + 1 and w.tab().ready, 5); check("new file opens the same way", v().flow == "single"); w.close_tab(1); wait(.1)
A_["layout"].trigger(); wait(.3); w.ribbon.open_("view"); wait(.2); check("shown in the bar", w.ribbon.b["single"].isChecked() and not w.ribbon.b["two"].isChecked()); QTest.mouseClick(w.ribbon.b["two"], Qt.LeftButton); wait(.2); check("bar switches", v().flow == "two" and w.ribbon.b["two"].isChecked() and not w.ribbon.b["single"].isChecked()); shot("v_bar")
A_["read"].trigger(); wait(.3); check("bar hidden while reading", not w.ribbon.isVisible()); shot("v_read2"); w.read(False); check("bar back", w.ribbon.isVisible())
st.setValue("lang", "en"); st.setValue("size", .85); st.setValue("theme", "sand"); w.look(); w.resize(1536, 860); wait(.3); w.ribbon.open_("view"); wait(.2); shot("v_en")
import time as tm
w.open_files([S + "/cad.pdf"]); until(lambda: w.tab().ready and v().pages and v().cache[v().pages[0].uid].hq_ck, 15); v().set_zoom(3); wait(1.2)
for pa in ("white", "cream", "night", "black"):
    w.set_paper(pa); wait(1.2); t = []
    for k in range(25): v().verticalScrollBar().setValue(200 + k * 20); v().horizontalScrollBar().setValue(200 + k * 20); a = tm.perf_counter(); v().viewport().repaint(); t.append(tm.perf_counter() - a)
    print("cad scroll frame ms", pa, round(max(t) * 1000, 1)); check("cad stays smooth " + pa, sorted(t)[20] < .03)
