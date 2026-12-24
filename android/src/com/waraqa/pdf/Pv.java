package com.waraqa.pdf;

import android.content.Context;
import android.graphics.*;
import android.view.*;
import android.widget.OverScroller;
import com.artifex.mupdf.fitz.Cookie;
import java.util.*;
import java.util.concurrent.*;

/** The pages: scrolling, zooming, drawing in pieces, and the marking tools. Lengths inside are in "units": every page is W units wide. */
final class Pv extends View {
    static final int NONE = 0, HL = 1, UNDER = 2, STRIKE = 3, PEN = 4, RECT = 5, OVAL = 6, LINE = 7, ARROW = 8, CLOUD = 9, TEXT = 10, NOTE = 11, SIGN = 12, SNIP = 13;
    static final int T = 768;
    static final float W = 600, GAP = 9;

    interface Host {
        void tapped();
        void moved(int page, boolean hand);
        void drawn(int tool, int page, List<PointF> pts);
        void marked(int tool, int page, RectF[] lines);
        void placed(int tool, int page, PointF at);
        void snipped(int page, RectF box);
        void picked(Book.Hit hit);
        void selected(String text);
        void link(int page, float x, float y);
    }

    private static final class Tile { Bitmap b; int ver, x, y; float s; long key; }
    private static final class Look { Bitmap base; float s; int ver = -1; boolean fly; final HashMap<String, Tile> tiles = new HashMap<>(); final HashMap<String, Cookie> busy = new HashMap<>(); }
    static final class Wait { int tool, page, color, ver; float width; List<PointF> pts; RectF[] lines; }

    Host host;
    Book book;
    Skin skin = Skin.of(0, false);
    private float[] top = {0};
    private float z = 1, sx, sy;                    // screen pixels per unit, and how far we are scrolled, in pixels
    private int cur = -1;
    private Look[] looks = {};
    private final LinkedHashSet<Tile> old = new LinkedHashSet<>();
    private long bytes;
    private final long most = Math.min(420L << 20, Runtime.getRuntime().maxMemory() * 3 / 4);
    private final int hands = Math.max(2, Math.min(4, Runtime.getRuntime().availableProcessors() - 2));
    private final ExecutorService pool = Executors.newFixedThreadPool(hands, r -> { Thread t = new Thread(r, "draw"); t.setPriority(Thread.NORM_PRIORITY - 1); return t; });
    private int working;
    private final Paint pic = new Paint(Paint.FILTER_BITMAP_FLAG), fill = new Paint(), pen = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final OverScroller fling;
    private final ScaleGestureDetector pinch;
    private final GestureDetector taps;
    private boolean pinching, dragging, moved, zooming;
    // tools
    int tool, color = 0xFFE53935; float width = 1.6f;      // width in units, the same on a letter and on an A1 sheet
    private List<PointF> pts; private int ptPage = -1; private RectF[] lines;
    final List<Wait> waits = new ArrayList<>();
    Book.Hit hit; private float hx, hy, gx, gy; private boolean carry;
    private PointF selFrom; private int selPage = -1; RectF[] sel; String selText;
    List<Book.Found> found = new ArrayList<>(); int foundAt = -1;
    // reading
    float lineSec = 7; boolean playing, ruler; private long last; private float carryY;

    Pv(Context c) {
        super(c);
        fling = new OverScroller(c);
        setFocusable(true);
        pinch = new ScaleGestureDetector(c, new ScaleGestureDetector.SimpleOnScaleGestureListener() {
            @Override public boolean onScaleBegin(ScaleGestureDetector d) { pinching = true; dropStroke(); fling.forceFinished(true); return true; }
            @Override public boolean onScale(ScaleGestureDetector d) { zoomTo(z * d.getScaleFactor(), d.getFocusX(), d.getFocusY()); return true; }
            @Override public void onScaleEnd(ScaleGestureDetector d) { pinching = false; since = System.nanoTime(); pump(); }
        });
        pinch.setQuickScaleEnabled(false);
        taps = new GestureDetector(c, new GestureDetector.SimpleOnGestureListener() {
            @Override public boolean onDown(MotionEvent e) { return true; }
            @Override public boolean onSingleTapConfirmed(MotionEvent e) { tap(e.getX(), e.getY()); return true; }
            @Override public boolean onSingleTapUp(MotionEvent e) { if (tool == TEXT || tool == NOTE || tool == SIGN) { place(e.getX(), e.getY()); return true; } return false; }
            @Override public boolean onDoubleTap(MotionEvent e) { if (tool == NONE) { float fit = fit(); animateZoom(z > fit * 1.4f ? fit : fit * 2.8f, e.getX(), e.getY()); } return true; }
            @Override public void onLongPress(MotionEvent e) { if (tool == NONE && !pinching && !moved) startSelect(e.getX(), e.getY()); }
        });
    }

