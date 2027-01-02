package com.waraqa.pdf;

import android.graphics.Bitmap;
import android.graphics.RectF;
import android.os.Handler;
import android.os.HandlerThread;
import android.os.Looper;
import com.artifex.mupdf.fitz.*;
import com.artifex.mupdf.fitz.android.AndroidDrawDevice;
import java.io.*;
import java.util.*;

/** One open file. Everything that touches the document runs on one thread; pages are drawn elsewhere from finished lists. */
final class Book {
    /** A finished list of drawing steps, shared by several threads. */
    static final class Ref {
        final DisplayList dl;
        private int n = 1;
        Ref(DisplayList d) { dl = d; }
        synchronized Ref hold() { if (n == 0) return null; n++; return this; }
        synchronized void drop() { if (--n == 0) dl.destroy(); }
    }

    static final class Sheet {
        float x0, y0, w, h;
        int rot;
        Ref body, marks;            // main thread only
        int ver;                    // goes up with every change
        Letters text;               // main thread only
        boolean asked, askedText, bad;
        long used;
        Bitmap thumb; int thumbVer = -1; boolean askedThumb;
    }

    static final class Hit { int page, index, type; RectF box; String text; boolean mine; }

    interface Got<T> { void got(T t); }
    interface Job<T> { T run() throws Exception; }
    interface Edit { void run(PDFPage p) throws Exception; }

    final Handler ui = new Handler(Looper.getMainLooper());
    private final HandlerThread thread = new HandlerThread("book", android.os.Process.THREAD_PRIORITY_DISPLAY);
    private final Handler h;
    private final LinkedHashMap<Integer, Page> pages = new LinkedHashMap<>(8, .75f, true);
    private Document doc;
    private PDFDocument pdf;
    Sheet[] sheets = {};
    boolean dirty, canUndo, canRedo, closed, editable, deep;      // deep: more than comments was changed, so a saved file is tidied
    Got<Boolean> changed = b -> {};                 // number, size or order of pages changed; true: other pages than before
    Got<Integer> redraw = p -> {};                  // one page has new marks
    Got<Throwable> failed = e -> {};

    Book() { thread.start(); h = new Handler(thread.getLooper()); }

    <T> void work(Job<T> j, Got<T> done) { work(j, done, e -> failed.got(e)); }
    <T> void work(Job<T> j, Got<T> done, Got<Throwable> bad) {
        h.post(() -> {
            try { T t = j.run(); ui.post(() -> { if (!closed && done != null) done.got(t); }); }
            catch (Throwable e) { ui.post(() -> { if (!closed) bad.got(e); }); }
        });
    }

    private String pass;
    /** done gets false when the file wants a password. */
    void open(File f, String pass, Got<Boolean> done, Got<Throwable> bad) {
        work(() -> {
            if (doc == null) doc = Document.openDocument(f.getPath());
            if (doc.needsPassword() && (pass == null || !doc.authenticatePassword(pass))) return null;
            this.pass = pass; base = f; pdf = doc.isPDF() ? doc.asPDF() : null;
            if (pdf != null) pdf.enableJournal();
            Sheet[] s = new Sheet[doc.countPages()];
            if (s.length == 0) throw new IOException("no pages");
            int first = Math.min(s.length, 40);
            for (int i = 0; i < s.length; i++) s[i] = i < first ? measure(i, new Sheet()) : copy(s[first - 1]);
            return s;
        }, s -> {
            if (s == null) { done.got(false); return; }
            sheets = s; editable = pdf != null;
            done.got(true);
            if (s.length > 40) measureRest(40);
        }, bad);
    }

    private static Sheet copy(Sheet a) { Sheet b = new Sheet(); b.x0 = a.x0; b.y0 = a.y0; b.w = a.w; b.h = a.h; b.rot = a.rot; return b; }

    private Sheet measure(int i, Sheet s) {
        Page p = doc.loadPage(i);
        Rect r = p.getBounds();
        s.x0 = r.x0; s.y0 = r.y0; s.w = Math.max(1, r.x1 - r.x0); s.h = Math.max(1, r.y1 - r.y0);
        if (p instanceof PDFPage) { PDFObject o = Edits.up(((PDFPage) p).getObject(), "Rotate"); s.rot = o != null && o.isNumber() ? ((o.asInteger() % 360) + 360) % 360 : 0; }
        p.destroy();
        return s;
    }

    private void measureRest(int from) {
        final Sheet[] all = sheets;
        work(() -> {
            List<Sheet> l = new ArrayList<>();
            for (int i = from; i < Math.min(all.length, from + 60); i++) l.add(measure(i, new Sheet()));
            return l;
        }, l -> {
            if (sheets != all) return;
            boolean diff = false;
            for (int k = 0; k < l.size(); k++) {
                Sheet a = all[from + k], b = l.get(k);
                if (a.w != b.w || a.h != b.h || a.x0 != b.x0 || a.y0 != b.y0 || a.rot != b.rot) {
                    a.x0 = b.x0; a.y0 = b.y0; a.w = b.w; a.h = b.h; a.rot = b.rot; diff = true;
                }
            }
            if (diff) changed.got(false);
            if (from + 60 < all.length) measureRest(from + 60);
        });
    }

