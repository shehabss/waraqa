"""The page canvas: progressive rendering, tools, inline text editing."""
import bisect
import json
import math
import time

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import (QColor, QCursor, QFont, QFontMetricsF, QImage, QKeySequence, QPainter, QPainterPath, QPen, QPixmap, qGray,
                           QPolygonF, QRegion, QTextCursor, QTextOption)
from PySide6.QtWidgets import QAbstractScrollArea, QApplication, QComboBox, QLineEdit, QTextEdit

from . import theme
from .engine import cloud_points
from .fonts import split_name
from .textutil import clean, is_rtl

TILE = 1024
BASE_PX = 5_000_000
HQ_PX = 14_000_000
ZOOM_MAX = 200 * 96 / 72        # 20000 %
GAP = 18
MARGIN = 26
PAIR = 8                 # between two pages lying side by side
SHAPES = ("rect", "ellipse", "line", "arrow", "cloud")
AREA = ("erase", "snip", "crop", "image")
TEXTTOOLS = ("hl", "marker", "underline", "strike")
SMOOTH = QPainter.SmoothPixmapTransform


# colour of the sheet on screen: what black becomes, what white becomes, light and dark swapped (the bars: theme.SKINS)
PAPER = dict(cream=("#2A2016", "#F6E8CB", False), grey=("#17181A", "#D3D5D7", False),
             night=("#24272C", "#DDD9CF", True), black=("#000000", "#BDB8AE", True))


def flip_color(c):
    """Dark becomes light and light dark, red stays red."""
    k = 255 - 2 * qGray(c.rgb())
    return QColor(*[max(0, min(255, v + k)) for v in (c.red(), c.green(), c.blue())], c.alpha())


def flip(im):
    """The same for a small picture, keeping what is see-through. Whole-picture steps, so a big comment costs nothing."""
    im = im.convertToFormat(QImage.Format_ARGB32)
    out = im.convertToFormat(QImage.Format_RGB32)
    grey = out.convertToFormat(QImage.Format_Grayscale8).convertToFormat(QImage.Format_RGB32)
    back = grey.copy()
    back.invertPixels()

    def lay(pic, much, mode, on=None):
        p = QPainter(out if on is None else on)
        p.setCompositionMode(mode)
        p.setOpacity(much)
        p.drawImage(0, 0, pic)
        p.end()
    half = QImage(im.size(), QImage.Format_RGB32)
    half.fill(0)
    lay(grey, .5, QPainter.CompositionMode_SourceOver, half)
    lay(back, .5, QPainter.CompositionMode_SourceOver)       # half of (colour + 255 - grey)
    out.invertPixels()
    lay(half, 1, QPainter.CompositionMode_Plus)             # less half the grey
    out.invertPixels()
    lay(out.copy(), 1, QPainter.CompositionMode_Plus)        # twice: colour + 255 - 2 grey
    out.setAlphaChannel(im.convertToFormat(QImage.Format_Alpha8))
    return out


class Page:
    __slots__ = ("uid", "src", "idx", "w", "h", "ov", "sv", "skip")

    def __init__(self, t):
        self.uid, self.src, self.idx, self.w, self.h, self.ov, self.sv, self.skip = t


class Cache:
    def __init__(self):
        self.base = None
        self.base_s = 0
        self.base_ck = None
        self.heavy = False
        self.hq_ck = None
        self.tiles = {}          # (scale, tx, ty) -> (ck, QImage)
        self.fly = set()
        self.err = None
        self.text = None
        self.text_key = None
        self.items = []
        self.ov_key = None
        self.ov_fly = None
        self.ov_clip = None      # the part of the page that big comments were drawn sharp for
        self.widgets = None


class Box:
    """fitz-like rect, just enough for cloud_points()."""

    def __init__(self, a, b):
        self.x0, self.x1 = sorted((a[0], b[0]))
        self.y0, self.y1 = sorted((a[1], b[1]))
        self.width, self.height = self.x1 - self.x0, self.y1 - self.y0


def norm(a, b):
    return min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])


class Inline(QTextEdit):
    """Text box that floats over the page while you type."""

    def __init__(self, view, uid, pt, text, style, line=None, xref=None):
        super().__init__(view.viewport())
        self.view, self.uid, self.pt, self.style_, self.line, self.xref = view, uid, pt, dict(style), line, xref
        self.start_text = text
        self.start_style = dict(style)
        self.done = False
        self.setAcceptRichText(False)
        self.setFrameShape(QTextEdit.NoFrame)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setWordWrapMode(QTextOption.NoWrap)
        self.document().setDocumentMargin(3)
        self.setPlainText(text)
        self.textChanged.connect(self.fit)
        self.restyle()
        self.show()
        self.setFocus()
        self.moveCursor(QTextCursor.End)
        if line:
            self.selectAll()

    def restyle(self, **kw):
        self.style_.update(kw)
        s = self.style_
        f = QFont()
        fam = s.get("show") or s["family"]
        f.setFamilies([fam, "Dubai", "Segoe UI"])
        f.setPixelSize(max(4, round(s["size"] * self.view.zoom)))
        f.setBold(bool(s.get("bold")))
        f.setItalic(bool(s.get("italic")))
        col = QColor.fromRgbF(*s["color"])
        light = col.lightness() > 200
        self.setStyleSheet(f"QTextEdit{{background:{'#2A3140' if light else '#FFFFFF'};color:{col.name()};"
                           f"border:1.5px solid {theme.C['accent']};border-radius:4px;"
                           f"font-family:'{fam}','Dubai','Segoe UI';font-size:{f.pixelSize()}px;"
                           f"font-weight:{700 if s.get('bold') else 400};font-style:{'italic' if s.get('italic') else 'normal'};}}")
        self.fit()

    def fit(self):
        self.document().adjustSize()
        d = self.document().size()
        ideal = self.document().idealWidth()
        w = max(ideal + 16, 60 if self.line else 140)
        h = max(d.height() + 4, self.style_["size"] * self.view.zoom * 1.3)
        i = self.view.index(self.uid)
        if i is None:
            return
        if self.line:
            b = self.line["bbox"]
            r = self.view.to_view(i, b)
            w = max(w, r.width() + 14)
            x = r.right() - w + 6 if is_rtl(self.toPlainText() or self.start_text) else r.left() - 6
            self.setGeometry(round(x), round(r.center().y() - h / 2), round(w), round(h))
        else:
            p = self.view.to_view(i, (*self.pt, *self.pt)).topLeft()
            self.setGeometry(round(p.x() - 4), round(p.y() - 4), round(w), round(h))
        for blk in range(self.document().blockCount()):
            pass

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            self.finish(False)
        elif e.key() in (Qt.Key_Return, Qt.Key_Enter) and (self.line or e.modifiers() & Qt.ControlModifier):
            self.finish(True)
        else:
            super().keyPressEvent(e)

    def finish(self, ok=True):
        if self.done:
            return
        self.done = True
        v, text = self.view, self.toPlainText()
        v.editor = None
        if ok and text.strip() and v.index(self.uid) is not None and (text != self.start_text or self.style_ != self.start_style):
            q, z = v.page_rect(v.index(self.uid)), v.zoom       # what was typed stays on the page until the page itself is redrawn
            g = self.geometry()
            self.setStyleSheet(self.styleSheet().replace(f"border:1.5px solid {theme.C['accent']}", "border:1.5px solid transparent"))
            c = v.cache[self.uid]
            if g.width() * g.height() > 6e6:                    # far zoomed in the box can be huge: keep what is on screen
                g &= v.viewport().rect()
            v.typed.append((self.uid, ((g.x() - q.x()) / z, (g.y() - q.y()) / z, (g.right() + 1 - q.x()) / z, (g.bottom() + 1 - q.y()) / z),
                            self.grab(g.translated(-self.pos())), bool(self.line), c.base_ck if self.line else c.ov_key))
        self.hide()
        self.deleteLater()
        v.setFocus()
        changed = text != self.start_text or self.style_ != self.start_style
        if ok and changed:
            st = {k: s for k, s in self.style_.items() if k != "show"}
            if self.line:
                v.host.op("edit_line", uid=self.uid, ln=self.line, text=text, style=st)
            elif text.strip() or self.xref:
                v.host.op("add_text", uid=self.uid, pt=self.pt, text=text, style=st, xref=self.xref)
        v.editing.emit(None)


def steady(pts, width):
    """A hand is never quite straight: a stroke that is nearly a line becomes one, and level when it is nearly level."""
    a, b = pts[0], pts[-1]
    L = math.dist(a, b)
    if len(pts) < 3 and L < 1e-6:
        return pts
    if L > width and sum(math.dist(p, q) for p, q in zip(pts, pts[1:])) < 1.25 * L:
        dx, dy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        off = [(p[1] - a[1]) * dx - (p[0] - a[0]) * dy for p in pts]
        if max(off) - min(off) < .5 * width:
            if abs(dy) < .08:
                y = sum(p[1] for p in pts) / len(pts)
                return [(a[0], y), (b[0], y)]
            if abs(dx) < .08:
                x = sum(p[0] for p in pts) / len(pts)
                return [(x, a[1]), (x, b[1])]
            return [a, b]
    out = [a]
    for p in pts[1:-1]:                                    # points that sit on each other make the ends look torn
        if math.dist(p, out[-1]) > .12 * width:
            out.append(p)
    while len(out) > 1 and math.dist(out[-1], b) < .25 * width:
        out.pop()
    return out + [b]


