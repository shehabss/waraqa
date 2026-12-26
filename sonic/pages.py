"""The small pages at the side: any size, dragged to a new place, into another open file or into another window."""
import json
import time
from types import SimpleNamespace

from PySide6.QtCore import QAbstractAnimation, QAbstractListModel, QEasingCurve, QItemSelection, QItemSelectionModel, QModelIndex, QPoint, QPropertyAnimation, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QAbstractItemView, QApplication, QListView, QStyle, QStyledItemDelegate

from . import theme
from .tabbar import Ghost, TabBar
from .theme import T

RATIO = 1.288                                       # tallest page shown, as height / width
SIZES = (264, 396, 594, 891)                        # widths in dots that small pages are drawn at
ROOM = 160 << 20                                    # memory for the small pages of one file


class ThumbModel(QAbstractListModel):
    def __init__(self, side):
        super().__init__()
        self.side = side

    def rowCount(self, p=QModelIndex()):
        t = self.side.tab
        return 0 if p.isValid() or not t else len(t.view.pages)

    def data(self, i, role=Qt.DisplayRole):
        return str(i.row() + 1) if role == Qt.DisplayRole else None

    def flags(self, i):
        f = super().flags(i)
        return f | Qt.ItemIsDragEnabled if i.isValid() else f


class ThumbDelegate(QStyledItemDelegate):
    def __init__(self, lst):
        super().__init__(lst)
        self.lst = lst

    def size_of(self, p):
        w = self.lst.page_w()
        k = min(w / p.w, w * RATIO / p.h)
        return p.w * k, p.h * k

    def sizeHint(self, o, i):
        return QSize(self.lst.cell(), round(self.size_of(self.lst.side.tab.view.pages[i.row()])[1]) + 40)

    def paint(self, p, o, i):
        t = self.lst.side.tab
        if not t or i.row() >= len(t.view.pages):
            return
        pg = t.view.pages[i.row()]
        C = theme.C
        sel, cur = bool(o.state & QStyle.State_Selected), i.row() == t.view.cur
        d = self.lst.drag
        p.save()
        p.setRenderHints(QPainter.Antialiasing | QPainter.SmoothPixmapTransform)
        if d and d.tab is t and pg.uid in d.uids:
            p.setOpacity(.35)                       # on its way somewhere else
        if sel:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(C["soft"]))
            p.drawRoundedRect(QRectF(o.rect).adjusted(3, 3, -3, -3), 11, 11)
        w, h = self.size_of(pg)
        r = QRectF(o.rect.center().x() - w / 2, o.rect.y() + 11, w, h)
        if cur:                                     # the page on screen: easy to find while the list runs by
            p.setPen(QPen(QColor(C["accent"]), 3.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(Qt.white)
            p.drawRoundedRect(r.adjusted(-2.5, -2.5, 2.5, 2.5), 3, 3)
        else:
            p.setPen(QPen(QColor(C["line"]), 1))
            p.setBrush(Qt.white)
            p.drawRect(r.adjusted(-1, -1, 1, 1))
        th = t.thumbs.get(pg.uid)
        if th:
            p.drawImage(r, th[1])
        f, n = theme.font(12), str(i.row() + 1)
        f.setBold(cur)
        p.setFont(f)
        low = QRectF(o.rect.x(), r.bottom() + 6, o.rect.width(), 19)
        if cur:
            wide = max(26, p.fontMetrics().horizontalAdvance(n) + 16)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(C["accent"]))
            p.drawRoundedRect(QRectF(low.center().x() - wide / 2, low.y(), wide, low.height()), 9, 9)
        p.setPen(QColor(C["on"] if cur else C["dim"]))
        p.drawText(low, Qt.AlignCenter, n)
        p.restore()


class PageList(QListView):
    def __init__(self, side):
        super().__init__()
        self.side, self.main = side, side.main
        self.cols, self.drag, self.line, self.spin = 1, None, None, 0
        self.fly = set()
        self.glide = QPropertyAnimation(self.verticalScrollBar(), b"value", self)
        self.glide.setEasingCurve(QEasingCurve.OutCubic)
        self.setModel(ThumbModel(side))
        self.setItemDelegate(ThumbDelegate(self))
        self.setFlow(QListView.LeftToRight)
        self.setWrapping(True)
        self.setResizeMode(QListView.Adjust)
        self.setMovement(QListView.Static)
        self.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.setVerticalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOn)       # coming and going, it would change the width of the pages
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setAutoScroll(False)
        self.tick = QTimer(self, interval=16)
        self.tick.timeout.connect(self.step)
        self.push, self.since = 0, 0
        self.verticalScrollBar().sliderPressed.connect(self.glide.stop)

    # ---- size ------------------------------------------------------------------
    def cell(self):
        return max(40, (self.viewport().width() - 1) // self.cols)

    def page_w(self):
        return max(24, self.cell() - theme.px(38 if self.cols == 1 else 20))

    def can_split(self):
        return (self.viewport().width() - 1) // (self.cols + 1) >= theme.px(66)

    def relay(self, keep=True):
        """New sizes: lay out again with the same page on top."""
        self.glide.stop()
        top = self.span()[0] if keep else -1
        self.scheduleDelayedItemsLayout()
        self.executeDelayedItemsLayout()
        if top > 0:
            self.scrollTo(self.model().index(top), QAbstractItemView.PositionAtTop)
        self.viewport().update()
        self.main.pool.pump()

    def resizeEvent(self, e):
        wide = e.oldSize().width() != e.size().width()
        super().resizeEvent(e)
        if wide:
            self.relay()

    # ---- which pages are where ---------------------------------------------------
    def count(self):
        return self.model().rowCount()

    def box(self, i):
        return self.visualRect(self.model().index(i))

    def first(self, y):
        """The first page that ends below y."""
        a, b = 0, self.count()
        while a < b:
            m = (a + b) // 2
            if self.box(m).bottom() < y:
                a = m + 1
            else:
                b = m
        return a - a % self.cols

    def span(self):
        n = self.count()
        a = min(self.first(0), n)
        b, low = a, self.viewport().height()
        while b < n and self.box(b).top() < low:
            b += 1
        return a, b

    def gap(self, pos):
        """(page number to insert before, the line that shows it) for a mouse position."""
        n = self.count()
        if not n:
            return 0, QRect()
        a = self.first(pos.y())
        if a >= n:
            a = (n - 1) // self.cols * self.cols
            if self.cols == 1 or pos.y() > self.box(n - 1).bottom():
                return n, self.mark_after(n - 1)
        if self.cols == 1:
            r = self.box(a)
            return (a, self.mark_before(a)) if pos.y() < r.center().y() else (a + 1, self.mark_after(a))
        rtl, last = self.isRightToLeft(), min(a + self.cols, n) - 1
        for i in range(a, last + 1):
            c = self.box(i).center().x()
            if pos.x() > c if rtl else pos.x() < c:
                return i, self.mark_before(i)
        return last + 1, self.mark_after(last)

    def mark_before(self, i):
        r = self.box(i)
        if self.cols == 1:
            return QRect(r.x() + 8, r.top() - 1, r.width() - 16, 3)
        return QRect((r.right() if self.isRightToLeft() else r.left()) - 1, r.top() + 8, 3, r.height() - 28)

    def mark_after(self, i):
        r = self.box(i)
        if self.cols == 1:
            return QRect(r.x() + 8, r.bottom() - 1, r.width() - 16, 3)
        return QRect((r.left() if self.isRightToLeft() else r.right()) - 1, r.top() + 8, 3, r.height() - 28)

    def show_line(self, line):
        if line != self.line:
            self.line = line
            self.viewport().update()

    def paintEvent(self, e):
        super().paintEvent(e)
        if self.line:
            p = QPainter(self.viewport())
            p.setRenderHint(QPainter.Antialiasing)
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(theme.C["accent"]))
            r = QRectF(self.line)
            r.moveTop(max(1, min(r.top(), self.viewport().height() - r.height() - 1)))
            p.drawRoundedRect(r, 1.5, 1.5)
            wide = r.width() > r.height()
            for q in ((r.left(), r.center().y()), (r.right(), r.center().y())) if wide else ((r.center().x(), r.top()), (r.center().x(), r.bottom())):
                p.drawEllipse(QRectF(q[0] - 4, q[1] - 4, 8, 8))

    def rows(self):
        return sorted(i.row() for i in self.selectionModel().selectedRows())

    def pick(self, rows, see=False):
        s, n = QItemSelection(), self.count()
        for r in rows:
            if r < n:
                s.select(self.model().index(r), self.model().index(r))
        self.selectionModel().select(s, QItemSelectionModel.ClearAndSelect)
        if rows and see:
            self.selectionModel().setCurrentIndex(self.model().index(rows[0]), QItemSelectionModel.NoUpdate)
            self.scrollTo(self.model().index(rows[-1]))
            self.scrollTo(self.model().index(rows[0]))

    # ---- drawing the small pages -----------------------------------------------------
    def next_job(self, w):
        t = self.side.tab
        if not t or not self.isVisible() or self.side.sizing:
            return None
        need = self.page_w() * self.devicePixelRatioF()
        size = next((s for s in SIZES if s >= need), SIZES[-1])
        tall = round(size * RATIO)
        a, b = self.span()
        for i in range(a, min(b + 2 * self.cols, len(t.view.pages))):
            p = t.view.pages[i]
            ck = t.view.ck(p)[:-1]
            have = t.thumbs.get(p.uid, (None, None, 0))
            if have[0] == ck and have[2] >= size or (t.did, p.uid) in self.fly:
                continue
            k = min(size / p.w, tall / p.h)
            c = t.view.cache[p.uid]
            if c.base is not None and c.base_ck == (*ck, False) and c.base.width() >= p.w * k * .9:       # reuse the big picture, free of charge
                self.keep(t, p, ck, c.base.scaled(size, tall, Qt.KeepAspectRatio, Qt.SmoothTransformation), size)
                continue
            self.fly.add((t.did, p.uid))

            def cb(h, blob, t=t, p=p, ck=ck):
                self.fly.discard((t.did, p.uid))
                self.keep(t, p, ck, QImage() if h.get("err") else QImage(blob, h["w"], h["h"], h["stride"], QImage.Format_RGB888).copy(), size)
            return {"k": "render", "src": p.src, "idx": p.idx, "skip": p.skip, "layers": t.view.layers, "scale": k, "auto": True}, cb
        return None

    def keep(self, t, p, ck, im, size):
        t.thumbs[p.uid] = (ck, im, size)
        self.viewport().update()
        if t is self.side.tab and sum(v[1].sizeInBytes() for v in t.thumbs.values()) > ROOM:
            a, b = self.span()                       # a long file seen large: forget the pages farthest from here
            far = sorted(t.thumbs, key=lambda u: -abs((t.view.index(u) if t.view.index(u) is not None else 1 << 30) - (a + b) // 2))
            for u in far[:len(far) // 2]:
                i = t.view.index(u)
                if i is None or not a - 2 <= i <= b + 2 * self.cols:
                    del t.thumbs[u]

    # ---- dragging pages ----------------------------------------------------------------
    def startDrag(self, _):
        t, rows = self.side.tab, self.rows()
        if not t or not t.ready or not rows:
            return
        th = next((x for x in (t.thumbs.get(u) for u in t.uids(rows)) if x and not x[1].isNull()), None)
        w = theme.px(150)
        pic = QPixmap.fromImage(th[1].scaledToWidth(w * 2, Qt.SmoothTransformation)) if th else QPixmap(w * 2, w * 2)
        th or pic.fill(Qt.white)
        name = T("Page ", "صفحة ") + str(rows[0] + 1) if len(rows) == 1 else T(f"{len(rows)} pages", f"{len(rows)} صفحات")
        self.drag = SimpleNamespace(tab=t, uids=t.uids(rows), rows=rows, name=name, at=None, move=False, goal=None, over=None, since=0, lst=None,
                                    ghost=Ghost(name, pic, w, min(pic.height() // 2, theme.px(170))))
        self.grabKeyboard()                          # Esc cancels, Shift moves
        self.tick.start()
        self.viewport().update()

    def under(self, g):
        """Our window at this point of the screen. A foreign window over the list the page came from does not stop the drag."""
        top = QApplication.topLevelAt(g)
        return next((m for m in self.main.hub.windows if m is top), self.main if not top and self.main.geometry().contains(g) else None)

    def goal(self, g):
        """What letting go at this point of the screen does: (window, file, place, list or None, line)."""
        d = self.drag
        m = self.under(g)
        if not m or m.reading or not m.tab() or not m.tab().ready:
            return None
        i = m.tabs.tabAt(m.tabs.mapFromGlobal(g)) if TabBar.strip(m).contains(g) else -1
        if i >= 0:
            t = m.docs[i]
            return (m, t, len(t.view.pages), None, None) if t.ready else None
        lst = m.side.list
        if lst.isVisible() and QRect(m.side.mapToGlobal(QPoint(0, 0)), m.side.size()).contains(g):
            row, line = lst.gap(lst.viewport().mapFromGlobal(g))
            return m, m.side.tab, row, lst, line
        v = m.tab().view
        pos = v.viewport().mapFromGlobal(g)
        if m.tab() is not d.tab and v.viewport().rect().contains(pos):
            i, pt = v.at(pos)
            row = v.cur + 1 if i is None else i + (pt[1] > v.pages[i].h / 2)
            return m, m.tab(), row, None, None
        return None

    def track(self, g):
        d = self.drag
        d.at, d.goal = g, self.goal(g)
        lst, line = d.goal[3:] if d.goal else (None, None)
        if d.lst and d.lst is not lst:
            d.lst.show_line(None)
        d.lst = lst
        stays = False
        if d.goal:
            m, t, row, _, _ = d.goal
            n = len(t.view.pages)
            where = (T("at the start", "في الأول") if row == 0 else T("at the end", "في الآخر") if row >= n else
                     T(f"between {row} and {row + 1}", f"بين {row} و {row + 1}"))
            stays = t is d.tab and d.rows[-1] - d.rows[0] == len(d.rows) - 1 and d.rows[0] <= row <= d.rows[-1] + 1
            tab_itself = t is d.tab and lst is None
            text = (T("Stays where it is", "هتفضل مكانها") if stays or tab_itself else T("Goes ", "هتنزل ") + where if t is d.tab else
                    T("Moves ", "هتتنقل ") + where if d.move else T("A copy goes ", "نسخة هتنزل ") + where)
            if tab_itself:
                d.goal = None
            d.ghost.name = d.name if t is d.tab else d.name + T(" to ", " في ") + t.name
        else:
            text = T("Drop it on the small pages", "سيبها وسط الصفحات الصغيرة")
            d.ghost.name = d.name
        if lst:
            lst.show_line(None if stays else line)
        d.ghost.say(text)
        k = theme.px(20)
        d.ghost.move(g + QPoint(-d.ghost.width() - k if theme.LANG == "ar" else k, k))
        d.ghost.show()

    def pull(self, y):
        """How fast the list runs when the mouse is near its top or bottom, or past them."""
        h = self.viewport().height()
        z = max(theme.px(40), min(theme.px(90), h // 6))
        near = (z - y) if y < z else (h - z - y) if y > h - z else 0
        if not near:
            self.since = 0
            return 0
        now = time.perf_counter()
        self.since = self.since or now
        v = 3 + 25 * min(1, abs(near) / z)
        return (-1 if near > 0 else 1) * v * (1 + min(7, max(0, now - self.since - 1) * 1.6))       # a long file: faster the longer it runs

    def run(self, y):
        v = self.pull(y)
        b = self.verticalScrollBar()
        old = b.value()
        if v:
            self.glide.stop()
            b.setValue(round(old + v))
        return b.value() != old

    def step(self):
        d = self.drag
        if not d:                                    # files from Explorer held over the list
            return self.run(self.held.y()) and self.show_line(self.gap(self.held)[1])
        if not d.at:
            return
        g = d.goal
        if g and g[3]:
            if g[3].run(g[3].viewport().mapFromGlobal(d.at).y()):
                self.track(d.at)
        # held on a tab for a moment: that file comes to the front
        m = self.under(d.at)
        m = m if m and TabBar.strip(m).contains(d.at) else None
        i = m.tabs.tabAt(m.tabs.mapFromGlobal(d.at)) if m else -1
        over = m.docs[i] if i >= 0 else None
        if over is not d.over:
            d.over, d.since = over, time.perf_counter()
        elif over and over is not m.tab() and time.perf_counter() - d.since > .45:
            m.tabs.setCurrentIndex(i)
            if not m.side.isVisible():
                m.toggle_side()

    def finish(self, drop):
        d, self.drag = self.drag, None
        if not d:
            return
        self.tick.stop()
        self.since = 0
        self.releaseKeyboard()
        d.ghost.hide()
        d.ghost.deleteLater()
        if d.lst:
            d.lst.show_line(None)
        self.viewport().update()
        if drop and d.goal:
            m, t, row = d.goal[:3]
            QTimer.singleShot(0, lambda: self.main.put_pages(d.tab, d.uids, t, row, d.move))

    def mouseMoveEvent(self, e):
        if not self.drag:
            super().mouseMoveEvent(e)
            if not self.drag:
                return
        if not e.buttons() & Qt.LeftButton:          # let go somewhere that did not tell us
            return self.finish(False)
        self.drag.move = bool(e.modifiers() & Qt.ShiftModifier)
        self.track(e.globalPosition().toPoint())

    def mouseReleaseEvent(self, e):
        if self.drag:
            if e.button() == Qt.LeftButton:
                self.drag.move = bool(e.modifiers() & Qt.ShiftModifier)
                self.track(e.globalPosition().toPoint())
                self.finish(True)
            return
        super().mouseReleaseEvent(e)

    def keyPressEvent(self, e):
        if self.drag:
            if e.key() == Qt.Key_Escape:
                self.finish(False)
            elif e.key() == Qt.Key_Shift and self.drag.at:
                self.drag.move = True
                self.track(self.drag.at)
            return
        super().keyPressEvent(e)

    def keyReleaseEvent(self, e):
        if self.drag:
            if e.key() == Qt.Key_Shift and self.drag.at:
                self.drag.move = False
                self.track(self.drag.at)
            return
        super().keyReleaseEvent(e)

    def hideEvent(self, e):
        self.finish(False)
        super().hideEvent(e)

    def wheelEvent(self, e):
        if e.modifiers() & Qt.ControlModifier:
            self.spin += e.angleDelta().y()
            if abs(self.spin) >= 120:
                self.side.bigger(1 if self.spin > 0 else -1)
                self.spin = 0
            return e.accept()
        px, dy = e.pixelDelta().y(), e.angleDelta().y()
        if px or not dy or self.drag:                # a touchpad is smooth by itself
            self.glide.stop()
            super().wheelEvent(e)
            if self.drag and self.drag.at:
                self.track(self.drag.at)
            return
        self.roll(-dy * .9)
        e.accept()

    def roll(self, d):
        """One notch of the wheel: a short glide. The next one goes on from where this one is heading."""
        b = self.verticalScrollBar()
        going = self.glide.state() == QAbstractAnimation.Running
        to = max(b.minimum(), min(b.maximum(), round((self.glide.endValue() if going else b.value()) + d)))
        self.glide.stop()
        if self.main.settings.value("motion", "1") != "1":
            return b.setValue(to)
        self.glide.setDuration(230)
        self.glide.setStartValue(b.value())
        self.glide.setEndValue(to)
        self.glide.start()

    def scrollTo(self, i, hint=QAbstractItemView.EnsureVisible):
        self.glide.stop()
        super().scrollTo(i, hint)

    # ---- files dropped from Explorer -------------------------------------------------------
    def dragEnterEvent(self, e):
        t = self.side.tab
        if e.mimeData().hasUrls() and t and t.ready:
            self.held = e.position().toPoint()
            self.tick.start()
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        self.held = e.position().toPoint()
        self.show_line(self.gap(self.held)[1])
        e.acceptProposedAction()

    def dragLeaveEvent(self, e):
        self.tick.stop()
        self.show_line(None)

    def dropEvent(self, e):
        self.dragLeaveEvent(e)
        fs = [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        row = self.gap(e.position().toPoint())[0]
        e.acceptProposedAction()
        t = self.side.tab
        fs and t.op("insert_files", lambda r: t.main.landed(t, r["new"]), paths=fs, at=row)
