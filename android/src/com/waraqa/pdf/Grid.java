package com.waraqa.pdf;

import android.content.Context;
import android.graphics.*;
import android.view.*;
import android.widget.OverScroller;
import java.util.*;

/** Small pictures of all pages: tap to choose, press and pull to move them. */
final class Grid extends View {
    interface Host { void chosen(); void order(int[] to); void open(int page); }
    Host host; Book book; Skin skin; final TreeSet<Integer> on = new TreeSet<>();
    private final float dp; private float sy; private int cols = 3, cw, ch; private final OverScroller fling; private final GestureDetector taps;
    private final Paint pic = new Paint(Paint.FILTER_BITMAP_FLAG), p = new Paint(Paint.ANTI_ALIAS_FLAG);
    private boolean pull; private float fx, fy; private int gap = -1;
    Grid(Context c) {
        super(c); dp = c.getResources().getDisplayMetrics().density; fling = new OverScroller(c); setContentDescription(Main.T("Pages", "الصفحات"));
        taps = new GestureDetector(c, new GestureDetector.SimpleOnGestureListener() {
            @Override public boolean onDown(MotionEvent e) { fling.forceFinished(true); return true; }
            @Override public boolean onSingleTapUp(MotionEvent e) { int i = at(e.getX(), e.getY()); if (i >= 0) { if (!on.remove(i)) on.add(i); host.chosen(); invalidate(); } return true; }
            @Override public boolean onScroll(MotionEvent a, MotionEvent b, float dx, float dy) { sy += dy; clamp(); return true; }
            @Override public boolean onFling(MotionEvent a, MotionEvent b, float vx, float vy) { fling.fling(0, (int) sy, 0, (int) -vy, 0, 0, 0, most()); postInvalidateOnAnimation(); return true; }
            @Override public void onLongPress(MotionEvent e) {
                int i = at(e.getX(), e.getY()); if (i < 0 || !book.editable || book.sheets.length < 2) return;
                if (!on.contains(i)) { on.clear(); on.add(i); host.chosen(); }
                if (on.size() == book.sheets.length) return;
                performHapticFeedback(HapticFeedbackConstants.LONG_PRESS); pull = true; fx = e.getX(); fy = e.getY(); aim(); postOnAnimation(run); invalidate();
            }
        });
    }
    void wear(Skin s) { skin = s; pic.setColorFilter(s.filter()); invalidate(); }
    void fresh() { on.removeIf(i -> i >= book.sheets.length); size(); invalidate(); }
    void show(int page) { size(); sy = (page / cols) * ch - (getHeight() - ch) / 2f; clamp(); }
    @Override protected void onSizeChanged(int w, int h, int ow, int oh) { size(); clamp(); }
    private void size() { cols = Math.max(2, Math.min(8, Math.round(getWidth() / (125 * dp)))); cw = getWidth() / cols; ch = (int) (cw * 1.32f + 26 * dp); }
    private int most() { return book == null ? 0 : Math.max(0, (book.sheets.length + cols - 1) / cols * ch + Math.round(16 * dp) - getHeight()); }
    private void clamp() { sy = Math.max(0, Math.min(sy, most())); invalidate(); }
    @Override public void computeScroll() { if (fling.computeScrollOffset()) { sy = fling.getCurrY(); clamp(); postInvalidateOnAnimation(); } }
    private boolean rtl() { return Main.ar; }
    private float left(int i) { int c = i % cols; return (rtl() ? cols - 1 - c : c) * cw; }
    private int at(float x, float y) { int c = Math.max(0, Math.min(cols - 1, (int) (x / cw))); if (rtl()) c = cols - 1 - c; int i = (int) ((y + sy) / ch) * cols + c; return i >= 0 && i < book.sheets.length ? i : -1; }
    /** Between which two pages the finger is. */
    private void aim() {
        float x = rtl() ? getWidth() - fx : fx; int row = (int) Math.max(0, (fy + sy) / ch), c = Math.max(0, Math.min(cols, Math.round(x / cw)));
        gap = Math.max(0, Math.min(book.sheets.length, row * cols + c));
    }
    private final Runnable run = new Runnable() {
        @Override public void run() {
            if (!pull) return;
            float e = 90 * dp, v = fy < e ? -(e - fy) / e : fy > getHeight() - e ? (fy - getHeight() + e) / e : 0;
            if (v != 0) { sy += Math.max(-1, Math.min(1, v)) * 16 * dp; clamp(); aim(); }
            postOnAnimation(this);
        }
    };
    @Override public boolean onTouchEvent(MotionEvent e) {
        if (book == null) return false;
        if (pull) {
            fx = e.getX(); fy = e.getY(); aim(); invalidate();
            if (e.getActionMasked() == MotionEvent.ACTION_UP) { pull = false; drop(); } else if (e.getActionMasked() == MotionEvent.ACTION_CANCEL) pull = false;
            return true;
        }
        taps.onTouchEvent(e); return true;
    }
    private void drop() {
        int n = book.sheets.length; int[] to = new int[n]; int k = 0, first = 0;
        for (int i = 0; i < gap; i++) if (!on.contains(i)) to[k++] = i;
        first = k; for (int i : on) to[k++] = i;
        for (int i = gap; i < n; i++) if (!on.contains(i)) to[k++] = i;
        boolean same = true; for (int i = 0; i < n; i++) same &= to[i] == i;
        if (same) { invalidate(); return; }
        int c = on.size(); on.clear(); for (int i = 0; i < c; i++) on.add(first + i);
        host.order(to);
    }
    @Override protected void onDraw(Canvas c) {
        c.drawColor(skin.canvas); if (book == null || cw == 0) return;
        int a = (int) (sy / ch) * cols, b = Math.min(book.sheets.length, ((int) ((sy + getHeight()) / ch) + 1) * cols); float m = 9 * dp;
        for (int i = a; i < b; i++) { Book.Sheet s = book.sheets[i]; if (s.thumb == null || s.thumbVer != s.ver) book.thumb(i, Math.round(cw - 2 * m), this::invalidate); }
        for (int i = a; i < b; i++) {
            Book.Sheet s = book.sheets[i]; float x = left(i), y = i / cols * ch - sy + 6 * dp, w = cw - 2 * m, h = ch - 32 * dp, z = Math.min(w / s.w, h / s.h), pw = s.w * z, ph = s.h * z; RectF v = new RectF(x + (cw - pw) / 2, y + (h - ph) / 2, x + (cw + pw) / 2, y + (h + ph) / 2); boolean sel = on.contains(i);
            if (sel) { p.setStyle(Paint.Style.FILL); p.setColor(skin.accent); RectF r = new RectF(v); r.inset(-4 * dp, -4 * dp); c.drawRoundRect(r, 6 * dp, 6 * dp, p); }
            p.setStyle(Paint.Style.FILL); p.setColor(skin.sheet()); c.drawRect(v, p); if (pull && sel) pic.setAlpha(90);
            if (s.thumb != null) c.drawBitmap(s.thumb, null, v, pic); pic.setAlpha(255);
            p.setTextSize(13 * dp); p.setTextAlign(Paint.Align.CENTER); p.setFakeBoldText(true); String t = "" + (i + 1); float tw = p.measureText(t) / 2 + 9 * dp, ty = y + h + 12 * dp;
            if (sel) { p.setColor(skin.accent); c.drawRoundRect(x + cw / 2f - tw, ty - 10 * dp, x + cw / 2f + tw, ty + 10 * dp, 9 * dp, 9 * dp, p); }
            p.setColor(sel ? skin.on : skin.text); c.drawText(t, x + cw / 2f, ty + 4.6f * dp, p);
        }
        if (!pull) return;
        int g = gap; boolean end = g == book.sheets.length || g % cols == 0 && g > 0 && (rtl() ? fx < cw / 2f : fx > getWidth() - cw / 2f); int cell = end ? g - 1 : g; float x = left(cell) + (end != rtl() ? cw : 0), y = cell / cols * ch - sy;
        p.setColor(skin.accent); c.drawRoundRect(x - 2.5f * dp, y + 2 * dp, x + 2.5f * dp, y + ch - 26 * dp, 3 * dp, 3 * dp, p);
        int i = on.first(); Bitmap t = book.sheets[i].thumb; float w = cw * .7f, h = t == null ? w * 1.3f : w * t.getHeight() / t.getWidth(); RectF v = new RectF(fx - w / 2, fy - h - 20 * dp, fx + w / 2, fy - 20 * dp);
        p.setColor(0x55000000); c.drawRect(v.left + 3 * dp, v.top + 4 * dp, v.right + 3 * dp, v.bottom + 4 * dp, p); if (t != null) c.drawBitmap(t, null, v, pic);
        if (on.size() > 1) { p.setColor(skin.accent); c.drawCircle(v.right, v.top, 14 * dp, p); p.setColor(skin.on); c.drawText("" + on.size(), v.right, v.top + 4.6f * dp, p); }
    }
}
