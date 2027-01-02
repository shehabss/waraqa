package com.waraqa.pdf;

import android.graphics.RectF;
import com.artifex.mupdf.fitz.*;
import java.util.*;

/** Changes to what a page itself says and shows: its text, pictures, tables and lines. Runs on the document's own thread.
 *  Places are in page points as seen on screen (y goes down, turned pages upright). Nothing is covered up: old things are really taken out. */
final class Edits {
    static final class Char { int c, argb; float ox, oy, size, cx, cy; RectF box; Font font; }
    static final class Line {
        final List<Char> chars = new ArrayList<>(); float dx = 1, dy; RectF box;
        String text() { StringBuilder b = new StringBuilder(); for (Char c : chars) b.appendCodePoint(c.c); return b.toString().replaceAll("\\s+$", ""); }
        /** How far along the line, and how high above it, a point is. */
        float along(float x, float y) { return (x - chars.get(0).ox) * dx + (y - chars.get(0).oy) * dy; }
        float size() { float m = 0; for (Char c : chars) m = Math.max(m, c.size); return m; }
    }
    static final class Part { RectF box; int kind; }                 // what one can pick up: see below
    static final int PICTURE = 1, GROUP = 2, WORDS = 3, AREA = 4;
    static final class Nothing extends RuntimeException { }

    static boolean nul(PDFObject o) { return o == null || o.isNull(); }
    private static Rect r(RectF b) { return new Rect(b.left, b.top, b.right, b.bottom); }
    private static RectF f(Rect b) { return new RectF(b.x0, b.y0, b.x1, b.y1); }
    private static String n(float v) { return String.format(Locale.US, "%.4f", v); }
    private static String cm(Matrix m) { return n(m.a) + " " + n(m.b) + " " + n(m.c) + " " + n(m.d) + " " + n(m.e) + " " + n(m.f) + " cm\n"; }

    // ---- reading a page ------------------------------------------------------------
    static List<Line> lines(DisplayList dl) {
        final List<Line> all = new ArrayList<>();
        StructuredText t = dl.toStructuredText("preserve-whitespace");
        try {
            t.walk(new StructuredTextWalker() {
                Line l;
                public void onImageBlock(Rect b, Matrix m, Image i) { }
                public void beginTextBlock(Rect b, int flags) { }
                public void endTextBlock() { }
                public void beginLine(Rect b, int wmode, Point d) { l = new Line(); l.box = f(b); if (d != null && Math.hypot(d.x, d.y) > .5) { l.dx = d.x; l.dy = d.y; } }
                public void endLine() { if (!l.chars.isEmpty() && !l.text().trim().isEmpty()) all.add(l); }
                public void onChar(int c, Point o, Font font, float size, Quad q, int argb, int flags, int bidi) {
                    Char k = new Char(); k.c = c == 0xA0 ? ' ' : c; k.argb = argb; k.ox = o.x; k.oy = o.y; k.size = size; k.font = font; Rect b = q.toRect(); k.box = f(b); k.cx = (b.x0 + b.x1) / 2; k.cy = (b.y0 + b.y1) / 2; l.chars.add(k);
                }
                public void beginStruct(String a, String b, int i) { }
                public void endStruct() { }
                public void onVector(Rect b, VectorInfo i, int argb) { }
            });
        } finally { t.destroy(); }
        return all;
    }

    /** Where the pictures are. */
    static List<Rect> pictures(DisplayList dl) {
        final List<Rect> all = new ArrayList<>(); StructuredText t = dl.toStructuredText("preserve-images");
        try {
            t.walk(new StructuredTextWalker() {
                public void onImageBlock(Rect b, Matrix m, Image i) { if (i != null) i.destroy(); if (b.x1 > b.x0 && b.y1 > b.y0) all.add(b); }               // inside out: cut off wholly, nobody sees it
                public void beginTextBlock(Rect b, int flags) { }
                public void endTextBlock() { }
                public void beginLine(Rect b, int wmode, Point d) { }
                public void endLine() { }
                public void onChar(int c, Point o, Font font, float size, Quad q, int argb, int flags, int bidi) { }
                public void beginStruct(String a, String b, int i) { }
                public void endStruct() { }
                public void onVector(Rect b, VectorInfo i, int argb) { }
            });
        } finally { t.destroy(); }
        return all;
    }