    private Page page(int i) {
        Page p = pages.get(i);
        if (p == null) {
            pages.put(i, p = doc.loadPage(i));
            if (pages.size() > 6) { Iterator<Page> it = pages.values().iterator(); it.next().destroy(); it.remove(); }
        }
        return p;
    }

    private DisplayList marks(Page p) {
        DisplayList dl = new DisplayList(p.getBounds());
        DisplayListDevice d = new DisplayListDevice(dl);
        Cookie ck = new Cookie();
        p.runPageAnnots(d, Matrix.Identity(), ck);
        p.runPageWidgets(d, Matrix.Identity(), ck);
        d.close(); d.destroy(); ck.destroy();
        return dl;
    }

    /** Read a page's drawing steps (the slow part of a CAD sheet, done once). */
    void need(int i, Runnable done) {
        final Sheet s = sheets[i];
        if (s.asked || s.body != null || s.bad) return;
        s.asked = true;
        work(() -> { Page p = page(i); return new DisplayList[]{p.toDisplayList(false), marks(p)}; }, d -> {
            s.asked = false;
            s.body = new Ref(d[0]); s.marks = new Ref(d[1]);
            s.used = System.nanoTime();
            trim(i);
            done.run();
        }, e -> { s.asked = false; s.bad = true; done.run(); });
    }

    private void trim(int near) {
        int n = 0;
        for (Sheet s : sheets) if (s.body != null) n++;
        while (n > 7) {
            int far = -1;
            for (int k = 0; k < sheets.length; k++) if (sheets[k].body != null && (far < 0 || Math.abs(k - near) > Math.abs(far - near))) far = k;
            if (Math.abs(far - near) < 3) break;
            free(sheets[far]); n--;
        }
    }

    private static void free(Sheet s) {
        if (s.body != null) s.body.drop();
        if (s.marks != null) s.marks.drop();
        s.body = s.marks = null; s.text = null; s.askedText = false;
    }

    void needText(int i, Runnable done) {
        final Sheet s = sheets[i];
        if (s.askedText || s.text != null || s.body == null) return;
        final Ref r = s.body.hold();
        if (r == null) return;
        s.askedText = true;
        work(() -> { StructuredText t = null; try { t = r.dl.toStructuredText("preserve-whitespace"); return new Letters(t); } finally { if (t != null) t.destroy(); r.drop(); } },
             t -> { if (s.body != null) { s.text = t; done.run(); } }, e -> {});
    }

    /** Draw part of a page; any thread. null if stopped. */
    static Bitmap draw(Ref body, Ref marks, float x0, float y0, float scale, int x, int y, int w, int hh, Cookie ck) {
        Bitmap b = Bitmap.createBitmap(w, hh, Bitmap.Config.ARGB_8888);
        AndroidDrawDevice d = new AndroidDrawDevice(b, 0, 0);
        try {
            Matrix m = new Matrix(scale, 0, 0, scale, (float) (-(double) x0 * scale - x), (float) (-(double) y0 * scale - y));      // far from zero the engine is slow and loses lines
            Rect clip = new Rect(0, 0, w, hh);
            body.dl.run(d, m, clip, ck);
            if (marks != null) marks.dl.run(d, m, clip, ck);
            d.close();
        } finally { d.destroy(); }
        b.setHasAlpha(false);
        return b;
    }

    // ---- changes ----------------------------------------------------------
    /** One change as it was made, so it can be made again. The engine's own undo stops working for everything done before a save,
     *  without a word; there the file is opened anew and the changes that stay are made once more. */
    private static final class Step { final String name; final Job<Void> job; Step(String n, Job<Void> j) { name = n; job = j; } }
    private final List<Step> log = new ArrayList<>();
    private int at, firm;                           // changes in the document now, and how many of them the engine cannot take back
    private boolean again;                          // the engine can redo
    private File base;                              // the file the changes start from; stays until this is closed

    File base() { return base; }
    PDFDocument now() { return pdf; }                // the document changes: ask for it inside the change, never before
    private void make(Step s) throws Exception {
        forget();
        pdf.beginOperation(s.name);
        try { s.job.run(); pdf.endOperation(); } catch (Throwable t) { pdf.abandonOperation(); forget(); throw t; }
    }
    private void change(String name, Job<Void> j) throws Exception {
        Step s = new Step(name, j); make(s);
        while (log.size() > at) log.remove(log.size() - 1);
        log.add(s); at++; again = false;
    }
    private void step(boolean back) throws Exception {
        forget();
        if (back && at > firm && pdf.canUndo()) { pdf.undo(); at--; again = true; return; }
        if (!back) { if (again && pdf.canRedo()) { pdf.redo(); at++; again = pdf.canRedo(); } else { make(log.get(at)); at++; } return; }
        Document was = doc; PDFDocument p = pdf; int to = at - 1;
        Document d = Document.openDocument(base.getPath()); if (d.needsPassword()) d.authenticatePassword(pass);
        doc = d; pdf = d.asPDF();
        try { pdf.enableJournal(); for (int i = 0; i < to; i++) make(log.get(i)); }
        catch (Throwable t) { forget(); doc = was; pdf = p; d.destroy(); throw t; }
        forget(); was.destroy(); at = to; firm = 0; again = false;
    }

