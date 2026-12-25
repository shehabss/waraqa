"""The eraser: takes away the bit of a drawn mark it goes over, never the page; one step to undo."""
import math
import pymupdf as fitz
from PySide6.QtCore import QEvent, QPointF
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication
from sonic import theme
if theme.LANG != "ar": w.toggle_lang()
w.look()
path = S + "/rub.pdf"; d = fitz.open()
for rot in (0, 90):
    p = d.new_page(width=595, height=842)
    for i in range(4): p.insert_text((72, 100 + i * 14), "The contractor shall submit the shop drawings before the work starts on site.", fontsize=12)
    p.set_rotation(rot)
a = d[0].add_rect_annot((420, 600, 520, 700)); a.set_colors(stroke=(0, 0, 1)); a.update(); d.save(path); d.close()        # a box that was in the file before
w.open_files([path]); until(lambda: v().pages and v().cache[v().pages[0].uid].text)
v().fit("page"); wait(.3); Pg = 0
c = lambda: v().cache[v().pages[Pg].uid]; items = lambda: c().items; tab = w.tab()
def path_drag(pts, up=True):
    q = [P(Pg, *a) for a in pts]; vp = v().viewport(); QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, q[0])
    for a in q[1:]: QApplication.sendEvent(vp, QMouseEvent(QEvent.MouseMove, QPointF(a), QPointF(vp.mapToGlobal(a)), Qt.NoButton, Qt.LeftButton, Qt.NoModifier))
    if up: QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, q[-1])
way = lambda a, b, n=12: [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n + 1)]
idle = lambda: until(lambda: not tab.flying, 10)
def doc():
    idle(); got = []; tab.snapshot(lambda i: got.append(i["file"])); until(lambda: got); return fitz.open(got[0])
def dark(rect, i=0):
    """How much ink of any mark is inside: page with marks against page without."""
    x = doc(); a = x[i].get_pixmap(clip=rect, dpi=100, annots=True).samples; b = x[i].get_pixmap(clip=rect, dpi=100, annots=False).samples
    return sum(m != n for m, n in zip(a, b))
def draw(tool, pts):
    n = len(items()); w.set_tool(tool); path_drag(pts); ok = until(lambda: len(items()) == n + 1); check("drawn " + tool, ok); idle()
