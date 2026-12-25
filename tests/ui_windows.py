# a tab pulled out of the bar gets its own window, goes back, and keeps its changes. ui_probe.py OUT windows [dock=top lang=en]
import shutil, pymupdf
from PySide6.QtCore import QEvent
from PySide6.QtGui import QMouseEvent
from sonic import theme
from PySide6.QtWidgets import QApplication
QApplication.topLevelAt = staticmethod(lambda g: next((m for m in sorted(w.hub.windows, key=lambda m: m is not w.hub.last) if m.isVisible() and m.geometry().contains(g)), None))     # other programs may cover the test
W = f"{O}/win_{st.value('lang', 'ar')}_{os.getpid()}"; os.makedirs(W, exist_ok=True); names = ["a", "b", "c"]
for n in names: shutil.copyfile(S + "/eng/in0.pdf", f"{W}/{n}.pdf")
def mouse(bar, kind, g, btn=Qt.LeftButton, held=Qt.LeftButton): app.sendEvent(bar, QMouseEvent(kind, QPointF(bar.mapFromGlobal(g)), QPointF(g), btn, held, Qt.NoModifier))
def pull(m, i, to, stop=None):
    bar = m.tabs; a = bar.mapToGlobal(bar.tabRect(i).center()); mouse(bar, QEvent.MouseButtonPress, a)
    for k in range(1, 9): mouse(bar, QEvent.MouseMove, a + (to - a) * k / 8, Qt.NoButton); app.processEvents()
    if stop: stop(bar)
    mouse(bar, QEvent.MouseButtonRelease, to, Qt.LeftButton, Qt.NoButton); app.processEvents(); wait(.25)
