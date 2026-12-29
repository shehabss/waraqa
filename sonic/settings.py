"""One window for every preference, the shortcut list and the credits."""
from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QButtonGroup, QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QPushButton,
                               QScrollArea, QStackedWidget, QToolButton, QVBoxLayout, QWidget)

from . import AUTHOR, NAME, NAME_AR, RELEASED, VERSION, shell, theme, tour
from .theme import T, px


class Swatch(QToolButton):
    """Theme preview (wide) or accent colour (round)."""

    def __init__(self, on, fn, colors=None, accent=None, name=""):
        super().__init__()
        self.on, self.colors, self.accent = on, colors, accent
        self.setFixedSize(*(px(86), px(56)) if colors else (px(34), px(34)))
        self.setCursor(Qt.PointingHandCursor)
        self.setToolTip(name)
        self.setAccessibleName(name)
        self.clicked.connect(lambda *_: fn())

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        w, h = self.width(), self.height()
        ring = QPen(QColor(theme.C["accent"] if self.on else theme.C["line"]), 2.4 if self.on else 1)
        if self.colors:
            c = self.colors
            p.setPen(ring)
            p.setBrush(QColor(c["canvas"]))
            p.drawRoundedRect(2, 2, w - 4, h - 4, px(9), px(9))
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(c["raised"]))
            p.drawRoundedRect(int(w * .12), int(h * .17), int(w * .76), int(h * .14), 3, 3)
            p.setBrush(Qt.white)
            p.drawRect(int(w * .36), int(h * .4), int(w * .28), int(h * .46))
            p.setBrush(QColor(self.accent))
            p.drawRoundedRect(int(w * .3), int(h * .7), int(w * .4), int(h * .13), 3, 3)
        else:
            if self.on:
                p.setPen(ring)
                p.drawEllipse(2, 2, w - 4, h - 4)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(self.accent))
            m = w // 5
            p.drawEllipse(m, m, w - 2 * m, h - 2 * m)
        if self.hasFocus():
            p.setBrush(Qt.NoBrush)
            p.setPen(QPen(QColor(theme.C["text"]), 1, Qt.DotLine))
            p.drawRect(0, 0, w - 1, h - 1)