    // ---- layout ---------------------------------------------------------
    void show(Book b) {
        book = b;
        clearAll();
        looks = new Look[b.sheets.length];
        layoutPages(); z = fit(); sx = sy = 0; cur = -1; since = System.nanoTime();
        clamp(); go();
    }
    private float k(int i) { return W / book.sheets[i].w; }                    // units per point
    float wide(int i) { return width / k(i); }
    float points(int i, float units) { return units / k(i); }
    private float high(int i) { return book.sheets[i].h * k(i); }
    float fit() { return getWidth() / W; }
    private float least() { float m = fit(); int c = Math.max(0, cur); if (c < top.length - 1) m = Math.min(m, getHeight() / (high(c) + GAP)); return Math.max(m, fit() * .25f); }
    private void layoutPages() {
        top = new float[book.sheets.length + 1];
        float y = 0;
        for (int i = 0; i < book.sheets.length; i++) { top[i] = y; y += high(i) + GAP; }
        top[book.sheets.length] = Math.max(0, y - GAP);
    }
    /** Pages were added, removed, turned or measured: stay where we are. */
    void changed(boolean fresh) {
        int c = Math.max(0, cur); float in = c < top.length ? sy / z - top[c] : 0;
        if (fresh || looks.length != book.sheets.length) { clearAll(); looks = new Look[book.sheets.length]; }
        layoutPages();
        c = Math.min(c, book.sheets.length - 1);
        sy = (top[c] + in) * z; clamp(); go();
    }
    @Override protected void onSizeChanged(int w, int h, int ow, int oh) {
        if (book == null || w == 0) return;
        float y = sy / z;
        if (ow > 0) { z *= (float) w / ow; sx *= (float) w / ow; } else z = fit();
        sy = y * z; clamp(); go();
    }
    private void clamp() {
        if (book == null) return;
        float w = W * z, h = top[top.length - 1] * z;
        sx = w <= getWidth() ? (w - getWidth()) / 2 : Math.max(0, Math.min(sx, w - getWidth()));
        sy = h <= getHeight() ? (h - getHeight()) / 2 : Math.max(0, Math.min(sy, h - getHeight()));
    }
    private int at(float y) { int a = 0, b = top.length - 2; while (a < b) { int m = (a + b + 1) / 2; if (top[m] <= y) a = m; else b = m - 1; } return Math.max(0, a); }
    private int first() { return at(sy / z); }
    private int last() { return at((sy + getHeight()) / z); }
    int page() { return Math.max(0, cur); }
    float zoom() { return z / fit(); }
    private void zoomTo(float n, float fx, float fy) {
        n = Math.max(least(), Math.min(n, fit() * 60));
        float ux = (sx + fx) / z, uy = (sy + fy) / z;
        z = n; sx = ux * z - fx; sy = uy * z - fy;
        clamp(); go();
    }
    private void animateZoom(float to, float fx, float fy) {
        zooming = true;
        android.animation.ValueAnimator a = android.animation.ValueAnimator.ofFloat(z, to);
        a.setDuration(200);
        a.addUpdateListener(v -> zoomTo((Float) v.getAnimatedValue(), fx, fy));
        a.addListener(new android.animation.AnimatorListenerAdapter() { @Override public void onAnimationEnd(android.animation.Animator x) { zooming = false; since = System.nanoTime(); pump(); } });
        a.start();
    }
    void goTo(int p, float yPt) {
        if (book == null || p < 0 || p >= book.sheets.length) return;
        fling.forceFinished(true);
        sy = (top[p] + yPt * k(p)) * z - (yPt > 0 ? getHeight() * .3f : 0);
        clamp(); go();
    }
    void showBox(int p, RectF r) {
        Book.Sheet s = book.sheets[p];
        float x = (r.centerX() - s.x0) * k(p) * z;
        if (x < sx || x > sx + getWidth()) sx = x - getWidth() / 2f;
        goTo(p, Math.max(.1f, r.top - s.y0));
    }
    private void go() {
        if (book != null && top.length > 1) {
            int c = at((sy + getHeight() * .4f) / z);
            if (c != cur) { cur = c; if (host != null) host.moved(c, dragging); }
        }
        invalidate(); pump();
    }

