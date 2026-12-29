"""What was picked from "Waraqa" in the menu of a right click on files, outside the program (build_tools/Menu.cs puts it there)."""
import json
import os
import subprocess
import sys
import uuid

from PySide6.QtCore import QStandardPaths, QTimer
from PySide6.QtWidgets import QApplication

from . import dialogs as D
from .theme import T

VERBS = ("open", "merge", "pics", "each", "small", "print")


def tool():
    return os.path.join(os.path.dirname(sys.executable), "Menu.exe")


def there():
    """Only the installed program has the menu."""
    from .update import registered
    return bool(getattr(sys, "frozen", False)) and os.path.exists(tool()) and registered(os.path.dirname(sys.executable))


def sync(settings):
    """The menu follows the settings: shown or not, and in the program's language."""
    if there():
        on = settings.value("rightclick", "1") == "1"
        subprocess.Popen([tool(), "/on", "en" if settings.value("lang", "ar") == "en" else "ar"] if on else [tool(), "/off"])


def do(main, verb, files, tries=0):
    main.front()
    if QApplication.activeModalWidget():                 # a question is open: after it
        return QTimer.singleShot(300, lambda: do(main.hub.last, verb, files))
    files = [f for f in files if os.path.exists(f)]
    if verb not in VERBS or not files:
        return main.toast(T("File not found", "الملف مش موجود"))
    globals()["_" + verb](main, files)


def place(main, files):
    """Beside the originals; "" for each file's own folder."""
    from .app import passing
    if not any(passing(f) for f in files):
        return ""
    last = main.settings.value("outdir", "")
    return last if last and os.path.isdir(last) else QStandardPaths.writableLocation(QStandardPaths.DesktopLocation)


def _open(main, files):
    main.open_files(files)


def _merge(main, files):
    main.merge(files)


def _run(main, verb, files, title, **a):
    def done(r):
        made, bad = r["made"], r["bad"]
        why = {"password": T("has a password", "عليه كلمة سر"), "jpg-too-big": T("too large for JPG", "كبير على JPG"), "too-big": T("too big at this density", "كبير على الكثافة دي")}
        note = "\n".join(T("", "\u200f") + f"{n}: {why.get(e, T('did not work', 'ما ظبطش'))}" for n, e in bad[:4])
        if len(bad) > 4:
            note += T(f"\nand {len(bad) - 4} more", f"\nوكمان {len(bad) - 4}")
        if not made:
            return main.toast(note or T("That did not work", "ما ظبطتش"))
        if r.get("sizes"):
            mb = lambda n: f"{n / 1e6:.1f} MB" if n > 1e6 else f"{n / 1e3:.0f} KB"
            b, s = r["sizes"]
            note = T(f"Was {mb(b)}, now {mb(s)}", f"كان {mb(b)} وبقى {mb(s)}") + ("\n" + note if note else "")
        if r.get("lowered"):
            note = T(f"Very big sheets were made at {r['lowered']} DPI.", f"الورق الكبير جدًا طلع {r['lowered']} DPI.") + ("\n" + note if note else "")
        main.saved_card(made[0] if len(made) == 1 else place(main, files) or os.path.dirname(files[0]), None, note, r["count"] if r["count"] > 1 else 0)
    main.job("menu", dict(a, verb=verb, files=files, folder=place(main, files)), title, done, stop=True)


def _pics(main, files):
    try:
        st = json.loads(main.settings.value("images", "{}"))
    except ValueError:
        st = {}
    d = D.Dialog(main, T("Convert to pictures", "تحويل لصور"), T("Convert", "حوّل"),
                 T("One picture for every page, saved beside the file.", "صورة لكل صفحة، وبتتحفظ جنب الملف."))
    fmt = d.row(T("Type", "النوع"), D.Chips([("jpg", "JPG", ""), ("png", "PNG", ""), ("tif", "TIFF", "")], st.get("fmt", "jpg")))
    dpi = d.row(T("Density (DPI)", "الكثافة (DPI)"), D.Chips([(n, str(n), "") for n in (150, 300, 600, 1200)], st.get("dpi") if st.get("dpi") in (150, 300, 600, 1200) else 300))
    if d.exec():
        main.settings.setValue("images", json.dumps({"dpi": dpi.value(), "fmt": fmt.value()}))
        _run(main, "pics", files, T("Converting", "بيحوّل"), dpi=dpi.value(), fmt=fmt.value())


def _each(main, files):
    _run(main, "each", files, T("Converting", "بيحوّل"))


def _small(main, files):
    d, q = main.ask_quality()
    if d.exec():
        _run(main, "small", files, T("Making it smaller", "بيصغّر الملف"), level=q.currentData(), tail=T("_small", "_مضغوط"))


def _print(main, files):
    if len(files) == 1:
        main.open_files(files)
        return when_ready(main.hub.last, files[0])
    out = os.path.join(main.session, T("To print", "للطباعة") + f"_{uuid.uuid4().hex[:4]}.pdf")          # all of them as one, printed once

    def done(r):
        main.open_files([out])
        main.tab().save_as = True
        when_ready(main, out)
    main.job("merge", {"paths": files, "dst": out, "printing": True}, T("Preparing", "بيجهّز"), done)


def when_ready(main, f, left=600):
    """Printing starts by itself once the file is on screen, unless the user went on to something else."""
    m, t = next(((m, t) for m in main.hub.windows for t in m.docs if os.path.normcase(t.path) == os.path.normcase(os.path.abspath(f))), (None, None))
    if t and left and m.tab() is t:
        if t.ready and t.view.pages:
            return m.print_()
        QTimer.singleShot(100, lambda: when_ready(m, f, left - 1))
