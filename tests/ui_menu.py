# what a right click on files outside the program asks for: sonic/shell.py, through the same door as a second start (boot.py)
import json, threading, time, pymupdf as fitz, shutil
from PySide6.QtCore import QTimer
from sonic import shell, boot, dialogs as D
F = O + "/rc"; shutil.rmtree(F, ignore_errors=True); os.makedirs(F)
def pdf(n, k, **a): d = fitz.open(); [d.new_page().insert_text((72, 100), f"{n} {i}") for i in range(k)]; d.save(f"{F}/{n}.pdf", **a); return f"{F}/{n}.pdf"
a, b, c = pdf("ملف 1", 3), pdf("two", 1), pdf("shut", 1, encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y"); shutil.copyfile(S + "/eng/pic.png", F + "/p.png"); shutil.copyfile(S + "/eng/pic.png", F + "/q.png")
open(F + "/p.pdf", "wb").write(b"mine"); has = lambda *n: all(os.path.exists(F + "/" + x) for x in n); idle = lambda: w.busy == 0
def do(v, *f): w.card.hide(); w.toast_.hide(); shell.do(w, v, list(f)); until(idle, 20); wait(.1)
def answer(ok=1, fn=None): D.Dialog.exec = lambda self: (fn and fn(self), ok)[1]
real = D.Dialog.exec
# the list a click leaves behind
l = F + "/waraqa-menu-x.txt"; open(l, "w", encoding="utf8").write(a + "\n" + b + "\n"); o = boot.ordered(["--do=merge", "--list=" + l]); check("list read and gone", o == {"do": "merge", "files": [os.path.abspath(a), os.path.abspath(b)]} and not os.path.exists(l), o); check("a normal start is no order", boot.ordered([a, "--new"]) is None)
l = F + "/own.txt"; open(l, "w").write(a); boot.ordered(["--do=open", "--list=" + l]); check("never deletes another file", os.path.exists(l))
# the pipe of a second start
boot.PIPE = r"\\.\pipe\Waraqa-test-" + str(os.getpid()); br, got = A.Bridge(), []; br.do.connect(lambda v, f: got.append((v, f))); br.files.connect(lambda f: got.append(f)); threading.Thread(target=A.listen, args=(br,), daemon=True).start(); wait(.3)
boot.hand_over({"do": "pics", "files": [a]}); boot.hand_over([b]); check("both kinds arrive", until(lambda: len(got) == 2, 5) and ("pics", [a]) in got and [b] in got, got)
# passing() would send everything to the desktop: the test files live in a temporary folder
A.passing = lambda p: False
do("each", F + "/p.png", F + "/q.png"); check("pictures become PDFs beside them", has("p (2).pdf", "q.pdf") and fitz.open(F + "/q.pdf").page_count == 1); check("nothing is written over", open(F + "/p.pdf", "rb").read() == b"mine"); check("says so", w.card.isVisible() and "2" in w.card.l.text(), w.card.l.text())
answer(); do("pics", a, b, c); n = os.listdir(F + "/ملف 1") if has("ملف 1") else []; check("pages become pictures, many in a folder", len(n) == 3 and has("two.jpg"), (n, os.listdir(F))); check("the closed one is named", "shut.pdf" in w.card.l.text(), w.card.l.text()); w.grab().save(O + "/menu_a.png")
do("pics", a); check("again: a second folder", has("ملف 1 (2)"))
do("small", a, b); check("smaller copies", has("ملف 1_مضغوط.pdf", "two_مضغوط.pdf") or has("ملف 1_small.pdf"), os.listdir(F)); check("originals untouched", fitz.open(a).page_count == 3)
answer(0); n = sorted(os.listdir(F)); do("pics", a); do("small", a); check("cancel does nothing", n == sorted(os.listdir(F)))
answer(); A.QFileDialog.getSaveFileName = staticmethod(lambda *x: (F + "/all.pdf", "")); do("merge", a, b, F + "/p.png"); check("merged in that order", has("all.pdf") and fitz.open(F + "/all.pdf").page_count == 5); until(lambda: w.tab() and w.tab().ready, 8); check("and opened", w.tab() and w.tab().name == "all.pdf")
do("merge", a, c); check("a closed one stops it, by name", w.toast_.isVisible() and "shut.pdf" in w.toast_.l.text(), w.toast_.l.text())
shown = []; A.Main.print_ = lambda self: shown.append((self.tab().name, len(self.tab().view.pages)))
do("print", a); check("one file: printing opens", until(lambda: shown, 8) and shown[-1] == ("ملف 1.pdf", 3), shown); shown.clear(); do("print", a, b); check("several: printed as one", until(lambda: shown, 8) and shown[-1][1] == 4, shown)
do("open", b); check("open", until(lambda: w.tab().name == "two.pdf", 5)); do("open", F + "/gone.pdf"); check("a lost file is said", w.toast_.isVisible()); do("evil", a); check("no other orders", w.toast_.isVisible())
D.Dialog.exec = real; d = D.Dialog(w, "x", "y"); QTimer.singleShot(700, d.reject); shown.clear(); QTimer.singleShot(100, lambda: shell.do(w, "print", [b])); d.exec(); k = list(shown); check("waits for an open question", not k and until(lambda: shown, 8), k)
D.Dialog.exec = lambda self: (self.show(), wait(.3), self.grab().save(O + "/menu_b.png"), self.close(), 0)[-1]; shell.do(w, "pics", [a])
for t in list(w.docs): t.save_as = False