    /** A drawing target that draws nothing and only takes notes. */
    static class Look extends Device {
        void thing(Rect b) { }
        void words(Text t, Matrix m) { }
        private final StrokeState thin = new StrokeState(0, 1, 0.0001f, 10);              // the library wants a pen even to measure a filled shape
        /** A path lives inside the list it comes from: left for Java's own cleaning, it is let go after its list, and crashes. */
        private void path(Path p, StrokeState s, Matrix m) { Rect b; try { b = p.getBounds(s == null ? thin : s, m); } finally { p.destroy(); if (s != null) s.destroy(); } thing(b); }
        public void close() { }
        public void fillPath(Path p, boolean e, Matrix m, ColorSpace c, float[] k, float a, int x) { path(p, null, m); }
        public void strokePath(Path p, StrokeState s, Matrix m, ColorSpace c, float[] k, float a, int x) { path(p, s, m); }
        public void clipPath(Path p, boolean e, Matrix m) { p.destroy(); }
        public void clipStrokePath(Path p, StrokeState s, Matrix m) { p.destroy(); s.destroy(); }
        public void fillText(Text t, Matrix m, ColorSpace c, float[] k, float a, int x) { words(t, m); t.destroy(); }
        public void strokeText(Text t, StrokeState s, Matrix m, ColorSpace c, float[] k, float a, int x) { words(t, m); t.destroy(); s.destroy(); }
        public void clipText(Text t, Matrix m) { t.destroy(); }
        public void clipStrokeText(Text t, StrokeState s, Matrix m) { t.destroy(); s.destroy(); }
        public void ignoreText(Text t, Matrix m) { t.destroy(); }
        public void fillShade(Shade s, Matrix m, float a, int x) { s.destroy(); }
        public void fillImage(Image i, Matrix m, float a, int x) { i.destroy(); }
        public void fillImageMask(Image i, Matrix m, ColorSpace c, float[] k, float a, int x) { i.destroy(); }
        public void clipImageMask(Image i, Matrix m) { i.destroy(); }
        public void popClip() { }
        public void beginMask(Rect r, boolean l, ColorSpace c, float[] k, int x) { }
        public void endMask() { }
        public void beginGroup(Rect r, ColorSpace c, boolean i, boolean k, int b, float a) { }
        public void endGroup() { }
        public int beginTile(Rect a, Rect v, float x, float y, Matrix m, int id, int d) { return 0; }
        public void endTile() { }
        public void renderFlags(int a, int b) { }
        public void setDefaultColorSpaces(DefaultColorSpaces d) { }
        public void beginLayer(String s) { }
        public void endLayer() { }
        public void beginStructure(int a, String s, int i) { }
        public void endStructure() { }
        public void beginMetatext(int a, String s) { }
        public void endMetatext() { }
    }
    private static void look(DisplayList dl, Look d, Rect where, Cookie ck) { try { dl.run(d, Matrix.Identity(), where == null ? Rect.Infinite() : where, ck); } finally { d.destroy(); if (ck != null) ck.destroy(); } }

    /** Pictures, tables, drawings and lines of writing one can point at. A dense drawing gives pictures and writing only. */
    static List<Part> parts(DisplayList dl, List<Line> lines) {
        final int cap = 6000; final Rect pg = dl.getBounds(); final float all = Math.max(1, (pg.x1 - pg.x0) * (pg.y1 - pg.y0));
        final List<Part> out = new ArrayList<>(); final List<RectF> paths = new ArrayList<>(); final int[] n = {0}; final Cookie ck = new Cookie();
        for (Rect b : pictures(dl)) { RectF v = in(b, pg); if (Math.min(v.width(), v.height()) <= 3 || v.width() * v.height() >= all * .85f) continue; boolean twice = false; for (Part o : out) twice |= o.box.equals(v); if (!twice) add(out, v, PICTURE); }
        look(dl, new Look() {
            @Override void thing(Rect b) {
                if (++n[0] > cap) { ck.abort(); return; }                 // asking one by one is slow, and nobody taps a table in such a sheet: there a box is drawn around what is wanted
                RectF v = in(b, pg); float w = v.width(), h = v.height();
                if (w >= 0 && h >= 0 && w * h < all * .6f) paths.add(v);
            }
        }, null, ck);
        if (n[0] <= cap) for (RectF g : groups(paths, Math.max(pg.x1 - pg.x0, pg.y1 - pg.y0) / 140)) if (Math.min(g.width(), g.height()) > 8 && g.width() * g.height() < all * .85f) add(out, g, GROUP);
        for (Line l : lines) add(out, l.box, WORDS);
        return out;
    }
    private static RectF in(Rect b, Rect pg) { return new RectF(Math.max(b.x0, pg.x0), Math.max(b.y0, pg.y0), Math.min(b.x1, pg.x1), Math.min(b.y1, pg.y1)); }
    private static void add(List<Part> l, RectF b, int kind) { Part p = new Part(); p.box = new RectF(b); p.kind = kind; l.add(p); }

    /** Boxes that touch or nearly touch become one, by dropping them on a grid. */
    static List<RectF> groups(List<RectF> l, float cell) {
        int[] up = new int[l.size()]; for (int i = 0; i < up.length; i++) up[i] = i;
        Map<Long, Integer> grid = new HashMap<>();
        for (int i = 0; i < up.length; i++) {
            RectF q = l.get(i);
            for (int x = (int) Math.floor(q.left / cell); x <= (int) Math.floor(q.right / cell); x++) for (int y = (int) Math.floor(q.top / cell); y <= (int) Math.floor(q.bottom / cell); y++) {
                Integer j = grid.putIfAbsent((long) x << 32 ^ (y & 0xFFFFFFFFL), i);
                if (j != null) { int a = root(up, i), b = root(up, j); if (a != b) up[a] = b; }
            }
        }
        Map<Integer, RectF> out = new LinkedHashMap<>();
        for (int i = 0; i < up.length; i++) {
            int k = root(up, i); RectF b = out.get(k), q = l.get(i);
            if (b == null) out.put(k, new RectF(q)); else b.set(Math.min(b.left, q.left), Math.min(b.top, q.top), Math.max(b.right, q.right), Math.max(b.bottom, q.bottom));      // RectF.union() skips flat boxes, and a line is one
        }
        return new ArrayList<>(out.values());
    }
    private static int root(int[] up, int i) { while (up[i] != i) i = up[i] = up[up[i]]; return i; }

