package com.waraqa.pdf;

import android.graphics.*;
import java.util.*;

/** Turns typed text and signatures into PDF drawing steps, so Arabic is always joined and looks the same everywhere. */
final class Ink {
    final byte[] steps; final float w, h;
    private Ink(String s, float w, float h) { steps = s.getBytes(); this.w = w; this.h = h; }

    private static String n(float v) { return String.format(Locale.US, "%.2f", v); }
    static String rgb(int c) { return n(Color.red(c) / 255f) + " " + n(Color.green(c) / 255f) + " " + n(Color.blue(c) / 255f); }
    static boolean rtl(String s) { for (char c : s.toCharArray()) { int d = Character.getDirectionality(c); if (d == Character.DIRECTIONALITY_LEFT_TO_RIGHT) return false; if (d == Character.DIRECTIONALITY_RIGHT_TO_LEFT || d == Character.DIRECTIONALITY_RIGHT_TO_LEFT_ARABIC) return true; } return false; }

    static boolean arabic(String s) { for (char c : s.toCharArray()) if (c >= 0x590 && c <= 0x8FF || c >= 0xFB1D && c <= 0xFEFC) return true; return false; }
    static Ink text(String s, float size, int color) { return text(s, size, color, false, true); }
    static Ink text(String s, float size, int color, boolean serif, boolean bold) {
        Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
        p.setTypeface(serif ? Typeface.create(Typeface.SERIF, bold ? Typeface.BOLD : Typeface.NORMAL) : Typeface.create(bold ? "sans-serif-medium" : "sans-serif", Typeface.NORMAL));
        p.setTextSize(100);
        String[] ls = s.split("\n");
        float f = size / 100, wide = 1, gap = 140;
        for (String l : ls) wide = Math.max(wide, p.measureText(l));
        boolean rtl = rtl(s);
        float hh = gap * ls.length;
        StringBuilder b = new StringBuilder(rgb(color)).append(" rg\n");
        for (int i = 0; i < ls.length; i++) {
            Path q = new Path();
            p.getTextPath(ls[i], 0, ls[i].length(), rtl ? wide - p.measureText(ls[i]) : 0, gap * i + 105, q);
            PathMeasure m = new PathMeasure(q, true);
            do {
                if (m.getLength() <= 0) continue;
                Path one = new Path();
                m.getSegment(0, m.getLength(), one, true);
                float[] a = one.approximate(.15f);
                for (int k = 0; k + 2 < a.length; k += 3) b.append(n(a[k + 1] * f)).append(' ').append(n((hh - a[k + 2]) * f)).append(k == 0 ? " m " : " l ");
                b.append("h\n");
            } while (m.nextContour());
        }
        b.append("f\n");
        return new Ink(b.toString(), wide * f, hh * f);
    }

    /** strokes: points as fractions of the pad; ratio: pad height / width. */
    static Ink sign(List<List<PointF>> strokes, float w, int color) {
        RectF r = null;
        for (List<PointF> s : strokes) for (PointF p : s) { if (r == null) r = new RectF(p.x, p.y, p.x, p.y); else r.union(p.x, p.y); }
        if (r == null || r.width() <= 0) return null;
        r.inset(-r.width() * .03f, -r.width() * .03f);
        float f = w / r.width();
        StringBuilder b = new StringBuilder(rgb(color)).append(" RG ").append(n(w * .016f)).append(" w 1 J 1 j\n");
        for (List<PointF> s : strokes) {
            for (int i = 0; i < s.size(); i++) b.append(n((s.get(i).x - r.left) * f)).append(' ').append(n((r.bottom - s.get(i).y) * f)).append(i == 0 ? " m " : " l ");
            if (s.size() == 1) b.append(n((s.get(0).x - r.left) * f + .1f)).append(' ').append(n((r.bottom - s.get(0).y) * f)).append(" l ");
            b.append("S\n");
        }
        return new Ink(b.toString(), w, r.height() * f);
    }
}
