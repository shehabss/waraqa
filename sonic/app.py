"""Main window."""
import json
import math
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import uuid
from types import SimpleNamespace

from PySide6.QtCore import (QEasingCurve, QEvent, QObject, QPoint, QPointF, QPropertyAnimation, QRect, QStandardPaths, QRectF, QSettings, QSize,
                            Qt, QTimer, QUrl, Signal)
from PySide6.QtGui import QAction, QColor, QDesktopServices, QFont, QIcon, QImage, QKeySequence, QPainter, QPen, QPixmap, QShortcut
from PySide6.QtWidgets import (QApplication, QButtonGroup, QColorDialog, QComboBox, QDoubleSpinBox, QFileDialog, QGraphicsOpacityEffect,
                               QFrame, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QMainWindow, QMenu,
                               QMessageBox, QProgressBar, QPushButton, QSizePolicy, QSpinBox, QStackedWidget, QStyle,
                               QStyledItemDelegate, QTabBar, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)

from . import AUTHOR, NAME, NAME_AR, VERSION, clip, dialogs as D
from . import shell, theme, tour
from .ipc import Engine, Jobs, RenderPool
from .textutil import fold
from .theme import T
from .pages import PageList
from .settings import Settings
from .tabbar import TabBar
from .view import PAPER, View

APP = NAME
TEMP = os.path.join(tempfile.gettempdir(), NAME)
RED, YEL = (.9, .13, .13), (1, .88, .1)
COLORS = [(.9, .13, .13), (1, .55, 0), (1, .88, .1), (.1, .66, .3), (.07, .45, .9), (.55, .2, .8), (.08, .08, .08), (1, 1, 1)]
SHAPES = ["rect", "cloud", "ellipse", "arrow", "line", "pen"]
FLOWS = ("scroll", "single", "two", "scroll2")
PAPERS = (("white", "Normal", "عادي"), ("cream", "Warm, easy on the eyes", "مصفر مريح للعين"), ("grey", "Soft grey", "رمادي هادي"),
          ("night", "Night", "ليلي"), ("black", "Black, for a dark room", "أسود للأوضة الضلمة"))
SECS = (30, 20, 15, 10, 7, 5, 3, 2, 1)          # scrolling by itself: a new line every ...
MARKS = ["hl", "marker", "underline", "strike"]
RUBS = ["rub", "erase"]                          # the eraser for what was drawn; the box that takes things out of the page itself
TOOLS = {"select", "hand", "edit", "move", "text", *RUBS, "note", "snip", "measure", "crop", *SHAPES, *MARKS}
OPENABLE = "PDF, images (*.pdf *.png *.jpg *.jpeg *.tif *.tiff *.bmp *.webp *.xps *.epub)"


def data_dir():
    return os.path.join(os.environ.get("APPDATA", tempfile.gettempdir()), NAME)


def passing(path):
    """Opened from inside WhatsApp, a zip, a mail... : a folder people cannot find again, or that gets wiped."""
    p = os.path.normcase(os.path.abspath(path))
    if os.path.basename(p).startswith("~"):
        return True
    roots = [os.environ.get("TEMP"), os.environ.get("TMP"), os.environ.get("LOCALAPPDATA"), os.environ.get("APPDATA"), os.environ.get("WINDIR")]
    return any(p.startswith(os.path.normcase(os.path.abspath(r)) + os.sep) for r in roots if r)


def btn(icon, tip, fn=None, check=False, size=18, color=None):
    b = QToolButton()
    size = theme.px(size)
    b.ic = (icon, size, color)
    b.setIcon(theme.icon(icon, size, color))
    b.setIconSize(QSize(size, size))
    b.setToolTip(tip)
    b.setAccessibleName(tip)
    b.setCheckable(check)
    b.setCursor(Qt.PointingHandCursor)
    b.setFocusPolicy(Qt.TabFocus)
    if fn:
        b.clicked.connect(lambda *_: fn())
    return b


class Tab(QWidget):
    """One open document."""

    def __init__(self, main, did, path):
        super().__init__()
        self.main, self.did, self.path = main, did, path
        self.styles = main.styles
        self.info, self.toc = {}, []
        self.dirty = False
        self.can_undo = self.can_redo = None
        self.ready = False
        self.save_as = False
        self.flying, self.saving, self.later = 0, False, []
        self.thumbs = {}
        self.pending_image = None
        self.mtime = None
        self.dir = os.path.join(main.session, f"d{did}")
        self.state_n = 0
        self.after_save = None
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.view = View(self, main.engine, main.pool, did)
        lay.addWidget(self.view)

    @property
    def name(self):
        return os.path.basename(self.path)

    # ---- opening --------------------------------------------------------
    def open(self, password=None, recovered=None):
        try:
            self.mtime = os.path.getmtime(self.path)
        except OSError:
            pass
        self.main.engine.call("open", self.did, {"path": recovered or self.path, "dir": self.dir, "password": password},
                              lambda r, _, e: self._opened(r, e, recovered))

    def _opened(self, r, err, recovered):
        if err == "crashed":
            return                  # Main.recover() opens it again
        if err == "password":
            d = D.PasswordDialog(self.main, T("This file has a password", "الملف ده عليه كلمة سر"), T("Open", "افتح"))
            if d.exec():
                self.open(d.a.text())
            else:
                self.main.drop_tab(self)
            return
        if err:
            self.main.drop_tab(self)
            QMessageBox.warning(self.main, APP, T("This file could not be opened.", "الملف ده ما اتفتحش.") + f"\n{self.name}\n\n{err}")
            return
        self.info = r
        self.ready = True
        self.toc = r["toc"]
        self.view.is_form = r["form"]
        self.save_as = r["converted"]
        self.forced_dirty = bool(recovered)
        self.apply(r["state"])
        self.main.tab_ready(self)
        if r["locked"]:
            self.toast(T("The author locked editing on this file.", "صاحب الملف قافل التعديل عليه."),
                       (T("Enter password", "أدخل كلمة السر"), self.unlock))
        elif r["signed"]:
            self.toast(T("This file is digitally signed. Editing it breaks the signature.", "الملف ده متوقّع رقميًا، وأي تعديل هيلغي التوقيع."))

    def unlock(self):
        d = D.PasswordDialog(self.main, T("Owner password", "كلمة سر صاحب الملف"), T("Unlock", "افتح القفل"))
        if d.exec():
            self.main.engine.call("close", self.did)
            self.open(d.a.text())

    # ---- editing --------------------------------------------------------
    def apply(self, st):
        self.state_n += 1
        order = [p[0] for p in st["pages"]]
        changed = order != [p.uid for p in self.view.pages]
        self.dirty = st["dirty"] or getattr(self, "forced_dirty", False)
        self.can_undo, self.can_redo = st["undo"], st["redo"]
        self.view.set_state(st)
        if changed and self.state_n > 1:
            self.main.engine.call("toc", self.did, None, lambda r, _, e: r and self._toc(r["toc"]))
        self.main.sync(self)

    def _toc(self, t):
        self.toc = t
        self.main.side.refresh(self)

    def settle(self):
        """Words or a form field still being filled in become part of the file. True while anything is on its way into it."""
        if self.view.editor:
            self.view.editor.finish()
        self.view._drop_form(True)
        return self.flying > 0

    def op(self, name, _done=None, **args):
        self.flying += 1

        def cb(r, _, err):
            self.flying -= 1
            if err:
                self.view.preview = self.view.ghost = None
                self.view.typed = []
                self.view.refresh()
                if err != "crashed":
                    self.main.explain(err, self)
                return
            self.apply(r["state"])
            if _done:
                _done(r)
        self.main.engine.call(name, self.did, args, cb)

    def rubbed(self, hit):
        """The eraser found nothing: say once what it is for."""
        if not hit and not self.main.told_rub:
            self.main.told_rub = True
            self.main.toast(T("The eraser rubs out what you drew. To take something out of the page itself, use Erase.",
                              "الاستيكة بتمسح اللي رسمته إنت. عشان تمسح حاجة من الصفحة نفسها استخدم مسح."), (T("Erase", "مسح"), lambda: self.main.set_tool("erase")))

    def undo(self):
        self.view.editor and self.view.editor.finish(False)
        if self.can_undo is not None:
            self.op("undo")

    def redo(self):
        if self.can_redo is not None:
            self.op("redo")

    def uids(self, rows=None):
        rows = self.main.side.chosen() if rows is None else rows
        rows = rows or [self.view.cur]
        return [self.view.pages[i].uid for i in rows if i < len(self.view.pages)]

    def snapshot(self, cb, failed=None):
        """cb(info) with a file that holds the document exactly as it is on screen."""
        self.settle()
        wait = QTimer(self, singleShot=True)              # never leave someone wondering whether the click did anything
        wait.timeout.connect(lambda: self.main.toast(T("Preparing the file, one moment", "بيجهّز الملف، ثانية واحدة"), None, (0, 0)))
        wait.start(700)

        def got(r, _, e):
            if not wait.isActive():
                self.main.toast_.hide()
            wait.stop()
            wait.deleteLater()
            if r:
                return cb(r)
            failed and failed()
            self.main.explain(e, self)
        self.main.engine.call("snapshot", self.did, None, got)

    # ---- called by the view ----------------------------------------------
    def toast(self, text, action=None):
        self.main.toast(text, action)

    def escape(self):
        if self.main.reading:
            return self.main.read(False)
        self.main.set_tool("select")

    def ask_note(self, uid, pt, item=None):
        d = D.NoteDialog(self.main, item["text"] if item else "")
        if d.exec():
            t = d.e.toPlainText().strip()
            if item:
                self.op("style_annot", uid=uid, xref=item["xref"], style={"text": t})
            elif t:
                self.op("add_annot", uid=uid, kind="note", pts=[pt], style=self.styles["note"], text=t)

    def follow(self, link, src):
        _, kind, target = link
        if kind == "page":
            i = next((i for i, p in enumerate(self.view.pages) if p.src == src and p.idx == target), None)
            if i is not None:
                self.view.goto(i)
        elif target.lower().startswith(("http://", "https://", "mailto:")):
            self.toast(target[:90], (T("Open link", "افتح اللينك"), lambda: QDesktopServices.openUrl(QUrl(target))))

    def snip(self, uid, r):
        def go(info):
            i = info["order"].index(uid)
            w, h = r[2] - r[0], r[3] - r[1]
            s = min(300 / 72, (60e6 / (w * h)) ** .5)

            def cb(hd, blob):
                if hd.get("err"):
                    return self.toast(hd["err"])
                im = QImage(blob, hd["w"], hd["h"], hd["stride"], QImage.Format_RGB888).copy()
                im.setDotsPerMeterX(round(s * 72 / .0254))
                im.setDotsPerMeterY(round(s * 72 / .0254))
                if not clip.put_image(im, int(self.main.winId())):
                    return self.main.card.show_(T("Not copied", "ما اتنسختش"), T("Another program is holding the clipboard. You can still save the picture.",
                                                "برنامج تاني ماسك الـ Clipboard. تقدر تحفظ الصورة ملف."), im, [(T("Save as file", "احفظها ملف"), lambda: self._save_snip(im))], good=False)
                self.main.card.show_(T("Picture copied", "الصورة اتنسخت"), T("Press Ctrl+V in WhatsApp, Word or an email to paste it.",
                                     "دوس Ctrl+V في واتساب أو Word أو الإيميل عشان تلصقها."), im, [(T("Save as file", "احفظها ملف"), lambda: self._save_snip(im))], 15)
            self.main.oneshot({"k": "render", "src": info["file"], "idx": i, "skip": (), "layers": self.view.layers, "scale": s,
                               "clip": [v * s for v in r]}, cb)
        self.snapshot(go)

    def _save_snip(self, im):
        f, _ = QFileDialog.getSaveFileName(self.main, "", self.out("_snip.png"), "PNG (*.png);;JPG (*.jpg)")
        if f:
            if im.save(f, quality=95):
                self.main.saved_card(f, im)
            else:
                self.toast(T("The picture could not be saved there. Choose another folder.", "الصورة ما اتحفظتش هناك. اختار فولدر تاني."))

    def crop(self, uid, r):
        self.op("crop", uids=[uid], rect=r)
        self.main.set_tool("select")

    def place_image(self, uid, r):
        p = self.pending_image
        self.main.set_tool("select")
        if p:
            self.op("add_image", lambda res: self.view.select_annot((uid, res["xref"])), uid=uid, rect=r, path=p)

    def measured(self, text):
        self.toast(text, (T("Copy", "انسخ"), lambda: QApplication.clipboard().setText(text)))

    def context_menu(self, v, pos, gpos):
        i, pt = v.at(pos)
        m = QMenu(self)
        A = self.main.actions_
        if i is None:
            return
        uid = v.pages[i].uid
        it = v.hit_annot(i, pt) if v.tool == "select" else None
        if it:
            v.select_annot((uid, it["xref"]))
            m.addAction(theme.icon("note"), T("Comment", "تعليق"), lambda: self.ask_note(uid, pt, it))
            m.addAction(theme.icon("trash"), T("Delete", "امسح"), v.delete_selected)
            m.addSeparator()
        if v.selected_text():
            m.addAction(theme.icon("copy"), T("Copy", "انسخ"), lambda: QApplication.clipboard().setText(v.selected_text()))
            for k, ic, en, ar in (("highlight", "hl", "Highlight", "هايلايت"), ("underline", "underline", "Underline", "خط تحت"),
                                  ("strike", "strike", "Strike out", "شطب")):
                st = dict(self.styles["hl" if k == "highlight" else k], rects=v.range_rects(v.cache[v.sel_text[0]], *v.sel_text[1:]))
                m.addAction(theme.icon(ic), T(en, ar), lambda k=k, st=st, u=v.sel_text[0]: self.op("add_annot", uid=u, kind=k, pts=[], style=st))
            m.addSeparator()
        for k in ("edit", "text", "hl", "rect", "snip"):
            m.addAction(A[k])
        m.addSeparator()
        m.addAction(theme.icon("rotate"), T("Rotate page", "لف الصفحة"), lambda: self.op("rotate", uids=[uid], deg=90))
        m.addAction(theme.icon("trash"), T("Delete page", "امسح الصفحة"), lambda: self.main.delete_pages([i]))
        m.addAction(A["print"])
        m.exec(gpos)

    # ---- files ----------------------------------------------------------
    def stem(self):
        return os.path.splitext(self.path)[0]

    def out(self, tail):
        """Suggested place and name for a new file. Never a hidden or throw-away folder (WhatsApp, WinRAR, mail)."""
        d, name = os.path.split(self.stem())
        if passing(self.path):
            last = self.main.settings.value("outdir", "")
            d = last if last and os.path.isdir(last) else QStandardPaths.writableLocation(QStandardPaths.DesktopLocation)
        return os.path.join(d, name + tail)

    def save(self, dst=None, enc="keep", then=None, force=False):
        """Into the same file, without questions, wherever it was opened from. Only something that was never a PDF file asks for a name."""
        if not self.ready:
            return
        if dst is None and self.save_as:
            return self.save_dialog(then)
        if self.saving:                                  # one at a time; what changed meanwhile goes in the next one
            self.later.append(lambda: self.save(dst, enc, then, force))
            return
        dst, first = dst or self.path, self.path
        try:
            if dst == self.path and self.mtime and os.path.getmtime(dst) != self.mtime:
                m = QMessageBox(QMessageBox.Question, APP, T("Another program changed this file after you opened it.", "برنامج تاني غيّر الملف ده بعد ما فتحته."), parent=self.main)
                yes = m.addButton(T("Save mine over it", "احفظ نسختي مكانه"), QMessageBox.AcceptRole)
                copy = m.addButton(T("Save as a copy", "احفظ نسخة لوحدها"), QMessageBox.ActionRole)
                m.addButton(T("Cancel", "إلغاء"), QMessageBox.RejectRole)
                theme.dark_caption(m)
                m.exec()
                if m.clickedButton() is copy:
                    return self.save_dialog(then)
                if m.clickedButton() is not yes:
                    return
        except OSError:
            pass
        self.saving = True
        chip = self.main.savew
        try:
            chip.begin(dst, os.path.getsize(self.path))
        except OSError:
            chip.begin(dst, 1 << 20)

        def free():
            self.saving = False
            chip.on and chip.stop()
            if self.later:
                QTimer.singleShot(0, self.later.pop(0))

        def go(info):
            e = info["enc"] if enc == "keep" else enc
            if info["same"] and dst == first and enc == "keep" and not getattr(self, "forced_dirty", False) and os.path.exists(dst):
                free()
                chip.done(T("Already saved", "محفوظ أصلًا"))
                return then() if then else None

            def done(r, err):
                if err:
                    free()
                    self.later.clear()
                    if err == "readonly":
                        self.toast(T("This file is marked read-only.", "الملف ده متعلّم عليه \"للقراءة بس\"."),
                                   (T("Save in it anyway", "احفظ فيه برضه"), lambda: self.save(dst, enc, then, True)))
                    elif err == "busy":
                        self.toast(T("The file is open in another program.", "الملف مفتوح في برنامج تاني."),
                                   (T("Save a copy", "احفظ نسخة"), self.save_dialog))
                    else:
                        self.main.explain(err, self)
                    return
                self.path, self.save_as, self.forced_dirty = dst, False, False
                self.mtime = os.path.getmtime(dst)
                a = {"pos": info["pos"], "path": dst}
                if enc != "keep":
                    a["enc"] = enc

                def fin(r, _, err):
                    if r:
                        self.apply(r["state"])
                    self.main.add_recent(dst)
                    free()
                    chip.done()
                    if dst != first:
                        self.main.saved_card(dst)
                    elif passing(dst):
                        self.toast(self.inside() or T("Saved", "اتحفظ"), (T("Keep a copy", "احفظ نسخة عندي"), self.save_dialog))
                    if then:
                        then()
                self.main.engine.call("saved", self.did, a, fin)
            self.main.jobs.run("save", {"file": info["file"], "dst": dst, "enc": e, "pages": len(info["order"]), "force": force}, done)
        self.snapshot(go, free)

    def inside(self):
        """Saved where it was opened from: say so when that is a place that gets wiped."""
        p = os.path.normcase(self.path)
        if "whatsapp" in p:
            return T("Saved in the same file, inside WhatsApp", "اتحفظ في نفس الملف، جوه واتساب")
        if passing(self.path):
            return T("Saved, but this folder is temporary and may be wiped", "اتحفظ، بس الفولدر ده مؤقت وممكن يتمسح")
        return ""

    def save_dialog(self, then=None):
        start = self.out(("" if self.save_as or passing(self.path) else T(" copy", " نسخة")) + ".pdf")
        f, _ = QFileDialog.getSaveFileName(self.main, T("Save as", "احفظ باسم"), start, D.DLG_PDF)
        if f:
            self.save(f if f.lower().endswith(".pdf") else f + ".pdf", then=then)