    // screen <-> page points
    private float px(int p, float x) { return (x - book.sheets[p].x0) * k(p) * z - sx; }
    private float py(int p, float y) { return (top[p] + (y - book.sheets[p].y0) * k(p)) * z - sy; }
    private int pageAt(float y) { return at((sy + y) / z); }
    private PointF pt(int p, float x, float y) {
        Book.Sheet s = book.sheets[p]; float q = z * k(p);
        return new PointF(Math.max(s.x0, Math.min(s.x0 + s.w, (x + sx) / q + s.x0)), Math.max(s.y0, Math.min(s.y0 + s.h, ((y + sy) / z - top[p]) / k(p) + s.y0)));
    }
    private RectF screen(int p, RectF r) { return new RectF(px(p, r.left), py(p, r.top), px(p, r.right), py(p, r.bottom)); }

    // ---- making the pictures -------------------------------------------
    private Look look(int i) { return looks[i] == null ? looks[i] = new Look() : looks[i]; }
    private float baseScale(int i) { Book.Sheet s = book.sheets[i]; return Math.min(fit() * k(i), (float) Math.sqrt(4e6 / (s.w * s.h))); }

    private long since;
    void pump() {
        if (book == null || book.closed || getWidth() == 0 || top.length < 2) return;
        int a = first(), b = last();
        for (int i = a; i <= b; i++) { Book.Sheet s = book.sheets[i]; s.used = System.nanoTime(); if (s.body == null) book.need(i, this::go); }
        if (!pinching && !zooming) cancelOld(a, b);
        while (working < hands) if (!next(a, b)) break;
        if (working == 0) {
            for (int i : new int[]{b + 1, a - 1}) if (i >= 0 && i < book.sheets.length && book.sheets[i].body == null) { book.need(i, this::go); break; }
            if (cur >= 0 && cur < book.sheets.length) book.needText(cur, this::invalidate);
        }
        if (working == 0) trim(a, b);
        if (since != 0 && sharp()) { android.util.Log.i("waraqa", "sharp after " + (System.nanoTime() - since) / 1000000 + " ms, zoom " + zoom()); since = 0; }
    }
    private void cancelOld(int a, int b) {
        for (int i = 0; i < looks.length; i++) if (looks[i] != null && !looks[i].busy.isEmpty()) {
            String mine = Float.toString(z * k(i)) + "/";
            for (Map.Entry<String, Cookie> e : looks[i].busy.entrySet()) if (i < a || i > b || !e.getKey().startsWith(mine)) e.getValue().abort();
        }
    }
    private boolean next(int a, int b) {
        for (int i = a; i <= b; i++) if (wantBase(i)) { drawBase(i); return true; }
        if (!pinching && !zooming) {
            float best = 0; int bp = -1, bx = 0, by = 0;
            for (int i = a; i <= b; i++) {
                if (!wantTiles(i)) continue;
                Look l = look(i); int[] g = grid(i); float s = z * k(i);
                for (int y = g[1]; y <= g[3]; y++) for (int x = g[0]; x <= g[2]; x++) {
                    String key = s + "/" + x + "," + y; Tile t = l.tiles.get(key);
                    if (t != null && t.ver == book.sheets[i].ver || l.busy.containsKey(key)) continue;
                    float d = Math.abs(left(i) + (x + .5f) * T - getWidth() / 2f) + Math.abs(topOf(i) + (y + .5f) * T - getHeight() / 2f);
                    if (bp < 0 || d < best) { best = d; bp = i; bx = x; by = y; }
                }
            }
            if (bp >= 0) { drawTile(bp, bx, by); return true; }
        }
        for (int i : new int[]{b + 1, a - 1}) if (i >= 0 && i < looks.length && wantBase(i)) { drawBase(i); return true; }
        return false;
    }
    private int left(int i) { return Math.round(-sx); }
    private int topOf(int i) { return Math.round(top[i] * z - sy); }
    private boolean wantBase(int i) {
        Book.Sheet s = book.sheets[i]; Look l = look(i);
        return s.body != null && !l.fly && (l.base == null || l.ver != s.ver || Math.abs(l.s - baseScale(i)) > 1e-4f && !pinching);
    }
    private boolean wantTiles(int i) { return book.sheets[i].body != null && look(i).base != null && Math.abs(look(i).s - z * k(i)) > 1e-4f * z; }
    /** First and last piece of a page now on screen. */
    private int[] grid(int i) {
        Book.Sheet s = book.sheets[i]; float q = z * k(i);
        int w = (int) Math.ceil(s.w * q), h = (int) Math.ceil(s.h * q), l = left(i), t = topOf(i);
        return new int[]{Math.max(0, Math.floorDiv(-l, T)), Math.max(0, Math.floorDiv(-t, T)), Math.min((w - 1) / T, Math.floorDiv(getWidth() - 1 - l, T)), Math.min((h - 1) / T, Math.floorDiv(getHeight() - 1 - t, T))};
    }
    private void drawBase(int i) {
        final Look l = look(i); final Book.Sheet s = book.sheets[i]; final float q = baseScale(i); final int ver = s.ver;
        l.fly = true;
        job(s, q, 0, 0, Math.max(1, (int) Math.ceil(s.w * q)), Math.max(1, (int) Math.ceil(s.h * q)), null, b -> {
            l.fly = false;
            if (b == null || i >= looks.length || looks[i] != l) return;
            if (l.base != null) bytes -= l.base.getAllocationByteCount();
            l.base = b; l.s = q; l.ver = ver; bytes += b.getAllocationByteCount();
        });
    }
    private void drawTile(int i, int x, int y) {
        final Look l = look(i); final Book.Sheet s = book.sheets[i]; final float q = z * k(i); final int ver = s.ver; final String key = q + "/" + x + "," + y;
        final Cookie ck = new Cookie();
        l.busy.put(key, ck);
        int w = Math.min(T, (int) Math.ceil(s.w * q) - x * T), h = Math.min(T, (int) Math.ceil(s.h * q) - y * T);
        job(s, q, x * T, y * T, Math.max(1, w), Math.max(1, h), ck, b -> {
            l.busy.remove(key);
            if (b == null || i >= looks.length || looks[i] != l) return;
            Tile t = new Tile(); t.b = b; t.ver = ver; t.x = x * T; t.y = y * T; t.s = q;
            Tile o = l.tiles.put(key, t);
            if (o != null) { old.remove(o); bytes -= o.b.getAllocationByteCount(); }
            old.add(t); bytes += b.getAllocationByteCount();
        });
    }
    private void job(Book.Sheet s, float q, int x, int y, int w, int h, Cookie ck, Book.Got<Bitmap> done) {
        final Book.Ref body = s.body.hold(), marks = s.marks.hold();
        final Book bk = book;
        working++;
        pool.execute(() -> {
            Bitmap b = null; boolean stop = false;
            try { b = Book.draw(body, marks, s.x0, s.y0, q, x, y, w, h, ck); stop = ck != null && ck.getIncomplete(); } catch (Throwable e) { android.util.Log.e("waraqa", "draw", e); }
            body.drop(); marks.drop();
            final Bitmap r = stop ? null : b;
            post(() -> { working--; if (ck != null) ck.destroy(); if (bk == book) { done.got(r); settleWaits(); invalidate(); pump(); } });
        });
    }
    private void trim(int a, int b) {
        for (int i = 0; i < looks.length && bytes > most; i++) if (looks[i] != null && (i < a - 2 || i > b + 2)) forget(i);
        if (bytes <= most) return;
        for (Iterator<Tile> it = old.iterator(); it.hasNext() && bytes > most * .8; ) {
            Tile t = it.next(); boolean seen = false;
            for (int i = a; i <= b; i++) if (Math.abs(t.s - z * k(i)) < 1e-4f * z && look(i).tiles.containsValue(t)) seen = true;
            if (seen) continue;
            for (Look l : looks) if (l != null) l.tiles.values().remove(t);
            bytes -= t.b.getAllocationByteCount(); it.remove();
        }
    }
    private void forget(int i) {
        Look l = looks[i]; if (l == null) return;
        if (l.base != null) bytes -= l.base.getAllocationByteCount();
        for (Tile t : l.tiles.values()) { bytes -= t.b.getAllocationByteCount(); old.remove(t); }
        for (Cookie c : l.busy.values()) c.abort();
        looks[i] = null;
    }
    private void clearAll() { for (int i = 0; i < looks.length; i++) forget(i); waits.clear(); hit = null; sel = null; pts = null; lines = null; found = new ArrayList<>(); foundAt = -1; old.clear(); bytes = 0; }
    boolean sharp() {
        if (book == null || working > 0) return false;
        for (int i = first(); i <= last(); i++) {
            if (book.sheets[i].body == null || look(i).base == null) return false;
            if (wantTiles(i)) { int[] g = grid(i); for (int y = g[1]; y <= g[3]; y++) for (int x = g[0]; x <= g[2]; x++) { Tile t = look(i).tiles.get(z * k(i) + "/" + x + "," + y); if (t == null || t.ver != book.sheets[i].ver) return false; } }
        }
        return true;
    }
    /** A drawn line stays on top until the page itself has it. */
    private void settleWaits() {
        for (Iterator<Wait> it = waits.iterator(); it.hasNext(); ) {
            Wait w = it.next();
            if (w.page >= looks.length) { it.remove(); continue; }
            if (w.ver == 0 || book.sheets[w.page].ver < w.ver) continue;
            boolean ok = look(w.page).ver >= w.ver;
            if (ok && wantTiles(w.page)) { int[] g = grid(w.page); for (int y = g[1]; y <= g[3] && ok; y++) for (int x = g[0]; x <= g[2] && ok; x++) { Tile t = look(w.page).tiles.get(z * k(w.page) + "/" + x + "," + y); ok = t != null && t.ver >= w.ver; } }
            if (ok || w.page < first() || w.page > last()) it.remove();
        }
    }