    // ---- taking things out ------------------------------------------------------------
    /** Thin strips through the middle of a run of letters, so the lines above and below stay whole. */
    private static void strips(Line l, boolean[] take, List<Quad> out) {
        for (int i = 0; i < take.length; i++) {
            if (!take[i]) continue;
            int j = i; while (j + 1 < take.length && take[j + 1]) j++;
            float u0 = Float.MAX_VALUE, u1 = -u0, s = 0; boolean flat = Math.abs(l.dx) > .999f || Math.abs(l.dy) > .999f;
            for (int k = i; k <= j; k++) {
                Char c = l.chars.get(k); s = Math.max(s, c.size);
                if (flat) { float a = l.along(c.box.left, c.box.top), b = l.along(c.box.right, c.box.bottom); u0 = Math.min(u0, Math.min(a, b)); u1 = Math.max(u1, Math.max(a, b)); }
                else { float a = l.along(c.cx, c.cy); u0 = Math.min(u0, a - c.size * .2f); u1 = Math.max(u1, a + c.size * .2f); }
            }
            float in = Math.min(.3f, s * .05f); u0 += in; u1 -= in; if (u1 < u0) { float m = (u0 + u1) / 2; u0 = m - .05f; u1 = m + .05f; }
            Char o = l.chars.get(0), c = l.chars.get(i); float nx = l.dy, ny = -l.dx, v = (c.ox - o.ox) * nx + (c.oy - o.oy) * ny, lo = v + s * .12f, hi = v + s * .38f;
            out.add(new Quad(o.ox + l.dx * u0 + nx * hi, o.oy + l.dy * u0 + ny * hi, o.ox + l.dx * u1 + nx * hi, o.oy + l.dy * u1 + ny * hi, o.ox + l.dx * u0 + nx * lo, o.oy + l.dy * u0 + ny * lo, o.ox + l.dx * u1 + nx * lo, o.oy + l.dy * u1 + ny * lo));
            i = j;
        }
    }

    private static final class Cut { List<Quad> text = new ArrayList<>(); List<RectF> art = new ArrayList<>(), pics = new ArrayList<>(); int artHow = PDFPage.REDACT_LINE_ART_REMOVE_IF_COVERED, picHow = PDFPage.REDACT_IMAGE_PIXELS; }
    /** Takes things out of page i for good. Comments are set aside first: thousands of them would make this crawl, and they must survive it. */
    private static void cut(PDFDocument pdf, int i, Cut c) {
        if (c.text.isEmpty() && c.art.isEmpty() && c.pics.isEmpty()) return;
        PDFObject o = pdf.findPage(i), notes = o.get("Annots"); boolean had = !nul(notes);
        if (had) o.delete("Annots");
        PDFPage p = (PDFPage) pdf.loadPage(i);
        try {
            if (!c.text.isEmpty()) { PDFAnnotation a = p.createAnnotation(PDFAnnotation.TYPE_REDACT); for (Quad q : c.text) a.addQuadPoint(q); a.destroy(); p.applyRedactions(false, PDFPage.REDACT_IMAGE_NONE, PDFPage.REDACT_LINE_ART_NONE, PDFPage.REDACT_TEXT_REMOVE); }
            if (!c.art.isEmpty()) { box(p, c.art); p.applyRedactions(false, PDFPage.REDACT_IMAGE_NONE, c.artHow, PDFPage.REDACT_TEXT_NONE); }
            if (!c.pics.isEmpty()) { box(p, c.pics); p.applyRedactions(false, c.picHow, PDFPage.REDACT_LINE_ART_NONE, PDFPage.REDACT_TEXT_NONE); }
        } finally { p.destroy(); if (had) o.put("Annots", notes); else o.delete("Annots"); }
        sweep(pdf, pdf.findPage(i));
    }
    private static final java.util.regex.Pattern PAINTS = java.util.regex.Pattern.compile("(?:^|[\\s)\\]>}])(?:f|F|f\\*|B|B\\*|b|b\\*|S|s|sh|Tj|TJ|'|\"|EI)(?=\\s|$)"), CALLS = java.util.regex.Pattern.compile("/(Fm\\d+) Do\\b");
    /** The cutting leaves drawings behind that have become empty, and copies them again each time: twice as many after every change. */
    private static void sweep(PDFDocument pdf, PDFObject page) {
        PDFObject cs = page.get("Contents"), res = page.get("Resources"), x = nul(res) ? null : res.get("XObject");
        if (nul(x) || nul(cs) || cs.isArray() || nul(x.get("Fm1"))) return;
        byte[] raw = cs.readStream(); String s = new String(raw, java.nio.charset.StandardCharsets.ISO_8859_1); java.util.regex.Matcher m = CALLS.matcher(s); StringBuffer b = new StringBuffer(raw.length); Map<String, Boolean> seen = new HashMap<>(); boolean any = false;
        while (m.find()) {
            String n = m.group(1); Boolean e = seen.get(n); if (e == null) seen.put(n, e = empty(x.get(n), 0));
            if (e) { m.appendReplacement(b, ""); any = true; }
        }
        if (!any) return;
        m.appendTail(b); for (Map.Entry<String, Boolean> e : seen.entrySet()) if (e.getValue()) x.delete(e.getKey());
        Buffer t = new Buffer(b.length() + 1); t.writeBytes(b.toString().getBytes(java.nio.charset.StandardCharsets.ISO_8859_1));
        page.put("Contents", pdf.addStream(t));
    }
    /** If all that is drawn is one thing moved earlier: that thing, and where it stands. Moving it again must not wrap it once more. */
    private static Object[] single(PDFObject cs, PDFObject page) {
        if (cs.isArray()) return null;
        byte[] raw = cs.readStream(); if (raw.length > 4000) return null;
        Matrix m = new Matrix(), at = null; Deque<Matrix> up = new ArrayDeque<>(); Deque<Boolean> inks = new ArrayDeque<>(); boolean ink = false; List<String> w = new ArrayList<>(); String n = null;
        for (String t : new String(raw, java.nio.charset.StandardCharsets.ISO_8859_1).trim().split("\\s+")) {
            if (t.startsWith("/") || t.matches("[-+.\\d]+")) { w.add(t); continue; }
            try {
                if (t.equals("q")) { up.push(new Matrix(m)); inks.push(ink); } else if (t.equals("Q")) { m = up.isEmpty() ? new Matrix() : up.pop(); ink = !inks.isEmpty() && inks.pop(); }
                else if (t.matches("rg|RG|g|G|k|K|w|J|j|M")) ink = true;
                else if (t.equals("cm") && w.size() == 6) { float[] v = new float[6]; for (int i = 0; i < 6; i++) v[i] = Float.parseFloat(w.get(i)); m = new Matrix(new Matrix(v[0], v[1], v[2], v[3], v[4], v[5]), m); }
                else if (t.equals("Do") && w.size() == 1 && n == null && !ink) { n = w.get(0).substring(1); at = m; }
                else return null;
            } catch (NumberFormatException e) { return null; }
            w.clear();
        }
        PDFObject res = page.get("Resources"), x = nul(res) || n == null ? null : res.get("XObject"), f = nul(x) ? null : x.get(n);
        return nul(f) || !"Form".equals(name(f.get("Subtype"))) || !nul(f.get("Matrix")) || !nul(f.get("Group")) ? null : new Object[]{f, at};
    }
    private static int depth(PDFObject f, int d) {
        if (d > 16 || nul(f) || !"Form".equals(name(f.get("Subtype")))) return d;
        PDFObject res = f.get("Resources"), x = nul(res) ? null : res.get("XObject"); final int[] most = {d + 1};
        if (!nul(x)) keys(x, (n, o) -> { if (most[0] <= 16) most[0] = Math.max(most[0], depth(o, d + 1)); });
        return most[0];
    }
    private static boolean empty(PDFObject f, int deep) {
        if (nul(f)) return true;
        if (deep > 40 || !"Form".equals(name(f.get("Subtype")))) return false;
        byte[] raw = f.readStream(); if (raw.length > 60_000) return false;
        String s = new String(raw, java.nio.charset.StandardCharsets.ISO_8859_1);
        if (PAINTS.matcher(s).find()) return false;
        PDFObject res = f.get("Resources"), x = nul(res) ? null : res.get("XObject"); java.util.regex.Matcher m = java.util.regex.Pattern.compile("/(\\S+) Do\\b").matcher(s);
        while (m.find()) if (nul(x) || !empty(x.get(m.group(1)), deep + 1)) return false;
        return true;
    }
    private static void box(PDFPage p, List<RectF> l) { for (RectF b : l) { PDFAnnotation a = p.createAnnotation(PDFAnnotation.TYPE_REDACT); a.setRect(r(b)); a.destroy(); } }        // left to Java's own cleaning, they would be let go after their page, and crash