def order(m): return [t.name[0] for t in m.docs]
def seen(t): return until(lambda: t.view.pages and t.view.cache[t.view.pages[0].uid].base is not None, 8)
w.resize(1200, 800); w.move(60, 40); w.open_files([f"{W}/{n}.pdf" for n in names]); H = w.hub
check("three open", all(seen(t) or t is not w.tab() for t in w.docs) and until(lambda: all(t.ready for t in w.docs)))
# sideways: reorder only
c = w.tabs.mapToGlobal(w.tabs.tabRect(2).center()); pull(w, 0, c); check("reorder", order(w) == ["b", "c", "a"] and w.tab().name == "a.pdf" and len(H.windows) == 1, order(w))
check("bar agrees", [w.tabs.tabText(i)[0] for i in range(3)] == order(w) and w.docs[w.tabs.currentIndex()] is w.tab())
# a change first, so there is something to lose
t = w.tab(); t.op("add_annot", uid=t.view.pages[0].uid, kind="rect", pts=[(80, 380), (160, 400)], style=dict(w.styles["rect"])); check("changed", until(lambda: t.dirty, 5)); did = t.did
to = w.mapToGlobal(QPoint(600, 420)); T1 = time.perf_counter()
pull(w, 2, to, lambda bar: (check("preview shows", bar.ghost and bar.ghost.isVisible() and bar.ghost.text), bar.ghost.grab().save(f"{O}/win_ghost.png")))
check("own window", len(H.windows) == 2 and order(w) == ["b", "c"] and order(H.windows[1]) == ["a"], [order(m) for m in H.windows])
n = H.windows[1]; check("same file, not reopened", n.tab() is t and t.did == did and t.dirty and t.main is n and t.window() is n)
check("it is in front, drawn", until(lambda: n.isVisible() and n.side is not w.side, 2) and seen(t)); n.grab().save(f"{O}/win_new.png"); check("both draw", seen(w.tab())); check("mouse on its tab", n.frameGeometry().contains(to), (n.frameGeometry(), to))
t.undo(); check("undo went along", until(lambda: not t.view.cache[t.view.pages[0].uid].items and t.can_undo is None, 5)); t.redo(); check("redo", until(lambda: t.dirty and t.can_undo is not None, 5))
check("first window untouched", w.actions_["undo"].isEnabled() is False and n.actions_["undo"].isEnabled())
w.open_files([f"{W}/a.pdf"]); check("already open there: no second copy", len(w.docs) == 2)
# work in both
for m in (w, n): m.actions_["hl"].trigger(); check("tool", m.tab().view.tool == "hl"); m.actions_["select"].trigger()
n.actions_["pages"].trigger(); check("panel in the new one only", n.side.isVisible() and not w.side.isVisible() and until(lambda: len(t.thumbs) >= 2, 6))
n.find.open_(); n.find.e.setText("line"); check("search", until(lambda: len(t.view.hits) >= 2, 6)); n.find.close_()
w.set_paper("night"); check("colour for both", t.view.paper == "night" and w.tab().view.paper == "night"); wait(.1); n.grab().save(f"{O}/win_night.png"); n.set_paper("white")
w.toggle_layout(); check("look for both", bool(w.ribbon) == bool(n.ribbon) and order(w) == ["b", "c"] and order(n) == ["a"] and n.tab() is t); w.toggle_layout(); wait(.1)
n.read(True); wait(.2); check("reading in one", n.reading and n.isFullScreen() and not w.reading and w.topw.isVisible()); n.read(False); wait(.3)
# Esc while pulling
pull(w, 0, to, lambda bar: QTest.keyClick(bar, Qt.Key_Escape)); check("Esc cancels", len(H.windows) == 2 and len(w.docs) == 2)
# save from the new window
n.actions_["save"].trigger(); check("saves", until(lambda: not t.dirty, 8) and len(list(pymupdf.open(f"{W}/a.pdf")[0].annots())) == 1)
# back by dropping it on the other bar; the empty window goes away
n.move(300, 300); n.front(); w.front(); wait(.2); pull(n, 0, w.tabs.mapToGlobal(w.tabs.tabRect(0).center())); wait(.2)
check("came back", len(H.windows) == 1 and sorted(order(w)) == names and w.tab() is t and t.main is w and not n.isVisible(), [order(m) for m in H.windows])
# menu, shortcut command, alone already
w.tabs.menu(w.docs[0]).actions()[0].trigger(); wait(.3); check("from the menu", len(H.windows) == 2); n = H.windows[1]
n.actions_["window"].trigger(); check("alone already: says so", len(H.windows) == 2 and n.toast_.isVisible())
w.actions_["window"].trigger(); wait(.3); check("from the command", len(H.windows) == 3); m3 = H.windows[2]
check("menu offers the others", len([a for a in w.tabs.menu(w.docs[0]).actions() if a.text() and not a.isSeparator()]) == 4)
# one window closes alone, asking about its own changes only
t = n.tab(); t.op("add_annot", uid=t.view.pages[0].uid, kind="rect", pts=[(80, 380), (160, 400)], style=dict(w.styles["rect"])); until(lambda: t.dirty, 5)
asks = []; A.QMessageBox.exec = lambda self: asks.append(self.text()) or 0; m3.close(); wait(.2); check("clean one closes quietly", not asks and len(H.windows) == 2)
n.close(); wait(.2); check("asks first", len(asks) == 1 and n.isVisible() and len(H.windows) == 2); t.dirty = False; n.close(); wait(.2); check("then closes", len(H.windows) == 1 and w.isVisible() and w.tab())
# the first window closes, the other lives on
w.open_files([f"{W}/{x}.pdf" for x in names]); until(lambda: all(x.ready for x in w.docs)); w.send(w.docs[0]); wait(.3); n = H.windows[1]; w.close(); wait(.2)
check("the other lives on", H.windows == [n] and n.isVisible() and H.last is n); n.open_files([f"{W}/{x}.pdf" for x in names]); check("and works", until(lambda: len(n.docs) == 3 and all(x.ready for x in n.docs), 6) and seen(n.tab()))
# the helper dies with two windows open
n.send(n.docs[0]); wait(.3); H.windows[0].engine.w.proc.terminate(); check("both repaired", until(lambda: not all(x.ready for m in H.windows for x in m.docs), 5) and until(lambda: all(x.ready for m in H.windows for x in m.docs), 10))
for m in list(H.windows): [setattr(x, "dirty", False) for x in m.docs]
H.windows[1].close(); wait(.1); w = H.windows[0]