    // ---- painting --------------------------------------------------------
    void wear(Skin s) { skin = s; pic.setColorFilter(s.filter()); invalidate(); }

    @Override protected void onDraw(Canvas c) {
        c.drawColor(skin.canvas);
        if (book == null || top.length < 2 || looks.length != book.sheets.length) return;
        Rect src = new Rect(); RectF dst = new RectF();
        int a = first(), b = last();
        for (int i = a; i <= b; i++) {
            Book.Sheet s = book.sheets[i]; Look l = look(i); float q = z * k(i); int x = left(i), y = topOf(i); float w = W * z, h = high(i) * z;
            fill.setStyle(Paint.Style.FILL); fill.setColor(skin.sheet());
            c.drawRect(x, y, x + w, y + h, fill);
            c.save(); c.clipRect(x, y, x + w, y + h);
            boolean tiles = wantTiles(i), full = tiles;
            int[] g = tiles ? grid(i) : null;
            if (tiles) for (int ty = g[1]; ty <= g[3]; ty++) for (int tx = g[0]; tx <= g[2]; tx++) if (!l.tiles.containsKey(q + "/" + tx + "," + ty)) full = false;
            if (!full && l.base != null) {
                float f = q / l.s;
                if (Math.abs(f - 1) < 1e-4) c.drawBitmap(l.base, x, y, pic);
                else { dst.set(x, y, x + l.base.getWidth() * f, y + l.base.getHeight() * f); c.drawBitmap(l.base, null, dst, pic); }
                if (tiles || Math.abs(f - 1) > 1e-4) for (Tile t : l.tiles.values()) if (t.s != q && t.s > l.s) {
                    float e = q / t.s; dst.set(x + t.x * e, y + t.y * e, x + (t.x + t.b.getWidth()) * e, y + (t.y + t.b.getHeight()) * e);
                    if (dst.right > 0 && dst.bottom > 0 && dst.left < getWidth() && dst.top < getHeight()) c.drawBitmap(t.b, null, dst, pic);
                }
            }
            if (tiles) for (int ty = g[1]; ty <= g[3]; ty++) for (int tx = g[0]; tx <= g[2]; tx++) {
                Tile t = l.tiles.get(q + "/" + tx + "," + ty);
                if (t != null) { c.drawBitmap(t.b, x + t.x, y + t.y, pic); old.remove(t); old.add(t); }
            }
            if (l.base == null) {
                pen.setStyle(Paint.Style.FILL); pen.setColor(skin.dim); pen.setTextSize(14 * getResources().getDisplayMetrics().scaledDensity); pen.setTextAlign(Paint.Align.CENTER);
                c.drawText(s.bad ? Main.T("This page could not be drawn", "الصفحة دي ما اترسمتش") : Main.T("Opening…", "بتفتح…"), x + w / 2, Math.max(y + 60, Math.min(y + h / 2, getHeight() / 2f)), pen);
            }
            for (int n = 0; n < found.size(); n++) { Book.Found f = found.get(n); if (f.page == i) for (RectF r : f.boxes) { fill.setColor(n == foundAt ? 0x99FF8A00 : 0x66FFD23F); RectF v = screen(i, r); v.inset(-2, -2); c.drawRect(v, fill); } }
            if (sel != null && selPage == i) { fill.setColor(0x555B9BFF); for (RectF r : sel) c.drawRect(screen(i, r), fill); }
            for (Wait v : waits) if (v.page == i) shape(c, i, v.tool, v.pts, v.lines, v.color, v.width);
            if (pts != null && ptPage == i) shape(c, i, tool, pts, lines, color, wide(i));
            c.restore();
            if (hit != null && hit.page == i) {
                RectF v = screen(i, hit.box); v.offset(hx * q, hy * q); v.inset(-8, -8);
                pen.setStyle(Paint.Style.STROKE); pen.setColor(skin.accent); pen.setStrokeWidth(4); pen.setPathEffect(new DashPathEffect(new float[]{14, 9}, 0)); c.drawRoundRect(v, 8, 8, pen); pen.setPathEffect(null);
            }
        }
        if (ruler) {
            float mid = getHeight() * .4f, half = Math.max(34 * getResources().getDisplayMetrics().density, 16 * z);
            fill.setColor(skin.canvas & 0xFFFFFF | 0xB8000000);
            c.drawRect(0, 0, getWidth(), mid - half, fill); c.drawRect(0, mid + half, getWidth(), getHeight(), fill);
        }
        if (top[top.length - 1] * z > getHeight() * 1.5f && !playing) {              // where we are in the file
            float d = getResources().getDisplayMetrics().density, all = top[top.length - 1] * z, len = Math.max(36 * d, getHeight() * getHeight() / all), y = sy / (all - getHeight()) * (getHeight() - len);
            fill.setColor(skin.dim & 0xFFFFFF | 0x99000000); c.drawRoundRect(getWidth() - 5 * d, y, getWidth() - 2 * d, y + len, 2 * d, 2 * d, fill);
        }
    }

