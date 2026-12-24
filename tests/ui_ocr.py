# a scanned file (pictures only, some turned) becomes one that can be searched and copied; undo, stop, save, read again
from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QApplication
from PIL import Image, ImageFilter
import pymupdf as fitz
from sonic import dialogs as D, theme, ocr
d = fitz.open(); p = d.new_page()
p.insert_htmlbox(fitz.Rect(60, 60, 540, 500), '''<div style="font-family:sans-serif;font-size:13px"><h2>Invoice No. 4471 - March 2024</h2><p>The quick brown fox jumps over the lazy dog.</p>
<p dir="rtl">تم استلام الأعمال الخرسانية للدور الأرضي بعد المعاينة، وجميع الأعمال مطابقة للمواصفات.</p>
<p dir="rtl">رقم العقد 1234 بتاريخ 15/03/2024 لشركة ABC Construction بقيمة 250000 جنيه.</p><p>GROUND FLOOR PLAN SCALE 1:100</p></div>''')
pm = p.get_pixmap(dpi=250, colorspace=fitz.csGRAY); im = Image.frombytes("L", (pm.width, pm.height), pm.samples).rotate(1, fillcolor=255).filter(ImageFilter.GaussianBlur(.8)); im.save(O + "/scan.png")
def scan(name, n, words=False):
    q = fitz.open()
    for i in range(n):
        g = q.new_page(width=595, height=842); g.insert_image(g.rect, filename=O + "/scan.png"); g.set_rotation((0, 90, 180)[i % 3])
    if words:
        g = q.new_page(); g.insert_text((72, 100), "This page already has quite a few real words in it, enough to leave alone")
    q.save(O + "/" + name); return O + "/" + name
f = scan("scan.pdf", 3, True)
w.open_files([f]); check("open", until(lambda: v().pages and w.tab().ready)); t = w.tab()
c = lambda i=0: v().cache[v().pages[i].uid]
seen = []
def answer(ok=True, name=None):
    def go():
        x = QApplication.activeModalWidget()
        if not isinstance(x, D.ReadDialog): return QTimer.singleShot(50, go)
        seen.append(x)
        if name: x.grab().save(f"{O}/{name}.png")
        x.accept() if ok else x.reject()
    QTimer.singleShot(150, go)
msg = lambda: w.toast_.l.text() if w.toast_.isVisible() else ""
answer(name="ocr_dialog"); w.actions_["ocr"].trigger(); T1 = time.perf_counter()
check("busy", until(lambda: w.busy, 5)); until(lambda: "/" in msg(), 8); shot("ocr_busy")
check("read", until(lambda: t.dirty, 25)); print(f"  3 pages in {time.perf_counter()-T1:.1f} s"); check("told", until(lambda: "3" in msg(), 3), msg()); shot("ocr_done")
for need, n in (("استلام الأعمال", 3), ("quick brown", 3), ("العقد 1234", 3), ("ABC Construction", 3), ("already has quite", 1)):
    w.find.open_(); w.find.e.setText(need); check("find " + need, until(lambda: len(v().hits) == n, 5), len(v().hits))
w.find.e.setText("استلام الأعمال"); until(lambda: len(v().hits) == 3, 5); wait(.4); shot("ocr_find"); w.find.close_()
until(lambda: c().text is not None, 5); tx = [l["text"] for l in c().text["lines"]]; print(tx); check("mixed line in order", any("رقم العقد 1234 بتاريخ 15/03/2024 لشركة ABC Construction بقيمة 250000 جنيه" in l for l in tx), tx)
t.undo(); check("undo", until(lambda: not t.dirty, 5)); t.redo(); check("redo", until(lambda: t.dirty, 5))
# reading again adds nothing: the pages have words now
answer(); w.actions_["ocr"].trigger(); until(lambda: w.busy, 4); check("nothing twice", until(lambda: not w.busy and ("مفيش كلام" in msg() or "No words" in msg()), 15), msg())
t.save(); check("saved", until(lambda: not t.dirty, 8)); q = fitz.open(f); check("in the file", all("quick" in q[i].get_text() for i in range(3)) and len(q) == 4); q.close()
# as text
from sonic import jobs
jobs.to_text(fitz, {"file": f, "dst": O + "/scan.txt"}, lambda *a: None); s = open(O + "/scan.txt", encoding="utf-8-sig").read(); check("text file in order", "رقم العقد 1234 بتاريخ 15/03/2024 لشركة ABC" in s, s[:300])
# stop in the middle
g = scan("long.pdf", 40); w.open_files([g]); until(lambda: w.tab() is not t and w.tab().ready); t2 = w.tab()
answer(); w.actions_["ocr"].trigger(); check("long runs", until(lambda: "/ 40" in msg() and " 0 /" not in msg(), 15), msg()); import subprocess
kids = lambda: subprocess.run(["powershell", "-NoProfile", "-c", f"(Get-CimInstance Win32_Process -Filter \"Name='Reader.exe' and ParentProcessId={boss}\").Count"], capture_output=True, text=True).stdout.strip()
boss = next(x.pid for x in mp.active_children() if x.name == "sonic-jobs"); check("readers at work", kids() not in ("", "0"), kids()); w.toast_.b.click()
check("stopped", until(lambda: not w.busy, 5)); check("unchanged", not t2.dirty and ("وقف" in msg() or "Stopped" in msg()), msg())
wait(1); check("no readers left", kids() in ("", "0"), kids())
# a Windows without Arabic, and one without any language
for have, n in ((["en-US"], "noar"), ([], "none")):
    x = D.ReadDialog(w, have, 3); x.show(); app.processEvents(); x.grab().save(f"{O}/ocr_{n}.png"); check("dialog " + n, x.lang is None and bool(x.which) == bool(have)); x.close()
