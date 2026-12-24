import shutil, pymupdf as fitz
from PySide6.QtWidgets import QApplication, QMessageBox
f = O + "/inplace.pdf"; shutil.copyfile(S + "/eng/in0.pdf", f)
c = lambda i=0: v().cache[v().pages[i].uid]
w.open_files([f]); until(lambda: v().pages and c().text)
def box(x):
    n = len(c().items); w.set_tool("rect"); drag(P(0, x, 220), P(0, x + 60, 280)); until(lambda: len(c().items) == n + 1)
for k in range(2):
    box(80 + 100 * k); w.tab().save(); check(f"save in place {k+1}", until(lambda: not w.tab().dirty, 8))
    d = fitz.open(f); check("on disk", len(list(d[0].annots())) == k + 1 and d.page_count == 4); d.close()
check("no leftovers", not os.path.exists(f + ".sonic.tmp"))
w.tab().undo(); check("undo after save", until(lambda: len(c().items) == 1 and w.tab().dirty, 4))
# another program holds the file: must warn, never lose the original
import ctypes
K = ctypes.windll.kernel32; K.CreateFileW.restype = ctypes.c_void_p; K.CreateFileW.argtypes = [ctypes.c_wchar_p, ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p]; K.CloseHandle.argtypes = [ctypes.c_void_p]
h = K.CreateFileW(f, 0x80000000, 1, None, 3, 0, None); w.tab().save(); check("busy file reported", until(lambda: w.toast_.isVisible() and "برنامج تاني" in w.toast_.l.text() or "another program" in w.toast_.l.text(), 8), w.toast_.l.text()); K.CloseHandle(h)
d = fitz.open(f); check("original intact", d.page_count == 4 and len(list(d[0].annots())) == 2); d.close()
w.tab().save(); check("save after release", until(lambda: not w.tab().dirty, 8))
# close with unsaved work -> asks; choose "don't save"
box(300); asked = []
def answer():
    m = QApplication.activeModalWidget()
    if isinstance(m, QMessageBox): asked.append(m.text()); m.buttons()[[b.text() for b in m.buttons()].index(next(b.text() for b in m.buttons() if b.text() in ("Don't save", "ما تحفظش")))].click()
    else: QTimer.singleShot(30, answer)
from PySide6.QtCore import QTimer
answer(); w.close_tab(0); check("asked before losing work", len(asked) == 1 and not w.all_tabs(), asked)
# rotated page markup lands where drawn
g = O + "/rot.pdf"; shutil.copyfile(S + "/eng/in90.pdf", g); w.open_files([g]); until(lambda: v().pages and c().text)
box(100); r = c().items[-1]["rect"]; check("rotated markup", abs(r[0] - 100) < 4 and abs(r[1] - 220) < 4, r); wait(.2); shot("rot")