draw("pen", way((80, 250), (400, 250), 40)); draw("marker", way((80, 300), (400, 300), 40)); draw("rect", [(80, 340), (240, 440)]); draw("ellipse", [(280, 340), (440, 440)])
draw("arrow", [(80, 480), (400, 480)]); draw("line", [(80, 510), (400, 510)]); draw("cloud", [(80, 540), (240, 640)]); draw("hl", way((74, 110), (400, 110)))
clean = dark((470, 80, 560, 130)); check("strip has the eraser", any(b.toolTip() == w.actions_["rub"].text() for b in w.caps.findChildren(QToolButton)) if (QToolButton := __import__("PySide6.QtWidgets", fromlist=["x"]).QToolButton) else 0); shot("rub_before")
w.actions_["rub"].trigger(); check("tool", v().tool == "rub" and w.dockb["rub"].isChecked()); n = len(items()); u0 = tab.can_undo
gap = (190, 235, 200, 500); before = {k: dark(r) for k, r in {"text line": (180, 101, 200, 112), "pen": (150, 245, 170, 255), "marker": (150, 285, 170, 315)}.items()}
t = time.perf_counter(); path_drag(way((160, 200), (160, 330), 30)); until(lambda: tab.can_undo == "rub"); print(f"  a stroke of the eraser {time.perf_counter() - t:.2f}s"); idle(); wait(.3); shot("rub_one")
z = v().zoom; h = 12 / z * .6
check("pen has a gap", dark((160 - h, 245, 160 + h, 255)) == 0); check("marker has a gap", dark((160 - h, 285, 160 + h, 315)) == 0)
check("the rest stays", dark((90, 245, 140, 255)) > 0 and dark((180, 245, 300, 255)) > 0 and dark((180, 285, 300, 315)) > 0)
words = doc()[0].get_text(); check("page untouched", words.count("contractor") == 4)
path_drag(way((160, 360), (160, 560), 40)); idle(); wait(.3)
kinds = [x.type[1] for x in doc()[0].annots()]; print("  ", kinds)
check("box, arrow and cloud opened", dark((160 - h, 335, 160 + h, 350)) > 0 and dark((160 - h, 430, 160 + h, 450)) == 0 and dark((160 - h, 474, 160 + h, 486)) == 0 and dark((160 - h, 535, 160 + h, 548)) == 0)
x = doc(); ends = [(a.line_ends, [tuple(map(round, p)) for p in a.vertices]) for a in x[0].annots() if a.type[0] == fitz.PDF_ANNOT_LINE]; print("  ", ends)
check("the head stays with its end", len(ends) == 4 and sum(e[0][1] == fitz.PDF_ANNOT_LE_CLOSED_ARROW for e in ends) == 1 and all(e[1][1][0] == 400 for e in ends if e[0][1]))
path_drag(way((200, 110), (240, 110), 10)); idle(); wait(.3); check("highlight cut, next line kept", dark((206, 101, 234, 113)) == 0 and dark((90, 101, 150, 113)) > 0)
path_drag(way((440, 390), (430, 400), 4)); path_drag(way((420, 640), (420, 660), 6)); idle(); wait(.4); check("a box from before", dark((417, 640, 424, 660)) == 0 and dark((450, 597, 500, 603)) > 0); shot("rub_more")
u = 0
while tab.can_undo == "rub" and u < 9: k = tab.state_n; w.actions_["undo"].trigger(); until(lambda: tab.state_n > k); idle(); u += 1
wait(.4); check("each stroke is one undo", u == 5, u); check("all back", len(items()) == n, (len(items()), n)); shot("rub_undone")
# writing goes whole, but not when a drawn line was what lay there
tab.op("add_text", uid=v().pages[0].uid, pt=(300, 700), text="Check this", style={"family": "Segoe UI", "size": 18, "color": (.8, 0, 0)}); idle(); wait(.3); n = len(items())
draw("pen", way((290, 712), (420, 712), 20)); v().styles["rub"]["width"] = 12; w.set_tool("rub"); path_drag(way((320, 705), (330, 720), 5)); idle(); wait(.3); check("text under a line stays", len(items()) == n + 1, len(items()))
path_drag([(360, 722)]); idle(); wait(.3); check("then the text goes whole", "Check this" not in "".join(a.info["content"] for a in doc()[0].annots()))
k = tab.can_undo, tab.state_n; w.toast_.hide(); path_drag(way((100, 780), (200, 780))); idle(); wait(.2); check("nothing there: no step, one hint", w.toast_.isVisible() and tab.can_undo == k[0]); shot("rub_hint")
path_drag(way((100, 250), (120, 250)), up=False); w.set_tool("select"); idle(); wait(.3); check("another tool in the middle", dark((104, 246, 116, 254)) == 0 and tab.can_undo == "rub")
# a page that is turned
Pg = 1; v().goto(1) if hasattr(v(), "goto") else w.go(1); wait(.5); until(lambda: c().text)
draw("pen", way((100, 200), (400, 200), 30)); w.set_tool("rub"); path_drag(way((250, 180), (250, 220))); idle(); wait(.4)
y = doc(); h = 6 / v().zoom * .6; print("  ", y[1].rect, [a.vertices for a in y[1].annots()]); l = [a.vertices for a in y[1].annots()]; check("turned page", len(l) == 1 and len(l[0]) == 2, l and len(l[0])); check("gap where it was rubbed", dark((250 - h, 195, 250 + h, 205), 1) == 0 and dark((150, 195, 200, 205), 1) > 0); shot("rub_turned")
