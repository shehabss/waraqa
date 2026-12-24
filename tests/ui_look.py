from sonic import theme, settings as Z
from PySide6.QtCore import QTimer
w.open_files([S + "/cad.pdf"]); until(lambda: v().pages and v().cache[v().pages[0].uid].base is not None)
w.credit(); wait(.35); shot("credit")
# pan: hand tool, space, wheel button
v().set_zoom(v().zoom * 4); wait(.3); h, y = v().horizontalScrollBar(), v().verticalScrollBar(); h.setValue(1200); y.setValue(900)
w.actions_["hand"].trigger(); drag(QPoint(700, 400), QPoint(560, 330)); check("hand pans both ways", (h.value(), y.value()) == (1340, 970), (h.value(), y.value()))
w.set_tool("rect"); QTest.keyPress(v(), Qt.Key_Space); drag(QPoint(700, 400), QPoint(800, 400)); QTest.keyRelease(v(), Qt.Key_Space)
check("space pans", h.value() == 1240 and not v().cache[v().pages[0].uid].items and v().tool == "rect", h.value()); check("space did not page", y.value() == 970, y.value())
v().fit("page"); wait(.2)
def look(name, **k):
    for a, b in k.items(): st.setValue(a, b)
    w.look(); wait(.4); shot(name)
look("look_navy", theme="navy", accent=2, size=1.2, dock="right"); check("tab close button kept", w.tabs.tabButton(0, w.tabs.ButtonPosition.LeftSide) or w.tabs.tabButton(0, w.tabs.ButtonPosition.RightSide))
look("look_sand", theme="sand", accent=4, size=.85, dock="left", lang="en")
look("look_hide", theme="graphite", accent=3, size=1.0, dock="hide"); check("dock hidden", not w.dock.isVisible())
v().host.main.dock_peek(v().viewport().height() - 10); wait(.25); check("dock appears near edge", w.dock.isVisible()); v().host.main.dock_peek(200); wait(.1); check("dock leaves", not w.dock.isVisible())
look("x", theme="dark", accent=0, size=1.0, dock="bottom", lang="ar")
for i, n in enumerate(("general", "look", "keys", "about")):
    d = Z.Settings(w, i); d.show(); wait(.15); d.grab().save(f"{O}/set_{n}.png"); d.close()
st.setValue("lang", "en"); st.setValue("size", 1.45); w.look(); wait(.3); shot("big")
for i in range(4):
    d = Z.Settings(w, i); d.show(); wait(.15); d.grab().save(f"{O}/en_{i}.png"); d.close()
st.setValue("lang", "ar"); st.setValue("size", 1.0); w.look()
# change inside the real dialog: it must come back on the same page
seen = []
def step():
    d = app.activeModalWidget()
    if not isinstance(d, Z.Settings): return QTimer.singleShot(40, step)
    seen.append((d.page(), theme.C["accent"]))
    if len(seen) == 1: QTimer.singleShot(150, step); d.put("accent", 1)
    else: d.reject()
QTimer.singleShot(50, step); w.open_settings(1); check("settings apply live", len(seen) == 2 and seen[0][0] == seen[1][0] == 1 and seen[0][1] != seen[1][1], seen)
