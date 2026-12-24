# bars follow the page colour, every layer a visible step from the next, and everything comes back as it was
from PySide6.QtGui import QColor
import sonic.theme as TH
from sonic.view import PAPER
from sonic import theme as th2
L = lambda c: (lambda q: .2126 * (q.redF() ** 2.2) + .7152 * (q.greenF() ** 2.2) + .0722 * (q.blueF() ** 2.2))(QColor(c))
ratio = lambda a, b: (max(L(a), L(b)) + .05) / (min(L(a), L(b)) + .05)
for k, s in TH.SKINS.items():
    page = PAPER[k][1] if not PAPER[k][2] else PAPER[k][0]
    check("text readable " + k, ratio(s["text"], s["card"]) > 7 and ratio(s["dim"], s["card"]) > 4.4, (ratio(s["text"], s["card"]), ratio(s["dim"], s["card"])))
    check("page, around, bar differ " + k, ratio(page, s["canvas"]) > 1.15 and ratio(page, s["card"]) > 1.15 and ratio(s["line"], page) > 1.8, (ratio(page, s["canvas"]), ratio(page, s["card"]), ratio(s["line"], page)))
st.setValue("theme", "sand"); w.look(); w.open_files([S + "/eng/in0.pdf"]); until(lambda: v().pages and v().cache[v().pages[0].uid].text, 8); wait(.3); A_ = w.actions_
v().verticalScrollBar().setValue(0); wait(.2); base = dict(TH.C); sheet = app.styleSheet(); before = w.grab().toImage()
for layout in ("floating", "top"):
    if layout == "top": A_["layout"].trigger(); v().verticalScrollBar().setValue(0); wait(.3); before = w.grab().toImage()
    A_["read"].trigger(); wait(.2); w.set_paper("night"); wait(.3); g = w.readw.grab().toImage(); c = g.pixelColor(g.width() // 2, 3); check("bar dark in night, sand theme " + layout, c.lightness() < 90, c.name())
    z = w.zoomw.grab().toImage(); check("page box dark too " + layout, z.pixelColor(z.width() // 2, 3).lightness() < 90); check("message dark too " + layout, w.toast_.isVisible() and w.toast_.grab().toImage().pixelColor(w.toast_.width() // 2, 3).lightness() < 90)
    A_["read"].trigger(); wait(.5); check("sand comes back " + layout, dict(TH.C) == base and app.styleSheet() == sheet)
    w.toast_.hide(); v().verticalScrollBar().setValue(0); wait(.2); before_ok = w.grab().toImage(); n = sum(before.pixelColor(x, y) != before_ok.pixelColor(x, y) for x in range(0, before.width(), 7) for y in range(0, before.height(), 7)) if before.size() == before_ok.size() else -1; before.save(f"{O}/x_{layout}0.png"); before_ok.save(f"{O}/x_{layout}1.png"); check("window looks exactly as before " + layout, 0 <= n < 40, n); w.set_paper("white")
w.set_paper("night"); wait(.2); check("work view night: bars match", QColor(TH.C["bar"]).lightness() < 90); shot("s_work"); st.setValue("theme", "light"); w.look(); wait(.2); check("choosing a theme wins", v().paper == "white" and TH.C["bar"] == "#FFFFFF" and st.value("paper") == "white")
w.set_paper("cream"); st.setValue("lang", "en"); w.look(); wait(.2); check("language change keeps the colour", v().paper == "cream" and TH.C["canvas"] == TH.SKINS["cream"]["canvas"]); A_ = w.actions_; A_["read"].trigger(); wait(.2); check("english speed", w.speedl.text() == "Line / 5 s", w.speedl.text()); shot("s_en"); w.close_tab(0); wait(.3); check("closing the file leaves reading", not w.reading and w.topw.isVisible())
