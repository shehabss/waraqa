# reading mode: its own colours, scrolling by itself, one bright line; night keeps hues, thumbnails and files stay white
import pymupdf
from PySide6.QtGui import QColor, QKeyEvent
F = O + "/read.pdf"; d = pymupdf.open()
for n in range(4):
    pg = d.new_page(); pg.draw_rect((60, 60, 200, 160), fill=(1, 0, 0), color=None); pg.draw_rect((220, 60, 360, 160), fill=(0, 0, 0), color=None); pg.draw_rect((380, 60, 520, 160), fill=(0, 0, 1), color=None)
    pg.insert_textbox((60, 200, 530, 780), "The quick brown fox jumps over the lazy dog while the sheet stays calm. " * 18, fontsize=14)
    pg.add_highlight_annot((60, 200, 300, 218)); a = pg.add_rect_annot((60, 700, 200, 760)); a.set_colors(stroke=(0, 0, 0)); a.update()
d.save(F); w.open_files([F]); until(lambda: v().pages and v().cache[v().pages[0].uid].text, 8); wait(.3); V = v(); A_ = w.actions_; raw = open(F, "rb").read()
def px(x, y, i=0):
    im = V.viewport().grab().toImage(); q = P(i, x, y); k = V.dpr(); return im.pixelColor(int(q.x() * k), int(q.y() * k))
settled = lambda: until(lambda: all(V.cache[V.pages[i].uid].base_ck == V.ck(V.pages[i]) for i in V.visible()), 5) and (wait(.2) or True)
check("starts normal", V.paper == "white" and px(570, 30).name() == "#ffffff"); check("normal page exact black", px(290, 110).name() == "#000000")
A_["read"].trigger(); wait(.4); check("reading bar shown", w.readw.isVisible() and w.playb.isVisible() and len(w.rdots) == 5 and w.rdots[0].on); g = w.readw.geometry(); check("bar centered, clear of page box", not g.intersects(w.zoomw.geometry()) and abs(g.center().x() - w.stage.width() / 2) < 3)
shot("r_white")
for n, k in enumerate(("white", "cream", "grey", "night", "black")):
    QTest.mouseClick(w.rdots[n], Qt.LeftButton); check("dot " + k, V.paper == k and w.rdots[n].on and sum(x.on for x in w.rdots) == 1)
    if k == "night": c = px(570, 30); check("dark at once, before the exact picture", c.lightness() < 45, c.name())
    settled(); paper, ink, red, blue, hl = px(570, 30), px(290, 110), px(130, 110), px(450, 110), px(299.5, 203); print(k, paper.name(), ink.name(), red.name(), blue.name(), hl.name()); shot("r_" + k)
    check("red stays red " + k, red.red() > red.green() + 40 and red.red() > red.blue() + 40, red.name()); check("blue stays blue " + k, blue.blue() > blue.red() + 15, blue.name())
    check("contrast " + k, abs(paper.lightness() - ink.lightness()) > 130, (paper.name(), ink.name()))
    if V.dark: check("not harsh " + k, ink.lightness() < 225); check("highlight visible " + k, hl.lightness() > paper.lightness() + 4 and hl.blue() < hl.red(), hl.name())
    if V.dark: c = px(60, 730); check("black box drawn light " + k, max(px(60 + t / 4, 730).lightness() for t in range(-6, 7)) > 90)
QTest.mouseClick(w.rdots[3], Qt.LeftButton); settled(); A_["read"].trigger(); wait(.3); check("work view keeps its own colour", V.paper == "white" and settled() and px(570, 30).name() == "#ffffff"); check("bar gone", not w.readw.isVisible())
A_["read"].trigger(); wait(.3); check("reading remembers night", V.paper == "night" and st.value("rpaper") == "night" and st.value("paper", "white") == "white")
V.fit("width"); V.goto(0); wait(.3); vb = V.verticalScrollBar(); QTest.mouseClick(w.playb, Qt.LeftButton); a = vb.value(); wait(4); slow = vb.value() - a; want = V.line_gap() * V.zoom / 5 * 4; check("a line every 5 s", abs(slow - want) <= 3 and w.speedl.text() == "سطر كل 5 ثواني", (slow, want, w.speedl.text()))
for _ in range(5): w.auto_scroll(faster=1)
a = vb.value(); wait(2); check("a line every second", abs(vb.value() - a - V.line_gap() * V.zoom * 2) <= 4 and w.speedl.text() == "سطر كل ثانية", (vb.value() - a, V.line_gap() * V.zoom * 2, w.speedl.text()))
w.speed = 20; w.auto_scroll(True); a = vb.value(); wait(4); check("a line every 20 s creeps", 1 <= vb.value() - a <= V.line_gap() * V.zoom / 4 and st.value("rsec") == 20, vb.value() - a); w.auto_scroll(faster=1); check("next step 15", w.speed == 15); check("line height read from the page", 14 < V.line_gap() < 24, V.line_gap())
key = lambda vk, q: app.sendEvent(V, QKeyEvent(QEvent.KeyPress, q, Qt.NoModifier, 0, vk, 0, "ح"))
from PySide6.QtCore import QEvent
key(0x50, 0x62d); a = vb.value(); wait(.3); check("P stops it, on an Arabic keyboard too", vb.value() == a and not V.auto.isActive())
w.auto_scroll(); vb.setValue(vb.maximum() - 5); check("stops at the end", until(lambda: not V.auto.isActive(), 4))
w.set_flow("single"); V.fit("page"); V.goto(0); V.auto_sec = .002; V.play(True); check("turns pages, stops on the last", until(lambda: V.cur == 3 and not V.auto.isActive(), 6), V.cur); w.set_flow("scroll"); V.fit("width"); V.goto(0); settled()
key(0x4C, 0x645); V.ruler_y = V.viewport().height() * .5; V.viewport().update(); im = V.viewport().grab().toImage(); shot("r_line"); check("one bright line", V.ruler and w.rulerb.isChecked()); key(0x4C, 0x645); check("line off", not V.ruler)
w.sideb.isChecked(); A_["read"].trigger(); wait(.3); w.set_paper("night"); settled()
w.set_tool("rect"); w.set_tool("select"); V.goto(0); w.set_tool("text") if False else None
w.set_tool("rect"); vp = V.viewport(); QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, P(0, 100, 250)); QTest.mouseMove(vp, P(0, 200, 300)); QTest.mouseMove(vp, P(0, 300, 350)); app.processEvents(); shot("r_draw"); QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, P(0, 300, 350)); wait(.6); w.set_tool("select"); shot("r_drawn")
w.set_tool("edit"); QTest.mouseClick(vp, Qt.LeftButton, Qt.NoModifier, P(0, 120, 212)); wait(.3); shot("r_edit"); V.editor and V.editor.finish(False); w.set_tool("select")
w.sideb.click(); check("all thumbnails arrive", until(lambda: len(w.tab().thumbs) == 4 and all(not t[1].isNull() and t[1].pixelColor(int(t[1].width() * .22), int(t[1].height() * .13)).name() == "#ff0000" for t in w.tab().thumbs.values()), 8), [(k, t[0], t[1].isNull()) for k, t in w.tab().thumbs.items()]); th = w.tab().thumbs[V.pages[1].uid][1]; check("thumbnails stay white", th.pixelColor(th.width() - 4, 4).lightness() > 250, th.pixelColor(th.width() - 4, 4).name()); shot("r_side")
check("file untouched", open(F, "rb").read() == raw); w.set_paper("white")
