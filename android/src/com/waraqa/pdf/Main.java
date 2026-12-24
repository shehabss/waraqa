package com.waraqa.pdf;

import android.app.*;
import android.content.*;
import android.content.res.Configuration;
import android.database.Cursor;
import android.graphics.*;
import android.graphics.drawable.*;
import android.net.Uri;
import android.os.*;
import android.print.*;
import android.provider.*;
import android.content.ClipboardManager;
import android.text.*;
import android.view.*;
import android.view.inputmethod.*;
import android.widget.*;
import com.artifex.mupdf.fitz.PDFAnnotation;
import java.io.*;
import java.util.*;
import org.json.*;

public class Main extends Activity implements Pv.Host {
    static final String VERSION = "1.0";
    static boolean ar;
    static String T(String en, String a) { return ar ? a : en; }

    private SharedPreferences set;
    private float dp;
    private boolean night;
    private int paper, readPaper = 1;
    private Skin k;
    private FrameLayout root, stage;
    private LinearLayout view, topBar, bottomBar, marks, findBar;
    private View home, readBar, selBar;
    private TextView title, pageNo, count, speed;
    private EditText word;
    private ImageButton undoB, redoB, saveB, playB, lineB;
    private final Map<Integer, ImageButton> tools = new HashMap<>();
    private Pv pv;
    Book book;
    private Uri uri; private String name = ""; private File local;
    private boolean reading, opening;
    private Runnable afterSave;
    private File toStore;
    private final Handler h = new Handler(Looper.getMainLooper());
    private static final int[] SECS = {30, 20, 15, 10, 7, 5, 3, 2, 1}, COLORS = {0xFFE53935, 0xFFFF8A00, 0xFFFFD23F, 0xFF2EAD57, 0xFF2563EB, 0xFF141A24};
    private static final float[] WIDTHS = {.9f, 1.6f, 3.2f};

    // ---- small helpers ------------------------------------------------------
    private int px(float v) { return Math.round(v * dp); }
    private GradientDrawable round(int color, float r) { GradientDrawable d = new GradientDrawable(); d.setColor(color); d.setCornerRadius(r * dp); return d; }
    private Drawable press(Drawable d, float r) { return new RippleDrawable(android.content.res.ColorStateList.valueOf(k.accent & 0xFFFFFF | 0x40000000), d, round(-1, r)); }
    private TextView label(String s, float size, int color, boolean bold) {
        TextView t = new Label(this, ar); t.setText(s); t.setTextSize(size); t.setTextColor(color); t.setTypeface(Typeface.create(bold ? "sans-serif-medium" : "sans-serif", Typeface.NORMAL)); return t;
    }
    /** Follows the language of the program, not of the phone. File names and numbers keep their own order inside Arabic. */
    private static final class Label extends TextView {
        private final boolean ar;
        Label(Context c, boolean ar) { super(c); this.ar = ar; setTextDirection(ar ? TEXT_DIRECTION_RTL : TEXT_DIRECTION_LTR); setText(getText()); }
        @Override public void setText(CharSequence s, BufferType b) {
            if (ar && s.length() > 0) { boolean own = true; for (int i = 0; i < s.length() && own; i++) own = s.charAt(i) < 0x600 || s.charAt(i) > 0x6FF; if (own) s = "\u2066" + s + "\u2069"; }
            super.setText(s, b);
        }
    }
    private String ago(long t) {
        long m = Math.max(0, System.currentTimeMillis() - t) / 60000, h = m / 60;
        if (m < 1) return T("just now", "دلوقتي");
        if (h < 1) return T(m == 1 ? "1 minute ago" : m + " minutes ago", m == 1 ? "من دقيقة" : m == 2 ? "من دقيقتين" : "من " + m + (m <= 10 ? " دقايق" : " دقيقة"));
        if (h < 24) return T(h == 1 ? "1 hour ago" : h + " hours ago", h == 1 ? "من ساعة" : h == 2 ? "من ساعتين" : "من " + h + (h <= 10 ? " ساعات" : " ساعة"));
        return new java.text.SimpleDateFormat("d/M/yyyy", java.util.Locale.ENGLISH).format(new java.util.Date(t));
    }
    private ImageButton icon(int res, String tip, View.OnClickListener c) {
        ImageButton b = new ImageButton(this); b.setImageResource(res); b.setColorFilter(k.text); b.setBackground(press(null, 12)); b.setScaleType(ImageView.ScaleType.CENTER); b.setContentDescription(tip); b.setTooltipText(tip); b.setOnClickListener(c);
        b.setLayoutParams(new LinearLayout.LayoutParams(px(46), px(48))); return b;
    }
    private void say(String s) { Toast.makeText(this, s, Toast.LENGTH_SHORT).show(); }
    private void bad(String what, Throwable e) { android.util.Log.e("waraqa", what, e); say(what); }
    private LinearLayout row(boolean vertical) { LinearLayout l = new LinearLayout(this); l.setOrientation(vertical ? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL); if (!vertical) l.setGravity(Gravity.CENTER_VERTICAL); return l; }
    private static LinearLayout.LayoutParams lp(int w, int h, float g) { return new LinearLayout.LayoutParams(w, h, g); }
    private static final int FULL = ViewGroup.LayoutParams.MATCH_PARENT, WRAP = ViewGroup.LayoutParams.WRAP_CONTENT;

    // ---- life ---------------------------------------------------------------
    @Override protected void onCreate(Bundle b) {
        super.onCreate(b);
        set = getSharedPreferences("waraqa", 0);
        dp = getResources().getDisplayMetrics().density;
        readPaper = set.getInt("rpaper", 1); paper = set.getInt("paper", 0);
        com.artifex.mupdf.fitz.Context.init();
        language();
        root = new FrameLayout(this); root.setFitsSystemWindows(true);
        setContentView(root);
        pv = new Pv(this); pv.host = this; pv.lineSec = set.getInt("rsec", 7);
        build();
        if (b == null && !handle(getIntent())) recover();
    }
    private void language() {
        String l = set.getString("lang", "");
        ar = l.isEmpty() ? Locale.getDefault().getLanguage().equals("ar") : l.equals("ar");
        night = (getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES;
        k = Skin.of(paper, night);
    }
    @Override protected void onNewIntent(Intent i) { super.onNewIntent(i); setIntent(i); if (i.getData() != null || i.hasExtra(Intent.EXTRA_STREAM)) leave(() -> handle(i)); }
    @Override public void onConfigurationChanged(Configuration c) { super.onConfigurationChanged(c); dp = getResources().getDisplayMetrics().density; language(); build(); }
    @Override protected void onStop() {
        super.onStop();
        if (reading) pv.play(false);
        if (book != null && book.dirty) {
            final String n = name; final String u = uri == null ? "" : uri.toString();
            book.save(new File(getFilesDir(), "recover.pdf"), f -> set.edit().putString("rname", n).putString("ruri", u).apply(), e -> {});
        }
    }
    @Override protected void onDestroy() { super.onDestroy(); pv.end(); if (book != null) book.close(); }
    private void forgetRecover() { new File(getFilesDir(), "recover.pdf").delete(); set.edit().remove("rname").remove("ruri").apply(); }
    private void recover() {
        File f = new File(getFilesDir(), "recover.pdf");
        String n = set.getString("rname", null);
        if (n == null || !f.exists()) return;
        ask(T("Unsaved work from last time", "شغل ما اتحفظش من المرة اللي فاتت"), n, T("Open it", "افتحه"), () -> {
            File c = new File(inbox(), "r" + System.currentTimeMillis() + ".pdf");
            try { copy(new FileInputStream(f), new FileOutputStream(c)); } catch (IOException e) { bad(T("Could not open it", "ما اتفتحش"), e); return; }
            String u = set.getString("ruri", "");
            start(c, n, u.isEmpty() ? null : Uri.parse(u), true);
        }, T("Discard", "سيبه"), this::forgetRecover);
    }

    // ---- opening --------------------------------------------------------------
    private boolean handle(Intent i) {
        Uri u = i == null ? null : i.getData();
        if (u == null && i != null && Intent.ACTION_SEND.equals(i.getAction())) u = i.getParcelableExtra(Intent.EXTRA_STREAM);
        if (u == null) return false;
        open(u, null);
        return true;
    }
    private File inbox() { File d = new File(getCacheDir(), "in"); d.mkdirs(); return d; }
    private void pick() {
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT); i.addCategory(Intent.CATEGORY_OPENABLE); i.setType("application/pdf");
        i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        try { startActivityForResult(i, 1); } catch (ActivityNotFoundException e) { bad(T("No file picker on this phone", "مفيش برنامج ملفات على الموبايل"), e); }
    }
    private String nameOf(Uri u) {
        String n = null;
        try (Cursor c = getContentResolver().query(u, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null)) { if (c != null && c.moveToFirst()) n = c.getString(0); } catch (Exception e) { /* below */ }
        if (n == null) n = u.getLastPathSegment();
        if (n == null) n = "file.pdf";
        n = n.substring(n.lastIndexOf('/') + 1);
        return n.toLowerCase(Locale.ROOT).endsWith(".pdf") ? n : n + ".pdf";
    }
    static void copy(InputStream a, OutputStream b) throws IOException { try (InputStream i = a; OutputStream o = b) { byte[] t = new byte[1 << 17]; int n; while ((n = i.read(t)) > 0) o.write(t, 0, n); } }

