from sonic import dialogs as D, limits as L
from PySide6.QtWidgets import QFileDialog
import glob
w.open_files([S + "/eng/in0.pdf"]); until(lambda: v().pages); wait(.6)
shot("bar_off"); check("no top bar by default", w.ribbon is None and w.dock.isVisible())
w.actions_["layout"].trigger(); wait(.3); R = w.ribbon
check("F10 puts tools on top", R and R.isVisible() and not w.dock.isVisible()); check("thin", R.height() + w.tabs.parentWidget().height() <= 80, R.height())
listed = [k for t in R.TABS for k in t[3].split() if k != "|"]
check("every tool is in the bar", not (set(w.actions_) - set(listed) - {"select", "hand", "open", "undo", "redo", "find", "layout"}), set(w.actions_) - set(listed))
for key in R.cat:
    QTest.mouseClick(R.cat[key], Qt.LeftButton); wait(.1); shot("bar_" + key)
    check("tab " + key, R.b and all(b.isVisible() or w.actions_[k].hidden_ for k, b in R.b.items()) and not R.rh.sizeHint().width() > R.row.width())
w.activateWindow(); until(w.isActiveWindow, 2); print("active", w.isActiveWindow())
(QTest.keyClick(v(), Qt.Key_H) if w.isActiveWindow() else w.actions_["hl"].trigger()); wait(.15); check("H opens its tab", R.cur == "review" and R.b["hl"].isChecked()); shot("bar_caps")
check("options under the bar", w.caps.isVisible() and w.caps.y() < 20)
QTest.mouseClick(R.b["rect"], Qt.LeftButton); wait(.1); check("click picks tool", v().tool == "rect" and R.b["rect"].isChecked() and not R.b["hl"].isChecked())
n = len(v().cache[v().pages[0].uid].items); drag(P(0, 100, 400), P(0, 250, 500)); check("box drawn", until(lambda: len(v().cache[v().pages[0].uid].items) > n, 5))
w.actions_["find"].trigger(); wait(.2); check("find below options", not w.find.geometry().intersects(w.caps.geometry())); w.find.hide()
QTest.mouseClick(R.pin["hand"], Qt.LeftButton); check("pan pinned", v().tool == "hand" and R.pin["hand"].isChecked() and R.cur == "review")
w.resize(980, 700); wait(.2); check("narrow: icons only, all fit", R.rh.sizeHint().width() <= R.row.width(), (R.rh.sizeHint().width(), R.row.width())); shot("bar_narrow"); print("min width", w.minimumSizeHint().width())
w.resize(1500, 900); st.setValue("lang", "en"); st.setValue("theme", "light"); w.look(); wait(.3); shot("bar_en"); st.setValue("size", 1.45); w.look(); wait(.3); shot("bar_big")
st.setValue("size", 1.0); st.setValue("theme", "dark"); st.setValue("lang", "ar"); w.actions_["layout"].trigger(); wait(.2); check("F10 goes back", w.ribbon is None and w.dock.isVisible() and st.value("dock") == "bottom")
# export
d = D.ImageDialog(w, w.tab(), [], {}); d.show(); wait(.1); d.dpi.b[1200].click(); check("1200", d.value() == 1200); d.grab().save(O + "/exp1.png"); d.pages.c.setCurrentIndex(0); d.close()
class Big: w, h, uid = 2384, 1684, v().pages[0].uid
keep = v().pages; w.tab().view.pages = [Big] + list(keep[1:]); d = D.ImageDialog(w, w.tab(), [], {"dpi": 1200}); d.show(); wait(.1); d.grab().save(O + "/exp2.png"); print(d.size.text()); d.close(); w.tab().view.pages = keep
check("limit math", L.real_dpi(595, 842, 1200, ram=8e9) == 1200 and L.real_dpi(2384, 1684, 600, ram=8e9) == 600 and 800 < L.real_dpi(2384, 1684, 1200, ram=8e9) < 1200)
real = D.ImageDialog.exec
def pick(all_, dpi, fmt):
    def f(self):
        self.pages.c.setCurrentIndex(0 if all_ else 1); self.dpi.b[dpi].click(); self.fmt.b[fmt].click(); return 1
    D.ImageDialog.exec = f
from PIL import Image; Image.MAX_IMAGE_PIXELS = None
one = O + "/one picture.jpg"; [os.remove(f) for f in glob.glob(O + "/exp_*.png") + [one] if os.path.exists(f)]
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (one, "")); pick(False, 1200, "jpg"); w.actions_["images"].trigger()
ok = until(lambda: os.path.exists(one) and w.card.isVisible(), 20); im = Image.open(one); p = v().pages[v().cur]
check("one page, 1200 dpi jpg, my name", ok and im.info["dpi"][0] == 1200 and abs(im.width - p.w / 72 * 1200) < 3, (im.info.get("dpi"), im.size)); print(im.size, os.path.getsize(one) // 1024, "KB")
os.makedirs(O + "/many", exist_ok=True); [os.remove(f) for f in glob.glob(O + "/many/*")]
QFileDialog.getExistingDirectory = staticmethod(lambda *a, **k: O + "/many"); pick(True, 300, "png"); w.card.hide(); w.actions_["images"].trigger()
check("all pages 300 png", until(lambda: len(glob.glob(O + "/many/*.png")) == len(v().pages) and w.card.isVisible(), 20), os.listdir(O + "/many"))
check("remembered", '"dpi": 300' in st.value("images") and '"png"' in st.value("images"))
