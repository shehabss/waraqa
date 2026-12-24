"""Small dialogs. Each one asks only what it needs."""
import os

from PySide6.QtCore import Signal, QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit, QListWidget,
                               QPlainTextEdit, QPushButton, QSpinBox, QVBoxLayout, QWidget)

from . import theme
from .limits import real_dpi
from .theme import T

DLG_PDF = "PDF (*.pdf)"


def dim(text):
    l = QLabel(text)
    l.setProperty("dim", "1")
    l.setWordWrap(True)
    return l


class Dialog(QDialog):
    def __init__(self, parent, title, ok, hint=""):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.v = QVBoxLayout(self)
        self.v.setContentsMargins(26, 22, 26, 22)
        self.v.setSpacing(12)
        h = QLabel(title)
        h.setProperty("big", "1")
        self.v.addWidget(h)
        if hint:
            self.v.addWidget(dim(hint))
        self.body = QVBoxLayout()
        self.body.setSpacing(12)
        self.v.addLayout(self.body)
        row = QHBoxLayout()
        self.left = QHBoxLayout()
        row.addLayout(self.left)
        row.addStretch()
        c = QPushButton(T("Cancel", "إلغاء"))
        c.clicked.connect(self.reject)
        self.ok = QPushButton(ok)
        self.ok.setProperty("primary", "1")
        self.ok.setDefault(True)
        self.ok.clicked.connect(self.accept)
        row.addWidget(c)
        row.addWidget(self.ok)
        self.v.addSpacing(6)
        self.v.addLayout(row)
        theme.dark_caption(self)

    def row(self, label, w):
        h = QHBoxLayout()
        l = QLabel(label)
        l.setMinimumWidth(110)
        h.addWidget(l)
        h.addWidget(w, 1)
        self.body.addLayout(h)
        if isinstance(w, QSpinBox):
            w.setAlignment(Qt.AlignCenter)
        return w

    def combo(self, label, items, cur=None):
        c = QComboBox()
        for text, data in items:
            c.addItem(text, data)
        if cur is not None:
            i = c.findData(cur)
            c.setCurrentIndex(max(0, i))
        return self.row(label, c)


class ReadDialog(Dialog):
    """Read the words in a scanned file."""

    def __init__(self, parent, have, n):
        ar, other = any(t.lower().startswith("ar") for t in have), any(not t.lower().startswith("ar") for t in have)
        super().__init__(parent, T("Read the words in a scanned file", "قراءة الكلام من ملف سكان"), T("Start reading", "ابدأ القراءة"),
                         T("Reads the whole file on this computer, without the internet. The pages look the same, and you can search and copy the words.",
                           "بيقرا الملف كله على جهازك من غير نت. شكل الصفحات مش بيتغيّر، وبعدها تقدر تدوّر في الكلام وتنسخه."))
        self.lang = self.which = None
        self.ok.setVisible(bool(have))
        if have:
            self.which = self.combo(T("Pages", "الصفحات"), [(T("Pages that are only pictures", "الصفحات اللي هي صور بس"), False), (T("All pages", "كل الصفحات"), True)], False)
        if ar and other:
            self.lang = self.combo(T("Language", "اللغة"), [(T("Arabic and English", "عربي وإنجليزي"), "both"), (T("Arabic", "عربي"), "ar"), (T("English", "إنجليزي"), "en")], "both")
        elif not ar:
            self.body.addWidget(dim(T("To read Arabic too, add Arabic to the Windows languages, then come back here.", "عشان يقرا عربي، ضيف اللغة العربية من إعدادات ويندوز، وارجع هنا تاني.")
                                    if have else T("Windows has no language to read with yet. Add one in the Windows settings, then come back here.", "ويندوز مفيهوش لغة يقرا بيها لسه. ضيف لغة من إعدادات ويندوز، وارجع هنا تاني.")))
            b = QPushButton(T("Windows languages", "لغات ويندوز"))
            b.clicked.connect(lambda: os.startfile("ms-settings:regionlanguage"))
            self.left.addWidget(b)


