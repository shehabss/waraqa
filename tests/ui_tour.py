# the tour at the first start, the news after an update, the dot on a new tool
import shutil, time
from PySide6.QtTest import QTest
from sonic import tour as R, VERSION
from sonic.settings import Settings
st.clear(); st.setValue("lang", "en" if "lang=en" in sys.argv else "ar"); check("a new user gets the tour", R.due(st) == "tour")
st.setValue("recent", "[]"); check("still due when the first start could not show it", R.due(st) == "tour"); st.remove("newcomer"); n = R.due(st); check("an older copy gets the news, newest first", n and n != "tour" and [x[0] for x in n] == sorted((x[0] for x in n), key=R.number, reverse=True), n)
st.setValue("seen", "1.11.0"); check("only what came since", {x[0] for x in R.due(st)} == {x[0] for x in R.NEWS if R.number(x[0]) > (1, 11, 0)}); st.setValue("seen", VERSION); check("once", R.due(st) is None); st.setValue("seen", "99.0"); check("going back: nothing", R.due(st) is None); st.setValue("seen", "junk"); R.due(st); st.remove("seen")
# the tour
w.welcome("tour"); d = w.tour_; wait(.3); check("tour is up, nothing blocked", d.isVisible() and app.activeModalWidget() is None and d.first and not w.fresh and st.value("seen") == VERSION); W0 = d.size(); seen = set()
for i in range(len(d.cards)):
    a = d.pic.grab().toImage(); wait(.5); b = d.pic.grab().toImage(); check(f"card {i} moves", a != b, d.pic.name); check(f"card {i} same size, text fits", d.size() == W0 and d.l.heightForWidth(d.l.width()) <= d.l.height(), (d.size(), d.l.heightForWidth(d.l.width()), d.l.height()))
    if i in (0, 1, 5): wait(2.4); d.grab().save(f"{O}/tour_{i}.png")
    seen.add(d.t.text()); d.next.click(); app.processEvents()
check("ended by its last button", len(seen) == len(R.TOUR)); wait(.1); check("gone", w.tour_ is d and not any(x.isVisible() for x in app.topLevelWidgets() if isinstance(x, R.Tour)))
d = R.show(w); QTest.keyClick(d, Qt.Key_Left if A.theme.LANG == "ar" else Qt.Key_Right); check("arrow goes on", d.i == 1); QTest.keyClick(d, Qt.Key_Right if A.theme.LANG == "ar" else Qt.Key_Left); check("and back", d.i == 0); QTest.keyClick(d, Qt.Key_Escape); wait(.1); check("Esc closes", not any(x.isVisible() for x in app.topLevelWidgets() if isinstance(x, R.Tour)))
# the news, over an open file
shutil.copyfile(S + "/eng/in0.pdf", O + "/tour.pdf"); w.open_files([O + "/tour.pdf"]); w.welcome(R.news(R.FIRST)); check("waits for the file", until(lambda: isinstance(getattr(w, "tour_", None), R.Tour) and w.tour_ is not d, 10) and w.tab().ready); d = w.tour_; wait(1.5); d.grab().save(O + "/news.png"); check("news", not d.first and d.all.isVisible() and not d.skip.isVisible())
if w.ribbon is None: b = w.dockb["rub"]
else: w.ribbon.open_("review"); b = w.ribbon.b["rub"]
check("dot on the new tool", b.new.isVisible() and w.fresh == ["rub"]); shot("news_dot"); w.palette.popup(); it = [w.palette.l.item(i).text() for i in range(w.palette.l.count())]; check("and in the list", sum(("جديد" in x or "New" in x) for x in it) == 1); w.palette.hide()
d.all.click(); wait(.1); d = w.tour_; check("whole tour from there", d.first and d.isVisible()); d.close()
w.toggle_layout(); wait(.3); q = w.ribbon.cat["review"] if w.ribbon else w.dockb["rub"]; check("dot stays after a new look, on the tab too", q.new.isVisible())
w.actions_["rub"].trigger(); wait(.1); check("used: gone everywhere", not q.new.isVisible() and w.fresh == [] and st.value("fresh") in ("", None) and v().tool == "rub", (w.fresh, st.value("fresh"))); tip = (w.ribbon.b.get("rub") or w.dockb["rub"]).toolTip() if w.ribbon else w.dockb["rub"].toolTip(); check("and from the tip", "جديد" not in tip and "New" not in tip, tip)
w.toggle_layout(); wait(.2); check("not back", not any(getattr(x, "new", None) and x.new.isVisible() for x in w.dockb.values()))
# motion off, settings, reading, closing
st.setValue("motion", "0"); d = R.show(w); wait(.1); a = d.pic.grab().toImage(); wait(.3); check("motion off: a still picture", a == d.pic.grab().toImage() and not d.pic.beat.isActive()); d.close(); st.setValue("motion", "1")
d = Settings(w, 3); d.show(); wait(.2); d.grab().save(O + "/tour_about.png"); bs = [x for x in d.findChildren(A.QPushButton) if x.text() in ("جولة سريعة", "A quick tour")]; bs[0].click(); wait(.1); check("from the settings", w.tour_.isVisible() and w.tour_.first and not d.isVisible()); w.tour_.close()
w.read(True); w.welcome("tour"); wait(.7); check("never over reading", not w.tour_ or not any(x.isVisible() for x in app.topLevelWidgets() if isinstance(x, R.Tour))); w.read(False); check("after it", until(lambda: any(x.isVisible() for x in app.topLevelWidgets() if isinstance(x, R.Tour)), 3))
w.close(); wait(.2); check("closes with the window", not any(x.isVisible() for x in app.topLevelWidgets()), [(type(x).__name__, x.windowTitle()) for x in app.topLevelWidgets() if x.isVisible()]); w.gone = False; w.show()