    // ---- putting things in ----------------------------------------------------------------
    /** Adds drawing steps on top of a page. What was there is closed off first, so it cannot turn or colour them. */
    static void append(PDFDocument pdf, PDFObject page, String steps) {
        PDFObject was = page.get("Contents"), list = pdf.newArray();
        boolean ours = !nul(was) && was.isArray() && was.size() > 1 && "Waraqa".equals(name(was.get(0).get("By")));
        if (ours) for (int i = 0; i < was.size(); i++) add(list, was.get(i));
        else {
            PDFObject d = pdf.newDictionary(); d.put("By", pdf.newName("Waraqa"));
            add(list, pdf.addStream("q\n", d));
            if (!nul(was)) { if (was.isArray()) for (int i = 0; i < was.size(); i++) add(list, was.get(i)); else add(list, was); }
            add(list, pdf.addStream("\nQ\n"));
        }
        add(list, pdf.addStream("q\n" + steps + "Q\n"));
        page.put("Contents", list);
    }
    /** PDFObject.push() takes the object without counting it, and it is gone at the next cleaning; put() counts. */
    private static void add(PDFObject list, PDFObject o) { list.put(list.size(), o); }
    /** What a page has or gets from the ones above it. (getInheritable() hands out things without counting them.) */
    static PDFObject up(PDFObject page, String key) { PDFObject p = page; for (int i = 0; i < 60 && !nul(p); i++) { PDFObject v = p.get(key); if (!nul(v)) return v; p = p.get("Parent"); } return null; }
    private static String name(PDFObject o) { return nul(o) || !o.isName() ? "" : o.asName(); }
    /** Gives a font, picture or drawing a free name on the page. */
    static String give(PDFDocument pdf, PDFObject page, String kind, PDFObject what) {
        PDFObject res = up(page, "Resources");
        if (nul(res)) { page.put("Resources", pdf.newDictionary()); res = page.get("Resources"); }
        PDFObject d = res.get(kind);
        if (nul(d)) { res.put(kind, pdf.newDictionary()); d = res.get(kind); }
        int k = 1; while (!nul(d.get("Wq" + k))) k++;
        d.put("Wq" + k, what);
        return "Wq" + k;
    }
    /** From what one sees back to the page's own units. */
    static Matrix back(PDFDocument pdf, int i) { PDFPage p = (PDFPage) pdf.loadPage(i); try { return Matrix.Inverted(p.getTransform()); } finally { p.destroy(); } }

