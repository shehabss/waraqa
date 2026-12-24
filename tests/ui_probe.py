"""Drives the real window: python tests/ui_probe.py OUTDIR SCENARIO"""
import multiprocessing as mp, os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if __name__ == "__main__":
    T0 = time.perf_counter()
    import faulthandler; faulthandler.dump_traceback_later(40, exit=True)
    sys.stdout.reconfigure(line_buffering=True, encoding="utf-8")
    os.environ["APPDATA"] = os.path.join(sys.argv[1], "appdata", "_".join(sys.argv[2:]).replace("=", "-"))     # own settings, so scenarios can run side by side
    from sonic import procs
    ctx = mp.get_context("spawn")
    warm = {"engine": procs.spawn(ctx, "engine"), "render": [procs.spawn(ctx, "render")]}
    from sonic import app as A
    from PySide6.QtTest import QTest
    from PySide6.QtCore import Qt, QPoint, QPointF
    A.passing = lambda p: "whatsapp" in p.lower()          # the test folder is itself a temp folder
    S = sys.argv[1]; O = S + "/ui"; os.makedirs(O, exist_ok=True); os.makedirs(A.TEMP, exist_ok=True)
    app, st = A.make_app(); st.clear(); [st.setValue(*x.split("=")) for x in sys.argv[3:]]; A.load_look(st)     # extra args: settings the program starts with
    w = A.Main(ctx, warm, st); w.resize(1500, 900); w.show(); app.processEvents()
    print(f"window {time.perf_counter()-T0:.2f}s")
    fails = []
    def check(n, ok, x=""):
        print("PASS" if ok else "FAIL", n, "" if ok else x); ok or fails.append(n)
    def until(f, t=15):
        e = time.perf_counter() + t
        while time.perf_counter() < e:
            app.processEvents()
            if f(): return True
            time.sleep(.002)
        return False
    def wait(s): until(lambda: False, s)
    def shot(n): app.processEvents(); w.grab().save(f"{O}/{n}.png")
    def P(i, x, y):
        r = v().page_rect(i); return QPoint(round(r.x() + x * v().zoom), round(r.y() + y * v().zoom))
    def v(): return w.tab().view
    def drag(a, b, steps=6):
        vp = v().viewport(); QTest.mousePress(vp, Qt.LeftButton, Qt.NoModifier, a)
        for k in range(1, steps + 1): QTest.mouseMove(vp, a + (b - a) * k / steps); app.processEvents()
        QTest.mouseRelease(vp, Qt.LeftButton, Qt.NoModifier, b)
    ns = dict(globals()); exec(open(os.path.join(os.path.dirname(__file__), "ui_" + sys.argv[2] + ".py"), encoding="utf8").read(), ns)
    print("FAILS", fails)
    for t in w.all_tabs(): t.dirty = False
    w.close(); w.shutdown(); os._exit(bool(fails))