class Grip(QWidget):
    """The inner edge of the side panel: drag it to make the panel, and the pages in it, larger or smaller."""

    def __init__(self, side):
        super().__init__(side)
        self.side, self.hold = side, None
        self.setCursor(Qt.SizeHorCursor)
        self.setToolTip(T("Drag to resize", "اسحب عشان تكبّر أو تصغّر"))

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.hold = e.globalPosition().x(), self.side.width()
            self.side.sizing = True

    def mouseMoveEvent(self, e):
        if self.hold:
            d = e.globalPosition().x() - self.hold[0]
            self.side.set_width(self.hold[1] + (-d if self.isRightToLeft() else d))

    def mouseReleaseEvent(self, e):
        if self.hold:
            self.hold, self.side.sizing = None, False
            self.side.remember()

    def mouseDoubleClickEvent(self, e):
        self.side.list.cols = 1
        self.side.set_width(theme.px(206))
        self.side.remember()

    def enterEvent(self, e):
        self.update()

    leaveEvent = enterEvent

    def paintEvent(self, e):
        if self.hold or self.underMouse():
            p = QPainter(self)
            p.fillRect(QRect(0 if self.isRightToLeft() else self.width() - 3, 0, 3, self.height()), QColor(theme.C["accent"]))


class Side(QWidget):
    """Pages, bookmarks, layers. Hidden until asked for."""

    def __init__(self, main):
        super().__init__()
        self.main, self.tab = main, None
        self.sizing = False
        self.setObjectName("side")
        self.setAttribute(Qt.WA_StyledBackground)
        v = QVBoxLayout(self)
        v.setContentsMargins(8, 8, 8, 8)
        h = QHBoxLayout()
        self.g = QButtonGroup(self)
        for n, (ic, tip) in enumerate((("page", T("Pages", "الصفحات")), ("list", T("Bookmarks", "الفهرس")), ("layers", T("Layers", "الـ Layers")))):
            b = btn(ic, tip, lambda n=n: self.stack.setCurrentIndex(n), True, 17)
            self.g.addButton(b, n)
            h.addWidget(b)
        h.addStretch()
        h.addWidget(btn("plus", T("Insert pages from a file", "ضيف صفحات من ملف"), main.insert_files, size=15))
        h.addWidget(btn("trash", T("Delete selected pages", "امسح الصفحات المتحددة"), lambda: main.delete_pages(), size=16))
        self.g.button(0).setChecked(True)
        v.addLayout(h)
        self.stack = QStackedWidget()
        v.addWidget(self.stack)
        self.list = PageList(self)
        self.model = self.list.model()
        self.list.selectionModel().selectionChanged.connect(self.picked)
        self.list.clicked.connect(lambda i: self.tab.view.goto(i.row()))
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(self.menu)
        self.list.verticalScrollBar().valueChanged.connect(main.pool.pump)
        box = QWidget()
        bv = QVBoxLayout(box)
        bv.setContentsMargins(0, 0, 0, 0)
        bv.setSpacing(4)
        bv.addWidget(self.list)
        low = QHBoxLayout()
        low.addStretch()
        self.less = btn("zout", T("Smaller pages (Ctrl + wheel)", "صغّر الصفحات ‏(Ctrl + بكرة الماوس)"), lambda: self.bigger(-1), size=15)
        self.more = btn("zin", T("Larger pages (Ctrl + wheel)", "كبّر الصفحات ‏(Ctrl + بكرة الماوس)"), lambda: self.bigger(1), size=15)
        low.addWidget(self.less)
        low.addWidget(self.more)
        low.addStretch()
        bv.addLayout(low)
        self.stack.addWidget(box)
        self.tree = QTreeWidget(headerHidden=True)
        self.tree.itemClicked.connect(lambda it: self.tab.view.goto(it.data(0, Qt.UserRole)))
        self.stack.addWidget(self.tree)
        self.lay = QListWidget()
        self.lay.itemChanged.connect(self.layers_changed)
        self.stack.addWidget(self.lay)
        self.grip = Grip(self)
        self.sig, self.keep = None, []
        try:
            self.list.cols = max(1, min(8, int(main.settings.value("sidecols", 1))))
            w = theme.px(int(main.settings.value("sidew", 206)))
        except (ValueError, TypeError):
            w = theme.px(206)
        self.asked = w
        self.setFixedWidth(w)

    # ---- size -------------------------------------------------------------------
    def resizeEvent(self, e):
        super().resizeEvent(e)
        k = theme.px(8)
        self.grip.setGeometry(0 if self.isRightToLeft() else self.width() - k, 0, k, self.height())
        self.grip.raise_()

    def limits(self):
        return theme.px(196), max(theme.px(196), round(self.main.width() * .62))

    def set_width(self, w):
        a, b = self.limits()
        self.asked = w = round(max(a, min(b, w)))
        if w != self.width():
            self.setFixedWidth(w)
            QTimer.singleShot(0, self.main.place)

    def fit(self):
        """The window got smaller or larger: never more than its share, and back to the size that was asked for."""
        w = min(self.asked, self.limits()[1])
        if w != self.width():
            self.setFixedWidth(w)

    def bigger(self, d):
        """Pages one step larger or smaller: fewer or more beside each other, then a wider panel."""
        x = self.list
        if d > 0 and x.cols > 1:
            x.cols -= 1
        elif d < 0 and x.can_split() and x.cols < 8:
            x.cols += 1
        else:
            return self.set_width(self.width() + d * theme.px(70)) or self.remember()
        x.relay()
        self.remember()

    def remember(self):
        self.main.settings.setValue("sidew", round(self.asked / theme.U))
        self.main.settings.setValue("sidecols", self.list.cols)
        self.main.pool.pump()

    def refresh(self, tab, fresh=False):
        if tab is not self.main.tab():
            return
        sig = tab.did, [(p.uid, p.w, p.h) for p in tab.view.pages]
        if tab is not self.tab or fresh or sig != self.sig:
            same = tab is self.tab and not fresh
            sel = set(self.keep if same else ())
            at = self.list.verticalScrollBar().value()
            self.tab, self.sig = tab, sig
            self.model.beginResetModel()
            self.model.endResetModel()
            self.list.executeDelayedItemsLayout()
            if same:                                   # the same file with a page more or less: stay where we are
                self.list.pick([i for i, p in enumerate(tab.view.pages) if p.uid in sel])
                self.list.verticalScrollBar().setValue(at)
        self.list.viewport().update()
        self.tree.clear()
        stack = [(0, self.tree.invisibleRootItem())]
        for lvl, title, pg in tab.toc[:5000]:
            while len(stack) > 1 and stack[-1][0] >= lvl:
                stack.pop()
            it = QTreeWidgetItem(stack[-1][1], [title])
            it.setData(0, Qt.UserRole, max(0, pg - 1))
            stack.append((lvl, it))
        if not tab.toc:
            QTreeWidgetItem(self.tree, [T("No bookmarks", "مفيش فهرس")]).setFlags(Qt.NoItemFlags)
        self.lay.blockSignals(True)
        self.lay.clear()
        for n, name, on in tab.info.get("layers", ()):
            it = QListWidgetItem(name, self.lay)
            it.setData(Qt.UserRole, n)
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Unchecked if n in tab.view.layers else Qt.Checked)
        if not self.lay.count():
            QListWidgetItem(T("No layers in this file", "الملف ده مفيهوش Layers"), self.lay).setFlags(Qt.NoItemFlags)
        self.lay.blockSignals(False)

    def layers_changed(self, *_):
        off = tuple(self.lay.item(i).data(Qt.UserRole) for i in range(self.lay.count()) if self.lay.item(i).checkState() == Qt.Unchecked)
        self.tab.view.layers = off
        self.tab.view.refresh()

    def chosen(self):
        if not self.tab or not self.isVisible():
            return []
        return self.list.rows()

    def picked(self, *_):
        """By identity, not by number: after pages move, the same ones stay selected."""
        v = self.tab.view.pages if self.tab else []
        self.keep = [v[r].uid for r in self.list.rows() if r < len(v)]

    def mark(self, i):
        self.list.viewport().update()
        if self.isVisible() and not self.list.drag:
            self.list.scrollTo(self.model.index(i))

    def next_job(self, w):
        return self.list.next_job(w)

    def menu(self, pos):
        m = QMenu(self)
        t, ro = self.tab, self.chosen()
        if not ro:
            return
        n = f" ({len(ro)})" if len(ro) > 1 else ""
        u = t.uids(ro)
        for ic, en, ar, fn in (
                ("rotate", "Rotate right", "لف يمين", lambda: t.op("rotate", uids=u, deg=90)),
                ("undo", "Rotate left", "لف شمال", lambda: t.op("rotate", uids=u, deg=270)),
                ("copy", "Duplicate", "كرّر", lambda: t.op("duplicate", uids=u)),
                ("plus", "Blank page after", "صفحة فاضية بعدها", lambda: t.op("insert_blank", at=ro[-1] + 1)),
                ("merge", "Insert file after", "ضيف ملف بعدها", self.main.insert_files),
                ("split", "Extract to a new file", "طلّعهم في ملف جديد", self.main.extract),
                ("image", "Convert to images", "حوّلهم لصور", self.main.to_images),
                ("print", "Print", "اطبعهم", self.main.print_),
                ("trash", "Delete", "امسح", lambda: self.main.delete_pages(ro))):
            m.addAction(theme.icon(ic), T(en, ar) + n, fn)
            if ic == "undo":
                m.addAction(theme.icon("move"), T("Move to page number…", "انقلها لرقم صفحة…") + n, lambda: self.main.move_to(ro))
        others = [x for w in self.main.hub.windows for x in w.docs if x is not t and x.ready]
        if others:
            sub = QMenu(T("Copy to another open file", "انسخها في ملف مفتوح") + n, m)
            sub.setIcon(theme.icon("popout"))
            m.insertMenu(m.actions()[4], sub)
            for x in others:
                sub.addAction(x.name, lambda x=x: self.main.put_pages(t, u, x, len(x.view.pages)))
        return m if pos is None else m.exec(self.list.viewport().mapToGlobal(pos))


class Dot(QToolButton):
    def __init__(self, color, fn):
        super().__init__()
        self.c, self.on, self.edge = color, False, "line"
        self.setFixedSize(theme.px(26), theme.px(26))
        self.setCursor(Qt.PointingHandCursor)
        self.clicked.connect(lambda *_: fn(color))

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.scale(self.width() / 26, self.height() / 26)
        if self.on or self.underMouse():
            p.setPen(QPen(QColor(theme.C["accent" if self.on else "dim"]), 1.8))
            p.drawEllipse(3, 3, 20, 20)
        p.setPen(QPen(QColor(theme.C[self.edge]), 1))
        p.setBrush(QColor.fromRgbF(*self.c))
        p.drawEllipse(6, 6, 14, 14)


class Ribbon(QWidget):
    """Tools on top, sorted into tabs, all in one thin line: the tab names, then the tools of the open tab."""
    TABS = [("file", "File", "ملف", "open save saveas print | merge compress | protect unprotect"),
            ("edit", "Edit", "تعديل", "edit move | text image sign | erase crop"),
            ("review", "Review", "مراجعة", "hl marker underline strike | rect cloud ellipse arrow line pen | rub | note snip | measure compare"),
            ("pages", "Pages", "صفحات", "pages | insert blank delpage | rotate rotall | extract splitall | stamp"),
            ("export", "Export", "تصدير", "images snip totext | ocr | lastout | flatten"),
            ("view", "View", "عرض", "scroll single two scroll2 | fitw fitp actual | read paper window | settings keys tour about | lang")]
    SHORT = dict(scroll=("Continuous", "ورا بعض"), single=("One page", "صفحة"), two=("Two pages", "صفحتين"), scroll2=("Two, scrolling", "صفحتين ورا بعض"),
                 read=("Read", "قراءة"), paper=("Page colour", "لون الصفحة"), window=("Own window", "شباك لوحده"), move=("Move", "نقل عنصر"), compress=("Shrink", "تصغير"), protect=("Password", "كلمة سر"), unprotect=("Unlock", "شيل كلمة السر"), image=("Picture", "صورة"),
                 marker=("Marker", "قلم هايلايت"), rub=("Eraser", "استيكة"), cloud=("Cloud", "سحابة"), underline=("Underline", "خط تحت"), strike=("Strike", "شطب"), snip=("Snip", "قص صورة"), measure=("Measure", "قياس"),
                 compare=("Compare", "مقارنة"), pages=("Panel", "اللوحة"), rotate=("Rotate", "لف"), rotall=("Rotate all", "لف الكل"), insert=("From file", "من ملف"),
                 blank=("Blank", "فاضية"), delpage=("Delete", "مسح"), extract=("Extract", "استخراج"), splitall=("Split", "تقسيم"), stamp=("Numbers", "ترقيم"),
                 images=("As picture", "كصورة"), totext=("As text", "كنص"), ocr=("Read scanned file", "اقرا كلام السكان"), lastout=("Last saved file", "آخر ملف اتحفظ"), flatten=("Flatten comments", "تثبيت التعليقات"), tour=("Tour", "جولة"), about=("About", "عن البرنامج"),
                 merge=("Merge", "دمج"), crop=("Crop", "قص الحواف"))

    def __init__(self, main):
        super().__init__()
        self.main, self.b, self.cur = main, {}, None
        self.setObjectName("ribbon")
        self.setAttribute(Qt.WA_StyledBackground)
        self.setFixedHeight(theme.px(38))
        h = QHBoxLayout(self)
        h.setContentsMargins(10, 0, 10, 0)
        h.setSpacing(2)
        self.pin = {k: self.tool(k) for k in ("select", "hand")}
        for b in self.pin.values():
            h.addWidget(b)
        h.addWidget(self.line())
        self.cat = {}
        for key, en, ar, _ in self.TABS:
            b = QToolButton()
            b.setText(T(en, ar))
            b.setCheckable(True)
            b.setAutoExclusive(True)
            b.setProperty("cat", "1")
            b.setCursor(Qt.PointingHandCursor)
            b.setFocusPolicy(Qt.TabFocus)
            b.clicked.connect(lambda *_, key=key: self.open_(key))
            self.cat[key] = b
            if set(main.fresh) & set(next(t[3] for t in self.TABS if t[0] == key).split()):
                b.new = tour.New(b)
            h.addWidget(b)
        h.addWidget(self.line())
        self.row = QWidget()
        self.row.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.rh = QHBoxLayout(self.row)
        self.rh.setContentsMargins(0, 0, 0, 0)
        self.rh.setSpacing(1)
        h.addWidget(self.row, 1)
        h.addWidget(btn("more", T("All tools (Ctrl+K)", "كل الأدوات ‏(Ctrl+K)"), lambda: main.palette.popup(), size=16))
        self.open_(main.settings.value("rtab", "edit"))

    def line(self):
        f = QFrame(objectName="rline")
        f.setFixedSize(theme.px(9), theme.px(18))
        return f

    def tool(self, k):
        a = self.main.actions_[k]
        sc = a.shortcut().toString()
        b = btn(a.icon_name, a.text() + (f" ({sc})" if sc else ""), a.trigger, k in TOOLS or k in FLOWS, 16)
        return b

    def open_(self, key):
        if key not in self.cat:
            key = "edit"
        if key == self.cur:
            return
        self.cur = key
        self.cat[key].setChecked(True)
        self.main.settings.setValue("rtab", key)
        while self.rh.count():
            w = self.rh.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        self.b = {}
        for k in next(t[3] for t in self.TABS if t[0] == key).split():
            if k == "|":
                ln = self.line()
                self.rh.addWidget(ln)
                ln.show()                              # a hidden line counts as zero wide when the bar is measured
                continue
            a = self.main.actions_[k]
            b = self.tool(k)
            b.setText(T(*self.SHORT.get(k, (a.en, a.ar))))
            self.b[k] = b
            if k in self.main.fresh:
                b.new = tour.New(b)
            self.rh.addWidget(b)
        self.rh.addStretch(1)
        self.sync()

    def sync(self):
        t = self.main.tab()
        cur = (t.view.tool, t.view.flow) if t else ()
        for k, b in (*self.b.items(), *self.pin.items()):
            a = self.main.actions_[k]
            b.setEnabled(a.isEnabled())
            b.setVisible(not a.hidden_)
            if b.isCheckable():
                b.setChecked(k in cur)
        self.fit()

    def follow(self, tool):
        """A tool picked with the keyboard opens its tab."""
        if tool not in self.b and tool not in self.pin:
            for key, _, _, items in self.TABS:
                if tool in items.split():
                    self.open_(key)
                    break
        self.sync()

    def fit(self):
        """Names beside the icons while there is room, icons alone when there is not. On a really narrow window the last
        ones step aside instead of being cut in half; the button at the end still lists every tool."""
        room = self.row.width()
        show = [b for k, b in self.b.items() if not self.main.actions_[k].hidden_]
        for b in show:
            b.ensurePolished()                         # before this the button measures itself in the wrong font
            b.setVisible(True)
        for quiet in ((), ("settings", "keys", "tour", "about", "lang", "actual"), self.b):      # the least needed names go first
            for k, b in self.b.items():
                b.setToolButtonStyle(Qt.ToolButtonIconOnly if k in quiet else Qt.ToolButtonTextBesideIcon)
            self.rh.invalidate()
            if self.rh.sizeHint().width() <= room:
                return
        while len(show) > 1 and room > 0 and self.rh.sizeHint().width() > room:
            show.pop().setVisible(False)
            self.rh.invalidate()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        QTimer.singleShot(0, self.fit)


