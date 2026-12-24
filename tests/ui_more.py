from PySide6.QtCore import QTimer, QMimeData
from PySide6.QtGui import QPdfWriter, QPainter, QFont, QPageSize
from PySide6.QtWidgets import QDialog, QApplication
from sonic import dialogs as D, theme
import json, pymupdf as fitz
if theme.LANG != "ar": w.toggle_lang()
c = lambda i=0: v().cache[v().pages[i].uid]
lines = lambda i=0: [l["text"] for l in c(i).text["lines"]] if c(i).text else []
# a PDF made by another program (Qt), Arabic + English
q = QPdfWriter(O + "/other.pdf"); q.setPageSize(QPageSize(QPageSize.A4)); q.setResolution(300); p = QPainter(q)
for n, f in enumerate(("Dubai", "Calibri", "Times New Roman", "Segoe UI")):
    g = QFont(f); g.setPointSize(18); p.setFont(g); p.drawText(200, 300 + n * 260, f"تقرير المشروع رقم 45 {f}"); p.drawText(200, 400 + n * 260, f"Report for {f} 2026")
p.end()
w.open_files([O + "/other.pdf"]); check("open other", until(lambda: v().pages and c().text is not None)); print(lines())
w.find.open_(); w.find.e.setText("المشروع"); ok = until(lambda: len(v().hits) >= 2, 3); check("find arabic in other", ok, len(v().hits)); w.find.close_()
w.set_tool("edit")
for want, new in (("Report for Calibri", "Approved 2026"), ("Dubai", "تم الاعتماد من المدير")):
    ln = next((l for l in c().text["lines"] if want in l["text"]), None)
    check("line " + want, ln is not None)
    if ln:
        b = ln["bbox"]; QTest.mouseClick(v().viewport(), Qt.LeftButton, Qt.NoModifier, P(0, (b[0] + b[2]) / 2, (b[1] + b[3]) / 2)); wait(.05)
        v().editor.setPlainText(new); v().editor.finish(); check("edited " + want, until(lambda: new in lines(), 4), lines())
wait(.3); shot("other")
# crash of the editing process: work must survive
w.engine.w.proc.terminate(); until(lambda: not w.tab().ready, 5); check("recovered", until(lambda: w.tab().ready and w.tab().dirty and v().pages and "Approved 2026" in lines(), 12))
# pages
w.open_files([S + "/eng/in0.pdf"]); until(lambda: v().pages and c().text); t0 = w.tab(); u = [p.uid for p in v().pages]
w.toggle_side(); w.put_pages(t0, [u[0]], t0, 3)
check("drag page", until(lambda: [p.uid for p in v().pages] == [u[1], u[2], u[0], u[3]], 3))
w.delete_pages([0]); check("delete page", until(lambda: len(v().pages) == 3, 3)); t0.undo(); check("undo delete", until(lambda: len(v().pages) == 4, 3))
wait(.6); shot("pages")
# dialogs
def grab(d, n, t=.2): d.show(); wait(t); d.grab().save(f"{O}/{n}.png")
d = D.ImageDialog(w, t0, [], {}); grab(d, "dlg_images"); d.close()
d = D.StampDialog(w, t0, []); grab(d, "dlg_stamp"); d.close()
d = D.PrintDialog(w, t0, []); d.show(); d.printer.setCurrentIndex(d.printer.findData("Microsoft Print to PDF")); check("printer ready", until(lambda: d.caps and d.thumb, 15)); wait(.2); d.grab().save(f"{O}/dlg_print.png")
a = d.args(); w1 = d.w; d.close(); out = os.path.abspath(O + "/printed.pdf"); os.path.exists(out) and os.remove(out); res = []
t0.snapshot(lambda s: w.prints.run("print", dict(a, file=s["file"], title="t", output=out), lambda r, e: res.append((r, e)), worker=w1))
check("print through app", until(lambda: res, 15) and res[0][1] is None, res); w1.stop()
# password
fitz.open(S + "/eng/in0.pdf").save(O + "/locked.pdf", encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="123", owner_pw="456")
def fill():
    x = QApplication.activeModalWidget()
    if isinstance(x, D.PasswordDialog): x.a.setText("123"); x.accept()
    else: QTimer.singleShot(50, fill)
fill(); w.open_files([O + "/locked.pdf"]); check("password file", until(lambda: w.tab() and w.tab().path.endswith("locked.pdf") and v().pages and c().base is not None, 6))
n = len(w.all_tabs()); w.close_tab(w.tabs.currentIndex()); check("close tab", len(w.all_tabs()) == n - 1)