    /** The file is copied in first: WhatsApp and others take back access at any moment. */
    private void open(Uri u, File kept) {
        if (opening) return;
        opening = true;
        final AlertDialog[] wait = {null};
        Runnable slow = () -> wait[0] = busy(T("Opening…", "بتفتح…"));
        h.postDelayed(slow, 400);
        new Thread(() -> {
            String n = null; File f = new File(inbox(), "d" + System.currentTimeMillis() + ".pdf"); Throwable err = null;
            try {
                n = nameOf(u);
                try { getContentResolver().takePersistableUriPermission(u, Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION); } catch (Exception e) {
                    try { getContentResolver().takePersistableUriPermission(u, Intent.FLAG_GRANT_READ_URI_PERMISSION); } catch (Exception e2) { /* given for now only */ } }
                InputStream in = getContentResolver().openInputStream(u);
                if (in == null) throw new IOException("no data");
                copy(in, new FileOutputStream(f));
            } catch (Throwable e) { err = e; f.delete(); }
            final String nn = n; final Throwable er = err;
            h.post(() -> {
                opening = false; h.removeCallbacks(slow); if (wait[0] != null) wait[0].dismiss();
                if (isDestroyed()) return;
                if (er == null) start(f, nn, u, false);
                else if (kept != null && kept.exists()) start(kept, recentName(kept, nn), u, false);
                else bad(T("Could not open this file", "الملف ده ما اتفتحش"), er);
            });
        }).start();
    }
    private void start(File f, String n, Uri u, boolean unsaved) { start(f, n, u, unsaved, new Book(), null); }
    private void start(File f, String n, Uri u, boolean unsaved, Book b, String pass) {
        b.open(f, pass, ok -> {
            if (!ok) {
                EditText e = field(T("Password", "الباسورد")); e.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD);
                form(pass == null ? T("This file has a password", "الملف ده عليه باسورد") : T("Wrong password, try again", "الباسورد غلط، جرّب تاني"), e, T("Open", "افتح"), () -> start(f, n, u, unsaved, b, e.getText().toString()));
                return;
            }
            if (book != null) book.close();
            book = b; name = n; uri = u; local = f; b.dirty = unsaved;
            b.changed = () -> { pv.changed(false); refresh(); };
            b.redraw = p -> { pv.landed(p); refresh(); };
            b.failed = e -> { bad(T("That did not work", "ما نفعتش"), e); pv.waits.clear(); pv.invalidate(); };
            if (!unsaved) remember(u, n, f);
            tool(Pv.NONE); home.setVisibility(View.GONE); view.setVisibility(View.VISIBLE);
            title.setText(n);
            pv.post(() -> { pv.show(b); int at = set.getInt("at:" + n, 0); if (at > 0 && at < b.sheets.length) pv.goTo(at, 0); });
            refresh();
        }, e -> { b.close(); bad(T("Could not open this file", "الملف ده ما اتفتحش"), e); });
    }

    private JSONArray recents() { try { return new JSONArray(set.getString("recent", "[]")); } catch (JSONException e) { return new JSONArray(); } }
    private String recentName(File f, String or) { JSONArray a = recents(); for (int i = 0; i < a.length(); i++) if (f.getPath().equals(a.optJSONObject(i).optString("f"))) return a.optJSONObject(i).optString("n"); return or == null ? f.getName() : or; }
    private void remember(Uri u, String n, File f) {
        JSONArray a = recents(), b = new JSONArray(); Set<String> keep = new HashSet<>();
        try {
            b.put(new JSONObject().put("u", String.valueOf(u)).put("n", n).put("f", f.getPath()).put("t", System.currentTimeMillis())); keep.add(f.getPath());
            for (int i = 0; i < a.length() && b.length() < 14; i++) { JSONObject o = a.getJSONObject(i); if (o.optString("n").equals(n)) continue; b.put(o); keep.add(o.optString("f")); }
        } catch (JSONException e) { /* nothing to keep */ }
        set.edit().putString("recent", b.toString()).apply();
        File[] all = inbox().listFiles();
        if (all != null) for (File x : all) if (!keep.contains(x.getPath()) && !x.equals(local)) x.delete();
    }

    // ---- screens -----------------------------------------------------------------
    private void build() {
        boolean inFile = book != null;
        int wasTool = pv.tool;
        if (pv.getParent() != null) ((ViewGroup) pv.getParent()).removeView(pv);
        root.removeAllViews(); tools.clear();
        root.setLayoutDirection(ar ? View.LAYOUT_DIRECTION_RTL : View.LAYOUT_DIRECTION_LTR);
        k = Skin.of(reading ? readPaper : paper, night);
        root.setBackgroundColor(k.bar);
        pv.wear(k); bars();
        root.addView(home = buildHome());
        root.addView(view = buildView());
        home.setVisibility(inFile ? View.GONE : View.VISIBLE); view.setVisibility(inFile ? View.VISIBLE : View.GONE);
        if (inFile) { title.setText(name); showBars(); tool(wasTool); refresh(); }
    }
    @SuppressWarnings("deprecation") private void bars() {
        Window w = getWindow();
        w.setStatusBarColor(k.bar); w.setNavigationBarColor(k.bar);
        int f = k.dark ? 0 : View.SYSTEM_UI_FLAG_LIGHT_STATUS_BAR | View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR;
        if (reading) f |= View.SYSTEM_UI_FLAG_FULLSCREEN | View.SYSTEM_UI_FLAG_HIDE_NAVIGATION | View.SYSTEM_UI_FLAG_IMMERSIVE_STICKY;
        w.getDecorView().setSystemUiVisibility(f);
        if (reading) w.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON); else w.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
    }

    private View buildHome() {
        Skin was = k; k = Skin.of(0, night);
        FrameLayout f = new FrameLayout(this); f.setBackgroundColor(k.canvas); f.setClickable(true);
        ScrollView s = new ScrollView(this); s.setFillViewport(true); f.addView(s);
        LinearLayout v = row(true); v.setPadding(px(20), px(28), px(20), px(20)); v.setGravity(Gravity.CENTER_HORIZONTAL); s.addView(v);
        ImageView logo = new ImageView(this); logo.setImageResource(R.mipmap.logo); v.addView(logo, lp(px(96), px(96), 0));
        TextView t = label(T("Waraqa", "ورقة"), 30, k.text, true); t.setGravity(Gravity.CENTER); v.addView(t);
        TextView go = label(T("Open a PDF", "افتح ملف PDF"), 18, k.on, true); go.setGravity(Gravity.CENTER); go.setBackground(press(round(k.accent, 18), 18)); go.setOnClickListener(x -> pick());
        LinearLayout.LayoutParams p = lp(FULL, px(58), 0); p.topMargin = px(22); v.addView(go, p);
        JSONArray a = recents();
        if (a.length() > 0) { TextView r = label(T("Recent", "آخر ملفات"), 14, k.dim, true); p = lp(FULL, WRAP, 0); p.topMargin = px(26); p.bottomMargin = px(8); v.addView(r, p); }
        for (int i = 0; i < a.length(); i++) {
            JSONObject o = a.optJSONObject(i); final Uri u = Uri.parse(o.optString("u")); final File kept = new File(o.optString("f"));
            LinearLayout c = row(false); c.setBackground(press(round(k.bar, 14), 14)); c.setPadding(px(14), px(10), px(14), px(10));
            ImageView im = new ImageView(this); im.setImageResource(R.drawable.ic_page); im.setColorFilter(k.accent); c.addView(im, lp(px(26), px(26), 0));
            LinearLayout w = row(true); w.setPadding(px(12), 0, px(12), 0); TextView n = label(o.optString("n"), 16, k.text, false); n.setSingleLine(); n.setEllipsize(TextUtils.TruncateAt.MIDDLE); w.addView(n);
            w.addView(label(ago(o.optLong("t")), 12.5f, k.dim, false)); c.addView(w, lp(0, WRAP, 1));
            c.setOnClickListener(x -> open(u, kept));
            p = lp(FULL, WRAP, 0); p.bottomMargin = px(8); v.addView(c, p);
        }
        v.addView(new View(this), lp(1, 0, 1));
        TextView lang = label(ar ? "English" : "العربية", 15, k.accent, true); lang.setPadding(px(18), px(12), px(18), px(12)); lang.setBackground(press(null, 14)); lang.setOnClickListener(x -> { set.edit().putString("lang", ar ? "en" : "ar").apply(); language(); build(); }); v.addView(lang, lp(WRAP, WRAP, 0));
        TextView by = label(T("Developed by Shehab Ismail  ·  ", "تطوير شهاب اسماعيل  ·  ") + VERSION, 12.5f, k.dim, false); by.setGravity(Gravity.CENTER); v.addView(by);
        TextView en = label(T("PDF engine: MuPDF (AGPL)", "محرك الـ PDF: ‏MuPDF (AGPL)"), 11.5f, k.dim, false); en.setGravity(Gravity.CENTER); v.addView(en);
        k = was;
        return f;
    }

    private LinearLayout buildView() {
        LinearLayout v = row(true); v.setBackgroundColor(k.bar);
        // top
        topBar = row(false); topBar.setPadding(px(4), 0, px(4), 0);
        ImageButton back = icon(R.drawable.ic_back, T("Back", "رجوع"), x -> onBackPressed()); if (ar) back.setScaleX(-1); topBar.addView(back);
        title = label(name, 16, k.text, true); title.setSingleLine(); title.setEllipsize(TextUtils.TruncateAt.MIDDLE); title.setPadding(px(4), 0, px(4), 0); topBar.addView(title, lp(0, WRAP, 1));
        topBar.addView(saveB = icon(R.drawable.ic_save, T("Save", "حفظ"), x -> save(null)));
        topBar.addView(icon(R.drawable.ic_share, T("Send", "إرسال"), x -> share()));
        topBar.addView(icon(R.drawable.ic_more, T("More", "المزيد"), x -> more()));
        v.addView(topBar, lp(FULL, px(54), 0));
        // search
        findBar = row(false); findBar.setPadding(px(4), 0, px(4), 0); findBar.setVisibility(View.GONE);
        findBar.addView(icon(R.drawable.ic_close, T("Close", "اقفل"), x -> closeFind()));
        word = field(T("Search in the file", "ابحث في الملف")); word.setSingleLine(); word.setImeOptions(EditorInfo.IME_ACTION_SEARCH); word.setOnEditorActionListener((t, a, e) -> { find(); return true; }); findBar.addView(word, lp(0, px(42), 1));
        count = label("", 13, k.dim, false); count.setPadding(px(8), 0, px(4), 0); findBar.addView(count);
        findBar.addView(icon(R.drawable.ic_up, T("Previous", "اللي قبله"), x -> step(-1))); findBar.addView(icon(R.drawable.ic_down, T("Next", "اللي بعده"), x -> step(1)));
        v.addView(findBar, lp(FULL, px(54), 0));
        line(v);
        // pages
        stage = new FrameLayout(this); stage.addView(pv, new FrameLayout.LayoutParams(FULL, FULL)); v.addView(stage, lp(FULL, 0, 1));
        pageNo = label("", 13, k.text, true); pageNo.setBackground(press(round(k.card, 14), 14)); pageNo.setPadding(px(12), px(6), px(12), px(6)); pageNo.setElevation(px(3)); pageNo.setOnClickListener(x -> askPage());
        FrameLayout.LayoutParams p = new FrameLayout.LayoutParams(WRAP, WRAP, Gravity.BOTTOM | Gravity.START); p.setMargins(px(12), 0, px(12), px(12)); stage.addView(pageNo, p);
        stage.addView(readBar = buildRead(), new FrameLayout.LayoutParams(WRAP, WRAP, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL));
        selBar = null;
        line(v);
        v.addView(marks = buildMarks(), lp(FULL, WRAP, 0));
        // bottom
        bottomBar = row(false);
        Object[][] b = {{R.drawable.ic_read, T("Read", "قراءة"), (Runnable) () -> read(true)}, {R.drawable.ic_mark, T("Mark up", "علّم"), (Runnable) () -> { marks.setVisibility(View.VISIBLE); bottomBar.setVisibility(View.GONE); tool(Pv.PEN); }},
            {R.drawable.ic_snip, T("Snip", "قص"), (Runnable) () -> { boolean on = pv.tool != Pv.SNIP; tool(on ? Pv.SNIP : Pv.NONE); if (on) say(T("Drag a box around the part you want", "اسحب بصباعك حوالين الجزء اللي عايزه")); }}, {R.drawable.ic_search, T("Search", "بحث"), (Runnable) this::openFind}};
        for (Object[] o : b) {
            LinearLayout c = row(true); c.setGravity(Gravity.CENTER); c.setBackground(press(null, 14));
            ImageButton im = icon((Integer) o[0], (String) o[1], x -> ((Runnable) o[2]).run()); im.setClickable(false); im.setFocusable(false); im.setBackground(null); im.setTooltipText(null); c.addView(im, lp(px(30), px(28), 0));
            TextView t = label((String) o[1], 12.5f, k.text, true); t.setGravity(Gravity.CENTER); c.addView(t);
            c.setContentDescription((String) o[1]); c.setOnClickListener(x -> ((Runnable) o[2]).run()); bottomBar.addView(c, lp(0, px(58), 1));
            if ((Integer) o[0] == R.drawable.ic_snip) tools.put(Pv.SNIP, im);
        }
        v.addView(bottomBar, lp(FULL, px(60), 0));
        return v;
    }
    private void line(LinearLayout v) { View l = new View(this); l.setBackgroundColor(k.line); v.addView(l, lp(FULL, Math.max(1, px(1)), 0)); }

    private LinearLayout buildMarks() {
        LinearLayout v = row(true); v.setVisibility(View.GONE); v.setPadding(0, px(4), 0, px(6));
        HorizontalScrollView s = new HorizontalScrollView(this); s.setHorizontalScrollBarEnabled(false); LinearLayout r = row(false); r.setPadding(px(8), 0, px(8), 0); s.addView(r); v.addView(s);
        Object[][] o = {{Pv.PEN, R.drawable.ic_pen, T("Pen", "قلم")}, {Pv.HL, R.drawable.ic_hl, T("Highlight", "هايلايت")}, {Pv.TEXT, R.drawable.ic_text, T("Text", "كتابة")}, {Pv.CLOUD, R.drawable.ic_cloud, T("Cloud", "سحابة")}, {Pv.ARROW, R.drawable.ic_arrow, T("Arrow", "سهم")},
            {Pv.RECT, R.drawable.ic_rect, T("Box", "مربع")}, {Pv.OVAL, R.drawable.ic_oval, T("Circle", "دايرة")}, {Pv.LINE, R.drawable.ic_line, T("Line", "خط")}, {Pv.NOTE, R.drawable.ic_note, T("Note", "ملاحظة")}, {Pv.SIGN, R.drawable.ic_sign, T("Sign", "توقيع")},
            {Pv.UNDER, R.drawable.ic_underline, T("Underline", "خط تحت")}, {Pv.STRIKE, R.drawable.ic_strike, T("Strike", "شطب")}};
        for (Object[] a : o) {
            LinearLayout c = row(true); c.setGravity(Gravity.CENTER); int id = (Integer) a[0];
            ImageButton im = icon((Integer) a[1], (String) a[2], x -> { if (id == Pv.SIGN && (pv.tool == Pv.SIGN || set.getString("sign", "").isEmpty())) pad(); tool(id); });
            c.addView(im, lp(px(48), px(40), 0)); TextView t = label((String) a[2], 11, k.dim, false); t.setGravity(Gravity.CENTER); c.addView(t); c.setOnClickListener(x -> im.performClick()); c.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO); r.addView(c, lp(px(60), WRAP, 0)); tools.put(id, im);
        }
        LinearLayout q = row(false); q.setPadding(px(8), px(2), px(4), 0); v.addView(q, lp(FULL, px(48), 0));
        colors = row(false); q.addView(colors, lp(0, WRAP, 1)); paintColors();
        q.addView(undoB = icon(R.drawable.ic_undo, T("Undo", "تراجع"), x -> { if (book != null) book.undo(true); })); q.addView(redoB = icon(R.drawable.ic_redo, T("Redo", "إعادة"), x -> { if (book != null) book.undo(false); }));
        q.addView(icon(R.drawable.ic_check, T("Done", "تمام"), x -> endMarks()));
        return v;
    }
    private LinearLayout colors;
    private void paintColors() {
        colors.removeAllViews();
        for (int c : COLORS) {
            View d = new View(this); GradientDrawable g = round(c, 20); g.setStroke(px(c == pv.color ? 3 : 1), c == pv.color ? k.text : k.line); d.setBackground(g);
            FrameLayout f = new FrameLayout(this); int n = px(c == pv.color ? 28 : 22); f.addView(d, new FrameLayout.LayoutParams(n, n, Gravity.CENTER)); f.setContentDescription(T("Colour", "لون")); f.setOnClickListener(x -> { pv.color = c; paintColors(); }); colors.addView(f, lp(0, px(44), 1));
        }
        FrameLayout w = new FrameLayout(this); View d = new View(this); int i = 0; for (int j = 0; j < 3; j++) if (WIDTHS[j] == pv.width) i = j; final int at = i;
        d.setBackground(round(k.text, 8)); w.addView(d, new FrameLayout.LayoutParams(px(24), px(new int[]{2, 5, 9}[at]), Gravity.CENTER)); w.setContentDescription(T("Thickness", "السُمك")); w.setOnClickListener(x -> { pv.width = WIDTHS[(at + 1) % 3]; paintColors(); }); colors.addView(w, lp(px(40), px(44), 0));
    }
    private void endMarks() { marks.setVisibility(View.GONE); bottomBar.setVisibility(View.VISIBLE); tool(Pv.NONE); }
    private void tool(int t) {
        pv.tool = t; pv.hit = null; if (pv.sel != null) pv.unselect(); picked(null);
        for (Map.Entry<Integer, ImageButton> e : tools.entrySet()) { boolean on = e.getKey() == t; e.getValue().setColorFilter(on ? k.on : k.text); e.getValue().setBackground(on ? round(k.accent, 12) : e.getKey() == Pv.SNIP ? null : press(null, 12)); }
        boolean m = t != Pv.NONE && t != Pv.SNIP;
        marks.setVisibility(m ? View.VISIBLE : View.GONE); if (!reading) bottomBar.setVisibility(m ? View.GONE : View.VISIBLE);
        pv.invalidate();
    }
    private void refresh() {
        if (book == null) return;
        saveB.setVisibility(book.dirty ? View.VISIBLE : View.GONE); saveB.setColorFilter(k.accent);
        undoB.setAlpha(book.canUndo ? 1 : .3f); redoB.setAlpha(book.canRedo ? 1 : .3f);
        moved(pv.page(), false);
    }

    // ---- what the page view tells us ---------------------------------------------------
    @Override public void tapped() { if (reading) { boolean on = readBar.getVisibility() != View.VISIBLE; awake(on); } }
    @Override public void moved(int page, boolean hand) {
        if (book == null) return;
        pageNo.setText((page + 1) + " / " + book.sheets.length);
        if (playB != null) playB.setImageResource(pv.playing ? R.drawable.ic_pause : R.drawable.ic_play);
        set.edit().putInt("at:" + name, page).apply();
    }
    private static float[] rgb(int c) { return new float[]{Color.red(c) / 255f, Color.green(c) / 255f, Color.blue(c) / 255f}; }
    @Override public void marked(int t, int page, RectF[] l) {
        float[] c = rgb(pv.color);
        if (!can()) return;
        book.edit(page, p -> {
            PDFAnnotation a = p.createAnnotation(t == Pv.HL ? PDFAnnotation.TYPE_HIGHLIGHT : t == Pv.UNDER ? PDFAnnotation.TYPE_UNDERLINE : PDFAnnotation.TYPE_STRIKE_OUT);
            for (RectF r : l) a.addQuadPoint(new com.artifex.mupdf.fitz.Quad(new com.artifex.mupdf.fitz.Rect(r.left, r.top, r.right, r.bottom)));
            a.setColor(c); a.setFlags(PDFAnnotation.IS_PRINT); a.update();
        }, null);
    }
    @Override public void drawn(int t, int page, List<PointF> m) {
        if (!can()) return;
        float[] c = rgb(pv.color); float w = pv.wide(page); PointF a0 = m.get(0), b0 = m.get(m.size() - 1);
        book.edit(page, p -> {
            PDFAnnotation a = p.createAnnotation(t == Pv.PEN ? PDFAnnotation.TYPE_INK : t == Pv.OVAL ? PDFAnnotation.TYPE_CIRCLE : t == Pv.LINE || t == Pv.ARROW ? PDFAnnotation.TYPE_LINE : PDFAnnotation.TYPE_SQUARE);
            if (t == Pv.PEN) { com.artifex.mupdf.fitz.Point[] q = new com.artifex.mupdf.fitz.Point[m.size()]; for (int i = 0; i < q.length; i++) q[i] = new com.artifex.mupdf.fitz.Point(m.get(i).x, m.get(i).y); a.addInkList(q); }
            else if (t == Pv.LINE || t == Pv.ARROW) { a.setLine(new com.artifex.mupdf.fitz.Point(a0.x, a0.y), new com.artifex.mupdf.fitz.Point(b0.x, b0.y)); if (t == Pv.ARROW) a.setLineEndingStyles(PDFAnnotation.LINE_ENDING_NONE, PDFAnnotation.LINE_ENDING_OPEN_ARROW); }
            else a.setRect(new com.artifex.mupdf.fitz.Rect(Math.min(a0.x, b0.x), Math.min(a0.y, b0.y), Math.max(a0.x, b0.x), Math.max(a0.y, b0.y)));
            if (t == Pv.CLOUD) { a.setBorderEffect(PDFAnnotation.BORDER_EFFECT_CLOUDY); a.setBorderEffectIntensity(Math.max(1, w)); }
            a.setColor(c); a.setBorderWidth(w); a.setFlags(PDFAnnotation.IS_PRINT); a.update();
        }, null);
    }
    private boolean can() { if (book != null && book.editable) return true; say(T("This file can only be read", "الملف ده للقراءة بس")); pv.waits.clear(); pv.invalidate(); return false; }

    @Override public void placed(int t, int page, PointF at) {
        if (!can()) return;
        if (t == Pv.TEXT || t == Pv.NOTE) {
            EditText e = field(t == Pv.TEXT ? T("Write here", "اكتب هنا") : T("Your note", "ملاحظتك")); e.setMinLines(2); e.setGravity(Gravity.TOP | Gravity.START);
            final float[] size = {set.getFloat("tsize", 14)};
            LinearLayout v = row(true); v.addView(e, lp(FULL, WRAP, 0));
            if (t == Pv.TEXT) {
                LinearLayout r = row(false); r.setPadding(0, px(10), 0, 0); float[] n = {9, 14, 22, 34}; TextView[] bs = new TextView[4];
                for (int i = 0; i < 4; i++) { final int q = i; TextView b = bs[i] = label(ar ? "أ" : "A", new float[]{13, 17, 22, 28}[i], k.text, true); b.setGravity(Gravity.CENTER); b.setBackground(round(n[i] == size[0] ? k.raised : 0, 12)); b.setOnClickListener(x -> { size[0] = n[q]; for (int j = 0; j < 4; j++) bs[j].setBackground(round(j == q ? k.raised : 0, 12)); set.edit().putFloat("tsize", n[q]).apply(); }); r.addView(b, lp(0, px(46), 1)); }
                v.addView(r);
            }
            form(t == Pv.TEXT ? T("Add text", "إضافة كتابة") : T("Add a note", "إضافة ملاحظة"), v, T("Add", "ضيف"), () -> {
                String s = e.getText().toString().replaceAll("\\s+$", "");
                if (s.isEmpty()) return;
                if (t == Pv.TEXT) put(page, at, Ink.text(s, pv.points(page, size[0]), pv.color), s);
                else { float[] c = rgb(pv.color == COLORS[5] ? COLORS[2] : pv.color); book.edit(page, p -> { PDFAnnotation a = p.createAnnotation(PDFAnnotation.TYPE_TEXT); a.setRect(new com.artifex.mupdf.fitz.Rect(at.x, at.y, at.x + 20, at.y + 20)); a.setContents(s); a.setColor(c); a.setFlags(PDFAnnotation.IS_PRINT); a.update(); }, null); }
            });
            e.requestFocus();
        } else if (t == Pv.SIGN) {
            Ink i = signature(pv.points(page, 150), pv.color == COLORS[2] ? COLORS[4] : pv.color);
            if (i == null) pad(); else put(page, at, i, "");
        }
    }
    private void put(int page, PointF at, Ink i, String said) {
        Book.Sheet s = book.sheets[page];
        float x = Math.max(s.x0, Math.min(at.x - i.w / 2, s.x0 + s.w - i.w)), y = Math.max(s.y0, Math.min(at.y - i.h / 2, s.y0 + s.h - i.h));
        book.stamp(page, new RectF(x, y, x + i.w, y + i.h), i.steps, i.w, i.h, said, null);
    }
    private Ink signature(float w, int color) {
        try {
            JSONArray a = new JSONArray(set.getString("sign", "[]")); List<List<PointF>> l = new ArrayList<>();
            for (int i = 0; i < a.length(); i++) { List<PointF> s = new ArrayList<>(); JSONArray b = a.getJSONArray(i); for (int j = 0; j + 1 < b.length(); j += 2) s.add(new PointF((float) b.getDouble(j), (float) b.getDouble(j + 1))); l.add(s); }
            return Ink.sign(l, w, color);
        } catch (JSONException e) { return null; }
    }
    /** Draw the signature once, it is kept on the phone. */
    private void pad() {
        final List<List<PointF>> all = new ArrayList<>();
        final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG); p.setStyle(Paint.Style.STROKE); p.setStrokeWidth(px(3)); p.setStrokeCap(Paint.Cap.ROUND); p.setStrokeJoin(Paint.Join.ROUND); p.setColor(0xFF1B2A6B);
        View v = new View(this) {
            @Override protected void onDraw(Canvas c) { for (List<PointF> s : all) { Path q = new Path(); for (int i = 0; i < s.size(); i++) if (i == 0) q.moveTo(s.get(0).x * getWidth(), s.get(0).y * getWidth()); else q.lineTo(s.get(i).x * getWidth(), s.get(i).y * getWidth()); c.drawPath(q, p); } }
            @Override public boolean onTouchEvent(MotionEvent e) {
                if (e.getAction() == MotionEvent.ACTION_DOWN) { all.add(new ArrayList<>()); getParent().requestDisallowInterceptTouchEvent(true); }
                if (all.isEmpty()) return true;
                List<PointF> s = all.get(all.size() - 1); for (int h = 0; h < e.getHistorySize(); h++) s.add(new PointF(e.getHistoricalX(h) / getWidth(), e.getHistoricalY(h) / getWidth())); s.add(new PointF(e.getX() / getWidth(), e.getY() / getWidth())); invalidate(); return true;
            }
        };
        v.setBackground(round(0xFFFFFFFF, 14)); v.setLayoutParams(lp(FULL, px(190), 0)); v.setContentDescription(T("Signature", "التوقيع"));
        form(T("Sign with your finger", "وقّع بصباعك"), v, T("Keep it", "احفظه"), () -> {
            JSONArray a = new JSONArray();
            try { for (List<PointF> s : all) { JSONArray b = new JSONArray(); for (PointF q : s) { b.put(q.x); b.put(q.y); } a.put(b); } } catch (JSONException e) { return; }
            if (all.isEmpty()) return;
            set.edit().putString("sign", a.toString()).apply(); say(T("Now tap where it should go", "دلوقتي دوس على المكان اللي عايزه فيه"));
        });
    }

    private void bar(View v) {
        if (selBar != null) stage.removeView(selBar);
        selBar = v;
        if (v == null) return;
        FrameLayout.LayoutParams p = new FrameLayout.LayoutParams(WRAP, WRAP, Gravity.TOP | Gravity.CENTER_HORIZONTAL); p.topMargin = px(12); v.setElevation(px(6)); stage.addView(v, p);
    }
    private TextView chip(String s, int color, Runnable r) { TextView t = label(s, 15, color, true); t.setPadding(px(15), px(11), px(15), px(11)); t.setBackground(press(null, 14)); t.setOnClickListener(x -> r.run()); return t; }
    @Override public void picked(Book.Hit m) {
        if (m == null) { if (stage != null) bar(null); return; }
        LinearLayout r = row(false); r.setBackground(round(k.card, 16));
        if (m.type == PDFAnnotation.TYPE_TEXT || m.text != null && !m.text.trim().isEmpty() && m.type != PDFAnnotation.TYPE_STAMP) r.addView(chip(T("Read note", "اقرا الملاحظة"), k.text, () -> {
            EditText e = field(""); e.setText(m.text); e.setMinLines(2);
            form(T("Note", "ملاحظة"), e, T("Save", "حفظ"), () -> { String s = e.getText().toString(); if (!s.equals(m.text)) book.change(m, a -> a.setContents(s), false, null); m.text = s; });
        }));
        r.addView(chip(T("Delete", "امسح"), k.danger, () -> { pv.hit = null; bar(null); book.change(m, null, true, null); }));
        bar(r);
    }
    @Override public void selected(String s) {
        if (s == null) { bar(null); return; }
        LinearLayout r = row(false); r.setBackground(round(k.card, 16));
        r.addView(chip(T("Copy", "نسخ"), k.text, () -> { getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newPlainText("Waraqa", s)); say(T("Copied", "اتنسخ")); pv.unselect(); bar(null); }));
        r.addView(chip(T("Highlight", "هايلايت"), k.text, () -> { int c = pv.color; pv.color = COLORS[2]; marked(Pv.HL, pv.selPage(), pv.sel); pv.color = c; pv.unselect(); bar(null); }));
        r.addView(chip(T("Send", "إرسال"), k.text, () -> { Intent i = new Intent(Intent.ACTION_SEND); i.setType("text/plain"); i.putExtra(Intent.EXTRA_TEXT, s); startActivity(Intent.createChooser(i, null)); pv.unselect(); bar(null); }));
        bar(r);
    }
    @Override public void link(int page, float x, float y) {
        if (book == null || reading) return;
        final Book b = book;
        b.link(page, x, y, l -> {
            if (l == null) return;
            if (l.page >= 0) { pv.goTo(l.page, 0); return; }
            Uri u = Uri.parse(l.uri); String s = String.valueOf(u.getScheme());
            if (!s.equals("http") && !s.equals("https") && !s.equals("mailto") && !s.equals("tel")) return;
            ask(T("Open this link?", "تفتح اللينك ده؟"), l.uri, T("Open", "افتح"), () -> { try { startActivity(new Intent(Intent.ACTION_VIEW, u)); } catch (ActivityNotFoundException e) { bad(T("Nothing opens it", "مفيش برنامج يفتحه"), e); } }, T("No", "لأ"), null);
        });
    }

    // ---- pictures -----------------------------------------------------------------------
    @Override public void snipped(int page, RectF r) {
        int dpi = 300; while (dpi > 72 && r.width() * dpi / 72.0 * r.height() * dpi / 72.0 > 40e6) dpi -= 50;
        picture(page, r, dpi, true);
    }
    private void picture(int page, RectF r, int dpi, boolean snip) {
        String n = name.replaceAll("(?i)\\.pdf$", "") + (snip ? "_snip_" : "_p" + (page + 1) + "_") + (snip ? android.text.format.DateFormat.format("HHmmss", new Date()) : dpi) + ".png";
        File f = new File(Files.dir(this), n);
        AlertDialog w = busy(T("Making the picture…", "بيعمل الصورة…"));
        try { book.picture(page, r, dpi, new FileOutputStream(f), s -> {
            w.dismiss(); if (snip) tool(Pv.NONE);
            showPicture(f, s[0] + " × " + s[1] + "  ·  " + dpi + " dpi");
        }, e -> { w.dismiss(); bad(T("The picture was not made", "الصورة ما اتعملتش"), e); }); } catch (IOException e) { w.dismiss(); bad(T("The picture was not made", "الصورة ما اتعملتش"), e); }
    }
    private void showPicture(File f, String about) {
        LinearLayout v = row(true); ImageView im = new ImageView(this); im.setBackground(round(0xFFFFFFFF, 10)); im.setPadding(px(4), px(4), px(4), px(4)); im.setAdjustViewBounds(true); im.setMaxHeight(px(300));
        BitmapFactory.Options o = new BitmapFactory.Options(); o.inJustDecodeBounds = true; BitmapFactory.decodeFile(f.getPath(), o);
        if ((long) o.outWidth * o.outHeight < 120_000_000L) { int s = 1; while (o.outWidth / s > 1600 || o.outHeight / s > 1600) s *= 2; o.inJustDecodeBounds = false; o.inSampleSize = s; im.setImageBitmap(BitmapFactory.decodeFile(f.getPath(), o)); v.addView(im, lp(FULL, WRAP, 0)); }
        TextView t = label(about, 13, k.dim, false); t.setPadding(px(4), px(8), px(4), 0); v.addView(t);
        Dialog[] d = {null};
        d[0] = sheet(T("Picture ready", "الصورة جاهزة"), v, new Object[][]{
            {R.drawable.ic_share, T("Send", "إرسال"), (Runnable) () -> send(f, "image/png")},
            {R.drawable.ic_copy, T("Copy", "نسخ"), (Runnable) () -> { getSystemService(ClipboardManager.class).setPrimaryClip(ClipData.newUri(getContentResolver(), "Waraqa", Files.uri(f))); say(T("Copied, paste it anywhere", "اتنسخت، الصقها في أي مكان")); }},
            {R.drawable.ic_image, T("Save to Photos", "حفظ في الصور"), (Runnable) () -> gallery(f)}});
    }
    private void gallery(File f) {
        new Thread(() -> {
            String m; ContentValues c = new ContentValues();
            c.put(MediaStore.Images.Media.DISPLAY_NAME, f.getName()); c.put(MediaStore.Images.Media.MIME_TYPE, "image/png"); c.put(MediaStore.Images.Media.RELATIVE_PATH, "Pictures/Waraqa");
            Uri u = null;
            try { u = getContentResolver().insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, c); copy(new FileInputStream(f), getContentResolver().openOutputStream(u)); m = T("Saved in Photos, folder Waraqa", "اتحفظت في الصور، فولدر Waraqa"); }
            catch (Exception e) { android.util.Log.e("waraqa", "gallery", e); if (u != null) getContentResolver().delete(u, null, null); m = T("Not saved", "ما اتحفظتش"); }
            final String s = m; h.post(() -> say(s));
        }).start();
    }
    private void send(File f, String type) {
        Intent i = new Intent(Intent.ACTION_SEND); i.setType(type); i.putExtra(Intent.EXTRA_STREAM, Files.uri(f)); i.setClipData(ClipData.newRawUri("", Files.uri(f))); i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
        startActivity(Intent.createChooser(i, null).putExtra(Intent.EXTRA_EXCLUDE_COMPONENTS, new ComponentName[]{getComponentName()}));
    }

    // ---- save, send, print -----------------------------------------------------------------
    private String clean(String n) { return n.replaceAll("[\\\\/:*?\"<>|\\x00-\\x1f]", "_"); }
    /** The file as it is now, ready to hand over. */
    private void ready(Book.Got<File> done) {
        File f = new File(Files.dir(this), clean(name));
        AlertDialog w = busy(T("Preparing the file…", "بيجهّز الملف…"));
        if (!book.dirty) {
            final File from = local;
            new Thread(() -> { Throwable t = null; try { copy(new FileInputStream(from), new FileOutputStream(f)); } catch (IOException e) { t = e; } final Throwable r = t; h.post(() -> { w.dismiss(); if (r == null) done.got(f); else bad(T("That did not work", "ما نفعتش"), r); }); }).start();
        } else book.save(f, x -> { w.dismiss(); done.got(x); }, e -> { w.dismiss(); bad(T("The file was not written", "الملف ما اتكتبش"), e); });
    }
    private void share() { if (book != null) ready(f -> send(f, "application/pdf")); }
    private void save(Runnable then) {
        if (book == null) return;
        ready(f -> {
            afterSave = then;
            if (uri == null || !write(f, uri)) saveAs(f); else saved(f, uri);
        });
    }
    private boolean write(File f, Uri u) {
        if (!"content".equals(u.getScheme()) || !canWrite(u)) return false;
        try { OutputStream o = getContentResolver().openOutputStream(u, "wt"); if (o == null) return false; copy(new FileInputStream(f), o); return true; } catch (Exception e) { android.util.Log.w("waraqa", "write", e); return false; }
    }
    /** Only write over a file the user picked here or gave us to change; never into WhatsApp's own copy. */
    private boolean canWrite(Uri u) {
        if (!DocumentsContract.isDocumentUri(this, u)) return false;
        try (Cursor c = getContentResolver().query(u, new String[]{DocumentsContract.Document.COLUMN_FLAGS}, null, null, null)) { return c != null && c.moveToFirst() && (c.getInt(0) & DocumentsContract.Document.FLAG_SUPPORTS_WRITE) != 0; } catch (Exception e) { return false; }
    }
    private void saveAs(File f) {
        toStore = f;
        Intent i = new Intent(Intent.ACTION_CREATE_DOCUMENT); i.addCategory(Intent.CATEGORY_OPENABLE); i.setType("application/pdf"); i.putExtra(Intent.EXTRA_TITLE, name);
        startActivityForResult(i, 2);
    }
    private void saved(File f, Uri u) {
        book.dirty = false; uri = u; name = nameOf(u); title.setText(name); forgetRecover();
        File c = new File(inbox(), "d" + System.currentTimeMillis() + ".pdf");
        try { copy(new FileInputStream(f), new FileOutputStream(c)); File keep = local; local = c; remember(u, name, c); if (keep != null && !keep.equals(c)) keep.delete(); } catch (IOException e) { /* the saved file itself is fine */ }
        refresh(); say(T("Saved: ", "اتحفظ: ") + name);
        if (afterSave != null) { Runnable r = afterSave; afterSave = null; r.run(); }
    }
    @Override protected void onActivityResult(int q, int r, Intent d) {
        super.onActivityResult(q, r, d);
        if (r != RESULT_OK || d == null || d.getData() == null) { if (q == 2) { afterSave = null; toStore = null; } return; }
        Uri u = d.getData();
        if (q == 1) open(u, null);
        if (q == 2 && toStore != null && book != null) {
            File f = toStore; toStore = null;
            try { getContentResolver().takePersistableUriPermission(u, Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_WRITE_URI_PERMISSION); } catch (Exception e) { /* fine for now */ }
            try { copy(new FileInputStream(f), getContentResolver().openOutputStream(u, "wt")); saved(f, u); } catch (Exception e) { afterSave = null; bad(T("Not saved", "ما اتحفظش"), e); }
        }
    }
    private void print() {
        ready(g -> book.flat(g, new File(Files.dir(this), "print.pdf"), f -> getSystemService(PrintManager.class).print(name, new PrintDocumentAdapter() {
            @Override public void onLayout(PrintAttributes a, PrintAttributes b, CancellationSignal c, LayoutResultCallback r, Bundle x) { r.onLayoutFinished(new PrintDocumentInfo.Builder(name).setContentType(PrintDocumentInfo.CONTENT_TYPE_DOCUMENT).setPageCount(book == null ? PrintDocumentInfo.PAGE_COUNT_UNKNOWN : book.sheets.length).build(), !b.equals(a)); }
            @Override public void onWrite(PageRange[] p, ParcelFileDescriptor o, CancellationSignal c, WriteResultCallback r) { new Thread(() -> { try { copy(new FileInputStream(f), new ParcelFileDescriptor.AutoCloseOutputStream(o)); r.onWriteFinished(new PageRange[]{PageRange.ALL_PAGES}); } catch (IOException e) { r.onWriteFailed(e.getMessage()); } }).start(); }
        }, null), e -> bad(T("That did not work", "ما نفعتش"), e)));
    }
    /** Leave this file; asks first if there is unsaved work. */
    private void leave(Runnable then) {
        if (book == null || !book.dirty) { then.run(); return; }
        ask(T("Save your changes?", "تحفظ اللي عملته؟"), name, T("Save", "احفظ"), () -> save(then), T("Don't save", "ما تحفظش"), () -> { book.dirty = false; forgetRecover(); then.run(); });
    }
    private void goHome() {
        pv.play(false); if (book != null) book.close(); book = null; uri = null; local = null; reading = false; paper = set.getInt("paper", 0); pv.ruler = false; pv.tool = Pv.NONE; build();
    }
    @Override public void onBackPressed() {
        if (book == null) { finish(); return; }
        if (reading) { read(false); return; }
        if (findBar.getVisibility() == View.VISIBLE) { closeFind(); return; }
        if (pv.sel != null) { pv.unselect(); bar(null); return; }
        if (pv.hit != null) { pv.hit = null; bar(null); pv.invalidate(); return; }
        if (pv.tool != Pv.NONE) { endMarks(); return; }
        leave(this::goHome);
    }

    // ---- search -------------------------------------------------------------------------------
    private void openFind() { tool(Pv.NONE); topBar.setVisibility(View.GONE); findBar.setVisibility(View.VISIBLE); word.requestFocus(); getSystemService(InputMethodManager.class).showSoftInput(word, 0); }
    private void closeFind() { book.searchId++; pv.found = new ArrayList<>(); pv.foundAt = -1; pv.invalidate(); word.setText(""); count.setText(""); findBar.setVisibility(View.GONE); topBar.setVisibility(View.VISIBLE); getSystemService(InputMethodManager.class).hideSoftInputFromWindow(word.getWindowToken(), 0); }
    private void find() {
        String s = word.getText().toString().trim(); if (s.isEmpty()) return;
        getSystemService(InputMethodManager.class).hideSoftInputFromWindow(word.getWindowToken(), 0);
        pv.found = new ArrayList<>(); pv.foundAt = -1; count.setText("…");
        final int from = pv.page();
        book.search(s, from, l -> {
            if (l.isEmpty()) return;
            Book.Found at = pv.foundAt < 0 ? null : pv.found.get(pv.foundAt);
            pv.found.addAll(l); pv.found.sort(Comparator.comparingInt(f -> f.page));
            if (at == null) { at = l.get(0); pv.showBox(at.page, at.boxes[0]); }
            pv.foundAt = pv.found.indexOf(at); tally(); pv.invalidate();
        }, () -> { if (pv.found.isEmpty()) count.setText(T("not found", "مش موجودة")); });
    }
    private void tally() { count.setText((pv.foundAt + 1) + " / " + pv.found.size()); }
    private void step(int d) { int n = pv.found.size(); if (n == 0) { find(); return; } pv.foundAt = (pv.foundAt + d + n) % n; Book.Found f = pv.found.get(pv.foundAt); pv.showBox(f.page, f.boxes[0]); tally(); }

    // ---- reading --------------------------------------------------------------------------------
    private void read(boolean on) {
        if (on == reading) return;
        if (on) { tool(Pv.NONE); if (findBar.getVisibility() == View.VISIBLE) closeFind(); } else { pv.play(false); pv.ruler = false; }
        reading = on; build(); if (on) awake(true);
    }
    private void showBars() { int v = reading ? View.GONE : View.VISIBLE; topBar.setVisibility(v); bottomBar.setVisibility(v); pageNo.setVisibility(v); readBar.setVisibility(View.GONE); }
    private final Runnable sleep = () -> { if (reading) readBar.setVisibility(View.GONE); };
    private void awake(boolean on) { h.removeCallbacks(sleep); readBar.setVisibility(on ? View.VISIBLE : View.GONE); if (on) h.postDelayed(sleep, 4500); }
    private View buildRead() {
        FrameLayout pad = new FrameLayout(this); pad.setPadding(px(10), px(10), px(10), px(16)); pad.setClipToPadding(false); pad.setVisibility(View.GONE);
        LinearLayout v = row(true); v.setBackground(round(k.card, 22)); v.setElevation(px(8)); v.setPadding(px(10), px(8), px(10), px(6)); v.setClickable(true); pad.addView(v);
        LinearLayout a = row(false); v.addView(a);
        String[] names = {T("Normal", "عادي"), T("Warm", "مريح"), T("Grey", "رمادي"), T("Night", "ليلي"), T("Black", "أسود")}; int[] paint = {0xFFFFFFFF, 0xFFF6E8CB, 0xFFD3D5D7, 0xFF3A3E46, 0xFF000000};
        for (int i = 0; i < 5; i++) {
            final int n = i; LinearLayout c = row(true); c.setGravity(Gravity.CENTER); View d = new View(this); GradientDrawable g = round(paint[i], 20); boolean on = i == readPaper; g.setStroke(px(on ? 3 : 1), on ? k.accent : k.line); d.setBackground(g); c.addView(d, lp(px(30), px(30), 0));
            TextView t = label(names[i], 11.5f, on ? k.text : k.dim, on); t.setGravity(Gravity.CENTER); c.addView(t); c.setContentDescription(names[i]); c.setOnClickListener(x -> { readPaper = n; set.edit().putInt("rpaper", n).apply(); boolean p = pv.playing; build(); awake(true); }); a.addView(c, lp(px(60), px(54), 0));
        }
        LinearLayout b = row(false); b.setGravity(Gravity.CENTER); v.addView(b, lp(FULL, WRAP, 0));
        b.addView(playB = icon(pv.playing ? R.drawable.ic_pause : R.drawable.ic_play, T("Scroll by itself", "سكرول لوحده"), x -> { pv.play(!pv.playing); moved(pv.page(), false); awake(true); }));
        b.addView(icon(R.drawable.ic_minus, T("Slower", "أبطأ"), x -> pace(-1)));
        speed = label("", 13, k.text, true); speed.setGravity(Gravity.CENTER); b.addView(speed, lp(px(104), WRAP, 0)); pace(0);
        b.addView(icon(R.drawable.ic_plus, T("Faster", "أسرع"), x -> pace(1)));
        b.addView(lineB = icon(R.drawable.ic_ruler, T("Light one line", "نوّر سطر"), x -> { pv.ruler = !pv.ruler; lineB.setColorFilter(pv.ruler ? k.accent : k.text); pv.invalidate(); awake(true); })); if (pv.ruler) lineB.setColorFilter(k.accent);
        b.addView(icon(R.drawable.ic_close, T("Leave reading", "اخرج من القراءة"), x -> read(false)));
        return pad;
    }
    private void pace(int d) {
        int i = 0; for (int j = 0; j < SECS.length; j++) if (Math.abs(SECS[j] - pv.lineSec) < .5f) i = j;
        i = Math.max(0, Math.min(SECS.length - 1, i + d)); pv.lineSec = SECS[i]; set.edit().putInt("rsec", SECS[i]).apply();
        speed.setText(T("line / " + SECS[i] + " s", "سطر كل " + SECS[i] + " ث")); if (d != 0) awake(true);
    }

    // ---- menus and questions ------------------------------------------------------------------------
    private void more() {
        if (book == null) return;
        final int p = pv.page();
        sheet(name, null, new Object[][]{
            {R.drawable.ic_save, T("Save a copy", "احفظ نسخة"), (Runnable) () -> ready(this::saveAs)},
            {R.drawable.ic_print, T("Print", "طباعة"), (Runnable) this::print},
            {R.drawable.ic_image, T("Page as a picture", "الصفحة كصورة"), (Runnable) () -> sheet(T("How sharp?", "بدقة كام؟"), null, new Object[][]{{R.drawable.ic_image, T("150 dpi, small", "150، صغيرة"), (Runnable) () -> picture(p, null, 150, false)}, {R.drawable.ic_image, T("300 dpi, clear", "300، واضحة"), (Runnable) () -> picture(p, null, 300, false)}, {R.drawable.ic_image, T("600 dpi, sharpest", "600، أوضح حاجة"), (Runnable) () -> picture(p, null, 600, false)}})},
            {R.drawable.ic_moon, T("Page colour", "لون الصفحة"), (Runnable) () -> { String[] n = {T("White", "أبيض"), T("Warm", "مصفر مريح"), T("Grey", "رمادي هادي"), T("Night", "ليلي"), T("Black", "أسود")}; Object[][] o = new Object[5][]; for (int i = 0; i < 5; i++) { final int q = i; o[i] = new Object[]{i == paper ? R.drawable.ic_check : R.drawable.ic_page, n[i], (Runnable) () -> { paper = q; set.edit().putInt("paper", q).apply(); build(); }}; } sheet(T("Page colour (screen only)", "لون الصفحة (على الشاشة بس)"), null, o); }},
            {R.drawable.ic_page, T("Go to page", "روح لصفحة"), (Runnable) this::askPage},
            {R.drawable.ic_rotate, T("Turn this page", "لف الصفحة دي"), (Runnable) () -> { if (can()) book.rotate(p); }},
            {R.drawable.ic_trash, T("Delete this page", "امسح الصفحة دي"), (Runnable) () -> { if (!can()) return; if (book.sheets.length < 2) { say(T("It is the only page", "دي الصفحة الوحيدة")); return; } ask(T("Delete page ", "تمسح صفحة ") + (p + 1) + T("?", "؟"), T("Undo brings it back until you close the file.", "التراجع يرجّعها طول ما الملف مفتوح."), T("Delete", "امسح"), () -> book.delete(p), T("No", "لأ"), null); }},
            {R.drawable.ic_undo, T("Undo", "تراجع"), (Runnable) () -> book.undo(true)}});
    }
    private void askPage() {
        if (book == null) return;
        EditText e = field("1 – " + book.sheets.length); e.setInputType(InputType.TYPE_CLASS_NUMBER);
        form(T("Go to page", "روح لصفحة"), e, T("Go", "روح"), () -> { try { pv.goTo(Math.max(1, Math.min(book.sheets.length, Integer.parseInt(e.getText().toString()))) - 1, 0); } catch (NumberFormatException x) { /* nothing typed */ } });
        e.requestFocus();
    }
    private EditText field(String hint) {
        EditText e = new EditText(this); e.setHint(hint); e.setTextColor(k.text); e.setHintTextColor(k.dim); e.setTextSize(16); GradientDrawable g = round(k.bar, 12); g.setStroke(px(1), k.line); e.setBackground(g); e.setPadding(px(14), px(8), px(14), px(8)); e.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG_LTR); if (ar) e.setTextDirection(View.TEXT_DIRECTION_FIRST_STRONG_RTL); return e;
    }
    private Dialog sheet(String head, View extra, Object[][] items) {
        Dialog d = new Dialog(this); d.requestWindowFeature(Window.FEATURE_NO_TITLE);
        ScrollView s = new ScrollView(this); LinearLayout v = row(true); s.addView(v); v.setPadding(px(14), px(16), px(14), px(14)); s.setBackground(round(k.card, 24)); s.setLayoutDirection(root.getLayoutDirection());
        TextView t = label(head, 15, k.dim, true); t.setSingleLine(); t.setEllipsize(TextUtils.TruncateAt.MIDDLE); t.setPadding(px(8), 0, px(8), px(8)); v.addView(t);
        if (extra != null) v.addView(extra);
        for (Object[] o : items) {
            LinearLayout r = row(false); r.setBackground(press(null, 14)); r.setPadding(px(10), 0, px(10), 0); ImageView i = new ImageView(this); i.setImageResource((Integer) o[0]); i.setColorFilter(k.accent); r.addView(i, lp(px(24), px(24), 0));
            TextView n = label((String) o[1], 16.5f, k.text, false); n.setPadding(px(16), 0, px(16), 0); r.addView(n, lp(0, WRAP, 1)); r.setContentDescription((String) o[1]); r.setOnClickListener(x -> { d.dismiss(); ((Runnable) o[2]).run(); }); v.addView(r, lp(FULL, px(50), 0));
        }
        d.setContentView(s); show(d, Gravity.BOTTOM); return d;
    }
    private void show(Dialog d, int g) {
        Window w = d.getWindow(); w.setBackgroundDrawable(new InsetDrawable(new ColorDrawable(0), 0)); w.setGravity(g);
        w.setLayout(Math.min(getResources().getDisplayMetrics().widthPixels - px(20), px(520)), WRAP); WindowManager.LayoutParams a = w.getAttributes(); a.y = g == Gravity.BOTTOM ? px(10) : 0; w.setAttributes(a); w.setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE | WindowManager.LayoutParams.SOFT_INPUT_STATE_UNSPECIFIED); d.show();
    }
    private void form(String head, View body, String yes, Runnable r) { box(head, body, yes, r, T("Cancel", "إلغاء"), null, body instanceof EditText || body instanceof LinearLayout); }
    private Dialog asking;
    /** One question at a time: a newer one takes the place of the older, whose file may no longer be open. */
    private void ask(String head, String text, String yes, Runnable r, String no, Runnable n) { if (asking != null) asking.dismiss(); TextView t = label(text, 15, k.dim, false); asking = box(head, t, yes, r, no, n, false); }
    private Dialog box(String head, View body, String yes, Runnable r, String no, Runnable n, boolean keys) {
        Dialog d = new Dialog(this); d.requestWindowFeature(Window.FEATURE_NO_TITLE);
        LinearLayout v = row(true); v.setPadding(px(20), px(20), px(20), px(12)); v.setBackground(round(k.card, 24)); v.setLayoutDirection(root.getLayoutDirection());
        TextView t = label(head, 18, k.text, true); t.setPadding(0, 0, 0, px(12)); v.addView(t); v.addView(body);
        LinearLayout b = row(false); b.setGravity(Gravity.END); b.setPadding(0, px(14), 0, 0);
        b.addView(chip(no, k.dim, () -> { d.dismiss(); if (n != null) n.run(); })); TextView y = chip(yes, k.on, () -> { d.dismiss(); r.run(); }); y.setBackground(press(round(k.accent, 14), 14)); LinearLayout.LayoutParams p = lp(WRAP, WRAP, 0); p.setMarginStart(px(8)); b.addView(y, p); v.addView(b, lp(FULL, WRAP, 0));
        d.setContentView(v); show(d, keys ? Gravity.TOP : Gravity.CENTER);
        if (body instanceof EditText) ((EditText) body).setOnEditorActionListener((t2, a, e) -> { if ((((EditText) body).getInputType() & InputType.TYPE_TEXT_FLAG_MULTI_LINE) != 0) return false; d.dismiss(); r.run(); return true; });
        if (keys) { d.getWindow().setSoftInputMode(WindowManager.LayoutParams.SOFT_INPUT_STATE_ALWAYS_VISIBLE | WindowManager.LayoutParams.SOFT_INPUT_ADJUST_RESIZE); }
        return d;
    }
    private AlertDialog busy(String s) {
        LinearLayout r = row(false); r.setPadding(px(20), px(18), px(20), px(18)); r.setBackground(round(k.card, 20)); ProgressBar p = new ProgressBar(this); r.addView(p, lp(px(30), px(30), 0)); TextView t = label(s, 16, k.text, false); t.setPadding(px(16), 0, px(16), 0); r.addView(t);
        AlertDialog d = new AlertDialog.Builder(this).setView(r).setCancelable(false).create(); d.getWindow().setBackgroundDrawable(new ColorDrawable(0)); d.show(); return d;
    }
}
