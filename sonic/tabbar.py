"""The open files as tabs: drag one sideways to reorder, out of the bar for a window of its own, onto another window to join it."""
from PySide6.QtCore import QPoint, QRect, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QTabBar, QWidget

from . import theme
from .theme import T


class Ghost(QWidget):
    """Small picture of the page under the mouse, with one line that says what letting go will do."""

    def __init__(self, name, pic, w, h):
        super().__init__(None, Qt.ToolTip | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint | Qt.WindowTransparentForInput)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setAttribute(Qt.WA_ShowWithoutActivating)
        self.name, self.text = name, ""
        self.pic = pic
        self.pic.setDevicePixelRatio(2)
        self.setFixedSize(max(w, theme.px(190)), h + theme.px(58))

    def say(self, text):
        if text != self.text:
            self.text = text
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        box = QPainterPath()
        box.addRoundedRect(r, 12, 12)
        p.fillPath(box, QColor(theme.C["card"]))
        head, foot, m = theme.px(28), theme.px(30), theme.px(12)
        p.setFont(theme.font(12))
        p.setPen(QColor(theme.C["text"]))
        side = Qt.AlignRight if theme.LANG == "ar" else Qt.AlignLeft
        fm = p.fontMetrics()
        p.drawText(QRect(m, 0, self.width() - 2 * m, head), Qt.AlignVCenter | side | Qt.AlignAbsolute, fm.elidedText(self.name, Qt.ElideMiddle, self.width() - 2 * m))
        p.save()
        p.setClipRect(QRect(1, head, self.width() - 2, self.height() - head - foot))
        p.drawPixmap(round((self.width() - self.pic.width() / 2) / 2), head, self.pic)
        p.restore()
        p.fillRect(QRect(1, self.height() - foot, self.width() - 2, foot - theme.px(12)), QColor(theme.C["accent"]))
        low = QPainterPath()
        low.addRoundedRect(QRectF(1, self.height() - foot, self.width() - 2, foot - 1), 12, 12)
        p.fillPath(low, QColor(theme.C["accent"]))
        p.setPen(QColor(theme.C["on"]))
        p.drawText(QRect(m, self.height() - foot, self.width() - 2 * m, foot), Qt.AlignCenter, self.text)
        p.setPen(QPen(QColor(theme.C["accent"]), 1.5))
        p.drawPath(box)


class TabBar(QTabBar):
    def __init__(self, main):
        super().__init__()
        self.main, self.hold, self.ghost, self.moving = main, None, None, None

    # ---- where the mouse is ------------------------------------------------
    @staticmethod
    def strip(m):
        """The bar with the tabs, a little taller than it looks, on the screen."""
        k = theme.px(24)
        return QRect(m.topw.mapToGlobal(QPoint(0, 0)), m.topw.size()).adjusted(0, -k * 2, 0, k)

    def goal(self, g):
        """The other window that would take the tab if it were dropped here."""
        top = QApplication.topLevelAt(g)
        for m in self.main.hub.windows:
            if m is not self.main and m is top and not m.reading and (m.tab() is None or self.strip(m).contains(g)):
                return m
        return None

    # ---- mouse ---------------------------------------------------------------
    def mousePressEvent(self, e):
        super().mousePressEvent(e)
        if e.button() == Qt.LeftButton:
            i = self.tabAt(e.position().toPoint())
            self.hold = (self.main.docs[i], e.globalPosition().toPoint()) if i >= 0 else None

    def mouseMoveEvent(self, e):
        if not self.hold or not e.buttons() & Qt.LeftButton:
            return super().mouseMoveEvent(e)
        t, start = self.hold
        g = e.globalPosition().toPoint()
        if self.moving is None:
            if (g - start).manhattanLength() < QApplication.startDragDistance():
                return
            if t not in self.main.docs:
                self.hold = None
                return
            self.moving = t
            self.grabKeyboard()                      # Esc puts it back
        if self.strip(self.main).contains(g):
            self.ghost and self.ghost.hide()
            return self.slide(t, self.mapFromGlobal(g).x())
        if not self.ghost:
            w, h = theme.px(250), theme.px(170)
            self.ghost = Ghost(t.name, t.view.viewport().grab().scaled(w * 2, h * 2, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation), w, h)
        m = self.goal(g)
        self.ghost.say(T("Drop to join this window", "سيبه ينضم للشباك ده") if m else
                       T("Drop to open in its own window", "سيبه يفتح في شباك لوحده") if len(self.main.docs) > 1 else T("Drop to move the window here", "سيبه يتنقل الشباك هنا"))
        self.ghost.move(g + QPoint(theme.px(14), theme.px(14)))
        self.ghost.show()

    def slide(self, t, x):
        """Reorder. The neighbour gives way only when the tab will really be under the mouse afterwards, so nothing flickers."""
        i = self.main.docs.index(t)
        j = self.tabAt(QPoint(max(1, min(self.width() - 2, x)), self.height() // 2))
        if j < 0 or j == i:
            return
        r, w = self.tabRect(j), self.tabRect(i).width()
        if x > r.right() - w if r.x() > self.tabRect(i).x() else x < r.left() + w:
            self.main.reorder(i, j)

    def mouseReleaseEvent(self, e):
        super().mouseReleaseEvent(e)
        if e.button() != Qt.LeftButton:
            return
        t, g = self.moving, e.globalPosition().toPoint()
        out = self.ghost is not None and self.ghost.isVisible()
        self.let_go()
        if t and out:
            m = self.goal(g)
            QTimer.singleShot(0, lambda: self.main.send(t, m, g))

    def let_go(self):
        if self.moving:
            self.releaseKeyboard()
        if self.ghost:
            self.ghost.hide()
            self.ghost.deleteLater()
        self.hold = self.ghost = self.moving = None

    def keyPressEvent(self, e):
        if self.moving and e.key() == Qt.Key_Escape:
            return self.let_go()
        super().keyPressEvent(e)

    def hideEvent(self, e):
        self.let_go()
        super().hideEvent(e)

    def contextMenuEvent(self, e):
        i = self.tabAt(e.pos())
        if i < 0:
            return
        self.menu(self.main.docs[i]).exec(e.globalPos())

    def menu(self, t):
        w, m = self.main, QMenu(self)
        a = m.addAction(theme.icon("popout"), T("Open in its own window", "افتحه في شباك لوحده"), lambda: w.send(t))
        a.setEnabled(len(w.docs) > 1)
        for o in w.hub.windows:
            if o is not w:
                n = o.tab().name if o.tab() else T("empty window", "شباك فاضي")
                m.addAction(theme.icon("merge"), T("Move next to: ", "انقله جنب: ") + n, lambda o=o: w.send(t, o))
        m.addSeparator()
        m.addAction(theme.icon("close"), T("Close", "اقفل"), lambda: t in w.docs and w.close_tab(w.docs.index(t)))
        return m