    /** The page's list of fonts and pictures, written out again: a moved part must not share the list it is itself put in. */
    private static PDFObject twin(PDFDocument pdf, PDFObject res) {
        PDFObject d = pdf.newDictionary(); if (nul(res)) return d;
        for (String k : new String[]{"Font", "XObject", "ExtGState", "ColorSpace", "Pattern", "Shading", "Properties", "ProcSet"}) {
            PDFObject v = res.get(k); if (nul(v)) continue;
            if (!v.isDictionary()) { d.put(k, v); continue; }
            PDFObject c = pdf.newDictionary(); keys(v, (n, o) -> c.put(n, o)); d.put(k, c);
        }
        return d;
    }
    /** The engine for Android cannot list the names in a dictionary, so they are read from its text. */
    static void keys(PDFObject v, java.util.function.BiConsumer<String, PDFObject> each) {
        String t = v.resolve().toString(true, true); java.util.regex.Matcher m = java.util.regex.Pattern.compile("/([^\\s/<>\\[\\]()]+)").matcher(t); Set<String> seen = new HashSet<>();
        while (m.find()) { String n = plain(m.group(1)); if (!seen.add(n)) continue; PDFObject o = v.get(n); if (!nul(o)) each.accept(n, o); }
    }
    private static String plain(String n) {
        if (n.indexOf('#') < 0) return n;
        java.io.ByteArrayOutputStream b = new java.io.ByteArrayOutputStream();
        for (int i = 0; i < n.length(); i++) { if (n.charAt(i) == '#' && i + 2 < n.length()) try { b.write(Integer.parseInt(n.substring(i + 1, i + 3), 16)); i += 2; continue; } catch (NumberFormatException e) { /* a plain # */ } b.write(n.charAt(i)); }
        return new String(b.toByteArray(), java.nio.charset.StandardCharsets.UTF_8);
    }

    /** Drawing steps (y up, w by h) as one thing that many pages can use. */
    static PDFObject form(PDFDocument pdf, String steps, Rect box, PDFObject res) {
        PDFObject d = pdf.newDictionary();
        d.put("Type", pdf.newName("XObject")); d.put("Subtype", pdf.newName("Form")); d.put("BBox", box); if (res != null) d.put("Resources", res);
        return pdf.addStream(steps, d);
    }

    /** Move, copy or remove what is inside a box. to == null: remove. */
    static void take(PDFDocument pdf, int i, DisplayList dl, RectF box, RectF to, int kind, boolean leave) {
        final RectF b = new RectF(box); b.inset(-1.2f, -1.2f);
        List<Line> lines = kind == PICTURE ? new ArrayList<>() : lines(dl);
        Cut in = new Cut(); int words = 0; List<Quad> rest = new ArrayList<>();
        for (Line l : lines) {
            boolean[] t = new boolean[l.chars.size()], u = new boolean[t.length]; int c = 0;
            for (int k = 0; k < t.length; k++) { Char q = l.chars.get(k); t[k] = box.contains(q.cx, q.cy); u[k] = !t[k]; if (t[k]) c++; }
            if (c > 0) strips(l, t, in.text);
            if (c < t.length) strips(l, u, rest);
            words += c;
        }
        final int[] n = {0, 0}; final List<RectF> whole = new ArrayList<>();
        for (Rect q : pictures(dl)) {
            if (q.x0 >= b.left && q.y0 >= b.top && q.x1 <= b.right && q.y1 <= b.bottom) whole.add(f(q));
            else if (q.x0 < box.right && q.x1 > box.left && q.y0 < box.bottom && q.y1 > box.top) n[1]++;
        }
        if (kind != PICTURE && words + whole.size() == 0) {
            final Cookie ck = new Cookie();
            look(dl, new Look() { @Override void thing(Rect q) { if (n[0] == 0 && q.x0 >= b.left && q.y0 >= b.top && q.x1 <= b.right && q.y1 <= b.bottom) { n[0]++; ck.abort(); } } }, new Rect(b.left, b.top, b.right, b.bottom), ck);
        }
        boolean scan = kind != PICTURE && words + n[0] + whole.size() == 0 && n[1] > 0;
        if (kind == PICTURE ? whole.isEmpty() && n[1] == 0 : words + n[0] + whole.size() + n[1] == 0) throw new Nothing();
        PDFObject page = pdf.findPage(i), part = null; Matrix before = new Matrix(), inv = back(pdf, i), out = Matrix.Inverted(inv); float pad = scan || kind == PICTURE ? 0 : 1.5f;
        if (to != null) {
            PDFObject d = pdf.newDictionary(); d.put("Type", pdf.newName("Page")); d.put("Resources", twin(pdf, up(page, "Resources")));
            for (String k : new String[]{"MediaBox", "CropBox", "Rotate"}) { PDFObject v = up(page, k); if (!nul(v)) d.put(k, v); }
            for (String k : new String[]{"Contents", "UserUnit"}) { PDFObject v = page.get(k); if (!nul(v)) d.put(k, v); }
            pdf.insertPage(-1, pdf.addObject(d)); int at = pdf.countPages() - 1;
            Cut o = new Cut(); o.artHow = PDFPage.REDACT_LINE_ART_REMOVE_IF_TOUCHED; o.picHow = PDFPage.REDACT_IMAGE_REMOVE; float far = 20000;
            RectF[] round = {new RectF(-far, -far, far, b.top), new RectF(-far, b.bottom, far, far), new RectF(-far, b.top, b.left, b.bottom), new RectF(b.right, b.top, far, b.bottom)};
            if (kind == PICTURE) { o.art.add(new RectF(-far, -far, far, far)); for (Line l : lines(dl)) { boolean[] t = new boolean[l.chars.size()]; Arrays.fill(t, true); strips(l, t, o.text); } }
            else { o.text = rest; Collections.addAll(o.art, round); }
            if (kind == PICTURE ? !whole.isEmpty() : !scan) Collections.addAll(o.pics, round);           // without this every move would carry the rest of the page along, unseen
            cut(pdf, at, o);
            PDFObject c = pdf.findPage(at); StringBuilder s = new StringBuilder(); PDFObject cs = c.get("Contents");
            Object[] one = kind == PICTURE && whole.isEmpty() ? null : single(cs, c);
            Buffer all = new Buffer(4096);
            if (cs.isArray()) for (int k = 0; k < cs.size(); k++) { all.writeBytes(cs.get(k).readStream()); all.writeBytes(new byte[]{'\n'}); } else all.writeBytes(cs.readStream());
            RectF clip = new RectF(box); clip.inset(-pad, -pad);
            PDFObject x = pdf.newDictionary(); x.put("Type", pdf.newName("XObject")); x.put("Subtype", pdf.newName("Form")); x.put("BBox", r(clip).transform(inv)); x.put("Resources", c.get("Resources"));
            if (one == null) part = pdf.addStream(all, x); else { part = (PDFObject) one[0]; before = (Matrix) one[1]; }
            pdf.deletePage(at);
            if (depth(part, 0) > 16) throw new IllegalStateException("copies of copies");          // the engine falls over far beyond this
        }
        if (!leave) {
            if (scan || kind == PICTURE && whole.isEmpty()) in.pics.add(box);
            else { if (kind != PICTURE) in.art.add(b); for (RectF q : whole) { RectF g = new RectF(q); g.inset(-.02f, -.02f); in.pics.add(g); } }       // a hair outside the box, and the old one would stay behind
            cut(pdf, i, in);
            page = pdf.findPage(i);
        }
        if (to != null) {
            float kx = to.width() / Math.max(.1f, box.width()), ky = to.height() / Math.max(.1f, box.height());
            Matrix go = new Matrix(kx, 0, 0, ky, to.left - box.left * kx, to.top - box.top * ky);
            append(pdf, page, cm(new Matrix(before, new Matrix(new Matrix(out, go), inv))) + "/" + give(pdf, page, "XObject", part) + " Do\n");
        }
    }

