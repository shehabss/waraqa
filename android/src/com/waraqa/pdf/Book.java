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
    boolean dirty, canUndo, canRedo, closed, editable;
    Runnable changed = () -> {};                    // number, size or order of pages changed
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
            this.pass = pass; pdf = doc.isPDF() ? doc.asPDF() : null;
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
        if (p instanceof PDFPage) { PDFObject o = ((PDFPage) p).getObject().getInheritable("Rotate"); s.rot = o != null && o.isNumber() ? ((o.asInteger() % 360) + 360) % 360 : 0; }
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
            if (diff) changed.run();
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
        AndroidDrawDevice d = new AndroidDrawDevice(b, x, y);
        try {
            Matrix m = new Matrix(scale, 0, 0, scale, -x0 * scale, -y0 * scale);
            Rect clip = new Rect(x, y, x + w, y + hh);
            body.dl.run(d, m, clip, ck);
            if (marks != null) marks.dl.run(d, m, clip, ck);
            d.close();
        } finally { d.destroy(); }
        b.setHasAlpha(false);
        return b;
    }

    // ---- changes ----------------------------------------------------------
    void edit(int i, Edit e, Runnable done) {
        if (pdf == null) return;
        dirty = true;
        work(() -> {
            PDFPage p = (PDFPage) page(i);
            pdf.beginOperation("p" + i);
            try { e.run(p); p.update(); pdf.endOperation(); }
            catch (Throwable t) { pdf.abandonOperation(); throw t; }
            return new Object[]{marks(p), pdf.canUndo(), pdf.canRedo()};
        }, r -> { newMarks(i, r); if (done != null) done.run(); });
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

    void undo(boolean back) {
        if (pdf == null) return;
        dirty = true;
        work(() -> {
            int at = pdf.undoRedoPosition();
            if (back ? !pdf.canUndo() : !pdf.canRedo()) return null;
            String name = pdf.undoRedoStep(back ? at - 1 : at);
            if (back) pdf.undo(); else pdf.redo();
            for (Page p : pages.values()) p.destroy();
            pages.clear();
            if (name.startsWith("p") && !name.equals("pages")) { int i = Integer.parseInt(name.substring(1)); return new Object[]{marks(page(i)), pdf.canUndo(), pdf.canRedo(), i}; }
            return new Object[]{null, pdf.canUndo(), pdf.canRedo(), -1, all()};
        }, r -> {
            if (r == null) return;
            int i = (Integer) r[3];
            if (i >= 0) newMarks(i, r); else { canUndo = (Boolean) r[1]; canRedo = (Boolean) r[2]; reset((Sheet[]) r[4]); }
        });
    }

    private Sheet[] all() { Sheet[] s = new Sheet[doc.countPages()]; for (int i = 0; i < s.length; i++) s[i] = measure(i, new Sheet()); return s; }
    private void reset(Sheet[] s) { for (Sheet o : sheets) free(o); sheets = s; changed.run(); }

    /** Rotate or delete whole pages. */
    void pages(Job<Void> j) {
        if (pdf == null) return;
        dirty = true;
        work(() -> {
            for (Page p : pages.values()) p.destroy();
            pages.clear();
            pdf.beginOperation("pages");
            try { j.run(); pdf.endOperation(); } catch (Throwable t) { pdf.abandonOperation(); throw t; }
            return new Object[]{pdf.canUndo(), pdf.canRedo(), all()};
        }, r -> { canUndo = (Boolean) r[0]; canRedo = (Boolean) r[1]; reset((Sheet[]) r[2]); });
    }
    void rotate(int i) { pages(() -> { PDFObject o = pdf.findPage(i), r = o.getInheritable("Rotate"); o.put("Rotate", ((r != null && r.isNumber() ? r.asInteger() : 0) + 90) % 360); return null; }); }
    void delete(int i) { pages(() -> { pdf.deletePage(i); return null; }); }

    /** Text or a signature as real shapes, upright on turned sheets too. */
    void stamp(int page, RectF box, byte[] steps, float w, float hh, String said, Runnable done) {
        final int rot = sheets[page].rot;
        edit(page, p -> {
            PDFAnnotation a = p.createAnnotation(PDFAnnotation.TYPE_STAMP);
            a.setRect(new Rect(box.left, box.top, box.right, box.bottom));
            a.setContents(said);
            a.setFlags(PDFAnnotation.IS_PRINT);
            Buffer b = new Buffer(steps.length + 16);
            b.writeBytes(steps);
            Matrix m = rot == 90 ? new Matrix(0, 1, -1, 0, 0, 0) : rot == 180 ? new Matrix(-1, 0, 0, -1, 0, 0) : rot == 270 ? new Matrix(0, -1, 1, 0, 0, 0) : Matrix.Identity();
            a.setAppearance(m, new Rect(0, 0, w, hh), pdf.newDictionary(), b);
        }, done);
    }

    private static boolean skip(PDFAnnotation a) {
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

    void change(Hit m, Got<PDFAnnotation> how, boolean remove, Runnable done) {
        edit(m.page, p -> {
            PDFAnnotation[] all = p.getAnnotations();
            if (all == null || m.index >= all.length) return;
            if (remove) p.deleteAnnotation(all[m.index]); else { how.got(all[m.index]); all[m.index].update(); }
        }, done);
    }

    static void shift(PDFAnnotation a, float dx, float dy) {
        if (a.hasLine()) { Point[] l = a.getLine(); a.setLine(new Point(l[0].x + dx, l[0].y + dy), new Point(l[1].x + dx, l[1].y + dy)); }
        else if (a.hasInkList()) { Point[][] k = a.getInkList(); for (Point[] s : k) for (Point q : s) { q.x += dx; q.y += dy; } a.setInkList(k); }
        else if (a.hasVertices()) { Point[] v = a.getVertices(); for (Point q : v) { q.x += dx; q.y += dy; } a.setVertices(v); }
        else if (a.hasRect()) { Rect r = a.getRect(); a.setRect(new Rect(r.x0 + dx, r.y0 + dy, r.x1 + dx, r.y1 + dy)); }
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

    void save(File to, Got<File> done, Got<Throwable> bad) {
        work(() -> {
            File t = new File(to.getPath() + ".tmp");
            if (pdf != null) pdf.save(t.getPath(), "");
            if (t.length() < 100) throw new IOException("empty file");
            Document c = Document.openDocument(t.getPath());      // never hand over a file that does not open
            try { if (!c.needsPassword() && c.countPages() != doc.countPages()) throw new IOException("check failed"); } finally { c.destroy(); }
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
                if (c.needsPassword()) c.authenticatePassword(pass);
                ((PDFDocument) c).bake(true, true); ((PDFDocument) c).save(to.getPath(), "encrypt=none");
            } finally { c.destroy(); }
            return to;
        }, done, bad);
    }

    /** Part of a page as a PNG of any size: drawn and written in bands, so a 600 dpi A1 sheet fits in memory. */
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
            for (Page p : pages.values()) p.destroy();
            pages.clear();
            if (doc != null) doc.destroy();
            doc = null; pdf = null;
            thread.quitSafely();
        });
    }
}
