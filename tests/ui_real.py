# the user's own path on a real AutoCAD sheet with 13,754 hidden comments: snip, export, edit text; no shortcuts taken
from PySide6.QtWidgets import QFileDialog, QToolButton, QPushButton
from sonic import dialogs as D
st.setValue("lang", "en"); st.setValue("dock", "top"); st.setValue("theme", "sand"); st.setValue("size", .85); w.look(); OUT = O + "/real" + os.environ.get("WAYS", "")[:3]; os.makedirs(OUT, exist_ok=True)
F = S + ("/real/m.pdf" if os.path.exists(S + "/real/m.pdf") else "/mv/s0.pdf")
QFileDialog.getSaveFileName = staticmethod(lambda p, t, d="", *a: (OUT + "/" + os.path.basename(d), ""))
clipd = []; A.clip.put_image = lambda im, o=0: clipd.append(im) or True
w.open_files([F]); until(lambda: v().pages and v().cache[v().pages[0].uid].text, 15); v().fit("page"); wait(.3); pg = v().pages[0]; c = lambda: v().cache[pg.uid]
t = time.time(); w.set_tool("snip"); drag(P(0, 300, 300), P(0, 600, 500)); check("snip", until(lambda: clipd and w.card.isVisible(), 15), round(time.time() - t, 2)); print("snip s", round(time.time() - t, 2)); w.card.hide()
D.ImageDialog.exec = lambda self: self.dpi.set(300) if hasattr(self.dpi, "set") else 1
D.ImageDialog.exec = lambda self: 1
t = time.time(); w.actions_["images"].trigger(); check("export", until(lambda: w.card.isVisible(), 40)); print("export s", round(time.time() - t, 2), st.value("lastout"), os.path.getsize(st.value("lastout")) if st.value("lastout") else None); w.card.hide()
def lines(): return sorted((l for l in c().text["lines"] if len(l["text"]) > 5 and abs(l["dir"][0] - 1) < .01), key=lambda l: -l["size"])
print("lines", len(lines()), [round(l["size"], 1) for l in lines()[:3]])
def edit(way, k):
    w.set_tool("edit"); ln = lines()[k]; b = ln["bbox"]; n = w.tab().state_n; new = "NEW " + str(k) + way
    v().zoom_to(1.5) if hasattr(v(), "zoom_to") else None; QTest.mouseClick(v().viewport(), Qt.LeftButton, Qt.NoModifier, P(0, (b[0] + b[2]) / 2, (b[1] + b[3]) / 2)); wait(.15)
    if not v().editor: return check("editor opens " + way, False, ln["text"][:30])
    v().editor.setPlainText(new); wait(.05); t = time.time(); shot("edit_strip")
    if way == "tick":
        bs = [x for x in w.caps.findChildren((QToolButton)) + w.caps.findChildren(QPushButton) if x.isVisible() and ("Done" in x.toolTip() or "Done" in x.text())]; QTest.mouseClick(bs[0], Qt.LeftButton)
    elif way == "enter": QTest.keyClick(v().editor, Qt.Key_Return)
    elif way == "outside": QTest.mouseClick(v().viewport(), Qt.LeftButton, Qt.NoModifier, P(0, 5, 5))
    elif way == "tool": w.actions_["select"].trigger()
    elif way == "ctrl+s": w.actions_["save"].trigger()
    wait(.06); check("typed text stays visible " + way, bool(v().typed) or w.tab().state_n > n); shot("edit_typed"); ok = until(lambda: w.tab().state_n > n and c().text and any(new in l["text"] for l in c().text["lines"]), 12); check("edit by " + way, ok); print(way, "text on page after", round(time.time() - t, 2)); wait(.3); w.card.hide()
W = os.environ.get("WAYS", "tick enter outside tool ctrl+s").split()
for k, way in enumerate(W): edit(way, k)
shot("edit_done")