    /** Everything inside the box goes, also half a line of a drawing: the place is left white. */
    static void erase(PDFDocument pdf, int i, DisplayList dl, RectF box) {
        PDFObject page = pdf.findPage(i);
        try { take(pdf, i, dl, box, null, AREA, false); } catch (Nothing e) { /* white all the same */ }
        append(pdf, page = pdf.findPage(i), cm(back(pdf, i)) + "1 1 1 rg " + n(box.left) + " " + n(box.top) + " " + n(box.width()) + " " + n(box.height()) + " re f\n");
    }

    // ---- changing a line of writing ------------------------------------------------------
    /** The letters a font really used on this page, so new words can be written with the very same shapes. */
    private static Map<Integer, Integer> used(DisplayList dl, Line first, final Font want, String text) {
        final Map<Integer, Integer> m = new HashMap<>(); final String name = want.getName(); final Set<Integer> need = new HashSet<>();
        for (int c : text.codePoints().toArray()) if (c > 32) need.add(c);
        List<Line> l = lines(dl); l.add(0, first); long end = System.nanoTime() + 1_500_000_000L;
        for (Line k : l) {                                                 // line by line: going through a whole heavy drawing this way takes minutes
            boolean has = false, news = false; for (Char c : k.chars) { if (need.contains(c.c) && !m.containsKey(c.c)) news = true; if (!has && (c.font.equals(want) || name.equals(c.font.getName()))) has = true; }
            if (!has || !news) continue;
            look(dl, new Look() {
                @Override void words(Text t, Matrix q) { t.walk((font, trm, gid, uni, vert) -> { if (uni > 0 && gid > 0 && (font.equals(want) || name.equals(font.getName()))) m.put(uni, gid); }); }
            }, new Rect(k.box.left, k.box.top, k.box.right, k.box.bottom), null);
            if (m.keySet().containsAll(need) || System.nanoTime() > end) break;
        }
        return m;
    }
    /** Glyph numbers for these words, or null if the font lacks one of them. A space may be missing: it is only a gap. */
    private static int[] glyphs(Font f, Map<Integer, Integer> used, String s) {
        boolean trust = true;
        for (Map.Entry<Integer, Integer> e : used.entrySet()) if (e.getKey() > 32 && f.encodeCharacter(e.getKey()) != e.getValue()) { trust = false; break; }
        int[] cs = s.codePoints().toArray(), g = new int[cs.length];
        for (int i = 0; i < cs.length; i++) {
            Integer k = used.get(cs[i]); g[i] = k != null ? k : trust ? f.encodeCharacter(cs[i]) : 0;
            if (g[i] <= 0 && cs[i] != ' ') return null;
        }
        return g;
    }
    /** Whether a font still shows the right letters after it is put into a file: some kinds do not survive that. */
    private static boolean holds(Font f, int[] g, String s) {
        PDFDocument t = new PDFDocument(); PDFObject fonts = t.newDictionary(), res = t.newDictionary();
        try {
            fonts.put("F", t.addFont(f)); res.put("Font", fonts);
            t.insertPage(-1, t.addPage(new Rect(0, 0, 9000, 200), 0, res, "BT /F 20 Tf 10 90 Td " + show(f, g, s) + " ET"));
            final List<Integer> got = new ArrayList<>(); Page p = t.loadPage(0); DisplayList dl = p.toDisplayList(false);
            look(dl, new Look() { @Override void words(Text x, Matrix m) { x.walk((font, trm, gid, uni, vert) -> { if (gid > 0) got.add(gid); }); } }, null, null);
            dl.destroy(); p.destroy();
            int k = 0; for (int q : g) if (q > 0) { if (k >= got.size() || got.get(k++) != q) return false; }
            return k == got.size();
        } catch (RuntimeException e) { return false; } finally { t.destroy(); }
    }
    private static String show(Font f, int[] g, String s) {
        StringBuilder b = new StringBuilder("[<"); for (int q : g) b.append(q > 0 ? String.format("%04X", q) : "> -278 <"); return b.append(">] TJ").toString().replace("<>", "");
    }
    /** The font as part of the file, with a table that says which letter each shape is: searching and copying need it, and small embedded fonts have none. */
    private static PDFObject put(PDFDocument pdf, Font f, int[] g, String s) {
        PDFObject o = pdf.addFont(f); int[] cs = s.codePoints().toArray(); Map<Integer, Integer> m = new TreeMap<>();
        for (int i = 0; i < g.length; i++) if (g[i] > 0) m.put(g[i], cs[i]);
        StringBuilder b = new StringBuilder("/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapName /W def /CMapType 2 def\n1 begincodespacerange <0000> <FFFF> endcodespacerange\n");
        List<Map.Entry<Integer, Integer>> l = new ArrayList<>(m.entrySet());
        for (int i = 0; i < l.size(); i += 90) {
            List<Map.Entry<Integer, Integer>> q = l.subList(i, Math.min(l.size(), i + 90)); b.append(q.size()).append(" beginbfchar\n");
            for (Map.Entry<Integer, Integer> e : q) { b.append(String.format("<%04X> <", e.getKey())); for (char c : Character.toChars(e.getValue())) b.append(String.format("%04X", (int) c)); b.append(">\n"); }
            b.append("endbfchar\n");
        }
        o.put("ToUnicode", pdf.addStream(b.append("endcmap end end\n").toString()));
        return o;
    }
    private static float wide(Font f, int[] g) { float w = 0; for (int q : g) w += q > 0 ? f.advanceGlyph(q) : .278f; return w; }