    void edit(int i, Edit e, Runnable done) {
        if (pdf == null) return;
        dirty = true;
        work(() -> {
            change("p" + i, () -> { PDFPage p = (PDFPage) page(i); e.run(p); p.update(); return null; });
            return new Object[]{marks(page(i)), at > 0, at < log.size()};
        }, r -> { newMarks(i, r); if (done != null) done.run(); });
    }

    /** The eraser. done: whether there was anything to rub out; if not, nothing changed and there is no step to undo. */
    void rub(int i, List<android.graphics.PointF> way, float radius, Got<Boolean> done) {
        if (pdf == null) return;
        work(() -> {
            if (!Rub.go(pdf, (PDFPage) page(i), way, radius, true)) return null;
            change("p" + i, () -> { PDFPage p = (PDFPage) page(i); Rub.go(pdf, p, way, radius, false); p.update(); return null; });
            return new Object[]{marks(page(i)), at > 0, at < log.size()};
        }, r -> { if (r != null) { dirty = true; newMarks(i, r); } done.got(r != null); });
    }

    private void newMarks(int i, Object[] r) {
        canUndo = (Boolean) r[1]; canRedo = (Boolean) r[2];
        DisplayList d = (DisplayList) r[0];
        if (i < sheets.length && d != null) {
            Sheet s = sheets[i];
            s.ver++;
            if (s.body != null) { s.marks.drop(); s.marks = new Ref(d); } else d.destroy();
            redraw.got(i);
        }
    }

    interface Deep { void run(DisplayList body) throws Exception; }
    /** Changes what the page itself holds. */
    void content(int i, Deep e, Runnable done, Got<Throwable> bad) {
        if (pdf == null) return;
        final Sheet s = sheets[i];
        work(() -> {
            change("c" + i, () -> { DisplayList dl = page(i).toDisplayList(false); try { forget(); e.run(dl); } finally { dl.destroy(); } return null; });
            return redone(i);
        }, r -> { dirty = deep = true; if (i < sheets.length && s == sheets[i]) landed(i, r); if (done != null) done.run(); }, bad);
    }
    private void forget() { for (Page p : pages.values()) p.destroy(); pages.clear(); }
    private Object[] redone(int i) { Page p = page(i); return new Object[]{marks(p), at > 0, at < log.size(), i, p.toDisplayList(false)}; }
    /** A page whose own drawing is new. */
    private void landed(int i, Object[] r) {
        Sheet s = sheets[i];
        if (s.body != null) { s.body.drop(); s.body = new Ref((DisplayList) r[4]); s.text = null; s.askedText = false; } else ((DisplayList) r[4]).destroy();
        newMarks(i, r);
    }
    void parts(int i, Got<List<Edits.Part>> done) { work(() -> { DisplayList dl = page(i).toDisplayList(false); try { return Edits.parts(dl, Edits.lines(dl)); } finally { dl.destroy(); } }, done); }
    void lines(int i, Got<List<Edits.Line>> done) { work(() -> { DisplayList dl = page(i).toDisplayList(false); try { return Edits.lines(dl); } finally { dl.destroy(); } }, done); }

    void undo(boolean back) {
        if (pdf == null) return;
        dirty = true;
        work(() -> {
            if (back ? at == 0 : at >= log.size()) return null;
            String name = log.get(back ? at - 1 : at).name;
            step(back);
            forget();
            if (name.startsWith("c")) return redone(Integer.parseInt(name.substring(1)));
            if (name.startsWith("p") && !name.equals("pages")) { int i = Integer.parseInt(name.substring(1)); return new Object[]{marks(page(i)), at > 0, at < log.size(), i}; }
            return new Object[]{null, at > 0, at < log.size(), -1, all()};
        }, r -> {
            if (r == null) return;
            int i = (Integer) r[3];
            if (r.length == 5 && i >= 0) landed(i, r); else if (i >= 0) newMarks(i, r); else { canUndo = (Boolean) r[1]; canRedo = (Boolean) r[2]; reset((Sheet[]) r[4]); }
        });
    }

    private Sheet[] all() { Sheet[] s = new Sheet[doc.countPages()]; for (int i = 0; i < s.length; i++) s[i] = measure(i, new Sheet()); return s; }
    private void reset(Sheet[] s) { Set<Sheet> keep = new HashSet<>(Arrays.asList(s)); for (Sheet o : sheets) if (!keep.contains(o)) free(o); sheets = s; changed.got(true); }