def parse_pages(s, n):
    """'1-3, 7' -> [0, 1, 2, 6]; None when it makes no sense."""
    s = s.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩،", "0123456789,"))
    out = []
    try:
        for part in s.replace(" ", "").split(","):
            if not part:
                continue
            a, _, b = part.partition("-")
            a = int(a)
            b = int(b) if b else (n if part.endswith("-") else a)
            step = 1 if b >= a else -1
            out += range(a - 1, b - 1 + step, step)
    except ValueError:
        return None
    return out if out and all(0 <= p < n for p in out) else None


class PagesRow(QWidget):
    def __init__(self, n, cur, chosen=()):
        super().__init__()
        self.n, self.cur, self.chosen = n, cur, sorted(chosen)
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        self.c = QComboBox()
        self.c.addItem(T(f"All pages ({n})", f"كل الصفحات ({n})"), "all")
        self.c.addItem(T(f"This page ({cur + 1})", f"الصفحة دي ({cur + 1})"), "cur")
        if len(self.chosen) > 1:
            self.c.addItem(T(f"Selected ({len(self.chosen)})", f"المتحددين ({len(self.chosen)})"), "sel")
            self.c.setCurrentIndex(2)
        self.c.addItem(T("Choose…", "حدّد…"), "custom")
        self.e = QLineEdit()
        self.e.setPlaceholderText("1-3, 7")
        self.e.hide()
        h.addWidget(self.c, 1)
        h.addWidget(self.e, 1)
        self.c.currentIndexChanged.connect(lambda: self.e.setVisible(self.c.currentData() == "custom"))

    def value(self):
        k = self.c.currentData()
        return {"all": list(range(self.n)), "cur": [self.cur], "sel": self.chosen}.get(k) or parse_pages(self.e.text(), self.n)


class Chips(QWidget):
    """One choice out of a few, all of them visible."""
    changed = Signal()

    def __init__(self, items, cur):
        super().__init__()
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(theme.px(6))
        self.b = {}
        g = QButtonGroup(self)
        for val, name, tip in items:
            b = QPushButton(name)
            b.setCheckable(True)
            b.setAutoDefault(False)
            b.setToolTip(tip)
            b.setStyleSheet(f"QPushButton{{padding:{theme.px(6)}px {theme.px(12)}px;}}"
                            f"QPushButton:checked{{background:{theme.C['soft']};border-color:{theme.C['accent']};}}")
            g.addButton(b)
            h.addWidget(b, 1)
            self.b[val] = b
        self.b[cur if cur in self.b else items[0][0]].setChecked(True)
        g.buttonClicked.connect(lambda *_: self.changed.emit())

    def value(self):
        return next(k for k, b in self.b.items() if b.isChecked())