class Caps(QFrame):
    """Small strip above the dock: only what the current tool needs."""

    def __init__(self, main):
        super().__init__(main.stage)
        self.main = main
        self.setObjectName("caps")
        self.h = QHBoxLayout(self)
        self.h.setContentsMargins(10, 5, 10, 5)
        self.h.setSpacing(4)
        self.hide()

    def clear(self):
        while self.h.count():
            w = self.h.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()

    def sep(self):
        f = QFrame()
        f.setFixedSize(1, 20)
        f.setStyleSheet(f"background:{theme.C['line']}")
        self.h.addWidget(f)

    def colors(self, cur, fn, white=False):
        for c in COLORS[:8 if white else 7]:
            d = Dot(c, fn)
            d.on = max(abs(a - b) for a, b in zip(c, cur)) < .02
            self.h.addWidget(d)

        def custom():
            q = QColorDialog.getColor(QColor.fromRgbF(*cur), self.main)
            if q.isValid():
                fn((q.redF(), q.greenF(), q.blueF()))
        self.h.addWidget(btn("plus", T("Other colour", "لون تاني"), custom, size=12))

    def widths(self, cur, fn, sizes=(1, 2, 4), looks=(1.3, 2.2, 4), dots=False):
        for w, look in zip(sizes, looks):
            b = QToolButton()
            b.setCheckable(True)
            b.setChecked(abs(cur - w) < .01)
            pm = theme.icon_pix("box", 18)
            pm.fill(Qt.transparent)
            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(QPen(QColor(theme.C["text"]), look, Qt.SolidLine, Qt.RoundCap if look < 5 else Qt.FlatCap))
            if dots:
                p.setPen(QPen(QColor(theme.C["text"]), 1.5))
                p.drawEllipse(QRectF(9 - look / 2, 9 - look / 2, look, look))
            else:
                p.drawLine(2, 9, 16, 9)
            p.end()
            b.setIcon(QIcon(pm))
            b.setToolTip(T("Size", "الحجم") if dots else T("Line width", "سُمك الخط"))
            b.clicked.connect(lambda *_, w=w: fn(w))
            self.h.addWidget(b)

    def variants(self, names, cur):
        for n in names:
            a = self.main.actions_[n]
            b = btn(a.icon_name, a.text(), lambda n=n: self.main.set_tool(n), True, 17)
            b.setChecked(n == cur)
            self.h.addWidget(b)

    def text_controls(self, st, fn):
        f = QComboBox()
        fam = st.get("show") or st["family"]
        fonts = theme.writing_fonts()
        if fam not in fonts:
            fonts = [fam] + fonts
        f.addItems(fonts)
        for i, n in enumerate(fonts):
            q = QFont(n)
            q.setPixelSize(15)
            f.setItemData(i, q, Qt.FontRole)
        f.setCurrentText(fam)
        f.setMinimumWidth(theme.px(150))
        f.setFocusPolicy(Qt.NoFocus)
        f.textActivated.connect(lambda n: fn(family=n, show=n, changed_font=True))
        self.h.addWidget(f)
        s = QDoubleSpinBox()
        s.setDecimals(1)
        s.setRange(2, 400)
        s.setValue(st["size"])
        s.setFixedWidth(theme.px(62))
        s.setAlignment(Qt.AlignCenter)
        s.setFocusPolicy(Qt.ClickFocus)
        s.valueChanged.connect(lambda v: fn(size=v))
        self.h.addWidget(s)
        for k, tip in (("bold", T("Bold", "عريض")), ("italic", T("Italic", "مايل"))):
            b = btn(k, tip, None, True, 15)
            b.setFocusPolicy(Qt.NoFocus)
            b.setChecked(bool(st.get(k)))
            b.toggled.connect(lambda on, k=k: fn(**{k: on, "changed_font": True}))
            self.h.addWidget(b)

    def hint(self, t):
        l = QLabel(t)
        l.setProperty("dim", "1")
        l.setContentsMargins(6, 3, 6, 3)
        self.h.addWidget(l)

    def rebuild(self):
        self.clear()
        m, tab = self.main, self.main.tab()
        if not tab or not tab.ready:
            self.hide()
            return
        tool, S = tab.view.tool, m.styles
        ed = tab.view.editor
        show = True

        def style(**kw):
            S[tool].update(kw)
            m.save_styles()
            QTimer.singleShot(0, self.rebuild)
        if ed:
            def live(**kw):
                if ed.done:
                    return
                ed.restyle(**kw)
                if not ed.line:
                    S["text"].update(kw)
                    m.save_styles()
                if "color" in kw:
                    QTimer.singleShot(0, self.rebuild)
                ed.setFocus()
            self.text_controls(ed.style_, live)
            self.sep()
            self.colors(ed.style_["color"], lambda c: live(color=c), True)
            for name, tip, ok in ((T("Done", "تمام"), T("Put the text on the page (Enter)", "حط الكلام على الصفحة ‏(Enter)") if ed.line else
                                   T("Put the text on the page (Ctrl+Enter)", "حط الكلام على الصفحة ‏(Ctrl+Enter)"), True),
                                  (T("Cancel", "إلغاء"), T("Leave it as it was (Esc)", "سيبه زي ما كان ‏(Esc)"), False)):
                b = QPushButton(name)
                b.setToolTip(tip)
                b.setProperty("primary", "1" if ok else "0")
                b.setFocusPolicy(Qt.NoFocus)
                b.clicked.connect(lambda *_, ok=ok: ed.finish(ok))
                self.h.addWidget(b)
        elif tab.view.sel_annot and tab.view.annot_item():
            it = tab.view.annot_item()
            uid, x = tab.view.sel_annot
            if not it["subject"].startswith("Sonic"):
                self.colors((9, 9, 9), lambda c: tab.op("style_annot", uid=uid, xref=x, style={"color": c}))
                self.sep()
            if it["subject"] == "SonicImage":
                self.hint(T("Corner: whole size. Side: width or height", "الركن بيكبّرها كلها، والجنب العرض أو الطول لوحده"))
            self.h.addWidget(btn("note", T("Comment", "تعليق"), lambda: tab.ask_note(uid, None, it), size=16))
            self.h.addWidget(btn("trash", T("Delete", "امسح"), tab.view.delete_selected, size=16, color=theme.C["danger"]))
        elif tool == "move" and tab.view.sel_obj:
            self.hint(T("Drag to move. Corner: whole size. Side: width or height", "اسحبه عشان تنقله. الركن بيكبّره كله، والجنب العرض أو الطول لوحده"))
            self.h.addWidget(btn("copy", T("Copy as a picture", "انسخها صورة"), lambda: tab.view.sel_obj and tab.snip(tab.view.sel_obj["uid"], tab.view.sel_obj["rect"]), size=16))
            self.h.addWidget(btn("trash", T("Delete", "امسح"), tab.view.delete_selected, size=16, color=theme.C["danger"]))
        elif tool in SHAPES:
            self.variants(SHAPES, tool)
            self.sep()
            self.colors(S[tool]["color"], lambda c: [S[k].update(color=c) for k in SHAPES] and style(color=c), True)
            self.sep()
            self.widths(S[tool]["width"], lambda w: [S[k].update(width=w) for k in SHAPES] and style(width=w))
            self.sep()
            self.variants(["rub"], tool)
        elif tool in MARKS:
            self.variants(MARKS, tool)
            self.sep()
            free = ("hl", "marker")                        # one pen, two ways to use it
            self.colors(S[tool]["color"], lambda c: [S[k].update(color=c) for k in (free if tool in free else (tool,))] and style(color=c))
            if tool in free:
                self.sep()
                self.widths(S[tool]["width"], lambda w: [S[k].update(width=w) for k in free] and style(width=w), (10, 18, 32), (3, 6, 10))
            self.sep()
            self.variants(["rub"], tool)
        elif tool in RUBS:
            self.variants(RUBS, tool)
            self.sep()
            if tool == "rub":
                self.widths(S["rub"]["width"], lambda w: (style(width=w), tab.view._cursor()), (12, 24, 48), (5, 9, 14), True)
                self.hint(T("Rubs out the bit you go over, of what you drew or highlighted", "عدّي على الحتة اللي عايز تمسحها من اللي رسمته أو عملته هايلايت"))
            else:
                self.hint(T("Drag over anything. It is removed for good, not just covered.", "اسحب على أي حاجة وهتتمسح من الملف نفسه، مش بتتغطى بس."))
        elif tool == "text":
            self.text_controls(S["text"], style)
            self.sep()
            self.colors(S["text"]["color"], lambda c: style(color=c), True)
            self.hint(T("Click on the page and type", "دوس على الصفحة واكتب"))
        elif tool == "measure":
            self.hint(T("Drag to measure. Drawing scale 1 :", "اسحب عشان تقيس. مقياس الرسم 1 :"))
            r = QSpinBox()
            r.setRange(1, 100000)
            r.setValue(S["measure"]["ratio"])
            r.setFixedWidth(theme.px(84))
            r.setAlignment(Qt.AlignCenter)
            r.valueChanged.connect(lambda v: (S["measure"].update(ratio=v), m.save_styles()))
            self.h.addWidget(r)
        else:
            h = {"move": T("Drag a picture or a table to its new place, or draw a box around anything.",
                           "اسحب الصورة أو الجدول لمكانه الجديد، أو ارسم بوكس حوالين أي حاجة."),
                 "edit": T("Click any text to change it. Drag it to move it.", "دوس على أي نص وعدّله، أو اسحبه عشان تنقله."),
                 "snip": T("Drag over any part. It is copied as a sharp picture.", "اسحب على أي جزء وهيتنسخ صورة واضحة."),
                 "crop": T("Drag around the part to keep.", "حدّد الجزء اللي عايز تسيبه."),
                 "image": T("Click or drag where the picture goes.", "دوس أو اسحب مكان الصورة."),
                 "note": T("Click where the comment goes.", "دوس مكان التعليق.")}.get(tool)
            if h:
                self.hint(h)
            show = bool(h)
        for i in range(self.h.count()):
            self.h.itemAt(i).widget().show()
        new = show and not self.isVisible()
        self.setVisible(show)
        self.h.invalidate()
        self.h.activate()
        self.adjustSize()
        self.main.place()
        if new:
            self.main.slide(self, dy=-8 if self.main.dock_mode == "top" else 8)


class Toast(QFrame):
    def __init__(self, main):
        super().__init__(main.stage)
        self.main = main
        self.setObjectName("toast")
        v = QVBoxLayout(self)
        v.setContentsMargins(16, 9, 12, 9)
        h = QHBoxLayout()
        v.addLayout(h)
        self.l = QLabel()
        self.b = QPushButton()
        self.x = btn("close", T("Close", "اقفل"), self.hide, size=11)
        h.addWidget(self.l)
        h.addWidget(self.b)
        h.addWidget(self.x)
        self.p = QProgressBar(textVisible=False)
        v.addWidget(self.p)
        self.t = QTimer(self, singleShot=True)
        self.t.timeout.connect(self.hide)
        self.fn = None
        self.b.clicked.connect(self.act)
        self.hide()

    def act(self):
        self.hide()
        if self.fn:
            self.fn()

    def show_(self, text, action=None, progress=None):
        self.l.setText(text)
        self.b.setVisible(bool(action))
        self.fn = None
        if action:
            self.b.setText(action[0])
            self.fn = action[1]
        self.p.setVisible(progress is not None)
        self.t.stop()
        if progress is not None:
            self.p.setRange(0, progress[1])
            self.p.setValue(progress[0])
        else:
            self.t.start(9000 if action else 3200)
        new = not self.isVisible()
        self.show()
        self.adjustSize()
        self.main.place()
        self.raise_()
        if new:
            self.main.slide(self)


class SaveChip(QFrame):
    """Beside the zoom box: a bar while a file is being saved, then "Saved" in green for two seconds."""

    def __init__(self, main):
        super().__init__(main.stage, objectName="zoom")
        self.main, self.file, self.full, self.part, self.on, self.ok = main, "", 1, 0, False, False
        h = QHBoxLayout(self)
        h.setContentsMargins(14, 7, 14, 9)
        h.setSpacing(7)
        self.tick = QLabel()
        self.l = QLabel()
        h.addWidget(self.tick)
        h.addWidget(self.l)
        self.beat = QTimer(self, interval=30)
        self.beat.timeout.connect(self.look)
        self.t = QTimer(self, singleShot=True)
        self.t.timeout.connect(self.fade)
        self.fx = QGraphicsOpacityEffect(self)
        self.fx.setEnabled(False)
        self.setGraphicsEffect(self.fx)
        self.out = QPropertyAnimation(self.fx, b"opacity", self)
        self.out.setDuration(350)
        self.out.setStartValue(1.0)
        self.out.setEndValue(0.0)
        self.out.finished.connect(self.gone)
        self.hide()

    def say(self, text, ok):
        self.t.stop()
        self.out.stop()
        self.fx.setEnabled(False)
        self.ok = ok
        green = "#3DDC84" if theme.is_dark() else "#14803C"
        self.green = QColor(green)
        self.tick.setVisible(ok)
        self.tick.setPixmap(self.check(theme.px(16)) if ok else QPixmap())
        self.l.setText(text)
        self.l.setStyleSheet(f"font-weight:600;color:{green if ok else theme.C['text']};")
        self.adjustSize()
        new = not self.isVisible()
        self.show()
        self.main.place()
        if new:
            self.main.slide(self)

    def check(self, n):
        """Drawn, not typed: not every font has the sign."""
        k = self.devicePixelRatioF()
        m = QPixmap(round(n * k), round(n * k))
        m.setDevicePixelRatio(k)
        m.fill(Qt.transparent)
        p = QPainter(m)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(self.green, n * .15, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPolyline([QPointF(n * .16, n * .54), QPointF(n * .41, n * .78), QPointF(n * .85, n * .26)])
        p.end()
        return m

    def begin(self, dst, size):
        """dst: the file being made; its growing copy shows how far it is."""
        self.file, self.full, self.part, self.on, self.t0 = dst + ".waraqa.tmp", max(1, size), 0, True, time.perf_counter()
        self.beat.start()

    def look(self):
        t = time.perf_counter() - self.t0
        try:
            got = os.path.getsize(self.file) / self.full
        except OSError:
            got = 0
        # part of the work is before the first byte is written: creep on, never back, and never claim to be done
        self.part = max(self.part, min(.95, max(got * .95, .7 * (1 - math.exp(-t / 4)))))
        if t > .15:
            if self.ok or not self.isVisible():
                self.say("", False)
            text = T("Saving", "بيحفظ") + f"  {round(self.part * 100)}%"
            wide = self.l.width()
            self.l.setText(text)
            self.l.setMinimumWidth(max(self.l.minimumWidth(), self.l.sizeHint().width()))
            if self.l.minimumWidth() != wide:
                self.main.place()
            self.update()

    def done(self, text=""):
        self.stop()
        self.say(text or T("Saved", "اتحفظ"), True)
        self.t.start(2000)

    def stop(self):
        """The work ended, well or not."""
        self.on = False
        self.beat.stop()
        self.l.setMinimumWidth(0)
        if not self.ok:
            self.hide()

    def fade(self):
        if self.main.settings.value("motion", "1") != "1":
            return self.gone()
        self.fx.setOpacity(1)
        self.fx.setEnabled(True)
        self.out.start()

    def gone(self):
        self.fx.setEnabled(False)
        self.ok = False
        self.hide()

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.on:
            p = QPainter(self)
            p.setRenderHint(QPainter.Antialiasing)
            r = QRectF(12, self.height() - 7, self.width() - 24, 3)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme.C["line"]))
            p.drawRoundedRect(r, 1.5, 1.5)
            done = QRectF(r)
            done.setWidth(r.width() * self.part)
            if theme.LANG == "ar":
                done.moveRight(r.right())
            p.setBrush(QColor(theme.C["accent"]))
            p.drawRoundedRect(done, 1.5, 1.5)


class Card(QFrame):
    """Result of something that left the page: a small preview, words that say what happened, and what to do next."""

    def __init__(self, main):
        super().__init__(main.stage)
        self.main = main
        self.setObjectName("card2")
        h = QHBoxLayout(self)
        h.setContentsMargins(14, 12, 10, 12)
        h.setSpacing(14)
        self.pic = QLabel()
        h.addWidget(self.pic, 0, Qt.AlignTop)
        v = QVBoxLayout()
        v.setSpacing(4)
        h.addLayout(v)
        top = QHBoxLayout()
        self.t = QLabel()
        self.t.setStyleSheet(f"font-weight:600;font-size:{theme.px(16)}px;")
        ok = QLabel()
        ok.setPixmap(theme.icon_pix("check", theme.px(16), theme.C["accent"]))
        self.okay = ok
        top.addWidget(ok)
        top.addWidget(self.t, 1)
        top.addWidget(btn("close", T("Close", "اقفل"), self.hide, size=11))
        v.addLayout(top)
        self.l = QLabel()
        self.l.setProperty("dim", "1")
        self.l.setWordWrap(True)
        self.l.setTextFormat(Qt.PlainText)
        self.l.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.l.setFixedWidth(theme.px(330))
        v.addWidget(self.l)
        self.row = QHBoxLayout()
        self.row.setSpacing(6)
        v.addSpacing(4)
        v.addLayout(self.row)
        self.timer = QTimer(self, singleShot=True)
        self.timer.timeout.connect(self.leave)
        self.hide()

    def leave(self):
        if self.underMouse():
            self.timer.start(4000)
        else:
            self.hide()

    def show_(self, title, text, shot=None, go=(), secs=30, good=True):
        self.main.toast_.hide()
        self.okay.setVisible(good)
        self.t.setText(title)
        self.l.setText(text.replace("\\", "\\\u200b"))           # long folder names may wrap at every slash
        self.pic.setVisible(shot is not None)
        if shot is not None:
            pm = QPixmap.fromImage(shot.scaled(theme.px(150) * 2, theme.px(130) * 2, Qt.KeepAspectRatio, Qt.SmoothTransformation))
            pm.setDevicePixelRatio(2)
            self.pic.setPixmap(pm)
        while self.row.count():
            w = self.row.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()
        for i, (name, fn) in enumerate(go):
            b = QPushButton(name)
            b.setProperty("primary", "1" if i == 0 else "0")
            b.setFocusPolicy(Qt.TabFocus)
            b.clicked.connect(lambda *_, fn=fn: fn())
            self.row.addWidget(b)
        self.row.addStretch(1)
        self.show()
        self.main.place()
        self.main.slide(self)
        self.timer.start(secs * 1000)


