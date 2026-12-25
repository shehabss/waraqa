package com.waraqa.pdf;

import android.graphics.PointF;
import com.artifex.mupdf.fitz.*;
import java.util.*;

/** The eraser: rubs out the bit of a drawn mark it passes over, the way it does on paper. The page itself is left alone. (Windows: sonic/rub.py) */
final class Rub {
    private final List<double[]> way = new ArrayList<>();
    private final double r;
    private final PDFDocument pdf;
    private final boolean look;                    // only see whether there is anything, change nothing
    private double x0 = 1e9, y0 = 1e9, x1 = -1e9, y1 = -1e9;

    private Rub(PDFDocument d, List<PointF> l, float radius, boolean look) {
        pdf = d; r = radius; this.look = look; PointF a = l.get(0); add(a.x, a.y);
        for (PointF b : l) { double s = Math.hypot(b.x - a.x, b.y - a.y); int n = (int) Math.ceil(s / (r / 4)); for (int i = 1; i <= n; i++) add(a.x + (b.x - a.x) * (double) i / n, a.y + (b.y - a.y) * (double) i / n); a = b; }
    }
    private void add(double x, double y) { way.add(new double[]{x, y}); x0 = Math.min(x0, x); y0 = Math.min(y0, y); x1 = Math.max(x1, x); y1 = Math.max(y1, y); }

    /** True when something was there. */
    static boolean go(PDFDocument d, PDFPage p, List<PointF> l, float radius, boolean look) {
        Rub k = new Rub(d, l, radius, look); PDFAnnotation[] all = p.getAnnotations(); boolean hit = false;
        if (all == null) return false;
        for (PDFAnnotation a : all) if (!Book.skip(a) && (a.getFlags() & (PDFAnnotation.IS_LOCKED | PDFAnnotation.IS_READ_ONLY)) == 0 && k.near(a) && k.cut(p, a)) { hit = true; if (look) return true; }
        if (hit) return true;
        for (int i = all.length - 1; i >= 0; i--) {                                            // writing goes whole, and only when nothing drawn lay in the way
            PDFAnnotation a = all[i]; int t = a.getType(); if (Book.skip(a) || (a.getFlags() & (PDFAnnotation.IS_LOCKED | PDFAnnotation.IS_READ_ONLY)) != 0) continue;
            boolean words = t == PDFAnnotation.TYPE_TEXT || t == PDFAnnotation.TYPE_FREE_TEXT || t == PDFAnnotation.TYPE_STAMP && a.getContents() != null && !a.getContents().trim().isEmpty() || t != PDFAnnotation.TYPE_LINE && filled(a);
            if (!words) continue;
            Rect b = a.getBounds();
            for (double[] q : k.way) if (q[0] >= b.x0 - k.r / 2 && q[0] <= b.x1 + k.r / 2 && q[1] >= b.y0 - k.r / 2 && q[1] <= b.y1 + k.r / 2) { if (!look) p.deleteAnnotation(a); return true; }
        }
        return false;
    }
    private static boolean filled(PDFAnnotation a) { return a.hasInteriorColor() && a.getInteriorColor() != null && a.getInteriorColor().length > 0; }
    private boolean near(PDFAnnotation a) { Rect b = a.getBounds(); return x0 - r <= b.x1 && x1 + r >= b.x0 && y0 - r <= b.y1 && y1 + r >= b.y0; }

