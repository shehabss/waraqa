"""Look and language."""
import sys

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QPolygonF, QColor, QCursor, QFont, QFontDatabase, QIcon, QLinearGradient, QPainter, QPainterPath, QPainterPathStroker, QPen, QPixmap, QTransform

LANG = "ar"
LOGO_SIZES = (16, 20, 24, 28, 32, 36, 40, 48, 64, 128, 256)
DARK = dict(canvas="#0B0E13", bar="#11151C", card="#181D26", raised="#222936", line="#29303D", text="#E9EDF5",
            dim="#8D97A9", accent="#2FD3EE", on="#04212A", soft="#143642", danger="#FF6B6B", shadow="#05070A")
LIGHT = dict(canvas="#E4E8EE", bar="#FFFFFF", card="#FFFFFF", raised="#EEF2F7", line="#D9DFE8", text="#141A24",
             dim="#647084", accent="#0A84B4", on="#FFFFFF", soft="#D8EEF7", danger="#D63B3B", shadow="#B9C1CD")
NAVY = dict(canvas="#0A1226", bar="#0F1A33", card="#152343", raised="#1E3059", line="#2A3F6E", text="#EAF0FF",
            dim="#93A5CC", danger="#FF7A7A", shadow="#050A16")
GRAPHITE = dict(canvas="#1E1F22", bar="#26282C", card="#2E3035", raised="#3A3D43", line="#484B52", text="#F0F0F2",
                dim="#A3A6AD", danger="#FF7070", shadow="#141517")
SAND = dict(canvas="#E7E0D4", bar="#FBF8F2", card="#FFFDF9", raised="#F1EBDF", line="#DDD3C2", text="#2B2620",
            dim="#7A6F60", danger="#C0392B", shadow="#C4B9A6")
THEMES = [("dark", "Dark", "غامق", DARK), ("navy", "Navy", "كحلي", NAVY), ("graphite", "Graphite", "رمادي", GRAPHITE),
          ("light", "Light", "فاتح", LIGHT), ("sand", "Sand", "رملي", SAND)]
# With a coloured sheet the bars take its colours too. Every layer is a clear step from the next, for screens with weak contrast.
SKINS = dict(
    cream=dict(canvas="#DCCAA6", bar="#EADBBB", card="#E8D7B3", raised="#DAC59A", line="#B0966A", text="#2A2016", dim="#6B5A40", danger="#B0301F", shadow="#B0966A"),
    grey=dict(canvas="#AEB2B6", bar="#C4C8CB", card="#C0C5C9", raised="#AEB4B9", line="#83898F", text="#17181A", dim="#474D54", danger="#A82A2A", shadow="#83898F"),
    night=dict(canvas="#101115", bar="#2D3037", card="#383C45", raised="#494E59", line="#646B78", text="#F0EEE8", dim="#B7BCC6", danger="#FF8080", shadow="#4A4E57"),
    black=dict(canvas="#202226", bar="#26282C", card="#303339", raised="#42464E", line="#626771", text="#E6E2D9", dim="#ADB0B7", danger="#FF7A7A", shadow="#50545C"))
# (on dark themes, on light themes)
ACCENTS = [("#2FD3EE", "#0A84B4"), ("#5B9BFF", "#2563EB"), ("#A78BFA", "#6D4AE0"), ("#3DDC97", "#12875A"),
           ("#FFA24C", "#B85A00"), ("#FF7A9C", "#C92C5C")]
SIZES = [(.85, "Small", "صغير"), (1.0, "Normal", "عادي"), (1.2, "Large", "كبير"), (1.45, "Extra large (4K)", "كبير جدًا (4K)")]
C = dict(DARK)
U = 1.0          # interface size


def px(n):
    return max(1, round(n * U))


def is_dark():
    return QColor(C["bar"]).lightness() < 128


def _mix(a, b, k):
    a, b = QColor(a), QColor(b)
    return QColor(*(round(x + (y - x) * k) for x, y in zip(a.getRgb()[:3], b.getRgb()[:3]))).name()