    private void shape(Canvas c, int p, int kind, List<PointF> m, RectF[] ls, int col, float wide) {
        float q = z * k(p);
        pen.setStrokeWidth(Math.max(2, wide * q)); pen.setStrokeCap(Paint.Cap.ROUND); pen.setStrokeJoin(Paint.Join.ROUND); pen.setColor(col); pen.setStyle(Paint.Style.STROKE);
        if (kind == HL || kind == UNDER || kind == STRIKE) {
            if (ls == null) return;
            for (RectF r : ls) {
                RectF v = screen(p, r);
                if (kind == HL) { fill.setColor(col & 0xFFFFFF | 0x70000000); c.drawRect(v, fill); }
                else { float y = kind == UNDER ? v.bottom - v.height() * .1f : v.centerY(); pen.setStrokeWidth(Math.max(2, v.height() * .06f)); c.drawLine(v.left, y, v.right, y, pen); }
            }
            return;
        }
        if (m == null || m.size() < 2) return;
        PointF a = m.get(0), b = m.get(m.size() - 1);
        float ax = px(p, a.x), ay = py(p, a.y), bx = px(p, b.x), by = py(p, b.y);
        RectF r = new RectF(Math.min(ax, bx), Math.min(ay, by), Math.max(ax, bx), Math.max(ay, by));
        switch (kind) {
            case PEN: { Path h = new Path(); h.moveTo(ax, ay); for (PointF f : m) h.lineTo(px(p, f.x), py(p, f.y)); c.drawPath(h, pen); break; }
            case RECT: c.drawRect(r, pen); break;
            case CLOUD: pen.setPathEffect(new PathDashPathEffect(bump(9 * q), 13 * q, 0, PathDashPathEffect.Style.MORPH)); c.drawRect(r, pen); pen.setPathEffect(null); break;
            case OVAL: c.drawOval(r, pen); break;
            case LINE: case ARROW:
                c.drawLine(ax, ay, bx, by, pen);
                if (kind == ARROW) { double t = Math.atan2(by - ay, bx - ax); float n = Math.max(18, wide * q * 7); for (int k = -1; k <= 1; k += 2) c.drawLine(bx, by, (float) (bx - n * Math.cos(t + k * .45)), (float) (by - n * Math.sin(t + k * .45)), pen); }
                break;
            case SNIP: fill.setColor(skin.accent & 0xFFFFFF | 0x33000000); c.drawRect(r, fill); pen.setColor(skin.accent); pen.setStrokeWidth(5); c.drawRect(r, pen); break;
        }
    }
    private static Path bump(float n) { Path p = new Path(); p.addArc(new RectF(0, -n * .5f, n * 1.4f, n * .5f), 180, 180); Path o = new Path(); new Paint() {{ setStyle(Style.STROKE); setStrokeWidth(2); }}.getFillPath(p, o); return o; }