class Palette(QFrame):
    """Every tool in one searchable list, so the window itself stays empty."""

    def __init__(self, main):
        super().__init__(main.stage)
        self.main = main
        self.setObjectName("palette")
        v = QVBoxLayout(self)
        v.setContentsMargins(12, 12, 12, 12)
        self.e = QLineEdit()
        self.e.setPlaceholderText(T("What do you want to do?", "عايز تعمل إيه؟"))
        self.e.textChanged.connect(self.fill)
        self.e.returnPressed.connect(self.go)
        self.e.installEventFilter(self)
        v.addWidget(self.e)
        self.l = QListWidget()
        self.l.setIconSize(QSize(theme.px(18), theme.px(18)))
        self.l.itemClicked.connect(lambda *_: self.go())
        self.l.setFocusPolicy(Qt.NoFocus)
        self.l.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        v.addWidget(self.l)
        self.resize(400, 480)
        self.hide()

    def popup(self):
        if self.isVisible():
            return self.hide()
        self.e.clear()
        self.fill()
        self.show()
        self.raise_()
        self.main.place()
        self.main.slide(self)
        self.e.setFocus()

    def fill(self, *_):
        q = fold(self.e.text()).split()
        self.l.clear()
        group = None
        for a in self.main.order:
            if a.hidden_ or not a.isEnabled():
                continue
            hay = fold(f"{a.en} {a.ar} {a.words}")
            if q and not all(w in hay for w in q):
                continue
            if not q and a.group != group:
                group = a.group
                g = QListWidgetItem(group, self.l)
                g.setFlags(Qt.NoItemFlags)
                g.setForeground(QColor(theme.C["dim"]))
                g.setFont(theme.font(12))
            it = QListWidgetItem(theme.icon(a.icon_name), a.text(), self.l)
            it.setData(Qt.UserRole, a)
            sc = a.shortcut().toString()
            if sc:
                it.setText(f"{a.text()}   ·   {sc}")
            if next((k for k, x in self.main.actions_.items() if x is a), "") in self.main.fresh:
                it.setText(it.text() + "   ·   " + T("New", "جديد"))
                it.setForeground(QColor(theme.C["accent"]))
        for i in range(self.l.count()):
            if self.l.item(i).data(Qt.UserRole):
                self.l.setCurrentRow(i)
                break
        self.l.scrollToTop()

    def eventFilter(self, o, e):
        if e.type() == QEvent.KeyPress:
            if e.key() == Qt.Key_Escape:
                self.hide()
                return True
            if e.key() in (Qt.Key_Down, Qt.Key_Up):
                r, d = self.l.currentRow(), 1 if e.key() == Qt.Key_Down else -1
                r += d
                while 0 <= r < self.l.count() and not self.l.item(r).data(Qt.UserRole):
                    r += d
                if 0 <= r < self.l.count():
                    self.l.setCurrentRow(r)
                return True
        elif e.type() == QEvent.FocusOut:
            QTimer.singleShot(150, lambda: not self.e.hasFocus() and self.hide())
        return False

    def go(self):
        it = self.l.currentItem()
        a = it.data(Qt.UserRole) if it else None
        if a:
            self.hide()
            a.trigger()


class Find(QFrame):
    def __init__(self, main):
        super().__init__(main.stage)
        self.main = main
        self.setObjectName("find")
        h = QHBoxLayout(self)
        h.setContentsMargins(10, 7, 8, 7)
        self.e = QLineEdit()
        self.e.setPlaceholderText(T("Find in this file", "دوّر في الملف"))
        self.e.setFixedWidth(theme.px(230))
        self.n = QLabel("")
        self.n.setProperty("dim", "1")
        self.n.setMinimumWidth(62)
        self.n.setAlignment(Qt.AlignCenter)
        h.addWidget(self.e)
        h.addWidget(self.n)
        h.addWidget(btn("up", T("Previous", "اللي قبله"), lambda: self.step(-1), size=13))
        h.addWidget(btn("down", T("Next", "اللي بعده"), lambda: self.step(1), size=13))
        h.addWidget(btn("close", T("Close", "اقفل"), self.close_, size=12))
        self.t = QTimer(self, singleShot=True, interval=180)
        self.t.timeout.connect(self.start)
        self.e.textChanged.connect(lambda *_: self.t.start())
        self.e.returnPressed.connect(lambda: self.step(1))
        QShortcut(QKeySequence("Esc"), self.e, self.close_, context=Qt.WidgetShortcut)
        self.tab, self.need, self.todo, self.found, self.run = None, "", [], {}, 0
        self.hide()

    def open_(self):
        t = self.main.tab()
        if not t:
            return
        sel = t.view.selected_text()
        if sel and "\n" not in sel and len(sel) < 80:
            self.e.setText(sel)
        self.show()
        self.raise_()
        self.main.place()
        self.main.slide(self, dy=-12)
        self.e.setFocus()
        self.e.selectAll()
        self.start()

    def close_(self):
        self.hide()
        self.run += 1
        self.todo = []
        if self.tab:
            self.tab.view.hits, self.tab.view.hit_i = [], -1
            self.tab.view.viewport().update()
            self.tab.view.setFocus()

    def start(self):
        t = self.main.tab()
        self.run += 1
        if self.tab:
            self.tab.view.hits, self.tab.view.hit_i = [], -1
            self.tab.view.viewport().update()
        self.tab = t
        self.need = " ".join(fold(self.e.text()).split())
        self.found, self.todo = {}, []
        self.left = 0
        self.n.setText("")
        if not self.need or not t:
            return
        n, c = len(t.view.pages), t.view.cur
        self.pages = [p.uid for p in t.view.pages]
        self.first = c
        self.todo = [t.view.pages[(c + k) % n] for k in range(n)]
        self.left = n
        self.main.pool.pump()

    def next_job(self, w):
        if not self.todo:
            return None
        p, run = self.todo.pop(0), self.run

        def cb(h, _):
            if run != self.run:
                return
            self.left -= 1
            if h.get("hits"):
                self.found[p.uid] = h["hits"]
                self.collect()
            self.label()
        return {"k": "find", "src": p.src, "idx": p.idx, "needle": self.need}, cb

    def collect(self):
        v = self.tab.view
        cur = v.hits[v.hit_i] if 0 <= v.hit_i < len(v.hits) else None
        v.hits = [(u, r) for u in self.pages for r in self.found.get(u, ())]
        if cur:
            v.hit_i = v.hits.index(cur)
        elif self.pages[self.first] in self.found or not self.left:
            v.hit_i = next((i for i, h in enumerate(v.hits) if self.pages.index(h[0]) >= self.first), 0)
            self.show_hit()
        v.viewport().update()

    def label(self):
        v = self.tab.view
        n = len(v.hits)
        if n and v.hit_i < 0 and not self.left:
            self.collect()
        self.n.setText(f"{v.hit_i + 1} / {n}" if n else "…" if self.left else T("Not found", "مفيش"))

    def step(self, d):
        if not self.tab or not self.tab.view.hits:
            return
        v = self.tab.view
        v.hit_i = (v.hit_i + d) % len(v.hits)
        self.show_hit()
        self.label()

    def show_hit(self):
        v = self.tab.view
        if not v.hits:
            return
        u, r = v.hits[v.hit_i]
        i = v.index(u)
        if i is None:
            return
        q = v.to_view(i, r[0])
        if not v.viewport().rect().adjusted(20, 60, -20, -120).contains(q.toRect()):
            v.goto(i, r[0][1])
            q = v.to_view(i, r[0])
            hb = v.horizontalScrollBar()
            hb.setValue(int(hb.value() + q.x() - v.viewport().width() / 2))
        v.viewport().update()


class Home(QWidget):
    def __init__(self, main):
        super().__init__()
        self.main = main
        self.setObjectName("home")
        self.setAttribute(Qt.WA_StyledBackground)
        v = QVBoxLayout(self)
        v.addStretch(2)
        l = QLabel()
        l.setPixmap(theme.logo(84))
        l.setAlignment(Qt.AlignCenter)
        v.addWidget(l)
        t = QLabel(T(NAME, NAME_AR))
        t.setAlignment(Qt.AlignCenter)
        t.setStyleSheet(f"font-size:{theme.px(34)}px;font-weight:600;")
        v.addWidget(t)
        c = D.dim(T(f"Developed by {AUTHOR[0]}", f"تطوير {AUTHOR[1]}"))
        c.setAlignment(Qt.AlignCenter)
        v.addWidget(c)
        v.addSpacing(theme.px(16))
        h = D.dim(T("Drop a file here, or", "ارمي أي ملف هنا، أو"))
        h.setAlignment(Qt.AlignCenter)
        v.addWidget(h)
        b = QPushButton(T("Open a file", "افتح ملف"))
        b.setProperty("primary", "1")
        b.clicked.connect(main.open_dialog)
        r = QHBoxLayout()
        r.addStretch()
        r.addWidget(b)
        r.addStretch()
        v.addLayout(r)
        v.addSpacing(26)
        self.l = QListWidget()
        self.l.setFixedWidth(theme.px(560))
        self.l.setTextElideMode(Qt.ElideMiddle)
        self.l.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.l.itemClicked.connect(lambda i: main.open_files([i.data(Qt.UserRole)]))
        r = QHBoxLayout()
        r.addStretch()
        r.addWidget(self.l)
        r.addStretch()
        v.addLayout(r, 4)
        v.addStretch(1)

    def refresh(self):
        self.l.clear()
        for p in self.main.recent()[:9]:
            it = QListWidgetItem(theme.icon("page", 18, theme.C["dim"]), os.path.basename(p), self.l)
            it.setData(Qt.UserRole, p)
            it.setToolTip(p)


class Bridge(QObject):
    files = Signal(list)
    do = Signal(str, list)