def apply(name="dark", accent=0, size=1.0, paper="white"):
    global U
    C.update(SKINS.get(paper) or next((t[3] for t in THEMES if t[0] == name), DARK))
    dark = is_dark()
    acc = ACCENTS[accent if 0 <= accent < len(ACCENTS) else 0][0 if dark else 1]
    C.update(accent=acc, on="#07141A" if dark else "#FFFFFF", soft=_mix(C["bar"], acc, .24 if dark else .16), strong=_mix(C["dim"], C["text"], .55))
    U = min(1.6, max(.8, size))

I = dict(open="\ue8b7", save="\ue74e", saveas="\ue792", print="\ue749", undo="\ue7a7", redo="\ue7a6", edit="\ue70f",
         trash="\ue74d", zin="\ue8a3", zout="\ue71f", search="\ue721", rotate="\ue7ad", hl="\ue7e6", image="\ue91b",
         text="\ue8d2", rub="\ue75c", pen="\ue76d", hand="\ued5f", select="\ue8b0", note="\ue90a", gear="\ue713",
         more="\ue712", plus="\ue710", snip="\ue8c6", copy="\ue8c8", page="\ue7c3", box="\ue739", circle="\uea3a",
         sign="\uee56", swap="\ue8ab", popout="\ue8a7", crop="\ue7a8", layers="\ue81e", list="\ue8fd", lock="\ue72e", unlock="\ue785",
         bold="\ue8dd", italic="\ue8db", grid="\ue8a9", fit="\ue9a6", width="\ue740", left="\ue76b", right="\ue76c",
         down="\ue70d", up="\ue70e", close="\ue711", check="\ue73e", warn="\ue7ba", info="\ue946", ruler="\uecc6",
         cloud="\ue753", editline="\ue8ac", sun="\ue706", moon="\ue708", bolt="\ue945", globe="\ue774",
         export="\uf413", compress="\ue73f", merge="\ue97c", split="\ue8de", stamp="\ue8ec", numbers="\ue8a4",
         flatten="\uea99", txt="\ue8a5", scan="\ue8fe", arrow="\uedfb", line="\ue738", underline="\ue8dc", strike="\uede0",
         compare="\ue8cb", panel="\ue8a0", file="\ue8a5", picture="\ueb9f", move="\ue7c2", read="\ue736", paper="\ue793", play="\ue768", pause="\ue769", minus="\ue738")


def T(en, ar):
    return ar if LANG == "ar" else en


def font(px=13, weight=QFont.Normal):
    f = QFont()
    f.setFamilies(["Dubai", "Segoe UI Variable Text", "Segoe UI"])
    f.setPixelSize(max(9, round(px * U)))
    f.setWeight(weight)
    f.setStyleStrategy(QFont.NoFontMerging)
    return f


