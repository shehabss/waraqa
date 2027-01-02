package com.waraqa.pdf;

import android.animation.ValueAnimator;
import android.content.Context;
import android.graphics.*;
import android.graphics.drawable.Drawable;
import android.os.SystemClock;
import android.view.View;

/** The moving pictures of the short tour and of "what is new". Drawn, not filmed: they follow the colours and the language, and weigh nothing. */
final class Tour extends View {
    /** picture, English title, Arabic title, English line, Arabic line */
    static final String[][] ALL = {
        {"heavy", "Heavy drawings open at once", "بيفتح الرسومات التقيلة بسرعة", "Waraqa was made for heavy files full of drawings, like CAD sheets. They open fast and stay sharp when you zoom.", "ورقة معمولة للملفات التقيلة المليانة رسومات، زي لوحات الكاد. بتفتح بسرعة، والخطوط بتفضل واضحة لما تعمل زوم."},
        {"free", "Free, and it stays free", "مجاني، وهيفضل مجاني", "Tools you usually pay for in other programs are all here, at no cost.", "الأوبشنات اللي بتدفع فيها غالبًا في برامج تانية، كلها هنا من غير ولا جنيه."},
        {"open", "Open from anywhere", "افتح من أي مكان", "Tap a PDF in WhatsApp, mail or your files, and choose Waraqa.", "دوس على ملف PDF في واتساب أو الإيميل أو ملفاتك، واختار ورقة."},
        {"mark", "Mark it up", "علّم وراجع", "Tap Mark up: pen, highlight, notes, signature. The eraser rubs out just the bit you pass over.", "دوس علّم: قلم وهايلايت وملاحظات وتوقيع. والاستيكة بتمسح الحتة اللي بتعدّي عليها بس."},
        {"edit", "Change the text", "عدّل الكلام", "Tap Edit, then a line, and type. You can also move or erase any part of the page.", "دوس عدّل، وبعدين على السطر واكتب. وتقدر كمان تحرّك أو تمسح أي جزء في الصفحة."},
        {"pages", "Arrange the pages", "رتّب الصفحات", "From the three dots at the top: arrange pages, print, turn into pictures, set a password.", "من التلات نقط اللي فوق: ترتيب الصفحات، طباعة، تحويل لصور، وكلمة سر."}};
    /** version, the tool it brought, then as above. Shown from the last line up. A new version adds its line here. */
    static final String[][] NEWS = {
        {"1.2", "rub", "rub", "The eraser", "الاستيكة", "Mark up, then Eraser: it rubs out just the bit you pass over of what you drew.", "علّم، وبعدين استيكة: بتمسح الحتة اللي بتعدّي عليها بس من اللي رسمته."},
        {"1.5", "", "line", "Everything in line", "كله على خط واحد", "Move a picture: a line shows when it is in line with the others. Pull a side to change only its width or height.", "حرّك الصورة، وهيظهر خط لما تبقى مظبوطة مع اللي جنبها. ومن الجنب تكبّر العرض أو الطول لوحده."}};
    static final String FIRST = "1.1";                  // phones from before this existed are told what came since then