class Settings(QDialog):
    AGAIN = 7            # the look changed: main window redraws, then this opens again on the same page

    def __init__(self, main, page=0):
        super().__init__(main)
        self.main, self.s = main, main.settings
        self.setWindowTitle(T("Settings", "الإعدادات"))
        self.setFixedSize(px(700), px(520))
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        self.nav = QListWidget(objectName="nav")
        self.nav.setFixedWidth(px(180))
        self.nav.setIconSize(QSize(px(17), px(17)))
        for ic, t in (("gear", T("General", "عام")), ("sun", T("Look", "الشكل")), ("list", T("Shortcuts", "الاختصارات")), ("info", T("About", "عن البرنامج"))):
            QListWidgetItem(theme.icon(ic, px(17)), t, self.nav)
        h.addWidget(self.nav)
        self.stack = QStackedWidget()
        h.addWidget(self.stack, 1)
        for f in (self.general, self.look, self.keys, self.about):
            w = QWidget()
            v = QVBoxLayout(w)
            v.setContentsMargins(px(26), px(22), px(26), px(20))
            v.setSpacing(px(8))
            f(v)
            self.stack.addWidget(w)
        self.nav.currentRowChanged.connect(self.stack.setCurrentIndex)
        self.nav.setCurrentRow(page)
        theme.dark_caption(self)

    def page(self):
        return self.nav.currentRow()

    def put(self, key, val, redraw=True):
        self.s.setValue(key, val)
        if key in ("lang", "rightclick"):
            shell.sync(self.s)
        if redraw:
            self.done(self.AGAIN)

    def head(self, v, text):
        l = QLabel(text)
        l.setStyleSheet("font-weight:600;")
        v.addWidget(l)

    def choice(self, v, title, key, default, items, redraw=False):
        """A row of buttons instead of a drop-down: every option is visible."""
        self.head(v, title)
        r = QHBoxLayout()
        r.setSpacing(px(6))
        g = QButtonGroup(self)
        cur = str(self.s.value(key, default))
        for val, name, *tip in items:
            b = QPushButton(name)
            b.setToolTip(tip[0] if tip else "")
            b.setCheckable(True)
            b.setAutoDefault(False)
            on = str(val) == cur
            b.setChecked(on)
            g.addButton(b)
            b.setStyleSheet(f"QPushButton{{padding:{px(6)}px {px(13)}px;}}"
                            f"QPushButton:checked{{background:{theme.C['soft']};border-color:{theme.C['accent']};}}")
            b.clicked.connect(lambda *_, val=val: self.put(key, val, redraw))
            r.addWidget(b)
        r.addStretch()
        v.addLayout(r)
        v.addSpacing(px(10))

    def general(self, v):
        self.choice(v, T("Language", "اللغة"), "lang", "ar", [("ar", "العربية"), ("en", "English")], True)
        self.choice(v, T("Mouse wheel", "عجلة الماوس"), "wheel", "0", [("0", T("Scrolls", "سكرول")), ("1", T("Zooms, like CAD", "زوم زي الكاد"))])
        self.choice(v, T("Files open at", "الملف يفتح على"), "fit", "auto", [("auto", T("Best size", "أنسب حجم")), ("page", T("Whole page", "الصفحة كاملة")),
                                                                              ("width", T("Full width", "عرض الشاشة"))])
        if shell.there():
            self.choice(v, T("Right click on files", "كليك يمين على الملفات"), "rightclick", "1", [("1", T("Shows Waraqa", "تظهر ورقة")), ("0", T("Off", "مقفول"))])
        if self.main.can_update():
            self.choice(v, T("New versions", "النسخ الجديدة"), "updates", "1", [("1", T("Tell me", "قولّي لما تنزل")), ("0", T("Don't look", "ما تدوّرش"))])
        v.addStretch()

    def look(self, v):
        cur, acc = self.s.value("theme", "dark"), int(self.s.value("accent", 0))
        self.head(v, T("Theme", "الثيم"))
        r = QHBoxLayout()
        for key, en, ar, c in theme.THEMES:
            dark = QColor(c["bar"]).lightness() < 128
            r.addWidget(Swatch(key == cur, lambda key=key: self.put("theme", key), c, theme.ACCENTS[acc][0 if dark else 1], T(en, ar)))
        r.addStretch()
        v.addLayout(r)
        v.addSpacing(px(8))
        self.head(v, T("Colour", "اللون"))
        r = QHBoxLayout()
        names = [T("Cyan", "سماوي"), T("Blue", "أزرق"), T("Violet", "بنفسجي"), T("Green", "أخضر"), T("Orange", "برتقالي"), T("Pink", "وردي")]
        for i, a in enumerate(theme.ACCENTS):
            r.addWidget(Swatch(i == acc, lambda i=i: self.put("accent", i), None, a[0 if theme.is_dark() else 1], names[i]))
        r.addStretch()
        v.addLayout(r)
        v.addSpacing(px(8))
        self.choice(v, T("Icons and bars", "حجم الأيقونات والبار"), "size", 1.0, [(k, T(en, ar)) for k, en, ar in theme.SIZES], True)
        self.choice(v, T("Tools (F10 switches)", "مكان الأدوات (F10 بيبدّل)"), "dock", "bottom", [("top", T("Top, in tabs", "فوق بتابات")), ("bottom", T("Bottom", "تحت")), ("right", T("Right", "يمين")), ("left", T("Left", "شمال")),
                                                                         ("hide", T("Hidden", "مخفي"), T("Comes up when the mouse reaches the bottom", "بيظهر لما تنزل بالماوس لتحت"))], True)
        self.choice(v, T("Motion", "الحركات"), "motion", "1", [("1", T("On", "شغالة")), ("0", T("Off", "مقفولة"))])
        v.addStretch()

    def keys(self, v):
        area = QScrollArea()
        area.setWidgetResizable(True)
        area.setFrameShape(QFrame.NoFrame)
        area.setStyleSheet("QScrollArea,QWidget#in{background:transparent;}")
        w = QWidget(objectName="in")
        g = QGridLayout(w)
        g.setColumnStretch(0, 1)
        g.setVerticalSpacing(px(9))
        rows = [(T("Pan with any tool", "تحريك الصفحة مع أي أداة"), T("Hold Space, or the wheel button", "امسك Space، أو زرار العجلة")),
                (T("Zoom", "زوم"), T("Ctrl + wheel", "العجلة مع Ctrl")), (T("All tools", "كل الأدوات"), "Ctrl+K"), (T("Paste a picture", "لصق صورة"), "Ctrl+V")]
        rows += [(a.text(), a.shortcut().toString()) for a in self.main.order if a.shortcut().toString()]
        for i, (a, b) in enumerate(rows):
            g.addWidget(QLabel(a), i, 0)
            k = QLabel(b)
            k.setProperty("dim", "1")
            g.addWidget(k, i, 1)
        area.setWidget(w)
        v.addWidget(area)

    def check(self):
        self.upd.setEnabled(False)
        self.said.setText(T("Looking…", "بدوّر…"))
        u = self.main.updater()

        if not self.asked:                               # this window's own slots: they go away with it
            self.asked = True
            u.nothing.connect(self._none)
            u.failed.connect(self._bad)
            u.found.connect(self._new)
        u.look()

    def ends(self, text):
        self.upd.setEnabled(True)
        self.said.setText(text)

    def _none(self):
        self.ends(T("You have the newest version.", "عندك آخر نسخة."))

    def _bad(self, _):
        self.ends(T("Could not check. Is the internet on?", "ما قدرتش أشوف. اتأكد إن النت شغال."))

    def _new(self, _):
        self.reject()                                    # the message with the button is in the main window

    def about(self, v):
        v.addStretch(2)
        n = theme.LANG == "ar"
        l = QLabel()
        l.setPixmap(theme.logo(px(92)))
        v.addWidget(l, 0, Qt.AlignHCenter)
        for text, size, weight, dim in ((T(NAME, NAME_AR), 30, 600, False), (T(f"Version {VERSION}", f"نسخة {VERSION}") + "  ·  " + RELEASED[n], 14, 400, True),
                                        (T(f"Developed by {AUTHOR[0]}", f"تطوير {AUTHOR[1]}"), 18, 600, False)):
            q = QLabel(text)
            q.setStyleSheet(f"font-size:{px(size)}px;font-weight:{weight};" + (f"color:{theme.C['dim']};" if dim else ""))
            v.addWidget(q, 0, Qt.AlignHCenter)
            v.addSpacing(px(4))
        if self.main.can_update():
            self.upd = QPushButton(T("Check for updates", "شوف لو فيه تحديث"))
            self.upd.setAutoDefault(False)
            self.asked = False
            self.upd.clicked.connect(self.check)
            v.addWidget(self.upd, 0, Qt.AlignHCenter)
            self.said = QLabel(" ")
            self.said.setProperty("dim", "1")
            self.said.setAlignment(Qt.AlignCenter)
            self.said.setMinimumWidth(px(420))
            v.addWidget(self.said, 0, Qt.AlignHCenter)
        r = QHBoxLayout()
        r.addStretch()
        for name, what in ((T("A quick tour", "جولة سريعة"), "tour"), (T("What is new", "إيه الجديد"), tour.NEWS[::-1])):
            b = QPushButton(name)
            b.setAutoDefault(False)
            b.clicked.connect(lambda *_, what=what: (self.accept(), tour.show(self.main, what)))
            r.addWidget(b)
        r.addStretch()
        v.addLayout(r)
        v.addStretch(2)
        q = QLabel(T("PDF engine: PyMuPDF (AGPL). Interface: Qt.", "محرك الـ PDF: ‏PyMuPDF (AGPL). الواجهة: Qt."))
        q.setProperty("dim", "1")
        v.addWidget(q, 0, Qt.AlignHCenter)
