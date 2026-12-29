# presses every single command and demands a visible result. Settings as the user has them: English, tools on top, sand.
import shutil, pymupdf
from PySide6.QtWidgets import QFileDialog, QDialog
from sonic import dialogs as D, settings as Z
st.setValue("lang", "en"); st.setValue("dock", "top"); st.setValue("theme", "sand"); st.setValue("size", .85); w.look()
W = S + "/WhatsApp Files"; os.makedirs(W, exist_ok=True); OUT = O + "/desk"; shutil.rmtree(OUT, ignore_errors=True); os.makedirs(OUT)
A.QStandardPaths.writableLocation = staticmethod(lambda *_: OUT)
src = os.path.normpath(W + "/Plan from chat.pdf"); shutil.copyfile(S + "/mv/s0.pdf", src); stamp0 = os.path.getmtime(src)
asked = []; answer = [None]
def ask(self, title="", start="", *a):
    asked.append(start); return (answer[0] or start, "")
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: ask(*a)); QFileDialog.getExistingDirectory = staticmethod(lambda p, t, d="": asked.append(d) or d)
opened = []; QFileDialog.getOpenFileName = staticmethod(lambda *a, **k: (opened[-1], "")); QFileDialog.getOpenFileNames = staticmethod(lambda *a, **k: ([opened[-1]], ""))
got = []; A.clip.put_image = lambda im, o=0: got.append(im) or True
revealed = []; A.Main.reveal = lambda self, p: revealed.append(p)
A.QMessageBox.question = staticmethod(lambda *a, **k: A.QMessageBox.Yes)
tried = {}
def go(k): tried[k] = 1; assert w.actions_[k].isEnabled(), k + " is greyed out"; w.actions_[k].trigger(); app.processEvents()
def state(): return w.tab().state_n
def changes(k, f=None):
    n = state(); go(k); f and f(); ok = until(lambda: state() > n and w.tab().can_undo is not None, 6); wait(.12); check(k, ok); return ok
def doc():
    r = []; w.engine.call("snapshot", w.tab().did, {}, lambda x, _, e: r.append(x)); until(lambda: r); return pymupdf.open(r[0]["file"])
def saved(k, name):
    w.card.hide(); n = len(asked); go(k); ok = until(lambda: w.card.isVisible(), 20); p = st.value("lastout")
    check(k, ok and os.path.exists(p) and (name in os.path.basename(p) or os.path.isdir(p) and os.listdir(p)) and os.path.normcase(os.path.abspath(p)).startswith(os.path.normcase(os.path.abspath(OUT))) and "In:" in w.card.l.text(), (ok, p, asked[n:])); return p
w.open_files([src]); until(lambda: v().pages and v().cache[v().pages[0].uid].text, 10); v().fit("page"); wait(.3); c = lambda: v().cache[v().pages[v().cur].uid]
# tools that wait for the mouse
for k, a, b in (("rect", (80, 380), (160, 400)), ("cloud", (200, 540), (330, 640)), ("ellipse", (240, 660), (300, 700)), ("arrow", (400, 560), (480, 620)), ("line", (400, 640), (480, 700)), ("pen", (400, 720), (470, 760)),
                ("hl", (62, 416), (150, 417)), ("marker", (62, 470), (200, 471)), ("underline", (62, 416), (150, 417)), ("strike", (62, 416), (150, 417))):
    changes(k, lambda: drag(P(0, *a), P(0, *b)))