    private boolean cut(PDFPage page, PDFAnnotation a) {
        int t = a.getType(); double w = a.hasBorder() ? a.getBorderWidth() : 1;
        if (t == PDFAnnotation.TYPE_HIGHLIGHT || t == PDFAnnotation.TYPE_UNDERLINE || t == PDFAnnotation.TYPE_STRIKE_OUT || t == PDFAnnotation.TYPE_SQUIGGLY) {
            List<Quad> left = new ArrayList<>(); boolean hit = false;
            for (Quad q : a.getQuadPoints()) { List<Quad> k = quad(q); if (k == null) left.add(q); else { hit = true; left.addAll(k); } }
            if (!hit || look) return hit;
            if (left.isEmpty()) page.deleteAnnotation(a); else { a.setQuadPoints(left.toArray(new Quad[0])); Book.finish(pdf, a); }
            return true;
        }
        if (t == PDFAnnotation.TYPE_LINE) return line(page, a, w);
        List<List<double[]>> all = new ArrayList<>();
        if (t == PDFAnnotation.TYPE_INK) for (Point[] s : a.getInkList()) all.add(list(s));
        else if (filled(a)) return false;
        else if (t == PDFAnnotation.TYPE_SQUARE || t == PDFAnnotation.TYPE_CIRCLE) {
            Rect b = a.getRect(); PDFObject rd = a.getObject().get("RD"); double e = rd != null && rd.isArray() ? 0 : w / 2;
            double ax = b.x0 + e, ay = b.y0 + e, bx = b.x1 - e, by = b.y1 - e; List<double[]> l = new ArrayList<>();
            if (t == PDFAnnotation.TYPE_CIRCLE) for (int i = 0; i <= 96; i++) l.add(new double[]{(ax + bx) / 2 + (bx - ax) / 2 * Math.cos(Math.PI * i / 48), (ay + by) / 2 + (by - ay) / 2 * Math.sin(Math.PI * i / 48)});
            else if (a.hasBorderEffect() && a.getBorderEffect() == PDFAnnotation.BORDER_EFFECT_CLOUDY) cloud(l, ax, ay, bx, by, 4.5 * Math.max(1, a.getBorderEffectIntensity()));
            else for (double[] q : new double[][]{{ax, ay}, {bx, ay}, {bx, by}, {ax, by}, {ax, ay}}) l.add(q);
            all.add(l);
        } else if (t == PDFAnnotation.TYPE_POLYGON || t == PDFAnnotation.TYPE_POLY_LINE) { List<double[]> l = list(a.getVertices()); if (t == PDFAnnotation.TYPE_POLYGON && !l.isEmpty()) l.add(l.get(0)); all.add(l); }
        else return false;
        List<List<double[]>> left = new ArrayList<>(); boolean hit = false;
        for (List<double[]> l : all) { List<List<double[]>> k = stroke(l, w); if (k == null) left.add(l); else { hit = true; left.addAll(k); } }
        if (!hit || look) return hit;
        if (left.isEmpty()) { page.deleteAnnotation(a); return true; }
        if (t != PDFAnnotation.TYPE_INK) {                                                    // a box with a gap in it is a drawn line from now on
            PDFObject o = a.getObject(); o.put("Subtype", pdf.newName("Ink")); for (String n : new String[]{"RD", "BE", "Vertices", "IC", "LE", "Subj", "IT"}) o.delete(n);
        }
        Point[][] k = new Point[left.size()][]; for (int i = 0; i < k.length; i++) { List<double[]> l = left.get(i); k[i] = new Point[l.size()]; for (int j = 0; j < k[i].length; j++) k[i][j] = pt(l.get(j)); }
        a.setInkList(k); Book.finish(pdf, a); return true;
    }
    /** A line or an arrow: what is left are lines too, and the head stays with its end. */
    private boolean line(PDFPage page, PDFAnnotation a, double w) {
        List<double[]> l = list(a.getLine()); List<List<double[]>> left = stroke(l, w);
        if (left == null) return false; if (look) return true; if (left.isEmpty()) { page.deleteAnnotation(a); return true; }
        int[] ends = a.getLineEndingStyles(); double[] from = l.get(0), to = l.get(1); int keep = 0; int[][] heads = new int[left.size()][];
        for (int i = heads.length - 1; i >= 0; i--) { List<double[]> q = left.get(i); heads[i] = new int[]{far(q.get(0), from) < 1e-3 ? ends[0] : 0, far(q.get(q.size() - 1), to) < 1e-3 ? ends[1] : 0}; if (heads[i][0] + heads[i][1] > 0) keep = i; }
        for (int i = 0; i < heads.length; i++) {
            List<double[]> q = left.get(i); PDFAnnotation n = i == keep ? a : page.createAnnotation(PDFAnnotation.TYPE_LINE);
            if (n != a) { n.setColor(a.getColor()); n.setBorderWidth((float) w); n.setFlags(a.getFlags()); if (a.getOpacity() < 1) n.setOpacity(a.getOpacity()); if (filled(a)) n.setInteriorColor(a.getInteriorColor()); }
            n.setLine(pt(q.get(0)), pt(q.get(q.size() - 1))); n.setLineEndingStyles(heads[i][0], heads[i][1]); n.update();
        }
        return true;
    }

    private static Point pt(double[] q) { return new Point((float) q[0], (float) q[1]); }
    private static List<double[]> list(Point[] p) { List<double[]> l = new ArrayList<>(); if (p != null) for (Point q : p) l.add(new double[]{q.x, q.y}); return l; }
    private static double far(double[] a, double[] b) { return Math.hypot(a[0] - b[0], a[1] - b[1]); }