    static void retype(PDFDocument pdf, int i, DisplayList dl, Line l, String text, float size, int argb) {
        Char o = null; for (Char c : l.chars) if (c.c > 32) { o = c; break; }
        if (o == null) throw new Nothing();
        Char z = l.chars.get(0); String was = l.text(); boolean rtl = Ink.arabic(was);
        float u0 = Float.MAX_VALUE, u1 = -u0;
        for (Char c : l.chars) if (c.c > 32) { float a = l.along(c.box.left, c.box.top), b = l.along(c.box.right, c.box.bottom); if (Math.abs(l.dx) < .999f && Math.abs(l.dy) < .999f) { a = l.along(c.ox, c.oy); b = a + c.size * .5f; } u0 = Math.min(u0, Math.min(a, b)); u1 = Math.max(u1, Math.max(a, b)); }
        Map<Integer, Integer> used = text.trim().isEmpty() || Ink.arabic(text) ? null : used(dl, l, o.font, text);
        Cut c = new Cut(); boolean[] t = new boolean[l.chars.size()]; Arrays.fill(t, true); strips(l, t, c.text); cut(pdf, i, c);
        if (text.trim().isEmpty()) return;
        PDFObject page = pdf.findPage(i); String at = cm(back(pdf, i));
        float ux = l.dy, uy = -l.dx; int rgb = argb;
        String col = Ink.rgb(rgb) + " rg\n";
        if (used != null) {
            Font f = o.font; int[] g = glyphs(f, used, text);
            if (g != null && !holds(f, g, text)) g = null;
            if (g == null) {
                String[] k = f.isMono() ? new String[]{"Courier", "Courier-Bold", "Courier-Oblique", "Courier-BoldOblique"} : f.isSerif() ? new String[]{"Times-Roman", "Times-Bold", "Times-Italic", "Times-BoldItalic"} : new String[]{"Helvetica", "Helvetica-Bold", "Helvetica-Oblique", "Helvetica-BoldOblique"};
                String nm = f.getName().toLowerCase(Locale.ROOT); boolean bold = f.isBold() || nm.contains("bold"), it = f.isItalic() || nm.contains("italic") || nm.contains("oblique");
                f = new Font(k[(bold ? 1 : 0) + (it ? 2 : 0)]); g = glyphs(f, new HashMap<>(), text);
                if (g != null && !holds(f, g, text)) g = null;
            }
            if (g != null) {
                float left = rtl ? u1 - wide(f, g) * size : 0; float x = (rtl ? z.ox + l.dx * left : o.ox), y = rtl ? z.oy + l.dy * left : o.oy;
                append(pdf, page, at + col + "BT /" + give(pdf, page, "Font", put(pdf, f, g, text)) + " " + n(size) + " Tf " + n(l.dx) + " " + n(l.dy) + " " + n(ux) + " " + n(uy) + " " + n(x) + " " + n(y) + " Tm " + show(f, g, text) + " ET\n");
                return;
            }
        }
        Ink k = Ink.text(text, size, rgb, o.font.isSerif(), o.font.isBold());
        float left = rtl || Ink.arabic(text) && l.chars.size() > 1 ? u1 - k.w : u0, down = k.h - 1.05f * size;       // Ink puts the baseline 1.05 of the size under its top
        append(pdf, page, at + cm(new Matrix(l.dx, l.dy, ux, uy, z.ox + l.dx * left - ux * down, z.oy + l.dy * left - uy * down)) + new String(k.steps, java.nio.charset.StandardCharsets.US_ASCII));
    }