D.NoteDialog.exec = lambda self: self.e.setPlainText("check this") or 1; changes("note", lambda: QTest.mouseClick(v().viewport(), Qt.LeftButton, Qt.NoModifier, P(0, 500, 300)))
n = len(c().items); check("eleven marks on the page", n == 11, n)
k = state(); go("rub"); drag(P(0, 430, 710), P(0, 440, 770)); check("rub", until(lambda: state() > k and w.tab().can_undo == "rub", 5)); n = len(c().items)
go("text"); QTest.mouseClick(v().viewport(), Qt.LeftButton, Qt.NoModifier, P(0, 300, 720)); wait(.1); check("text", v().editor is not None); v().editor.setPlainText("hello"); v().editor.finish(); check("text lands", until(lambda: len(c().items) == n + 1, 5))
go("edit"); QTest.mouseClick(v().viewport(), Qt.LeftButton, Qt.NoModifier, P(0, 90, 55)); wait(.15); check("edit", v().editor is not None); v().editor and (v().editor.setPlainText("New title"), v().editor.finish()); check("edit lands", until(lambda: "New title" in doc()[0].get_text(), 5))
go("move"); until(lambda: v().objs.get(v().pages[0].uid, (0, []))[1], 5); n0 = state(); drag(P(0, 370, 150), P(0, 400, 230)); check("move", until(lambda: state() > n0, 5)); until(lambda: v().ghost is None, 5)
n0 = state(); go("erase"); drag(P(0, 435, 444), P(0, 500, 470)); check("erase", until(lambda: state() > n0, 5) and "in form" not in doc()[0].get_text())
opened.append(O + "/box.png"); __import__("PIL.Image").Image.new("RGB", (200, 100), "purple").save(opened[-1])
changes("image", lambda: drag(P(0, 480, 60), P(0, 580, 110)))
D.SignDialog.exec = lambda self: setattr(self, "path", opened[-1]) or 1; changes("sign", lambda: drag(P(0, 480, 700), P(0, 570, 740)))
go("snip"); drag(P(0, 60, 90), P(0, 210, 190)); check("snip copies, shows preview", until(lambda: got and w.card.isVisible() and w.card.pic.isVisible(), 6) and "Ctrl+V" in w.card.l.text()); wait(.3); shot("all_snip")
w.card.row.itemAt(0).widget().click(); check("snip save as file", until(lambda: st.value("lastout", "").endswith("_snip.png"), 3) and os.path.exists(st.value("lastout")) and OUT in st.value("lastout").replace("\\", "/"), st.value("lastout"))
go("measure"); drag(P(0, 60, 250), P(0, 360, 250)); wait(.2); check("measure", w.toast_.isVisible() and "mm" in w.toast_.l.text() or "m" in w.toast_.l.text(), w.toast_.l.text())
go("hand"); check("hand", v().tool == "hand"); go("select"); check("select", v().tool == "select")
# pages
D.StampDialog.exec = lambda self: 1
def pages(k, d, f=None):
    n = len(v().pages); go(k); f and f(); check(k, until(lambda: len(v().pages) == n + d, 6), (n, len(v().pages))); wait(.1)