class Main(QMainWindow):
    """One window. The first one starts the helpers; windows made later from a tab use the same ones, so a file moves
    between windows as it is, with its changes and its undo history."""

    def __init__(self, ctx, warm, settings, beside=None):
        super().__init__()
        self.settings = settings
        self.docs, self.gone = [], False
        if beside:
            for k in ("hub", "session", "engine", "pool", "jobs", "prints", "styles", "printer_caps", "shots"):
                setattr(self, k, getattr(beside, k))
        else:
            self.hub = SimpleNamespace(windows=[], last=None, n=0, updater=None, update=None)
            self.session = os.path.join(TEMP, f"{os.getpid()}-{uuid.uuid4().hex[:6]}")
            os.makedirs(self.session, exist_ok=True)
            self.engine = Engine(ctx, warm["engine"])
            self.pool = RenderPool(ctx, warm["render"])
            self.jobs, self.prints = Jobs(ctx), Jobs(ctx, "print")
            self.printer_caps, self.shots = {}, []
            self.load_styles()
        self.engine.crashed.connect(self.recover)
        self.busy, self.leaving, self.closing = 0, False, 0
        self.reading, self.before = False, None
        self.themed = settings.value("theme", "dark")
        self.awake = QTimer(self, singleShot=True)           # reading mode: the page box goes away when the mouse rests
        self.awake.timeout.connect(self.place)
        self.setWindowTitle(APP)
        self.setWindowIcon(theme.logo_icon())
        self.setAcceptDrops(True)
        self.setMinimumSize(760, 520)
        self.build_actions()
        self.build()
        if not beside:
            hub, shots = self.hub, self.shots
            each = lambda pick: lambda w: next((j for m in sorted(hub.windows, key=lambda m: m is not hub.last) for j in (pick(m, w),) if j), None)
            self.pool.providers = [lambda w: shots.pop(0) if shots else None, each(lambda m, w: m._view_job(0)), each(lambda m, w: m.find.next_job(w)),
                                   each(lambda m, w: m.side.next_job(w)), each(lambda m, w: m._view_job(1))]
        self.hub.windows.append(self)
        self.hub.last = self
        if beside:
            return
        g = settings.value("geometry")
        if not g or not self.restoreGeometry(g):
            s = QApplication.primaryScreen().availableGeometry()
            self.resize(int(s.width() * .8), int(s.height() * .88))
            self.move(s.x() + int(s.width() * .1), s.y() + int(s.height() * .05))

    def load_styles(self):
        self.styles = {k: {"color": RED, "width": 2} for k in SHAPES}
        self.styles.update(hl={"color": YEL, "width": 18}, marker={"color": YEL, "width": 18}, rub={"width": 24}, underline={"color": (.07, .45, .9)}, strike={"color": RED}, note={"color": (1, .75, .1)},
                           measure={"ratio": 100},
                           text={"family": "Dubai" if "Dubai" in theme.writing_fonts() else "Segoe UI", "size": 14, "color": (.08, .08, .08),
                                 "bold": False, "italic": False})
        try:
            for k, st in json.loads(self.settings.value("styles", "{}")).items():
                if k in self.styles:
                    self.styles[k].update({a: tuple(b) if isinstance(b, list) else b for a, b in st.items()})
        except (ValueError, TypeError, AttributeError):
            pass

    # ---- actions ---------------------------------------------------------
    def used(self, k):
        """A tool that came with an update was tried: its dot goes, in every window."""
        if k not in self.fresh:
            return
        self.settings.setValue("fresh", " ".join(x for x in self.fresh if x != k))
        for m in self.hub.windows:
            m.fresh = [x for x in m.fresh if x != k]
            for b in [m.dockb.get(k)] + ([m.ribbon.b.get(k), *m.ribbon.cat.values()] if m.ribbon else []):
                if b is not None and getattr(b, "new", None):
                    b.new.hide()
                    b.setToolTip(b.toolTip().replace(T("New: ", "جديد: "), ""))

    def build_actions(self):
        self.fresh = tour.fresh(self.settings)
        self.actions_, self.order = {}, []
        g_rev, g_edit, g_pages, g_file, g_conv, g_view = (T("Review", "مراجعة"), T("Edit", "تعديل"), T("Pages", "الصفحات"), T("File", "الملف"),
                                                          T("Export and protect", "تصدير وحماية"), T("View", "العرض"))
        tool = lambda t: lambda: self.set_tool(t)
        one = lambda f: lambda: self.tab() and self.tab().ready and f(self.tab())
        spec = [
            ("select", "select", g_edit, "Select", "تحديد", "V", tool("select"), "نسخ copy"),
            ("hand", "hand", g_edit, "Pan (or hold Space)", "بان: امسك وحرّك (أو Space)", "G", tool("hand"), "hand يد تحريك"),
            ("edit", "editline", g_edit, "Edit text", "تعديل النص", "E", tool("edit"), "كتابة change"),
            ("move", "move", g_edit, "Move a picture, table or anything", "نقل صورة أو جدول أو أي حاجة", "O", tool("move"), "resize object حرك تحريك مكان عنصر صور"),
            ("text", "text", g_edit, "Add text", "إضافة نص", "T", tool("text"), "كتابة write type"),
            ("erase", "erase", g_edit, "Erase", "مسح", "X", tool("erase"), "delete remove ازالة حذف"),
            ("rub", "rub", g_rev, "Eraser for what you drew", "استيكة للي رسمته", "R", tool("rub"), "eraser rubber ممحاة مسح امسح قلم delete"),
            ("image", "image", g_edit, "Add a picture", "إضافة صورة", "", self.pick_image, "photo logo"),
            ("sign", "sign", g_edit, "Signature", "توقيع", "", self.sign, "امضاء"),
            ("hl", "hl", g_rev, "Highlight", "هايلايت", "H", tool("hl"), "تظليل marker"),
            ("marker", "marker", g_rev, "Highlighter pen, drawn by hand", "قلم هايلايت بإيدك", "", tool("marker"), "تظليل highlight marker free حر"),
            ("rect", "box", g_rev, "Box", "بوكس", "B", tool("rect"), "مربع مستطيل rectangle"),
            ("cloud", "cloud", g_rev, "Revision cloud", "سحابة مراجعة", "C", tool("cloud"), "كلاود"),
            ("arrow", "arrow", g_rev, "Arrow", "سهم", "A", tool("arrow"), ""),
            ("line", "line", g_rev, "Line", "خط", "L", tool("line"), ""),
            ("ellipse", "circle", g_rev, "Circle", "دايرة", "", tool("ellipse"), ""),
            ("pen", "pen", g_rev, "Pen", "قلم", "P", tool("pen"), "رسم draw"),
            ("underline", "underline", g_rev, "Underline", "خط تحت النص", "", tool("underline"), ""),
            ("strike", "strike", g_rev, "Strike out", "شطب على النص", "", tool("strike"), ""),
            ("note", "note", g_rev, "Comment", "تعليق", "N", tool("note"), "ملاحظة note"),
            ("snip", "snip", g_rev, "Snip as picture", "قص صورة", "S", tool("snip"), "snipping screenshot لقطة سكرين"),
            ("measure", "ruler", g_rev, "Measure distance", "قياس مسافة", "M", tool("measure"), "مقياس scale"),
            ("compare", "compare", g_rev, "Compare two versions", "مقارنة نسختين", "", self.compare, "revision اصدار فرق"),
            ("pages", "panel", g_pages, "Show pages panel", "لوحة الصفحات", "F4", self.toggle_side, "thumbnails layers bookmarks فهرس"),
            ("rotate", "rotate", g_pages, "Rotate page", "لف الصفحة", "Ctrl+R", one(lambda t: t.op("rotate", uids=t.uids(), deg=90)), ""),
            ("rotall", "rotate", g_pages, "Rotate all pages", "لف كل الصفحات", "", one(lambda t: t.op("rotate", uids=[p.uid for p in t.view.pages], deg=90)), ""),
            ("insert", "plus", g_pages, "Insert pages from a file", "إضافة صفحات من ملف", "", self.insert_files, ""),
            ("blank", "page", g_pages, "Insert blank page", "صفحة فاضية", "", one(lambda t: t.op("insert_blank", at=t.view.cur + 1)), ""),
            ("delpage", "trash", g_pages, "Delete page", "مسح الصفحة", "Ctrl+Delete", self.delete_pages, "حذف"),
            ("extract", "split", g_pages, "Extract pages", "استخراج صفحات", "", self.extract, "split تقسيم"),
            ("splitall", "split", g_pages, "Split into single pages", "تقسيم كل صفحة في ملف", "", lambda: self.extract(True), ""),
            ("crop", "crop", g_pages, "Crop page", "قص حواف الصفحة", "", tool("crop"), ""),
            ("stamp", "numbers", g_pages, "Numbers, header, watermark", "ترقيم وعلامة مائية", "", self.stamp, "header footer"),
            ("open", "open", g_file, "Open", "فتح ملف", "Ctrl+O", self.open_dialog, ""),
            ("save", "save", g_file, "Save", "حفظ", "Ctrl+S", one(lambda t: t.save()), ""),
            ("saveas", "saveas", g_file, "Save as", "حفظ باسم", "Ctrl+Shift+S", one(lambda t: t.save_dialog()), ""),
            ("print", "print", g_file, "Print", "طباعة", "Ctrl+P", self.print_, "printer"),
            ("merge", "merge", g_file, "Merge files", "دمج ملفات", "", lambda: self.merge(), "combine join"),
            ("undo", "undo", g_file, "Undo", "تراجع", "Ctrl+Z", one(lambda t: t.undo()), ""),
            ("redo", "redo", g_file, "Redo", "إعادة", "Ctrl+Y", one(lambda t: t.redo()), ""),
            ("find", "search", g_file, "Find", "بحث", "Ctrl+F", lambda: self.find.open_(), "search"),
            ("images", "picture", g_conv, "Export as picture (300 / 600 / 1200 DPI)", "تصدير كصورة (300 / 600 / 1200 DPI)", "Ctrl+E", self.to_images, "image photo png jpg jpeg tiff convert density فوتو تحويل صور"),
            ("lastout", "open", g_conv, "Show my last saved file", "وريني آخر ملف حفظته", "", self.last_out, "where folder find lost فين مكان فولدر"),
            ("totext", "txt", g_conv, "Convert to text file", "تحويل لملف نصي", "", self.to_text, "txt"),
            ("ocr", "scan", g_conv, "Read the words in a scanned file (OCR)", "قراءة الكلام من ملف سكان (OCR)", "", self.read_words, "ocr scan scanned recognize searchable photo سكانر مصور مسح ضوئي او سي ار نص بحث نسخ صورة"),
            ("compress", "compress", g_conv, "Make file smaller", "تصغير حجم الملف", "", self.compress, "ضغط compress"),
            ("flatten", "flatten", g_conv, "Merge comments into the page", "تثبيت التعليقات في الصفحة", "", one(lambda t: t.op("flatten")), "flatten"),
            ("protect", "lock", g_conv, "Add a password", "كلمة سر للملف", "", self.protect, "حماية"),
            ("unprotect", "unlock", g_conv, "Remove the password", "شيل كلمة السر", "", self.unprotect, ""),
            ("scroll", "flow_scroll", g_view, "Pages: continuous", "الصفحات: ورا بعض", "", lambda: self.set_flow("scroll"), "scroll scrolling continuous سكرول متصل عرض"),
            ("single", "flow_single", g_view, "Pages: one at a time", "الصفحات: صفحة صفحة", "", lambda: self.set_flow("single"), "single page flip سنجل قلب تقليب عرض"),
            ("two", "flow_two", g_view, "Pages: two side by side", "الصفحات: صفحتين جنب بعض", "", lambda: self.set_flow("two"), "two double facing book كتاب عرض"),
            ("scroll2", "flow_scroll2", g_view, "Pages: two side by side, continuous", "الصفحات: صفحتين ورا بعض", "", lambda: self.set_flow("scroll2"), "two double scroll سكرول عرض"),
            ("read", "read", g_view, "Reading mode, full screen", "وضع القراءة، شاشة كاملة", "Ctrl+H", self.read, "read mode full screen presentation عرض ريد شاشة"),
            ("window", "popout", g_view, "Move this file to its own window", "الملف ده في شباك لوحده", "Ctrl+Shift+N", lambda: self.tab() and self.send(self.tab()), "detach separate new window tab فصل تاب ويندو نافذة"),
            ("paper", "paper", g_view, "Page colour: normal, warm, grey, night, black", "لون الصفحة: عادي، مصفر، رمادي، ليلي، أسود", "", self.next_paper, "dark night invert sepia eyes غامق ليل عين"),
            ("fitw", "width", g_view, "Fit width", "على عرض الشاشة", "Ctrl+1", one(lambda t: t.view.fit("width")), "zoom"),
            ("fitp", "fit", g_view, "Fit page", "الصفحة كاملة", "Ctrl+0", one(lambda t: t.view.fit("page")), "zoom"),
            ("actual", "zin", g_view, "Actual size", "الحجم الأصلي", "Ctrl+2", one(lambda t: t.view.set_zoom(96 / 72)), "100 zoom"),
            ("settings", "gear", g_view, "Settings", "الإعدادات", "Ctrl+,", lambda: self.open_settings(), "options theme colours language الوان لغة شكل ثيم"),
            ("keys", "info", g_view, "Shortcuts", "الاختصارات", "F1", lambda: self.open_settings(2), "help keyboard مساعدة"),
            ("layout", "swap", g_view, "Tools on top / floating", "الأدوات فوق بتابات / شريط عايم", "F10", self.toggle_layout, "ribbon menu bar منيو شريط بار تابات"),
            ("lang", "globe", g_view, "العربية", "English", "", self.toggle_lang, "language لغة"),
            ("tour", "play", g_view, "A quick tour of the program", "جولة سريعة في البرنامج", "", lambda: tour.show(self), "help new what intro شرح تعليم مساعدة جديد"),
            ("about", "info", g_view, f"About {NAME}", f"عن {NAME_AR}", "", lambda: self.open_settings(3), "version help مساعدة نسخة اصدار"),
        ]
        for key, ic, grp, en, ar, sc, fn, words in spec:
            a = QAction(theme.icon(ic), T(en, ar), self)
            a.icon_name, a.group, a.en, a.ar, a.words, a.hidden_ = ic, grp, en, ar, words, False
            if sc:
                a.setShortcut(QKeySequence(sc))
            a.triggered.connect(lambda *_, fn=fn, key=key: (self.used(key), fn()))
            self.addAction(a)
            self.actions_[key] = a
            self.order.append(a)
        for sc, fn in (("Ctrl+K", lambda: self.palette.popup()), ("Ctrl+W", lambda: self.tab() and self.close_tab(self.tabs.currentIndex())),
                       ("Ctrl+=", lambda: self.zoom(1.2)), ("Ctrl++", lambda: self.zoom(1.2)), ("Ctrl+-", lambda: self.zoom(1 / 1.2)),
                       ("Ctrl+Shift+Z", lambda: self.actions_["redo"].trigger()), ("Ctrl+V", self.paste),
                       ("Ctrl+Tab", lambda: self.tabs.count() and self.tabs.setCurrentIndex((self.tabs.currentIndex() + 1) % self.tabs.count())),
                       ("F3", lambda: self.find.step(1)), ("F11", lambda: self.read(False) if self.reading else self.showNormal() if self.isFullScreen() else self.showFullScreen())):
            QShortcut(QKeySequence(sc), self, fn)

    def build(self):
        A = self.actions_
        root = QWidget(objectName="root")
        self.setCentralWidget(root)
        v = QVBoxLayout(root)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(0)
        top = self.topw = QWidget(objectName="top")
        top.setAttribute(Qt.WA_StyledBackground)
        self.dock_mode = self.settings.value("dock", "bottom")
        bar = self.dock_mode == "top"
        top.setProperty("slim", "1" if bar else "0")
        top.setFixedHeight(theme.px(40 if bar else 48))
        h = QHBoxLayout(top)
        h.setContentsMargins(10, 0, 10, 0)
        h.setSpacing(3)
        self.sideb = btn("panel", T("Pages, bookmarks, layers (F4)", "الصفحات والفهرس والـ Layers ‏(F4)"), self.toggle_side, True)
        h.addWidget(self.sideb)
        self.tabs = TabBar(self)
        self.tabs.setExpanding(False)
        self.tabs.setTabsClosable(False)
        self.tabs.setMovable(False)
        self.tabs.setElideMode(Qt.ElideMiddle)
        self.tabs.setDrawBase(False)
        self.tabs.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
        self.tabs.hide()
        self.tabs.setFocusPolicy(Qt.NoFocus)
        self.tabs.currentChanged.connect(self.switched)
        self.tabs.installEventFilter(self)
        h.addWidget(self.tabs)
        h.addWidget(btn("plus", T("Open a file (Ctrl+O)", "افتح ملف ‏(Ctrl+O)"), self.open_dialog, size=14))
        h.addStretch(1)
        self.topb = {}
        for k in ("find", "undo", "redo", "save", "images", "print"):
            b = btn(A[k].icon_name, f"{A[k].text()} ({A[k].shortcut().toString()})", A[k].trigger)
            self.topb[k] = b
            h.addWidget(b)
        h.addWidget(btn("swap", T("Tools on top or floating (F10)", "الأدوات فوق أو شريط عايم ‏(F10)"), self.toggle_layout))
        h.addWidget(btn("gear", T("Settings (Ctrl+,)", "الإعدادات ‏(Ctrl+,)"), self.open_settings))
        v.addWidget(top)
        self.ribbon = None
        mid = QHBoxLayout()
        mid.setSpacing(0)
        v.addLayout(mid, 1)
        self.side = Side(self)
        self.side.hide()
        mid.addWidget(self.side)
        self.stage = QWidget()
        mid.addWidget(self.stage, 1)
        sv = QVBoxLayout(self.stage)
        sv.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        sv.addWidget(self.stack)
        self.home = Home(self)
        self.stack.addWidget(self.home)
        self.stage.installEventFilter(self)
        # floating dock: the things you use every day
        self.dock = QFrame(self.stage, objectName="dock")
        self.peek = False
        dh = QHBoxLayout(self.dock)
        if self.dock_mode in ("left", "right"):
            dh.setDirection(QHBoxLayout.TopToBottom)
        dh.setContentsMargins(7, 6, 7, 6)
        dh.setSpacing(3)
        self.dockb = {}
        for k in ("select", "hand", "edit", "move", "text", "hl", "rect", "rub", "snip"):
            b = btn(A[k].icon_name, f"{A[k].text()} ({A[k].shortcut().toString()})", A[k].trigger, True, 20)
            self.dockb[k] = b
            if k in self.fresh:
                b.new = tour.New(b)
            dh.addWidget(b)
        dh.addWidget(btn("more", T("All tools (Ctrl+K)", "كل الأدوات ‏(Ctrl+K)"), lambda: self.palette.popup(), size=20))
        self.readw = QFrame(self.stage, objectName="zoom")               # reading mode: colours, scrolling by itself, one bright line
        rh = QHBoxLayout(self.readw)
        rh.setContentsMargins(10, 4, 8, 4)
        rh.setSpacing(3)
        self.rdots, self.speed = [], self.settings.value("rsec", 5, int)
        for k, en, ar in PAPERS:
            d = Dot(QColor(PAPER[k][1] if k in PAPER and not PAPER[k][2] else PAPER[k][0] if k in PAPER else "#FFFFFF").getRgbF()[:3], lambda _, k=k: self.set_paper(k))
            d.edge = "dim"
            d.setToolTip(T(en, ar))
            d.setAccessibleName(T(en, ar))
            self.rdots.append(d)
            rh.addWidget(d)
        self.playb = btn("play", "", self.auto_scroll, size=16)
        self.speed = self.speed if self.speed in SECS else 5
        self.speedl = QToolButton()
        self.speedl.setToolTip(T("How fast it scrolls", "سرعة السكرول"))
        self.speedl.setCursor(Qt.PointingHandCursor)
        self.speedl.setMinimumWidth(theme.px(112))
        self.speedl.clicked.connect(self.speed_menu)
        self.rulerb = btn("ruler", T("Keep only the lines at the mouse bright (L)", "نوّر السطور اللي عند الماوس بس ‏(L)"), self.ruler, True, size=17)
        rh.addSpacing(8)
        for w in (self.playb, btn("minus", T("Slower", "أبطأ"), lambda: self.auto_scroll(faster=-1), size=13), self.speedl,
                  btn("plus", T("Faster", "أسرع"), lambda: self.auto_scroll(faster=1), size=13), self.rulerb,
                  btn("close", T("Leave reading (Esc)", "اخرج من القراءة ‏(Esc)"), lambda: self.read(False), size=12)):
            rh.addWidget(w)
        self.readw.hide()
        self.zoomw = QFrame(self.stage, objectName="zoom")
        zh = QHBoxLayout(self.zoomw)
        zh.setContentsMargins(6, 3, 6, 3)
        zh.setSpacing(1)
        self.pageb = QLineEdit()
        self.pageb.setFixedWidth(theme.px(46))
        self.pageb.setAlignment(Qt.AlignCenter)
        self.pageb.setStyleSheet("padding:2px;border:0;min-height:18px;")
        self.pageb.setAccessibleName(T("Page number", "رقم الصفحة"))
        self.pageb.returnPressed.connect(self.jump)
        self.pagen = QLabel()
        self.pagen.setProperty("dim", "1")
        self.zoomb = QToolButton()
        self.zoomb.setMinimumWidth(theme.px(52))
        self.zoomb.clicked.connect(lambda: self.tab() and self.tab().view.fit("width" if self.tab().view.fitmode == "page" else "page"))
        self.zoomb.setToolTip(T("Fit page / fit width", "الصفحة كاملة / على العرض"))
        back, on = ("right", "left") if theme.LANG == "ar" else ("left", "right")
        self.turnb = [btn(back, T("Previous page (Page Up)", "الصفحة اللي قبلها ‏(Page Up)"), lambda: self.tab().view.turn(-1), size=13),
                      btn(on, T("Next page (Page Down)", "الصفحة اللي بعدها ‏(Page Down)"), lambda: self.tab().view.turn(1), size=13)]
        self.flowb = btn("flow_scroll", T("How pages are shown", "طريقة عرض الصفحات"), self.flow_menu, size=17)
        for w in (self.flowb, self.turnb[0], self.pageb, self.pagen, self.turnb[1], btn("zout", T("Smaller", "أصغر"), lambda: self.zoom(1 / 1.2), size=15), self.zoomb,
                  btn("zin", T("Bigger", "أكبر"), lambda: self.zoom(1.2), size=15)):
            zh.addWidget(w)
        self.zoomb.setText("20000%")                     # room for the biggest number, so nothing is cut and the buttons beside it stay put
        self.zoomb.ensurePolished()
        self.zoomb.setMinimumWidth(max(theme.px(52), self.zoomb.sizeHint().width()))
        self.savew = SaveChip(self)
        self.caps = Caps(self)
        self.find = Find(self)
        self.toast_ = Toast(self)
        self.card = Card(self)
        self.palette = Palette(self)
        self.home.refresh()
        if bar:                                          # last: it looks at the open document
            self.ribbon = Ribbon(self)
            v.insertWidget(1, self.ribbon)
        self.sync(None)

    def rebuild_ui(self):
        """After a theme or language change."""
        tabs, cur = self.docs, self.tabs.currentIndex()
        side = self.side.isVisible()
        self.docs = []
        for t in tabs:
            self.stack.removeWidget(t)
            t.setParent(None)
        for a in list(self.actions()):
            self.removeAction(a)
        for s in self.findChildren(QShortcut):
            s.setEnabled(False)
            s.deleteLater()
        self.build_actions()
        self.build()
        for t in tabs:
            self._add(t)
        self.tabs.blockSignals(True)
        self.tabs.setCurrentIndex(cur)
        self.tabs.blockSignals(False)
        self.switched(cur)
        if side:
            self.toggle_side()
        theme.dark_caption(self)

    def look(self):
        """Read the look from the settings and redraw every window with it."""
        for m in self.hub.windows:
            m.read(False)
        if self.settings.value("theme", "dark") != self.themed:           # a theme chosen by hand wins over the page colour
            self.settings.setValue("paper", "white")
            for m in self.hub.windows:
                m.themed = self.settings.value("theme", "dark")
                for t in m.docs:
                    t.view.set_paper("white")
        load_look(self.settings)
        QApplication.instance().setStyleSheet(theme.qss())
        QApplication.instance().setLayoutDirection(Qt.RightToLeft if theme.LANG == "ar" else Qt.LeftToRight)
        for m in self.hub.windows:
            m.rebuild_ui()

    def toggle_layout(self):
        if self.dock_mode == "top":
            self.settings.setValue("dock", self.settings.value("dock_float", "bottom"))
        else:
            self.settings.setValue("dock_float", self.dock_mode)
            self.settings.setValue("dock", "top")
        self.look()

    def toggle_lang(self):
        self.settings.setValue("lang", "en" if theme.LANG == "ar" else "ar")
        shell.sync(self.settings)
        self.look()

    def open_settings(self, page=0):
        pos = None
        while True:
            d = Settings(self, page)
            if pos:
                d.move(pos)
            again = d.exec() == Settings.AGAIN
            page, pos = d.page(), d.pos()
            d.deleteLater()
            if not again:
                break
            self.look()
        for t in (t for m in self.hub.windows for t in m.docs):
            t.view.wheel_zoom = self.settings.value("wheel", "0") == "1"

    # ---- new versions ----------------------------------------------------
    def can_update(self):
        from . import UPDATES
        return bool(UPDATES or os.environ.get("WARAQA_UPDATES"))

    def updater(self):
        if not self.hub.updater:
            from .update import Updater
            u = self.hub.updater = Updater()
            last = lambda: self.hub.last
            u.found.connect(lambda m: last().offer(m))
            u.nothing.connect(lambda: last().settings.setValue("updlast", int(time.time())))
            u.moved.connect(lambda a, b: last().loading(a, b))
            u.ready.connect(lambda f: last().loaded(f))
            u.lost.connect(lambda e: last().load_failed(e))
        return self.hub.updater

    def look_for_update(self, first=False):
        """At every start, and once a day in one that stays open. No connection, no word about it."""
        try:
            last = 0 if first else int(self.settings.value("updlast", 0))
        except ValueError:
            last = 0
        if self.can_update() and self.settings.value("updates", "1") == "1" and not 0 <= time.time() - last < 20 * 3600 and not self.hub.last.reading:
            self.updater().look()

    def not_now(self, v):
        """"Later" means later: this version is not mentioned again before tomorrow."""
        self.card.hide()
        self.settings.setValue("updwait", f"{v} {int(time.time())}")

    def put_off(self, v):
        try:
            old, at = str(self.settings.value("updwait", "")).split()
            return old == v and 0 <= time.time() - int(at) < 20 * 3600
        except ValueError:
            return False

    def offer(self, m):
        self.settings.setValue("updlast", int(time.time()))
        if self.hub.updater.loading or self.put_off(m["version"]):
            return
        self.hub.new = m
        text = m["notes"][theme.LANG] or T("Your files and settings stay as they are.", "ملفاتك وإعداداتك هتفضل زي ما هي.")
        mb = max(1, round(m["size"] / 1e6))
        self.card.show_(T(f"There is an update: {m['version']}. Install it now?", f"فيه نسخة {m['version']} جديدة، تحدّث دلوقتي؟"), text + "\n" + T(f"Download: {mb} MB", f"حجم التنزيل: {mb} ميجا"), None,
                        [(T("Update now", "حدّث دلوقتي"), self.get_update), (T("Later", "بعدين"), lambda: self.not_now(m["version"]))], 3600, good=False)

    def get_update(self):
        self.card.hide()
        self.loading(0, self.hub.new["size"], True)
        self.updater().download(self.hub.new, os.path.join(data_dir(), "update"))

    def loading(self, a, b, first=False):
        u, name = self.hub.updater, T("Downloading the update. You can go on working.", "التحديث بينزل. كمّل شغلك عادي.")
        if first or self.toast_.isVisible() and self.toast_.l.text() == name and u.loading and not u.stop.is_set():
            self.toast_.show_(name, (T("Cancel", "إلغاء"), lambda: u.stop.set()), (a // 1024, b // 1024))

    def loaded(self, f):
        self.toast_.hide()
        self.card.show_(T("The update is ready", "التحديث جاهز"), T("Waraqa closes, updates and opens again with the same files. It asks first about anything not saved.",
                                                                  "ورقة هتقفل وتتحدّث وتفتح تاني بنفس الملفات. ولو فيه حاجة ما اتحفظتش هتسألك الأول."), None,
                        [(T("Update and reopen", "حدّث وافتح تاني"), lambda: self.leave_for(f)), (T("Later", "بعدين"), self.card.hide)], 600)

    def load_failed(self, e):
        self.toast(T("The update did not come through. What arrived is kept.", "التحديث ما نزلش كله. اللي نزل منه محفوظ."), (T("Go on", "كمّل"), self.get_update))

    def leave_for(self, setup):
        self.card.hide()
        docs = [t for m in self.hub.windows for t in m.docs]
        self.hub.update = setup, json.dumps({"from": VERSION, "notes": self.hub.new["notes"], "files": [t.path for t in docs if not t.save_as and os.path.exists(t.path)]})
        self.hub.last.close()

    def welcome(self, what, left=40):
        """The tour or the news, once the window (and the file it was started with) is on screen and nobody is being asked anything."""
        t = self.tab()
        if left and (QApplication.activeModalWidget() or self.reading or t and not t.ready):
            return QTimer.singleShot(500, lambda: self.gone or self.welcome(what, left - 1))
        if not self.gone:
            tour.told(self.settings, what)
            tour.show(self, what)
            if what != "tour":
                self.fresh = tour.fresh(self.settings)
                self.mark_new()

    def mark_new(self):
        for k in self.fresh:
            b = self.dockb.get(k)
            if b and not getattr(b, "new", None):
                b.new = tour.New(b)
        if self.ribbon:
            key, self.ribbon.cur = self.ribbon.cur, None
            self.ribbon.open_(key)
            for c, _, _, items in self.ribbon.TABS:
                if set(self.fresh) & set(items.split()) and not getattr(self.ribbon.cat[c], "new", None):
                    self.ribbon.cat[c].new = tour.New(self.ribbon.cat[c])

    def came_back(self, quiet=False):
        """First start after an update: the same files, and one line about what is new."""
        old = self.settings.value("reopen", "")
        if not old:
            return
        self.settings.remove("reopen")
        self.settings.sync()
        try:
            old = json.loads(old)
            files, before, notes = [f for f in old["files"] if os.path.exists(f)], old["from"], old["notes"].get(theme.LANG, "")
        except (ValueError, KeyError, TypeError, AttributeError):
            return
        self.open_files(files)
        if before != VERSION:
            quiet or self.card.show_(T(f"Updated to version {VERSION}", f"ورقة اتحدّثت لنسخة {VERSION}"), notes or T("Your files and settings are as they were.", "ملفاتك وإعداداتك زي ما هي."), None, (), 20)
            QTimer.singleShot(15000, lambda: shutil.rmtree(os.path.join(data_dir(), "update"), ignore_errors=True))      # the installer may still be closing
        elif self.can_update():
            self.toast(T("The update was not installed. This is still the version you had.", "التحديث ما اتسطبش. دي لسه النسخة اللي كانت عندك."))

    def slide(self, w, dx=0, dy=12):
        """Tiny entrance for floating panels. Never touches the page itself."""
        if self.settings.value("motion", "1") != "1":
            return
        end = w.pos()
        a = QPropertyAnimation(w, b"pos", w)
        a.setDuration(150)
        a.setEasingCurve(QEasingCurve.OutCubic)
        a.setStartValue(end + QPoint(dx, dy))
        a.setEndValue(end)
        w.anim = a
        a.start()

    def dock_peek(self, y):
        """Hidden tool strip: comes up when the mouse nears the bottom edge."""
        if self.reading:
            shown = self.awake.isActive()
            self.awake.start(2000)
            if not shown:
                self.place()
            return
        if self.dock_mode != "hide":
            return
        h = self.stage.height()
        want = y > h - theme.px(46) or (self.peek and y > h - self.dock.height() - theme.px(50))
        if want != self.peek:
            self.peek = want
            self.place()
            if want:
                self.slide(self.dock, dy=30)

    def credit(self):
        """A short hello when the program starts with a file. Sits in the corner, the page is usable at once."""
        f = QFrame(self.stage, objectName="credit")
        h = QHBoxLayout(f)
        h.setContentsMargins(12, 8, 18, 8)
        l = QLabel()
        l.setPixmap(theme.logo(theme.px(30)))
        h.addWidget(l)
        t = QLabel(f"<b>{T(NAME, NAME_AR)}</b><br><span style='color:{theme.C['dim']}'>" + T(f"Developed by {AUTHOR[0]}", f"تطوير {AUTHOR[1]}") + "</span>")
        h.addWidget(t)
        f.setAttribute(Qt.WA_TransparentForMouseEvents)
        f.adjustSize()
        f.move(18, self.stage.height() - f.height() - 18)
        f.show()
        f.raise_()
        self.slide(f, -60, 0)
        QTimer.singleShot(2600, f.deleteLater)

    # ---- layout ----------------------------------------------------------
    def place(self):
        s, m, mode = self.stage.size(), 14, self.dock_mode
        has = self.tab() is not None
        floats = (self.dock, self.zoomw, self.readw, self.savew, self.caps, self.find, self.toast_, self.card, self.palette)
        for w in floats:
            a = getattr(w, "anim", None)
            if a:
                a.stop()
        self.tabs.setVisible(self.tabs.count() > 0)
        self.dock.setVisible(has and not self.reading and mode != "top" and (mode != "hide" or self.peek))
        awake = self.awake.isActive() or self.zoomw.underMouse() or self.readw.underMouse()
        self.zoomw.setVisible(has and (not self.reading or awake))
        self.readw.setVisible(has and self.reading and awake)
        if self.reading:
            self.caps.hide()
        for w in (self.dock, self.zoomw, self.readw, self.savew, self.caps, self.toast_, self.find, self.card):
            w.adjustSize()
        low = s.height() - m
        self.readw.move((s.width() - self.readw.width()) // 2, s.height() - self.readw.height() - 18)
        if mode in ("left", "right"):
            self.dock.move(m if mode == "left" else s.width() - self.dock.width() - m - 12, max(6, (s.height() - self.dock.height()) // 2))
            y = low + 8
        else:
            self.dock.move((s.width() - self.dock.width()) // 2, low - self.dock.height())
            y = self.dock.y() if mode == "bottom" or self.peek else low + 8
        if self.reading:
            y = self.readw.y()
        self.zoomw.move(s.width() - self.zoomw.width() - 26, s.height() - self.zoomw.height() - 18)
        if self.dock.isVisible() and self.zoomw.geometry().adjusted(-8, -8, 8, 8).intersects(self.dock.geometry()):
            self.zoomw.move(s.width() - self.zoomw.width() - 26, m)
        z = self.zoomw.geometry()
        self.savew.move(z.right() - self.savew.width() + 1, z.bottom() + 9 if z.y() < s.height() // 2 else z.y() - self.savew.height() - 8)
        cy = y - self.caps.height() - 8
        top = 12
        if mode == "top":                                # options open right under the tools
            self.caps.move(max(6, (s.width() - self.caps.width()) // 2), 8)
            cy = y
            if self.caps.isVisible():
                top = self.caps.height() + 16
        else:
            self.caps.move(max(6, (s.width() - self.caps.width()) // 2), cy)
        ty = (cy if self.caps.isVisible() else y) - self.toast_.height() - 8
        self.toast_.move((s.width() - self.toast_.width()) // 2, ty if has else s.height() - self.toast_.height() - 24)
        self.card.move(18, max(10, min(s.height() - 18, y) - self.card.height() - (8 if y < s.height() - 18 else 0)))
        self.find.move((s.width() - self.find.width()) // 2, top)
        self.palette.resize(theme.px(400), min(theme.px(520), s.height() - 110))
        self.palette.move((s.width() - self.palette.width()) // 2, (top if mode == "top" else max(10, y - self.palette.height() - 8)) if has else 40)
        for w in floats:
            if w.isVisible():
                w.raise_()

    def eventFilter(self, o, e):
        if o is getattr(self, "stage", None) and e.type() == QEvent.Resize:
            QTimer.singleShot(0, self.place)
        elif o is self.tabs and e.type() == QEvent.MouseButtonRelease and e.button() == Qt.MiddleButton:
            i = self.tabs.tabAt(e.position().toPoint())
            if i >= 0:
                self.close_tab(i)
        return False

    def toast(self, text, action=None, progress=None):
        self.toast_.show_(text, action, progress)

    def explain(self, err, tab=None):
        kind, _, name = str(err).partition(": ")
        if kind == "password" and name:
            return self.toast(T(f"{name} has a password. Open it on its own first.", f"الملف {name} عليه كلمة سر. افتحه لوحده الأول."))
        if kind == "no-print":
            return self.toast(T(f"The author does not allow printing {name}.", f"صاحب الملف {name} مانع طباعته."))
        known = {"locked": T("The author locked editing on this file.", "صاحب الملف قافل التعديل عليه."),
                 "last page": T("A file needs at least one page.", "لازم يفضل في الملف صفحة واحدة على الأقل."),
                 "password": T("That file has a password. Open it on its own first.", "الملف ده عليه كلمة سر. افتحه لوحده الأول."),
                 "jpg-too-big": T("Too large for JPG. Choose PNG or TIFF.", "المقاس كبير على JPG. اختار PNG أو TIFF."),
                 "too-big": T("This page is too big for a picture at that density. Choose a smaller number.", "الصفحة دي كبيرة على الكثافة دي. اختار رقم أصغر."),
                 "nothing-here": T("Nothing whole inside that box. Draw it around all of the thing.", "مفيش حاجة كاملة جوه البوكس. ارسمه حوالين العنصر كله."),
                 "crashed": T("That step stopped unexpectedly. Try it again.", "الخطوة دي وقفت فجأة. جرّب تاني."),
                 "busy": T("The file is open in another program.", "الملف مفتوح في برنامج تاني.")}
        self.toast(known.get(err, T("That did not work: ", "ما ظبطتش: ") + str(err)[:140]))

    # ---- tabs ------------------------------------------------------------
    def tab(self):
        w = self.stack.currentWidget()
        return w if isinstance(w, Tab) else None

    def all_tabs(self):
        return list(self.docs)

    def front(self):
        if self.isMinimized():
            self.showNormal()
        self.raise_()
        self.activateWindow()

    def changeEvent(self, e):
        super().changeEvent(e)
        if e.type() == QEvent.ActivationChange and self.isActiveWindow() and not self.gone:
            self.hub.last = self

    def open_files(self, files):
        for f in files:
            f = os.path.abspath(f)
            if not os.path.exists(f):
                self.toast(T("File not found", "الملف مش موجود"))
                self.settings.setValue("recent", json.dumps([p for p in self.recent() if p != f]))
                self.home.refresh()
                continue
            old = next(((m, i) for m in self.hub.windows for i, t in enumerate(m.docs) if os.path.normcase(t.path) == os.path.normcase(f)), None)
            if old:
                old[0].tabs.setCurrentIndex(old[1])
                old[0] is self or old[0].front()
                continue
            self.hub.n += 1
            t = Tab(self, self.hub.n, f)
            t.view.wheel_zoom = self.settings.value("wheel", "0") == "1"
            t.view.pageChanged.connect(lambda i, t=t: t.main.page_changed(t, i))
            t.view.zoomChanged.connect(lambda t=t: t.main.page_changed(t))
            t.view.selected.connect(lambda *_, t=t: QTimer.singleShot(0, t.main.caps.rebuild))
            t.view.editing.connect(lambda *_, t=t: QTimer.singleShot(0, t.main.caps.rebuild))
            self.adopt(t)
            t.open()

    def _add(self, t, at=None):
        at = len(self.docs) if at is None else at
        t.main = self
        self.docs.insert(at, t)
        self.stack.addWidget(t)
        self.tabs.blockSignals(True)
        i = self.tabs.insertTab(at, "")
        self.tabs.blockSignals(False)
        self._closer(i, t)
        self.label(t)
        return i

    def label(self, t):
        i = self.docs.index(t)
        self.tabs.setTabText(i, ("• " if t.dirty else "") + t.name)
        self.tabs.setTabToolTip(i, t.path + "\n" + T("Drag it out for a window of its own", "اسحبه بره البار يبقى في شباك لوحده"))

    def adopt(self, t, at=None):
        i = self._add(t, at)
        self.tabs.blockSignals(True)
        self.tabs.setCurrentIndex(i)
        self.tabs.blockSignals(False)
        self.switched(i)

    def reorder(self, i, j):
        self.docs.insert(j, self.docs.pop(i))
        self.tabs.blockSignals(True)
        self.tabs.moveTab(i, j)
        self.tabs.blockSignals(False)

    # ---- a file in a window of its own ------------------------------------------
    def send(self, t, to=None, pos=None):
        """Move an open file to another window, or to a new one (at pos when it was dragged there)."""
        if t not in self.docs or to is not None and to not in self.hub.windows:
            return
        if t.view.editor:                                # words still being typed go in first
            t.view.editor.finish()
            QTimer.singleShot(250, lambda: self.send(t, to, pos))
            return
        self.read(False)
        if to is None and len(self.docs) == 1:
            if pos is None:
                return self.toast(T("This file already has a window of its own.", "الملف ده لوحده في الشباك أصلًا."))
            if self.isMaximized():
                self.showNormal()
            return self.sit(pos)
        new = to is None
        m = to or Main(None, None, self.settings, self)
        if new:
            big = self.isMaximized() or self.isFullScreen()
            m.resize(self.normalGeometry().size() if big else self.size())
            m.sit(pos, self)
        at = m.tabs.tabAt(m.tabs.mapFromGlobal(pos)) if pos and not new else -1
        self.toast_.hide()
        if self.find.tab is t:
            self.find.close_()
            self.find.tab = None
        t.view.play(False)
        i = self.docs.index(t)
        self.take(i)
        m.adopt(t, at if at >= 0 else None)
        self.switched(self.tabs.currentIndex())
        m.show()
        m.front()
        t.view.setFocus()
        self.leave_if_empty()

    def sit(self, pos=None, near=None):
        """Place the window so that its tab is under the mouse; without a mouse, on the other screen if there is one."""
        here = (near or self).screen()
        scr = QApplication.screenAt(pos) if pos else next((x for x in QApplication.screens() if x is not here), here)
        a = (scr or here).availableGeometry()
        self.resize(min(self.width(), int(a.width() * .94)), min(self.height(), int(a.height() * .92)))
        if pos:
            x, y = pos.x() - (self.width() - theme.px(110) if theme.LANG == "ar" else theme.px(110)), pos.y() - 32 - theme.px(22)
        elif scr is here:
            x, y = near.x() + 48, near.y() + 48
        else:
            x, y = a.x() + (a.width() - self.width()) // 2, a.y() + (a.height() - self.height()) // 3
        self.move(max(a.x(), min(x, a.right() - self.width() - 8)), max(a.y(), min(y, a.bottom() - self.height() - 40)))

    def take(self, i):
        t = self.docs.pop(i)
        self.stack.removeWidget(t)
        self.tabs.blockSignals(True)
        self.tabs.removeTab(i)
        self.tabs.blockSignals(False)
        return t

    def leave_if_empty(self):
        """An extra window goes away with its last file. The last window stays and shows the start page."""
        if not self.docs and len(self.hub.windows) > 1 and not self.busy:
            QTimer.singleShot(0, lambda: self.docs or len(self.hub.windows) < 2 or self.close())

    def retire(self):
        """This window is closed, others live on. Answers still on their way to it may land, then it is freed."""
        self.gone = True
        self.hub.windows.remove(self)
        if self.hub.last is self:
            self.hub.last = self.hub.windows[-1]
        self.engine.crashed.disconnect(self.recover)
        free = lambda: QTimer.singleShot(300000, free) if self.busy else self.deleteLater()
        QTimer.singleShot(300000, free)

    def _closer(self, i, t):
        b = btn("close", T("Close", "اقفل"), lambda: t in self.docs and self.close_tab(self.docs.index(t)), size=9, color=theme.C["dim"])
        b.setFixedSize(theme.px(20), theme.px(20))
        b.setStyleSheet("padding:2px")
        self.tabs.setTabButton(i, QTabBar.RightSide if theme.LANG != "ar" else QTabBar.LeftSide, b)

    def tab_ready(self, t):
        if not t.save_as:
            self.add_recent(t.path)
        if t is self.tab():
            self.side.refresh(t, True)
            self.caps.rebuild()
            self.place()
            t.view.setFocus()
        try:
            pos = json.loads(self.settings.value("places", "{}")).get(t.path)
        except ValueError:
            pos = None
        if pos and 0 < pos < len(t.view.pages):
            t.view.goto(pos)
        while len(self.pool.workers) < min(4, max(2, (os.cpu_count() or 4) // 2)):
            self.pool.add()

    def drop_tab(self, t):
        if t not in self.all_tabs():
            return
        i = self.all_tabs().index(t)
        if t.ready:
            try:
                pl = json.loads(self.settings.value("places", "{}"))
            except ValueError:
                pl = {}
            pl.pop(t.path, None)
            pl[t.path] = t.view.cur
            self.settings.setValue("places", json.dumps(dict(list(pl.items())[-60:])))
        self.engine.call("close", t.did)
        self.pool.forget(t.dir)
        self.take(i)
        t.view.pages = []
        QTimer.singleShot(10000, t.deleteLater)          # answers still on their way to it may land first
        self.switched(self.tabs.currentIndex())

    def close_tab(self, i, then=None, tries=0):
        t = self.all_tabs()[i]
        if t.ready and (t.settle() or t.saving) and tries < 200:         # the last change is still on its way in: only then is it known what to ask
            QTimer.singleShot(50, lambda: t in self.all_tabs() and self.close_tab(self.all_tabs().index(t), then, tries + 1))
            return
        fin = lambda: (self.drop_tab(t), then() if then else self.leave_if_empty())
        if t.ready and (t.dirty or t.flying):
            self.tabs.setCurrentIndex(i)
            m = QMessageBox(self)
            m.setWindowTitle(APP)
            m.setText(T(f"Save your changes to {t.name}?", f"تحفظ التعديلات في {t.name}؟"))
            s = m.addButton(T("Save", "احفظ"), QMessageBox.AcceptRole)
            other = None
            if passing(t.path) and not t.save_as:            # WhatsApp, a zip, a mail: the only moment left to keep it somewhere safe
                m.setInformativeText(T("It was opened from inside another program, so it may be hard to find later.", "الملف مفتوح من جوه برنامج تاني، وممكن ما تلاقيهوش بعدين."))
                other = m.addButton(T("Save somewhere else…", "احفظه في مكان تاني…"), QMessageBox.ActionRole)
            n = m.addButton(T("Don't save", "ما تحفظش"), QMessageBox.DestructiveRole)
            m.addButton(T("Cancel", "إلغاء"), QMessageBox.RejectRole)
            m.setDefaultButton(s)
            theme.dark_caption(m)
            m.exec()
            if m.clickedButton() is s:
                t.save(then=fin)
            elif other and m.clickedButton() is other:
                t.save_dialog(fin)
            elif m.clickedButton() is n:
                fin()
            else:
                self.hub.update = None                   # "cancel" also calls off closing for an update
            return
        fin()

    def switched(self, i):
        tabs = self.all_tabs()
        t = tabs[i] if 0 <= i < len(tabs) else None
        self.stack.setCurrentWidget(t or self.home)
        self.palette.hide()
        for x in tabs:
            x is t or x.view.play(False)
        if self.reading:
            self.sync_read()
        if self.find.isVisible():
            self.find.close_()
        if t:
            self.side.refresh(t, True)
            t.view.setFocus()
            t.view.refresh()
        else:
            self.read(False)
            self.side.tab = None
            self.side.hide()
            self.sideb.setChecked(False)
            self.home.refresh()
        self.sync(t)
        self.set_tool(t.view.tool if t else "select")
        self.place()

    def sync(self, t):
        """Buttons follow the current document."""
        if t is not self.tab():
            if t in self.docs:
                self.label(t)
            return
        on = bool(t and t.ready)
        for k, a in self.actions_.items():
            if k not in ("open", "merge", "lang", "settings", "keys", "about", "tour", "layout", "lastout"):
                a.setEnabled(on)
        self.actions_["undo"].setEnabled(on and t.can_undo is not None)
        self.actions_["redo"].setEnabled(on and t.can_redo is not None)
        self.actions_["save"].setEnabled(on)
        self.actions_["unprotect"].hidden_ = not (on and t.info.get("encrypted"))
        for k, b in self.topb.items():
            b.setEnabled(self.actions_[k].isEnabled())
        if self.ribbon:
            self.ribbon.sync()
        self.sideb.setEnabled(on)
        self.setWindowTitle(f"{t.name} – {APP}" if t else APP)
        if t:
            self.label(t)
            if on:
                if self.side.tab is t:
                    self.side.refresh(t)
                self.page_changed(t)

    def page_changed(self, t, i=None):
        if t is not self.tab() or not t.view.pages:
            return
        self.pageb.setText(str(t.view.cur + 1))
        self.pagen.setText(f"/ {len(t.view.pages)}   ")
        self.flowb.setIcon(theme.icon("flow_" + t.view.flow, theme.px(17)))
        if self.turnb[0].isHidden() == t.view.paged:
            for b in self.turnb:
                b.setVisible(t.view.paged)
            QTimer.singleShot(0, self.place)
        self.zoomb.setText(f"{round(t.view.zoom * 72 / 96 * 100)}%")
        if self.zoomw.sizeHint().width() > self.zoomw.width():
            QTimer.singleShot(0, self.place)
        if i is not None:
            self.side.mark(i)

    def jump(self):
        p = D.parse_pages(self.pageb.text(), len(self.tab().view.pages))
        if p:
            self.tab().view.goto(p[0])
        self.tab().view.setFocus()
        self.page_changed(self.tab())

    def zoom(self, k):
        if self.tab():
            self.tab().view.set_zoom(self.tab().view.zoom * k)

    # ---- how pages are shown -------------------------------------------------
    def set_flow(self, flow):
        self.settings.setValue("flow", flow)
        for t in self.all_tabs():
            t.view.set_flow(flow)
        self.tab() and self.page_changed(self.tab())
        if self.ribbon:
            self.ribbon.sync()

    def paper(self):
        """Reading mode remembers a colour of its own. One colour for all windows, or the bars of some would not match."""
        p = self.settings.value("paper", "white")
        p = self.settings.value("rpaper", p) if self.reads() else p
        return p if p in [x[0] for x in PAPERS] else "white"

    def reads(self):
        return self.reading or any(m.reading for m in self.hub.windows)

    def set_paper(self, paper):
        self.settings.setValue("rpaper" if self.reads() else "paper", paper)
        self.wear()

    def wear(self):
        """Page colour, and the bars, messages and scroll bars to match it."""
        paper = self.paper()
        for t in (t for m in self.hub.windows for t in m.docs):
            t.view.set_paper(paper)
        old = dict(theme.C)
        load_look(self.settings, paper)
        if old != theme.C:
            swap = {v: theme.C[k] for k, v in reversed(old.items()) if v != theme.C[k]}
            QApplication.instance().setStyleSheet(theme.qss())
            for w in (w for m in self.hub.windows for w in m.findChildren(QWidget)):
                ic, css = getattr(w, "ic", None), w.styleSheet()
                if ic:
                    w.ic = ic = (ic[0], ic[1], swap.get(ic[2], ic[2]))
                    w.setIcon(theme.icon(*ic))
                if "#" in css:
                    new = re.sub("#[0-9A-Fa-f]{6}", lambda m: swap.get(m[0], m[0]), css)
                    new != css and w.setStyleSheet(new)
            for m in self.hub.windows:
                t = m.tab()
                theme.dark_caption(m)
                t and m.page_changed(t)
                m.set_tool(t.view.tool if t else "select")
                QTimer.singleShot(0, m.place)
        for m in self.hub.windows:
            m.sync_read()

    def sync_read(self):
        """Buttons of the reading bar follow what is on."""
        t = self.tab()
        for d, k in zip(self.rdots, PAPERS):
            d.on = k[0] == self.paper()
            d.update()
        on = bool(t and t.view.auto.isActive())
        self.playb.setIcon(theme.icon("pause" if on else "play", theme.px(16)))
        self.playb.setToolTip(T("Stop scrolling (P)", "وقّف السكرول ‏(P)") if on else T("Scroll by itself (P)", "سكرول تلقائي ‏(P)"))
        self.speedl.setText(self.every(self.speed))
        self.rulerb.setChecked(bool(t and t.view.ruler))

    def auto_scroll(self, on=None, faster=0):
        t = self.tab()
        if not t or not self.reading:
            return
        self.speed = SECS[max(0, min(len(SECS) - 1, SECS.index(self.speed) + faster))]
        self.settings.setValue("rsec", self.speed)
        t.view.auto_sec = self.speed
        if not faster:
            t.view.play(not t.view.auto.isActive() if on is None else on)
        self.sync_read()

    def every(self, s):
        if theme.LANG != "ar":
            return f"Line / {s} s"
        return "سطر كل ثانية" if s == 1 else "سطر كل ثانيتين" if s == 2 else f"سطر كل {s} " + ("ثواني" if s <= 10 else "ثانية")

    def speed_menu(self):
        m = QMenu(self)
        for s in SECS:
            def pick(s=s):
                self.speed = s
                self.auto_scroll(True)
            a = m.addAction(self.every(s), pick)
            a.setCheckable(True)
            a.setChecked(s == self.speed)
        p = self.speedl.mapToGlobal(QPoint(0, 0))
        m.exec(QPoint(p.x(), p.y() - m.sizeHint().height() - 6))
        self.awake.start(2000)

    def ruler(self):
        t = self.tab()
        if t and self.reading:
            t.view.ruler = not t.view.ruler
            t.view.ruler_y = t.view.viewport().height() * .4 if t.view.ruler else None
            t.view.viewport().update()
            self.sync_read()

    def next_paper(self):
        names = [p[0] for p in PAPERS]
        k = (names.index(self.paper()) + 1) % len(names)
        self.set_paper(names[k])
        self.toast(T(f"Page colour: {PAPERS[k][1]}. Only on screen: saving and printing stay as they are.",
                     f"لون الصفحة: {PAPERS[k][2]}. على الشاشة بس، والحفظ والطباعة زي ما هما."))

    def flow_menu(self):
        t = self.tab()
        if not t:
            return
        m = QMenu(self)
        for k in FLOWS:
            a = m.addAction(theme.icon("flow_" + k), T(*self.RIB_FLOW[k]), self.actions_[k].trigger)
            a.setCheckable(True)
            a.setChecked(t.view.flow == k)
        m.addSeparator()
        for k, en, ar in PAPERS:
            a = m.addAction(T("Page colour: ", "لون الصفحة: ") + T(en, ar), lambda k=k: self.set_paper(k))
            a.setCheckable(True)
            a.setChecked(t.view.paper == k)
        m.addSeparator()
        m.addAction(theme.icon("read"), T("Leave reading mode", "اخرج من وضع القراءة") if self.reading else self.actions_["read"].text(), self.read)
        h = m.sizeHint().height()
        p = self.flowb.mapToGlobal(QPoint(0, 0))
        m.exec(QPoint(p.x(), p.y() - h - 6))

    RIB_FLOW = dict(scroll=("Continuous", "الصفحات ورا بعض"), single=("One page at a time", "صفحة صفحة"), two=("Two pages side by side", "صفحتين جنب بعض"),
                    scroll2=("Two pages, continuous", "صفحتين جنب بعض، ورا بعض"))

    def read(self, on=None):
        """Only the page, on the whole screen."""
        on = not self.reading if on is None else on
        t = self.tab()
        if on == self.reading or on and not (t and t.ready):
            return
        if on:
            t.view.editor and t.view.editor.finish()
            self.set_tool("select")
            self.before = (self.windowState(), self.side.isVisible(), {x: (x.view.fitmode, x.view.zoom) for x in self.all_tabs()})
        self.reading = on
        for x in self.all_tabs():
            x.view.play(False)
            x.view.ruler, x.view.ruler_y = False, None
        self.wear()
        self.topw.setVisible(not on)
        if self.ribbon:
            self.ribbon.setVisible(not on)
        state, side, zooms = self.before
        self.side.setVisible(side and not on)
        self.sideb.setChecked(side and not on)
        if on:
            self.showFullScreen()
            t.view.fit("page" if t.view.paged else "auto")
            self.toast(T("Reading mode. Move the mouse for colours and scrolling, Esc to leave.", "وضع القراءة. حرّك الماوس تظهر الألوان والسكرول، وEsc للخروج."))
            self.sync_read()
            self.awake.start(3500)
        else:
            self.awake.stop()
            self.setWindowState(state & ~Qt.WindowFullScreen)
            self.show()
            for x, (mode, z) in zooms.items():
                if x in self.all_tabs():
                    x.view.fit(mode) if mode else x.view.set_zoom(z)
            self.before = None
        self.place()
        t and t.view.setFocus()

    told_rub = False

    def set_tool(self, k):
        if self.reading and k not in ("select", "hand"):
            self.read(False)
        t = self.tab()
        if t:
            t.view.set_tool(k)
        for n, b in self.dockb.items():
            b.setChecked(k == n or (n == "rect" and k in SHAPES) or (n == "hl" and k in MARKS) or (n == "rub" and k in RUBS))
            name = k if b.isChecked() else n
            b.setIcon(theme.icon(self.actions_[name].icon_name, theme.px(20), theme.C["on"] if b.isChecked() else None))
        if self.ribbon:
            self.ribbon.follow(k)
        self.caps.rebuild()

    def toggle_side(self):
        on = not self.side.isVisible() and self.tab() is not None
        self.side.fit()
        self.side.setVisible(on)
        self.sideb.setChecked(on)
        if on:
            self.side.refresh(self.tab(), True)
            self.side.mark(self.tab().view.cur)
        QTimer.singleShot(0, self.place)
        self.pool.pump()

    # ---- background work --------------------------------------------------
    def _view_job(self, stage):
        t = self.tab()
        return t.view.next_job(stage) if t else None

    def oneshot(self, msg, cb):
        self.shots.append((msg, cb))
        self.pool.pump()

    def recover(self):
        """The editing process died: reopen every file from its last good snapshot."""
        for t in self.all_tabs():
            good = sorted((os.path.join(t.dir, f) for f in os.listdir(t.dir) if f.endswith(".pdf")),
                          key=os.path.getmtime) if os.path.isdir(t.dir) else []
            src = good[-1] if good and t.dirty else None
            t.dir = os.path.join(self.session, f"d{t.did}r{uuid.uuid4().hex[:4]}")
            t.ready = False
            t.view.pages, t.view.where, t.view.sel_text, t.view.sel_annot = [], {}, None, None
            t.view.cache.clear()
            t.open(recovered=src)
        self.toast(T("Something went wrong and was repaired. Your last changes are still here.", "حصلت مشكلة واتصلّحت، وتعديلاتك موجودة."))

    def job(self, name, args, title, done, stop=False):
        """stop: long work, with a button to give it up."""
        off = []

        def end():
            off.append(1)
            if w.jobs:
                w.proc.terminate()
        act = (T("Stop", "وقّف"), end) if stop else None
        self.toast(title, act, (0, 0))
        self.busy += 1

        def cb(r, err):
            self.busy -= 1
            self.toast_.hide()
            if off:
                return self.toast(T("Stopped. Nothing was changed.", "وقف، ومفيش حاجة اتغيّرت."))
            self.explain(err) if err else done(r)
        w = self.jobs.run(name, args, cb, lambda i, n: off or self.toast(f"{title} {i} / {n}", act, (i, n)))

    def saved_card(self, path, shot=None, note="", many=0):
        """Every new file ends here: what it is called, where it went, and buttons to open it or its folder."""
        self.settings.setValue("lastout", path)
        path = os.path.normpath(path)
        folder = path if os.path.isdir(path) else os.path.dirname(path)
        if not passing(path):
            self.settings.setValue("outdir", folder)
        name = T(f"{many} files", f"عدد الملفات: {many}") if many else os.path.basename(path)
        go = [(T("Open folder", "افتح الفولدر"), lambda: self.reveal(path))]
        if not many:
            go.append((T("Open file", "افتح الملف"), lambda: self.open_files([path]) if path.lower().endswith(".pdf") else os.startfile(path)))
        self.card.show_(T("Saved", "اتحفظ"), name + "\n" + T("In: ", "في: ") + folder + ("\n" + note if note else ""), shot, go, 60)

    def last_out(self):
        p = self.settings.value("lastout", "")
        if p and os.path.exists(p):
            self.reveal(p)
        else:
            self.toast(T("No saved file to show yet, or it was moved.", "مفيش ملف اتحفظ لسه، أو اتنقل من مكانه."))

    def reveal(self, path):
        subprocess.Popen(f'explorer /select,"{os.path.normpath(path)}"' if os.path.isfile(path) else f'explorer "{os.path.normpath(path)}"')

    # ---- settings ----------------------------------------------------------
    def save_styles(self):
        self.settings.setValue("styles", json.dumps(self.styles))

    def recent(self):
        try:
            return [p for p in json.loads(self.settings.value("recent", "[]")) if isinstance(p, str)]
        except ValueError:
            return []

    def add_recent(self, p):
        r = [p] + [q for q in self.recent() if os.path.normcase(q) != os.path.normcase(p)]
        self.settings.setValue("recent", json.dumps(r[:20]))

    # ---- commands -----------------------------------------------------------
    def open_dialog(self):
        fs, _ = QFileDialog.getOpenFileNames(self, T("Open", "افتح"), os.path.dirname(self.tab().path) if self.tab() else "", OPENABLE)
        self.open_files(fs)

    def pick_image(self):
        f, _ = QFileDialog.getOpenFileName(self, T("Choose a picture", "اختار صورة"), "", "Images (*.png *.jpg *.jpeg *.bmp *.webp *.tif *.tiff)")
        if f and self.tab():
            self.set_tool("image")
            self.tab().pending_image = f

    def sign(self):
        d = D.SignDialog(self, os.path.join(data_dir(), "signature.png"))
        if d.exec() and d.path:
            self.set_tool("image")
            self.tab().pending_image = d.path

    def paste(self):
        t = self.tab()
        im = QApplication.clipboard().image()
        if not t or not t.ready or im.isNull():
            return
        p = os.path.join(self.session, f"paste{uuid.uuid4().hex[:6]}.png")
        im.save(p)
        v = t.view
        i, pt = v.at(v.viewport().mapFromGlobal(self.cursor().pos()))
        if i is None:
            i = v.cur
            pt = (v.pages[i].w / 2, v.pages[i].h / 2)
        pg = v.pages[i]
        dpi = max(96, im.dotsPerMeterX() * .0254)
        w, h = im.width() / dpi * 72, im.height() / dpi * 72
        k = min(1, pg.w * .7 / w, pg.h * .7 / h)
        x, y = max(0, min(pt[0] - w * k / 2, pg.w - w * k)), max(0, min(pt[1] - h * k / 2, pg.h - h * k))
        self.set_tool("select")
        t.op("add_image", lambda r: v.select_annot((pg.uid, r["xref"])), uid=pg.uid, rect=(x, y, x + w * k, y + h * k), path=p)

    def delete_pages(self, rows=None):
        t = self.tab()
        if t and t.ready:
            t.op("delete_pages", lambda r: self.toast(T("Deleted", "اتمسحت"), (T("Undo", "تراجع"), t.undo)), uids=t.uids(rows))

    def put_pages(self, src, uids, t, at, move=False):
        """Pages dropped at a place: in their own file they move, into another file a copy goes (or, with Shift, they do)."""
        if not src.ready or not t.ready:
            return
        if src is t:
            return t.op("move_pages", lambda r: t.main.landed(t, uids), uids=uids, before=at)
        if move and len(uids) >= len(src.view.pages):
            return self.explain("last page")
        for x in (src, t):
            x.view.editor and x.view.editor.finish()

        def done(r):
            m, n = t.main, len(uids)
            if t is m.tab():
                m.landed(t, r["new"])
            if move:
                src.op("delete_pages", uids=uids)
            what = T("Page", "الصفحة") if n == 1 else T(f"{n} pages", f"{n} صفحات")
            self.toast((T(f"{what} moved to ", f"{what} اتنقلت لـ ") if move else T(f"{what} copied to ", f"{what} اتنسخت في ")) + t.name,
                       None if move else (T("Undo", "تراجع"), t.undo))
        t.op("take_pages", done, source=src.did, uids=uids, at=at)

    def landed(self, t, uids):
        """Show pages that just arrived: picked in the side list, on screen in both."""
        rows = [i for i in (t.view.index(u) for u in uids) if i is not None]
        if t is self.tab() and rows:
            t.view.goto(rows[0])
            if self.side.isVisible():
                self.side.list.pick(rows, True)

    def move_to(self, rows):
        t = self.tab()
        d = D.NumberDialog(self, T("Move to page number", "انقلها لرقم صفحة"), T("Move", "انقل"), rows[0] + 1, len(t.view.pages) - len(rows) + 1)
        if d.exec():
            k, rest = d.n.value() - 1, [i for i in range(len(t.view.pages)) if i not in rows]
            self.put_pages(t, t.uids(rows), t, rest[k] if k < len(rest) else len(t.view.pages))

    def resizeEvent(self, e):
        super().resizeEvent(e)
        hasattr(self, "side") and self.side.fit()

    def insert_files(self):
        t = self.tab()
        fs, _ = QFileDialog.getOpenFileNames(self, T("Insert after this page", "ضيف بعد الصفحة دي"), "", OPENABLE)
        if fs and t:
            at = (self.side.chosen() or [t.view.cur])[-1] + 1
            t.op("insert_files", lambda r: t.view.goto(at), paths=fs, at=at)

    def extract(self, each=False):
        t = self.tab()
        rows = list(range(len(t.view.pages))) if each else (self.side.chosen() or [t.view.cur])
        f, _ = QFileDialog.getSaveFileName(self, "", t.out((T("_pages", "_صفحات") if len(rows) > 1 else f"_{rows[0] + 1}") + ".pdf"), D.DLG_PDF)
        if f:
            t.snapshot(lambda s: self.job("extract", {"file": s["file"], "dst": f, "pages": rows, "each": each}, T("Extracting", "بيستخرج"),
                                          lambda r: self.saved_card(r["dst"], many=len(rows) if each else 0)))

    def merge(self, files=None):
        t = None if files else self.tab()
        d = D.MergeDialog(self, files or ([t.path] if t and t.ready and not t.save_as else []))
        if d.exec():
            fs = d.files()
            f, _ = QFileDialog.getSaveFileName(self, "", os.path.join(shell.place(self, fs[:1]) or os.path.dirname(fs[0]), T("Merged", "مدموج") + ".pdf"), D.DLG_PDF)
            if f:
                self.job("merge", {"paths": fs, "dst": f}, T("Merging", "بيدمج"), lambda r: (self.open_files([r["dst"]]), self.saved_card(r["dst"])))

    def stamp(self):
        t = self.tab()
        d = D.StampDialog(self, t, self.side.chosen())
        if d.exec() and d.pages.value() and d.args()["text"].strip():
            t.op("overlay_text", uids=t.uids(d.pages.value()), **d.args())

    def to_images(self):
        t = self.tab()
        try:
            st = json.loads(self.settings.value("images", "{}"))
        except ValueError:
            st = {}
        d = D.ImageDialog(self, t, self.side.chosen(), st)
        if not d.exec():
            return
        self.settings.setValue("images", json.dumps({"dpi": d.dpi.value() or 300, "fmt": d.fmt.value()}))
        pages, fmt, name = d.pages.value(), d.fmt.value(), os.path.basename(t.stem())
        many = len(pages) > 1
        if many:
            folder = QFileDialog.getExistingDirectory(self, T("Where to save the pictures", "الصور تتحفظ فين"), os.path.dirname(t.out("")))
        else:                                            # one picture: the normal "save as" window, so it can be named
            first = t.out((f"_{pages[0] + 1}" if len(t.view.pages) > 1 else "") + "." + fmt)
            f, _ = QFileDialog.getSaveFileName(self, T("Export as picture", "تصدير كصورة"), first, f"{fmt.upper()} (*.{fmt})")
            folder, name = os.path.split(f)
            name = name[:-len(fmt) - 1] if name.lower().endswith("." + fmt) else name
        if not folder:
            return
        a = {"pages": pages, "dpi": d.value(), "fmt": fmt, "gray": d.gray.isChecked(), "folder": folder, "name": name, "number": many}

        shot = t.view.cache[t.view.pages[pages[0]].uid].base

        def done(r):
            note = T(f"This sheet is very big, so it was made at {r['lowered']} DPI.", f"الورقة كبيرة جدًا، فطلعت {r['lowered']} DPI.") if r["lowered"] else ""
            self.saved_card(r["dst"], shot, note, len(r["files"]) if many else 0)
        t.snapshot(lambda s: self.job("export_images", dict(a, file=s["file"]), T("Exporting", "بيصدّر"), done))

    def to_text(self):
        t = self.tab()
        f, _ = QFileDialog.getSaveFileName(self, "", t.out(".txt"), "Text (*.txt)")
        if f:
            t.snapshot(lambda s: self.job("to_text", {"file": s["file"], "dst": f}, T("Converting", "بيحوّل"), lambda r: self.saved_card(f)))

    def read_words(self):
        """The whole file at once: afterwards it can be searched and copied like any other."""
        from . import ocr
        t = self.tab()
        if t.info.get("locked"):
            return self.explain("locked")
        try:
            have = ocr.languages()
        except (OSError, subprocess.SubprocessError):
            have = []
        d = D.ReadDialog(self, have, len(t.view.pages))
        if not d.exec() or not have:
            return

        def done(r):
            if not r["pages"]:
                return self.toast(T("No words to add. The pages already have text, or there is nothing to read.", "مفيش كلام يتضاف. الصفحات فيها كلام أصلاً، أو مفيش فيها حاجة تتقري."))
            if t not in self.all_tabs():
                return
            n = len(r["pages"])
            t.op("add_words", pages={order[int(i)]: b for i, b in r["pages"].items()},
                 _done=lambda _: self.toast(T(f"{r['words']} words read in {n} " + ("page" if n == 1 else "pages") + ". You can search and copy now.",
                                              f"اتقرا {r['words']} كلمة في {n} " + ("صفحات" if 3 <= n <= 10 else "صفحة") + ". دلوقتي تقدر تدوّر وتنسخ."),
                                            (T("Find", "دوّر"), self.find.open_)))
        order = []

        def go(s):
            order[:] = s["order"]
            self.job("read_words", {"file": s["file"], "all": d.which.currentData(), "langs": ocr.choose(have, d.lang.currentData() if d.lang else "both")},
                     T("Reading the words", "بيقرا الكلام"), done, stop=True)
        t.snapshot(go)

    def ask_quality(self):
        d = D.Dialog(self, T("Make file smaller", "تصغير حجم الملف"), T("Continue", "كمّل"),
                     T("Saves a new copy. The original stays as it is.", "بيحفظ نسخة جديدة، والأصل بيفضل زي ما هو."))
        q = d.combo(T("Picture quality", "جودة الصور"), [(T("High (220 DPI)", "عالية (220 DPI)"), "high"), (T("Medium (150 DPI)", "متوسطة (150 DPI)"), "medium"),
                                                        (T("Small (100 DPI)", "أصغر حجم (100 DPI)"), "low")], "medium")
        return d, q

    def compress(self):
        t = self.tab()
        d, q = self.ask_quality()
        if not d.exec():
            return
        f, _ = QFileDialog.getSaveFileName(self, "", t.out(T("_small", "_مضغوط") + ".pdf"), D.DLG_PDF)
        if f:
            if os.path.normcase(os.path.abspath(f)) == os.path.normcase(t.path):
                return self.toast(T("Pick another name so the original is kept.", "اختار اسم تاني عشان الأصل يفضل موجود."))

            def done(r):
                mb = lambda n: f"{n / 1e6:.1f} MB" if n > 1e6 else f"{n / 1e3:.0f} KB"
                self.saved_card(f, note=T(f"Was {mb(r['before'])}, now {mb(r['after'])}", f"كان {mb(r['before'])} وبقى {mb(r['after'])}"))
            t.snapshot(lambda s: self.job("compress", {"file": s["file"], "dst": f, "level": q.currentData(), "before": os.path.getsize(t.path)},
                                          T("Making it smaller", "بيصغّر الملف"), done))

    def compare(self):
        t = self.tab()
        f, _ = QFileDialog.getOpenFileName(self, T("Choose the older version", "اختار النسخة القديمة"), os.path.dirname(t.path), D.DLG_PDF)
        if not f:
            return
        out = os.path.join(self.session, T("Comparison", "مقارنة") + f"_{uuid.uuid4().hex[:4]}.pdf")

        def done(r):
            self.open_files([r["dst"]])
            self.tab().save_as = True
            c = r["changed"]
            self.toast(T("No differences found", "مفيش فرق بين النسختين") if not c else
                       T(f"Red was removed, blue was added. Changed pages: {', '.join(map(str, c[:12]))}",
                         f"الأحمر اتشال والأزرق اتضاف. الصفحات اللي اتغيّرت: {'، '.join(map(str, c[:12]))}"))
        t.snapshot(lambda s: self.job("compare", {"old": f, "file": s["file"], "dst": out}, T("Comparing", "بيقارن"), done))

    def protect(self):
        t = self.tab()
        d = D.PasswordDialog(self, T("Add a password", "كلمة سر للملف"), T("Protect", "احمي الملف"),
                             T("Nobody can open the file without it, including you. Keep it somewhere safe.",
                               "محدش هيفتح الملف من غيرها، ولا حتى انت. احتفظ بيها في مكان آمن."), True)
        if d.exec():
            f, _ = QFileDialog.getSaveFileName(self, "", t.out(T("_protected", "_محمي") + ".pdf"), D.DLG_PDF)
            if f:
                t.save(f, enc=(d.a.text(), d.a.text(), -4))

    def unprotect(self):
        t = self.tab()
        if t.info.get("locked"):
            return self.explain("locked")
        f, _ = QFileDialog.getSaveFileName(self, "", t.out(T("_open", "_مفتوح") + ".pdf"), D.DLG_PDF)
        if f:
            t.save(f, enc=None)

    def print_(self):
        t = self.tab()
        if not t or not t.ready:
            return
        if not t.info.get("can_print", True):
            return self.toast(T("The author does not allow printing this file.", "صاحب الملف مانع الطباعة."))
        d = D.PrintDialog(self, t, self.side.chosen())
        ok = d.exec()
        w = d.w
        if not ok:
            if not w.jobs:
                w.stop()
            return
        a = d.args()

        def go(s):
            f = os.path.join(TEMP, f"print-{uuid.uuid4().hex}.pdf")
            shutil.copyfile(s["file"], f)
            title = T("Printing", "بيطبع")
            stop = (T("Stop", "وقّف"), lambda: open(f + ".cancel", "w").close())
            self.toast(title, stop, (0, 0))

            def done(r, err):
                w.stop()
                if err:
                    self.toast(T("Printing failed: ", "الطباعة ما تمتش: ") + {"cannot open printer": T("the printer is not available", "الطابعة مش متاحة")}.get(err, err))
                elif r.get("cancelled"):
                    self.toast(T("Printing stopped", "الطباعة وقفت"))
                else:
                    self.toast(T("Sent to the printer", "اتبعت للطابعة"))
            self.prints.run("print", dict(a, file=f, title=t.name, cleanup=True), done, lambda i, n: self.toast(f"{title} {i} / {n}", stop, (i, n)), worker=w)
        t.snapshot(go)

    # ---- window -------------------------------------------------------------
    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e):
        self.open_files([u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()])

    def showEvent(self, e):
        super().showEvent(e)
        theme.dark_caption(self)
        QTimer.singleShot(0, self.place)

    def closeEvent(self, e):
        if self.gone:
            return e.accept()
        self.read(False)
        if any([t.ready and (t.settle() or t.saving) for t in self.all_tabs()]) and self.closing < 200:
            self.closing += 1
            e.ignore()
            QTimer.singleShot(50, self.close)
            return
        self.closing = 0
        if self.busy and not self.leaving:
            q = QMessageBox(QMessageBox.Question, APP, T("A file is still being made. Closing now loses it.", "فيه ملف لسه بيتعمل. لو قفلت دلوقتي مش هيكمل."), parent=self)
            q.addButton(T("Wait for it", "استنى لما يخلص"), QMessageBox.RejectRole)
            stop = q.addButton(T("Close anyway", "اقفل برضو"), QMessageBox.AcceptRole)
            q.exec()
            if q.clickedButton() is not stop:
                self.hub.update = None
                e.ignore()
                return
            self.leaving = True
        for i, t in enumerate(self.all_tabs()):
            if t.ready and (t.dirty or t.flying):
                e.ignore()
                self.close_tab(i, then=lambda: QTimer.singleShot(0, self.close))
                return
        self.settings.setValue("geometry", self.saveGeometry())
        while self.all_tabs():
            self.drop_tab(self.all_tabs()[0])
        if len(self.hub.windows) > 1:
            self.retire()
            if self.hub.update:                          # closing for an update: the other windows too, one after the other
                QTimer.singleShot(0, self.hub.last.close)
        tour.close(self)                                 # left open it would keep the whole program running
        e.accept()

    def shutdown(self):
        self.settings.sync()
        self.engine.w.stop()
        for w in self.pool.workers + self.jobs.idle:
            w.stop()
        for w in [self.engine.w] + self.pool.workers:
            w.proc.join(1.0)
            if w.proc.is_alive():
                w.proc.terminate()
                w.proc.join(1.0)
        shutil.rmtree(self.session, ignore_errors=True)


def clean_old():
    """Remove leftovers of sessions that are no longer running."""
    import ctypes
    k = ctypes.windll.kernel32
    try:
        for d in os.listdir(TEMP):
            pid = d.split("-")[0]
            if pid.isdigit() and int(pid) != os.getpid():
                h = k.OpenProcess(0x1000, False, int(pid))
                code = ctypes.c_ulong()
                alive = bool(h) and k.GetExitCodeProcess(h, ctypes.byref(code)) and code.value == 259
                if h:
                    k.CloseHandle(h)
                if not alive:
                    shutil.rmtree(os.path.join(TEMP, d), ignore_errors=True)
    except OSError:
        pass


def listen(bridge):
    """Other launches send their files here instead of starting again."""
    from multiprocessing.connection import Listener

    from .boot import PIPE
    try:
        srv = Listener(PIPE, "AF_PIPE")
    except OSError:
        return
    while True:
        try:
            c = srv.accept()
            files = json.loads(c.recv_bytes(1 << 20))
            c.close()
            if isinstance(files, dict):
                bridge.do.emit(str(files.get("do")), [f for f in files.get("files", []) if isinstance(f, str)])
            else:
                bridge.files.emit([f for f in files if isinstance(f, str)])
        except (OSError, EOFError, ValueError):
            time.sleep(.05)
        except RuntimeError:
            return


def load_look(s, paper=None):
    theme.LANG = "en" if s.value("lang", "ar") == "en" else "ar"
    try:
        theme.apply(s.value("theme", "dark"), int(s.value("accent", 0)), float(s.value("size", 1.0)), paper or s.value("paper", "white"))
    except (TypeError, ValueError):
        theme.apply()


def make_app():
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(NAME)
    except Exception:
        pass
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName(APP)
    app.setStyle("Fusion")
    old = os.path.join(os.path.dirname(data_dir()), "SonicPDF")        # its name up to version 1.2: bring settings and signature along
    os.makedirs(data_dir(), exist_ok=True)
    for f in ("settings.ini", "signature.png"):
        if os.path.exists(os.path.join(old, f)) and not os.path.exists(os.path.join(data_dir(), f)):
            try:
                shutil.copyfile(os.path.join(old, f), os.path.join(data_dir(), f))
            except OSError:
                pass
    s = QSettings(os.path.join(data_dir(), "settings.ini"), QSettings.IniFormat)
    pick = os.path.join(data_dir(), "setup_lang")          # language chosen in the installer
    try:
        with open(pick, encoding="ascii", errors="ignore") as fh:
            v = fh.read(8).strip()
        os.remove(pick)
        if v in ("ar", "en"):
            s.setValue("lang", v)
    except OSError:
        pass
    load_look(s)
    app.setFont(theme.font(14))
    app.setStyleSheet(theme.qss())
    app.setLayoutDirection(Qt.RightToLeft if theme.LANG == "ar" else Qt.LeftToRight)
    return app, s


def run(ctx, warm, files, t0, do=None):
    os.makedirs(TEMP, exist_ok=True)
    app, s = make_app()
    what = None if os.environ.get("SONIC_BENCH") else tour.due(s)
    if do:                                               # came for one quick job: the next start shows it
        what = None
    w = Main(ctx, warm, s)
    w.t0, hub = t0, w.hub
    b = Bridge()

    def incoming(fs):
        w.hub.last.front()
        w.hub.last.open_files(fs)
    b.files.connect(incoming)
    b.do.connect(lambda verb, fs: shell.do(w.hub.last, verb, fs))
    threading.Thread(target=listen, args=(b,), daemon=True).start()
    w.show()
    w.open_files(files)
    w.came_back(bool(what))
    if what:
        QTimer.singleShot(900, lambda: w.gone or w.welcome(what))
    if do:
        QTimer.singleShot(0, lambda: shell.do(w, do["do"], do["files"]))
    day = QTimer()
    day.timeout.connect(lambda: hub.last.look_for_update())
    if not os.environ.get("SONIC_BENCH"):
        day.start(3 * 3600 * 1000)
        QTimer.singleShot(int(os.environ.get("WARAQA_LOOK", 2500)), lambda: hub.last.look_for_update(True))
    if files:
        QTimer.singleShot(0, w.credit)
    bench = os.environ.get("SONIC_BENCH")          # writes start-up timings, used by the tests
    if bench:
        log = {"window": round(time.perf_counter() - t0, 3)}

        def seen():
            v = w.tab().view if w.tab() else None
            if v and v.pages and v.cache[v.pages[0].uid].base is not None:
                log["page"] = round(time.perf_counter() - t0, 3)
                with open(bench, "w") as fh:
                    json.dump(log, fh)
                w.close()
            else:
                QTimer.singleShot(5, seen)
        seen()
    QTimer.singleShot(1500, lambda: len(w.pool.workers) < 2 and w.pool.add())
    QTimer.singleShot(3000, lambda: threading.Thread(target=clean_old, daemon=True).start())
    code = app.exec()
    w.shutdown()
    if hub.update:
        from .update import launch
        s.setValue("reopen", hub.update[1])
        s.sync()
        try:
            launch(hub.update[0])
        except OSError:                                    # the installer could not start (blocked?): back to where we were
            subprocess.Popen([sys.executable])
    return code