class ImageDialog(Dialog):
    def __init__(self, parent, tab, chosen, st):
        super().__init__(parent, T("Export as picture", "تصدير كصورة"), T("Export", "صدّر"),
                         T("Drawn fresh at the density you pick, so lines stay sharp when you zoom in.",
                           "بتترسم من الأول بالكثافة اللي تختارها، فالخطوط بتفضل حادة لما تعمل زوم."))
        self.tab = tab
        self.fmt = self.row(T("Type", "النوع"), Chips([
            ("jpg", "JPG", T("Smaller file, opens anywhere", "حجم أصغر، وبيفتح في أي حتة")), ("png", "PNG", T("No quality loss", "من غير أي فقد في الجودة")),
            ("tif", "TIFF", T("Archive, print shops", "أرشيف ومطابع"))], st.get("fmt", "jpg")))
        self.dpi = self.row(T("Density (DPI)", "الكثافة (DPI)"), Chips([
            (150, "150", T("Screen, email", "شاشة وإيميل")), (300, "300", T("Print", "طباعة")), (600, "600", T("Fine detail", "تفاصيل دقيقة")),
            (1200, "1200", T("Finest detail, big files", "أدق تفاصيل، وملفات كبيرة")), (0, T("Other", "رقم تاني"), "")], st.get("dpi", 300)))
        self.num = QSpinBox()
        self.num.setRange(36, 1200)
        self.num.setValue(400)
        self.num.setSuffix(" DPI")
        self.num.setAlignment(Qt.AlignCenter)
        self.body.addWidget(self.num)
        self.pages = self.row(T("Pages", "الصفحات"), PagesRow(len(tab.view.pages), tab.view.cur, chosen))
        if len(tab.view.pages) > 1 and self.pages.c.currentData() == "all":
            self.pages.c.setCurrentIndex(1)                     # the page on screen; all of them is one click away
        self.gray = QCheckBox(T("Black and white", "أبيض وأسود"))
        self.body.addWidget(self.gray)
        self.size = dim("")
        self.size.setWordWrap(True)
        self.body.addWidget(self.size)
        for s in (self.dpi.changed, self.num.valueChanged, self.gray.toggled, self.pages.c.currentIndexChanged, self.pages.e.textChanged):
            s.connect(self.show_size)
        self.show_size()

    def value(self):
        return self.dpi.value() or self.num.value()

    def show_size(self, *_):
        self.num.setVisible(self.dpi.value() == 0)
        pg = self.pages.value()
        self.ok.setEnabled(bool(pg))
        if pg:
            big = max((self.tab.view.pages[i] for i in pg), key=lambda p: p.w * p.h)
            real = real_dpi(big.w, big.h, self.value(), self.gray.isChecked())
            x, y = f"{round(big.w * real / 72):,}", f"{round(big.h * real / 72):,}"
            t = T(f"{len(pg)} picture(s), up to {x} × {y} pixels", f"عدد الصور: {len(pg)}، والمقاس لحد {x} × {y} بكسل")
            if real < self.value():
                t += "\n" + T(f"This sheet is too big for {self.value()} DPI on this computer. It will be made at {real}.",
                              f"الورقة دي أكبر من إنها تطلع {self.value()} DPI على الجهاز ده، فهتطلع {real}.")
            self.size.setText(t)


class MergeDialog(Dialog):
    def __init__(self, parent, files=()):
        super().__init__(parent, T("Merge files", "دمج ملفات"), T("Merge", "ادمج"),
                         T("PDFs and pictures. Drag to change the order.", "ملفات PDF وصور. اسحب عشان تغيّر الترتيب."))
        self.l = QListWidget()
        self.l.setDragDropMode(QListWidget.InternalMove)
        self.l.setMinimumSize(460, 220)
        self.body.addWidget(self.l)
        a = QPushButton(T("Add files", "ضيف ملفات"))
        a.clicked.connect(self.more)
        d = QPushButton(T("Remove", "شيل"))
        d.clicked.connect(lambda: [self.l.takeItem(self.l.row(i)) for i in self.l.selectedItems()] and self.check())
        self.left.addWidget(a)
        self.left.addWidget(d)
        self.add(files)

    def add(self, files):
        for f in files:
            self.l.addItem(os.path.basename(f))
            self.l.item(self.l.count() - 1).setData(Qt.UserRole, f)
        self.check()

    def check(self):
        self.ok.setEnabled(self.l.count() > 0)

    def more(self):
        fs, _ = QFileDialog.getOpenFileNames(self, "", "", "PDF, images (*.pdf *.png *.jpg *.jpeg *.tif *.tiff *.bmp *.webp)")
        self.add(fs)

    def files(self):
        return [self.l.item(i).data(Qt.UserRole) for i in range(self.l.count())]