class View(QAbstractScrollArea):
    pageChanged = Signal(int)
    zoomChanged = Signal()
    selected = Signal(object)        # selected annotation or None
    editing = Signal(object)         # Inline editor opened / closed
    painted = Signal()

    def __init__(self, host, engine, pool, did):
        super().__init__()
        self.host, self.engine, self.pool, self.did = host, engine, pool, did
        self.pages, self.cache, self.ys, self.layers = [], {}, [0], ()
        self.flow = host.main.settings.value("flow", "scroll")       # scroll, single, two, scroll2
        self.rows, self.row_of, self.tops, self.wide, self.xs = [], [], [], [], []
        self.turned, self.push, self.inked = 0, 0, (None, None)
        self.paper = host.main.paper()       # colour of the sheet on screen only
        self.auto, self.auto_sec, self.auto_t, self.auto_acc = QTimer(self, interval=15), 5, 0, 0.0     # scrolls by itself: a new line every so many seconds
        self.gap = (None, 17)
        self.auto.timeout.connect(self._auto)
        self.ruler, self.ruler_y = False, None                       # reading: only the lines around the mouse stay bright
        self.zoom, self.fitmode = 1.0, host.main.settings.value("fit", "auto")
        self.tool = "select"
        self.styles = host.styles
        self.drag = None
        self.sel_text = None         # (uid, a, b)
        self.sel_annot = None        # (uid, xref)
        self.hover = self.hot = None
        self.hits, self.hit_i = [], -1
        self.editor = None
        self.typed = []
        self.formw = None
        self.ghost = None
        self.sel_obj = None          # move tool: {"uid", "rect", "kind"}
        self.objs = {}               # uid -> (page source, [(kind, rect)])
        self.is_form = False
        self.cur = 0
        self.preview = None          # shape kept on screen until the engine answers
        self.wheel_zoom = False
        self.held = None                                   # the spot the last zoom step kept in place
        self.space = None            # time the space bar went down: hold it to pan with any tool
        self.first_paint = None
        self.setFrameShape(QAbstractScrollArea.NoFrame)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setAcceptDrops(False)
        self.settle = QTimer(self, singleShot=True, interval=90)
        self.settle.timeout.connect(self._settled)
        self.setLayoutDirection(Qt.LeftToRight)
        for b in (self.verticalScrollBar(), self.horizontalScrollBar()):
            b.valueChanged.connect(self._scrolled)

    # ---- document state -------------------------------------------------
    def set_state(self, st, keep=True):
        cur_uid = self.pages[self.cur].uid if self.pages and self.cur < len(self.pages) else None
        self.pages = [Page(t) for t in st["pages"]]
        alive = {p.uid for p in self.pages}
        for u in [u for u in self.cache if u not in alive]:
            del self.cache[u]
        for p in self.pages:
            if p.uid not in self.cache:
                self.cache[p.uid] = Cache()
        self.where = {p.uid: i for i, p in enumerate(self.pages)}
        if self.sel_text and self.sel_text[0] not in alive:
            self.sel_text = None
        if self.sel_annot and self.sel_annot[0] not in alive:
            self.select_annot(None)
        if self.sel_obj:
            self.pick(None)
        self.hover = None
        self.objs = {u: v for u, v in self.objs.items() if u in alive}
        for c in self.cache.values():
            c.widgets = None
        self.relayout()
        if cur_uid in self.where and self.where[cur_uid] != self.cur:
            self.goto(self.where[cur_uid])
        self.refresh()

    def index(self, uid):
        return self.where.get(uid)

    def ck(self, p):
        return p.src, p.idx, p.sv, self.layers, self.dark

    @property
    def dark(self):
        return PAPER[self.paper][2] if self.paper in PAPER else False

    def refresh(self):
        self.pool.pump()
        self._ask_annots()
        self.viewport().update()

    # ---- geometry -------------------------------------------------------
    def dpr(self):
        return self.devicePixelRatioF()

    def relayout(self):
        if self.fitmode and self.pages:
            self.zoom = self._fit_zoom()
        self.zoom = min(self.zoom, self._top_zoom())
        z, n, vh = self.zoom, len(self.pages), self.viewport().height()
        two = self.flow in ("two", "scroll2")
        self.rows = [list(range(i, min(i + 2, n))) for i in range(0, n, 2)] if two else [[i] for i in range(n)]
        self.ys, self.xs, self.row_of, self.tops, self.wide, y = [], [], [], [], [], MARGIN
        for k, row in enumerate(self.rows):
            h, x = max(round(self.pages[i].h * z) for i in row), 0
            if self.paged:                               # every sheet starts from the same place: only one is on screen
                y = max(MARGIN, (vh - h) / 2) if h + MARGIN + 24 <= vh + 1 else MARGIN
            self.tops.append(y)
            for i in row:
                self.ys.append(y)
                self.xs.append(x)
                self.row_of.append(k)
                x += self.pages[i].w * z + PAIR
            self.wide.append(x - PAIR if len(row) == 2 or not two else 2 * x - PAIR)       # a last page alone keeps its side
            y += h + GAP
        if self.paged and n:
            k = self.row_of[min(self.cur, n - 1)]
            h = max(round(self.pages[i].h * z) for i in self.rows[k])
            self.total = vh if h + MARGIN + 24 <= vh + 1 else MARGIN + h + 86
            self.maxw = self.wide[k] + 2 * MARGIN
        else:
            self.total = y + 86
            self.maxw = max(self.wide, default=0) + 2 * MARGIN
        vp = self.viewport().size()
        vb, hb = self.verticalScrollBar(), self.horizontalScrollBar()
        vb.setRange(0, max(0, int(self.total - vp.height())))
        vb.setPageStep(vp.height())
        vb.setSingleStep(60)
        hb.setRange(0, max(0, int(self.maxw - vp.width())))
        hb.setPageStep(vp.width())
        hb.setSingleStep(60)

    def _top_zoom(self):
        """A scroll bar counts to two thousand million: very long files stop a little earlier."""
        return ZOOM_MAX if self.paged else min(ZOOM_MAX, 1.9e9 / max(1, sum(p.h for p in self.pages)))

    def _fit_zoom(self):
        i = min(self.cur, len(self.pages) - 1)
        p = self.pages[i]
        w, h = p.w, p.h
        vw, vh = self.viewport().width() - 2 * MARGIN, self.viewport().height() - MARGIN - 24
        if self.flow in ("two", "scroll2"):
            q = self.pages[i ^ 1] if i ^ 1 < len(self.pages) else p
            w, h, vw = p.w + q.w, max(p.h, q.h), vw - PAIR
        zw, zh = vw / w, vh / h
        m = self.fitmode
        if m == "auto" and self.paged:
            z = min(zw, zh)
        elif m == "auto":
            z = min(zw, zh) if p.w > p.h * 1.05 else min(zw, 1.45)
        else:
            z = zw if m == "width" else min(zw, zh)
        return max(.02, min(40, z))

    def page_rect(self, i):
        """Page rectangle in viewport coordinates, snapped to device pixels."""
        p, z, d = self.pages[i], self.zoom, self.dpr()
        w = p.w * z
        vw = self.viewport().width()
        hb = self.horizontalScrollBar()
        rw = self.wide[self.row_of[i]]
        x = self.xs[i] + ((vw - rw) / 2 if self.maxw <= vw else (self.maxw - rw) / 2 - hb.value())
        y = self.ys[i] - self.verticalScrollBar().value()
        return QRectF(round(x * d) / d, round(y * d) / d, w, p.h * z)

    def visible(self):
        if not self.pages:
            return []
        top = self.verticalScrollBar().value()
        bot = top + self.viewport().height()
        if self.paged:
            return [i for i in self.rows[self.row_of[min(self.cur, len(self.pages) - 1)]] if self.ys[i] < bot and self.ys[i] + self.pages[i].h * self.zoom > top]
        k = max(0, bisect.bisect_right(self.tops, top) - 1)
        out = []
        while k < len(self.rows) and self.tops[k] < bot:
            out += [i for i in self.rows[k] if self.ys[i] + self.pages[i].h * self.zoom > top]
            k += 1
        return out

    @property
    def paged(self):
        return self.flow in ("single", "two")

    def set_flow(self, flow):
        if flow == self.flow:
            return
        self.editor and self.editor.finish()
        cur, self.flow = self.cur, flow
        if self.fitmode is None and self.pages:            # a zoom chosen for one layout rarely suits another
            self.fitmode = "auto"
        self.fit(self.fitmode)
        self.cur = cur
        self._drop_form()
        self.refresh()

    def set_paper(self, paper):
        if paper != self.paper:
            self.paper = paper
            self.refresh()
            self.viewport().update()

    def play(self, on):
        """Scroll by itself, slowly, for reading."""
        self.auto_t, self.auto_acc = time.perf_counter(), 0.0
        self.auto.start() if on else self.auto.stop()

    def line_gap(self):
        """From one line of writing to the next on this page, in points."""
        if not self.pages:
            return 17
        uid = self.pages[self.cur].uid
        text = self.cache[uid].text
        if self.gap[0] != (uid, bool(text)):
            b = [ln["bbox"] for ln in text["lines"]] if text else []
            hs = sorted(q[3] - q[1] for q in b if q[2] - q[0] > q[3] - q[1])
            h = hs[len(hs) // 2] if hs else 13.6
            ys = sorted(q[1] for q in b)
            steps = sorted(k for k in (y - x for x, y in zip(ys, ys[1:])) if .8 * h < k < 3 * h)
            self.gap = (uid, bool(text)), max(6, steps[len(steps) // 2] if len(steps) > 2 else 1.25 * h)
        return self.gap[1]

    def _auto(self):
        now = time.perf_counter()
        dt, self.auto_t = min(.1, now - self.auto_t), now
        self.auto_acc += self.line_gap() * self.zoom / self.auto_sec * dt
        vb = self.verticalScrollBar()
        if vb.value() < vb.maximum():
            n = int(self.auto_acc)
            if n:
                self.auto_acc -= n
                vb.setValue(vb.value() + n)
        elif not self.paged:
            self.play(False)
            self.host.main.sync_read()
        elif self.auto_acc > self.viewport().height() * (.9 if vb.maximum() == 0 else .35):     # time to read what is showing, then turn
            self.auto_acc = 0.0
            if not self.turn(1):
                self.play(False)
                self.host.main.sync_read()

    def turn(self, d, end=False):
        """The next or previous sheet (one page, or a pair)."""
        k = self.row_of[self.cur] + d if self.pages else -1
        if not 0 <= k < len(self.rows):
            return False
        self.goto(self.rows[k][0])
        if end:
            self.verticalScrollBar().setValue(self.verticalScrollBar().maximum())
        self.turned, self.push = time.perf_counter(), 0
        return True

    def step(self, d, amount):
        """Scroll; at the end of a sheet, turn it."""
        vb = self.verticalScrollBar()
        if self.paged and vb.value() == (vb.maximum() if d > 0 else 0):
            return self.turn(d, d < 0)
        vb.setValue(vb.value() + d * int(amount))

    def page_step(self, d):
        if not self.paged and self._one_page():
            self.turn(d)
        else:
            self.step(d, self.verticalScrollBar().pageStep() * .9)

    def to_view(self, i, r):
        q, z = self.page_rect(i), self.zoom
        return QRectF(q.x() + r[0] * z, q.y() + r[1] * z, (r[2] - r[0]) * z, (r[3] - r[1]) * z)

    def at(self, pos, clamp_to=None):
        """(page index, (x, y) in points)"""
        idx = [clamp_to] if clamp_to is not None else self.visible()
        for i in idx:
            q = self.page_rect(i)
            if clamp_to is not None or q.contains(QPointF(pos)):
                x, y = (pos.x() - q.x()) / self.zoom, (pos.y() - q.y()) / self.zoom
                if clamp_to is not None:
                    x, y = min(max(x, 0), self.pages[i].w), min(max(y, 0), self.pages[i].h)
                return i, (x, y)
        return None, None

    def _scrolled(self):
        vis = self.visible()
        if vis and not self.paged:
            mid = self.verticalScrollBar().value() + self.viewport().height() * .4
            c = min(vis, key=lambda i: 0 if self.ys[i] <= mid < self.ys[i] + self.pages[i].h * self.zoom + GAP else
                    min(abs(self.ys[i] - mid), abs(self.ys[i] + self.pages[i].h * self.zoom - mid)))
            if c != self.cur and (self.cur >= len(self.row_of) or self.row_of[c] != self.row_of[self.cur]):
                self.cur = c
                self.pageChanged.emit(c)
        if self.editor:
            self.editor.fit()
        self._drop_form()
        self.refresh()

    def goto(self, i, y=None):
        if not self.pages:
            return
        i = max(0, min(i, len(self.pages) - 1))
        if i != self.cur and (self.paged or self.fitmode in ("page", "auto")):
            if self.paged and self.editor and self.row_of[i] != self.row_of[self.index(self.editor.uid) or 0]:
                self.editor.finish()
            self.cur = i
            self._drop_form()
            self.relayout()
            self.zoomChanged.emit()
        self.cur = i
        self.verticalScrollBar().setValue(0 if self.paged and not y else int(self.ys[i] - 14 + (y * self.zoom - self.viewport().height() * .35 if y else 0)))
        self.pageChanged.emit(i)
        if self.paged:                                     # the scroll bar may not have moved at all
            self.refresh()

    def set_zoom(self, z, anchor=None, mode=None):
        z = max(.02, min(self._top_zoom(), z))
        anchor = QPointF(anchor or QPointF(self.viewport().width() / 2, self.viewport().height() / 2))
        vb, hb = self.verticalScrollBar(), self.horizontalScrollBar()
        if self.held and self.held[0] == (anchor, vb.value(), hb.value(), self.zoom) and self.held[1] < len(self.pages) and time.perf_counter() < self.held[3]:
            i, pt = self.held[1:3]                     # still on the same spot: many small steps must not drift away from it
        else:
            i, pt = self.at(anchor)
            if i is None and self.pages:
                i, pt = self.at(anchor, self.cur)
        self.held = None
        self.fitmode = mode
        self.zoom = z
        self.blockSignals(True)
        self.relayout()
        if i is not None:
            q = self.page_rect(i)
            vb.setValue(round(vb.value() + q.y() + pt[1] * self.zoom - anchor.y()))
            hb.setValue(round(hb.value() + q.x() + pt[0] * self.zoom - anchor.x()))
            q = self.page_rect(i)
            there = abs(q.x() + pt[0] * self.zoom - anchor.x()) < 1.5 and abs(q.y() + pt[1] * self.zoom - anchor.y()) < 1.5
            # a small page sits in the middle, so the spot may only come under the mouse after some more steps of the same turn
            self.held = (anchor, vb.value(), hb.value(), self.zoom), i, pt, time.perf_counter() + (60 if there else 1.2)
        self.blockSignals(False)
        self.settle.start()
        self.zoomChanged.emit()
        if self.editor:
            self.editor.restyle()
        self.viewport().update()

    def fit(self, mode):
        self.fitmode = mode
        cur = self.cur
        self.relayout()
        self.cur = -1
        self.goto(cur)
        self.settle.start()
        self.zoomChanged.emit()
        self.viewport().update()

    def _settled(self):
        self.refresh()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.pages:
            old = self.zoom
            keep = self.verticalScrollBar().value() / max(1, self.total)
            self.relayout()
            if old != self.zoom:
                self.verticalScrollBar().setValue(int(keep * self.total))
                self.settle.start()
                self.zoomChanged.emit()
            self.refresh()

    # ---- rendering jobs -------------------------------------------------
    def next_job(self, stage):
        if not self.pages or not self.isVisible():
            return None
        s = self.zoom * self.dpr()
        vis = self.visible()
        moving = self.settle.isActive()
        if stage == 0:
            for i in sorted(vis, key=lambda i: i != self.cur):
                j = self._base_job(i, s, moving)
                if j:
                    return j
            if moving:
                return None
            best = None
            mid = QPointF(self.viewport().width() / 2, self.viewport().height() / 2)
            for i in vis:
                for key, r in self._tiles(i, s):
                    c = self.cache[self.pages[i].uid]
                    t = c.tiles.get(key)
                    if (t and t[0] == self.ck(self.pages[i])) or key in c.fly:
                        continue
                    d = (r.center() - mid).manhattanLength()
                    if best is None or d < best[0]:
                        best = (d, i, key)
            if best:
                return self._tile_job(best[1], best[2])
            for i in vis:
                j = self._text_job(i)
                if j:
                    return j
            return None
        if moving or not vis:
            return None
        for i in (vis[-1] + 1, vis[-1] + 2, vis[0] - 1, vis[0] - 2) if self.flow in ("two", "scroll2") else (vis[-1] + 1, vis[0] - 1, vis[-1] + 2):
            if 0 <= i < len(self.pages):
                j = self._base_job(i, s, moving)
                if j:
                    return j
        for i in vis:
            p, c = self.pages[i], self.cache[self.pages[i].uid]
            if c.heavy and c.hq_ck != self.ck(p) and "hq" not in c.fly and c.base_ck == self.ck(p):
                return self._job(p, c, "hq", {"scale": (HQ_PX / (p.w * p.h)) ** .5}, self._got_hq)
        return None

    def _job(self, p, c, tag, extra, done):
        ck = self.ck(p)
        c.fly.add(tag)
        msg = {"k": "render", "src": p.src, "idx": p.idx, "skip": p.skip, "layers": self.layers, "dark": self.dark, **extra}

        def cb(h, blob):
            c.fly.discard(tag)
            if h.get("err"):
                c.err = ck
                self.viewport().update()
                return
            i = self.index(p.uid)
            if i is None or self.ck(self.pages[i]) != ck:
                return
            im = QImage(blob, h["w"], h["h"], h["stride"], QImage.Format_RGB888).convertToFormat(QImage.Format_RGB32)
            done(c, ck, h, im, tag)
            self.painted.emit()
            self.viewport().update()
        return msg, cb

    def _base_job(self, i, s, moving):
        p = self.pages[i]
        c = self.cache[p.uid]
        ck = self.ck(p)
        if "base" in c.fly or c.err == ck:
            return None
        want = min(s, (BASE_PX / (p.w * p.h)) ** .5)
        if c.base is not None and c.base_ck == ck:
            if c.heavy or moving or abs(c.base_s - want) < 1e-6:
                return None
        return self._job(p, c, "base", {"scale": want, "auto": True}, self._got_base)

    def _got_base(self, c, ck, h, im, tag):
        c.base, c.base_s, c.base_ck, c.heavy = im, h["scale"], ck, h["heavy"]
        if not h["heavy"]:
            c.tiles = {k: t for k, t in c.tiles.items() if t[0] == ck}
        self._evict()

    def _got_hq(self, c, ck, h, im, tag):
        c.base, c.base_s, c.hq_ck, c.base_ck = im, h["scale"], ck, ck

    def _need_tiles(self, p, c, s):
        if c.base is None:
            return False
        if c.heavy:
            return True                  # the whole-page picture is only shown until the exact pieces are there
        return s > c.base_s * 1.02 and p.w * p.h * s * s > BASE_PX

    def _tiles(self, i, s):
        """Tiles of page i on screen now: [(key, view rect)]"""
        p = self.pages[i]
        c = self.cache[p.uid]
        if not self._need_tiles(p, c, s):
            return []
        q, d = self.page_rect(i), self.dpr()
        vp = QRectF(self.viewport().rect())
        v = q & vp
        if v.isEmpty():
            return []
        W, H = math.ceil(p.w * s), math.ceil(p.h * s)
        sk = round(s, 6)
        x0, x1 = int((v.x() - q.x()) * d) // TILE, int((v.right() - q.x()) * d - .01) // TILE
        y0, y1 = int((v.y() - q.y()) * d) // TILE, int((v.bottom() - q.y()) * d - .01) // TILE
        out = []
        for ty in range(max(0, y0), y1 + 1):
            for tx in range(max(0, x0), x1 + 1):
                if tx * TILE < W and ty * TILE < H:
                    out.append(((sk, tx, ty), QRectF(q.x() + tx * TILE / d, q.y() + ty * TILE / d, TILE / d, TILE / d)))
        return out

    def _tile_job(self, i, key):
        p = self.pages[i]
        s, tx, ty = key
        W, H = math.ceil(p.w * s), math.ceil(p.h * s)
        clip = (tx * TILE, ty * TILE, min(W, (tx + 1) * TILE), min(H, (ty + 1) * TILE))
        return self._job(p, self.cache[p.uid], key, {"scale": s, "clip": clip}, self._got_tile)

    def _got_tile(self, c, ck, h, im, key):
        c.tiles.pop(key, None)
        c.tiles[key] = (ck, im, h["x"], h["y"])
        while len(c.tiles) > 56:
            c.tiles.pop(next(iter(c.tiles)))

    def _evict(self):
        vis = self.visible()
        if not vis:
            return
        a, b = vis[0], vis[-1]
        have = [(max(a - i, i - b, 0), p) for i, p in enumerate(self.pages) if self.cache[p.uid].base is not None]
        size = sum(self.cache[p.uid].base.sizeInBytes() + sum(t[1].sizeInBytes() for t in self.cache[p.uid].tiles.values())
                   for _, p in have)
        for d, p in sorted(have, key=lambda t: -t[0]):
            if size < 550e6 or d <= 2:
                break
            c = self.cache[p.uid]
            size -= c.base.sizeInBytes() + sum(t[1].sizeInBytes() for t in c.tiles.values())
            c.tiles, c.base, c.base_ck, c.hq_ck = {}, None, None, None

    def _text_job(self, i):
        p = self.pages[i]
        c = self.cache[p.uid]
        k = (p.src, p.idx)
        if c.text_key == k or "text" in c.fly:
            return None
        c.fly.add("text")

        def cb(h, _):
            c.fly.discard("text")
            c.text_key = k
            c.text = None if h.get("err") else h
            self.viewport().update()
        return {"k": "text", "src": p.src, "idx": p.idx}, cb

    def _ask_annots(self):
        if self.settle.isActive():
            return
        s = self.zoom * self.dpr()
        for i in self.visible():
            p = self.pages[i]
            c = self.cache[p.uid]
            key = (p.ov, round(s, 5) if c.items and any(it["live"] for it in c.items) else None)
            q = self.page_rect(i)
            on = (q & QRectF(self.viewport().rect())).translated(-q.topLeft())       # what is on screen, in points
            on = QRectF(on.x() / self.zoom, on.y() / self.zoom, on.width() / self.zoom, on.height() / self.zoom)
            only = False
            if c.ov_key is not None and c.ov_key[0] == p.ov and (key[1] is None or c.ov_key[1] == key[1]):
                if key[1] is None or not any(it["live"] and it["s"] < s * .999 for it in c.items) or on.isEmpty() or c.ov_clip.contains(on):
                    continue
                only = True                              # scrolled along a comment too big to be drawn whole: just its next part
                if c.ov_fly:
                    continue
            if c.ov_fly == (p.ov, round(s, 5)):
                continue
            c.ov_fly = (p.ov, round(s, 5))
            mx, my = on.width() * .25, on.height() * .25
            clip = on.adjusted(-mx, -my, mx, my)

            def cb(res, blob, err, c=c, s=s, clip=clip, only=only):
                c.ov_fly = None
                if err:
                    return
                off = 0

                def pic(o):
                    nonlocal off
                    n = o["stride"] * o["h"]
                    o["img"] = QImage(blob[off:off + n], o["w"], o["h"], o["stride"], QImage.Format_RGBA8888_Premultiplied).copy()
                    off += n
                for it in res["items"]:
                    if it.get("live"):
                        pic(it)
                    if it.get("part"):
                        pic(it["part"])
                if only:
                    if c.ov_key == (res["ov"], round(s, 5)):
                        new = {it["xref"]: it["part"] for it in res["items"]}
                        for it in c.items:
                            if it["xref"] in new:
                                it["part"] = new[it["xref"]]
                        c.ov_clip = clip
                    self._ask_annots()
                    return self.viewport().update()
                had = self.annot_item()
                c.items = res["items"]
                c.ov_key, c.ov_clip = (res["ov"], round(s, 5)), clip
                if self.preview and self.preview[0] == res["uid"]:
                    self.preview = None
                if self.sel_annot and self.sel_annot[0] == res["uid"] and not self.annot_item():
                    self.select_annot(None)
                elif not had and self.annot_item():          # pasted just now: its small bar can come
                    self.selected.emit(self.annot_item())
                self.viewport().update()
            self.engine.call("annots", self.did, {"uid": p.uid, "scale": s, "clip": clip.getCoords(), "only": only}, cb)
            if self.is_form and c.widgets is None:
                c.widgets = []

                def cw(res, _, err, c=c):
                    c.widgets = [] if err else res["items"]
                    self.viewport().update()
                self.engine.call("widgets", self.did, {"uid": p.uid}, cw)

    # ---- painting -------------------------------------------------------
    def paintEvent(self, e):
        p = QPainter(self.viewport())
        C = theme.C
        tint = PAPER.get(self.paper)
        dark = self.dark
        p.fillRect(self.viewport().rect(), QColor(C["canvas"]))
        s, z = self.zoom * self.dpr(), self.zoom
        for i in self.visible():
            pg = self.pages[i]
            c = self.cache[pg.uid]
            q = self.page_rect(i)
            p.setPen(QPen(QColor(C["shadow"]), 1))
            p.setBrush(Qt.NoBrush)
            p.drawRect(q.adjusted(-1, -1, 0, 0) if not tint else q.adjusted(-1, -1, 1, 1))
            p.save()
            p.setClipRect(q)
            tiles = self._tiles(i, s)
            full = bool(tiles) and all(k in c.tiles for k, _ in tiles)
            p.fillRect(q, Qt.black if dark else Qt.white)
            if not full:
                if c.base is not None:
                    exact = abs(c.base_s - s) < 1e-6
                    if exact:
                        d = self.dpr()
                        p.drawImage(QRectF(q.x(), q.y(), c.base.width() / d, c.base.height() / d), c.base)
                        self._turn(p, q, c.base_ck)
                    else:
                        p.setRenderHint(SMOOTH, True)
                        self._lay(p, q, c.base)
                        self._turn(p, q, c.base_ck)
                        self._other_scale(p, c, q, s)
                        p.setRenderHint(SMOOTH, False)
                elif c.err:
                    p.setPen(QColor("#999"))
                    p.drawText(q, Qt.AlignCenter, theme.T("This page could not be drawn", "الصفحة دي ما اترسمتش"))
            d = self.dpr()
            for k, r in tiles:
                t = c.tiles.get(k)
                if t:
                    r = QRectF(q.x() + t[2] / d, q.y() + t[3] / d, t[1].width() / d, t[1].height() / d)
                    p.drawImage(r, t[1])
                    self._turn(p, r, t[0])
            self._paint_over(p, i, pg, c, q, z)
            if tint:                                     # black becomes the ink colour, white the paper colour
                a, b = QColor(tint[0]), QColor(tint[1])
                p.setCompositionMode(QPainter.CompositionMode_Multiply)
                p.fillRect(q, QColor(b.red() - a.red(), b.green() - a.green(), b.blue() - a.blue()))
                p.setCompositionMode(QPainter.CompositionMode_Plus)
                p.fillRect(q, a)
            p.restore()
        if self.ruler and self.ruler_y is not None:
            v, h = QRectF(self.viewport().rect()), max(theme.px(34), 30 * z)
            k = QColor(C["canvas"])
            k.setAlpha(190)
            p.fillRect(QRectF(0, 0, v.width(), max(0, self.ruler_y - h)), k)
            p.fillRect(QRectF(0, self.ruler_y + h, v.width(), v.height()), k)
        self._paint_drag(p)
        p.end()
        if self.first_paint is None and self.pages and any(self.cache[self.pages[i].uid].base is not None for i in self.visible()):
            self.first_paint = True

    def _turn(self, p, r, ck):
        """Picture made for the other kind of paper: turn it over roughly until the right one arrives."""
        if ck and ck[-1] != self.dark:
            p.setCompositionMode(QPainter.CompositionMode_Difference)
            p.fillRect(r, Qt.white)
            p.setCompositionMode(QPainter.CompositionMode_SourceOver)

    def _other_scale(self, p, c, q, s):
        """While new tiles load, stretch sharp ones from the previous zoom level."""
        cur = round(s, 6)
        for (sk, tx, ty), t in c.tiles.items():
            if sk == cur or sk < c.base_s:
                continue
            f = self.zoom / sk
            r = QRectF(q.x() + t[2] * f, q.y() + t[3] * f, t[1].width() * f, t[1].height() * f)
            if r.intersects(QRectF(self.viewport().rect())):
                self._lay(p, r, t[1])
                self._turn(p, r, t[0])

    def _lay(self, p, r, im):
        """Picture im stretched over r. Far zoomed in only the bit on screen is handed over: exact and quick at any size."""
        if r.width() < 5000 and r.height() < 5000:
            return p.drawImage(r, im)
        v = r & QRectF(self.viewport().rect())
        if v.isEmpty():
            return
        kx, ky = im.width() / r.width(), im.height() / r.height()
        x0, y0 = max(0, math.floor((v.x() - r.x()) * kx) - 1), max(0, math.floor((v.y() - r.y()) * ky) - 1)
        x1, y1 = min(im.width(), math.ceil((v.right() - r.x()) * kx) + 1), min(im.height(), math.ceil((v.bottom() - r.y()) * ky) + 1)
        p.drawImage(QRectF(r.x() + x0 / kx, r.y() + y0 / ky, (x1 - x0) / kx, (y1 - y0) / ky), im, QRectF(x0, y0, x1 - x0, y1 - y0))

    def _paint_over(self, p, i, pg, c, q, z):
        C = theme.C
        drag = self.drag if self.drag and self.drag.get("annot") else None
        for it in c.items:
            if not it.get("img"):
                continue
            if self.editor and self.editor.xref == it["xref"]:
                continue
            sx, sy = it.get("k", (1, 1))                 # resized just now: the old picture, stretched, until the new one is here
            r = QRectF(q.x() + it["x"] * z, q.y() + it["y"] * z, it["w"] / it["s"] * z * sx, it["h"] / it["s"] * z * sy)
            if drag and drag["xref"] == it["xref"] and drag["uid"] == pg.uid:
                o, n = it["rect"], drag["rect"]
                kx = (n[2] - n[0]) / max(.1, o[2] - o[0])
                ky = (n[3] - n[1]) / max(.1, o[3] - o[1])
                r = QRectF(q.x() + (n[0] + (it["x"] - o[0]) * kx) * z, q.y() + (n[1] + (it["y"] - o[1]) * ky) * z,
                           it["w"] / it["s"] * z * kx * sx, it["h"] / it["s"] * z * ky * sy)
            ink = lambda o: o["img"] if not self.dark else o.get("night") or o.setdefault("night", flip(o["img"]))
            a = it.get("part") if not (drag and drag["xref"] == it["xref"]) else None
            if a:
                a, on = (a, QRectF(q.x() + a["x"] * z, q.y() + a["y"] * z, a["w"] / a["s"] * z, a["h"] / a["s"] * z)), r & QRectF(self.viewport().rect())
                if a[1].adjusted(-1, -1, 1, 1).contains(on):
                    r = None                             # the sharp part is all there is to see
            p.save()
            if it["mul"]:
                p.setCompositionMode(QPainter.CompositionMode_Screen if self.dark else QPainter.CompositionMode_Multiply)
            p.setRenderHint(SMOOTH, True)
            if a:
                if abs(a[0]["s"] - z * self.dpr()) < 1e-6:
                    p.setRenderHint(SMOOTH, False)
                p.drawImage(a[1], ink(a[0]))
                p.setRenderHint(SMOOTH, True)
                p.setClipRegion(QRegion(self.viewport().rect()) - QRegion(a[1].toRect()), Qt.IntersectClip)
            if r:
                self._lay(p, r, ink(it))
            p.restore()
        acc = QColor(C["accent"])
        if self.tool == "edit" and c.text:
            p.setPen(QPen(QColor(47, 160, 238, 70), 1))
            p.setBrush(Qt.NoBrush)
            for ln in c.text["lines"][:2500]:
                p.drawRect(self.to_view(i, ln["bbox"]))
            if self.hover and self.hover[0] == pg.uid:
                p.setPen(QPen(acc, 1.5))
                p.setBrush(QColor(acc.red(), acc.green(), acc.blue(), 28))
                r = self.to_view(i, self.hover[1]["bbox"])
                if self.drag and self.drag.get("line"):
                    r.translate(self.drag["now"] - self.drag["pos"])
                p.drawRect(r)
        g = self.drag if self.drag and self.drag.get("obj") and self.drag["moved"] else None
        if g and g["uid"] == pg.uid:
            self._paint_ghost(p, i, g["rect"], g["ghost"], g["orig"])
        elif self.ghost and self.ghost[0] == pg.uid:
            if c.base_ck != self.ghost[4]:
                self.ghost = None
            else:
                self._paint_ghost(p, i, self.ghost[1], self.ghost[2], self.ghost[3])
        for t in [t for t in self.typed if t[0] == pg.uid]:
            if t[4] != (c.base_ck if t[3] else c.ov_key):
                self.typed.remove(t)
            else:
                p.drawPixmap(self.to_view(i, t[1]), self._ink(t[2]), QRectF(t[2].rect()))
        if self.tool == "move":
            if self.hover and self.hover.get("uid") == pg.uid and not self.drag:
                p.setPen(QPen(acc, 1.5))
                p.setBrush(QColor(acc.red(), acc.green(), acc.blue(), 28))
                p.drawRect(self.to_view(i, self.hover["rect"]))
            self._objects(i)
            if self.sel_obj and self.sel_obj["uid"] == pg.uid:
                r = self.to_view(i, g["rect"] if g else self.sel_obj["rect"]).adjusted(-3, -3, 3, 3)
                p.setPen(QPen(acc, 1.5))
                p.setBrush(Qt.NoBrush)
                p.drawRect(r)
                self._paint_handles(p, r, True)
        if self.hits:
            for n, (uid, rects) in enumerate(self.hits):
                if uid == pg.uid:
                    p.setPen(Qt.NoPen)
                    p.setBrush(QColor(255, 140, 0, 130) if n == self.hit_i else QColor(255, 214, 0, 90))
                    for r in rects:
                        p.drawRect(self.to_view(i, r))
        if self.sel_text and self.sel_text[0] == pg.uid and c.text:
            p.setPen(Qt.NoPen)
            p.setBrush(QColor(30, 144, 255, 80))
            for r in self.range_rects(c, *self.sel_text[1:]):
                p.drawRect(self.to_view(i, r))
        if c.widgets and self.tool == "select":
            p.setPen(QPen(QColor(47, 160, 238, 120), 1))
            p.setBrush(QColor(47, 160, 238, 22))
            for w in c.widgets:
                p.drawRect(self.to_view(i, w["rect"]))
        if self.sel_annot and self.sel_annot[0] == pg.uid:
            it = self.annot_item()
            if it:
                rr = drag["rect"] if drag else it["rect"]
                r = self.to_view(i, rr).adjusted(-3, -3, 3, 3)
                p.setPen(QPen(acc, 1.3, Qt.DashLine))
                p.setBrush(Qt.NoBrush)
                p.drawRect(r & QRectF(self.viewport().rect()).adjusted(-60, -60, 60, 60))       # no dashes for miles outside the window
                self._paint_handles(p, r, self.sides(it))
        if self.drag and self.drag.get("guides") and self.drag["uid"] == pg.uid:
            self._paint_guides(p, i, self.drag)
        if self.preview and self.preview[0] == pg.uid:
            self._shape(p, i, *self.preview[1:])

    def _shape(self, p, i, kind, pts, st):
        z = self.zoom
        q = self.page_rect(i)
        V = [QPointF(q.x() + x * z, q.y() + y * z) for x, y in pts]
        if not V:
            return
        col = flip_color(QColor.fromRgbF(*st["color"])) if self.dark else QColor.fromRgbF(*st["color"])
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        pen = QPen(col, max(1, st.get("width", 1.5) * z), Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin)
        p.setPen(pen)
        p.setBrush(Qt.NoBrush)
        r = QRectF(V[0], V[-1]).normalized()
        if kind == "rect":
            p.setPen(QPen(col, pen.widthF(), Qt.SolidLine, Qt.SquareCap, Qt.MiterJoin))
            p.drawRect(r)
        elif kind == "ellipse":
            p.drawEllipse(r)
        elif kind == "pen":
            p.drawPolyline(QPolygonF(V))
        elif kind == "marker" or (kind == "hl" and not st.get("rects")):
            if len(pts) > 1:
                p.setCompositionMode(QPainter.CompositionMode_Screen if self.dark else QPainter.CompositionMode_Multiply)
                p.setPen(QPen(col, pen.widthF(), Qt.SolidLine, Qt.FlatCap, Qt.RoundJoin))
                p.drawPolyline(QPolygonF([QPointF(q.x() + x * z, q.y() + y * z) for x, y in steady(pts, st["width"])]))
        elif kind == "cloud" and r.width() > 4 and r.height() > 4:
            b = Box(pts[0], pts[-1])
            p.drawPolyline(QPolygonF([QPointF(q.x() + x * z, q.y() + y * z) for x, y in
                                      cloud_points(b, max(6, min(14, min(b.width, b.height) / 4)))]))
        elif kind in ("line", "arrow"):
            p.drawLine(V[0], V[-1])
            if kind == "arrow":
                a = math.atan2(V[-1].y() - V[0].y(), V[-1].x() - V[0].x())
                L = max(9, pen.widthF() * 4.5)
                p.setBrush(col)
                p.drawPolygon(QPolygonF([V[-1]] + [QPointF(V[-1].x() - L * math.cos(a + k), V[-1].y() - L * math.sin(a + k))
                                                   for k in (.42, -.42)]))
        elif kind == "hl":
            p.setCompositionMode(QPainter.CompositionMode_Screen if self.dark else QPainter.CompositionMode_Multiply)
            p.setPen(Qt.NoPen)
            p.setBrush(col)
            path = QPainterPath()
            path.setFillRule(Qt.WindingFill)               # lines that touch stay one even colour
            for a in st["rects"]:
                path.addRect(self.to_view(i, a))
            p.drawPath(path)
        elif kind in ("underline", "strike"):
            p.setPen(QPen(col, max(1, 1.2 * z)))
            for a in st.get("rects", ()):
                v = self.to_view(i, a)
                y = v.bottom() if kind == "underline" else v.center().y()
                p.drawLine(QPointF(v.left(), y), QPointF(v.right(), y))
        p.restore()

    def _paint_drag(self, p):
        d = self.drag
        if not d or "shape" not in d:
            return
        i, k = d["i"], d["shape"]
        if k in SHAPES or k == "pen" or k in TEXTTOOLS:
            self._shape(p, i, k, d["pts"], d["style"])
            return
        r = self.to_view(i, norm(d["pts"][0], d["pts"][-1]))
        acc = QColor(theme.C["accent"])
        if k == "measure":
            self._measure(p, i, d["pts"][0], d["pts"][-1])
            return
        if k in ("snip", "crop"):
            path = QPainterPath()
            path.addRect(QRectF(self.viewport().rect()))
            hole = QPainterPath()
            hole.addRect(r)
            p.fillPath(path - hole, QColor(5, 8, 12, 120))
        p.setPen(QPen(acc, 1.5, Qt.SolidLine if k not in ("erase", "pickbox") else Qt.DashLine))
        p.setBrush(QColor(255, 255, 255, 170) if k == "erase" else Qt.NoBrush)
        p.drawRect(r)

    def _measure(self, p, i, a, b):
        q, z = self.page_rect(i), self.zoom
        A, B = QPointF(q.x() + a[0] * z, q.y() + a[1] * z), QPointF(q.x() + b[0] * z, q.y() + b[1] * z)
        p.save()
        p.setRenderHint(QPainter.Antialiasing)
        acc = QColor("#0B84D8")
        p.setPen(QPen(acc, 2))
        p.drawLine(A, B)
        p.setBrush(Qt.white)
        for v in (A, B):
            p.drawEllipse(v, 4, 4)
        txt = self.measure_text(a, b)
        f = theme.font(15, QFont.DemiBold)
        p.setFont(f)
        w = QFontMetricsF(f).horizontalAdvance(txt) + 22
        m = (A + B) / 2
        r = QRectF(m.x() - w / 2, m.y() - 40, w, 29)
        p.setPen(Qt.NoPen)
        p.setBrush(acc)
        p.drawRoundedRect(r, 9, 9)
        p.setPen(Qt.white)
        p.drawText(r, Qt.AlignCenter, txt)
        p.restore()

    def measure_text(self, a, b):
        mm = math.dist(a, b) / 72 * 25.4 * self.styles["measure"].get("ratio", 100)
        return f"{mm / 1000:,.3f} m" if mm >= 1000 else f"{mm:,.1f} mm"

    # ---- text helpers ---------------------------------------------------
    def text_of(self, i):
        c = self.cache[self.pages[i].uid]
        return c if c.text else None

    def char_at(self, c, pt, near=False):
        """Index of the character under / closest to a point."""
        t = c.text
        best, bd = None, 1e9
        x, y = pt
        for ln in t["lines"]:
            b = ln["bbox"]
            dx, dy = max(b[0] - x, 0, x - b[2]), max(b[1] - y, 0, y - b[3])
            d = dx * .3 + dy * 2
            if d < bd:
                best, bd = ln, d
        if best is None or (bd > 0 and not near):
            return None
        bx = t["boxes"]
        bi, bd = None, 1e9
        for k in range(best["s"], best["e"]):
            j = k * 4
            dx = max(bx[j] - x, 0, x - bx[j + 2])
            dy = max(bx[j + 1] - y, 0, y - bx[j + 3])
            if dx + dy < bd:
                bi, bd = k, dx + dy
                if not bd:
                    break
        return bi

    def beside_text(self, c, pt):
        """On a line of text, or so close to its start or end that the line is what is meant."""
        x, y = pt
        for ln in c.text["lines"]:
            b = ln["bbox"]
            h = min(b[2] - b[0], b[3] - b[1])
            if max(b[0] - x, x - b[2]) <= max(1.5 * h, 6 / self.zoom) and max(b[1] - y, y - b[3]) <= max(.3 * h, 2 / self.zoom):
                return True
        return False

    def range_rects(self, c, a, b):
        a, b = min(a, b), max(a, b)
        t, out = c.text, []
        for ln in t["lines"]:
            s, e = max(a, ln["s"]), min(b + 1, ln["e"])
            if s >= e:
                continue
            bx = t["boxes"]
            xs = [k for k in range(s, e) if not t["chars"][k].isspace()] or [s]
            out.append((min(bx[k * 4] for k in xs), min(bx[k * 4 + 1] for k in xs),
                        max(bx[k * 4 + 2] for k in xs), max(bx[k * 4 + 3] for k in xs)))
        return out

    def selected_text(self):
        if not self.sel_text or self.sel_text[0] not in self.cache:
            return ""
        c = self.cache[self.sel_text[0]]
        if not c.text:
            return ""
        a, b = sorted(self.sel_text[1:])
        return "\n".join(clean("".join(c.text["chars"][max(a, l["s"]):min(b + 1, l["e"])])).strip()
                         for l in c.text["lines"] if max(a, l["s"]) < min(b + 1, l["e"]))

    # ---- annotations ----------------------------------------------------
    def annot_item(self):
        if not self.sel_annot:
            return None
        c = self.cache.get(self.sel_annot[0])
        return next((it for it in c.items if it["xref"] == self.sel_annot[1]), None) if c else None

    def select_annot(self, who):
        if who != self.sel_annot:
            self.sel_annot = who
            self.selected.emit(self.annot_item())
            self.viewport().update()

    def hit_annot(self, i, pt):
        c = self.cache[self.pages[i].uid]
        tol = 5 / self.zoom
        for it in reversed(c.items):
            r = it["rect"]
            if r[0] - tol <= pt[0] <= r[2] + tol and r[1] - tol <= pt[1] <= r[3] + tol:
                if it.get("img") and it["type"] in (3, 4, 5, 7, 15):      # outlines: only their ink is clickable
                    x, y = (pt[0] - it["x"]) * it["s"], (pt[1] - it["y"]) * it["s"]
                    k = max(3, int(tol * it["s"]))
                    im = it["img"]
                    if not any(im.valid(int(x + a), int(y + b)) and im.pixelColor(int(x + a), int(y + b)).alpha() > 30
                               for a in range(-k, k + 1, 2) for b in range(-k, k + 1, 2)):
                        continue
                elif not it.get("img") and (r[2] - r[0]) * (r[3] - r[1]) > .5 * self.pages[i].w * self.pages[i].h:
                    continue
                return it
        return None

    # ---- corners and sides ----------------------------------------------
    # 0-3 the corners, clockwise from the top left; 4-7 the sides: top, right, bottom, left. Which edge of the box each one moves:
    EDGES = [(0, 1), (2, 1), (2, 3), (0, 3), (None, 1), (2, None), (None, 3), (0, None)]
    ARROWS = [Qt.SizeFDiagCursor, Qt.SizeBDiagCursor] * 2 + [Qt.SizeVerCursor, Qt.SizeHorCursor] * 2

    @staticmethod
    def sides(it):
        """Written text only grows whole, and a line or a mark on words has no sides to pull."""
        return not it or not (it["type"] in (0, 3, 8, 9, 10, 11) or it["subject"].startswith("SonicText"))

    @staticmethod
    def grip(r, pos, sides=True):
        """Which corner or side of the box r the mouse is on, or None. Sides count along their whole length. They reach further out
        than in, so that a small thing can still be picked up and moved."""
        x, y, w, h, out = pos.x() - r.x(), pos.y() - r.y(), r.width(), r.height(), 11
        if not (-out <= x <= w + out and -out <= y <= h + out):
            return None
        cx, cy = min(14, w / 4), min(14, h / 4)
        a = 0 if x <= cx else 1 if x >= w - cx else None
        b = 0 if y <= cy else 1 if y >= h - cy else None
        if a is not None and b is not None:
            return ((0, 3), (1, 2))[a][b]
        if sides:
            ix, iy = min(6, w / 8), min(6, h / 8)
            return 7 if x <= ix else 5 if x >= w - ix else 4 if y <= iy else 6 if y >= h - iy else None
        return None

    def gripped(self, pos):
        """(page, the chosen comment or None when it is a thing on the page, handle) under the mouse."""
        so, it = self.sel_obj, self.annot_item()
        uid = so["uid"] if so else self.sel_annot[0] if it else None
        i = self.index(uid) if uid and self.tool in ("select", "move") else None
        if i is None:
            return None
        h = self.grip(self.to_view(i, (so or it)["rect"]).adjusted(-3, -3, 3, 3), pos, self.sides(None if so else it))
        return None if h is None else (i, None if so else it, h)

    def _paint_handles(self, p, r, sides):
        acc, hot = QColor(theme.C["accent"]), self.drag["handle"] if self.drag and "handle" in self.drag else self.hot
        p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(acc, 1.5))
        m, spots = r.center(), []
        if sides:                                        # short bars in the middle of the sides, where there is room for them
            if r.width() > 44:
                spots += [(4, QPointF(m.x(), r.top()), 8, 3), (6, QPointF(m.x(), r.bottom()), 8, 3)]
            if r.height() > 44:
                spots += [(5, QPointF(r.right(), m.y()), 3, 8), (7, QPointF(r.left(), m.y()), 3, 8)]
        for n, c, a, b in spots + [(n, c, 5, 5) for n, c in enumerate((r.topLeft(), r.topRight(), r.bottomRight(), r.bottomLeft()))]:
            k = 1.3 if n == hot else 1
            p.setBrush(acc if n == hot else Qt.white)
            p.drawRoundedRect(QRectF(c.x() - a * k, c.y() - b * k, 2 * a * k, 2 * b * k), min(a, b) * k, min(a, b) * k)
        p.setRenderHint(QPainter.Antialiasing, False)

    # ---- in line with the rest of the page --------------------------------
    def _others(self, d):
        """What a dragged thing can line up with: [(rect, is it the page)]. Only what is on screen, and nothing from a dense drawing."""
        i, uid = d["i"], d["uid"]
        pg, c, seen = self.pages[i], self.cache[uid], QRectF(self.viewport().rect())
        out = []
        have = self.objs.get(uid)
        for r in [it["rect"] for it in c.items if it["xref"] != d.get("xref") and it["type"] not in (0, 8, 9, 10, 11)] + \
                 [r for _, r in (have[1] if have and have[0] == (pg.src, pg.idx) else ())]:
            o, v = d["orig"], self.to_view(i, r)
            inside = r[0] >= o[0] - 1 and r[1] >= o[1] - 1 and r[2] <= o[2] + 1 and r[3] <= o[3] + 1       # itself, or a part of it
            if v.intersects(seen) and max(v.width(), v.height()) > 10 and not (d.get("obj") and inside):
                out.append((r, False))
        return out[:300] + [((0, 0, pg.w, pg.h), True)]

    def _line_up(self, d, r, moving, snap=True):
        """r, nudged so that it is in line with something near. moving: the edges that may move, for x and for y, and whether the
        middle counts too. Notes the lines to show in d["guides"]."""
        known = self.objs.get(d["uid"])
        if "near" not in d or d["known"] is not known:    # the things on the page may come in while the hand is already moving
            d["near"], d["known"] = self._others(d), known
        r, tol, d["guides"] = list(r), 6 / self.zoom, []
        for ax in (0, 1):
            e = moving[ax]
            if not e:
                continue
            mid = len(e) == 2

            def marks():
                return [(r[k], False) for k in e] + ([((r[e[0]] + r[e[1]]) / 2, True)] if mid else [])
            lines = [(v, m, q) for q, page in d["near"] for v, m in ((q[ax], False), (q[ax + 2], False), ((q[ax] + q[ax + 2]) / 2, True))]
            gaps = [v - a for a, m in marks() for v, n, _ in lines if m == n and abs(v - a) <= tol]
            if snap and gaps:
                g = min(gaps, key=abs)
                for k in e:
                    r[k] += g
            self._guides(d, r, ax, marks(), lines)
        return r

    @staticmethod
    def _guides(d, r, ax, marks, lines):
        for a, m in marks:
            hit = [q for v, n, q in lines if n == m and abs(v - a) < .06]
            if hit:
                d["guides"].append((ax, a, min([r[1 - ax]] + [q[1 - ax] for q in hit]), max([r[3 - ax]] + [q[3 - ax] for q in hit]), m))

    def _paint_guides(self, p, i, d):
        z, q, v = self.zoom, self.page_rect(i), QRectF(self.viewport().rect())
        for ax, at, a, b, mid in d.get("guides", ()):
            p.setPen(QPen(QColor("#FF2D87"), 1.6, Qt.DashLine if mid else Qt.SolidLine))
            if ax == 0:
                x = q.x() + at * z
                p.drawLine(QPointF(x, max(v.top() - 9, q.y() + a * z - 8)), QPointF(x, min(v.bottom() + 9, q.y() + b * z + 8)))
            else:
                y = q.y() + at * z
                p.drawLine(QPointF(max(v.left() - 9, q.x() + a * z - 8), y), QPointF(min(v.right() + 9, q.x() + b * z + 8), y))

    def _dragged(self, d, dx, dy, mods):
        """The box of a thing being moved or resized, with the mouse dx, dy away from where it took hold. Ctrl: no lining up."""
        o, snap = d["orig"], not mods & Qt.ControlModifier
        if d["handle"] is None:
            return self._line_up(d, (o[0] + dx, o[1] + dy, o[2] + dx, o[3] + dy), ((0, 2), (1, 3)), snap)
        xi, yi = self.EDGES[d["handle"]]
        w, h = max(.1, o[2] - o[0]), max(.1, o[3] - o[1])
        r = list(o)
        if xi is not None and yi is not None and (d["whole"] is None or d["whole"] != bool(mods & Qt.ShiftModifier)):
            sx, sy = (1 if xi == 2 else -1), (1 if yi == 3 else -1)
            k = ((w + sx * dx) * w + (h + sy * dy) * h) / (w * w + h * h)

            def at(k):
                k = max(k, min(1, 3 / max(w, h)))
                q = list(o)
                q[xi], q[yi] = o[2 - xi] + sx * w * k, o[4 - yi] + sy * h * k
                return q
            r = at(k)
            n = self._line_up(d, r, ((xi,), (yi,)), snap)      # the nearer of the two decides the size, so the shape stays
            gx, gy = n[xi] - r[xi], n[yi] - r[yi]
            if gx or gy:
                r = at(k + (sx * gx / w if gx and (not gy or abs(gx) <= abs(gy)) else sy * gy / h))
                self._line_up(d, r, ((xi,), (yi,)), False)
            return r
        least = (min(3, w), min(3, h))
        for e, by in ((xi, dx), (yi, dy)):
            if e is not None:
                r[e] += by

        def whole():                                     # never past the opposite side
            for e in (xi, yi):
                if e is not None:
                    a = e % 2
                    r[e] = max(r[e], r[a] + least[a]) if e > 1 else min(r[e], r[a + 2] - least[a])
        whole()
        r = self._line_up(d, r, ((xi,) if xi is not None else (), (yi,) if yi is not None else ()), snap)
        whole()
        return r

    def delete_selected(self):
        if self.sel_obj:
            so = self.sel_obj
            self.pick(None)
            self.host.op("move_area", uid=so["uid"], rect=so["rect"], to=None, kind=so["kind"])
            return True
        if self.sel_annot:
            uid, x = self.sel_annot
            self.select_annot(None)
            c = self.cache[uid]
            c.items = [it for it in c.items if it["xref"] != x]
            self.viewport().update()
            self.host.op("del_annot", uid=uid, xref=x)
            return True
        return False

    # ---- moving pictures, tables and anything else on the page ----------
    def pick(self, obj):
        had, self.sel_obj = self.sel_obj, obj
        if bool(had) != bool(obj):
            self.selected.emit(None)
        self.viewport().update()

    def _objects(self, i):
        """Known things on page i. Asks the engine the first time."""
        pg = self.pages[i]
        key = (pg.src, pg.idx)
        have = self.objs.get(pg.uid)
        if not have or have[0] != key:
            have = self.objs[pg.uid] = (key, [])

            def got(r, _, err, uid=pg.uid):
                if r and self.objs.get(uid, (0,))[0] == key:
                    self.objs[uid] = (key, r["items"])
                    self.viewport().update()
            self.host.main.engine.call("objects", self.host.did, {"uid": pg.uid}, got)
        return have[1]

    def object_at(self, i, pt):
        best = None
        for kind, r in self._objects(i):
            if r[0] <= pt[0] <= r[2] and r[1] <= pt[1] <= r[3]:
                a = (r[2] - r[0]) * (r[3] - r[1])
                if best is None or a < best[0]:
                    best = (a, kind, r)
        return best and {"uid": self.pages[i].uid, "kind": "image" if best[1] == "image" else "area", "rect": tuple(best[2])}

    def _take(self, i, it, pt, handle):
        """Takes hold of a comment, a picture or a text that was put on the page."""
        uid = self.pages[i].uid
        if not self.cache[uid].heavy:
            self._objects(i)                             # what is on the page itself, to line up with
        # whole: a corner keeps the shape (None: always), and Shift does the opposite
        whole = None if it["subject"].startswith("SonicText") else it["subject"] == "SonicImage"
        self.drag = {"annot": True, "uid": uid, "xref": it["xref"], "i": i, "start": pt, "handle": handle,
                     "rect": it["rect"], "orig": it["rect"], "moved": False, "whole": whole}

    def _press_grip(self, i, it, h, pos):
        x, y = self.page_rect(i).topLeft().toTuple()
        pt = ((pos.x() - x) / self.zoom, (pos.y() - y) / self.zoom)
        self.sel_text = None
        if it:
            self._take(i, it, pt, h)
        else:
            self._press_move(i, pt, pos, h)
        self.viewport().setCursor(self.ARROWS[h])
        self.viewport().update()

    def _press_move(self, i, pt, pos, handle=None):
        uid = self.pages[i].uid
        so = self.sel_obj
        d = {"obj": True, "i": i, "uid": uid, "start": pt, "pos": pos, "handle": handle, "moved": False, "whole": True}
        if not so or so["uid"] != uid or handle is None and not self.to_view(i, so["rect"]).adjusted(-3, -3, 3, 3).contains(pos):
            so = None
        if so is None:
            so = self.object_at(i, pt)
        if so is None:
            self.pick(None)
            self.drag = {"shape": "pickbox", "i": i, "uid": uid, "pts": [pt], "style": {"color": (0, 0, 0), "width": 1}, "pos": pos}
            return
        # a picture of the thing itself, to drag around until it is dropped
        self.sel_obj = self.hover = None
        q = self.to_view(i, so["rect"])
        seen = q.toAlignedRect().intersected(self.viewport().rect())
        d["ghost"] = (self.viewport().grab(seen), (seen.x() - q.x()) / max(1, q.width()), (seen.y() - q.y()) / max(1, q.height()),
                      seen.width() / max(1, q.width()), seen.height() / max(1, q.height()))
        d["orig"] = d["rect"] = so["rect"]
        self.pick(so)
        self.drag = d

    def _drop_move(self, d):
        so = self.sel_obj
        if not so or not d["moved"]:
            return
        new = dict(so, rect=tuple(d["rect"]))
        self.ghost = (d["uid"], d["rect"], d["ghost"], d["orig"], self.cache[d["uid"]].base_ck)        # stays up until the page is redrawn
        self.host.op("move_area", lambda r: self.pick(new), uid=d["uid"], rect=so["rect"], to=new["rect"], kind=so["kind"])

    def _ink(self, pix):
        """The same small picture in the colours of the paper on screen."""
        if not self.dark:
            return pix
        if self.inked[0] != pix.cacheKey():
            self.inked = pix.cacheKey(), QPixmap.fromImage(flip(pix.toImage()))
        return self.inked[1]

    def _paint_ghost(self, p, i, rect, g, orig):
        q, o = self.to_view(i, rect), self.to_view(i, orig)
        p.fillRect(o, QColor(0, 0, 0, 150) if self.dark else QColor(255, 255, 255, 150))
        p.setRenderHint(SMOOTH, True)
        p.setOpacity(.85)
        p.drawPixmap(QRectF(q.x() + g[1] * q.width(), q.y() + g[2] * q.height(), g[3] * q.width(), g[4] * q.height()), self._ink(g[0]), QRectF(g[0].rect()))
        p.setOpacity(1)
        p.setRenderHint(SMOOTH, False)

    # ---- mouse ----------------------------------------------------------
    def set_tool(self, t):
        if self.editor:
            self.editor.finish()
        self._lift()
        self.tool = t
        self.drag = None
        self.hover = None
        if t != "select":
            self.select_annot(None)
            self.sel_text = None
        self.pick(None)
        self._cursor()
        self.refresh()

    def _cursor(self):
        t = "hand" if self.space else self.tool
        if t == "rub":                                       # a ring as big as what it rubs out
            self.viewport().setCursor(theme.ring(self.styles["rub"]["width"], self.devicePixelRatioF()))
            return
        self.viewport().setCursor({"select": Qt.ArrowCursor, "hand": Qt.OpenHandCursor, "edit": Qt.IBeamCursor, "text": Qt.IBeamCursor,
                                   "note": Qt.PointingHandCursor, "move": Qt.ArrowCursor}.get(t, Qt.CrossCursor))

    def mousePressEvent(self, e):
        self._lift()
        self._drop_form(True)
        if self.editor:
            self.editor.finish()
            if e.button() == Qt.LeftButton:
                return
        pos = e.position()
        if e.button() == Qt.MiddleButton or (e.button() == Qt.LeftButton and (self.tool == "hand" or self.space)):
            self.drag = {"pan": pos, "h": self.horizontalScrollBar().value(), "v": self.verticalScrollBar().value()}
            self.viewport().setCursor(Qt.ClosedHandCursor)
            if self.space:
                self.space = -1      # used for panning, so letting go must not turn the page
            return
        if e.button() != Qt.LeftButton:
            return
        i, pt = self.at(pos)
        t = self.tool
        g = self.gripped(pos)
        if g:                                            # first of all, also where the corner hangs over the edge of the page
            self._press_grip(*g, pos)
            return
        if i is None:
            self.sel_text = None
            self.select_annot(None)
            self.viewport().update()
            return
        uid = self.pages[i].uid
        c = self.cache[uid]
        if t == "move" and not self.sel_annot and not self.hit_annot(i, pt):
            self._press_move(i, pt, pos)
            return
        if t == "move":
            self.pick(None)
        if t in ("select", "move"):
            it = self.hit_annot(i, pt)
            if it:
                self.sel_text = None
                self.select_annot((uid, it["xref"]))
                self._take(i, it, pt, None)
                return
            self.select_annot(None)
            if t == "move":
                self._press_move(i, pt, pos)
                return
            w = next((w for w in c.widgets or () if w["rect"][0] <= pt[0] <= w["rect"][2] and
                      w["rect"][1] <= pt[1] <= w["rect"][3] and not w["ro"]), None)
            if w:
                self._form_edit(i, w)
                return
            self.sel_text = None
            k = self.char_at(c, pt) if c.text else None
            self.drag = {"sel": uid, "i": i, "a": k, "pt": pt, "pos": pos}
            if k is None and c.text:
                self.drag["a"] = None
            self.viewport().update()
            return
        if t == "edit":
            ln = self.line_at(c, pt)
            if ln:
                self.hover = (uid, ln)
                self.drag = {"line": ln, "uid": uid, "i": i, "start": pt, "pos": pos, "now": pos}
            else:
                self.host.toast(theme.T("No editable text here. Writing drawn as lines (AutoCAD) or inside a scan can only be erased and typed again: Erase, then Add text.",
                                        "مفيش نص يتعدّل هنا. الكلام المرسوم خطوط (AutoCAD) أو اللي جوه سكان بيتمسح ويتكتب من جديد: مسح، وبعدها إضافة نص."))
            return
        if t == "text":
            self.open_text(uid, pt)
            return
        if t == "note":
            self.host.ask_note(uid, pt)
            return
        if t == "rub":
            self.drag = {"rub": True, "i": i, "uid": uid, "pts": [pt], "busy": False, "pos": pos}
            self._rub(self.drag)
            return
        st = dict(self.styles.get(t, {"color": (0, 0, 0), "width": 1}))
        self.drag = {"shape": t, "i": i, "uid": uid, "pts": [pt], "style": st, "pos": pos}
        if t in ("hl", "marker"):
            st["width"] = st.get("width", 18) / self.zoom      # as wide as it looks on screen, on a letter or on a big drawing
        if t in TEXTTOOLS and t != "marker" and c.text:
            self.drag["a"] = self.char_at(c, pt, near=True) if t != "hl" or self.beside_text(c, pt) else None
        self.viewport().update()

    def line_at(self, c, pt):
        if not c.text:
            return None
        best = None
        for ln in c.text["lines"]:
            b = ln["bbox"]
            if b[0] - 2 <= pt[0] <= b[2] + 2 and b[1] - 1 <= pt[1] <= b[3] + 1:
                a = (b[2] - b[0]) * (b[3] - b[1])
                if best is None or a < best[0]:
                    best = (a, ln)
        return best and best[1]

    def mouseMoveEvent(self, e):
        pos = e.position()
        d = self.drag
        self.host.main.dock_peek(pos.y())
        if self.ruler:
            self.ruler_y = pos.y()
            self.viewport().update()
        if d is None:
            if self.space:
                return
            g = self.gripped(pos)
            if (g and g[2]) != self.hot:
                self.hot = g and g[2]
                self.viewport().update()
            if g:
                self.hover = None
                self.viewport().setToolTip("")
                self.viewport().setCursor(self.ARROWS[g[2]])
                return
            i, pt = self.at(pos)
            if i is None:
                if self.hover:
                    self.hover = None
                    self.viewport().update()
                return
            c = self.cache[self.pages[i].uid]
            if self.tool == "edit":
                ln = self.line_at(c, pt)
                h = (self.pages[i].uid, ln) if ln else None
                if h != self.hover:
                    self.hover = h
                    self.viewport().update()
            elif self.tool == "move":
                uid = self.pages[i].uid
                so = self.sel_obj
                inside = so and so["uid"] == uid and self.to_view(i, so["rect"]).contains(pos)
                h = None if inside or self.hit_annot(i, pt) else self.object_at(i, pt)
                if h != self.hover:
                    self.hover = h
                    self.viewport().update()
                self.viewport().setCursor(Qt.SizeAllCursor if inside or h or self.hit_annot(i, pt) else Qt.CrossCursor)
            elif self.tool == "select":
                cur = Qt.ArrowCursor
                self.viewport().setToolTip("")
                it = self.hit_annot(i, pt)
                if it:
                    cur = Qt.SizeAllCursor
                    if it["text"] and not it["subject"].startswith("SonicText"):
                        self.viewport().setToolTip(it["text"])
                elif self.link_at(c, pt):
                    cur = Qt.PointingHandCursor
                    ln = self.link_at(c, pt)
                    self.viewport().setToolTip(ln[2] if ln[1] == "uri" else "")
                elif c.text and self.char_at(c, pt) is not None:
                    cur = Qt.IBeamCursor
                self.viewport().setCursor(cur)
            return
        if "pan" in d:
            self.horizontalScrollBar().setValue(int(d["h"] - (pos.x() - d["pan"].x())))
            self.verticalScrollBar().setValue(int(d["v"] - (pos.y() - d["pan"].y())))
            return
        i, pt = self.at(pos, d["i"])
        if d.get("handle") is not None:                  # a side may be pulled past the edge of the paper
            q = self.page_rect(d["i"])
            pt = ((pos.x() - q.x()) / self.zoom, (pos.y() - q.y()) / self.zoom)
        if d.get("annot") or d.get("obj"):
            dx, dy = pt[0] - d["start"][0], pt[1] - d["start"][1]
            if abs(dx) + abs(dy) > 2 / self.zoom:
                d["moved"] = True
            if not d["moved"]:
                return
            d["rect"] = tuple(self._dragged(d, dx, dy, e.modifiers()))
        elif "sel" in d:
            c = self.cache[d["sel"]]
            if c.text:
                if d["a"] is None and (pos - d["pos"]).manhattanLength() > 5:
                    d["a"] = self.char_at(c, d["pt"], near=True)
                b = self.char_at(c, pt, near=True)
                if d["a"] is not None and b is not None and (pos - d["pos"]).manhattanLength() > 3:
                    self.sel_text = (d["sel"], d["a"], b)
        elif d.get("line"):
            d["now"] = pos
        elif d.get("rub"):
            if math.dist(pt, d["pts"][-1]) * self.zoom > 1.5:
                d["pts"].append(pt)
                self._rub(d)
        elif "shape" in d:
            k = d["shape"]
            c = self.cache[d["uid"]]
            if k in TEXTTOOLS and d.get("a") is not None:
                b = self.char_at(c, pt, near=True)
                if b is not None:
                    d["style"]["rects"] = self.range_rects(c, d["a"], b)
                d["pts"] = [d["pts"][0], pt]
            elif k in ("hl", "marker") and e.modifiers() & Qt.ShiftModifier:
                a = d["pts"][0]
                d["pts"] = [a, (pt[0], a[1]) if abs(pt[0] - a[0]) > abs(pt[1] - a[1]) else (a[0], pt[1])]
            elif k in ("pen", "hl", "marker"):
                if math.dist(pt, d["pts"][-1]) * self.zoom > 1.5:
                    d["pts"].append(pt)
            else:
                if e.modifiers() & Qt.ShiftModifier:
                    a = d["pts"][0]
                    dx, dy = pt[0] - a[0], pt[1] - a[1]
                    if k in ("line", "arrow", "measure"):
                        pt = (pt[0], a[1]) if abs(dx) > abs(dy) else (a[0], pt[1])
                    else:
                        m = max(abs(dx), abs(dy))
                        pt = (a[0] + math.copysign(m, dx), a[1] + math.copysign(m, dy))
                d["pts"] = [d["pts"][0], pt]
        self.viewport().update()

    def _rub(self, d, last=False):
        """The eraser works while the hand moves: what it went over since the last time goes to the engine."""
        if last or not d["busy"]:
            way, d["pts"] = d["pts"], d["pts"][-1:]
            d["busy"] = True

            def back(r):
                d["busy"] = False
                if last:
                    self.host.rubbed(r["hit"])
                elif len(d["pts"]) > 1 and self.drag is d:
                    self._rub(d)
            self.host.op("rub", back, uid=d["uid"], pts=way, size=self.styles["rub"]["width"] / self.zoom, last=last)

    def _lift(self):
        """The eraser leaves the paper, also when something else gets in between."""
        if self.drag and self.drag.get("rub"):
            d, self.drag = self.drag, None
            self._rub(d, True)

    def mouseReleaseEvent(self, e):
        self._lift()
        d, self.drag = self.drag, None
        if not d:
            return
        if "pan" in d:
            self._cursor()
            return
        if d.get("obj"):
            self._drop_move(d)
        elif d.get("annot"):
            if d["moved"]:
                it = self.annot_item()
                if it:
                    dx, dy = d["rect"][0] - it["rect"][0], d["rect"][1] - it["rect"][1]
                    if d["handle"] is None and it.get("img"):
                        it["x"] += dx
                        it["y"] += dy
                    elif it.get("img"):
                        o, n, k = it["rect"], d["rect"], it.get("k", (1, 1))
                        kx, ky = (n[2] - n[0]) / max(.1, o[2] - o[0]), (n[3] - n[1]) / max(.1, o[3] - o[1])
                        it.update(x=n[0] + (it["x"] - o[0]) * kx, y=n[1] + (it["y"] - o[1]) * ky, k=(k[0] * kx, k[1] * ky), part=None)
                    it["rect"] = d["rect"]
                self.host.op("set_annot_rect", uid=d["uid"], xref=d["xref"], rect=d["rect"])
        elif "sel" in d:
            if not self.sel_text:
                c = self.cache[d["sel"]]
                ln = self.link_at(c, d["pt"])
                if ln:
                    self.host.follow(ln, self.pages[d["i"]].src)
        elif d.get("line"):
            mv = d["now"] - d["pos"]
            if mv.manhattanLength() < 5:
                self.open_line(d["uid"], d["line"])
            else:
                st = self.line_style(d["line"])
                self.host.op("edit_line", uid=d["uid"], ln=d["line"], text=d["line"]["text"], style=st,
                             move=(mv.x() / self.zoom, mv.y() / self.zoom))
                self.hover = None
        elif "shape" in d:
            self._finish_shape(d)
        self.viewport().update()

    def _finish_shape(self, d):
        k, uid, pts, st = d["shape"], d["uid"], d["pts"], d["style"]
        a, b = pts[0], pts[-1]
        r = norm(a, b)
        big = math.dist(a, b) * self.zoom > 5
        if k in TEXTTOOLS:
            if d.get("a") is None and k in ("hl", "marker"):
                if len(pts) > 1 and any(math.dist(a, p) * self.zoom > 5 for p in pts):
                    pts = steady(pts, st["width"])
                    self.preview = (uid, "marker", pts, st)
                    self.host.op("add_annot", uid=uid, kind="marker", pts=pts, style=st)
                return
            if st.get("rects"):
                self.preview = (uid, k, pts, st)
                self.host.op("add_annot", uid=uid, kind="highlight" if k == "hl" else k, pts=[], style=st)
        elif k == "pen" and len(pts) > 1:
            self.preview = (uid, k, pts, st)
            self.host.op("add_annot", uid=uid, kind=k, pts=pts, style=st)
        elif k in SHAPES and big:
            if k in ("rect", "ellipse", "cloud") and (r[2] - r[0] < 3 or r[3] - r[1] < 3):
                return
            self.preview = (uid, k, [a, b], st)
            self.host.op("add_annot", uid=uid, kind=k, pts=[a, b], style=st)
        elif k == "erase" and big:
            self.host.op("erase", uid=uid, rects=[r])
        elif k == "pickbox" and big:
            self.pick({"uid": uid, "rect": r, "kind": "area"})
        elif k == "snip" and big:
            self.host.snip(uid, r)
        elif k == "crop" and big:
            self.host.crop(uid, r)
        elif k == "image":
            self.host.place_image(uid, r if big else (a[0], a[1], a[0] + 180, a[1] + 180))
        elif k == "measure" and big:
            self.drag = d
            d["frozen"] = True
            QTimer.singleShot(0, self.viewport().update)
            self.drag = None
            self.host.measured(self.measure_text(a, b))

    def mouseDoubleClickEvent(self, e):
        i, pt = self.at(e.position())
        if i is None or e.button() != Qt.LeftButton:
            return
        uid = self.pages[i].uid
        c = self.cache[uid]
        if self.tool == "select":
            it = self.hit_annot(i, pt)
            if it:
                if it["subject"].startswith("SonicText:"):
                    st = json.loads(it["subject"][10:])
                    self.open_text(uid, it["rect"][:2], it["text"], st, it["xref"])
                else:
                    self.host.ask_note(uid, pt, it)
                return
            k = self.char_at(c, pt) if c.text else None
            if k is not None:
                ch = c.text["chars"]
                ln = next(l for l in c.text["lines"] if l["s"] <= k < l["e"])
                a = b = k
                while a > ln["s"] and not ch[a - 1].isspace():
                    a -= 1
                while b < ln["e"] - 1 and not ch[b + 1].isspace():
                    b += 1
                self.sel_text = (uid, a, b)
                self.viewport().update()
        else:
            self.mousePressEvent(e)

    def link_at(self, c, pt):
        if c.text:
            for ln in c.text["links"]:
                r = ln[0]
                if r[0] <= pt[0] <= r[2] and r[1] <= pt[1] <= r[3]:
                    return ln
        return None

    # ---- inline editing -------------------------------------------------
    def line_style(self, ln):
        fam, b, i = split_name(ln["font"])
        col = ln["color"]
        show = next((f for f in theme.writing_fonts() if f.lower().replace(" ", "") == fam), None)
        return {"family": ln["font"], "show": show or "Arial", "size": round(ln["size"], 2),
                "bold": b or bool(ln["flags"] & 16), "italic": i or bool(ln["flags"] & 2),
                "color": ((col >> 16 & 255) / 255, (col >> 8 & 255) / 255, (col & 255) / 255)}

    def open_line(self, uid, ln):
        self.editor = Inline(self, uid, ln["bbox"][:2], ln["text"], self.line_style(ln), line=ln)
        self.editing.emit(self.editor)

    def open_text(self, uid, pt, text="", style=None, xref=None):
        self.editor = Inline(self, uid, tuple(pt), text, style or self.styles["text"], xref=xref)
        self.editing.emit(self.editor)
        self.viewport().update()

    # ---- forms ----------------------------------------------------------
    def _form_edit(self, i, w):
        uid = self.pages[i].uid
        r = self.to_view(i, w["rect"]).toRect()
        if w["type"] == 2:                      # checkbox
            on = str(w["value"]).lower() in ("off", "false", "", "none")
            self.host.op("set_widget", uid=uid, xref=w["xref"], value=on)
            return
        if w["type"] == 5:                      # radio
            self.host.op("set_widget", uid=uid, xref=w["xref"], value=True)
            return
        if w["type"] in (3, 4):
            f = QComboBox(self.viewport())
            ch = [c if isinstance(c, str) else c[-1] for c in w["choices"] or ()]
            f.addItems(ch)
            f.setCurrentText(str(w["value"] or ""))
            f.activated.connect(lambda: self._drop_form(True))
            val = f.currentText
        elif w["type"] == 7:
            f = QLineEdit(str(w["value"] or ""), self.viewport())
            f.returnPressed.connect(lambda: self._drop_form(True))
            val = f.text
        else:
            return
        f.setGeometry(r.adjusted(-2, -4, 2, 4))
        f.show()
        f.setFocus()
        old = str(w["value"] or "")
        self.formw = (f, lambda: val() != old and self.host.op("set_widget", uid=uid, xref=w["xref"], value=val()))

    def _drop_form(self, ok=False):
        if self.formw:
            (f, commit), self.formw = self.formw, None
            if ok:
                commit()
            f.hide()
            f.deleteLater()

    # ---- keyboard, wheel ------------------------------------------------
    def wheelEvent(self, e):
        d = e.angleDelta()
        zooming = bool(e.modifiers() & Qt.ControlModifier) != self.wheel_zoom
        if zooming:
            if d.y():
                self.set_zoom(self.zoom * 1.0017 ** d.y(), e.position())
        else:
            px = e.pixelDelta()
            dx, dy = (px.x(), px.y()) if not px.isNull() else (d.x() * .9, d.y() * .9)
            if e.modifiers() & Qt.ShiftModifier:
                dx, dy = dy, 0
            hb, vb = self.horizontalScrollBar(), self.verticalScrollBar()
            hb.setValue(int(hb.value() - dx))
            if self.paged and dy and vb.value() == (vb.maximum() if dy < 0 else 0):
                now = time.perf_counter()
                self.push = self.push + dy if self.push * dy >= 0 else dy
                if abs(self.push) >= 60 and now - self.turned > .22:      # one notch, one sheet; a spinning touchpad does not fly through
                    self.turn(1 if dy < 0 else -1, dy > 0)
            else:
                self.push = 0
                vb.setValue(int(vb.value() - dy))
        e.accept()

    def keyPressEvent(self, e):
        k = e.key()
        vb = self.verticalScrollBar()
        if e.matches(QKeySequence.Copy):
            t = self.selected_text()
            if t:
                QApplication.clipboard().setText(t)
                self.host.toast(theme.T("Copied", "اتنسخ"))
        elif e.matches(QKeySequence.SelectAll) and self.pages:
            c = self.cache[self.pages[self.cur].uid]
            if c.text and c.text["chars"]:
                self.sel_text = (self.pages[self.cur].uid, 0, len(c.text["chars"]) - 1)
                self.viewport().update()
        elif k in (Qt.Key_Delete, Qt.Key_Backspace) and self.delete_selected():
            pass
        elif k == Qt.Key_Escape:
            self.sel_text = None
            self.drag = None
            self.select_annot(None)
            self.pick(None)
            self.host.escape()
            self.viewport().update()
        elif self.host.main.reading and not e.modifiers() and e.nativeVirtualKey() in (0x50, 0x4C):      # P, L on any keyboard language
            self.host.main.auto_scroll() if e.nativeVirtualKey() == 0x50 else self.host.main.ruler()
        elif k == Qt.Key_Space:
            if not e.isAutoRepeat() and self.space is None:
                self.space = time.perf_counter()
                self._cursor()
        elif k == Qt.Key_PageDown:
            self.page_step(1)
        elif k == Qt.Key_PageUp:
            self.page_step(-1)
        elif k == Qt.Key_Home:
            self.goto(0)
        elif k == Qt.Key_End:
            self.goto(len(self.pages) - 1)
        elif k in (Qt.Key_Down, Qt.Key_Up):
            self.step(1 if k == Qt.Key_Down else -1, 70)
        elif k in (Qt.Key_Right, Qt.Key_Left):
            hb = self.horizontalScrollBar()
            if hb.maximum():
                hb.setValue(hb.value() + (70 if k == Qt.Key_Right else -70))
            else:
                self.turn(1 if k == Qt.Key_Right else -1)
        else:
            super().keyPressEvent(e)

    def keyReleaseEvent(self, e):
        if e.key() == Qt.Key_Space and not e.isAutoRepeat() and self.space is not None:
            tap = self.space > 0 and time.perf_counter() - self.space < .3
            self.space = None
            self._cursor()
            if tap:
                self.page_step(1)
        else:
            super().keyReleaseEvent(e)

    def focusOutEvent(self, e):
        if self.space is not None:
            self.space = None
            self._cursor()
        super().focusOutEvent(e)

    def _one_page(self):
        return self.pages and self.pages[self.cur].h * self.zoom <= self.viewport().height()

    def contextMenuEvent(self, e):
        self.host.context_menu(self, e.pos(), e.globalPos())