    /** Change whole pages. from[i]: which old page is now the i-th, or -1 for one that has to be looked at anew; null: all of them. */
    void pages(Job<Void> j, int[] from, Runnable done, Got<Throwable> bad) {
        if (pdf == null) return;
        final Sheet[] was = sheets;
        work(() -> {
            change("pages", j);
            Sheet[] s = from == null ? all() : new Sheet[from.length];
            if (s.length != doc.countPages()) throw new IllegalStateException("pages " + s.length + " " + doc.countPages());
            for (int i = 0; from != null && i < s.length; i++) s[i] = from[i] < 0 ? measure(i, new Sheet()) : was[from[i]];
            return new Object[]{at > 0, at < log.size(), s};
        }, r -> { dirty = deep = true; canUndo = (Boolean) r[0]; canRedo = (Boolean) r[1]; reset((Sheet[]) r[2]); if (done != null) done.run(); }, bad == null ? e -> failed.got(e) : bad);
    }
    void rotate(Collection<Integer> l) {
        int[] from = same(); for (int i : l) from[i] = -1;
        pages(() -> { for (int i : l) { PDFObject o = pdf.findPage(i), r = Edits.up(o, "Rotate"); o.put("Rotate", ((r != null && r.isNumber() ? r.asInteger() : 0) + 90) % 360); } return null; }, from, null, null);
    }
    void rotate(int i) { rotate(Collections.singleton(i)); }
    private int[] same() { int[] f = new int[sheets.length]; for (int i = 0; i < f.length; i++) f[i] = i; return f; }
    private static int[] ints(List<Integer> l) { int[] a = new int[l.size()]; for (int i = 0; i < a.length; i++) a[i] = l.get(i); return a; }
    void delete(Collection<Integer> l) {
        final TreeSet<Integer> d = new TreeSet<>(l); List<Integer> left = new ArrayList<>(); for (int i = 0; i < sheets.length; i++) if (!d.contains(i)) left.add(i);
        if (left.isEmpty()) return;
        pages(() -> { Edits.unlist(pdf, d); for (int i : d.descendingSet()) pdf.deletePage(i); return null; }, ints(left), null, null);
    }
    void delete(int i) { delete(Collections.singleton(i)); }
    void order(int[] to, Runnable done) { pages(() -> { Edits.order(pdf, to); return null; }, to, done, null); }
    private int[] with(int at, int n) { int[] f = new int[sheets.length + n]; for (int i = 0; i < f.length; i++) f[i] = i < at ? i : i < at + n ? -1 : i - n; return f; }
    void blank(int at, Runnable done) { Sheet s = sheets[Math.max(0, at - 1)]; pages(() -> { Edits.blank(pdf, at, s.w, s.h); return null; }, with(at, 1), done, null); }
    void twice(int i, Runnable done) {
        pages(() -> { PDFDocument t = new PDFDocument(); try { Edits.copyPages(pdf, new int[]{i}, t, -1); Edits.copyPages(t, new int[]{0}, pdf, i + 1); } finally { t.destroy(); } return null; }, with(i + 1, 1), done, null);
    }
    /** Pages of other files and photos, all in one step. Each is a PDF or a picture; names what could not be read by throwing. */
    void insert(List<File> files, int at, Got<Integer> done, Got<Throwable> bad) {
        final int was = sheets.length; final int[] n = {0};
        pages(() -> {
            n[0] = 0;
            for (File f : files) {
                if (!f.getName().endsWith(".pdf")) { Edits.photo(pdf, at + n[0]++, java.nio.file.Files.readAllBytes(f.toPath())); continue; }
                Document d = Document.openDocument(f.getPath());
                try {
                    if (d.needsPassword()) throw new SecurityException("password");
                    int c = d.countPages(); int[] w = new int[c]; for (int i = 0; i < c; i++) w[i] = i;
                    Edits.copyPages((PDFDocument) d, w, pdf, at + n[0]); n[0] += c;
                } finally { d.destroy(); }
            }
            return null;
        }, null, () -> done.got(n[0]), bad);
    }
    /** Some pages as a file of their own. */
    void extract(List<Integer> l, File to, Got<File> done, Got<Throwable> bad) {
        work(() -> { PDFDocument t = new PDFDocument(); try { Edits.copyPages(pdf, ints(l), t, -1); t.save(to.getPath(), "garbage=compact,compress"); } finally { t.destroy(); } return to; }, done, bad);
    }
    void stamp(String text, float size, int argb, int where, Runnable done) { pages(() -> { Edits.stamp(pdf, text, size, argb, where); return null; }, null, done, null); }
    void flatten(Runnable done) { pages(() -> { pdf.bake(true, true); return null; }, null, done, null); }
    void crop(int i, RectF b, boolean every, Runnable done) {
        final Sheet s = sheets[i]; final float l = (b.left - s.x0) / s.w, t = (b.top - s.y0) / s.h, r = (b.right - s.x0) / s.w, m = (b.bottom - s.y0) / s.h;
        int[] from = same(); if (!every) from[i] = -1;
        pages(() -> {
            for (int k = every ? 0 : i; k < (every ? doc.countPages() : i + 1); k++) {
                PDFPage p = (PDFPage) doc.loadPage(k); Rect q = p.getBounds(); float w = q.x1 - q.x0, h = q.y1 - q.y0;
                Rect raw = new Rect(q.x0 + l * w, q.y0 + t * h, q.x0 + r * w, q.y0 + m * h).transform(Matrix.Inverted(p.getTransform())); p.destroy();
                pdf.findPage(k).put("CropBox", raw);
            }
            return null;
        }, every ? null : from, done, null);
    }