    // ---- fingers -----------------------------------------------------------
    @Override public boolean onTouchEvent(MotionEvent e) {
        if (book == null || book.sheets.length == 0) return false;
        int act = e.getActionMasked();
        float x = e.getX(), y = e.getY();
        if (act == MotionEvent.ACTION_DOWN) { gx = x; gy = y; moved = false; dragging = false; if (!fling.isFinished()) { fling.forceFinished(true); moved = true; } vel = VelocityTracker.obtain(); getParent().requestDisallowInterceptTouchEvent(true); }
        if (vel != null) { MotionEvent v = MotionEvent.obtain(e); vel.addMovement(v); v.recycle(); }
        pinch.onTouchEvent(e);
        if (selFrom == null && !carry && e.getPointerCount() == 1) taps.onTouchEvent(e);
        if (act == MotionEvent.ACTION_POINTER_DOWN) { dropStroke(); carry = false; hx = hy = 0; dragging = true; moved = true; MotionEvent v = MotionEvent.obtain(e); v.setAction(MotionEvent.ACTION_CANCEL); taps.onTouchEvent(v); v.recycle(); }
        boolean draws = tool >= HL && tool <= CLOUD || tool == SNIP;
        float slop = ViewConfiguration.get(getContext()).getScaledTouchSlop();
        switch (act) {
            case MotionEvent.ACTION_DOWN:
                if (hit != null) { RectF v = screen(hit.page, hit.box); v.inset(-30, -30); carry = v.contains(x, y) && hit.type != 8 && hit.type != 9 && hit.type != 11; }
                if (draws && !carry) { ptPage = pageAt(y); pts = new ArrayList<>(); pts.add(pt(ptPage, x, y)); lines = null; }
                break;
            case MotionEvent.ACTION_MOVE:
                if (e.getPointerCount() > 1) { focus(e, true); break; }
                if (pinching) break;
                if (selFrom != null) { selectTo(x, y); break; }
                if (carry) { float q = z * k(hit.page); if (moved || Math.hypot(x - gx, y - gy) > slop) { moved = true; Book.Sheet o = book.sheets[hit.page]; hx = inside((x - gx) / q, hit.box.left, hit.box.right, o.x0, o.x0 + o.w); hy = inside((y - gy) / q, hit.box.top, hit.box.bottom, o.y0, o.y0 + o.h); invalidate(); } break; }
                if (pts != null) {
                    PointF n = pt(ptPage, x, y);
                    if (tool == PEN) { for (int h = 0; h < e.getHistorySize(); h++) pts.add(pt(ptPage, e.getHistoricalX(h), e.getHistoricalY(h))); pts.add(n); }
                    else { if (pts.size() > 1) pts.set(1, n); else pts.add(n); if (tool <= STRIKE) lines = over(ptPage, pts.get(0), n); }
                    if (Math.hypot(x - gx, y - gy) > slop) moved = true;
                    invalidate(); break;
                }
                if (!dragging && Math.hypot(x - gx, y - gy) > slop) { dragging = true; moved = true; gx = x; gy = y; fx = Float.NaN; }
                if (dragging) focus(e, false);
                break;
            case MotionEvent.ACTION_POINTER_UP: fx = Float.NaN; break;
            case MotionEvent.ACTION_UP:
                if (selFrom != null) { selFrom = null; if (selText != null && selText.trim().length() > 0) host.selected(selText); else { sel = null; invalidate(); } }
                else if (carry) { carry = false; if (moved && (hx != 0 || hy != 0)) { Book.Hit h = hit; float dx = hx, dy = hy; h.box.offset(dx, dy); hx = hy = 0; book.change(h, m -> Book.shift(m, dx, dy), false, null); } }
                else if (pts != null) finish();
                else if (dragging && vel != null) {
                    vel.computeCurrentVelocity(1000, ViewConfiguration.get(getContext()).getScaledMaximumFlingVelocity());
                    fling.fling(Math.round(sx), Math.round(sy), Math.round(-vel.getXVelocity()), Math.round(-vel.getYVelocity()), Math.min(0, Math.round(sx)), Math.max(0, Math.round(W * z - getWidth())), Math.min(0, Math.round(sy)), Math.max(0, Math.round(top[top.length - 1] * z - getHeight())));
                    postInvalidateOnAnimation();
                }
                // fall through
            case MotionEvent.ACTION_CANCEL:
                if (act == MotionEvent.ACTION_CANCEL) { dropStroke(); selFrom = null; carry = false; hx = hy = 0; }
                dragging = false; fx = Float.NaN; if (vel != null) { vel.recycle(); vel = null; } pump();
        }
        return true;
    }
    private VelocityTracker vel;
    private float fx = Float.NaN, fy;
    private void focus(MotionEvent e, boolean two) {
        float x = 0, y = 0; int n = e.getPointerCount();
        for (int i = 0; i < n; i++) { x += e.getX(i) / n; y += e.getY(i) / n; }
        if (!Float.isNaN(fx)) { sx -= x - fx; sy -= y - fy; clamp(); go(); }
        fx = x; fy = y;
    }
    private void dropStroke() { pts = null; lines = null; invalidate(); }
    @Override public void computeScroll() {
        if (fling.computeScrollOffset()) { sx = fling.getCurrX(); sy = fling.getCurrY(); clamp(); go(); postInvalidateOnAnimation(); }
    }

