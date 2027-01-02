"""The short tour for someone who opens Waraqa for the first time, and "what is new" after an update.
Every picture is drawn here, moving, in the colours and language of the program: nothing to download and sharp on any screen.

A new version: add its line to NEWS (a scene that exists or a new one), and the tool it brought, if any."""
import math
import time

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from . import VERSION, theme
from .theme import T, px

W, H = 520, 270                                         # every scene is drawn on this field and scaled
INK, GREY, RED, BLUE, YELLOW = "#1B2230", "#B9C2CF", "#E5484D", "#3B82F6", "#FFE14D"


def number(v):
    try:
        return tuple(int(x) for x in str(v).split("."))
    except ValueError:
        return (0,)


# ---- the pencil box -----------------------------------------------------------------------------------------
def go(t, a, b):
    """0 before a, 1 after b, softly in between."""
    x = min(1.0, max(0.0, (t - a) / (b - a)))
    return x * x * (3 - 2 * x)


def mid(a, b, k):
    return a + (b - a) * k


def box(p, x, y, w, h, fill, r=8.0, line=None, wide=1.0):
    p.setPen(QPen(QColor(line), wide) if line else Qt.NoPen)
    p.setBrush(QColor(fill) if fill else Qt.NoBrush)
    p.drawRoundedRect(QRectF(x, y, w, h), r, r)


def word(p, x, y, w, h, text, size=13, color=None, bold=False, at=Qt.AlignCenter):
    f = theme.font(1)
    f.setPixelSize(size)
    f.setBold(bold)
    p.setFont(f)
    p.setPen(QColor(color or theme.C["text"]))
    p.drawText(QRectF(x, y, w, h), at | Qt.AlignVCenter, text)


def sheet(p, x, y, w, h, lines=0, title=""):
    box(p, x + 2, y + 3, w, h, "#30000000", 3)
    box(p, x, y, w, h, "#FFFFFF", 3)
    if title:
        word(p, x, y + 5, w, 20, title, 12, INK, True)
    for i in range(lines):
        box(p, x + 14, y + 32 + i * 16, (w - 28) * (.62 if i % 4 == 3 else 1), 5, GREY, 2.5)


def pic(p, name, x, y, size, color):
    p.drawPixmap(QPointF(x, y), theme.icon_pix(name, size, color, 3.0))


def tool(p, name, x, y, on=0.0):
    """A button of the tool bar."""
    box(p, x, y, 32, 32, theme.C["accent"] if on > .5 else theme.C["card"], 9, theme.C["line"])
    pic(p, name, x + 8, y + 8, 16, theme.C["on"] if on > .5 else theme.C["text"])