    // ---- small pictures of the pages ----------------------------------------------------------
    void thumb(int i, int wide, Runnable done) {
        final Sheet s = sheets[i]; final int ver = s.ver;
        if (s.askedThumb || s.thumb != null && s.thumbVer == ver) return;
        s.askedThumb = true;
        final Ref b = s.body == null ? null : s.body.hold(), m = b == null ? null : s.marks.hold();
        work(() -> {
            Ref body = b, mk = m;
            if (body == null) { int at = Arrays.asList(sheets).indexOf(s); if (at < 0 || at >= doc.countPages()) return null; Page p = page(at); body = new Ref(p.toDisplayList(false)); mk = new Ref(marks(p)); }
            try { float z = Math.min(wide / s.w, wide * 1.5f / s.h); return draw(body, mk, s.x0, s.y0, z, 0, 0, Math.max(1, Math.round(s.w * z)), Math.max(1, Math.round(s.h * z)), null); } finally { body.drop(); mk.drop(); }
        }, t -> { s.askedThumb = false; s.thumb = t; s.thumbVer = ver; done.run(); }, e -> { s.askedThumb = false; s.thumbVer = ver; done.run(); });
    }

    // ---- boxes to fill in ----------------------------------------------------------------------
    static final class Field { int page, index, kind; String text; String[] options; boolean many; }          // kind: 1 write, 2 tick, 3 choose
    private PDFWidget[] widgets(int i) { PDFWidget[] w = ((PDFPage) page(i)).getWidgets(); return w == null ? new PDFWidget[0] : w; }
    void field(int i, float x, float y, Got<Field> done) {
        if (pdf == null) { done.got(null); return; }
        work(() -> {
            PDFWidget[] all = widgets(i);
            for (int k = 0; k < all.length; k++) {
                if (all[k].isReadOnly() || !all[k].getBounds().contains(x, y)) continue;
                Field f = new Field(); f.page = i; f.index = k; f.kind = all[k].isText() ? 1 : all[k].isCheckbox() || all[k].isRadioButton() ? 2 : all[k].isChoice() ? 3 : 0;
                if (f.kind == 0) return null;
                f.text = all[k].getValue(); f.many = f.kind == 1 && all[k].isMultiline(); if (f.kind == 3) f.options = all[k].getOptions();
                return f;
            }
            return null;
        }, done);
    }
    void fill(Field f, String v) { edit(f.page, p -> { PDFWidget w = widgets(f.page)[f.index]; if (f.kind == 1) w.setTextValue(v); else if (f.kind == 2) w.toggle(); else w.setChoiceValue(v); w.update(); }, null); }

    // ---- lists -----------------------------------------------------------------------------------
    static final class Item { int page, deep; String text; RectF box; }
    void contents(Got<List<Item>> done) { work(() -> { List<Item> l = new ArrayList<>(); tree(doc.loadOutline(), 0, l); return l; }, done); }
    private void tree(Outline[] o, int deep, List<Item> l) {
        for (int i = 0; o != null && i < o.length && l.size() < 600; i++) {
            Item t = new Item(); t.text = o[i].title == null ? "" : o[i].title; t.deep = deep; t.page = -1;
            try { t.page = doc.pageNumberFromLocation(doc.resolveLink(o[i])); } catch (RuntimeException e) { /* leads nowhere */ }
            l.add(t); tree(o[i].down, deep + 1, l);
        }
    }
    void comments(Got<List<Item>> done) {
        work(() -> {
            List<Item> l = new ArrayList<>();
            for (int i = 0; pdf != null && i < doc.countPages() && l.size() < 300; i++) {
                if (Edits.nul(pdf.findPage(i).get("Annots"))) continue;
                PDFAnnotation[] a = ((PDFPage) page(i)).getAnnotations();
                for (int k = 0; a != null && k < a.length && l.size() < 300; k++) { if (skip(a[k])) continue; Rect r = a[k].getBounds(); Item t = new Item(); t.page = i; t.deep = a[k].getType(); t.text = a[k].getContents(); t.box = new RectF(r.x0, r.y0, r.x1, r.y1); l.add(t); }
            }
            return l;
        }, done);
    }
    /** All the words of the file. */
    void words(File to, Got<File> done, Got<Throwable> bad) {
        work(() -> {
            try (Writer w = new OutputStreamWriter(new FileOutputStream(to), "UTF-8")) {
                for (int i = 0; i < doc.countPages(); i++) { DisplayList dl = page(i).toDisplayList(false); StructuredText t = dl.toStructuredText("preserve-whitespace"); w.write(t.asText()); w.write("\r\n\r\n"); t.destroy(); dl.destroy(); }
            }
            return to;
        }, done, bad);
    }

