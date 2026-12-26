# Ctrl+S goes into the same file at once; closing always knows what is not saved yet
import random, stat, pymupdf
from PySide6.QtWidgets import QMessageBox, QFileDialog
W = O + "/ctrls_whatsapp"; os.makedirs(W, exist_ok=True); asked, boxes, pickb = [], [], ["Cancel"]
QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: asked.append(a[2]) or ("", ""))
def ex(m): boxes.append(m.text()); m.show(); b = [x for x in m.buttons() if x.text() in pickb]; b and b[0].click(); m.hide(); return 0
A.QMessageBox.exec = ex
w.show(); w.activateWindow()
def fresh(n):
    f = f"{W}/{n}.pdf"; os.path.exists(f) and os.chmod(f, stat.S_IWRITE | stat.S_IREAD); d = pymupdf.open(); d.new_page().insert_text((60, 100), "Hello"); d.save(f); d.close(); w.open_files([f]); t = w.docs[-1]; until(lambda: t.ready and t.view.cache[t.view.pages[0].uid].text); return f, t
def text(f): d = pymupdf.open(f); s = d[0].get_text() + " ".join(a.info["content"] for a in d[0].annots()); d.close(); return s
def idle(t, n=10): return until(lambda: not t.dirty and not t.flying and not t.saving and not t.later, n)
def ctrls(): w.actions_["save"].trigger()
def add(t, s): t.op("add_text", uid=t.view.pages[0].uid, pt=(80, 300), text=s, style=dict(w.styles["text"]))
f, t = fresh("a"); u = t.view.pages[0].uid
check("save is ready from the start", w.actions_["save"].isEnabled() and w.actions_["save"].shortcut().toString() == "Ctrl+S"); ctrls(); check("nothing new: says so", until(lambda: w.savew.isVisible() and w.savew.l.text() in ("Already saved", "محفوظ أصلًا"), 4), w.savew.l.text())
t.view.open_text(u, (80, 300)); t.view.editor.setPlainText("typing"); ctrls(); check("words still being typed are saved", idle(t) and "typing" in text(f)); check("same file, no question", not asked and os.path.samefile(t.path, f) and not boxes, (asked, t.path, f, boxes, t.dirty, t.flying, t.saving, text(f))); check("says where", until(lambda: "WhatsApp" in w.toast_.l.text(), 2), w.toast_.l.text())
add(t, "one"); ctrls(); add(t, "two"); ctrls(); check("twice quickly: both are in", idle(t) and "one" in text(f) and "two" in text(f), text(f))
h = open(f, "rb"); add(t, "three"); ctrls(); check("another program only reading it does not stop it", idle(t)); h.close(); check("is in", "three" in text(f), (text(f), boxes, t.dirty, t.saving)); check("no leftovers", [x for x in os.listdir(W) if "tmp" in x] == [])
os.chmod(f, stat.S_IREAD); add(t, "four"); ctrls(); check("read-only: says so", until(lambda: "read-only" in w.toast_.l.text(), 8) and "four" not in text(f), w.toast_.l.text()); w.toast_.b.click(); check("and can go on", until(lambda: "four" in text(f), 8))
idle(t); os.utime(f, (1, 1)); add(t, "five"); pickb[0] = "Save mine over it"; ctrls(); check("changed outside: asks", until(lambda: "five" in text(f), 8) and len(boxes) == 1, boxes); idle(t)
# closing at once after a change, before the answer is back
boxes.clear(); pickb[0] = "Cancel"; add(t, "six"); w.close_tab(0); check("asks although it was just now", until(lambda: boxes, 6) and w.docs and "Save your changes" in boxes[0], boxes)
boxes.clear(); pickb[0] = "Save"; t.view.open_text(u, (80, 400)); t.view.editor.setPlainText("last words"); w.close_tab(0); check("Save: in the same file, then closed", until(lambda: not w.docs, 8) and "last words" in text(f) and "six" in text(f) and not asked, (boxes, asked))
f, t = fresh("b"); boxes.clear(); w.close_tab(0); check("no change: no question", until(lambda: not w.docs, 3) and not boxes)
f, t = fresh("c"); add(t, "seven"); pickb[0] = "Cancel"; w.close(); check("closing the window asks too", until(lambda: boxes, 6) and w.isVisible() and w.docs); pickb[0] = "Don't save"; boxes.clear(); w.close_tab(0); check("don't save", until(lambda: not w.docs, 6) and "seven" not in text(f))
# in any order and at any speed: a file never goes away with a change that is neither saved nor asked about
random.seed(4); lost = []; quiet = 0; pickb[0] = "Don't save"
for k in range(25):
    f, t = fresh(f"r{k % 5}"); boxes.clear(); word = ""
    for n in range(random.randint(1, 3)):
        word = f"w{k}x{n}"; add(t, word); random.random() < .3 and wait(random.random() * .06)
        for _ in range(random.randint(0, 2)): ctrls(); random.random() < .4 and wait(random.random() * .05)
    w.close_tab(0); until(lambda: not w.docs, 8) or lost.append((k, "still open"))
    if not boxes: quiet += 1; word in text(f) or lost.append((k, word))
print("closed quietly", quiet, "of 25"); check("nothing lost without asking", not lost, lost)