    /** What is left of a line of this width, or null when it was not touched. */
    private List<List<double[]>> stroke(List<double[]> p, double w) {
        double side = r + w / 2, all = 0; for (int i = 1; i < p.size(); i++) all += far(p.get(i - 1), p.get(i));
        List<List<double[]>> out = new ArrayList<>(); List<double[]> cur = new ArrayList<>(); boolean hit = false;
        if (p.isEmpty()) return null;
        if (all < 1e-6) { for (double[] q : way) if (far(q, p.get(0)) <= side) return out; return null; }
        for (int i = 1; i < p.size(); i++) {
            double[] a = p.get(i - 1), b = p.get(i); double L = far(a, b); if (L < 1e-9) continue;
            double ux = (b[0] - a[0]) / L, uy = (b[1] - a[1]) / L, at = 0; List<double[]> gone = new ArrayList<>();
            for (double[] q : way) {
                double dx = q[0] - a[0], dy = q[1] - a[1], off = Math.abs(dx * uy - dy * ux) / side; if (off >= 1) continue;
                double h = r * Math.sqrt(1 - off * off), t = dx * ux + dy * uy; if (t + h > 0 && t - h < L) gone.add(new double[]{t - h, t + h});
            }
            if (cur.isEmpty()) cur.add(a);
            for (double[] g : merged(gone, r / 5)) {
                hit = true;
                if (g[0] > at) cur.add(new double[]{a[0] + ux * g[0], a[1] + uy * g[0]});
                if (cur.size() > 1) out.add(cur);
                cur = new ArrayList<>(); at = g[1]; if (at < L) cur.add(new double[]{a[0] + ux * at, a[1] + uy * at});
            }
            if (at < L) cur.add(b);
        }
        if (cur.size() > 1) out.add(cur);
        if (!hit) return null;
        for (Iterator<List<double[]>> it = out.iterator(); it.hasNext(); ) { List<double[]> l = it.next(); double n = 0; for (int i = 1; i < l.size(); i++) n += far(l.get(i - 1), l.get(i)); if (n <= r * .3) it.remove(); }     // no crumbs
        return out;
    }
    private static List<double[]> merged(List<double[]> l, double gap) {
        l.sort((a, b) -> Double.compare(a[0], b[0])); List<double[]> o = new ArrayList<>();
        for (double[] g : l) { double[] e = o.isEmpty() ? null : o.get(o.size() - 1); if (e != null && g[0] <= e[1] + gap) e[1] = Math.max(e[1], g[1]); else o.add(g.clone()); }
        return o;
    }
    /** What is left of one marked line of text, or null. */
    private List<Quad> quad(Quad q) {
        double L = Math.hypot(q.ur_x - q.ul_x, q.ur_y - q.ul_y), H = Math.hypot(q.ll_x - q.ul_x, q.ll_y - q.ul_y); if (L < 1e-6 || H < 1e-6) return null;
        double ux = (q.ur_x - q.ul_x) / L, uy = (q.ur_y - q.ul_y) / L, vx = (q.ll_x - q.ul_x) / H, vy = (q.ll_y - q.ul_y) / H, at = 0; List<double[]> gone = new ArrayList<>();
        for (double[] p : way) { double dx = p[0] - q.ul_x, dy = p[1] - q.ul_y, t = dx * ux + dy * uy, v = dx * vx + dy * vy; if (v > -r / 2 && v < H + r / 2 && t > -r && t < L + r) gone.add(new double[]{t - r, t + r}); }
        if (gone.isEmpty()) return null;
        List<Quad> out = new ArrayList<>(); List<double[]> m = merged(gone, r / 5); m.add(new double[]{L, L});
        for (double[] g : m) {
            if (g[0] - at > Math.max(r * .3, .5)) out.add(new Quad((float) (q.ul_x + ux * at), (float) (q.ul_y + uy * at), (float) (q.ul_x + ux * g[0]), (float) (q.ul_y + uy * g[0]), (float) (q.ll_x + ux * at), (float) (q.ll_y + uy * at), (float) (q.ll_x + ux * g[0]), (float) (q.ll_y + uy * g[0])));
            at = Math.max(at, g[1]);
        }
        return out;
    }
    /** The outline of a revision cloud: small arcs that bulge outwards. */
    private static void cloud(List<double[]> l, double ax, double ay, double bx, double by, double rad) {
        double[][] c = {{ax, ay}, {bx, ay}, {bx, by}, {ax, by}, {ax, ay}};
        for (int s = 0; s < 4; s++) {
            double dx = c[s + 1][0] - c[s][0], dy = c[s + 1][1] - c[s][1], L = Math.hypot(dx, dy); int n = Math.max(1, (int) Math.round(L / (rad * 1.7))); double h = L / n / 2, base = Math.atan2(dy, dx);
            for (int i = 0; i < n; i++) for (int j = 0; j <= 8; j++) { double t = Math.PI - Math.PI * j / 8, u = h * Math.cos(t), v = -h * .9 * Math.sin(t), mx = c[s][0] + dx * (i + .5) / n, my = c[s][1] + dy * (i + .5) / n; l.add(new double[]{mx + u * Math.cos(base) - v * Math.sin(base), my + u * Math.sin(base) + v * Math.cos(base)}); }
        }
        l.add(l.get(0));
    }
}