    /** Text or a signature as real shapes, upright on turned sheets too. */
    void stamp(int page, RectF box, byte[] steps, float w, float hh, String said, Runnable done) { stamp(page, box, steps, w, hh, said, null, done); }
    void stamp(int page, RectF box, byte[] steps, float w, float hh, String said, byte[] photo, Runnable done) {
        final int rot = sheets[page].rot;
        edit(page, p -> {
            PDFAnnotation a = p.createAnnotation(PDFAnnotation.TYPE_STAMP);
            a.setRect(new Rect(box.left, box.top, box.right, box.bottom));
            a.setContents(said);
            a.setFlags(PDFAnnotation.IS_PRINT);
            Buffer b = new Buffer(steps.length + 16);
            b.writeBytes(steps);
            Matrix m = rot == 90 ? new Matrix(0, 1, -1, 0, 0, 0) : rot == 180 ? new Matrix(-1, 0, 0, -1, 0, 0) : rot == 270 ? new Matrix(0, -1, 1, 0, 0, 0) : Matrix.Identity();
            PDFObject res = pdf.newDictionary();
            if (photo != null) { Image im = new Image(photo); PDFObject x = pdf.newDictionary(); x.put("I", pdf.addImage(im)); res.put("XObject", x); im.destroy(); }
            a.setAppearance(m, new Rect(0, 0, w, hh), res, b);
        }, done);
    }

    static boolean skip(PDFAnnotation a) {
        int t = a.getType(), f = a.getFlags();
        if (t == PDFAnnotation.TYPE_LINK || t == PDFAnnotation.TYPE_POPUP || t == PDFAnnotation.TYPE_WIDGET || t < 0) return true;
        if ((f & (PDFAnnotation.IS_HIDDEN | PDFAnnotation.IS_NO_VIEW)) != 0) return true;
        return a.hasAuthor() && "AutoCAD SHX Text".equals(a.getAuthor());
    }

    void hit(int i, float x, float y, float tol, Got<Hit> done) {
        if (pdf == null) { done.got(null); return; }
        work(() -> {
            PDFAnnotation[] all = ((PDFPage) page(i)).getAnnotations();
            Hit best = null;
            double area = 0;
            for (int k = 0; all != null && k < all.length; k++) {
                Rect r = all[k].getBounds();
                if (x < r.x0 - tol || x > r.x1 + tol || y < r.y0 - tol || y > r.y1 + tol || skip(all[k])) continue;
                double a = (double) (r.x1 - r.x0) * (r.y1 - r.y0);
                if (best != null && a > area) continue;
                best = new Hit(); area = a;
                best.page = i; best.index = k; best.type = all[k].getType(); best.box = new RectF(r.x0, r.y0, r.x1, r.y1); best.text = all[k].getContents();
            }
            return best;
        }, done);
    }

    /** The boxes of the marks on a page, for lining something up with them; not number `but`, and not notes or marks on words. */
    void boxes(int i, int but, Got<List<RectF>> done) {
        if (pdf == null) return;
        work(() -> {
            PDFAnnotation[] all = ((PDFPage) page(i)).getAnnotations(); List<RectF> l = new ArrayList<>();
            for (int k = 0; all != null && k < all.length && l.size() < 300; k++) {
                int t = all[k].getType(); if (k == but || t == 0 || t >= 8 && t <= 11 || skip(all[k])) continue;
                Rect r = all[k].getBounds(); l.add(new RectF(r.x0, r.y0, r.x1, r.y1));
            }
            return l;
        }, done);
    }

    void change(Hit m, Got<PDFAnnotation> how, boolean remove, Runnable done) {
        edit(m.page, p -> {
            PDFAnnotation[] all = p.getAnnotations();
            if (all == null || m.index >= all.length) return;
            if (remove) p.deleteAnnotation(all[m.index]); else { back = Matrix.Inverted(p.getTransform()); how.got(all[m.index]); finish(all[m.index]); }
        }, done);
    }

    /** Highlights the way a real highlighter leaves them: straight ends and one even colour. The library draws them bulging at the sides. */
    void finish(PDFAnnotation a) { finish(pdf, a); }
    static void finish(PDFDocument d, PDFAnnotation a) {
        if (a.getType() == PDFAnnotation.TYPE_STAMP) return;                                    // its look is ours, see box()
        a.update();
        PDFObject o = a.getObject(), sub = o.get("Subj"), ap = o.get("AP").get("N"), c = o.get("C"); boolean mark = a.getType() == PDFAnnotation.TYPE_HIGHLIGHT;
        if (!mark && !(a.getType() == PDFAnnotation.TYPE_INK && sub.isString() && "Marker".equals(sub.asString())) || !ap.isStream() || !c.isArray()) return;
        int n = c.size(); if (n != 1 && n != 3 && n != 4) return;
        StringBuilder s = new StringBuilder("q /H gs\n"); nums(s, c, 0, n); s.append(mark ? n == 1 ? "g" : n == 3 ? "rg" : "k" : n == 1 ? "G" : n == 3 ? "RG" : "K").append('\n');
        if (mark) {
            PDFObject q = o.get("QuadPoints");
            for (int i = 0; i + 7 < q.size(); i += 8) { nums(s, q, i, 2); s.append("m "); nums(s, q, i + 2, 2); s.append("l "); nums(s, q, i + 6, 2); s.append("l "); nums(s, q, i + 4, 2); s.append("l h\n"); }
            s.append("f\nQ");
        } else {
            s.append(String.format(Locale.ROOT, "%.3f w 0 J 1 j\n", a.getBorderWidth())); PDFObject k = o.get("InkList");
            for (int i = 0; i < k.size(); i++) { PDFObject l = k.get(i); for (int j = 0; j + 1 < l.size(); j += 2) { nums(s, l, j, 2); s.append(j == 0 ? "m " : "l "); } s.append("S\n"); }
            s.append('Q');
        }
        PDFObject old = ap.get("Resources").get("ExtGState").get("H"); float see = old.isDictionary() && old.get("ca").isNumber() ? old.get("ca").asFloat() : 1;
        PDFObject r = d.newDictionary(), g = d.newDictionary(), h = d.newDictionary();
        h.put("BM", d.newName("Multiply")); if (see < 1) { h.put("ca", see); h.put("CA", see); } g.put("H", h); r.put("ExtGState", g); ap.put("Resources", r); ap.writeStream(s.toString());
    }
    private static void nums(StringBuilder s, PDFObject l, int at, int n) { for (int i = 0; i < n; i++) s.append(String.format(Locale.ROOT, "%.4f ", l.get(at + i).asFloat())); }

