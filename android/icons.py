"""Draws the app's icons: the line icons as vector files, the launcher icon and the logo from the desktop program's own drawing."""
import os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.dirname(HERE))
I = dict(
    open="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z", back="M15 5l-7 7 7 7", search="M11 4a7 7 0 1 0 0 14a7 7 0 1 0 0-14z M16.2 16.2L20.5 20.5",
    share="M12 15V4 M8 7.5L12 3.5l4 4 M5 12v6a2 2 0 0 0 2 2h10a2 2 0 0 0 2-2v-6", more="M12 5.5v.01 M12 12v.01 M12 18.5v.01",
    read="M12 6.5C10 5 7 4.5 3.5 5v13c3.5-.5 6.5 0 8.5 1.5 2-1.5 5-2 8.5-1.5V5C17 4.500 14 5 12 6.500z M12 6.500v13", mark="M4 20l1-4.500L16.500 4a2.100 2.100 0 0 1 3 0l.5.5a2.100 2.100 0 0 1 0 3L8.500 19z M14.500 6l3.500 3.500",
    snip="M7 3v14h14 M3 7h14v14", hl="M9 14l-3 3v2h4l2-2 M9 14l7.500-9 3.500 3-8 9z M4 22h16", underline="M7 4v7a5 5 0 0 0 10 0V4 M5 20.500h14",
    strike="M5 12h14 M16.500 7.500C16 5.500 14 4.500 12 4.500c-2.500 0-4.500 1.300-4.500 3.500 0 1.600 1 2.600 2.500 3.200 M7.500 16c.5 2.300 2.300 3.500 4.700 3.500 2.600 0 4.600-1.400 4.600-3.700 0-.9-.2-1.500-.6-2",
    pen="M3 17c3-8 5-10 6.500-9S8 15 10 15s3.500-6 5.500-6-.5 6 1.500 6 2.500-2 4-3", rect="M4 6h16v12H4z", oval="M12 5.500c5 0 8.500 2.900 8.500 6.500s-3.500 6.500-8.500 6.500S3.500 15.600 3.500 12 7 5.500 12 5.500z",
    line="M5 19L19 5", arrow="M5 19L19 5 M10 5h9v9", cloud="M7 18a4 4 0 0 1-.5-8 5.500 5.500 0 0 1 10.600-1.300A4.700 4.700 0 0 1 17 18z", text="M5 7V5h14v2 M12 5v14 M9.500 19h5",
    note="M4 5h16v11h-9l-4 4v-4H4z", sign="M3 20h18 M4 15c3-9 6-10 6.500-8S6 17 8 17s3-4 4.500-4 .5 3 2 3 2-2 5-2", undo="M8 5L4 9l4 4 M4 9h10a5.500 5.500 0 0 1 0 11H9", redo="M16 5l4 4-4 4 M20 9H10a5.500 5.500 0 0 0 0 11h5",
    check="M5 12.500l4.500 4.500L19 7", close="M6 6l12 12 M18 6L6 18", play="M8 5l11 7-11 7z", pause="M9 5v14 M15 5v14", plus="M12 5v14 M5 12h14", minus="M5 12h14", ruler="M5 5h14 M5 19h14 M3 10h18v4H3z",
    up="M6 15l6-6 6 6", down="M6 9l6 6 6-6", trash="M4 7h16 M9 7V4h6v3 M6 7l1 13h10l1-13 M10 11v5 M14 11v5", save="M5 4h11l3 3v13H5z M8 4v5h7V4 M8 20v-6h8v6", print="M7 9V4h10v5 M7 17H4V9h16v8h-3 M7 14h10v6H7z",
    image="M4 5h16v14H4z M4 16l5-5 4 4 2-2 5 5 M15.500 9v.01", rotate="M19 12a7 7 0 1 1-2-5 M17.500 3v4.500H13", page="M6 3h8l4 4v14H6z M14 3v4h4", copy="M9 9h11v11H9z M15 9V4H4v11h5",
    edit="M4 6V4h11v2 M9.500 4v13 M7.500 17h4 M13 20l1-3.500 5.500-5.500 2.500 2.500-5.500 5.500z", move="M12 3v18 M3 12h18 M9 6l3-3 3 3 M9 18l3 3 3-3 M6 9l-3 3 3 3 M18 9l3 3-3 3", erase="M8.500 20l-5-5 10-11 7 6.500-8.500 9.500z M8.500 9.500l7 6.500 M8.500 20H21",
    measure="M3 8h18v8H3z M7 8v3 M11 8v4 M15 8v3 M19 8v0", crop="M7 2v15h15 M2 7h15v15", pages="M4 4h7v7H4z M13 4h7v7h-7z M4 13h7v7H4z M13 13h7v7h-7z", lock="M6 11h12v9H6z M8.500 11V8a3.500 3.500 0 0 1 7 0v3 M12 14.500v2",
    number="M6 3h12v18H6z M10.500 16l1.500-1.300V18", stamp="M5 20L19 4 M4 9l5-5 M15 20l5-5", list="M9 6h11 M9 12h11 M9 18h11 M4.500 6v.01 M4.500 12v.01 M4.500 18v.01", flat="M12 4l9 4.500-9 4.500-9-4.500z M3 13l9 4.500 9-4.500", views="M4 4h7v16H4z M13 4h7v16h-7z",
    words="M6 3h8l4 4v14H6z M9 11h6 M9 14h6 M9 17h4", add="M6 3h8l4 4v14H6z M12 10v7 M8.500 13.500h7", apart="M4 4h9v12H4z M16 12h5 M18.500 9.500L21 12l-2.500 2.500 M7 20h9", all="M4 7l3 3 4-5 M4 16l3 3 4-5 M14 8h6 M14 17h6", get="M12 4v11 M8 11.500l4 4 4-4 M5 19.500h14",
    moon="M20 14.500A8.500 8.500 0 1 1 9.500 4a7 7 0 0 0 10.500 10.500z")