class StampDialog(Dialog):
    def __init__(self, parent, tab, chosen):
        super().__init__(parent, T("Numbers, header or watermark", "ترقيم أو علامة مائية"), T("Add", "ضيف"))
        self.kind = self.combo(T("Add", "عايز"), [(T("Page numbers", "ترقيم الصفحات"), "num"), (T("Watermark", "علامة مائية"), "wm"),
                                                  (T("Header / footer", "نص أعلى أو أسفل الصفحة"), "hf")])
        self.text = self.row(T("Text", "النص"), QLineEdit())
        self.where = self.combo(T("Place", "المكان"), [
            (T("Bottom center", "تحت في النص"), "bottom-center"), (T("Bottom right", "تحت يمين"), "bottom-right"),
            (T("Bottom left", "تحت شمال"), "bottom-left"), (T("Top center", "فوق في النص"), "top-center"),
            (T("Top right", "فوق يمين"), "top-right"), (T("Top left", "فوق شمال"), "top-left")])
        self.size = self.row(T("Size", "الحجم"), QSpinBox())
        self.size.setRange(5, 300)
        self.pages = self.row(T("Pages", "الصفحات"), PagesRow(len(tab.view.pages), tab.view.cur, chosen))
        self.body.addWidget(dim(T("{n} is the page number, {total} is the page count.", "اكتب \u2066{n}\u2069 مكان رقم الصفحة، و\u2066{total}\u2069 مكان عددهم.")))
        self.kind.currentIndexChanged.connect(self.sync)
        self.sync()

    def sync(self, *_):
        k = self.kind.currentData()
        self.where.setEnabled(k != "wm")
        self.text.setText({"num": "{n} / {total}", "wm": T("DRAFT", "مسودة"), "hf": ""}[k])
        self.size.setValue({"num": 10, "wm": 90, "hf": 11}[k])

    def args(self):
        k = self.kind.currentData()
        wm = k == "wm"
        return dict(text=self.text.text(), where="center" if wm else self.where.currentData(), angle=45 if wm else 0,
                    opacity=.18 if wm else 1, style={"family": "Dubai", "size": self.size.value(), "bold": wm,
                                                     "color": (.75, .1, .1) if wm else (.15, .15, .15)})


class PasswordDialog(Dialog):
    def __init__(self, parent, title, ok, hint="", confirm=False):
        super().__init__(parent, title, ok, hint)
        self.a = QLineEdit()
        self.a.setEchoMode(QLineEdit.Password)
        self.row(T("Password", "كلمة السر"), self.a)
        self.b = None
        if confirm:
            self.b = QLineEdit()
            self.b.setEchoMode(QLineEdit.Password)
            self.row(T("Again", "تاني"), self.b)
        for e in (self.a, self.b):
            if e:
                e.textChanged.connect(self.check)
        self.check()

    def check(self, *_):
        self.ok.setEnabled(bool(self.a.text()) and (self.b is None or self.a.text() == self.b.text()))


class NumberDialog(Dialog):
    def __init__(self, parent, title, ok, value, most):
        super().__init__(parent, title, ok)
        self.n = QSpinBox()
        self.n.setRange(1, max(1, most))
        self.n.setValue(value)
        self.n.selectAll()
        self.row(T(f"Page (1 to {most})", f"صفحة (من 1 لـ {most})"), self.n)


class NoteDialog(Dialog):
    def __init__(self, parent, text=""):
        super().__init__(parent, T("Comment", "تعليق"), T("Save", "احفظ"))
        self.e = QPlainTextEdit(text)
        self.e.setMinimumSize(380, 130)
        self.body.addWidget(self.e)
        self.e.setFocus()


class Pad(QWidget):
    def __init__(self):
        super().__init__()
        self.setFixedSize(520, 210)
        self.setCursor(Qt.CrossCursor)
        self.lines = []

    def mousePressEvent(self, e):
        self.lines.append([e.position()])

    def mouseMoveEvent(self, e):
        if self.lines:
            self.lines[-1].append(e.position())
            self.update()

    def draw(self, p, k=1.0, off=QPointF()):
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor("#12308C"), 3.2 * k, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        for l in self.lines:
            p.drawPolyline(QPolygonF([(q - off) * k for q in (l if len(l) > 1 else l * 2)]))

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        p.setBrush(Qt.white)
        p.drawRoundedRect(self.rect(), 12, 12)
        p.setPen(QPen(QColor("#C9D2DE"), 1))
        p.drawLine(40, 160, 480, 160)
        self.draw(p)

    def image(self):
        pts = [q for l in self.lines for q in l]
        x0, y0 = min(q.x() for q in pts) - 6, min(q.y() for q in pts) - 6
        x1, y1 = max(q.x() for q in pts) + 6, max(q.y() for q in pts) + 6
        im = QImage(int((x1 - x0) * 4), int((y1 - y0) * 4), QImage.Format_ARGB32)
        im.fill(Qt.transparent)
        p = QPainter(im)
        self.draw(p, 4, QPointF(x0, y0))
        p.end()
        return im