    private static Matrix back;                         // from the page as seen to the page as stored
    /** A stamp (typed text, a signature, a photo) is never moved with setRect: after that the library draws its own stamp, the word "DRAFT", in its place. */
    private static void box(PDFAnnotation a, Rect r) {
        if (a.getType() != PDFAnnotation.TYPE_STAMP) { a.setRect(r); return; }
        Rect q = r.transform(back); PDFObject l = a.getObject().get("Rect");
        float[] v = {Math.min(q.x0, q.x1), Math.min(q.y0, q.y1), Math.max(q.x0, q.x1), Math.max(q.y0, q.y1)}; for (int i = 0; i < 4; i++) l.put(i, v[i]);
    }

    static void shift(PDFAnnotation a, float dx, float dy) {
        if (a.hasLine()) { Point[] l = a.getLine(); a.setLine(new Point(l[0].x + dx, l[0].y + dy), new Point(l[1].x + dx, l[1].y + dy)); }
        else if (a.hasInkList()) { Point[][] k = a.getInkList(); for (Point[] s : k) for (Point q : s) { q.x += dx; q.y += dy; } a.setInkList(k); }
        else if (a.hasVertices()) { Point[] v = a.getVertices(); for (Point q : v) { q.x += dx; q.y += dy; } a.setVertices(v); }
        else if (a.hasRect()) { Rect r = a.getRect(); box(a, new Rect(r.x0 + dx, r.y0 + dy, r.x1 + dx, r.y1 + dy)); }
    }

    /** Fit a mark into another box: moves it, and makes it bigger or smaller. */
    static void place(PDFAnnotation a, RectF o, RectF n) {
        if (Math.abs(o.width() - n.width()) < .01f && Math.abs(o.height() - n.height()) < .01f) { shift(a, n.left - o.left, n.top - o.top); return; }
        final float kx = n.width() / Math.max(.1f, o.width()), ky = n.height() / Math.max(.1f, o.height());
        java.util.function.Consumer<Point> go = q -> { q.x = n.left + (q.x - o.left) * kx; q.y = n.top + (q.y - o.top) * ky; };
        if (a.hasLine()) { Point[] l = a.getLine(); go.accept(l[0]); go.accept(l[1]); a.setLine(l[0], l[1]); }
        else if (a.hasInkList()) { Point[][] k = a.getInkList(); for (Point[] s : k) for (Point q : s) go.accept(q); a.setInkList(k); }
        else if (a.hasVertices()) { Point[] v = a.getVertices(); for (Point q : v) go.accept(q); a.setVertices(v); }
        else if (a.hasRect()) { Rect r = a.getRect(); Point p = new Point(r.x0, r.y0), q = new Point(r.x1, r.y1); go.accept(p); go.accept(q); box(a, new Rect(p.x, p.y, q.x, q.y)); }
    }

    static final class Jump { int page = -1; String uri = ""; }
    void link(int i, float x, float y, Got<Jump> done) {
        work(() -> {
            Link[] all = page(i).getLinks();
            for (int k = 0; all != null && k < all.length; k++) if (all[k].getBounds().contains(x, y)) {
                Jump j = new Jump(); j.uri = all[k].getURI();
                if (!all[k].isExternal()) j.page = doc.pageNumberFromLocation(doc.resolveLink(all[k]));
                return j;
            }
            return null;
        }, done);
    }

    // ---- search, save, pictures --------------------------------------------
    static final class Found { int page; RectF[] boxes; }
    volatile int searchId;