for n, d in I.items():
    with open(f"{HERE}/res/drawable/ic_{n}.xml", "w", encoding="utf8") as f:
        f.write(f'<vector xmlns:android="http://schemas.android.com/apk/res/android" android:width="24dp" android:height="24dp" android:viewportWidth="24" android:viewportHeight="24"><path android:pathData="{d}" android:strokeColor="#FFFFFFFF" '
                f'android:strokeWidth="{2.8 if n == "more" else 1.8}" android:strokeLineCap="round" android:strokeLineJoin="round"{" android:fillColor=" + chr(34) + "#FFFFFFFF" + chr(34) if n == "play" else ""}/></vector>')
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QGuiApplication, QImage, QPainter, QPainterPath, QPainterPathStroker
app = QGuiApplication([]) ; from sonic import theme
theme.logo(384, 1.0).save(f"{HERE}/res/mipmap-xxxhdpi/logo.png")
im = QImage(432, 432, QImage.Format_ARGB32_Premultiplied); im.fill(0)             # 108 units; launchers show the middle 72, always at least the middle 66
p = QPainter(im); p.setRenderHint(QPainter.Antialiasing); p.scale(4, 4); p.setPen(Qt.NoPen)
line = QPainterPath(); line.addEllipse(QRectF(26, 20, 19, 19)); line.moveTo(45, 29.5); line.cubicTo(45, 53, 24, 59, 11.5, 48)
s = QPainterPathStroker(); s.setWidth(9); s.setCapStyle(Qt.RoundCap); s.setJoinStyle(Qt.RoundJoin)
p.setBrush(QColor("#FFFFFF")); p.drawPath(theme._fit(s.createStroke(line).simplified(), QRectF(33, 27, 42, 38)))
p.setBrush(QColor("#FFD23F")); p.drawRoundedRect(QRectF(37, 69, 34, 12.5), 3.4, 3.4)
f = QFont("Segoe UI"); f.setPixelSize(100); f.setWeight(QFont.Black); t = QPainterPath(); t.addText(0, 0, f, "PDF")
p.setBrush(QColor("#2A0F63")); p.drawPath(theme._fit(t, QRectF(39, 71.45, 30, 7.6))); p.end(); im.save(f"{HERE}/res/mipmap-xxxhdpi/icon_front.png")