def ring(d, dpr=1.0):
    """The eraser as a mouse pointer: a circle seen on light and on dark paper."""
    n = d + 4
    pm = QPixmap(round(n * dpr), round(n * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(255, 255, 255, 60))
    p.setPen(QPen(QColor(255, 255, 255, 230), 3))
    p.drawEllipse(QRectF(2, 2, d, d))
    p.setBrush(Qt.NoBrush)
    p.setPen(QPen(QColor(20, 24, 30), 1.2))
    p.drawEllipse(QRectF(2, 2, d, d))
    p.end()
    return QCursor(pm, round(n / 2), round(n / 2))


def icon_pix(name, size=18, color=None, dpr=2.0):
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHints(QPainter.Antialiasing | QPainter.TextAntialiasing)
    col = QColor(color or C["text"])
    if name == "hand":
        pen = QPen(col, 1.75, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.scale(size / 24, size / 24)
        h = QPainterPath()
        h.moveTo(7, 15)
        h.lineTo(5.2, 13.2)
        h.cubicTo(4.3, 12.4, 3.1, 12.4, 2.4, 13.2)
        h.cubicTo(1.7, 14, 1.8, 15.2, 2.4, 16)
        h.lineTo(6, 19.6)
        h.cubicTo(7.5, 21.2, 9.2, 22, 12, 22)
        h.lineTo(14, 22)
        h.cubicTo(18.4, 22, 22, 18.4, 22, 14)
        h.lineTo(22, 8)
        h.cubicTo(22, 5.4, 18, 5.4, 18, 8)
        for x, top, start in ((18, 6, 11), (14, 4, 10), (10, 6, 10.5)):
            h.moveTo(x, start)
            h.lineTo(x, top)
            h.cubicTo(x, top - 2.65, x - 4, top - 2.65, x - 4, top)
            h.lineTo(x - 4, 14 if x == 10 else 6)
        p.drawPath(h)
    elif name == "ruler":                                # one bright line between dim ones
        p.scale(size / 24, size / 24)
        for y, w, a in ((4.5, 1.7, 110), (12, 3.4, 255), (19.5, 1.7, 110)):
            k = QColor(col)
            k.setAlpha(a)
            p.setPen(QPen(k, w, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(_pt(3.5, y), _pt(20.5, y))
    elif name == "marker":                               # a broad stroke that goes where the hand goes
        p.scale(size / 24, size / 24)
        h = QPainterPath()
        h.moveTo(3, 17)
        h.cubicTo(6, 5, 10, 5, 12, 12)
        h.cubicTo(14, 19, 18, 19, 21, 7)
        p.setPen(QPen(col, 5, Qt.SolidLine, Qt.FlatCap, Qt.RoundJoin))
        p.drawPath(h)
    elif name == "erase":                                # take out what is inside the box
        p.scale(size / 24, size / 24)
        k = QPen(col, 1.7, Qt.CustomDashLine, Qt.FlatCap, Qt.MiterJoin)
        k.setDashPattern([2.6, 1.9])
        p.setPen(k)
        p.drawRect(QRectF(3, 3, 18, 18))
        p.setPen(QPen(col, 1.9, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(_pt(8.5, 8.5), _pt(15.5, 15.5))
        p.drawLine(_pt(15.5, 8.5), _pt(8.5, 15.5))
    elif name.startswith("flow_"):                       # little sheets: how pages lie on the screen
        p.setPen(QPen(col, 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.scale(size / 24, size / 24)
        if name in ("flow_single", "flow_two"):
            for x, w in ([(5.5, 13)] if name == "flow_single" else [(2.5, 8.8), (12.7, 8.8)]):
                p.drawRoundedRect(QRectF(x, 4, w, 16), 1.6, 1.6)
        else:                                            # cut at the top and bottom: it goes on
            for x, w in ([(5.5, 13)] if name == "flow_scroll" else [(2.5, 8.8), (12.7, 8.8)]):
                a = QPainterPath()
                a.moveTo(x, 2)
                a.lineTo(x, 9.6)
                a.lineTo(x + w, 9.6)
                a.lineTo(x + w, 2)
                a.moveTo(x, 22)
                a.lineTo(x, 14.4)
                a.lineTo(x + w, 14.4)
                a.lineTo(x + w, 22)
                p.drawPath(a)
    elif name in ("arrow", "line"):
        pen = p.pen()
        pen.setColor(col)
        pen.setWidthF(size * .075)
        pen.setCapStyle(Qt.RoundCap)
        p.setPen(pen)
        a, b = size * .17, size * .83
        p.drawLine(QRectF(a, a, 1, 1).topLeft() * 0 + _pt(a, b), _pt(b, a))
        if name == "arrow":
            p.drawLine(_pt(b, a), _pt(b - size * .36, a))
            p.drawLine(_pt(b, a), _pt(b, a + size * .36))
    else:
        f = QFont()
        f.setFamily("Segoe Fluent Icons" if sys.getwindowsversion().build >= 22000 else "Segoe MDL2 Assets")
        f.setStyleStrategy(QFont.NoFontMerging)          # skips a slow search through every installed font
        f.setPixelSize(size)
        p.setFont(f)
        p.setPen(col)
        p.drawText(QRectF(0, 0, size, size), Qt.AlignCenter, I[name])
    p.end()
    return pm


def _pt(x, y):
    from PySide6.QtCore import QPointF
    return QPointF(x, y)


def icon(name, size=18, color=None):
    ic = QIcon(icon_pix(name, size, color))
    ic.addPixmap(icon_pix(name, size, C["line"] if color is None else color), QIcon.Disabled)
    return ic


def _fit(path, box):
    r = path.boundingRect()
    k = min(box.width() / r.width(), box.height() / r.height())
    t = QTransform()
    t.translate(box.center().x(), box.center().y())
    t.scale(k, k)
    t.translate(-r.center().x(), -r.center().y())
    return t.map(path)


def logo(size=64, dpr=2.0):
    """A violet page with a turned corner and the big white waw that starts "waraqa" (a sheet of paper).
    From 64 pixels up it also carries a PDF label; below that only what can be seen on the taskbar stays."""
    pm = QPixmap(int(size * dpr), int(size * dpr))
    pm.setDevicePixelRatio(dpr)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    p.scale(size / 64, size / 64)
    p.setPen(Qt.NoPen)
    label = size * dpr >= 64
    left, right, cut = (7, 59, 15) if label else (3, 61, 15)
    page = QPainterPath()
    page.addRoundedRect(QRectF(left, 1, right - left, 62), 9, 9)
    corner = QPainterPath()
    corner.addPolygon(QPolygonF([QPointF(right - cut, 0), QPointF(right + 1, 0), QPointF(right + 1, 1 + cut), QPointF(right, 1 + cut), QPointF(right - cut, 1)]))
    corner.closeSubpath()
    bg = QLinearGradient(8, 0, 48, 64)
    bg.setColorAt(0, QColor("#9B6BFF"))
    bg.setColorAt(1, QColor("#6A2BE0"))
    p.setBrush(bg)
    p.drawPath(page - corner)
    fold = QPainterPath()
    fold.moveTo(right - cut, 1)
    fold.lineTo(right - cut, 1 + cut - 4)
    fold.quadTo(right - cut, 1 + cut, right - cut + 4, 1 + cut)
    fold.lineTo(right, 1 + cut)
    fold.closeSubpath()
    p.setBrush(QColor("#FFD23F"))
    p.drawPath(fold)
    line = QPainterPath()                                # the waw: a round head and a long tail that swings up again
    line.addEllipse(QRectF(26, 20, 19, 19))
    line.moveTo(45, 29.5)
    line.cubicTo(45, 53, 24, 59, 11.5, 48)
    pen = QPainterPathStroker()
    pen.setWidth(9)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setBrush(QColor("#FFFFFF"))
    p.drawPath(_fit(pen.createStroke(line).simplified(), QRectF(10.5, 12, 38, 33.5) if label else QRectF(8, 14, 47, 45)))
    if label:
        p.setBrush(QColor("#FFD23F"))
        p.drawRoundedRect(QRectF(2, 47.5, 34, 12.5), 3.4, 3.4)
        f = QFont("Segoe UI")
        f.setPixelSize(100)
        f.setWeight(QFont.Black)
        t = QPainterPath()
        t.addText(0, 0, f, "PDF")
        p.setBrush(QColor("#2A0F63"))
        p.drawPath(_fit(t, QRectF(4, 49.95, 30, 7.6)))
    p.end()
    return pm


def logo_icon():
    """Each size drawn on its own, so the taskbar never gets a shrunk copy of the big one."""
    ic = QIcon()
    for n in LOGO_SIZES:
        ic.addPixmap(logo(n, 1.0))
    return ic


def qss():
    import os
    import tempfile

    from . import NAME
    c = C
    down = tick = ""
    d = os.path.join(os.environ.get("APPDATA", tempfile.gettempdir()), NAME)
    os.makedirs(d, exist_ok=True)
    tag = (c["bar"] + c["on"]).replace("#", "")
    down, tick = os.path.join(d, f"down{tag}.png"), os.path.join(d, f"tick{tag}.png")
    icon_pix("down", 10, c["dim"], 1.0).save(down)
    icon_pix("check", 13, c["on"], 1.0).save(tick)
    down, tick = down.replace("\\", "/"), tick.replace("\\", "/")
    css = f"""
* {{ font-family: "Dubai","Segoe UI Variable Text","Segoe UI"; font-size: 14px; color: {c['text']}; outline: 0; }}
QMainWindow, #home, #root {{ background: {c['canvas']}; }}
#top {{ background: {c['bar']}; border-bottom: 1px solid {c['line']}; }}
#side {{ background: {c['bar']}; }}
#top[slim="1"] {{ border-bottom: 0; }}
#ribbon {{ background: {c['bar']}; border-bottom: 1px solid {c['line']}; }}
#ribbon QToolButton {{ border-radius: 7px; padding: 4px 6px; font-size: 14px; font-weight: 500; }}
#ribbon QToolButton:disabled {{ color: {c['line']}; }}
#ribbon QToolButton[cat="1"] {{ color: {c['strong']}; padding: 4px 9px; }}
#ribbon QToolButton[cat="1"]:hover {{ color: {c['text']}; }}
#ribbon QToolButton[cat="1"]:checked {{ color: {c['accent']}; background: transparent; font-weight: 700; }}
#rline {{ border: 0; background: qlineargradient(x1:0, y1:0, x2:1, y2:0, stop:0 transparent, stop:0.44 transparent, stop:0.45 {c['line']}, stop:0.56 {c['line']}, stop:0.57 transparent, stop:1 transparent); }}
QToolButton {{ background: transparent; border: 0; border-radius: 9px; padding: 6px; }}
QToolButton:hover {{ background: {c['raised']}; }}
QToolButton:checked {{ background: {c['soft']}; }}
QToolButton:focus {{ border: 1px solid {c['accent']}; }}
QToolButton::menu-indicator {{ image: none; }}
#dock, #caps, #zoom, #find, #toast, #palette {{ background: {c['card']}; border: 1px solid {c['line']}; border-radius: 16px; }}
#caps, #zoom, #find, #toast {{ border-radius: 13px; }}
#dock QToolButton {{ border-radius: 11px; padding: 9px; }}
#dock QToolButton:checked {{ background: {c['accent']}; }}
QLabel[dim="1"] {{ color: {c['dim']}; }}
QLabel[big="1"] {{ font-size: 21px; font-weight: 600; }}
QTabBar {{ background: transparent; border: 0; }}
QTabBar::tab {{ background: transparent; color: {c['dim']}; padding: 6px 14px; margin: 5px 2px; border-radius: 9px; max-width: 220px; }}
QTabBar::tab:selected {{ background: {c['raised']}; color: {c['text']}; }}
QTabBar::tab:hover {{ color: {c['text']}; }}
QPushButton {{ background: {c['raised']}; border: 1px solid {c['line']}; border-radius: 10px; padding: 7px 18px; min-height: 20px; }}
QPushButton:hover {{ border-color: {c['accent']}; }}
QPushButton:focus {{ border-color: {c['accent']}; }}
QPushButton[primary="1"] {{ background: {c['accent']}; color: {c['on']}; border: 0; font-weight: 600; padding: 8px 24px; }}
QPushButton[primary="1"]:hover {{ background: {QColor(c['accent']).lighter(112).name()}; }}
QPushButton[primary="1"]:disabled {{ background: {c['raised']}; color: {c['dim']}; }}
QLineEdit, QSpinBox, QDoubleSpinBox, QComboBox, QPlainTextEdit {{ background: {c['raised']}; border: 1px solid {c['line']}; border-radius: 9px;
  padding: 5px 10px; min-height: 22px; selection-background-color: {c['accent']}; selection-color: {c['on']}; }}
QLineEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus, QPlainTextEdit:focus {{ border-color: {c['accent']}; }}
QSpinBox::up-button, QSpinBox::down-button, QDoubleSpinBox::up-button, QDoubleSpinBox::down-button {{ width: 0; border: 0; }}
QComboBox::drop-down {{ border: 0; width: 26px; }}
QComboBox::down-arrow {{ image: url("{down}"); width: 10px; height: 10px; }}
QComboBox QAbstractItemView {{ background: {c['card']}; border: 1px solid {c['line']}; selection-background-color: {c['soft']}; selection-color: {c['text']}; padding: 4px; }}
QCheckBox::indicator {{ width: 17px; height: 17px; border-radius: 6px; border: 1px solid {c['dim']}; background: {c['raised']}; }}
QCheckBox::indicator:checked {{ background: {c['accent']}; border-color: {c['accent']}; image: url("{tick}"); }}
QDialog {{ background: {c['bar']}; }}
QMenu {{ background: {c['card']}; border: 1px solid {c['line']}; padding: 6px; }}
QMenu::item {{ padding: 7px 26px; border-radius: 7px; }}
QMenu::item:selected {{ background: {c['soft']}; }}
QMenu::item:disabled {{ color: {c['dim']}; }}
QMenu::separator {{ height: 1px; background: {c['line']}; margin: 5px 10px; }}
QListWidget, QListView, QTreeWidget {{ background: transparent; border: 0; }}
QListWidget::item, QTreeWidget::item {{ padding: 7px 10px; border-radius: 9px; }}
QListWidget::item:hover, QTreeWidget::item:hover {{ background: {c['raised']}; }}
QListWidget::item:selected, QTreeWidget::item:selected {{ background: {c['soft']}; color: {c['text']}; }}
QScrollBar:vertical {{ background: transparent; width: 12px; margin: 2px; }}
QScrollBar:horizontal {{ background: transparent; height: 12px; margin: 2px; }}
QScrollBar::handle {{ background: {c['line']}; border-radius: 4px; min-height: 36px; min-width: 36px; }}
QScrollBar::handle:hover {{ background: {c['dim']}; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; border: 0; width: 0; height: 0; }}
QAbstractScrollArea::corner {{ background: transparent; }}
QToolTip {{ background: {c['card']}; color: {c['text']}; border: 1px solid {c['line']}; padding: 5px 9px; }}
QProgressBar {{ background: {c['raised']}; border: 0; border-radius: 3px; max-height: 5px; }}
QProgressBar::chunk {{ background: {c['accent']}; border-radius: 3px; }}
#nav {{ background: {c['bar']}; }}
#card2 {{ background: {c['card']}; border: 1px solid {c['accent']}; border-radius: 14px; }}
#credit {{ background: {c['card']}; border: 1px solid {c['line']}; border-radius: 13px; }}
QFrame#card {{ background: {c['card']}; border: 1px solid {c['line']}; border-radius: 13px; }}
"""
    if U != 1:
        import re
        css = re.sub(r"(?<![\w#])(\d+(?:\.\d+)?)px", lambda m: m[0] if float(m[1]) <= 1 else f"{max(1, round(float(m[1]) * U))}px", css)
    return css


def dark_caption(win):
    """Tint the normal Windows title bar to match (keeps snapping and shadows)."""
    import ctypes
    try:
        h = int(win.winId())
        d = ctypes.windll.dwmapi.DwmSetWindowAttribute
        on = ctypes.c_int(int(is_dark()))
        d(h, 20, ctypes.byref(on), 4)
        q = QColor(C["bar"])
        v = ctypes.c_int(q.red() | q.green() << 8 | q.blue() << 16)
        d(h, 35, ctypes.byref(v), 4)
    except Exception:
        pass


def writing_fonts():
    fams = QFontDatabase.families()
    have = set(fams)
    best = ["Dubai", "Segoe UI", "Calibri", "Arial", "Times New Roman", "Tahoma", "Sakkal Majalla", "Bahnschrift",
            "Century Gothic", "Garamond", "Georgia", "Verdana", "Traditional Arabic", "Simplified Arabic", "Consolas"]
    return [f for f in best if f in have]