class SignDialog(Dialog):
    def __init__(self, parent, saved):
        super().__init__(parent, T("Signature", "التوقيع"), T("Use this", "استخدمه"),
                         T("Sign here with the mouse, or use a picture of your signature.", "وقّع هنا بالماوس، أو استخدم صورة توقيعك."))
        self.path = None
        self.saved = saved
        self.pad = Pad()
        self.body.addWidget(self.pad)
        b = QPushButton(T("From a picture", "من صورة"))
        b.clicked.connect(self.pick)
        c = QPushButton(T("Clear", "امسح"))
        c.clicked.connect(lambda: (self.pad.lines.clear(), self.pad.update()))
        self.left.addWidget(b)
        self.left.addWidget(c)
        if os.path.exists(saved):
            s = QPushButton(T("Last one", "آخر توقيع"))
            s.clicked.connect(lambda: self.done_with(saved))
            self.left.addWidget(s)

    def done_with(self, p):
        self.path = p
        super().accept()

    def pick(self):
        f, _ = QFileDialog.getOpenFileName(self, "", "", "Images (*.png *.jpg *.jpeg *.bmp *.webp)")
        if f:
            self.done_with(f)

    def accept(self):
        if self.pad.lines:
            os.makedirs(os.path.dirname(self.saved), exist_ok=True)
            self.pad.image().save(self.saved)
            self.done_with(self.saved)


class Preview(QWidget):
    def __init__(self, dlg):
        super().__init__()
        self.d = dlg
        self.setFixedSize(300, 380)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        C = theme.C
        p.setPen(Qt.NoPen)
        p.setBrush(QColor(C["canvas"]))
        p.drawRoundedRect(self.rect(), 14, 14)
        pg = self.d.current()
        if not pg:
            return
        pw, ph = self.d.paper_mm(pg)
        k = min(250 / pw, 320 / ph)
        r = QRectF(150 - pw * k / 2, 175 - ph * k / 2, pw * k, ph * k)
        p.setBrush(Qt.white)
        p.drawRect(r)
        w, h = pg.w / 72 * 25.4, pg.h / 72 * 25.4
        m = 4
        sc = self.d.scale.currentData()
        fit = min((pw - 2 * m) / w, (ph - 2 * m) / h)
        z = fit if sc == "fit" else min(1, fit) if sc == "shrink" else 1 if sc == "actual" else self.d.pct.value() / 100
        t = QRectF(r.center().x() - w * z * k / 2, r.center().y() - h * z * k / 2, w * z * k, h * z * k)
        p.save()
        p.setClipRect(r)
        im = self.d.thumb
        if im:
            p.drawImage(t, im if self.d.color.isChecked() else im.convertToFormat(QImage.Format_Grayscale8))
        p.restore()
        p.setPen(QColor(C["dim"]))
        name = self.d.paper_name(pg)
        p.drawText(QRectF(0, 344, 300, 28), Qt.AlignCenter, f"{name}  ·  {round(z * 100)}%")


