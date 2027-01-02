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
    static final int NONE = 0, HL = 1, UNDER = 2, STRIKE = 3, PEN = 4, RECT = 5, OVAL = 6, LINE = 7, ARROW = 8, CLOUD = 9, TEXT = 10, NOTE = 11, SIGN = 12, SNIP = 13, EDIT = 14, MOVE = 15, ERASE = 16, MEASURE = 17, CROP = 18, MARKER = 19, RUB = 20;
    static final int T = 768;
    static final float W = 600, GAP = 9;

    interface Host {
        void tapped();
        void moved(int page, boolean hand);
        void drawn(int tool, int page, List<PointF> pts, float width);
        void marked(int tool, int page, RectF[] lines);
        void rubbed(int page, List<PointF> way, float radius);
        void placed(int tool, int page, PointF at);
        void snipped(int page, RectF box);
        void picked(Book.Hit hit);
        void selected(String text);
        void link(int page, float x, float y);
        void fill(Book.Field f);
        void boxed(int tool, int page, RectF box);
        void grabbed(Grab g);
        void shifted(Grab g);
    }

    private static final class Tile { Bitmap b; int ver, x, y; float s; long key; }
    private static final class Look { Bitmap base; float s; int ver = -1; boolean fly; final HashMap<String, Tile> tiles = new HashMap<>(); final HashMap<String, Cookie> busy = new HashMap<>(); }
    /** A piece of the page that was picked up: where it is in the file, and where it is being taken. */
    static final class Grab { int page, kind; RectF from, to; Bitmap pic; boolean busy; }
    static final class Rule { int page; PointF a, b; }
    static final class Wait { int tool, page, color, ver; float width; List<PointF> pts; RectF[] lines; }

    Host host;
    Book book;
    Skin skin = Skin.of(0, false);
    private double[] top = {0};
    private double sx, sy; private float z = 1;                       // screen pixels per unit, and how far we are scrolled, in pixels
    private int cur = -1;
    int mode;                                       // 0 all pages under each other, 1 one page at a time, 2 two side by side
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
    Grab grab; private RectF was; private boolean grip, lift; private RectF hitTo; private int side;       // side: 1 the corner, 2 the right side, 3 the bottom
    private List<RectF> near = new ArrayList<>(); private int nearPage = -1; private final List<float[]> guides = new ArrayList<>();
    final List<Rule> rules = new ArrayList<>(); float ratio = 100;
    private final Map<Book.Sheet, Object[]> pieces = new WeakHashMap<>();       // page -> version, list of parts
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
            @Override public boolean onSingleTapUp(MotionEvent e) { if (tool == TEXT || tool == NOTE || tool == SIGN || tool == EDIT) { place(e.getX(), e.getY()); return true; } return false; }
            @Override public boolean onDoubleTap(MotionEvent e) { if (tool == NONE) { float fit = fit(); animateZoom(z > fit * 1.4f ? mode == 1 ? whole(cur) : fit : fit * 2.8f, e.getX(), e.getY()); } return true; }
            @Override public void onLongPress(MotionEvent e) { if (tool == NONE && !pinching && !moved) startSelect(e.getX(), e.getY()); }
        });
    }

    // ---- layout ---------------------------------------------------------
    void show(Book b) {
        book = b;
        clearAll();
        looks = new Look[b.sheets.length];
        layoutPages(); rules.clear(); cur = mode == 1 ? 0 : -1; z = mode == 1 ? whole(0) : fit(); sx = sy = 0; since = System.nanoTime();
        clamp(); go();
    }
    private float k(int i) { return W / book.sheets[i].w; }                    // units per point
    float wide(int i) { return tool == RUB ? dp(width < 1 ? 14 : width < 2 ? 26 : 48) / (z * k(i)) : free() ? dp(width < 1 ? 9 : width < 2 ? 15 : 26) / (z * k(i)) : width / k(i); }        // a highlighter is as wide as it looks, on a letter or on a big drawing
    /** The highlighter: along the words, or by hand where there are none. */
    private boolean free() { return tool == HL || tool == MARKER; }
    /** A hand is never quite straight: a stroke that is nearly a line becomes one, and level when it is nearly level. */
    static List<PointF> steady(List<PointF> p, float w) {
        PointF a = p.get(0), b = p.get(p.size() - 1); double L = Math.hypot(b.x - a.x, b.y - a.y), way = 0, lo = 0, hi = 0, mx = 0, my = 0;
        for (int i = 0; i < p.size(); i++) { PointF q = p.get(i); if (i > 0) way += Math.hypot(q.x - p.get(i - 1).x, q.y - p.get(i - 1).y); mx += q.x / p.size(); my += q.y / p.size(); }
        if (L > w && way < 1.25 * L) {
            double dx = (b.x - a.x) / L, dy = (b.y - a.y) / L;
            for (PointF q : p) { double o = (q.y - a.y) * dx - (q.x - a.x) * dy; lo = Math.min(lo, o); hi = Math.max(hi, o); }
            if (hi - lo < .5 * w) return Arrays.asList(Math.abs(dy) < .08 ? new PointF(a.x, (float) my) : Math.abs(dx) < .08 ? new PointF((float) mx, a.y) : a, Math.abs(dy) < .08 ? new PointF(b.x, (float) my) : Math.abs(dx) < .08 ? new PointF((float) mx, b.y) : b);
        }
        List<PointF> o = new ArrayList<>(); o.add(a);
        for (int i = 1; i < p.size() - 1; i++) { PointF q = p.get(i), l = o.get(o.size() - 1); if (Math.hypot(q.x - l.x, q.y - l.y) > .12 * w) o.add(q); }
        while (o.size() > 1 && Math.hypot(o.get(o.size() - 1).x - b.x, o.get(o.size() - 1).y - b.y) < .25 * w) o.remove(o.size() - 1);
        o.add(b); return o;
    }
    float points(int i, float units) { return units / k(i); }
    private float high(int i) { return book.sheets[i].h * k(i); }
    float fit() { return getWidth() / span(); }
    private float whole(int i) { return Math.min(fit(), getHeight() / (high(Math.max(0, i)) + GAP)); }
    private int per() { return mode == 2 ? 2 : 1; }
    private float span() { return mode == 2 ? 2 * W + GAP : W; }
    private float lef(int i) { return mode == 2 && i % 2 == 1 ? W + GAP : 0; }
    void mode(int m) { if (m == mode) return; int c = page(); mode = m; if (book == null) return; clearAll(); looks = new Look[book.sheets.length]; layoutPages(); cur = c; z = m == 1 ? whole(c) : fit(); sx = 0; goTo(c, 0); }
    private float least() { float m = fit(); int c = Math.max(0, cur); if (c < top.length - 1) m = Math.min(m, getHeight() / (high(c) + GAP)); return Math.max(m, fit() * .25f); }
    private void layoutPages() {
        int n = book.sheets.length, per = per(); top = new double[n + 1];
        double y = 0;
        for (int i = 0; i < n; i += per) { float h = 0; for (int j = i; j < Math.min(n, i + per); j++) { top[j] = y; h = Math.max(h, high(j)); } y += h + GAP; }
        top[n] = Math.max(0, y - GAP);
    }
    /** Pages were added, removed, turned or measured: stay where we are. */
    void changed(boolean fresh) {
        int c = Math.max(0, cur); double in = c < top.length ? sy / z - top[c] : 0; double was = c >= top.length - 1 ? 0 : c == top.length - 2 ? top[c + 1] - top[c] : top[c + 1] - top[c] - GAP; boolean small = mode == 1 && z <= Math.min(fit(), getHeight() / (was + GAP)) * 1.02f;
        if (fresh || looks.length != book.sheets.length) { rules.clear(); clearAll(); looks = new Look[book.sheets.length]; }
        layoutPages();
        c = Math.min(c, book.sheets.length - 1);
        if (mode == 1) { cur = c; if (small) z = whole(c); }
        sy = (top[c] + in) * z; clamp(); go();
    }
    @Override protected void onSizeChanged(int w, int h, int ow, int oh) {
        if (book == null || w == 0) return;
        double y = sy / z; int c = Math.max(0, cur); float whole = ow > 0 && z > Math.min(ow / span(), oh / (high(c) + GAP)) * 1.02f ? z * w / ow : whole(c);      // a page that filled the screen still does, also after the keyboard is gone
        if (ow > 0) { z *= (float) w / ow; sx *= (double) w / ow; } else z = fit();
        if (mode == 1) z = whole;
        sy = y * z; clamp(); go();
    }
    private void clamp() {
        if (book == null) return;
        double w = (double) span() * z, a = low(), b = high();
        sx = w <= getWidth() ? (w - getWidth()) / 2 : Math.max(0, Math.min(sx, w - getWidth()));
        sy = b - a <= getHeight() ? a + (b - a - getHeight()) / 2 : Math.max(a, Math.min(sy, b - getHeight()));
    }
    private double low() { return mode == 1 ? top[Math.max(0, cur)] * z : 0; }
    private double high() { return mode == 1 ? (top[Math.max(0, cur)] + high(Math.max(0, cur))) * z : top[top.length - 1] * z; }
    private int at(double y) { int a = 0, b = top.length - 2; while (a < b) { int m = (a + b + 1) / 2; if (top[m] <= y) a = m; else b = m - 1; } return Math.max(0, a); }
    private int first() { if (mode == 1) return Math.max(0, cur); int i = at(sy / z); return i - i % per(); }
    private int last() { return mode == 1 ? Math.max(0, cur) : at((sy + getHeight()) / z); }
    int page() { return Math.max(0, cur); }
    /** The part of this page that is in the middle of the screen. */
    PointF middle(int p) { return pt(p, getWidth() / 2f, getHeight() / 2f); }
    float zoom() { return z / fit(); }
    private void zoomTo(float n, float fx, float fy) {
        n = Math.max(least(), Math.min(n, 266.7f / k(page())));          // 20000 %, as on the computer
        double ux = (sx + fx) / z, uy = (sy + fy) / z;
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
        if (mode == 1 && cur != p) { boolean small = z <= whole(cur) * 1.02f; cur = p; if (small) z = whole(p); if (host != null) host.moved(p, dragging); }
        sy = (top[p] + yPt * k(p)) * z - (yPt > 0 ? getHeight() * .3f : 0);
        clamp(); go();
    }
    void showBox(int p, RectF r) {
        Book.Sheet s = book.sheets[p];
        double x = (lef(p) + (r.centerX() - s.x0) * k(p)) * z;
        if (x < sx || x > sx + getWidth()) sx = x - getWidth() / 2f;
        goTo(p, Math.max(.1f, r.top - s.y0));
    }
    private void go() {
        if (book != null && top.length > 1) {
            int c = mode == 1 ? cur : at((sy + getHeight() * .4f) / z); if (mode == 2 && c / 2 == cur / 2 && cur >= 0) c = cur; else if (mode == 2) c -= c % 2;
            if (c != cur) { cur = c; if (host != null) host.moved(c, dragging); }
        }
        invalidate(); pump();
    }

    // screen <-> page points
    private float px(int p, float x) { return (float) (((double) lef(p) + (x - book.sheets[p].x0) * k(p)) * z - sx); }
    private float py(int p, float y) { return (float) ((top[p] + (y - book.sheets[p].y0) * k(p)) * z - sy); }
    private int pageAt(float x, float y) { if (mode == 1) return cur; int i = at((sy + y) / z); return mode == 2 ? Math.min(book.sheets.length - 1, i - i % 2 + ((sx + x) / z > W + GAP / 2 ? 1 : 0)) : i; }
    private PointF pt(int p, float x, float y) {
        Book.Sheet s = book.sheets[p];
        return new PointF(Math.max(s.x0, Math.min(s.x0 + s.w, (float) ((x + sx) / z - lef(p)) / k(p) + s.x0)), Math.max(s.y0, Math.min(s.y0 + s.h, (float) ((y + sy) / z - top[p]) / k(p) + s.y0)));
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
    private int left(int i) { return (int) Math.round((double) lef(i) * z - sx); }
    private int topOf(int i) { return (int) Math.round(top[i] * z - sy); }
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
    private void clearAll() { for (int i = 0; i < looks.length; i++) forget(i); waits.clear(); hit = null; sel = null; pts = null; lines = null; found = new ArrayList<>(); foundAt = -1; old.clear(); bytes = 0; grab = null; }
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
            if (tool == EDIT || tool == MOVE) edges(c, i);
            for (Wait v : waits) if (v.page == i) shape(c, i, v.tool, v.pts, v.lines, v.color, v.width);
            if (pts != null && ptPage == i) shape(c, i, tool, pts, lines, color, wide(i));
            for (Rule m : rules) if (m.page == i) rule(c, i, m.a, m.b);
            c.restore();
            if (grab != null && grab.page == i) held(c, i);
            if (hit != null && hit.page == i) {
                RectF v = screen(i, hitTo != null ? hitTo : hit.box); v.offset(hx * q, hy * q); v.inset(-8, -8);
                pen.setStyle(Paint.Style.STROKE); pen.setColor(skin.accent); pen.setStrokeWidth(4); pen.setPathEffect(new DashPathEffect(new float[]{14, 9}, 0)); c.drawRoundRect(v, 8, 8, pen); pen.setPathEffect(null);
                if (bends(hit.type)) knobs(c, v, hit.type != 3);
            }
            if (i == nearPage && !guides.isEmpty()) guides(c, i);
        }
        if (ruler) {
            float mid = getHeight() * .4f, half = Math.max(34 * getResources().getDisplayMetrics().density, 16 * z);
            fill.setColor(skin.canvas & 0xFFFFFF | 0xB8000000);
            c.drawRect(0, 0, getWidth(), mid - half, fill); c.drawRect(0, mid + half, getWidth(), getHeight(), fill);
        }
        if (mode != 1 && top[top.length - 1] * z > getHeight() * 1.5f && !playing) {              // where we are in the file
            float d = getResources().getDisplayMetrics().density; double all = top[top.length - 1] * z; float len = (float) Math.max(36 * d, getHeight() * (double) getHeight() / all), y = (float) (sy / (all - getHeight()) * (getHeight() - len));
            fill.setColor(skin.dim & 0xFFFFFF | 0x99000000); c.drawRoundRect(getWidth() - 5 * d, y, getWidth() - 2 * d, y + len, 2 * d, 2 * d, fill);
        }
    }

    private void shape(Canvas c, int p, int kind, List<PointF> m, RectF[] ls, int col, float wide) {
        float q = z * k(p);
        pen.setStrokeWidth(Math.max(2, wide * q)); pen.setStrokeCap(Paint.Cap.ROUND); pen.setStrokeJoin(Paint.Join.ROUND); pen.setColor(col); pen.setStyle(Paint.Style.STROKE);
        if (kind == RUB) {                                                                    // the paper shows through until the marks are cut
            Path h = new Path(); h.moveTo(px(p, m.get(0).x), py(p, m.get(0).y)); for (PointF f : m) h.lineTo(px(p, f.x) + .1f, py(p, f.y));
            pen.setColor(skin.sheet() & 0xFFFFFF | 0xD0000000); c.drawPath(h, pen);
            if (m == pts) { PointF e = m.get(m.size() - 1); pen.setStrokeWidth(dp(1.5f)); pen.setColor(skin.accent); c.drawCircle(px(p, e.x), py(p, e.y), wide * q / 2, pen); }
            return;
        }
        if (kind == MARKER || kind == HL && ls == null) {
            if (m == null || m.size() < 2) return;
            List<PointF> l = steady(m, wide); Path h = new Path(); h.moveTo(px(p, l.get(0).x), py(p, l.get(0).y)); for (PointF f : l) h.lineTo(px(p, f.x), py(p, f.y));
            pen.setStrokeCap(Paint.Cap.BUTT); pen.setColor(col & 0xFFFFFF | 0x70000000); c.drawPath(h, pen); return;
        }
        if (kind == HL) {
            Path h = new Path(); for (RectF r : ls) h.addRect(screen(p, r), Path.Direction.CW);         // in one go: lines that touch stay one even colour
            fill.setColor(col & 0xFFFFFF | 0x70000000); c.drawPath(h, fill); return;
        }
        if (kind == UNDER || kind == STRIKE) {
            if (ls == null) return;
            for (RectF r : ls) {
                RectF v = screen(p, r);
                { float y = kind == UNDER ? v.bottom - v.height() * .1f : v.centerY(); pen.setStrokeWidth(Math.max(2, v.height() * .06f)); c.drawLine(v.left, y, v.right, y, pen); }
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
            case ERASE: if (ptPage == p && pts == m) { fill.setColor(0x33E53935); c.drawRect(r, fill); pen.setColor(0xFFE53935); pen.setStrokeWidth(4); c.drawRect(r, pen); } else { fill.setColor(skin.sheet()); c.drawRect(r, fill); } break;
            case MEASURE: rule(c, p, a, b); break;
            case SNIP: case CROP: case MOVE: fill.setColor(skin.accent & 0xFFFFFF | 0x33000000); c.drawRect(r, fill); pen.setColor(skin.accent); pen.setStrokeWidth(5); c.drawRect(r, pen); break;
        }
    }
    private float dp(float v) { return v * getResources().getDisplayMetrics().density; }
    private void knob(Canvas c, float x, float y) { fill.setAntiAlias(true); fill.setColor(0xFFFFFFFF); c.drawCircle(x, y, dp(10), fill); fill.setColor(0xFF6A2BE0); c.drawCircle(x, y, dp(7.5f), fill); fill.setAntiAlias(false); }
    private static final float ROOM = 64;              // a side this long has room for a knob of its own
    private void knobs(Canvas c, RectF v, boolean sides) {
        if (sides && v.height() > dp(ROOM)) bar(c, v.right, v.centerY(), dp(5), dp(13));
        if (sides && v.width() > dp(ROOM)) bar(c, v.centerX(), v.bottom, dp(13), dp(5));
        knob(c, v.right, v.bottom);
    }
    private void bar(Canvas c, float x, float y, float a, float b) { fill.setAntiAlias(true); for (int i = 0; i < 2; i++) { float d = i * dp(2.5f), m = Math.min(a, b) - d; fill.setColor(i == 0 ? 0xFFFFFFFF : 0xFF6A2BE0); c.drawRoundRect(x - a + d, y - b + d, x + a - d, y + b - d, m, m, fill); } fill.setAntiAlias(false); }
    /** Which knob of the box v the finger is on, 0 for none. */
    private int knobAt(RectF v, float x, float y, boolean sides) {
        if (Math.hypot(x - v.right, y - v.bottom) < dp(26)) return 1;
        if (sides && v.height() > dp(ROOM) && x > v.right - dp(13) && x < v.right + dp(26) && Math.abs(y - v.centerY()) < dp(30)) return 2;
        return sides && v.width() > dp(ROOM) && y > v.bottom - dp(13) && y < v.bottom + dp(26) && Math.abs(x - v.centerX()) < dp(30) ? 3 : 0;
    }

    // ---- in line with the rest of the page -----------------------------------
    /** Asks what there is to line up with; until it is known, only the page itself counts. */
    private void around(int page, int but) { nearPage = page; near = new ArrayList<>(); final List<RectF> l = near; book.boxes(page, but, x -> { if (near == l) l.addAll(x); }); }
    /** Nudges r so that it is in line with something near. ex, ey: the edges that may move, 1 the first, 2 the second, 3 both (then the middle counts too). */
    private void line(int page, RectF own, RectF r, int ex, int ey) {
        boolean was = !guides.isEmpty(); guides.clear(); Book.Sheet s = book.sheets[page]; float tol = dp(7) / (z * k(page)); List<RectF> all = new ArrayList<>();
        List<RectF> l = new ArrayList<>(near); Object[] o = pieces.get(s); if (o != null && o[1] != null) for (Object q : (List<?>) o[1]) { RectF b = ((Edits.Part) q).box; RectF w = new RectF(own); w.inset(-1, -1); if (!w.contains(b)) l.add(b); }
        for (RectF b : l) { RectF v = screen(page, b); if (v.right > 0 && v.bottom > 0 && v.left < getWidth() && v.top < getHeight() && Math.max(v.width(), v.height()) > dp(8) && all.size() < 300) all.add(b); }
        all.add(new RectF(s.x0, s.y0, s.x0 + s.w, s.y0 + s.h));
        for (int ax = 0; ax < 2; ax++) {
            int e = ax == 0 ? ex : ey; if (e == 0) continue; float best = Float.NaN;
            for (RectF b : all) for (int m = 0; m < 3; m++) if (m < 2 ? (e >> m & 1) != 0 : e == 3) for (int n = m < 2 ? 0 : 2; n < (m < 2 ? 2 : 3); n++) { float d = at(b, ax, n) - at(r, ax, m); if (Math.abs(d) <= tol && !(Math.abs(d) >= Math.abs(best))) best = d; }
            if (!Float.isNaN(best)) { if (ax == 0) { if ((e & 1) != 0) r.left += best; if ((e & 2) != 0) r.right += best; } else { if ((e & 1) != 0) r.top += best; if ((e & 2) != 0) r.bottom += best; } }
            for (int m = 0; m < 3; m++) if (m < 2 ? (e >> m & 1) != 0 : e == 3) { float v = at(r, ax, m), a = at(r, 1 - ax, 0), z1 = at(r, 1 - ax, 1); boolean any = false;
                for (RectF b : all) for (int n = m < 2 ? 0 : 2; n < (m < 2 ? 2 : 3); n++) if (Math.abs(at(b, ax, n) - v) < .06f) { any = true; a = Math.min(a, at(b, 1 - ax, 0)); z1 = Math.max(z1, at(b, 1 - ax, 1)); }
                if (any) guides.add(new float[]{ax, v, a, z1, m == 2 ? 1 : 0}); }
        }
        if (!was && !guides.isEmpty()) performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK);
    }
    private static float at(RectF r, int ax, int m) { float a = ax == 0 ? r.left : r.top, b = ax == 0 ? r.right : r.bottom; return m == 0 ? a : m == 1 ? b : (a + b) / 2; }
    private void guides(Canvas c, int i) {
        pen.setStyle(Paint.Style.STROKE); pen.setColor(0xFFFF2D87); pen.setStrokeWidth(dp(1.5f)); float o = dp(8);
        for (float[] g : guides) {
            if (g[4] > 0) pen.setPathEffect(new DashPathEffect(new float[]{dp(6), dp(4)}, 0));
            if (g[0] == 0) { float x = px(i, g[1]); c.drawLine(x, Math.max(-o, py(i, g[2]) - o), x, Math.min(getHeight() + o, py(i, g[3]) + o), pen); } else { float y = py(i, g[1]); c.drawLine(Math.max(-o, px(i, g[2]) - o), y, Math.min(getWidth() + o, px(i, g[3]) + o), y, pen); }
            pen.setPathEffect(null);
        }
    }
    static boolean bends(int type) { return type >= 3 && type <= 7 || type == 13 || type == 15; }
    /** What can be tapped, once a tool for changing the page is chosen. */
    private List<Edits.Part> parts(int i) {
        final Book.Sheet s = book.sheets[i]; Object[] o = pieces.get(s); final int ver = s.ver;
        if (o == null || (Integer) o[0] != ver) { final Object[] w = {ver, o == null ? null : o[1]}; pieces.put(s, w); book.parts(i, l -> { w[1] = l; invalidate(); }); o = w; }
        @SuppressWarnings("unchecked") List<Edits.Part> l = (List<Edits.Part>) o[1]; return l;
    }
    private void edges(Canvas c, int i) {
        List<Edits.Part> l = parts(i); if (l == null) return;
        pen.setStyle(Paint.Style.STROKE); pen.setStrokeWidth(dp(1)); pen.setColor(skin.accent & 0xFFFFFF | 0x77000000);
        for (Edits.Part p : l) { if (tool == EDIT && p.kind != Edits.WORDS) continue; RectF v = screen(i, p.box); if (v.right < 0 || v.bottom < 0 || v.left > getWidth() || v.top > getHeight() || Math.max(v.width(), v.height()) < dp(5)) continue; v.inset(-2, -2); c.drawRect(v, pen); }
    }
    private void held(Canvas c, int i) {
        RectF v = screen(i, grab.to);
        if (grab.pic != null && !grab.to.equals(grab.from)) { pic.setAlpha(grab.busy ? 255 : 205); c.drawBitmap(grab.pic, null, v, pic); pic.setAlpha(255); }
        v.inset(-5, -5); pen.setStyle(Paint.Style.STROKE); pen.setColor(skin.accent); pen.setStrokeWidth(dp(1.6f)); c.drawRect(v, pen);
        if (!grab.busy) knobs(c, v, true);
    }
    /** Picks up one thing: its picture follows the finger. */
    void take(int page, RectF box, int kind) {
        final Grab g = new Grab(); g.page = page; g.kind = kind; g.from = new RectF(box); g.to = new RectF(box); grab = g; ghost(g); invalidate(); host.grabbed(g);
    }
    void ghost(Grab g) {
        final Book.Sheet s = book.sheets[g.page]; if (s.body == null || g.from.width() < .5f || g.from.height() < .5f) return;
        float q = (float) Math.min(z * k(g.page), Math.sqrt(2.5e6 / (g.from.width() * g.from.height())));
        job(s, q, Math.round((g.from.left - s.x0) * q), Math.round((g.from.top - s.y0) * q), Math.max(1, Math.round(g.from.width() * q)), Math.max(1, Math.round(g.from.height() * q)), null, b -> { if (grab == g) g.pic = b; });
    }
    private String length(PointF a, PointF b) { double mm = Math.hypot(a.x - b.x, a.y - b.y) / 72 * 25.4 * ratio; return mm >= 1000 ? String.format(Locale.US, "%,.3f m", mm / 1000) : String.format(Locale.US, "%,.1f mm", mm); }
    private void rule(Canvas c, int p, PointF a, PointF b) {
        float ax = px(p, a.x), ay = py(p, a.y), bx = px(p, b.x), by = py(p, b.y); double t = Math.atan2(by - ay, bx - ax); float n = dp(7), dx = (float) (-Math.sin(t) * n), dy = (float) (Math.cos(t) * n);
        pen.setStyle(Paint.Style.STROKE); pen.setStrokeCap(Paint.Cap.ROUND); pen.setColor(0xFFE53935); pen.setStrokeWidth(dp(1.8f)); c.drawLine(ax, ay, bx, by, pen); c.drawLine(ax - dx, ay - dy, ax + dx, ay + dy, pen); c.drawLine(bx - dx, by - dy, bx + dx, by + dy, pen);
        pen.setStyle(Paint.Style.FILL); pen.setTextSize(dp(14)); pen.setTextAlign(Paint.Align.CENTER); String s = length(a, b); float w = pen.measureText(s) / 2 + dp(8), mx = Math.max(w, Math.min(getWidth() - w, (ax + bx) / 2)), my = (ay + by) / 2 - dp(16);
        fill.setColor(0xFFE53935); c.drawRoundRect(mx - w, my - dp(12), mx + w, my + dp(9), dp(8), dp(8), fill); pen.setColor(0xFFFFFFFF); c.drawText(s, mx, my + dp(3.5f), pen);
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
        if (act == MotionEvent.ACTION_POINTER_DOWN) { dropStroke(); drop(); dragging = true; moved = true; MotionEvent v = MotionEvent.obtain(e); v.setAction(MotionEvent.ACTION_CANCEL); taps.onTouchEvent(v); v.recycle(); }
        boolean draws = tool >= HL && tool <= CLOUD || tool == SNIP || tool >= MOVE && tool <= RUB;
        float slop = ViewConfiguration.get(getContext()).getScaledTouchSlop();
        switch (act) {
            case MotionEvent.ACTION_DOWN:
                if (mode == 2 && cur != pageAt(x, y)) { cur = pageAt(x, y); host.moved(cur, false); }
                edge = (sx <= 1 ? 1 : 0) | (sx >= (double) span() * z - getWidth() - 1 ? 2 : 0) | (sy <= low() + 1 ? 4 : 0) | (sy >= high() - getHeight() - 1 ? 8 : 0); x0 = x; y0 = y;
                if (tool == MOVE && grab != null) {
                    if (grab.busy) break;
                    RectF v = screen(grab.page, grab.to); was = new RectF(grab.to); v.inset(-5, -5); side = knobAt(v, x, y, true); grip = side > 0; v.inset(5 - dp(8), 5 - dp(8)); lift = !grip && v.contains(x, y);
                    if (grip || lift) { around(grab.page, -1); break; }
                }
                if (hit != null && tool == NONE && bends(hit.type)) { RectF v = screen(hit.page, hit.box); v.inset(-8, -8); side = knobAt(v, x, y, hit.type != 3); if (side > 0) { grip = true; hitTo = new RectF(hit.box); around(hit.page, hit.index); break; } }
                if (tool == MEASURE) { float near = dp(26); Rule best = null; boolean head = false;
                    for (Rule m : rules) if (m.page >= first() && m.page <= last()) { double da = Math.hypot(px(m.page, m.a.x) - x, py(m.page, m.a.y) - y), db = Math.hypot(px(m.page, m.b.x) - x, py(m.page, m.b.y) - y); if (Math.min(da, db) < near) { near = (float) Math.min(da, db); best = m; head = da < db; } }
                    if (best != null) { rules.remove(best); ptPage = best.page; pts = new ArrayList<>(Arrays.asList(head ? best.b : best.a, head ? best.a : best.b)); moved = true; invalidate(); break; } }
                if (hit != null) { RectF v = screen(hit.page, hit.box); v.inset(-30, -30); carry = v.contains(x, y) && hit.type != 8 && hit.type != 9 && hit.type != 11; if (carry) around(hit.page, hit.index); }
                if (draws && !carry) { ptPage = pageAt(x, y); pts = new ArrayList<>(); pts.add(pt(ptPage, x, y)); lines = null; if (tool == HL) book.needText(ptPage, this::invalidate); }
                break;
            case MotionEvent.ACTION_MOVE:
                if (e.getPointerCount() > 1) { focus(e, true); break; }
                if (pinching) break;
                if (selFrom != null) { selectTo(x, y); break; }
                if (grip || lift) {
                    if (!moved && Math.hypot(x - gx, y - gy) <= slop) break;
                    moved = true; Book.Sheet o = book.sheets[lift || hitTo == null ? grab.page : hit.page];
                    if (lift) { float q = z * k(grab.page), ax = inside((x - gx) / q, was.left, was.right, o.x0, o.x0 + o.w), ay = inside((y - gy) / q, was.top, was.bottom, o.y0, o.y0 + o.h); grab.to.set(was); grab.to.offset(ax, ay); line(grab.page, was, grab.to, 3, 3); }
                    else if (hitTo != null) stretch(hit.page, hit.box, hitTo, x - gx, y - gy, hit.type == 13 || hit.type == 15);
                    else stretch(grab.page, was, grab.to, x - gx, y - gy, true);
                    invalidate(); break;
                }
                if (carry) { float q = z * k(hit.page); if (moved || Math.hypot(x - gx, y - gy) > slop) { moved = true; Book.Sheet o = book.sheets[hit.page]; hx = inside((x - gx) / q, hit.box.left, hit.box.right, o.x0, o.x0 + o.w); hy = inside((y - gy) / q, hit.box.top, hit.box.bottom, o.y0, o.y0 + o.h); RectF r = new RectF(hit.box); r.offset(hx, hy); line(hit.page, hit.box, r, 3, 3); hx = r.left - hit.box.left; hy = r.top - hit.box.top; invalidate(); } break; }
                if (pts != null) {
                    PointF n = pt(ptPage, x, y);
                    if (tool == PEN || tool == RUB || free()) { for (int h = 0; h < e.getHistorySize(); h++) pts.add(pt(ptPage, e.getHistoricalX(h), e.getHistoricalY(h))); pts.add(n); if (tool == HL) lines = over(ptPage, pts.get(0), n); }
                    else { if (tool == MEASURE) { float ax = Math.abs(n.x - pts.get(0).x), ay = Math.abs(n.y - pts.get(0).y); if (ay < ax * .04f) n.y = pts.get(0).y; else if (ax < ay * .04f) n.x = pts.get(0).x; } if (pts.size() > 1) pts.set(1, n); else pts.add(n); if (tool <= STRIKE) lines = over(ptPage, pts.get(0), n); }
                    if (Math.hypot(x - gx, y - gy) > slop) moved = true;
                    invalidate(); break;
                }
                if (!dragging && Math.hypot(x - gx, y - gy) > slop) { dragging = true; moved = true; gx = x; gy = y; fx = Float.NaN; }
                if (dragging) focus(e, false);
                break;
            case MotionEvent.ACTION_POINTER_UP: fx = Float.NaN; break;
            case MotionEvent.ACTION_UP:
                if (!guides.isEmpty()) { guides.clear(); invalidate(); }
                if (selFrom != null) { selFrom = null; if (selText != null && selText.trim().length() > 0) host.selected(selText); else { sel = null; invalidate(); } }
                else if (grip && hitTo != null) { grip = false; final RectF n = hitTo, o = new RectF(hit.box); hitTo = null; if (moved && !n.equals(o)) { final Book.Hit h = hit; h.box.set(n); book.change(h, m -> Book.place(m, o, n), false, null); } }
                else if (grip || lift) { grip = lift = false; if (moved && !grab.to.equals(was)) { grab.busy = true; invalidate(); host.shifted(grab); } }
                else if (tool == MOVE && !moved && !pinching && (grab == null || !grab.busy)) { pts = null; pickUp(x, y); }
                else if (carry) { carry = false; if (moved && (hx != 0 || hy != 0)) { Book.Hit h = hit; float dx = hx, dy = hy; h.box.offset(dx, dy); hx = hy = 0; book.change(h, m -> Book.shift(m, dx, dy), false, null); } }
                else if (pts != null) finish();
                else if (mode == 1 && dragging && turn(x - x0, y - y0)) { /* another page */ }
                else if (dragging && vel != null) {
                    vel.computeCurrentVelocity(1000, ViewConfiguration.get(getContext()).getScaledMaximumFlingVelocity());
                    int ix = (int) Math.round(sx), iy = (int) Math.round(sy);
                    fling.fling(ix, iy, Math.round(-vel.getXVelocity()), Math.round(-vel.getYVelocity()), Math.min(0, ix), Math.max(ix, (int) Math.round((double) span() * z - getWidth())), Math.min(iy, (int) Math.round(low())), Math.max(iy, (int) Math.round(high() - getHeight())));
                    postInvalidateOnAnimation();
                }
                // fall through
            case MotionEvent.ACTION_CANCEL:
                if (act == MotionEvent.ACTION_CANCEL) { dropStroke(); selFrom = null; drop(); }
                dragging = false; fx = Float.NaN; if (vel != null) { vel.recycle(); vel = null; } pump();
        }
        return true;
    }
    private int edge; private float x0, y0;
    private void drop() { guides.clear(); carry = false; hx = hy = 0; hitTo = null; if ((grip || lift) && grab != null) grab.to.set(was); grip = lift = false; }
    /** The knob follows the finger: the corner (even: the shape stays), or one side alone. The opposite sides stay where they are. */
    private void stretch(int page, RectF o, RectF n, float dx, float dy, boolean even) {
        float q = z * k(page), w = Math.max(.1f, o.width()), h = Math.max(.1f, o.height()), least = points(page, 6); dx /= q; dy /= q; n.set(o);
        if (side == 2) { n.right = Math.max(o.left + Math.min(least, w), o.right + dx); line(page, o, n, 2, 0); return; }
        if (side == 3) { n.bottom = Math.max(o.top + Math.min(least, h), o.bottom + dy); line(page, o, n, 0, 2); return; }
        if (!even) { n.right = Math.max(o.left + Math.min(least, w), o.right + dx); n.bottom = Math.max(o.top + Math.min(least, h), o.bottom + dy); line(page, o, n, 2, 2); return; }
        float g = Math.max(Math.min(1, least / Math.max(w, h)), ((w + dx) * w + (h + dy) * h) / (w * w + h * h)); n.right = o.left + w * g; n.bottom = o.top + h * g;
        RectF t = new RectF(n); line(page, o, t, 2, 2); float ax = t.right - n.right, ay = t.bottom - n.bottom;         // the nearer of the two decides the size
        if (ax != 0 || ay != 0) { g += ax != 0 && (ay == 0 || Math.abs(ax) <= Math.abs(ay)) ? ax / w : ay / h; n.right = o.left + w * g; n.bottom = o.top + h * g; final float a = ax, b = ay; guides.removeIf(l -> Math.abs(l[1] - (l[0] == 0 ? n.right : n.bottom)) > .06f); }
    }
    private void pickUp(float x, float y) {
        int p = pageAt(x, y); PointF q = pt(p, x, y); float tol = dp(7) / (z * k(p)); Edits.Part best = null; double area = 0; List<Edits.Part> l = parts(p);
        if (l != null) for (Edits.Part t : l) { RectF b = new RectF(t.box); b.inset(-tol, -tol); double a = (double) b.width() * b.height(); if (b.contains(q.x, q.y) && (best == null || a < area)) { best = t; area = a; } }
        if (best != null) take(p, best.box, best.kind); else { grab = null; invalidate(); host.grabbed(null); }
    }
    /** One page at a time: a pull past the edge brings the next one. */
    private boolean turn(float dx, float dy) {
        if (pinching) return false;
        float far = dp(46); int d = 0;
        if (Math.abs(dx) > Math.abs(dy) * 1.3f) { if (dx < -far && (edge & 2) != 0) d = 1; else if (dx > far && (edge & 1) != 0) d = -1; }
        else if (dy < -far && (edge & 8) != 0) d = 1; else if (dy > far && (edge & 4) != 0) d = -1;
        if (d == 0 || cur + d < 0 || cur + d >= book.sheets.length) return false;
        goTo(cur + d, 0); if (d < 0) { sy = high(); clamp(); go(); }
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
        if (tool == RUB) { Wait w = new Wait(); w.tool = RUB; w.page = pg; w.width = wide(pg); w.pts = p; w.ver = -1; waits.add(w); host.rubbed(pg, p, w.width / 2); return; }
        if (!moved || p.size() < 2) return;
        if (tool == MEASURE) { Rule m = new Rule(); m.page = pg; m.a = p.get(0); m.b = p.get(1); if (Math.hypot(m.a.x - m.b.x, m.a.y - m.b.y) * z * k(pg) > dp(8)) rules.add(m); invalidate(); return; }
        if (tool == SNIP || tool > EDIT && tool != MARKER) {
            RectF r = new RectF(Math.min(p.get(0).x, p.get(1).x), Math.min(p.get(0).y, p.get(1).y), Math.max(p.get(0).x, p.get(1).x), Math.max(p.get(0).y, p.get(1).y));
            if (r.width() <= 2 || r.height() <= 2) return;
            if (tool == SNIP) host.snipped(pg, r); else if (tool == MOVE) take(pg, r, Edits.AREA);
            else { if (tool == ERASE) { Wait w = new Wait(); w.tool = tool; w.page = pg; w.pts = p; w.ver = -1; waits.add(w); } host.boxed(tool, pg, r); }
            return;
        }
        if (tool == HL && l == null || tool == MARKER) p = steady(p, wide(pg)); else if (tool <= STRIKE && (l == null || l.length == 0)) return;
        Wait w = new Wait(); w.tool = tool; w.page = pg; w.color = color; w.width = wide(pg); w.pts = p; w.lines = l;
        waits.add(w);
        w.ver = -1;
        if (tool <= STRIKE && l != null) host.marked(tool, pg, l); else host.drawn(tool == HL ? MARKER : tool, pg, p, w.width);
    }
    /** The eraser found nothing on this page. */
    void missed(int page) { for (Wait w : waits) if (w.page == page && w.ver < 0 && w.tool == RUB) { waits.remove(w); break; } invalidate(); }
    /** The change for the oldest waiting line on this page is now in the page. */
    void landed(int page) { for (Wait w : waits) if (w.page == page && w.ver < 0) { w.ver = book.sheets[page].ver; break; } settleWaits(); go(); }

    private void place(float x, float y) { int p = pageAt(x, y); host.placed(tool, p, pt(p, x, y)); }
    private void tap(float x, float y) {
        if (tool != NONE) return;
        if (sel != null) { sel = null; selText = null; invalidate(); host.selected(null); return; }
        int p = pageAt(x, y); PointF q = pt(p, x, y);
        if (hit != null) { hit = null; invalidate(); host.picked(null); return; }
        book.field(p, q.x, q.y, f -> { if (f != null && !calm) host.fill(f); else find(p, q); });
    }
    boolean calm;          // calm: only reading, boxes are not filled in
    void find(int p, PointF q) { book.hit(p, q.x, q.y, 6 / (z * k(p)) * getResources().getDisplayMetrics().density, h -> { hit = h; invalidate(); if (h != null) host.picked(h); else { host.link(p, q.x, q.y); host.tapped(); } }); }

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
        if (tool == HL) return null;
        if (way.height() < points(p, 16)) { float m = way.centerY(), h = points(p, 8); way.top = m - h; way.bottom = m + h; }
        return new RectF[]{way};
    }
    /** A mark cannot be pulled off its page, where nobody could reach it again. */
    private static float inside(float d, float a, float b, float lo, float hi) { return b - a > hi - lo ? 0 : a + d < lo ? lo - a : b + d > hi ? hi - b : d; }
    private void startSelect(float x, float y) {
        int p = pageAt(x, y); Letters t = book.sheets[p].text;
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
                if (n > 0) { carryY -= n; double b4 = sy; sy += n; clamp(); if (sy == b4) { if (mode == 1 && cur < book.sheets.length - 1) { goTo(cur + 1, 0); last = now; postOnAnimation(this); return; } playing = false; host.moved(cur, false); return; } go(); }
            }
            last = now;
            postOnAnimation(this);
        }
    };
    void end() { playing = false; pool.shutdown(); }
}