    // ---- the same words on many pages ------------------------------------------------------
    /** {n} is the page's number and {total} how many there are. where: 0 middle, slanted and faint; 1 bottom; 2 bottom right; 3 top. */
    static void stamp(PDFDocument pdf, String text, float size, int argb, int where) {
        int all = pdf.countPages(); Map<String, Object[]> made = new HashMap<>(); PDFObject faint = null;
        for (int i = 0; i < all; i++) {
            String s = text.replace("{n}", "" + (i + 1)).replace("{total}", "" + all); Object[] m = made.get(s);
            if (m == null) { Ink k = Ink.text(s, size, argb); made.put(s, m = new Object[]{k, form(pdf, new String(k.steps, java.nio.charset.StandardCharsets.US_ASCII), new Rect(0, 0, k.w, k.h), null)}); }
            Ink k = (Ink) m[0]; Page p = pdf.loadPage(i); Rect b = p.getBounds(); p.destroy();
            PDFObject page = pdf.findPage(i); float W = b.x1 - b.x0, H = b.y1 - b.y0; Matrix go; String gs = "";
            if (where == 0) {
                double a = Math.atan2(H, W); float f = (float) (Math.hypot(W, H) * .7 / k.w), c = (float) Math.cos(a) * f, q = (float) Math.sin(a) * f;       // along the page's own diagonal
                go = new Matrix(c, -q, -q, -c, b.x0 + W / 2 - (c * k.w - q * k.h) / 2, b.y0 + H / 2 + (q * k.w + c * k.h) / 2);
                if (faint == null) { faint = pdf.newDictionary(); faint.put("Type", pdf.newName("ExtGState")); faint.put("ca", .22f); faint.put("CA", .22f); faint = pdf.addObject(faint); }
                gs = "/" + give(pdf, page, "ExtGState", faint) + " gs\n";
            } else {
                float f = Math.min(1, W * .9f / k.w) * Math.max(1, Math.min(W, H) / 595), w = k.w * f, h = k.h * f, e = 18 * Math.max(1, Math.min(W, H) / 595);       // the same look on a letter and on an A1 sheet
                go = new Matrix(f, 0, 0, -f, where == 2 ? b.x1 - e - w : b.x0 + (W - w) / 2, where == 3 ? b.y0 + e + h : b.y1 - e);
            }
            append(pdf, page, cm(back(pdf, i)) + cm(go) + gs + "/" + give(pdf, page, "XObject", (PDFObject) m[1]) + " Do\n");
        }
    }

    // ---- pages ----------------------------------------------------------------------------
    /** Pages in a new order; to[i] is the page that comes i-th. */
    static void order(PDFDocument pdf, int[] to) {
        List<Integer> now = new ArrayList<>(); for (int i = 0; i < to.length; i++) now.add(i);
        for (int i = 0; i < to.length; i++) {
            int j = now.indexOf(to[i]); if (j == i) continue;
            PDFObject p = whole(pdf, j); pdf.deletePage(j); pdf.insertPage(i, p); now.add(i, now.remove(j));
        }
    }
    /** A page with everything it inherits written on itself, so it can stand anywhere. */
    /** Lines of the contents list that lead to these pages lead nowhere from now on, instead of to the first page. */
    static void unlist(PDFDocument pdf, java.util.Collection<Integer> gone) {
        PDFObject first = pdf.getTrailer().get("Root").get("Outlines").get("First"); if (!first.isDictionary()) return;
        java.util.Set<Integer> dead = new java.util.HashSet<>(); for (int i : gone) dead.add(pdf.findPage(i).asIndirect());
        java.util.Set<Integer> seen = new java.util.HashSet<>(); java.util.ArrayDeque<PDFObject> q = new java.util.ArrayDeque<>(); q.add(first);
        while (!q.isEmpty() && seen.size() < 5000) {
            PDFObject o = q.poll(); if (!o.isDictionary() || o.isIndirect() && !seen.add(o.asIndirect())) continue;
            PDFObject to = o.get("Dest"); boolean act = !to.isArray(); if (act) to = o.get("A").get("D");
            if (to.isArray() && to.size() > 0 && to.get(0).isIndirect() && dead.contains(to.get(0).asIndirect())) o.delete(act ? "A" : "Dest");
            q.add(o.get("First")); q.add(o.get("Next"));
        }
    }
    private static PDFObject whole(PDFDocument pdf, int i) {
        PDFObject p = pdf.findPage(i);
        for (String k : new String[]{"MediaBox", "CropBox", "Rotate", "Resources"}) if (nul(p.get(k))) { PDFObject v = up(p, k); if (!nul(v)) p.put(k, v); }
        return p;
    }
    static void copyPages(PDFDocument from, int[] which, PDFDocument to, int at) {
        PDFGraftMap m = to.newPDFGraftMap(); int end = to.countPages();
        for (int k = 0; k < which.length; k++) m.graftPage(at < 0 || at + k >= end + k ? -1 : at + k, from, which[k]);
        m.destroy();
    }
    static void blank(PDFDocument pdf, int at, float w, float h) { pdf.insertPage(at >= pdf.countPages() ? -1 : at, pdf.addPage(new Rect(0, 0, w, h), 0, pdf.newDictionary(), "")); }
    /** A photo as a page of its own, no bigger than A4. */
    static void photo(PDFDocument pdf, int at, byte[] data) {
        Image im = new Image(data); float w = im.getWidth(), h = im.getHeight(), k = Math.min(w > h ? 842 / w : 595 / w, w > h ? 595 / h : 842 / h);
        PDFObject res = pdf.newDictionary(), x = pdf.newDictionary(); x.put("I", pdf.addImage(im)); res.put("XObject", x);
        pdf.insertPage(at >= pdf.countPages() ? -1 : at, pdf.addPage(new Rect(0, 0, w * k, h * k), 0, res, "q " + n(w * k) + " 0 0 " + n(h * k) + " 0 0 cm /I Do Q\n"));
        im.destroy();
    }
}