def mouse(p, x, y, press=0.0):
    if 0 < press < 1:                                    # a click spreads and fades
        c = QColor(theme.C["accent"])
        c.setAlphaF(1 - press)
        p.setPen(QPen(c, 2.5))
        p.setBrush(Qt.NoBrush)
        p.drawEllipse(QPointF(x, y), 5 + 15 * press, 5 + 15 * press)
    p.setPen(QPen(QColor("#10141C"), 1.3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    p.setBrush(Qt.white)
    p.drawPolygon(QPolygonF([QPointF(x + a * 1.25, y + b * 1.25) for a, b in ((0, 0), (0, 15), (3.6, 11.8), (6, 17), (8.6, 15.8), (6.3, 10.8), (11, 10.6))]))


def way(t, *stops):
    """Where the pointer is: (time, x, y) stops, softly from one to the next."""
    old = stops[0]
    for s in stops:
        if t < s[0]:
            k = go(t, old[0], s[0])
            return mid(old[1], s[1], k), mid(old[2], s[2], k)
        old = s
    return old[1], old[2]


def tap(t, at):
    return (t - at) / .45


# ---- the scenes: draw(p, t) for t in seconds, from 0 to its length ------------------------------------------
def s_open(p, t):
    C = theme.C
    x, y = way(t, (0, 82, 200), (.6, 82, 150), (2.0, 330, 135), (9, 330, 135))
    k = go(t, 2.1, 2.7)
    box(p, 190, 26, 296, 218, C["canvas"], 10, C["accent"] if 1.2 < t < 2.1 else C["line"], 2 if 1.2 < t < 2.1 else 1)
    box(p, 191, 27, 294, 24, C["bar"], 9)
    p.drawPixmap(QPointF(454, 30), theme.logo(18, 3.0))
    if k:
        p.setOpacity(k)
        sheet(p, 268, 62 + 14 * (1 - k), 140, 176, 8, T("Contract", "العقد"))
        p.setOpacity(1)
    else:
        word(p, 190, 110, 296, 40, T("Drop a file here", "ارمي أي ملف هنا"), 14, C["dim"])
    box(p, 34, 104, 96, 92, C["card"], 10, C["line"])
    word(p, 34, 172, 96, 20, T("Folder", "فولدر"), 11, C["dim"])
    if t < 2.1:
        fx, fy = x - 22, y - 26
        sheet(p, fx, fy, 38, 48)
        box(p, fx + 4, fy + 28, 26, 13, RED, 3)
        word(p, fx + 4, fy + 28, 26, 13, "PDF", 9, "#FFFFFF", True)
    mouse(p, x, y, tap(t, 2.1))


def s_edit(p, t):
    C = theme.C
    sheet(p, 130, 14, 260, 242, 0, T("Quotation", "عرض سعر"))
    for i in (0, 1, 4, 5):
        box(p, 150, 52 + i * 26, 220 * (.7 if i == 5 else 1), 6, GREY, 3)
    on = go(t, 1.0, 1.1)
    tool(p, "editline", 40, 60, on)
    word(p, 16, 94, 80, 18, T("Edit text", "تعديل النص"), 12, C["dim"])
    text, new = "Total: 1,500", "Total: 2,750"
    if t > 2.2:
        gone = min(5, int((t - 2.5) / .1)) if t > 2.5 else 0
        come = min(5, int((t - 3.1) / .17)) if t > 3.1 else 0
        text = text[:len(text) - gone] + new[len(new) - 5:][:come]
        box(p, 144, 104, 232, 32, "#EAF4FF", 5, C["accent"], 1.6)
    word(p, 152, 104, 216, 32, text, 18, INK, True, Qt.AlignLeft)
    if t > 2.2 and int(t * 2.4) % 2:
        f = theme.font(1)
        f.setPixelSize(18)
        f.setBold(True)
        from PySide6.QtGui import QFontMetricsF
        cx = 153 + QFontMetricsF(f).horizontalAdvance(text)
        p.setPen(QPen(QColor(INK), 1.6))
        p.drawLine(QPointF(cx, 110), QPointF(cx, 130))
    mouse(p, *way(t, (0, 90, 200), (1.0, 57, 78), (1.3, 57, 78), (2.2, 236, 122), (2.6, 236, 122), (3.2, 330, 190)), tap(t, 1.0) if t < 1.6 else tap(t, 2.2))


def _marks(p, t, a, b, gone=0.0):
    c = QColor(YELLOW)
    c.setAlpha(190)
    p.setPen(Qt.NoPen)
    p.setBrush(c)
    p.drawRect(QRectF(150, 76, 220 * a, 17))
    path = QPainterPath(QPointF(160, 176))
    n = round(60 * b)
    for i in range(1, n + 1):
        path.lineTo(160 + i * 3.2, 176 + 13 * math.sin(i / 60 * 4 * math.pi))
    p.save()
    if gone:                                             # rubbed out from the middle on
        keep = QPainterPath()
        keep.addRect(QRectF(130, 140, 82, 80))
        keep.addRect(QRectF(239 + 90 * gone, 140, 200, 80))
        p.setClipPath(keep)
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(RED), 4, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
    if n:
        p.drawPath(path)
    p.restore()


def _lined(p):
    sheet(p, 130, 14, 260, 242, 0, T("Notes", "ملاحظات"))
    for y in (52, 82, 112, 142, 212, 232):
        box(p, 150, y, 220 * (.6 if y == 142 else 1), 6, GREY, 3)


def s_mark(p, t):
    _lined(p)
    a, b = go(t, .8, 1.9), go(t, 2.9, 4.2)
    _marks(p, t, a, b)
    tool(p, "hl", 40, 62, t < 2.4)
    tool(p, "pen", 40, 104, t >= 2.4)
    tool(p, "note", 40, 146)
    if t < 2.0:
        x, y = 150 + 220 * a, 86
    elif t < 2.9:
        x, y = way(t, (2.0, 370, 86), (2.4, 57, 122), (2.9, 160, 176))
    else:
        x, y = 160 + 192 * b, 176 + 13 * math.sin(b * 4 * math.pi)
    mouse(p, x, y, tap(t, 2.4))


def s_rub(p, t):
    _lined(p)
    g = go(t, 1.5, 2.9)
    _marks(p, t, 1, 1, g)
    tool(p, "pen", 40, 62)
    tool(p, "rub", 40, 104, t > .8)
    word(p, 16, 138, 80, 18, T("Eraser", "استيكة"), 12, theme.C["dim"])
    if t < 1.4:
        mouse(p, *way(t, (0, 90, 220), (.8, 57, 122), (1.4, 225, 172)), tap(t, .8))
    else:
        p.setPen(QPen(QColor(INK), 1.6))
        p.setBrush(QColor(255, 255, 255, 120))
        p.drawEllipse(QPointF(225 + 90 * g, 176 + 5 * math.sin(t * 9) * (1 if g < 1 else 0)), 16, 16)


def s_pages(p, t):
    C = theme.C
    box(p, 60, 12, 116, 246, C["bar"], 10, C["line"])
    sheet(p, 236, 22, 190, 236, 11, T("Page 1", "صفحة 1"))
    k, drop = go(t, 1.2, 2.6), go(t, 2.7, 3.1)

    def thumb(n, y, x=84.0, lift=False):
        sheet(p, x, y, 68, 58, 0)
        box(p, x, y, 68, 58, None, 2, C["accent"] if n == 1 or lift else C["line"], 2.4 if n == 1 or lift else 1)
        word(p, x, y, 68, 58, str(n), 22, RED if n == 3 else BLUE if n == 2 else INK, True)
    slot = [24, 102, 180]
    thumb(1, slot[0])
    thumb(2, mid(slot[1], slot[2], go(t, 1.9, 2.4)))
    y3 = mid(slot[2], slot[1], k)
    lift = 1.0 < t < 2.9
    thumb(3, y3, 84 + (14 * (1 - drop) if lift else 0) * go(t, 1.0, 1.2), lift)
    mouse(p, *way(t, (0, 260, 220), (.9, 128, 214), (1.2, 142, 214), (2.6, 142, 136), (3.2, 128, 136), (4.0, 210, 170)), tap(t, 1.0))


def s_click(p, t):
    C = theme.C
    box(p, 24, 14, 250, 242, C["card"], 10, C["line"])
    box(p, 25, 15, 248, 24, C["raised"], 9)
    word(p, 36, 15, 226, 24, T("Drawings", "رسومات"), 12, C["dim"])
    for i in range(3):
        x, y = 42 + i * 76, 54
        if t > .5 + i * .25:
            box(p, x - 7, y - 6, 66, 86, C["soft"], 7, C["accent"])
        sheet(p, x + 7, y, 38, 48)
        box(p, x + 11, y + 28, 26, 13, RED, 3)
        word(p, x + 11, y + 28, 26, 13, "PDF", 9, "#FFFFFF", True)
        word(p, x - 6, y + 54, 64, 18, f"A-0{i + 1}", 11, C["text"])
    if 1.8 < t < 4.0:
        p.setOpacity(go(t, 1.8, 2.0))
        box(p, 150, 110, 118, 76, C["bar"], 8, C["line"])
        word(p, 160, 114, 98, 22, T("Open with", "فتح باستخدام"), 12, C["dim"])
        word(p, 160, 160, 98, 22, T("Properties", "خصائص"), 12, C["dim"])
        box(p, 154, 137, 110, 23, C["soft"], 5)
        word(p, 160, 137, 78, 23, T("Waraqa", "ورقة"), 13, C["text"], True)
        p.drawPixmap(QPointF(242, 140), theme.logo(16, 3.0))
        p.setOpacity(go(t, 2.5, 2.7))
        box(p, 272, 122, 170, 108, C["bar"], 8, C["line"])
        for i, s in enumerate((T("Merge into one PDF", "ادمج في ملف واحد"), T("Convert to pictures", "حوّل لصور"), T("Make smaller", "صغّر الحجم"), T("Print", "اطبع"))):
            if i == 0 and t > 3.0:
                box(p, 276, 126, 162, 24, C["accent"], 5)
            word(p, 284, 126 + i * 25, 146, 24, s, 12, C["on"] if i == 0 and t > 3.0 else C["text"])
        p.setOpacity(1)
    k = go(t, 4.0, 4.5)
    if k:
        p.setOpacity(k)
        for i in (2, 1, 0):
            sheet(p, 344 + i * 7 * (2 - k), 60 - i * 6, 92, 118, 4 if i == 0 else 0)
        box(p, 354, 142, 46, 22, RED, 4)
        word(p, 354, 142, 46, 22, "PDF", 13, "#FFFFFF", True)
        word(p, 310, 186, 170, 22, T("One file", "ملف واحد"), 14, C["text"], True)
        p.setOpacity(1)
    mouse(p, *way(t, (0, 60, 200), (1.7, 214, 100), (1.9, 214, 100), (2.4, 220, 150), (2.6, 230, 148), (3.1, 340, 138), (3.9, 340, 138), (4.6, 300, 210)), tap(t, 1.7) if t < 2.4 else tap(t, 3.7))


def s_save(p, t):
    C = theme.C
    box(p, 20, 10, 480, 250, C["canvas"], 10, C["line"])
    sheet(p, 150, 24, 200, 236, 11, T("Report", "تقرير"))
    k = go(t, 1.1, 2.9)
    box(p, 352, 212, 136, 34, C["card"], 9, C["line"])
    pic(p, "zin", 366, 221, 15, C["text"])
    word(p, 380, 212, 60, 34, "100%", 13)
    word(p, 440, 212, 40, 34, "1 / 8", 12, C["dim"])
    for i, s in enumerate(("Ctrl", "S")):
        on = .7 < t < 1.1
        box(p, 44 + i * 50, 200 + (2 if on else 0), 44 if i == 0 else 30, 28, C["accent"] if on else C["raised"], 6, C["line"])
        word(p, 44 + i * 50, 200 + (2 if on else 0), 44 if i == 0 else 30, 28, s, 12, C["on"] if on else C["text"], True)
    if t > 1.1:
        green = "#3DDC84" if theme.is_dark() else "#14803C"
        p.setOpacity(1 - go(t, 4.6, 5.0))
        box(p, 372, 170, 116, 34, C["card"], 9, C["line"])
        if k < 1:
            word(p, 372, 168, 116, 28, T("Saving", "بيحفظ") + f"  {round(k * 100)}%", 13, None, True)
            box(p, 382, 196, 96, 3, C["line"], 1.5)
            box(p, 382 if theme.LANG != "ar" else 478 - 96 * k, 196, max(3, 96 * k), 3, C["accent"], 1.5)
        else:
            s = go(t, 2.9, 3.2)
            p.setPen(QPen(QColor(green), 3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPolyline([QPointF(462, 187), QPointF(467, 192), QPointF(467 + 9 * s, 192 - 11 * s)])
            word(p, 376, 170, 82, 34, T("Saved", "اتحفظ"), 15, green, True)
        p.setOpacity(1)


def s_find(p, t):
    C = theme.C
    q = T("print", "طباعة")
    n = max(0, min(len(q), int((t - 1.2) / .22)))
    box(p, 120, 12, 280, 246, C["card"], 12, C["line"])
    box(p, 134, 24, 252, 34, C["raised"], 8, C["accent"], 1.6)
    side = Qt.AlignRight if theme.LANG == "ar" else Qt.AlignLeft
    word(p, 146, 24, 228, 34, q[:n] or T("What do you want to do?", "عايز تعمل إيه؟"), 14, C["text"] if n else C["dim"], bool(n), side)
    rows = [("print", T("Print", "طباعة")), ("sign", T("Signature", "توقيع")), ("merge", T("Merge files", "دمج ملفات")), ("ruler", T("Measure", "قياس")), ("rotate", T("Rotate page", "لف الصفحة")), ("lock", T("Password", "كلمة سر"))]
    rest = 1 - go(t, 1.8, 2.3)
    for i, (ic, s) in enumerate(rows):
        if i and rest <= 0:
            continue
        y = 68 + i * 31
        p.setOpacity(1 if i == 0 else rest)
        if i == 0 and t > 2.3:
            box(p, 134, y, 252, 29, C["soft"], 7, C["accent"])
        ar = theme.LANG == "ar"
        pic(p, ic, 360 if ar else 146, y + 6, 16, C["text"])
        word(p, 172, y, 176, 29, s, 14, None, False, side)
    p.setOpacity(1)
    for i, s in enumerate(("Ctrl", "K")):
        on = .4 < t < .9
        box(p, 18 + i * 50, 112, 44 if i == 0 else 30, 28, C["accent"] if on else C["raised"], 6, C["line"])
        word(p, 18 + i * 50, 112, 44 if i == 0 else 30, 28, s, 12, C["on"] if on else C["text"], True)


def plan(p):
    """A drawing full of lines, as a CAD sheet has them, 300 by 200."""
    thin = QPen(QColor("#8FA3BF"), .5)
    p.setBrush(Qt.NoBrush)
    p.setPen(thin)
    for i in range(1, 30):
        p.drawLine(QPointF(i * 10, 6), QPointF(i * 10, 194))
    for i in range(1, 20):
        p.drawLine(QPointF(6, i * 10), QPointF(294, i * 10))
    p.setPen(QPen(QColor(INK), 2.2))
    for x, y, w, h in ((20, 20, 90, 70), (110, 20, 80, 50), (190, 20, 90, 100), (20, 90, 60, 90), (80, 120, 110, 60), (190, 120, 90, 60)):
        p.drawRect(QRectF(x, y, w, h))
    p.setPen(QPen(QColor(BLUE), .8))
    for i in range(14):                                  # stairs, doors, a column at every crossing
        p.drawLine(QPointF(84 + i * 7, 124), QPointF(84 + i * 7, 144))
    for x, y in ((50, 90), (140, 70), (220, 120), (80, 150)):
        p.drawArc(QRectF(x - 12, y - 12, 24, 24), 0, 90 * 16)
        p.drawLine(QPointF(x, y), QPointF(x, y - 12))
    p.setPen(QPen(QColor(RED), .8))
    for x in (20, 110, 190, 280):
        p.drawEllipse(QPointF(x, 12), 5, 5)
        p.drawLine(QPointF(x, 17), QPointF(x, 190))
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(INK))
    for x in (20, 110, 190, 280):
        for y in (20, 90, 180):
            p.drawRect(QRectF(x - 3, y - 3, 6, 6))
    for x, y, t in ((36, 48, "A-101"), (126, 38, "A-102"), (212, 62, "A-103"), (30, 128, "A-104"), (112, 158, "A-105"), (212, 146, "A-106")):
        word(p, x, y, 50, 14, t, 9, INK, True)


def s_heavy(p, t):
    C = theme.C
    z = go(t, 2.0, 3.0) - go(t, 4.3, 5.1)
    on = go(t, .9, 1.05)
    box(p, 90, 12, 340, 246, C["canvas"], 10, C["line"])
    if on:
        p.save()
        p.setClipRect(QRectF(91, 13, 338, 244))
        k = 1 + 2.6 * z
        p.translate(260, 135)
        p.scale(k, k)
        p.translate(-150 + 25 * z, -100 - 42 * z)
        p.setOpacity(on)
        box(p, 0, 0, 300, 200, "#FFFFFF", 1)
        plan(p)
        p.restore()
    else:
        sheet(p, 241, 104, 38, 48)
        box(p, 245, 132, 26, 13, RED, 3)
        word(p, 245, 132, 26, 13, "PDF", 9, "#FFFFFF", True)
        mouse(p, *way(t, (0, 330, 220), (.6, 262, 132)), tap(t, .65))
    if t > 1.1:                                          # a flash of lightning: it is open already
        p.setOpacity(go(t, 1.1, 1.4))
        box(p, 24, 100, 52, 52, C["accent"], 26)
        pic(p, "bolt", 37, 113, 26, C["on"])
        p.setOpacity(1)


def s_free(p, t):
    C, ar = theme.C, theme.LANG == "ar"
    side = Qt.AlignRight if ar else Qt.AlignLeft
    green = "#3DDC84" if theme.is_dark() else "#14803C"
    rows = [("editline", T("Edit text", "تعديل النص")), ("scan", T("Read scanned pages", "قراءة كلام السكان")), ("merge", T("Merge files", "دمج ملفات")),
            ("picture", T("Convert to pictures", "تحويل لصور")), ("sign", T("Sign", "توقيع")), ("lock", T("Password", "كلمة سر"))]
    box(p, 100, 12, 320, 246, C["card"], 12, C["line"])
    for i, (ic, name) in enumerate(rows):
        y, a = 24 + i * 38, .6 + i * .42
        if i:
            box(p, 116, y - 4, 288, 1, C["line"], 0)
        pic(p, ic, 380 if ar else 122, y + 7, 17, C["text"])
        word(p, 190 if ar else 152, y, 178, 30, name, 14, None, False, side)
        k, x = go(t, a, a + .3), 116 if ar else 326
        if k < 1:                                        # a price tag, struck out
            p.setOpacity(1 - k)
            box(p, x + 22, y + 5, 34, 20, C["raised"], 6, C["line"])
            word(p, x + 22, y + 5, 34, 20, "$$", 12, C["dim"], True)
            p.setOpacity(1)
        if k > 0:
            p.setOpacity(k)
            word(p, x, y, 78, 30, T("Free", "مجاني"), 15, green, True)
            p.setOpacity(1)


# draw, how long, the moment to show when motion is switched off
def table(p, x, y, w, h, head):
    """A small table, as pasted from Excel."""
    box(p, x, y, w, h, "#FFFFFF", 0, GREY)
    box(p, x, y, w, h / 4, head, 0)
    p.setPen(QPen(QColor(GREY), 1))
    for i in (1, 2, 3):
        p.drawLine(QPointF(x, y + h * i / 4), QPointF(x + w, y + h * i / 4))
    for i in (1, 2):
        p.drawLine(QPointF(x + w * i / 3, y), QPointF(x + w * i / 3, y + h))


def s_line(p, t):
    acc, pink = theme.C["accent"], "#FF2D87"
    sheet(p, 110, 12, 300, 246)
    table(p, 140, 40, 200, 80, BLUE)
    a, b = go(t, 1.0, 2.1), go(t, 3.3, 4.3)              # moved under the first, then made as wide
    x, y, w = mid(212, 140, a), mid(166, 150, a), mid(138, 200, b)
    table(p, x, y, w, 80, "#F59E0B")
    p.setPen(QPen(QColor(acc), 1.4, Qt.DashLine))
    p.setBrush(Qt.NoBrush)
    p.drawRect(QRectF(x - 3, y - 3, w + 6, 86))
    for cx, cy in ((x - 3, y - 3), (x + w + 3, y - 3), (x + w + 3, y + 83), (x - 3, y + 83)):
        box(p, cx - 4, cy - 4, 8, 8, "#FFFFFF", 4, acc, 1.4)
    box(p, x + w, y + 32, 6, 16, acc if 2.9 < t < 4.7 else "#FFFFFF", 3, acc, 1.4)
    p.setPen(QPen(QColor(pink), 2))
    if 1.95 < t < 2.7:
        p.drawLine(QPointF(140, 30), QPointF(140, 242))
    if 4.15 < t < 4.9:
        p.drawLine(QPointF(340, 30), QPointF(340, 242))
    if t < 2.7:
        mouse(p, x + 62, y + 44, tap(t, .7))
    else:
        k = go(t, 2.5, 3.1)
        mouse(p, *((mid(202, x + w + 2, k), mid(194, y + 40, k)) if t < 4.9 else way(t, (4.9, 342, 190), (5.6, 440, 220))), tap(t, 3.1))


SCENES = dict(heavy=(s_heavy, 5.6, 3.4), free=(s_free, 6.2, 5.0), open=(s_open, 4.6, 1.5), edit=(s_edit, 6.0, 5.2), mark=(s_mark, 5.6, 4.6), rub=(s_rub, 4.4, 2.3), pages=(s_pages, 5.2, 2.0),
              click=(s_click, 6.4, 3.4), save=(s_save, 5.4, 3.8), find=(s_find, 5.0, 3.5), line=(s_line, 5.8, 4.5))

TOUR = [
    ("heavy", "Heavy drawings open at once", "بيفتح الرسومات التقيلة بسرعة", "Waraqa was made for heavy files full of drawings, like CAD sheets. They open fast and stay sharp when you zoom.",
     "ورقة معمولة للملفات التقيلة المليانة رسومات، زي لوحات الكاد. بتفتح بسرعة، والخطوط بتفضل واضحة لما تعمل زوم."),
    ("free", "Free, and it stays free", "مجاني، وهيفضل مجاني", "Tools you usually pay for in other programs are all here, at no cost.",
     "الأوبشنات اللي بتدفع فيها غالبًا في برامج تانية، كلها هنا من غير ولا جنيه."),
    ("open", "Open any file", "افتح أي ملف", "Drag it into Waraqa, or double-click it in its folder.", "اسحبه جوه ورقة، أو دوس عليه مرتين من الفولدر."),
    ("edit", "Change the text", "عدّل الكلام", "Pick \"Edit text\", click a line and type. Pictures and tables move with the tool beside it.",
     "دوس على \"تعديل النص\"، وبعدين على السطر واكتب. والأداة اللي جنبها بتنقل الصور والجداول."),
    ("mark", "Mark it up", "علّم وراجع", "Highlight, draw, add notes and clouds. The eraser rubs out just the bit you pass over.",
     "هايلايت ورسم وملاحظات وسحابة. والاستيكة بتمسح الحتة اللي بتعدّي عليها بس."),
    ("pages", "Arrange the pages", "رتّب الصفحات", "Open the pages panel from the corner and drag a page to its place, or into another file.",
     "افتح قايمة الصفحات من الزرار اللي في الركن، واسحب الصفحة لمكانها، أو لملف تاني."),
    ("click", "Without opening it", "من غير ما تفتح الملف", "Select files in a folder, right click, then Waraqa: merge, convert, shrink or print. On Windows 11 hold Shift.",
     "علّم على الملفات في الفولدر، كليك يمين، وبعدين ورقة: ادمج، حوّل، صغّر أو اطبع. في ويندوز 11 دوس معاها Shift."),
    ("find", "Everything else", "وأي حاجة تانية", "Press Ctrl+K and write what you want. Colours, sizes and language are in Settings.",
     "دوس Ctrl+K واكتب اللي عايزه. والألوان والأحجام واللغة في الإعدادات."),
]
# version, scene, the tool it brought (gets a dot until used once), then the words. Shown from the last line up
NEWS = [
    ("1.11.0", "rub", "rub", "The eraser", "الاستيكة", "Rubs out just the bit you pass over of what you drew. It is in the tool bar, or press R.",
     "بتمسح الحتة اللي بتعدّي عليها بس من اللي رسمته. مكانها في شريط الأدوات، أو حرف R."),
    ("1.12.0", "save", "", "You see it being saved", "الحفظ بقى باين", "A small bar beside the zoom box while it saves, then \"Saved\" in green.",
     "شريط صغير جنب الزوم طول ما الملف بيتحفظ، وبعده \"اتحفظ\" بالأخضر."),
    ("1.12.0", "click", "", "Right click on files", "كليك يمين على الملفات", "Select files in a folder, right click, then Waraqa: merge, convert, shrink or print. On Windows 11 hold Shift.",
     "علّم على الملفات في الفولدر، كليك يمين، وبعدين ورقة: ادمج، حوّل، صغّر أو اطبع. في ويندوز 11 دوس معاها Shift."),
    ("1.14.0", "line", "", "Everything in line", "كله على خط واحد", "Move a picture: a line shows when it is in line with the others. Pull a side to change only its width or height.",
     "حرّك الصورة، وهيظهر خط لما تبقى مظبوطة مع اللي جنبها. ومن الجنب تكبّر العرض أو الطول لوحده."),
]
FIRST = "1.10.0"                                         # copies from before this window existed are told what came since then


def news(since):
    return [n for n in NEWS[::-1] if number(n[0]) > number(since)]


def due(s):
    """What this start should show: "tour" for a new user, the news for one who has just updated, else nothing. Asked once a start, before anything else is written to the settings."""
    seen = str(s.value("seen", "") or "")
    if not seen and (set(s.allKeys()) <= {"lang"} or str(s.value("newcomer", "")) == "1"):
        s.setValue("newcomer", "1")                      # until it was shown: the first start may have been an order from the right-click menu
        return "tour"
    return news(seen or FIRST) if number(seen or FIRST) < number(VERSION) else None


def told(s, what):
    """Remember it, and which tools are new to this user."""
    s.setValue("seen", VERSION)
    s.remove("newcomer")
    if what and what != "tour":
        s.setValue("fresh", " ".join(dict.fromkeys(fresh(s) + [n[2] for n in what if n[2]])))


def fresh(s):
    return str(s.value("fresh", "") or "").split()


class Scene(QWidget):
    def __init__(self, still):
        super().__init__()
        self.still, self.name, self.t0 = still, "open", 0
        self.setFixedSize(px(W), px(H))
        self.beat = QTimer(self, interval=25)
        self.beat.timeout.connect(self.update)

    def play(self, name):
        self.name, self.t0 = name, time.perf_counter()
        self.still or self.beat.start()
        self.update()

    def hideEvent(self, e):
        self.beat.stop()

    def at(self):
        _, long, best = SCENES[self.name]
        return best if self.still else (time.perf_counter() - self.t0) % long

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing | QPainter.SmoothPixmapTransform)
        p.scale(self.width() / W, self.height() / H)
        p.fillRect(QRectF(0, 0, W, H), QColor(theme.C["raised"]))
        p.setLayoutDirection(Qt.LayoutDirectionAuto)
        t, long = self.at(), SCENES[self.name][1]
        SCENES[self.name][0](p, t)
        if not self.still:                               # a soft join between the end and the start
            k = max(1 - t / .25, 1 - (long - t) / .25, 0)
            if k > 0:
                c = QColor(theme.C["raised"])
                c.setAlphaF(min(1, k))
                p.fillRect(QRectF(0, 0, W, H), c)


class Dots(QWidget):
    def __init__(self, n):
        super().__init__()
        self.n, self.i = n, 0
        self.setFixedSize(px(16) * n, px(12))

    def set(self, i):
        self.i = i
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(Qt.NoPen)
        for k in range(self.n):
            j = self.n - 1 - k if theme.LANG == "ar" else k
            p.setBrush(QColor(theme.C["accent" if k == self.i else "line"]))
            r = px(4) if k == self.i else px(3)
            p.drawEllipse(QPointF(px(16) * (j + .5), self.height() / 2), r, r)


class Tour(QDialog):
    """One thing at a time: a moving picture, its name, one line. Never in the way of work: it can be closed at any moment and the program behind it goes on."""

    def __init__(self, main, what="tour"):
        super().__init__(main)
        self.main, self.first = main, what == "tour"
        self.cards = [(s, "", T(a, b), T(c, d)) for s, a, b, c, d in TOUR] if self.first else [(s, k, T(a, b), T(c, d)) for _, s, k, a, b, c, d in what]
        self.setAttribute(Qt.WA_DeleteOnClose)
        self.setWindowTitle(T("A quick tour", "جولة سريعة") if self.first else T("What is new", "إيه الجديد"))
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, px(18))
        v.setSpacing(0)
        self.pic = Scene(main.settings.value("motion", "1") != "1")
        v.addWidget(self.pic)
        b = QVBoxLayout()
        b.setContentsMargins(px(26), px(16), px(26), 0)
        b.setSpacing(px(6))
        v.addLayout(b)
        self.t = QLabel()
        self.t.setProperty("big", "1")
        b.addWidget(self.t)
        self.l = QLabel()
        self.l.setWordWrap(True)
        self.l.setAlignment(Qt.AlignTop | (Qt.AlignRight | Qt.AlignAbsolute if theme.LANG == "ar" else Qt.AlignLeft))
        self.l.setFixedWidth(px(W - 52))
        self.l.setMinimumHeight(px(50))
        b.addWidget(self.l)
        r = QHBoxLayout()
        r.setSpacing(px(8))
        self.skip = QPushButton(T("Skip", "تخطّي"))
        self.skip.clicked.connect(self.close)
        self.all = QPushButton(T("The whole tour", "الجولة كلها"))
        self.all.clicked.connect(self.whole)
        self.all.setVisible(not self.first)
        self.skip.setVisible(self.first)
        self.back = QPushButton(T("Back", "رجوع"))
        self.back.clicked.connect(lambda: self.show_(self.i - 1))
        self.next = QPushButton()
        self.next.setProperty("primary", "1")
        self.next.setDefault(True)
        self.next.clicked.connect(self.on)
        self.dots = Dots(len(self.cards))
        r.addWidget(self.skip)
        r.addWidget(self.all)
        r.addStretch()
        r.addWidget(self.dots)
        r.addStretch()
        r.addWidget(self.back)
        r.addWidget(self.next)
        b.addSpacing(px(8))
        b.addLayout(r)
        self.i = 0
        self.show_(0)
        self.layout().setSizeConstraint(QVBoxLayout.SetFixedSize)
        theme.dark_caption(self)

    def show_(self, i):
        self.i = max(0, min(len(self.cards) - 1, i))
        s, _, title, text = self.cards[self.i]
        self.pic.play(s)
        self.t.setText(title)
        self.l.setText(text)
        self.dots.set(self.i)
        self.dots.setVisible(len(self.cards) > 1)
        self.back.setVisible(self.i > 0)
        last = self.i == len(self.cards) - 1
        self.next.setText((T("Start", "يلا نبدأ") if self.first else T("Done", "تمام")) if last else T("Next", "التالي"))

    def on(self):
        self.close() if self.i == len(self.cards) - 1 else self.show_(self.i + 1)

    def whole(self):
        self.close()
        show(self.main, "tour")

    def keyPressEvent(self, e):
        d = {Qt.Key_Right: 1, Qt.Key_Left: -1}.get(e.key(), 0) * (-1 if theme.LANG == "ar" else 1)
        if d:
            return self.show_(self.i + d)
        super().keyPressEvent(e)


def close(main):
    old = getattr(main, "tour_", None)
    if old is not None:
        try:
            old.close()
        except RuntimeError:                             # already gone
            pass


def show(main, what="tour"):
    close(main)
    d = main.tour_ = Tour(main, what)
    d.adjustSize()
    d.move(main.geometry().center() - d.rect().center())
    d.show()
    return d


class New(QWidget):
    """The dot on a tool that came with an update. It goes once the tool has been used."""

    def __init__(self, b):
        super().__init__(b)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        n = px(11)
        self.setFixedSize(n, n)
        b.setToolTip(T("New: ", "جديد: ") + b.toolTip())
        b.installEventFilter(self)
        self.put(b)
        self.show()

    def put(self, b):
        self.move(b.width() - self.width() - 1, 1)
        self.raise_()

    def eventFilter(self, b, e):
        if e.type() == e.Type.Resize:
            self.put(b)
        return False

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(theme.C["card"]), 1.5))
        p.setBrush(QColor("#FF5A5F"))
        p.drawEllipse(QRectF(1, 1, self.width() - 2, self.height() - 2))