    private void finish() {
        List<PointF> p = pts; RectF[] l = lines; int pg = ptPage;
        pts = null; lines = null; invalidate();
        if (!moved || p.size() < 2) return;
        if (tool == SNIP) {
            RectF r = new RectF(Math.min(p.get(0).x, p.get(1).x), Math.min(p.get(0).y, p.get(1).y), Math.max(p.get(0).x, p.get(1).x), Math.max(p.get(0).y, p.get(1).y));
            if (r.width() > 2 && r.height() > 2) host.snipped(pg, r);
            return;
        }
        if (tool <= STRIKE && (l == null || l.length == 0)) return;
        Wait w = new Wait(); w.tool = tool; w.page = pg; w.color = color; w.width = wide(pg); w.pts = p; w.lines = l;
        waits.add(w);
        w.ver = -1;
        if (tool <= STRIKE) host.marked(tool, pg, l); else host.drawn(tool, pg, p);
    }
    /** The change for the oldest waiting line on this page is now in the page. */
    void landed(int page) { for (Wait w : waits) if (w.page == page && w.ver < 0) { w.ver = book.sheets[page].ver; break; } settleWaits(); go(); }

    private void place(float x, float y) { int p = pageAt(y); host.placed(tool, p, pt(p, x, y)); }
    private void tap(float x, float y) {
        if (tool != NONE) return;
        if (sel != null) { sel = null; selText = null; invalidate(); host.selected(null); return; }
        int p = pageAt(y); PointF q = pt(p, x, y);
        if (hit != null) { hit = null; invalidate(); host.picked(null); return; }
        book.hit(p, q.x, q.y, 6 / (z * k(p)) * getResources().getDisplayMetrics().density, h -> { hit = h; invalidate(); if (h != null) host.picked(h); else { host.link(p, q.x, q.y); host.tapped(); } });
    }