    private static final float W = 320, H = 230;
    private static final int INK = 0xFF1B2230, GREY = 0xFFB9C2CF, RED = 0xFFE5484D, BLUE = 0xFF3B82F6;
    private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG); private final Path path = new Path(); private final Skin k; private final boolean ar, still = !ValueAnimator.areAnimatorsEnabled();
    private String name = "heavy"; private long t0; private Canvas c;

    Tour(Context x, Skin k, boolean ar) { super(x); this.k = k; this.ar = ar; setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO); }
    void play(String n) { name = n; t0 = SystemClock.uptimeMillis(); invalidate(); }
    @Override protected void onMeasure(int w, int h) { int n = MeasureSpec.getSize(w); android.util.DisplayMetrics m = getResources().getDisplayMetrics();
        setMeasuredDimension(n, Math.min(Math.round(n * H / W), Math.max(Math.round(96 * m.density), m.heightPixels - Math.round(290 * m.density)))); }          // on its side: smaller, so the buttons stay in sight

    private static float go(float t, float a, float b) { float x = Math.max(0, Math.min(1, (t - a) / (b - a))); return x * x * (3 - 2 * x); }
    private static float mid(float a, float b, float q) { return a + (b - a) * q; }
    private static int fade(int col, float a) { return col & 0xFFFFFF | Math.round((col >>> 24) * Math.max(0, Math.min(1, a))) << 24; }
    private float al = 1;                               // how solid what is drawn next is
    private void fill(int col) { p.setStyle(Paint.Style.FILL); p.setColor(fade(col, al)); }
    private void pen(int col, float w) { p.setStyle(Paint.Style.STROKE); p.setStrokeWidth(w); p.setStrokeCap(Paint.Cap.ROUND); p.setStrokeJoin(Paint.Join.ROUND); p.setColor(fade(col, al)); }
    private void box(float x, float y, float w, float h, int col, float r) { fill(col); c.drawRoundRect(x, y, x + w, y + h, r, r, p); }
    private void edge(float x, float y, float w, float h, int col, float r, float wide) { pen(col, wide); c.drawRoundRect(x, y, x + w, y + h, r, r, p); }
    /** at: -1 left, 0 middle, 1 right */
    private void word(String s, float x, float y, float w, float h, float size, int col, boolean bold, int at) {
        fill(col); p.setTextSize(size); p.setTypeface(bold ? Typeface.DEFAULT_BOLD : Typeface.DEFAULT); p.setTextAlign(at < 0 ? Paint.Align.LEFT : at > 0 ? Paint.Align.RIGHT : Paint.Align.CENTER);
        c.drawText(s, at < 0 ? x : at > 0 ? x + w : x + w / 2, y + h / 2 - (p.ascent() + p.descent()) / 2, p);
    }
    private void sheet(float x, float y, float w, float h, int lines, String title) {
        box(x + 1.5f, y + 2, w, h, 0x30000000, 3); box(x, y, w, h, 0xFFFFFFFF, 3);
        if (title != null) word(title, x, y + 5, w, 14, 10, INK, true, 0);
        for (int i = 0; i < lines; i++) box(x + 10, y + 26 + i * 13, (w - 20) * (i % 4 == 3 ? .62f : 1), 4, GREY, 2);
    }
    private void pic(int res, float x, float y, float n, int col) {
        Drawable d = getContext().getDrawable(res).mutate(); d.setTint(col); d.setAlpha(Math.round(255 * al)); c.save(); c.translate(x, y); c.scale(n / 96, n / 96); d.setBounds(0, 0, 96, 96); d.draw(c); c.restore();
    }
    private void tool(int res, float x, float y, boolean on) { box(x, y, 30, 30, on ? k.accent : k.card, 8); if (!on) edge(x, y, 30, 30, k.line, 8, 1); pic(res, x + 6, y + 6, 18, on ? k.on : k.text); }
    private void pdf(float x, float y) { sheet(x, y, 28, 36, 0, null); box(x + 3, y + 21, 20, 10, RED, 2); word("PDF", x + 3, y + 21, 20, 10, 7, 0xFFFFFFFF, true, 0); }
    private float fx, fy;
    private void way(float t, float... s) {             // time, x, y ...: softly from one stop to the next
        fx = s[1]; fy = s[2];
        for (int i = 3; i < s.length; i += 3) { float q = go(t, s[i - 3], s[i]); fx = mid(fx, s[i + 1], q); fy = mid(fy, s[i + 2], q); }
    }
    private void finger(float down, float tap) {        // a fingertip; a tap spreads and fades
        if (tap > 0 && tap < 1) { pen(fade(k.accent, 1 - tap), 2.5f); c.drawCircle(fx, fy, 9 + 14 * tap, p); }
        fill(fade(k.accent, .28f + .3f * down)); c.drawCircle(fx, fy, 11 - 2 * down, p); pen(0xFFFFFFFF, 1.6f); c.drawCircle(fx, fy, 11 - 2 * down, p);
    }

    private float length() { switch (name) { case "heavy": return 5.4f; case "free": return 6; case "open": return 4.8f; case "mark": return 5.4f; case "rub": return 4.2f; case "edit": case "line": return 5.8f; default: return 5; } }
    private float best() { switch (name) { case "heavy": return 3.4f; case "free": return 5; case "open": return 1.6f; case "mark": return 4.6f; case "rub": return 2.3f; case "edit": return 5; case "line": return 4.5f; default: return 2; } }

    @Override protected void onDraw(Canvas canvas) {
        c = canvas; c.drawColor(k.raised); c.save(); float s = Math.min(getWidth() / W, getHeight() / H); c.translate((getWidth() - W * s) / 2, 0); c.scale(s, s); float n = length(), t = still ? best() : (SystemClock.uptimeMillis() - t0) / 1000f % n; al = 1;
        switch (name) { case "heavy": heavy(t); break; case "free": free(t); break; case "open": open(t); break; case "mark": lined(); marks(t); break; case "rub": lined(); rub(t); break; case "edit": edit(t); break; case "line": line(t); break; default: pages(t); }
        al = 1; float q = still ? 0 : Math.max(1 - t / .25f, 1 - (n - t) / .25f); if (q > 0) c.drawColor(fade(k.raised, q));
        c.restore(); if (!still) postInvalidateOnAnimation();
    }

    private void plan() {
        pen(0xFF8FA3BF, .5f); for (int i = 1; i < 30; i++) c.drawLine(i * 10, 6, i * 10, 194, p); for (int i = 1; i < 20; i++) c.drawLine(6, i * 10, 294, i * 10, p);
        pen(INK, 2.2f); for (int[] r : new int[][]{{20, 20, 90, 70}, {110, 20, 80, 50}, {190, 20, 90, 100}, {20, 90, 60, 90}, {80, 120, 110, 60}, {190, 120, 90, 60}}) c.drawRect(r[0], r[1], r[0] + r[2], r[1] + r[3], p);
        pen(BLUE, .8f); for (int i = 0; i < 14; i++) c.drawLine(84 + i * 7, 124, 84 + i * 7, 144, p);
        for (int[] d : new int[][]{{50, 90}, {140, 70}, {220, 120}, {80, 150}}) { c.drawArc(d[0] - 12, d[1] - 12, d[0] + 12, d[1] + 12, 270, 90, false, p); c.drawLine(d[0], d[1], d[0], d[1] - 12, p); }
        int[] xs = {20, 110, 190, 280}; pen(RED, .8f); for (int x : xs) { c.drawCircle(x, 12, 5, p); c.drawLine(x, 17, x, 190, p); }
        fill(INK); for (int x : xs) for (int y : new int[]{20, 90, 180}) c.drawRect(x - 3, y - 3, x + 3, y + 3, p);
        int[][] at = {{36, 48}, {126, 38}, {212, 62}, {30, 128}, {112, 158}, {212, 146}}; for (int i = 0; i < 6; i++) word("A-10" + (i + 1), at[i][0], at[i][1], 50, 14, 9, INK, true, 0);
    }
    private void heavy(float t) {
        float z = go(t, 2, 3) - go(t, 4.1f, 4.9f), on = go(t, .85f, 1); box(26, 14, 268, 202, k.canvas, 12);
        if (on <= 0) { pdf(146, 97); way(t, 0, 230, 190, .6f, 160, 118); finger(0, (t - .55f) / .4f); return; }
        c.save(); c.clipRect(26, 14, 294, 216); float g = .86f * (1 + 2.6f * z); c.translate(160, 115); c.scale(g, g); c.translate(-150 + 25 * z, -100 - 42 * z); al = on; box(0, 0, 300, 200, 0xFFFFFFFF, 1); plan(); al = 1; c.restore();
        if (z > 0 && z < 1) for (int i = -1; i < 2; i += 2) { fx = 160 + i * (18 + 60 * z); fy = 115 + i * (14 + 42 * z); finger(1, 0); }          // two fingers apart
    }
    private void free(float t) {
        int green = k.dark ? 0xFF3DDC84 : 0xFF14803C; box(26, 10, 268, 210, k.card, 12);
        Object[][] r = {{R.drawable.ic_edit, "Edit text", "تعديل الكلام"}, {R.drawable.ic_sign, "Sign", "توقيع"}, {R.drawable.ic_pages, "Arrange pages", "ترتيب الصفحات"}, {R.drawable.ic_image, "Convert to pictures", "تحويل لصور"}, {R.drawable.ic_lock, "Password", "كلمة سر"}};
        for (int i = 0; i < r.length; i++) {
            float y = 18 + i * 39, q = go(t, .6f + i * .5f, .9f + i * .5f), x = ar ? 40 : 216; if (i > 0) box(40, y - 3, 240, 1, k.line, 0);
            pic((Integer) r[i][0], ar ? 260 : 40, y + 8, 18, k.text); word((String) r[i][ar ? 2 : 1], ar ? 110 : 68, y, 140, 34, 14, k.text, false, ar ? 1 : -1);
            al = 1 - q; box(x + 14, y + 7, 36, 20, k.raised, 6); word("$$", x + 14, y + 7, 36, 20, 12, k.dim, true, 0); al = q; word(ar ? "مجاني" : "Free", x, y, 64, 34, 15, green, true, 0); al = 1;
        }
    }
    private void open(float t) {
        float q = go(t, 2.1f, 2.6f); box(100, 8, 120, 214, k.canvas, 14); edge(100, 8, 120, 214, k.line, 14, 1.5f);
        if (q < 1) {
            al = 1 - q; box(108, 22, 88, 22, k.card, 9); box(114, 31, 60, 4, k.dim, 2); box(116, 56, 96, 46, k.card, 9); pdf(122, 61); word(ar ? "العقد.pdf" : "Contract.pdf", 152, 66, 58, 14, 9, k.text, true, 0); word("2 MB", 152, 82, 58, 12, 8, k.dim, false, 0); al = 1;
            float up = go(t, 1, 1.35f); if (up > 0) { al = 1 - q; float y = 222 - 86 * up; box(100, y, 120, 86, k.bar, 12); word(ar ? "افتح بـ" : "Open with", 100, y + 6, 120, 16, 10, k.dim, false, 0);
                Drawable d = getContext().getDrawable(R.mipmap.logo).mutate(); d.setAlpha(Math.round(255 * al)); c.save(); c.translate(144, y + 24); c.scale(.33f, .33f); d.setBounds(0, 0, 96, 96); d.draw(c); c.restore(); word(ar ? "ورقة" : "Waraqa", 100, y + 60, 120, 16, 11, k.text, true, 0); al = 1; }
        }
        if (q > 0) { al = q; box(100, 8, 120, 24, k.bar, 12); word(ar ? "العقد" : "Contract", 100, 12, 120, 18, 10, k.text, true, 0); sheet(110, 40, 100, 142, 8, ar ? "عقد" : "Contract"); al = 1; }
        way(t, 0, 270, 200, .75f, 170, 82, 1.35f, 170, 82, 1.85f, 160, 178, 2.7f, 160, 178, 3.4f, 262, 190); finger(0, t < 1.4f ? (t - .75f) / .4f : (t - 1.9f) / .4f);
    }
    private void lined() { sheet(76, 10, 200, 210, 0, ar ? "ملاحظات" : "Notes"); for (int y : new int[]{42, 68, 94, 120, 184, 202}) box(92, y, 168 * (y == 120 ? .6f : 1), 5, GREY, 2.5f); }
    private void marked(float a, float b, float gone) {
        fill(0xBEFFE14D); c.drawRect(92, 62, 92 + 168 * a, 79, p); int n = Math.round(60 * b); if (n == 0) return;
        path.reset(); path.moveTo(98, 154); for (int i = 1; i <= n; i++) path.lineTo(98 + i * 2.6f, 154 + 11 * (float) Math.sin(i / 60f * 4 * Math.PI));
        c.save(); if (gone > 0) c.clipOutRect(140, 130, 166 + 70 * gone, 178); pen(RED, 3.6f); c.drawPath(path, p); c.restore();
    }
    private void marks(float t) {
        float a = go(t, .8f, 1.8f), b = go(t, 2.8f, 4.1f); marked(a, b, 0); tool(R.drawable.ic_hl, 24, 44, t < 2.3f); tool(R.drawable.ic_pen, 24, 82, t >= 2.3f); tool(R.drawable.ic_note, 24, 120, false);
        if (t < 1.9f) { fx = 92 + 168 * a; fy = 70; } else if (t < 2.8f) way(t, 1.9f, 260, 70, 2.3f, 39, 97, 2.8f, 98, 154); else { fx = 98 + 156 * b; fy = 154 + 11 * (float) Math.sin(b * 4 * Math.PI); }
        finger(t > .8f && t < 1.8f || t > 2.8f && t < 4.1f ? 1 : 0, (t - 2.3f) / .4f);
    }
    private void rub(float t) {
        float g = go(t, 1.4f, 2.8f); marked(1, 1, g); tool(R.drawable.ic_pen, 24, 62, false); tool(R.drawable.ic_erase, 24, 100, t > .8f); word(ar ? "استيكة" : "Eraser", 8, 132, 62, 14, 10, k.dim, false, 0);
        if (t < 1.35f) { way(t, 0, 60, 200, .8f, 39, 115, 1.35f, 152, 150); finger(0, (t - .8f) / .4f); }
        else { fx = 152 + 70 * g; fy = 154 + (g < 1 ? 4 * (float) Math.sin(t * 9) : 0); fill(0x78FFFFFF); c.drawCircle(fx, fy, 14, p); pen(INK, 1.5f); c.drawCircle(fx, fy, 14, p); }
    }
    private void edit(float t) {
        sheet(76, 10, 200, 210, 0, ar ? "عرض سعر" : "Quotation"); for (int y : new int[]{42, 64, 134, 156, 178}) box(92, y, 168 * (y == 178 ? .7f : 1), 5, GREY, 2.5f);
        tool(R.drawable.ic_edit, 24, 60, t > 1); word(ar ? "عدّل" : "Edit", 8, 92, 62, 14, 10, k.dim, false, 0);
        String s = "Total: 1,500", n = "2,750"; int cut = Math.max(0, Math.min(5, (int) ((t - 2.4f) / .1f))), add = Math.max(0, Math.min(5, (int) ((t - 3) / .17f))); s = s.substring(0, s.length() - cut) + n.substring(0, add);
        if (t > 2.1f) { box(86, 88, 180, 28, 0xFFEAF4FF, 5); edge(86, 88, 180, 28, k.accent, 5, 1.6f); } word(s, 94, 88, 160, 28, 16, INK, true, -1);
        if (t > 2.1f && (int) (t * 2.4f) % 2 == 1) { float x = 95 + p.measureText(s); pen(INK, 1.4f); c.drawLine(x, 94, x, 110, p); }
        way(t, 0, 60, 200, 1, 39, 75, 1.3f, 39, 75, 2.1f, 150, 102, 2.5f, 150, 102, 3.1f, 226, 196); finger(0, t < 1.6f ? (t - 1) / .4f : (t - 2.1f) / .4f);
    }
    private void table(float x, float y, float w, float h, int head) {
        box(x, y, w, h, 0xFFFFFFFF, 0); box(x, y, w, h / 4, head, 0); edge(x, y, w, h, GREY, 0, 1); for (int i = 1; i < 4; i++) c.drawLine(x, y + h * i / 4, x + w, y + h * i / 4, p); for (int i = 1; i < 3; i++) c.drawLine(x + w * i / 3, y, x + w * i / 3, y + h, p);
    }
    private void line(float t) {
        sheet(50, 10, 220, 210, 0, null); table(70, 30, 150, 64, BLUE); float a = go(t, 1, 2.1f), b = go(t, 3.3f, 4.3f), x = mid(126, 70, a), y = mid(138, 120, a), w = mid(100, 150, b); table(x, y, w, 64, 0xFFF59E0B);
        edge(x - 3, y - 3, w + 6, 70, k.accent, 2, 1.4f); box(x + w, y + 24, 6, 16, k.accent, 3); box(x + w - 2, y + 62, 10, 10, k.accent, 5);
        pen(0xFFFF2D87, 2); if (t > 1.95f && t < 2.7f) c.drawLine(70, 22, 70, 194, p); if (t > 4.15f && t < 4.9f) c.drawLine(220, 22, 220, 194, p);
        if (t < 2.5f) { fx = x + 44; fy = y + 36; } else if (t < 4.9f) { float q = go(t, 2.5f, 3.1f); fx = mid(114, x + w + 3, q); fy = mid(156, y + 32, q); } else way(t, 4.9f, 223, 152, 5.6f, 296, 190);
        finger(t > .8f && t < 2.5f || t > 3.1f && t < 4.9f ? 1 : 0, t < 2.5f ? (t - .6f) / .4f : (t - 3.1f) / .4f);
    }
    private void pages(float t) {
        float q = go(t, 1.2f, 2.5f), d = go(t, 1, 1.2f) - go(t, 2.6f, 3); box(26, 24, 268, 182, k.canvas, 12);
        float[] x = {42, 124, 206}; page(1, x[0], 62, false); page(2, mid(x[1], x[2], go(t, 1.8f, 2.3f)), 62, false); page(3, mid(x[2], x[1], q), 62 - 14 * d, d > .1f); word(ar ? "الصفحات" : "Pages", 26, 30, 268, 20, 12, k.text, true, 0);
        way(t, 0, 270, 214, .9f, 242, 118, 1.2f, 242, 104, 2.5f, 160, 104, 3, 160, 118, 3.8f, 250, 200); finger(d, (t - .9f) / .4f);
    }
    private void page(int n, float x, float y, boolean up) { sheet(x, y, 72, 100, 0, null); if (up) edge(x, y, 72, 100, k.accent, 3, 2.4f); word("" + n, x, y, 72, 100, 28, n == 3 ? RED : n == 2 ? BLUE : INK, true, 0); }
}