    /** Calls each(page results) as pages are searched; an Arabic word stored backwards is found too. */
    void search(String word, int from, Got<List<Found>> each, Runnable end) {
        final int id = ++searchId, n = sheets.length;
        searchStep(word, from, 0, n, id, each, end);
    }
    private void searchStep(String word, int from, int k, int n, int id, Got<List<Found>> each, Runnable end) {
        if (id != searchId) return;
        if (k >= n) { end.run(); return; }
        final int i = (from + k) % n;
        work(() -> {
            List<Found> l = new ArrayList<>();
            if (id != searchId) return l;
            Page p = page(i);
            int how = StructuredText.SEARCH_IGNORE_CASE | StructuredText.SEARCH_IGNORE_DIACRITICS;
            Quad[][] q = p.search(word, how);
            boolean ar = false;
            for (char c : word.toCharArray()) ar |= c >= 0x590 && c <= 0x8FF;
            if ((q == null || q.length == 0) && ar) q = p.search(new StringBuilder(word).reverse().toString(), how);
            for (int a = 0; q != null && a < q.length; a++) {
                Found f = new Found(); f.page = i; f.boxes = new RectF[q[a].length];
                for (int b = 0; b < q[a].length; b++) { Rect r = q[a][b].toRect(); f.boxes[b] = new RectF(r.x0, r.y0, r.x1, r.y1); }
                l.add(f);
            }
            return l;
        }, l -> { if (id == searchId) { each.got(l); searchStep(word, from, k + 1, n, id, each, end); } },
           e -> { if (id == searchId) searchStep(word, from, k + 1, n, id, each, end); });
    }

    String lock;                                       // the password from the next save on: null leaves it as it is, "" takes it away
    boolean locked() { return lock != null ? !lock.isEmpty() : pass != null; }
    void save(File to, Got<File> done, Got<Throwable> bad) {
        final String lock = this.lock;
        final boolean tidy = deep || lock != null;
        work(() -> {
            File t = new File(to.getPath() + ".tmp");
            if (pdf != null) { firm = at; again = false; pdf.save(t.getPath(), ""); }
            if (t.length() < 100) throw new IOException("empty file");
            Document c = Document.openDocument(t.getPath());      // never hand over a file that does not open
            try {
                if (c.needsPassword() && !c.authenticatePassword(pass == null ? "" : pass) || c.countPages() != doc.countPages()) throw new IOException("check failed");
                if (tidy && c.isPDF()) {                                  // what was taken out must not stay hidden in the file
                    File u = new File(to.getPath() + ".tidy");
                    ((PDFDocument) c).save(u.getPath(), "garbage=compact,compress" + (lock == null ? "" : lock.isEmpty() ? ",encrypt=none" : ",encrypt=aes-256,user-password=" + lock + ",owner-password=" + lock));
                    Document k = Document.openDocument(u.getPath());
                    try { String w = lock != null ? lock : pass == null ? "" : pass; if (k.needsPassword() && !k.authenticatePassword(w) || k.countPages() != doc.countPages()) throw new IOException("check failed"); } finally { k.destroy(); }
                    if (!u.renameTo(t)) throw new IOException("rename");
                }
            } finally { c.destroy(); }
            if (!t.renameTo(to)) throw new IOException("rename");
            return to;
        }, done, bad);
    }

    /** A copy for the printer: marks become part of the page, because Android leaves PDF comments out when it prints. */
    void flat(File from, File to, Got<File> done, Got<Throwable> bad) {
        work(() -> {
            if (pdf == null) return from;
            Document c = Document.openDocument(from.getPath());
            try {
                if (c.needsPassword() && !c.authenticatePassword(lock == null || lock.isEmpty() ? pass : lock)) c.authenticatePassword(pass);
                ((PDFDocument) c).bake(true, true); ((PDFDocument) c).save(to.getPath(), "encrypt=none");
            } finally { c.destroy(); }
            return to;
        }, done, bad);
    }

    /** Part of a page as a PNG of any size: drawn and written in bands, so a 600 dpi A1 sheet fits in memory. */
    volatile boolean stop; Got<Float> pace;           // for long pictures: stop it, and how far it is
    void picture(int i, RectF part, int dpi, OutputStream out, Got<int[]> done, Got<Throwable> bad) {
        final Sheet s = sheets[i];
        work(() -> {
            Page p = page(i);
            Ref body = new Ref(p.toDisplayList(false)), marks = new Ref(marks(p));
            float z = dpi / 72f;
            RectF r = part == null ? new RectF(s.x0, s.y0, s.x0 + s.w, s.y0 + s.h) : part;
            int w = Math.max(1, Math.round(r.width() * z)), hh = Math.max(1, Math.round(r.height() * z));
            Cookie ck = new Cookie();
            try (Png png = new Png(out, w, hh, dpi)) {
                int band = Math.max(16, Math.min(hh, 6_000_000 / w));
                for (int y = 0; y < hh; y += band) {
                    if (stop) throw new InterruptedException();
                    final float far = (float) y / hh; ui.post(() -> { if (pace != null) pace.got(far); });
                    int n = Math.min(band, hh - y);
                    Bitmap b = draw(body, marks, r.left, r.top, z, 0, y, w, n, ck);
                    png.rows(b); b.recycle();
                }
            } finally { body.drop(); marks.drop(); ck.destroy(); }
            return new int[]{w, hh};
        }, done, bad);
    }

    void close() {
        closed = true; searchId++;
        for (Sheet s : sheets) free(s);
        h.post(() -> {
            forget();
            if (doc != null) doc.destroy();
            doc = null; pdf = null; log.clear();
            thread.quitSafely();
        });
    }
}
