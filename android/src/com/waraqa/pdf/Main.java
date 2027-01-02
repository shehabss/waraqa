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
    static final String VERSION = "1.5";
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
    private final List<ImageButton> undoBs = new ArrayList<>(), redoBs = new ArrayList<>();
    private LinearLayout edits, hint; private View pagesView; private Grid grid; private TextView chosen; private int insertAt; private PointF photoAt;
    private ImageButton saveB, playB, lineB;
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
        set = getSharedPreferences("waraqa", 0); newcomer = set.getBoolean("newcomer", set.getAll().isEmpty()); if (newcomer) set.edit().putBoolean("newcomer", true).apply();   // kept until the tour was shown: the first opening may be for a file
        dp = getResources().getDisplayMetrics().density;
        readPaper = set.getInt("rpaper", 1); paper = set.getInt("paper", 0);
        com.artifex.mupdf.fitz.Context.init();
        language();
        root = new FrameLayout(this); root.setFitsSystemWindows(true);
        setContentView(root);
        pv = new Pv(this); pv.host = this; pv.lineSec = set.getInt("rsec", 7); pv.mode = set.getInt("mode", 0); pv.ratio = set.getFloat("ratio", 100); clearAdds();
        build();
        boolean came = b == null && handle(getIntent()); if (b == null && !came) recover();
        if (b == null && !came && !(asking != null && asking.isShowing())) welcome();                  // opened for a file: the next time
        if (b == null) look(false);                      // at every opening; a turned screen is none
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
    private String nameOf(Uri u) { return nameOf(u, ".pdf"); }
    private String nameOf(Uri u, String end) {
        String n = null;
        try (Cursor c = getContentResolver().query(u, new String[]{OpenableColumns.DISPLAY_NAME}, null, null, null)) { if (c != null && c.moveToFirst()) n = c.getString(0); } catch (Exception e) { /* below */ }
        if (n == null) n = u.getLastPathSegment();
        if (n == null) n = "file.pdf";
        n = n.substring(n.lastIndexOf('/') + 1);
        return n.toLowerCase(Locale.ROOT).endsWith(end) ? n : n + end;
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
            clearAdds(); pagesView.setVisibility(View.GONE);
            book = b; name = n; uri = u; local = f; b.dirty = unsaved;
            b.changed = fresh -> { pv.changed(fresh); if (pagesView.getVisibility() == View.VISIBLE) { grid.fresh(); count(); } refresh(); };
            b.redraw = p -> { pv.landed(p); refresh(); };
            b.failed = e -> { bad(T("That did not work", "ما نفعتش"), e); pv.waits.clear(); pv.invalidate(); };
            if (!unsaved) remember(u, n, f);
            bars(); tool(Pv.NONE); home.setVisibility(View.GONE); view.setVisibility(View.VISIBLE);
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
        if (all != null) for (File x : all) if (!keep.contains(x.getPath()) && !x.equals(local) && (book == null || !x.equals(book.base()))) x.delete();
    }

    // ---- screens -----------------------------------------------------------------
    private void build() {
        boolean inFile = book != null;
        int wasTool = pv.tool;
        if (pv.getParent() != null) ((ViewGroup) pv.getParent()).removeView(pv);
        boolean arranging = inFile && pagesView != null && pagesView.getVisibility() == View.VISIBLE; root.removeAllViews(); tools.clear(); undoBs.clear(); redoBs.clear(); pv.calm = reading;
        root.setLayoutDirection(ar ? View.LAYOUT_DIRECTION_RTL : View.LAYOUT_DIRECTION_LTR);
        k = Skin.of(reading ? readPaper : paper, night);
        root.setBackgroundColor(k.bar);
        pv.wear(k);
        root.addView(home = buildHome());
        root.addView(view = buildView());
        root.addView(pagesView = buildPages());
        bars(); home.setVisibility(inFile ? View.GONE : View.VISIBLE); view.setVisibility(inFile ? View.VISIBLE : View.GONE);
        if (inFile) { title.setText(name); showBars(); tool(wasTool); refresh(); if (arranging) arrange(); }
    }
    @SuppressWarnings("deprecation") private void bars() {
        Window w = getWindow(); k = Skin.of(book == null ? 0 : reading ? readPaper : paper, night); root.setBackgroundColor(k.bar);      // the first screen, and what opens over it, keeps its own colours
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
        if (newer(set.getString("newV", ""))) {
            TextView up = label(T("Version " + set.getString("newV", "") + " is out. Tap to download it", "نزلت نسخة جديدة " + set.getString("newV", "") + "، دوس عشان تنزّلها"), 15, k.accent, true); up.setGravity(Gravity.CENTER); up.setPadding(px(14), px(12), px(14), px(12)); up.setBackground(press(round(k.raised, 14), 14));
            up.setOnClickListener(x -> web(set.getString("newU", ""))); p = lp(FULL, WRAP, 0); p.topMargin = px(14); v.addView(up, p);
        }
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
        TextView by = label(T("Developed by Shehab Ismail  ·  ", "تطوير شهاب اسماعيل  ·  ") + VERSION, 12.5f, k.dim, false); by.setGravity(Gravity.CENTER); by.setPadding(px(12), px(6), px(12), px(6)); v.addView(by);
        TextView ck = label(T("Check for a new version", "شوف لو في نسخة جديدة"), 14, k.accent, false); ck.setPadding(px(14), px(8), px(14), px(8)); ck.setBackground(press(null, 14)); ck.setOnClickListener(x -> updates()); v.addView(ck, lp(WRAP, WRAP, 0));
        TextView tr = label(T("A quick tour", "جولة سريعة"), 14, k.accent, false); tr.setPadding(px(14), px(8), px(14), px(8)); tr.setBackground(press(null, 14)); tr.setOnClickListener(x -> tour(null)); v.addView(tr, lp(WRAP, WRAP, 0));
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
        v.addView(edits = buildEdits(), lp(FULL, WRAP, 0));
        // bottom
        bottomBar = row(false);
        Object[][] b = {{R.drawable.ic_read, T("Read", "قراءة"), (Runnable) () -> read(true)}, {R.drawable.ic_mark, T("Mark up", "علّم"), (Runnable) () -> { marks.setVisibility(View.VISIBLE); bottomBar.setVisibility(View.GONE); tool(Pv.PEN); }},
            {R.drawable.ic_edit, T("Edit", "عدّل"), (Runnable) () -> { if (can()) tool(Pv.EDIT); }},
            {R.drawable.ic_snip, T("Snip", "قص"), (Runnable) () -> { boolean on = pv.tool != Pv.SNIP; tool(on ? Pv.SNIP : Pv.NONE); if (on) say(T("Drag a box around the part you want", "اسحب بصباعك حوالين الجزء اللي عايزه")); }}, {R.drawable.ic_search, T("Search", "بحث"), (Runnable) this::openFind}};
        for (Object[] o : b) {
            LinearLayout c = row(true); c.setGravity(Gravity.CENTER); c.setBackground(press(null, 14));
            ImageButton im = icon((Integer) o[0], (String) o[1], x -> ((Runnable) o[2]).run()); im.setClickable(false); im.setFocusable(false); im.setBackground(null); im.setTooltipText(null); c.addView(im, lp(px(30), px(28), 0));
            TextView t = label((String) o[1], 12.5f, k.text, true); t.setGravity(Gravity.CENTER); c.addView(t);
            c.setContentDescription((String) o[1]); c.setOnClickListener(x -> ((Runnable) o[2]).run()); bottomBar.addView(c, lp(0, px(58), 1));
            if ((Integer) o[0] == R.drawable.ic_snip) tools.put(Pv.SNIP, im); if ((Integer) o[0] == R.drawable.ic_mark) dot(im, "rub");
        }
        v.addView(bottomBar, lp(FULL, px(60), 0));
        return v;
    }
    private void line(LinearLayout v) { View l = new View(this); l.setBackgroundColor(k.line); v.addView(l, lp(FULL, Math.max(1, px(1)), 0)); }

    private LinearLayout buildMarks() {
        LinearLayout v = row(true); v.setVisibility(View.GONE); v.setPadding(0, px(4), 0, px(6));
        HorizontalScrollView s = new HorizontalScrollView(this); s.setHorizontalScrollBarEnabled(false); LinearLayout r = row(false); r.setPadding(px(8), 0, px(8), 0); s.addView(r); v.addView(s);
        Object[][] o = {{Pv.PEN, R.drawable.ic_pen, T("Pen", "قلم")}, {Pv.HL, R.drawable.ic_hl, T("Highlight", "هايلايت")}, {Pv.MARKER, R.drawable.ic_marker, T("Marker", "ماركر")}, {Pv.RUB, R.drawable.ic_erase, T("Eraser", "استيكة")}, {Pv.TEXT, R.drawable.ic_text, T("Text", "كتابة")}, {Pv.CLOUD, R.drawable.ic_cloud, T("Cloud", "سحابة")}, {Pv.ARROW, R.drawable.ic_arrow, T("Arrow", "سهم")},
            {Pv.RECT, R.drawable.ic_rect, T("Box", "مربع")}, {Pv.OVAL, R.drawable.ic_oval, T("Circle", "دايرة")}, {Pv.LINE, R.drawable.ic_line, T("Line", "خط")}, {Pv.NOTE, R.drawable.ic_note, T("Note", "ملاحظة")}, {Pv.SIGN, R.drawable.ic_sign, T("Sign", "توقيع")},
            {Pv.UNDER, R.drawable.ic_underline, T("Underline", "خط تحت")}, {Pv.STRIKE, R.drawable.ic_strike, T("Strike", "شطب")}};
        for (Object[] a : o) {
            LinearLayout c = row(true); c.setGravity(Gravity.CENTER); int id = (Integer) a[0];
            ImageButton im = icon((Integer) a[1], (String) a[2], x -> { if (id == Pv.RUB) used("rub"); if (id == Pv.SIGN && (pv.tool == Pv.SIGN || set.getString("sign", "").isEmpty())) pad(); tool(id); });
            c.addView(im, lp(px(48), px(40), 0)); TextView t = label((String) a[2], 11, k.dim, false); t.setGravity(Gravity.CENTER); c.addView(t); c.setOnClickListener(x -> im.performClick()); c.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO); r.addView(c, lp(px(60), WRAP, 0)); tools.put(id, im); if (id == Pv.RUB) dot(im, "rub");
        }
        LinearLayout q = row(false); q.setPadding(px(8), px(2), px(4), 0); v.addView(q, lp(FULL, px(48), 0));
        colors = row(false); q.addView(colors, lp(0, WRAP, 1)); paintColors();
        ends(q);
        return v;
    }
    private void back(LinearLayout q) {
        ImageButton u = icon(R.drawable.ic_undo, T("Undo", "تراجع"), x -> { if (book != null) { let(); book.undo(true); } }), r = icon(R.drawable.ic_redo, T("Redo", "إعادة"), x -> { if (book != null) { let(); book.undo(false); } });
        q.addView(u); q.addView(r); undoBs.add(u); redoBs.add(r);
    }
    private void let() { if (pv.grab != null) { pv.grab = null; bar(null); pv.invalidate(); } }
    private void ends(LinearLayout q) { back(q); q.addView(icon(R.drawable.ic_check, T("Done", "تمام"), x -> endMarks())); }
    // ---- changing the page itself -------------------------------------------------------
    private LinearLayout buildEdits() {
        LinearLayout v = row(true); v.setVisibility(View.GONE); v.setPadding(0, px(4), 0, px(6)); LinearLayout r = row(false); v.addView(r, lp(FULL, WRAP, 0));
        Object[][] o = {{Pv.EDIT, R.drawable.ic_edit, T("Text", "الكلام")}, {Pv.MOVE, R.drawable.ic_move, T("Move", "حرّك")}, {Pv.ERASE, R.drawable.ic_wipe, T("Erase", "امسح")}, {-1, R.drawable.ic_image, T("Picture", "صورة")}, {Pv.MEASURE, R.drawable.ic_measure, T("Measure", "قياس")}, {Pv.CROP, R.drawable.ic_crop, T("Trim", "قص الورقة")}};
        for (Object[] a : o) {
            LinearLayout c = row(true); c.setGravity(Gravity.CENTER); int id = (Integer) a[0]; ImageButton im = icon((Integer) a[1], (String) a[2], x -> { if (id < 0) pickPhoto(); else tool(id); });
            c.addView(im, lp(px(48), px(40), 0)); TextView t = label((String) a[2], 11, k.dim, false); t.setGravity(Gravity.CENTER); t.setSingleLine(); c.addView(t); c.setOnClickListener(x -> im.performClick()); c.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO); r.addView(c, lp(0, WRAP, 1)); if (id > 0) tools.put(id, im);
        }
        LinearLayout q = row(false); q.setPaddingRelative(px(14), px(2), px(4), 0); v.addView(q, lp(FULL, px(48), 0)); hint = row(false); q.addView(hint, lp(0, WRAP, 1)); ends(q);
        return v;
    }
    private void hint(int t) {
        hint.removeAllViews();
        if (t == Pv.MEASURE) {
            TextView a = chip(T("Scale 1:", "المقياس 1:") + (pv.ratio == Math.round(pv.ratio) ? "" + Math.round(pv.ratio) : "" + pv.ratio), k.accent, () -> {
                EditText e = field("100"); e.setInputType(InputType.TYPE_CLASS_NUMBER | InputType.TYPE_NUMBER_FLAG_DECIMAL); e.setText(pv.ratio == Math.round(pv.ratio) ? "" + Math.round(pv.ratio) : "" + pv.ratio); e.selectAll();
                form(T("The drawing's scale, 1 to", "مقياس اللوحة، 1 إلى"), e, T("OK", "تمام"), () -> { try { float n = Float.parseFloat(e.getText().toString()); if (n > 0 && n < 1e7) { pv.ratio = n; set.edit().putFloat("ratio", n).apply(); hint(t); pv.invalidate(); } } catch (NumberFormatException x) { /* as it was */ } }); e.requestFocus();
            }); a.setPadding(px(8), px(8), px(8), px(8)); hint.addView(a);
            TextView b = chip(T("Clear", "امسح القياسات"), k.dim, () -> { pv.rules.clear(); pv.invalidate(); }); b.setPadding(px(8), px(8), px(8), px(8)); hint.addView(b); return;
        }
        String m = t == Pv.EDIT ? T("Tap the line you want to change", "دوس على السطر اللي عايز تغيّره") : t == Pv.MOVE ? T("Tap a thing or draw a box, then drag it", "دوس على الحاجة أو ارسم حواليها، وبعدين اسحبها") : t == Pv.ERASE ? T("Draw a box over what should go", "ارسم مربع على اللي عايز تمسحه") : t == Pv.CROP ? T("Draw a box around what should stay", "ارسم مربع حوالين اللي هيفضل") : "";
        TextView l = label(m, 13, k.dim, false); l.setMaxLines(2); hint.addView(l);
    }
    /** A change to the page itself; heavy sheets take a moment, and then it says so. */
    private void deep(int page, Book.Deep e, Runnable done, Runnable not) {
        final AlertDialog[] w = {null}; Runnable slow = () -> w[0] = busy(T("One moment…", "لحظة…")); h.postDelayed(slow, 600); Runnable end = () -> { h.removeCallbacks(slow); if (w[0] != null) w[0].dismiss(); };
        book.content(page, e, () -> { end.run(); if (done != null) done.run(); }, x -> {
            end.run(); pv.waits.clear(); pv.invalidate(); if (not != null) not.run();
            if (x instanceof Edits.Nothing) say(T("There is nothing here to change", "مفيش حاجة هنا تتغيّر")); else bad(T("That did not work", "ما نفعتش"), x);
        });
    }
    private void retype(int page, PointF at) {
        final Book b = book;
        b.lines(page, l -> {
            if (b != book) return;
            Edits.Line best = null; float near = pv.points(page, 12);
            for (Edits.Line q : l) { float dx = Math.max(0, Math.max(q.box.left - at.x, at.x - q.box.right)), dy = Math.max(0, Math.max(q.box.top - at.y, at.y - q.box.bottom)), d = Math.max(dx, dy); if (d < near) { near = d; best = q; } }
            if (best == null) { say(T("No text here. In a scanned page the words are a picture", "مفيش كلام هنا. لو الصفحة متصوّرة يبقى الكلام صورة")); return; }
            final Edits.Line q = best; final String was = q.text(); final float s0 = q.size(); int c0 = 0xFF000000; for (Edits.Char c : q.chars) if (c.c > 32) { c0 = c.argb | 0xFF000000; break; }
            final float[] size = {s0}; final int[] col = {c0}; final int first = c0;
            EditText e = field(""); e.setText(was); e.setSelection(e.length()); e.setMaxLines(4);
            LinearLayout v = row(true), z = row(false); v.addView(e, lp(FULL, WRAP, 0)); z.setPadding(0, px(8), 0, 0); v.addView(z);
            TextView n = label("", 15, k.text, true); n.setGravity(Gravity.CENTER); Runnable show = () -> n.setText(String.format(Locale.US, "%.1f", size[0]).replace(".0", ""));
            z.addView(icon(R.drawable.ic_minus, T("Smaller", "أصغر"), x -> { size[0] = Math.max(1, size[0] - Math.max(.5f, Math.round(size[0] * .16f) / 2f)); show.run(); })); z.addView(n, lp(px(44), WRAP, 0)); z.addView(icon(R.drawable.ic_plus, T("Bigger", "أكبر"), x -> { size[0] += Math.max(.5f, Math.round(size[0] * .16f) / 2f); show.run(); })); show.run();
            z.addView(dots(col, first), lp(0, px(44), 1));
            Dialog[] d = {null}; TextView del = chip(T("Delete this line", "امسح السطر ده"), k.danger, () -> { d[0].dismiss(); deep(page, x -> Edits.retype(b.now(), page, x, q, "", s0, first), null, null); }); del.setPadding(px(4), px(8), px(4), px(4)); v.addView(del, lp(WRAP, WRAP, 0));
            d[0] = box(T("Change the text", "عدّل الكلام"), v, T("Save", "احفظ"), () -> {
                String s = e.getText().toString().replace('\n', ' ').trim(); if (s.equals(was) && size[0] == s0 && col[0] == first) return;
                deep(page, x -> Edits.retype(b.now(), page, x, q, s, size[0], col[0]), null, null);
            }, T("Cancel", "إلغاء"), null, true); e.requestFocus();
        });
    }
    private View dots(int[] col, int first) {
        LinearLayout r = row(false); List<Integer> l = new ArrayList<>(); l.add(first); for (int c : COLORS) if (c != first && c != COLORS[1]) l.add(c); Runnable[] paint = {null};
        paint[0] = () -> { r.removeAllViews(); for (int c : l) { View d = new View(this); GradientDrawable g = round(c, 20); boolean on = c == col[0]; g.setStroke(px(on ? 3 : 1), on ? k.text : k.line); d.setBackground(g); FrameLayout f = new FrameLayout(this); f.addView(d, new FrameLayout.LayoutParams(px(on ? 26 : 20), px(on ? 26 : 20), Gravity.CENTER)); f.setContentDescription(T("Colour", "لون")); f.setOnClickListener(x -> { col[0] = c; paint[0].run(); }); r.addView(f, lp(0, px(44), 1)); } };
        paint[0].run(); return r;
    }
    @Override public void grabbed(Pv.Grab g) {
        if (g == null) { bar(null); return; }
        final Book b = book; LinearLayout r = row(false); r.setBackground(round(k.card, 16));
        r.addView(chip(T("Copy", "نسخة تانية"), k.text, () -> {
            if (g.busy) return; Book.Sheet s = b.sheets[g.page]; float d = pv.points(g.page, 16); RectF f = new RectF(g.from), t = new RectF(f); t.offset(f.right + d < s.x0 + s.w ? d : -d, f.bottom + d < s.y0 + s.h ? d : -d);
            g.busy = true; g.to = new RectF(t); pv.invalidate(); deep(g.page, x -> Edits.take(b.now(), g.page, x, f, t, g.kind, true), () -> { g.from = new RectF(t); g.busy = false; pv.ghost(g); pv.invalidate(); }, () -> { g.to = new RectF(f); g.busy = false; pv.invalidate(); });
        }));
        r.addView(chip(T("Delete", "امسح"), k.danger, () -> { if (g.busy) return; g.busy = true; RectF f = new RectF(g.from); deep(g.page, x -> Edits.take(b.now(), g.page, x, f, null, g.kind, false), () -> { if (pv.grab == g) let(); }, () -> { if (pv.grab == g) let(); }); }));
        bar(r);
    }
    @Override public void shifted(Pv.Grab g) {
        final Book b = book; final RectF f = new RectF(g.from), t = new RectF(g.to);
        deep(g.page, x -> Edits.take(b.now(), g.page, x, f, t, g.kind, false), () -> { g.from = new RectF(t); g.busy = false; pv.invalidate(); }, () -> { if (pv.grab == g) let(); });
    }
    @Override public void boxed(int t, int page, RectF q) {
        if (!can()) return; final Book b = book;
        if (t == Pv.ERASE) deep(page, x -> Edits.erase(b.now(), page, x, q), null, null);
        else sheet(T("Cut the page to this box?", "تقص الورقة على المربع ده؟"), null, new Object[][]{{R.drawable.ic_page, T("This page", "الصفحة دي بس"), (Runnable) () -> { b.crop(page, q, false, null); tool(Pv.NONE); }}, {R.drawable.ic_pages, T("All pages", "كل الصفحات"), (Runnable) () -> { b.crop(page, q, true, null); tool(Pv.NONE); }}, {R.drawable.ic_close, T("Cancel", "إلغاء"), (Runnable) () -> {}}});
    }
    @Override public void fill(Book.Field f) {
        final Book b = book;
        if (f.kind == 2) { b.fill(f, ""); return; }
        if (f.kind == 3) { if (f.options == null) return; Object[][] o = new Object[f.options.length][]; for (int i = 0; i < o.length; i++) { final String v = f.options[i]; o[i] = new Object[]{v.equals(f.text) ? R.drawable.ic_check : R.drawable.ic_line, v, (Runnable) () -> b.fill(f, v)}; } sheet(T("Choose", "اختار"), null, o); return; }
        EditText e = field(T("Write here", "اكتب هنا")); e.setText(f.text); e.setSelection(e.length()); if (f.many) e.setMinLines(3); else e.setInputType(InputType.TYPE_CLASS_TEXT);
        form(T("Fill in", "املا الخانة"), e, T("OK", "تمام"), () -> b.fill(f, e.getText().toString())); e.requestFocus();
    }

    // ---- a photo on the page ------------------------------------------------------------
    private void pickPhoto() { if (!can()) return; tool(Pv.EDIT); Intent i = new Intent(Intent.ACTION_GET_CONTENT); i.addCategory(Intent.CATEGORY_OPENABLE); i.setType("image/*"); go(i, 5); }
    private void go(Intent i, int q) { try { startActivityForResult(i, q); } catch (ActivityNotFoundException e) { bad(T("No file picker on this phone", "مفيش برنامج ملفات على الموبايل"), e); } }
    /** Any picture the phone can read, turned the right way up, as JPEG, or PNG where one can see through it. */
    private byte[] photo(Uri u, int most, int[] size) throws IOException {
        Bitmap b = ImageDecoder.decodeBitmap(ImageDecoder.createSource(getContentResolver(), u), (d, f, s) -> { d.setAllocator(ImageDecoder.ALLOCATOR_SOFTWARE); int w = f.getSize().getWidth(), z = f.getSize().getHeight(); float g = Math.min(1, (float) most / Math.max(w, z)); if (g < 1) d.setTargetSize(Math.max(1, Math.round(w * g)), Math.max(1, Math.round(z * g))); });
        size[0] = b.getWidth(); size[1] = b.getHeight(); boolean clear = false;
        if (b.hasAlpha()) { int[] row = new int[b.getWidth()]; for (int y = 0; y < b.getHeight() && !clear; y += 3) { b.getPixels(row, 0, row.length, 0, y, row.length, 1); for (int c : row) if (c >>> 24 < 250) { clear = true; break; } } }
        ByteArrayOutputStream o = new ByteArrayOutputStream(); b.compress(clear ? Bitmap.CompressFormat.PNG : Bitmap.CompressFormat.JPEG, 90, o); b.recycle(); return o.toByteArray();
    }
    private void onPhoto(Uri u) {
        final Book b = book; if (b == null) return; final int page = pv.page(); AlertDialog w = busy(T("One moment…", "لحظة…"));
        new Thread(() -> {
            try {
                int[] z = {1, 1}; byte[] a = photo(u, 2600, z);
                h.post(() -> {
                    w.dismiss(); if (b != book) return;
                    Book.Sheet s = b.sheets[page]; float wide = s.w * .45f, high = wide * z[1] / z[0]; if (high > s.h * .5f) { wide *= s.h * .5f / high; high = s.h * .5f; }
                    PointF c = pv.middle(page); float x = Math.max(s.x0, Math.min(c.x - wide / 2, s.x0 + s.w - wide)), y = Math.max(s.y0, Math.min(c.y - high / 2, s.y0 + s.h - high)); RectF q = new RectF(x, y, x + wide, y + high);
                    String st = String.format(Locale.US, "q %.3f 0 0 %.3f 0 0 cm /I Do Q", wide, high);
                    b.stamp(page, q, st.getBytes(), wide, high, "", a, () -> { tool(Pv.NONE); pv.find(page, new PointF(q.centerX(), q.centerY())); say(T("Drag it to move it, pull the corner or a side to resize it", "اسحبها تحرّكها، وشد الركن أو الجنب يكبّرها ويصغّرها")); });
                });
            } catch (Throwable e) { h.post(() -> { w.dismiss(); bad(T("This picture could not be read", "الصورة دي ما اتقرتش"), e); }); }
        }).start();
    }
    private LinearLayout colors;
    private void paintColors() {
        colors.removeAllViews();
        if (pv.tool == Pv.RUB) { TextView t = label(T("Rub over the bit to remove", "عدّي على الحتة اللي عايز تمسحها"), 14, k.dim, false); t.setPadding(px(8), 0, px(8), 0); colors.addView(t, lp(0, WRAP, 1)); }
        else for (int c : COLORS) {
            View d = new View(this); GradientDrawable g = round(c, 20); g.setStroke(px(c == pv.color ? 3 : 1), c == pv.color ? k.text : k.line); d.setBackground(g);
            FrameLayout f = new FrameLayout(this); int n = px(c == pv.color ? 28 : 22); f.addView(d, new FrameLayout.LayoutParams(n, n, Gravity.CENTER)); f.setContentDescription(T("Colour", "لون")); f.setOnClickListener(x -> { pv.color = c; paintColors(); }); colors.addView(f, lp(0, px(44), 1));
        }
        FrameLayout w = new FrameLayout(this); View d = new View(this); int i = 0; for (int j = 0; j < 3; j++) if (WIDTHS[j] == pv.width) i = j; final int at = i;
        boolean ring = pv.tool == Pv.RUB; int n0 = px(new int[]{10, 17, 26}[at]);
        if (ring) { GradientDrawable g = round(0, 40); g.setStroke(px(2), k.text); d.setBackground(g); } else d.setBackground(round(k.text, 8));
        w.addView(d, new FrameLayout.LayoutParams(ring ? n0 : px(24), ring ? n0 : px(new int[]{2, 5, 9}[at]), Gravity.CENTER)); w.setContentDescription(ring ? T("Eraser size", "حجم الاستيكة") : T("Thickness", "السُمك")); w.setOnClickListener(x -> { pv.width = WIDTHS[(at + 1) % 3]; paintColors(); }); colors.addView(w, lp(px(40), px(44), 0));
    }
    private void endMarks() { marks.setVisibility(View.GONE); edits.setVisibility(View.GONE); bottomBar.setVisibility(View.VISIBLE); tool(Pv.NONE); }
    private final int[] own = {0xFFE53935, COLORS[2]};      // the pens have their colour, the highlighters theirs
    private void tool(int t) {
        int was = pv.tool == Pv.HL || pv.tool == Pv.MARKER ? 1 : 0, now = t == Pv.HL || t == Pv.MARKER ? 1 : 0;
        if (was != now) { own[was] = pv.color; pv.color = own[now]; } boolean fresh = was != now || (pv.tool == Pv.RUB) != (t == Pv.RUB);
        pv.tool = t; if (fresh) paintColors(); pv.hit = null; pv.grab = null; if (pv.sel != null) pv.unselect(); picked(null);
        for (Map.Entry<Integer, ImageButton> e : tools.entrySet()) { boolean on = e.getKey() == t; e.getValue().setColorFilter(on ? k.on : k.text); e.getValue().setBackground(on ? round(k.accent, 12) : e.getKey() == Pv.SNIP ? null : press(null, 12)); }
        boolean m = t != Pv.NONE && t < Pv.SNIP || t == Pv.MARKER || t == Pv.RUB, d = t > Pv.SNIP && !m;
        marks.setVisibility(m ? View.VISIBLE : View.GONE); edits.setVisibility(d ? View.VISIBLE : View.GONE); if (d) hint(t); if (!reading) bottomBar.setVisibility(m || d ? View.GONE : View.VISIBLE);
        pv.invalidate();
    }
    private void refresh() {
        if (book == null) return;
        saveB.setVisibility(book.dirty ? View.VISIBLE : View.GONE); saveB.setColorFilter(k.accent);
        for (ImageButton b : undoBs) b.setAlpha(book.canUndo ? 1 : .3f); for (ImageButton b : redoBs) b.setAlpha(book.canRedo ? 1 : .3f);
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
            a.setColor(c); a.setFlags(PDFAnnotation.IS_PRINT); book.finish(a);
        }, null);
    }
    @Override public void drawn(int t, int page, List<PointF> m, float w) {
        if (!can()) return;
        float[] c = rgb(pv.color); PointF a0 = m.get(0), b0 = m.get(m.size() - 1);
        book.edit(page, p -> {
            PDFAnnotation a = p.createAnnotation(t == Pv.PEN || t == Pv.MARKER ? PDFAnnotation.TYPE_INK : t == Pv.OVAL ? PDFAnnotation.TYPE_CIRCLE : t == Pv.LINE || t == Pv.ARROW ? PDFAnnotation.TYPE_LINE : PDFAnnotation.TYPE_SQUARE);
            if (t == Pv.MARKER) a.getObject().put("Subj", "Marker");
            if (t == Pv.PEN || t == Pv.MARKER) { com.artifex.mupdf.fitz.Point[] q = new com.artifex.mupdf.fitz.Point[m.size()]; for (int i = 0; i < q.length; i++) q[i] = new com.artifex.mupdf.fitz.Point(m.get(i).x, m.get(i).y); a.addInkList(q); }
            else if (t == Pv.LINE || t == Pv.ARROW) { a.setLine(new com.artifex.mupdf.fitz.Point(a0.x, a0.y), new com.artifex.mupdf.fitz.Point(b0.x, b0.y)); if (t == Pv.ARROW) a.setLineEndingStyles(PDFAnnotation.LINE_ENDING_NONE, PDFAnnotation.LINE_ENDING_OPEN_ARROW); }
            else a.setRect(new com.artifex.mupdf.fitz.Rect(Math.min(a0.x, b0.x), Math.min(a0.y, b0.y), Math.max(a0.x, b0.x), Math.max(a0.y, b0.y)));
            if (t == Pv.CLOUD) { a.setBorderEffect(PDFAnnotation.BORDER_EFFECT_CLOUDY); a.setBorderEffectIntensity(Math.max(1, w)); }
            a.setColor(c); a.setBorderWidth(w); a.setFlags(PDFAnnotation.IS_PRINT); book.finish(a);
        }, null);
    }
    private boolean told;
    @Override public void rubbed(int page, List<PointF> way, float radius) {
        if (!can()) return;
        book.rub(page, way, radius, hit -> { if (hit) return; pv.missed(page); if (!told) { told = true; say(T("The eraser takes away what you drew. For the page itself: Edit, then Erase", "الاستيكة بتمسح اللي رسمته إنت. للصفحة نفسها: عدّل، وبعدها امسح")); } });
    }
    private boolean can() { if (book != null && book.editable) return true; say(T("This file can only be read", "الملف ده للقراءة بس")); pv.waits.clear(); pv.invalidate(); return false; }

    @Override public void placed(int t, int page, PointF at) {
        if (!can()) return;
        if (t == Pv.EDIT) { retype(page, at); return; }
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
        String n = clean(name.replaceAll("(?i)\\.pdf$", "")) + (snip ? "_snip_" : "_p" + (page + 1) + "_") + (snip ? android.text.format.DateFormat.format("HHmmss", new Date()) : dpi) + ".png";
        File f = new File(Files.dir(this), n); Far w = new Far(T("Making the picture…", "بيعمل الصورة…"));
        try { book.pace = x -> w.at(x); book.stop = false; book.picture(page, r, dpi, new FileOutputStream(f), s -> {
            w.end(); if (snip) tool(Pv.NONE);
            showPicture(f, s[0] + " × " + s[1] + "  ·  " + dpi + " dpi");
        }, e -> { w.end(); f.delete(); if (!(e instanceof InterruptedException)) bad(T("The picture was not made", "الصورة ما اتعملتش"), e); }); } catch (IOException e) { w.end(); bad(T("The picture was not made", "الصورة ما اتعملتش"), e); }
    }
    /** Every page as a picture, straight into Photos, one after the other. */
    private void pictures(int dpi) {
        final Book b = book; final int n = b.sheets.length; final Far w = new Far(""); final int[] i = {0}; final Runnable[] next = {null}; b.stop = false;
        Book.Got<Throwable> bad = e -> { w.end(); if (e instanceof InterruptedException) say(T("Stopped. In Photos: ", "وقف. اللي اتحفظ في الصور: ") + i[0]); else bad(T("The picture was not made", "الصورة ما اتعملتش"), e); };
        next[0] = () -> {
            if (b != book) { w.end(); return; }
            if (i[0] >= n) { w.end(); say(T(n + " pictures are in Photos, folder Waraqa", "اتحفظت " + n + " صورة في الصور، فولدر Waraqa")); return; }
            final int p = i[0]; w.say(T("Picture ", "صورة ") + (p + 1) + " / " + n); b.pace = x -> w.at((p + x) / n);
            File f = new File(Files.dir(this), clean(name.replaceAll("(?i)\\.pdf$", "")) + String.format(Locale.US, "_p%03d_%d.png", p + 1, dpi));
            try { b.picture(p, null, dpi, new FileOutputStream(f), s -> new Thread(() -> { Throwable t = null; try { store(f); } catch (Exception e) { t = e; } f.delete(); final Throwable x = t; h.post(() -> { if (x != null) bad.got(x); else { i[0]++; if (b.stop) bad.got(new InterruptedException()); else next[0].run(); } }); }).start(), e -> { f.delete(); bad.got(e); }); } catch (IOException e) { bad.got(e); }
        };
        next[0].run();
    }
    /** How far a long job is, with a way out. */
    private final class Far {
        private final Dialog d = new Dialog(Main.this); private final TextView t; private final ProgressBar p; private final Book b = book;
        Far(String s) {
            d.requestWindowFeature(Window.FEATURE_NO_TITLE); d.setCancelable(false); LinearLayout v = row(true); v.setPadding(px(20), px(18), px(20), px(10)); v.setBackground(round(k.card, 20)); v.setLayoutDirection(root.getLayoutDirection());
            t = label(s, 16, k.text, false); v.addView(t); p = new ProgressBar(Main.this, null, android.R.attr.progressBarStyleHorizontal); p.setMax(1000); p.setProgressTintList(android.content.res.ColorStateList.valueOf(k.accent)); v.addView(p, lp(FULL, px(28), 0));
            LinearLayout e = row(false); e.setGravity(Gravity.END); e.addView(chip(T("Stop", "وقّف"), k.dim, () -> b.stop = true)); v.addView(e); d.setContentView(v); show(d, Gravity.CENTER);
        }
        void at(float x) { p.setProgress(Math.round(x * 1000)); }
        void say(String s) { t.setText(s); }
        void end() { b.pace = null; d.dismiss(); }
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
    private void store(File f) throws Exception {
        ContentValues c = new ContentValues();
        c.put(MediaStore.Images.Media.DISPLAY_NAME, f.getName()); c.put(MediaStore.Images.Media.MIME_TYPE, "image/png"); c.put(MediaStore.Images.Media.RELATIVE_PATH, "Pictures/Waraqa");
        Uri u = getContentResolver().insert(MediaStore.Images.Media.EXTERNAL_CONTENT_URI, c); if (u == null) throw new IOException("photos");
        try { copy(new FileInputStream(f), getContentResolver().openOutputStream(u)); } catch (Exception e) { getContentResolver().delete(u, null, null); throw e; }
    }
    private void gallery(File f) {
        new Thread(() -> {
            String m;
            try { store(f); m = T("Saved in Photos, folder Waraqa", "اتحفظت في الصور، فولدر Waraqa"); } catch (Exception e) { android.util.Log.e("waraqa", "gallery", e); m = T("Not saved", "ما اتحفظتش"); }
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
        try { copy(new FileInputStream(f), new FileOutputStream(c)); File keep = local; local = c; remember(u, name, c); if (keep != null && !keep.equals(c) && !keep.equals(book.base())) keep.delete(); } catch (IOException e) { /* the saved file itself is fine */ }
        refresh(); say(T("Saved: ", "اتحفظ: ") + name);
        if (afterSave != null) { Runnable r = afterSave; afterSave = null; r.run(); }
    }
    @Override protected void onActivityResult(int q, int r, Intent d) {
        super.onActivityResult(q, r, d);
        if (q == 4 && r == RESULT_OK && d != null) { List<Uri> l = new ArrayList<>(); if (d.getClipData() != null) for (int i = 0; i < d.getClipData().getItemCount(); i++) l.add(d.getClipData().getItemAt(i).getUri()); else if (d.getData() != null) l.add(d.getData()); insert(l); return; }
        if (r != RESULT_OK || d == null || d.getData() == null) { if (q == 2 || q == 3) { afterSave = null; toStore = null; } return; }
        Uri u = d.getData();
        if (q == 5) onPhoto(u);
        if (q == 3 && toStore != null) { File f = toStore; toStore = null; new Thread(() -> { Throwable t = null; try { copy(new FileInputStream(f), getContentResolver().openOutputStream(u, "wt")); } catch (Exception e) { t = e; } final Throwable x = t; h.post(() -> { if (x == null) say(T("Saved: ", "اتحفظ: ") + nameOf(u, "")); else bad(T("Not saved", "ما اتحفظش"), x); }); }).start(); }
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
        pv.play(false); if (book != null) book.close(); clearAdds(); pagesView.setVisibility(View.GONE); pv.rules.clear(); book = null; uri = null; local = null; reading = false; paper = set.getInt("paper", 0); pv.ruler = false; pv.tool = Pv.NONE; build();
    }
    @Override public void onBackPressed() {
        if (book == null) { finish(); return; }
        if (pagesView.getVisibility() == View.VISIBLE) { pagesView.setVisibility(View.GONE); return; }
        if (reading) { read(false); return; }
        if (findBar.getVisibility() == View.VISIBLE) { closeFind(); return; }
        if (pv.sel != null) { pv.unselect(); bar(null); return; }
        if (pv.hit != null) { pv.hit = null; bar(null); pv.invalidate(); return; }
        if (pv.grab != null) { let(); return; }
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
        tiles(name,
            new Object[]{T("File", "الملف"),
                new Object[]{R.drawable.ic_save, T("Save a copy", "احفظ نسخة"), (Runnable) () -> ready(this::saveAs)}, new Object[]{R.drawable.ic_print, T("Print", "طباعة"), (Runnable) this::print},
                new Object[]{R.drawable.ic_image, T("As pictures", "حوّله صور"), (Runnable) () -> asPictures(p)}, new Object[]{R.drawable.ic_words, T("As text", "الكلام لوحده"), (Runnable) this::asText},
                new Object[]{R.drawable.ic_lock, T("Password", "باسورد"), (Runnable) this::password}},
            new Object[]{T("Pages", "الصفحات"),
                new Object[]{R.drawable.ic_pages, T("Arrange pages", "رتّب الصفحات"), (Runnable) this::arrange}, new Object[]{R.drawable.ic_rotate, T("Turn this page", "لف الصفحة دي"), (Runnable) () -> { if (can()) book.rotate(p); }},
                new Object[]{R.drawable.ic_add, T("Add a file or photos", "ضيف ملف أو صور"), (Runnable) () -> addPages(p + 1)}, new Object[]{R.drawable.ic_trash, T("Delete this page", "امسح الصفحة دي"), (Runnable) () -> remove(new TreeSet<>(Collections.singleton(p)))},
                new Object[]{R.drawable.ic_number, T("Page numbers", "أرقام صفحات"), (Runnable) this::numbers}, new Object[]{R.drawable.ic_stamp, T("Watermark", "علامة مائية"), (Runnable) this::watermark},
                new Object[]{R.drawable.ic_flat, T("Fix comments in place", "ثبّت التعليقات"), (Runnable) () -> { if (can()) ask(T("Make comments part of the page?", "تثبّت التعليقات في الصفحة؟"), T("Nobody can move or delete them after that.", "بعدها محدش يقدر يحرّكها ولا يمسحها."), T("Yes", "ثبّتها"), () -> book.flatten(() -> say(T("Done", "تمام"))), T("No", "لأ"), null); }}},
            new Object[]{T("Look", "العرض"),
                new Object[]{R.drawable.ic_views, T("Page layout", "شكل العرض"), (Runnable) this::views}, new Object[]{R.drawable.ic_moon, T("Page colour", "لون الصفحة"), (Runnable) this::colour},
                new Object[]{R.drawable.ic_page, T("Go to page", "روح لصفحة"), (Runnable) this::askPage}, new Object[]{R.drawable.ic_list, T("Contents", "الفهرس"), (Runnable) this::contents},
                new Object[]{R.drawable.ic_note, T("Comments", "التعليقات"), (Runnable) this::comments}, new Object[]{R.drawable.ic_undo, T("Undo", "تراجع"), (Runnable) () -> book.undo(true)}, new Object[]{R.drawable.ic_redo, T("Redo", "إعادة"), (Runnable) () -> book.undo(false)}});
    }
    private void colour() {
        String[] n = {T("White", "أبيض"), T("Warm", "مصفر مريح"), T("Grey", "رمادي هادي"), T("Night", "ليلي"), T("Black", "أسود")}; Object[][] o = new Object[5][];
        for (int i = 0; i < 5; i++) { final int q = i; o[i] = new Object[]{i == paper ? R.drawable.ic_check : R.drawable.ic_page, n[i], (Runnable) () -> { paper = q; set.edit().putInt("paper", q).apply(); build(); }}; }
        sheet(T("Page colour (screen only)", "لون الصفحة (على الشاشة بس)"), null, o);
    }
    private void views() {
        String[] n = {T("All pages under each other", "كل الصفحات تحت بعض"), T("One page at a time", "صفحة صفحة"), T("Two pages side by side", "صفحتين جنب بعض")}; int[] ic = {R.drawable.ic_all, R.drawable.ic_page, R.drawable.ic_views}; Object[][] o = new Object[3][];
        for (int i = 0; i < 3; i++) { final int q = i; o[i] = new Object[]{i == pv.mode ? R.drawable.ic_check : ic[i], n[i], (Runnable) () -> { set.edit().putInt("mode", q).apply(); pv.mode(q); refresh(); }}; }
        sheet(T("Page layout", "شكل العرض"), null, o);
    }
    private void asPictures(int p) {
        final int[] which = {0}, dpi = {1}; final int[] d = {150, 300, 600, 1200}; LinearLayout v = row(true);
        if (book.sheets.length > 1) v.addView(choice(which, T("This page", "الصفحة دي"), T("All pages", "كل الصفحات"))); v.addView(choice(dpi, "150", "300", "600", "1200")); v.addView(label(T("A bigger number is sharper and a bigger picture", "الرقم الأكبر أوضح، وحجم الصورة أكبر"), 13, k.dim, false));
        box(T("As pictures", "حوّله صور"), v, T("Make", "اعملها"), () -> { if (which[0] == 0) picture(p, null, d[dpi[0]], false); else pictures(d[dpi[0]]); }, T("Cancel", "إلغاء"), null, false);
    }
    private void asText() {
        AlertDialog w = busy(T("One moment…", "لحظة…")); File f = new File(Files.dir(this), clean(name.replaceAll("(?i)\\.pdf$", "")) + ".txt");
        book.words(f, x -> { w.dismiss(); if (blank(f)) { say(T("This file holds no text, only pictures", "الملف ده مفيهوش كلام، كله صور")); return; }
            sheet(f.getName(), null, new Object[][]{{R.drawable.ic_share, T("Send", "إرسال"), (Runnable) () -> send(f, "text/plain")}, {R.drawable.ic_save, T("Save on the phone", "احفظه على الموبايل"), (Runnable) () -> keep(f, "text/plain")}}); }, e -> { w.dismiss(); bad(T("That did not work", "ما نفعتش"), e); });
    }
    private static boolean blank(File f) { try (Reader r = new InputStreamReader(new FileInputStream(f), "UTF-8")) { int c; while ((c = r.read()) >= 0) if (!Character.isWhitespace(c) && c != 0xFFFD) return false; } catch (IOException e) { /* nothing */ } return true; }
    /** Puts a finished file where the user wants it; the open file stays open. */
    private void keep(File f, String type) { toStore = f; Intent i = new Intent(Intent.ACTION_CREATE_DOCUMENT); i.addCategory(Intent.CATEGORY_OPENABLE); i.setType(type); i.putExtra(Intent.EXTRA_TITLE, f.getName()); go(i, 3); }
    private void password() {
        if (!can()) return; final Book b = book; EditText e = field(T("New password", "الباسورد الجديد")); e.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD);
        LinearLayout v = row(true); v.addView(e, lp(FULL, WRAP, 0)); TextView t = label(T("Write it down: a forgotten password cannot be brought back.", "اكتبه عندك: لو نسيته محدش يقدر يرجّعه."), 13, k.dim, false); t.setPadding(0, px(8), 0, 0); v.addView(t); final Dialog[] d = {null};
        if (b.locked()) { TextView x = chip(T("Take the password off", "شيل الباسورد"), k.danger, () -> { d[0].dismiss(); b.lock = ""; b.dirty = true; refresh(); say(T("It goes when you save", "هيتشال لما تحفظ")); save(null); }); x.setPadding(px(4), px(10), px(4), px(4)); v.addView(x, lp(WRAP, WRAP, 0)); }
        d[0] = box(T("Lock the file with a password", "اقفل الملف بباسورد"), v, T("Lock and save", "اقفله واحفظ"), () -> {
            String s = e.getText().toString(); if (s.isEmpty()) return;
            if (!s.matches("[\\x21-\\x7e&&[^,]]{1,100}")) { say(T("English letters and numbers only, no spaces or commas", "حروف إنجليزي وأرقام بس، من غير مسافات ولا فواصل")); password(); return; }
            b.lock = s; b.dirty = true; refresh(); save(null);
        }, T("Cancel", "إلغاء"), null, true); e.requestFocus();
    }
    private void numbers() {
        if (!can()) return; final int[] a = {0}, w = {0}; int n = book.sheets.length; LinearLayout v = row(true); v.addView(choice(a, "1", "1 / " + n, T("Page 1 of " + n, "صفحة 1 من " + n))); v.addView(choice(w, T("Bottom middle", "تحت في النص"), T("Bottom right", "تحت يمين"), T("Top", "فوق")));
        box(T("Page numbers", "أرقام الصفحات"), v, T("Add", "ضيف"), () -> book.stamp(new String[]{"{n}", "{n} / {total}", T("Page {n} of {total}", "صفحة {n} من {total}")}[a[0]], pv.points(0, 11), 0xFF222222, w[0] + 1, null), T("Cancel", "إلغاء"), null, false);
    }
    private void watermark() {
        if (!can()) return; EditText e = field(T("For example: DRAFT", "مثلا: مسودة")); e.setSingleLine(); final int[] c = {0xFFE53935}; LinearLayout v = row(true); v.addView(e, lp(FULL, WRAP, 0)); v.addView(dots(c, 0xFF7A8294), lp(FULL, px(50), 0)); c[0] = 0xFF7A8294;
        box(T("Faint words across every page", "كلمة خفيفة على كل الصفحات"), v, T("Add", "ضيف"), () -> { String s = e.getText().toString().replaceAll("[{}]", "").trim(); if (!s.isEmpty()) book.stamp(s, pv.points(0, 60), c[0], 0, null); }, T("Cancel", "إلغاء"), null, true); e.requestFocus();
    }
    private void contents() { final Book b = book; b.contents(l -> { if (b == book) list(T("Contents", "الفهرس"), l, false, T("This file has no contents list", "الملف ده مفيهوش فهرس")); }); }
    private void comments() { final Book b = book; b.comments(l -> { if (b == book) list(T("Comments", "التعليقات") + (l.isEmpty() ? "" : " (" + l.size() + ")"), l, true, T("There are no comments", "مفيش تعليقات")); }); }
    private void list(String head, List<Book.Item> l, boolean marks, String none) {
        if (l.isEmpty()) { say(none); return; }
        Dialog d = new Dialog(this); d.requestWindowFeature(Window.FEATURE_NO_TITLE); LinearLayout v = row(true); v.setPadding(px(12), px(16), px(12), px(10)); v.setBackground(round(k.card, 24)); v.setLayoutDirection(root.getLayoutDirection());
        TextView t = label(head, 15, k.dim, true); t.setPadding(px(8), 0, px(8), px(8)); v.addView(t); ListView w = new ListView(this); w.setDivider(null); w.setSelector(press(null, 12)); int high = getResources().getDisplayMetrics().heightPixels;
        w.setAdapter(new BaseAdapter() {
            @Override public int getCount() { return l.size(); }
            @Override public Object getItem(int i) { return l.get(i); }
            @Override public long getItemId(int i) { return i; }
            @Override public View getView(int i, View old, ViewGroup g) {
                Book.Item q = l.get(i); LinearLayout r = row(false); r.setPadding(px(10 + (marks ? 0 : Math.min(q.deep, 4) * 14)), px(11), px(10), px(11)); String s = q.text == null ? "" : q.text.trim(); if (marks) { String kind = kind(q.deep); s = s.isEmpty() ? kind : kind + ": " + s; }
                TextView a = label(s, 15.5f, k.text, false); a.setMaxLines(3); a.setEllipsize(TextUtils.TruncateAt.END); r.addView(a, lp(0, WRAP, 1)); if (q.page >= 0) { TextView n = label("" + (q.page + 1), 14, k.dim, true); n.setPadding(px(12), 0, 0, 0); r.addView(n); } return r;
            }
        });
        w.setOnItemClickListener((x, y, i, z) -> { Book.Item q = l.get(i); if (q.page < 0) return; d.dismiss(); if (q.box != null) { pv.showBox(q.page, q.box); pv.find(q.page, new PointF(q.box.centerX(), q.box.centerY())); } else pv.goTo(q.page, 0); });
        v.addView(w, lp(FULL, Math.min(high * 6 / 10, px(48) * l.size() + px(20)), 0)); d.setContentView(v); show(d, Gravity.BOTTOM);
    }
    private static String kind(int t) {
        switch (t) {
            case 0: return T("Note", "ملاحظة"); case 2: return T("Text", "كتابة"); case 3: return T("Line", "خط"); case 4: return T("Box", "مربع"); case 5: return T("Circle", "دايرة"); case 8: return T("Highlight", "هايلايت"); case 9: case 10: return T("Underline", "خط تحت"); case 11: return T("Strike", "شطب"); case 13: return T("Stamp", "كتابة أو صورة"); case 15: return T("Pen", "قلم"); default: return T("Mark", "علامة");
        }
    }

    // ---- all pages at once ---------------------------------------------------------------------------
    private View buildPages() {
        LinearLayout v = row(true); v.setBackgroundColor(k.bar); v.setClickable(true); v.setVisibility(View.GONE);
        LinearLayout a = row(false); a.setPadding(px(4), 0, px(4), 0); ImageButton x0 = icon(R.drawable.ic_back, T("Back", "رجوع"), x -> onBackPressed()); if (ar) x0.setScaleX(-1); a.addView(x0);
        chosen = label("", 15, k.text, true); chosen.setMaxLines(2); chosen.setPadding(px(4), 0, px(4), 0); a.addView(chosen, lp(0, WRAP, 1)); a.addView(icon(R.drawable.ic_all, T("Choose all", "اختار الكل"), x -> { if (grid.on.size() == book.sheets.length) grid.on.clear(); else for (int i = 0; i < book.sheets.length; i++) grid.on.add(i); grid.invalidate(); count(); })); back(a); v.addView(a, lp(FULL, px(54), 0)); line(v);
        grid = new Grid(this); grid.wear(k); v.addView(grid, lp(FULL, 0, 1)); line(v);
        grid.host = new Grid.Host() { public void chosen() { count(); } public void order(int[] to) { book.order(to, null); } public void open(int p) { } };
        LinearLayout r = row(false); v.addView(r, lp(FULL, px(66), 0));
        Object[][] o = {{R.drawable.ic_add, T("Add", "ضيف"), (Runnable) () -> addMenu()}, {R.drawable.ic_rotate, T("Turn", "لف"), (Runnable) () -> { if (some()) book.rotate(new TreeSet<>(grid.on)); }}, {R.drawable.ic_copy, T("Copy", "كرّر"), (Runnable) () -> { if (some()) { int i = grid.on.last(); if (grid.on.size() > 1) { say(T("Choose one page", "اختار صفحة واحدة")); return; } book.twice(i, null); } }},
            {R.drawable.ic_apart, T("New file", "ملف لوحده"), (Runnable) () -> { if (some()) apart(new ArrayList<>(grid.on)); }}, {R.drawable.ic_trash, T("Delete", "امسح"), (Runnable) () -> { if (some()) remove(new TreeSet<>(grid.on)); }}, {R.drawable.ic_page, T("Go to it", "روح لها"), (Runnable) () -> { if (some()) { pagesView.setVisibility(View.GONE); pv.goTo(grid.on.first(), 0); } }}};
        for (Object[] q : o) {
            LinearLayout c = row(true); c.setGravity(Gravity.CENTER); c.setBackground(press(null, 14)); ImageView im = new ImageView(this); im.setImageResource((Integer) q[0]); im.setColorFilter(k.text); c.addView(im, lp(px(25), px(25), 0)); TextView t = label((String) q[1], 12, k.text, true); t.setGravity(Gravity.CENTER); t.setPadding(0, px(3), 0, 0); t.setSingleLine(); c.addView(t); c.setContentDescription((String) q[1]);
            c.setOnClickListener(x -> ((Runnable) q[2]).run()); r.addView(c, lp(0, px(60), 1));
        }
        return v;
    }
    private boolean some() { if (!can()) return false; if (grid.on.isEmpty()) { say(T("Tap the pages you want first", "دوس الأول على الصفحات اللي عايزها")); return false; } return true; }
    private void arrange() { if (book == null) return; tool(Pv.NONE); grid.book = book; grid.on.clear(); pagesView.setVisibility(View.VISIBLE); count(); grid.post(() -> { if (book != null) grid.show(pv.page()); }); }
    private void count() { int n = grid.on.size(); chosen.setTextSize(n == 0 ? 13 : 16); chosen.setText(n == 0 ? T("Tap to choose. Press and pull to move", "دوس تختار. اضغط شوية واسحب تنقل") : T(n + " of " + book.sheets.length + " chosen", "مختار " + n + " من " + book.sheets.length)); }
    private void remove(TreeSet<Integer> l) {
        if (!can()) return; if (l.size() >= book.sheets.length) { say(T("One page at least must stay", "لازم تفضل صفحة واحدة على الأقل")); return; } final Book b = book;
        ask(l.size() == 1 ? T("Delete page ", "تمسح صفحة ") + (l.first() + 1) + T("?", "؟") : T("Delete " + l.size() + " pages?", "تمسح " + l.size() + " صفحات؟"), T((l.size() == 1 ? "Undo brings it back until" : "Undo brings them back until") + " you close the file.", "التراجع يرجّعها طول ما الملف مفتوح."), T("Delete", "امسح"), () -> { grid.on.clear(); b.delete(l); }, T("No", "لأ"), null);
    }
    private void apart(List<Integer> l) {
        File f = new File(Files.dir(this), clean(name.replaceAll("(?i)\\.pdf$", "")) + T(" - pages ", " - صفحات ") + (l.get(0) + 1) + (l.size() > 1 ? "-" + (l.get(l.size() - 1) + 1) : "") + ".pdf"); AlertDialog w = busy(T("Preparing the file…", "بيجهّز الملف…"));
        book.extract(l, f, x -> { w.dismiss(); sheet(f.getName(), null, new Object[][]{{R.drawable.ic_save, T("Save on the phone", "احفظه على الموبايل"), (Runnable) () -> keep(f, "application/pdf")}, {R.drawable.ic_share, T("Send", "إرسال"), (Runnable) () -> send(f, "application/pdf")}}); }, e -> { w.dismiss(); bad(T("That did not work", "ما نفعتش"), e); });
    }
    private void addMenu() {
        if (!can()) return; final int at = grid.on.isEmpty() ? book.sheets.length : grid.on.last() + 1; final Book b = book;
        sheet(at >= book.sheets.length ? T("Add at the end", "هيتضاف في الآخر") : T("Add after page ", "هيتضاف بعد صفحة ") + at, null, new Object[][]{{R.drawable.ic_add, T("A PDF file or photos", "ملف PDF أو صور"), (Runnable) () -> addPages(at)}, {R.drawable.ic_page, T("An empty page", "صفحة فاضية"), (Runnable) () -> b.blank(at, null)}});
    }
    private void addPages(int at) {
        if (!can()) return; insertAt = at; Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT); i.addCategory(Intent.CATEGORY_OPENABLE); i.setType("*/*"); i.putExtra(Intent.EXTRA_MIME_TYPES, new String[]{"application/pdf", "image/*"}); i.putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true); go(i, 4);
    }
    /** Files that were added stay until this one is closed: undo and redo read them again. */
    private File adds() { File d = new File(getCacheDir(), "add"); d.mkdirs(); return d; }
    private void clearAdds() { File[] l = adds().listFiles(); if (l != null) for (File f : l) f.delete(); }
    private void insert(List<Uri> l) {
        final Book b = book; if (b == null || l.isEmpty()) return; final int at = Math.min(insertAt, b.sheets.length); AlertDialog w = busy(T("Adding…", "بيضيف…"));
        new Thread(() -> {
            List<File> fs = new ArrayList<>(); Throwable t = null;
            try {
                for (Uri u : l) {
                    boolean pdf = "application/pdf".equals(getContentResolver().getType(u)); File f = new File(adds(), System.nanoTime() + (pdf ? ".pdf" : ".img"));
                    if (pdf) copy(getContentResolver().openInputStream(u), new FileOutputStream(f)); else try (OutputStream o = new FileOutputStream(f)) { o.write(photo(u, 3600, new int[2])); }
                    fs.add(f);
                }
            } catch (Throwable e) { t = e; }
            final Throwable x = t;
            h.post(() -> {
                if (x != null || b != book) { w.dismiss(); if (x != null) bad(T("This file could not be read", "الملف ده ما اتقراش"), x); return; }
                b.insert(fs, at, n -> { w.dismiss(); say(T("Pages added: ", "صفحات اتضافت: ") + n); if (pagesView.getVisibility() != View.VISIBLE) pv.goTo(at, 0); }, e -> { w.dismiss(); if (e instanceof SecurityException) say(T("That file has a password. Take it off first", "الملف ده عليه باسورد. شيله الأول")); else bad(T("This file could not be read", "الملف ده ما اتقراش"), e); });
            });
        }).start();
    }

    // ---- the tour, and what is new --------------------------------------------------------------------------
    private boolean newcomer; private Dialog touring;
    /** Once: the tour for someone new, what came since for someone who updated. */
    private void welcome() {
        String seen = set.getString("seen", Tour.FIRST); boolean first = newcomer; List<String[]> l = new ArrayList<>(); StringBuilder f = new StringBuilder(set.getString("fresh", ""));
        if (!first) for (int i = Tour.NEWS.length - 1; i >= 0; i--) { String[] n = Tour.NEWS[i]; if (newer(n[0], seen)) { l.add(Arrays.copyOfRange(n, 2, 7)); if (!n[1].isEmpty()) f.append(n[1]).append(' '); } }
        if (!set.contains("seen") || newer(VERSION, seen)) set.edit().putString("seen", VERSION).putString("fresh", f.toString()).remove("newcomer").apply(); else return;
        newcomer = false;
        if (first) tour(null); else if (!l.isEmpty()) { build(); tour(l); }
    }
    private void tour(List<String[]> news) {
        if (touring != null) touring.dismiss();
        final List<String[]> l = news == null ? Arrays.asList(Tour.ALL) : news; Skin was = k; k = Skin.of(0, night); final Skin in = k; final int[] at = {0};
        Dialog d = touring = new Dialog(this); d.requestWindowFeature(Window.FEATURE_NO_TITLE);
        LinearLayout v = row(true); v.setBackground(round(k.card, 24)); v.setClipToOutline(true); v.setLayoutDirection(root.getLayoutDirection());
        Tour pic = new Tour(this, k, ar); v.addView(pic, lp(FULL, WRAP, 0));
        TextView t = label("", 20, k.text, true), x = label("", 15.5f, k.dim, false); t.setPadding(px(20), px(16), px(20), px(4)); x.setPadding(px(20), 0, px(20), 0); x.setLines(4); v.addView(t); v.addView(x);
        LinearLayout dots = row(false); dots.setGravity(Gravity.CENTER); v.addView(dots, lp(FULL, px(18), 0));
        LinearLayout b = row(false); b.setPadding(px(10), px(6), px(14), px(12)); v.addView(b);
        TextView skip = chip(news == null ? T("Skip", "تخطّي") : T("The whole tour", "الجولة كلها"), k.dim, () -> { d.dismiss(); if (news != null) tour(null); }), back = chip(T("Back", "رجوع"), k.dim, () -> { at[0]--; }), next = chip("", k.on, () -> { at[0]++; });
        next.setBackground(press(round(k.accent, 14), 14)); b.addView(skip); b.addView(new View(this), lp(0, 1, 1)); b.addView(back); b.addView(next);
        Runnable show = () -> {
            if (at[0] >= l.size()) { d.dismiss(); return; }
            String[] c = l.get(at[0]); pic.play(c[0]); t.setText(T(c[1], c[2])); x.setText(T(c[3], c[4])); back.setVisibility(at[0] > 0 ? View.VISIBLE : View.GONE);
            next.setText(at[0] < l.size() - 1 ? T("Next", "التالي") : news == null ? T("Start", "يلا نبدأ") : T("Done", "تمام"));
            dots.removeAllViews(); if (l.size() > 1) for (int i = 0; i < l.size(); i++) { View o = new View(this); o.setBackground(round(i == at[0] ? in.accent : in.line, 4)); LinearLayout.LayoutParams q = lp(px(7), px(7), 0); q.setMargins(px(4), 0, px(4), 0); dots.addView(o, q); }
        };
        back.setOnClickListener(o -> { at[0]--; show.run(); }); next.setOnClickListener(o -> { at[0]++; show.run(); }); show.run();
        ScrollView s = new ScrollView(this); s.setVerticalScrollBarEnabled(false); s.addView(v); d.setContentView(s); show(d, Gravity.CENTER); k = was;
    }
    /** The dot on a tool that came with an update. It goes once the tool has been used. */
    private void dot(View b, String key) {
        if (!(" " + set.getString("fresh", "")).contains(" " + key + " ")) return;
        GradientDrawable g = round(0xFFFF5A5F, 5); g.setStroke(px(1.5f), k.bar); LayerDrawable l = new LayerDrawable(new Drawable[]{g}); l.setLayerGravity(0, Gravity.TOP | Gravity.RIGHT); l.setLayerSize(0, px(11), px(11)); b.setForeground(l); dots.add(b);
    }
    private final List<View> dots = new ArrayList<>();
    private void used(String key) {
        String f = set.getString("fresh", ""), n = (" " + f).replace(" " + key + " ", " ").trim(); if (f.trim().equals(n)) return;
        set.edit().putString("fresh", n.isEmpty() ? "" : n + " ").apply(); for (View v : dots) v.setForeground(null); dots.clear();
    }

    // ---- a new version ------------------------------------------------------------------------------------
    private static final String NEWS = "https://github.com/shehabss/waraqa/releases/latest/download/update.json", FROM = "https://github.com/shehabss/waraqa/releases/";
    private static boolean newer(String v) { return newer(v, VERSION); }
    private static boolean newer(String v, String than) {
        try { String[] a = v.split("\\."), b = than.split("\\."); for (int i = 0; i < Math.max(a.length, b.length); i++) { int d = (i < a.length ? Integer.parseInt(a[i]) : 0) - (i < b.length ? Integer.parseInt(b[i]) : 0); if (d != 0) return d > 0; } } catch (NumberFormatException e) { /* not a version */ }
        return false;
    }
    private void web(String u) { if (!u.startsWith(FROM)) return; try { startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(u))); } catch (ActivityNotFoundException e) { bad(T("Nothing opens it", "مفيش برنامج يفتحه"), e); } }
    private void updates() {
        boolean on = set.getBoolean("upd", true);
        sheet(T("This is version ", "دي نسخة ") + VERSION, null, new Object[][]{{R.drawable.ic_get, T("Look now", "شوف دلوقتي"), (Runnable) () -> look(true)}, {on ? R.drawable.ic_check : R.drawable.ic_close, on ? T("Tells you about new versions: on", "بيقولك على الجديد لوحده: شغال") : T("Tells you about new versions: off", "بيقولك على الجديد لوحده: مقفول"), (Runnable) () -> { set.edit().putBoolean("upd", !on).apply(); updates(); }}});
    }
    /** "Later" was tapped for this version less than a day ago. */
    private boolean later(String v) { return v.equals(set.getString("updWait", "")) && Math.abs(System.currentTimeMillis() - set.getLong("updWaitAt", 0)) < 20 * 3600_000L; }
    /** Asks GitHub which version is the newest; sends nothing about the phone or the files. */
    private void look(boolean asked) {
        if (!asked && !set.getBoolean("upd", true)) return;
        new Thread(() -> {
            String v = "", u = ""; Throwable t = null;
            try {
                java.net.HttpURLConnection c = (java.net.HttpURLConnection) new java.net.URL(NEWS).openConnection(); c.setConnectTimeout(9000); c.setReadTimeout(9000); c.setRequestProperty("User-Agent", "Waraqa");
                try (InputStream i = c.getInputStream()) { ByteArrayOutputStream o = new ByteArrayOutputStream(); byte[] b = new byte[8192]; int n; while ((n = i.read(b)) > 0 && o.size() < 100_000) o.write(b, 0, n); JSONObject a = new JSONObject(o.toString("UTF-8")).optJSONObject("android"); if (a != null) { v = a.optString("version"); u = a.optString("url"); } } finally { c.disconnect(); }
                if (!u.startsWith(FROM)) v = "";
                set.edit().putLong("updAt", System.currentTimeMillis()).putString("newV", v).putString("newU", u).apply();
            } catch (Throwable e) { t = e; }
            final Throwable x = t; final String nv = v, nu = u;
            h.post(() -> {
                if (isDestroyed()) return;
                if (x == null && newer(nv)) { if (book == null) build(); if (asked || !later(nv) && (asking == null || !asking.isShowing()) && (touring == null || !touring.isShowing())) ask(T("There is an update: " + nv + ". Get it now?", "فيه نسخة " + nv + " جديدة، تنزّلها دلوقتي؟"), T("It downloads in the browser, then tap it to install. Your settings stay.", "هتنزل من المتصفح، وبعدها دوس عليها تتثبّت. إعداداتك بتفضل زي ما هي."), T("Download", "نزّلها"), () -> web(nu), T("Later", "بعدين"), () -> set.edit().putString("updWait", nv).putLong("updWaitAt", System.currentTimeMillis()).apply()); }
                else if (asked) say(x == null ? T("You have the newest version", "عندك أحدث نسخة") : T("No answer. Is the internet on?", "مفيش رد. النت شغال؟"));
            });
        }).start();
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
    private void tiles(String head, Object[]... groups) {
        Dialog d = new Dialog(this); d.requestWindowFeature(Window.FEATURE_NO_TITLE);
        ScrollView s = new ScrollView(this); LinearLayout v = row(true); s.addView(v); v.setPadding(px(10), px(14), px(10), px(12)); s.setBackground(round(k.card, 24)); s.setLayoutDirection(root.getLayoutDirection());
        TextView t = label(head, 14, k.dim, true); t.setSingleLine(); t.setEllipsize(TextUtils.TruncateAt.MIDDLE); t.setPadding(px(10), 0, px(10), 0); v.addView(t);
        for (Object[] g : groups) {
            TextView n = label((String) g[0], 13, k.accent, true); n.setPadding(px(10), px(10), px(10), px(2)); v.addView(n); LinearLayout r = null; int c = 0;
            for (int i = 1; i < g.length; i++) {
                Object[] o = (Object[]) g[i]; if (c % 5 == 0) { r = row(false); r.setGravity(Gravity.TOP); r.setWeightSum(5); v.addView(r, lp(FULL, WRAP, 0)); } c++;
                LinearLayout w = row(true); w.setGravity(Gravity.CENTER_HORIZONTAL); w.setPadding(px(2), px(9), px(2), px(7)); w.setMinimumHeight(px(70)); w.setBackground(press(null, 14)); ImageView im = new ImageView(this); im.setImageResource((Integer) o[0]); im.setColorFilter(k.text); w.addView(im, lp(px(25), px(25), 0));
                TextView l = label((String) o[1], 12, k.text, false); l.setGravity(Gravity.CENTER); l.setPadding(0, px(5), 0, 0); l.setMaxLines(2); w.addView(l); w.setContentDescription((String) o[1]); w.setOnClickListener(x -> { d.dismiss(); ((Runnable) o[2]).run(); }); r.addView(w, lp(0, WRAP, 1));
            }
        }
        d.setContentView(s); show(d, Gravity.BOTTOM);
    }
    /** A row of answers, one of them chosen. */
    private View choice(int[] at, String... n) {
        LinearLayout r = row(false); TextView[] b = new TextView[n.length]; r.setPadding(0, px(6), 0, px(4));
        for (int i = 0; i < n.length; i++) { final int q = i; b[i] = label(n[i], 14, k.text, true); b[i].setGravity(Gravity.CENTER); b[i].setPadding(px(4), px(10), px(4), px(10)); b[i].setMaxLines(2); r.addView(b[i], lp(0, FULL, 1)); b[i].setOnClickListener(x -> { at[0] = q; for (int j = 0; j < b.length; j++) { b[j].setBackground(round(j == q ? k.accent : k.raised, 12)); b[j].setTextColor(j == q ? k.on : k.text); } }); LinearLayout.LayoutParams l = (LinearLayout.LayoutParams) b[i].getLayoutParams(); l.setMargins(px(2), 0, px(2), 0); }
        b[at[0]].performClick(); return r;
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