class PrintDialog(Dialog):
    """Printer names show at once; slow driver questions are asked from another process."""

    def __init__(self, main, tab, chosen):
        super().__init__(main, T("Print", "طباعة"), T("Print", "اطبع"))
        from . import winprint
        self.main, self.tab, self.wp = main, tab, winprint
        self.caps, self.thumb = None, None
        self.jobs = main.prints
        self.w = self.jobs._new()
        names, default = winprint.printers()
        last = main.settings.value("printer", "")
        outer = QHBoxLayout()
        outer.setSpacing(26)
        self.prev = Preview(self)
        outer.addWidget(self.prev, 0, Qt.AlignTop)
        right = QVBoxLayout()
        right.setSpacing(11)
        outer.addLayout(right, 1)
        self.body.addLayout(outer)
        self.body = right
        self.printer = self.combo(T("Printer", "الطابعة"), [(n, n) for n in names], last if last in names else default)
        self.printer.setMinimumWidth(290)
        self.copies = self.row(T("Copies", "النسخ"), QSpinBox())
        self.copies.setRange(1, 999)
        self.pages = self.row(T("Pages", "الصفحات"), PagesRow(len(tab.view.pages), tab.view.cur, chosen))
        self.paper = self.combo(T("Paper", "الورق"), [(T("Match each page", "على مقاس كل صفحة"), "auto")])
        self.scale = self.combo(T("Size", "الحجم"), [(T("Fit to paper", "على قد الورقة"), "fit"),
                                                     (T("Shrink only if needed", "صغّر لو لازم بس"), "shrink"),
                                                     (T("Actual size 100%", "الحجم الأصلي 100%"), "actual"),
                                                     (T("Percent…", "نسبة…"), "pct")], main.settings.value("print_scale", "shrink"))
        self.pct = QSpinBox()
        self.pct.setRange(5, 500)
        self.pct.setValue(100)
        self.pct.setSuffix(" %")
        self.pct.setAlignment(Qt.AlignCenter)
        self.body.addWidget(self.pct)
        self.orient = self.combo(T("Direction", "الاتجاه"), [(T("Automatic", "تلقائي"), "auto"), (T("Portrait", "طولي"), "p"),
                                                             (T("Landscape", "عرضي"), "l")])
        self.duplex = self.combo(T("Sides", "الوش والضهر"), [(T("One side", "وش واحد"), 1), (T("Both sides, long edge", "وش وضهر · الحرف الطويل"), 2),
                                                               (T("Both sides, short edge", "وش وضهر · الحرف القصير"), 3)])
        self.mode = self.combo(T("Method", "الطريقة"), [
            (T("Automatic", "تلقائي"), ("auto", 300)), (T("High quality 600", "جودة عالية 600"), ("auto", 600)),
            (T("As a picture (if the printer struggles)", "كصورة (لو الطابعة بتعاند)"), ("image", 300))])
        self.color = QCheckBox(T("Colour", "ألوان"))
        self.color.setChecked(True)
        self.body.addWidget(self.color)
        self.msg = dim("")
        self.body.addWidget(self.msg)
        self.body.addStretch()
        b = QPushButton(T("Printer settings…", "إعدادات الطابعة…"))
        b.clicked.connect(self.props)
        self.left.addWidget(b)
        self.propsb = b
        self.printer.currentIndexChanged.connect(self.ask)
        for s in (self.pages.c.currentIndexChanged, self.pages.e.textChanged, self.paper.currentIndexChanged, self.pct.valueChanged,
                  self.scale.currentIndexChanged, self.orient.currentIndexChanged, self.color.toggled):
            s.connect(self.sync)
        self.ask()
        self.sync()

    def current(self):
        pg = self.pages.value()
        return self.tab.view.pages[pg[0]] if pg else None

    def _paper(self, pg):
        if not self.caps:
            return None
        k = self.paper.currentData()
        if k == "auto":
            return self.wp.best_paper(self.caps["papers"], pg.w / 72 * 25.4, pg.h / 72 * 25.4)
        return next((q for q in self.caps["papers"] if q[0] == k), None)

    def paper_mm(self, pg):
        q = self._paper(pg)
        a, b = sorted(q[2:4]) if q else (210, 297)
        o = self.orient.currentData()
        land = pg.w > pg.h if o == "auto" else o == "l"
        return (b, a) if land else (a, b)

    def paper_name(self, pg):
        q = self._paper(pg)
        return q[1] if q else "…"

    def sync(self, *_):
        self.pct.setVisible(self.scale.currentData() == "pct")
        pg = self.current()
        self.ok.setEnabled(bool(pg and self.caps))
        if pg and getattr(self, "_for", None) is not pg:
            self._for = pg

            def cb(h, blob):
                if not h.get("err") and self._for is pg:
                    self.thumb = QImage(blob, h["w"], h["h"], h["stride"], QImage.Format_RGB888).copy()
                    self.prev.update()
            self.main.oneshot({"k": "render", "src": pg.src, "idx": pg.idx, "skip": (), "layers": self.tab.view.layers,
                               "scale": min(560 / pg.w, 700 / pg.h), "auto": True}, cb)
        self.prev.update()

    def ask(self, *_):
        name = self.printer.currentData()
        self.caps = None
        self.ok.setEnabled(False)
        self.propsb.setEnabled(False)
        known = self.main.printer_caps.get(name)
        if known:
            return self.got(name, known, None)
        self.msg.setText(T("Asking the printer…", "بنسأل الطابعة…"))
        QTimer.singleShot(6000, lambda: self.caps is None and self.printer.currentData() == name and self.msg.setText(
            T("This printer is slow to answer. You can pick another one.", "الطابعة دي بطيئة في الرد. ممكن تختار غيرها.")))
        w = self.w
        self.jobs.run("caps", {"printer": name}, lambda r, e: self.got(name, r, e), worker=w)

    def got(self, name, r, err):
        try:
            if name != self.printer.currentData():
                if r:
                    self.main.printer_caps[name] = r
                return
        except RuntimeError:
            return
        if err:
            if err == "crashed":
                self.w = self.jobs._new()
            self.msg.setText(T("This printer is not answering.", "الطابعة دي مش بترد."))
            return
        self.main.printer_caps[name] = r
        self.caps = dict(r)
        self.msg.setText("")
        cur = self.paper.currentData()
        self.paper.blockSignals(True)
        while self.paper.count() > 1:
            self.paper.removeItem(1)
        for q in r["papers"]:
            self.paper.addItem(f"{q[1].strip()}  ·  {round(q[2])} × {round(q[3])} mm", q[0])
        self.paper.setCurrentIndex(max(0, self.paper.findData(cur)))
        self.paper.blockSignals(False)
        self.duplex.setEnabled(r["duplex"])
        self.duplex.setCurrentIndex(max(0, self.duplex.findData(r["dup"])) if r["duplex"] else 0)
        self.color.setEnabled(r["color"])
        self.color.setChecked(bool(r["color"] and r["is_color"]))
        self.propsb.setEnabled(True)
        self.sync()

    def props(self):
        self.propsb.setEnabled(False)

        def cb(r, e):
            self.propsb.setEnabled(True)
            if r and r.get("devmode"):
                self.caps["devmode"] = r["devmode"]
                self.duplex.setCurrentIndex(max(0, self.duplex.findData(r["dup"])))
                self.color.setChecked(r["is_color"])
                self.copies.setValue(max(1, r["copies"]))
                i = self.paper.findData(r["paper"])
                if i > 0 and r["paper"] != self.main.printer_caps[self.printer.currentData()]["paper"]:
                    self.paper.setCurrentIndex(i)
        self.jobs.run("props", {"printer": self.printer.currentData(), "devmode": self.caps["devmode"],
                                "hwnd": int(self.winId())}, cb, worker=self.w)

    def args(self):
        s = self.scale.currentData()
        mode, dpi = self.mode.currentData()
        c = self.caps
        self.main.settings.setValue("printer", self.printer.currentData())
        self.main.settings.setValue("print_scale", s if s != "pct" else "shrink")
        return dict(printer=self.printer.currentData(), devmode=c["devmode"], papers=c["papers"], paper=self.paper.currentData(),
                    orient=self.orient.currentData(), scale=self.pct.value() if s == "pct" else s, copies=self.copies.value(),
                    max_copies=c["copies"], collate=True, duplex=self.duplex.currentData() if c["duplex"] else None,
                    color=self.color.isChecked(), mode=mode, dpi=dpi, pages=self.pages.value())
