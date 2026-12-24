"""Highlights: along the words with straight ends; by hand where there are no words."""
import math
import pymupdf as fitz
from PySide6.QtCore import QEvent, QPointF
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QApplication
from sonic import theme
if theme.LANG != "ar": w.toggle_lang()
w.look()
path = S + "/mark.pdf"; d = fitz.open(); p = d.new_page()
for i in range(5): p.insert_text((72, 100 + i * 14), "The contractor shall submit the shop drawings before the work starts on site.", fontsize=12)
p.draw_rect((72, 300, 400, 420), width=1); p.draw_line((72, 360), (400, 420)); d.save(path)
w.open_files([path]); until(lambda: v().pages and v().cache[v().pages[0].uid].text)
c = lambda: v().cache[v().pages[0].uid]; items = lambda: c().items
def path_drag(pts, mod=Qt.NoModifier):
    q = [P(0, *a) for a in pts]; vp = v().viewport()
    QTest.mousePress(vp, Qt.LeftButton, mod, q[0])
    for a in q[1:]:
        QApplication.sendEvent(vp, QMouseEvent(QEvent.MouseMove, QPointF(a), QPointF(vp.mapToGlobal(a)), Qt.NoButton, Qt.LeftButton, mod))
    QTest.mouseRelease(vp, Qt.LeftButton, mod, q[-1])
n = 0
def one(name, ok=lambda r: True):
    global n
    n += 1; good = until(lambda: len(items()) == n); r = items()[-1]["rect"] if items() else None; check(name, good and ok(r), r)
w.set_tool("hl")
drag(P(0, 60, 96), P(0, 250, 97)); one("from the empty space beside a line", lambda r: r[3] - r[1] < 24 and 68 < r[0] < 75)
drag(P(0, 150, 111), P(0, 200, 139)); one("three lines", lambda r: 38 < r[3] - r[1] < 60)
path_drag([(90 + i * 8, 330 + (i % 3) - 1) for i in range(30)]); one("by hand, made straight", lambda r: r[3] - r[1] < 60)
path_drag([(90 + i * 6, 500 + 30 * math.sin(i / 5)) for i in range(50)]); one("by hand, curved", lambda r: r[3] - r[1] > 60)
path_drag([(90, 600), (200, 640), (300, 607)], Qt.ShiftModifier); one("shift keeps it level")
w.set_tool("marker"); path_drag([(80, 152 + i % 2) if i == 0 else (80 + i * 8, 152 + i % 2) for i in range(25)]); one("pen over words"); wait(.3); shot("mark")
check("options", w.caps.isVisible())
check("both share a colour", v().styles["hl"]["color"] == v().styles["marker"]["color"])
types = [it["type"] for it in items()]; check("kinds", types == [8, 8, 15, 15, 15, 15], types); check("blend", all(it["mul"] for it in items()))
it = items()[3]; u = v().pages[0].uid; r = it["rect"]; tab = w.tab()
tab.op("set_annot_rect", uid=u, xref=it["xref"], rect=(r[0], r[1] + 20, r[2], r[3] + 20)); tab.op("style_annot", uid=u, xref=items()[0]["xref"], style={"color": (.1, .66, .3)}); wait(.6)
w.actions_["save"].trigger(); until(lambda: not tab.dirty if hasattr(tab, "dirty") else True, 5); wait(1)
d = fitz.open(path); page = d[0]; a = list(page.annots()); check("saved", len(a) == 6, len(a))
for x in a:
    k = int(d.xref_get_key(x.xref, "AP/N")[1].split()[0]); s = d.xref_stream(k); check("straight ends in the file " + x.type[1], b" c\n" not in s and b"1 J" not in s and "Multiply" in d.xref_get_key(k, "Resources")[1], s[:60])
d[0].get_pixmap(dpi=110).save(S + "/ui/mark_file.png")
shot("mark2")