    // ---- text ----------------------------------------------------------------
    private int selA;
    /** Words under the finger's way; on a drawing or a scan with no text, the box itself. */
    private RectF[] over(int p, PointF a, PointF b) {
        Letters t = book.sheets[p].text;
        if (t == null) book.needText(p, this::invalidate);
        RectF way = new RectF(Math.min(a.x, b.x) - 4, Math.min(a.y, b.y) - 6, Math.max(a.x, b.x) + 4, Math.max(a.y, b.y) + 6);
        float reach = points(p, 14);
        int i = t == null ? -1 : t.near(a.x, a.y, reach), j = i < 0 ? -1 : t.near(b.x, b.y, 1e6f);
        if (j >= 0) return t.boxes(t.words(i, j));
        if (way.height() < points(p, 16)) { float m = way.centerY(), h = points(p, 8); way.top = m - h; way.bottom = m + h; }
        return new RectF[]{way};
    }
    /** A mark cannot be pulled off its page, where nobody could reach it again. */
    private static float inside(float d, float a, float b, float lo, float hi) { return b - a > hi - lo ? 0 : a + d < lo ? lo - a : b + d > hi ? hi - b : d; }
    private void startSelect(float x, float y) {
        int p = pageAt(y); Letters t = book.sheets[p].text;
        if (t == null) { book.needText(p, () -> {}); return; }
        PointF q = pt(p, x, y);
        int i = t.near(q.x, q.y, 16 * getResources().getDisplayMetrics().density / (z * k(p)));
        if (i < 0) return;
        performHapticFeedback(HapticFeedbackConstants.LONG_PRESS);
        selFrom = q; selPage = p; selA = i; pickWords(t, i);
    }
    private void selectTo(float x, float y) {
        Letters t = book.sheets[selPage].text;
        if (t == null || Math.hypot(x - gx, y - gy) < 24) return;
        PointF q = pt(selPage, x, y); int j = t.near(q.x, q.y, 1e6f);
        if (j >= 0) pickWords(t, j);
    }
    private void pickWords(Letters t, int j) { int[] w = t.words(selA, j); sel = t.boxes(w); selText = t.text(w); invalidate(); }
    int selPage() { return selPage; }
    void unselect() { sel = null; selText = null; invalidate(); }

    // ---- reading by itself ------------------------------------------------------
    /** Distance between two lines of writing on this page, in units. */
    private float lineGap() { Letters t = book.sheets[page()].text; if (t != null) gap = t.gap > 0 ? t.gap * k(page()) : 16; return gap; }
    private float gap = 16;
    void play(boolean on) { playing = on; last = 0; carryY = 0; if (on) postOnAnimation(step); invalidate(); }
    private final Runnable step = new Runnable() {
        @Override public void run() {
            if (!playing || book == null) return;
            long now = System.nanoTime();
            if (last != 0 && !pinching && !dragging && fling.isFinished()) {
                carryY += lineGap() * z / lineSec * Math.min(.1f, (now - last) / 1e9f);
                int n = (int) carryY;
                if (n > 0) { carryY -= n; float was = sy; sy += n; clamp(); if (sy == was) { playing = false; host.moved(cur, false); return; } go(); }
            }
            last = now;
            postOnAnimation(this);
        }
    };
    void end() { playing = false; pool.shutdown(); }
}