pages("blank", 1); opened.append(S + "/eng/in0.pdf"); pages("insert", 4); pages("delpage", -1); v().goto(0); wait(.1)
r0 = v().pages[0].w; go("rotate"); check("rotate", until(lambda: abs(v().pages[0].w - r0) > 50, 5)); go("undo"); check("undo", until(lambda: v().pages[0].w == r0, 5)); go("redo"); check("redo", until(lambda: v().pages[0].w != r0, 5)); go("undo"); until(lambda: v().pages[0].w == r0, 5)
r1 = v().pages[1].w; go("rotall"); check("rotall", until(lambda: v().pages[0].w != r0 and v().pages[1].w != r1, 5)); go("undo"); until(lambda: v().pages[0].w == r0, 5)
changes("stamp"); go("crop"); drag(P(0, 40, 40), P(0, 580, 800)); check("crop", until(lambda: v().pages[0].w < r0 - 20, 5)); go("undo"); until(lambda: v().pages[0].w == r0, 5)
changes("flatten"); go("pages"); check("pages", w.side.isVisible()); go("pages")
# view
for k in ("fitw", "actual", "fitp"): z = v().zoom; go(k); wait(.1); check(k, v().zoom != z, z)
for k in ("single", "two", "scroll2", "scroll"): go(k); wait(.1); check(k, v().flow == k)
for k in ("cream", "grey", "night", "black", "white"): go("paper"); check("paper " + k, v().paper == k and w.toast_.isVisible())
go("read"); wait(.2); check("read", w.isFullScreen() and not w.topw.isVisible()); go("read"); wait(.2); check("read off", w.topw.isVisible()); v().goto(0); v().fit("page"); wait(.2)
go("find"); check("find", w.find.isVisible()); w.find.close_()
Z.Settings.exec = lambda self: tried.setdefault("dlg", []).append(self.page()) or 0
for k, pg in (("settings", 0), ("keys", 2), ("about", 3)): go(k); check(k, tried["dlg"][-1] == pg)
go("tour"); check("tour", w.tour_.isVisible() and w.tour_.first); w.tour_.close()
go("lang"); wait(.2); check("lang", theme.LANG == "ar") if "theme" in globals() else None; go("lang"); go("layout"); check("layout", w.ribbon is None); go("layout"); check("layout back", w.ribbon is not None)
# things that write files: the original sits in a hidden WhatsApp folder, so nothing may land there
D.ImageDialog.exec = lambda self: 1; p = saved("images", "_1.jpg"); wait(.3); shot("all_export"); check("opens on this page only", D.ImageDialog(w, w.tab(), [], {}).pages.value() == [0])
w.toast_.hide(); go("window"); check("window: alone already, says so", w.toast_.isVisible() and len(w.hub.windows) == 1)
go("lastout"); check("lastout", revealed and os.path.samefile(revealed[-1], p)); w.card.row.itemAt(0).widget().click(); check("Open folder button", len(revealed) == 2)
saved("totext", ".txt"); saved("extract", "_1.pdf"); saved("splitall", "_pages"); D.Dialog.exec = lambda self: 1; saved("compress", "_small.pdf")
D.MergeDialog.exec = lambda self: self.add([S + "/eng/in0.pdf"]) or 1; k0 = len(w.all_tabs()); saved("merge", "Merged.pdf"); check("merged opens", until(lambda: len(w.all_tabs()) == k0 + 1, 5)); w.close_tab(k0); w.tabs.setCurrentIndex(0); wait(.2)
opened.append(S + "/mv/s0.pdf"); go("compare"); check("compare", until(lambda: len(w.all_tabs()) == k0 + 1, 15)); w.all_tabs()[-1].save_as = False; w.all_tabs()[-1].dirty = False; w.close_tab(k0); w.tabs.setCurrentIndex(0); wait(.3)
n = len(asked); go("save"); check("WhatsApp file: saved in itself, no question", until(lambda: not w.tab().dirty, 8) and w.tab().path == src and len(asked) == n and os.path.getmtime(src) != stamp0, w.tab().path); saved("saveas", "Plan from chat.pdf"); check("kept elsewhere", OUT in w.tab().path.replace("\\", "/"), w.tab().path); shot("all_saved")
until(lambda: w.card.isVisible() and os.path.normcase(os.path.abspath(st.value("lastout") or "")) == os.path.normcase(os.path.abspath(w.tab().path)), 5); saved("saveas", "copy.pdf"); D.PasswordDialog.exec = lambda self: self.a.setText("abc") or 1; saved("protect", "_protected.pdf"); wait(.4)
w.actions_["unprotect"].setEnabled(True); w.tab().info["encrypted"] = True; saved("unprotect", "_open.pdf")
opened.append(S + "/eng/in90.pdf"); go("open"); check("open", until(lambda: w.tab() and w.tab().name == "in90.pdf" and w.tab().ready, 5))
D.PrintDialog.exec = lambda self: tried.update(printdlg=1) or 0; go("print"); check("print opens its window", tried.get("printdlg"))
D.ReadDialog.exec = lambda self: tried.update(readdlg=1) or 0; go("ocr"); check("reading a scan opens its window", tried.get("readdlg"))
missed = [k for k, a in w.actions_.items() if k not in tried]; check("no command left out", not missed, missed)
# closing in the middle of a job
w.busy = 1; asks = []; A.QMessageBox.exec = lambda self: asks.append(self.text()) or 0; w.close(); check("warns before losing a job", asks and w.isVisible()); w.busy = 0
