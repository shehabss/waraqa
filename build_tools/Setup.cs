// Waraqa installer. One file, no admin rights. Also compiled as the uninstaller (no payload inside).
using System; using System.Collections.Generic; using System.Diagnostics; using System.Drawing; using System.Drawing.Drawing2D;
using System.IO; using System.IO.Compression; using System.Reflection; using System.Threading; using System.Windows.Forms; using Microsoft.Win32;
using System.Runtime.InteropServices;
[assembly: AssemblyTitle("Waraqa Setup")] [assembly: AssemblyProduct("Waraqa")] [assembly: AssemblyVersion("1.12.0.0")] [assembly: AssemblyCompany("Shehab Ismail")]

static class Core {
  public const string Version = "1.12.0", Author = "Shehab Ismail", AuthorAr = "شهاب اسماعيل";
  // Prog keeps the id from before the rename: people who made the program their default for PDF keep that choice
  public const string Name = "Waraqa", Prog = "SonicPDF.Document", OldName = "Sonic PDF", OldKey = "SonicPDF";
  public static string Dir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", Name);
  public static string OldDir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "Programs", OldName);
  public static bool Update;
  public static bool Portable;                       // test mode: files only, no registry, no shortcuts
  [DllImport("shell32.dll")] static extern void SHChangeNotify(int e, int f, IntPtr a, IntPtr b);
  public static string Exe { get { return Path.Combine(Dir, Name + ".exe"); } }

  // ---- language: chosen here, picked up by the program at its next start
  public static string Lang = "ar"; public static bool LangSet;
  static string Data { get { return Path.Combine(Environment.GetEnvironmentVariable("APPDATA") ?? "", Name); } }
  public static string T(string en, string ar) { return Lang == "en" ? en : ar; }
  public static void ReadLang() {
    string f = Path.Combine(Data, "settings.ini"); if (!File.Exists(f)) f = Path.Combine(Path.GetDirectoryName(Data), OldKey, "settings.ini");
    try { foreach (var l in File.ReadAllLines(f)) if (l.StartsWith("lang=")) Lang = l.Substring(5).Trim() == "en" ? "en" : "ar"; } catch { }
  }
  static void SaveLang() { if (!LangSet) return; Directory.CreateDirectory(Data); File.WriteAllText(Path.Combine(Data, "setup_lang"), Lang); }

  static string OldExe { get { return Path.Combine(OldDir, OldKey + ".exe"); } }

  // the same program under its first name: take away exactly what its own installer had put there
  static void RemoveOld() {
    if (string.Equals(OldDir, Dir, StringComparison.OrdinalIgnoreCase)) return;
    if (Directory.Exists(OldDir)) {
      bool only = true;
      foreach (var f in Directory.GetFileSystemEntries(OldDir)) { string n = Path.GetFileName(f).ToLowerInvariant(); if (n != "sonicpdf.exe" && n != "uninstall.exe" && n != "_internal") only = false; }
      if (only) Wipe(OldDir);
    }
    if (Portable) return;
    foreach (var k in new[] { @"Software\Classes\Applications\SonicPDF.exe", @"Software\SonicPDF", @"Software\Microsoft\Windows\CurrentVersion\Uninstall\SonicPDF" }) Registry.CurrentUser.DeleteSubKeyTree(k, false);
    using (var k = Registry.CurrentUser.OpenSubKey(@"Software\RegisteredApplications", true)) if (k != null) k.DeleteValue(OldName, false);
    foreach (var f in new[] { Environment.SpecialFolder.DesktopDirectory, Environment.SpecialFolder.Programs }) { string l = Path.Combine(Environment.GetFolderPath(f), OldName + ".lnk"); if (File.Exists(l)) File.Delete(l); }
  }

  public static bool Running() {
    foreach (var n in new[] { Name, OldKey }) foreach (var p in Process.GetProcessesByName(n)) {
      try { string f = p.MainModule.FileName; if (string.Equals(f, Exe, StringComparison.OrdinalIgnoreCase) || string.Equals(f, OldExe, StringComparison.OrdinalIgnoreCase)) return true; } catch { }
    }
    return false;
  }

  public static void Install(Action<int> progress) {
    string fresh = Dir + ".new", old = Dir + ".old";
    Wipe(fresh); Wipe(old);
    Directory.CreateDirectory(fresh);
    string root = Path.GetFullPath(fresh) + Path.DirectorySeparatorChar;
    using (var s = Assembly.GetExecutingAssembly().GetManifestResourceStream("payload.zip"))
    using (var z = new ZipArchive(s, ZipArchiveMode.Read)) {
      long total = 0, done = 0;
      foreach (var e in z.Entries) total += e.Length;
      foreach (var e in z.Entries) {
        string to = Path.GetFullPath(Path.Combine(fresh, e.FullName));
        if (!to.StartsWith(root, StringComparison.OrdinalIgnoreCase)) throw new IOException("bad entry");
        if (e.FullName.EndsWith("/") || e.FullName.EndsWith("\\")) { Directory.CreateDirectory(to); continue; }
        Directory.CreateDirectory(Path.GetDirectoryName(to));
        using (var i = e.Open()) using (var o = File.Create(to)) i.CopyTo(o, 1 << 18);
        done += e.Length; progress((int)(done * 100 / Math.Max(1, total)));
      }
    }
    if (!File.Exists(Path.Combine(fresh, Name + ".exe"))) throw new IOException("payload is incomplete");
    // swap at the very end, so a failed update never breaks a working copy
    if (Directory.Exists(Dir)) {
      if (!Ours()) throw new IOException("The folder is used by something else: " + Dir);
      for (int n = 0; ; n++) try { Directory.Move(Dir, old); break; } catch (IOException) { if (n == 12) throw; Thread.Sleep(400); }      // a virus scanner may hold a file for a moment
    }
    try { Directory.Move(fresh, Dir); } catch { if (Directory.Exists(old)) Directory.Move(old, Dir); throw; }
    try { Wipe(old); } catch { }
    try { SaveLang(); } catch { }
    try { RemoveOld(); } catch { }
    if (Portable) return;
    Register();
    if (Update) return;                              // the shortcuts are there, or were thrown away on purpose
    Shortcut(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.DesktopDirectory), Name + ".lnk"));
    Shortcut(Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Programs), Name + ".lnk"));
  }

  // our program, an empty folder, or what an interrupted uninstall left behind
  static bool Ours() {
    if (File.Exists(Exe)) return true;
    foreach (var f in Directory.GetFileSystemEntries(Dir)) if (!string.Equals(Path.GetFileName(f), "Uninstall.exe", StringComparison.OrdinalIgnoreCase)) return false;
    return true;
  }

  static void Wipe(string d) { if (Directory.Exists(d)) Directory.Delete(d, true); }

  static void Shortcut(string lnk) {
    Type t = Type.GetTypeFromProgID("WScript.Shell");
    dynamic sh = Activator.CreateInstance(t);
    dynamic s = sh.CreateShortcut(lnk);
    s.TargetPath = Exe; s.WorkingDirectory = Dir; s.IconLocation = Exe + ",0"; s.Description = Name; s.Save();
  }

  static void Set(string key, string name, object v) { using (var k = Registry.CurrentUser.CreateSubKey(key)) k.SetValue(name, v); }

  static void Register() {
    string c = @"Software\Classes\", cap = @"Software\Waraqa\Capabilities", open = "\"" + Exe + "\" \"%1\"";
    Set(c + Prog, "", "PDF Document"); Set(c + Prog + @"\DefaultIcon", "", Exe + ",0"); Set(c + Prog + @"\shell\open\command", "", open);
    Set(c + @".pdf\OpenWithProgids", Prog, "");
    Set(c + @"Applications\Waraqa.exe\shell\open\command", "", open); Set(c + @"Applications\Waraqa.exe", "FriendlyAppName", Name);
    Set(cap, "ApplicationName", Name); Set(cap, "ApplicationDescription", "Fast PDF reader and editor"); Set(cap + @"\FileAssociations", ".pdf", Prog);
    Set(@"Software\RegisteredApplications", Name, cap);
    string u = @"Software\Microsoft\Windows\CurrentVersion\Uninstall\Waraqa", un = Path.Combine(Dir, "Uninstall.exe");
    Set(u, "DisplayName", Name); Set(u, "DisplayVersion", Version); Set(u, "Publisher", Author); Set(u, "DisplayIcon", Exe + ",0");
    Set(u, "InstallLocation", Dir); Set(u, "UninstallString", "\"" + un + "\""); Set(u, "NoModify", 1); Set(u, "NoRepair", 1);
    Set(u, "EstimatedSize", (int)(Size(Dir) / 1024));
    if (RightClick()) Menu("/on " + Lang);
    SHChangeNotify(0x08000000, 0, IntPtr.Zero, IntPtr.Zero);
  }

  // "Waraqa" in the menu of a right click on files; switched off in the program's settings it stays off
  static bool RightClick() {
    try { foreach (var l in File.ReadAllLines(Path.Combine(Data, "settings.ini"))) if (l.Trim() == "rightclick=0") return false; } catch { }
    return true;
  }
  static void Menu(string what) {
    try { using (var p = Process.Start(new ProcessStartInfo(Path.Combine(Dir, "Menu.exe"), what) { UseShellExecute = false })) p.WaitForExit(8000); } catch { }
  }

  static long Size(string d) { long n = 0; foreach (var f in Directory.GetFiles(d, "*", SearchOption.AllDirectories)) n += new FileInfo(f).Length; return n; }

  static bool removed;
  public static void Uninstall() {
    bool ours = Ours();
    if (File.Exists(Exe)) File.Delete(Exe);          // first: if it is in use nothing else has been touched yet
    if (!Portable) {
      Menu("/off");
      foreach (var k in new[] { @"Software\Classes\" + Prog, @"Software\Classes\Applications\Waraqa.exe", @"Software\Waraqa",
                                @"Software\Microsoft\Windows\CurrentVersion\Uninstall\Waraqa" })
        Registry.CurrentUser.DeleteSubKeyTree(k, false);
      using (var k = Registry.CurrentUser.OpenSubKey(@"Software\Classes\.pdf\OpenWithProgids", true)) if (k != null) k.DeleteValue(Prog, false);
      using (var k = Registry.CurrentUser.OpenSubKey(@"Software\RegisteredApplications", true)) if (k != null) k.DeleteValue(Name, false);
      foreach (var f in new[] { Environment.SpecialFolder.DesktopDirectory, Environment.SpecialFolder.Programs }) {
        string l = Path.Combine(Environment.GetFolderPath(f), Name + ".lnk"); if (File.Exists(l)) File.Delete(l);
      }
      SHChangeNotify(0x08000000, 0, IntPtr.Zero, IntPtr.Zero);
    }
    string lib = Path.Combine(Dir, "_internal");
    if (ours) { try { Wipe(lib); foreach (var n in new[] { "Menu.exe", "Reader.exe" }) File.Delete(Path.Combine(Dir, n)); } catch { } }
    removed = ours;
  }

  // This exe sits in the folder it removes, so a hidden shell finishes the job. Called when this program is about to
  // exit, however long its window stayed open, and it keeps trying for 20 seconds.
  public static void Finish() {
    if (!removed) return;
    string d = "\"" + Dir + "\"";
    Process.Start(new ProcessStartInfo("cmd.exe", "/d /c for /l %i in (1,1,20) do @if exist " + d + " (rd /s /q " + d + " 2>nul & if exist " + d + " ping -n 2 127.0.0.1 >nul)")
      { CreateNoWindow = true, UseShellExecute = false, WorkingDirectory = Path.GetTempPath() });
  }
}

// layout is written for 100% screens and multiplied by K everywhere, so 4K looks the same
static class Ui {
  public static float K = 1f;
  public static int P(float n) { return (int)Math.Round(n * K); }
  public static Rectangle R(float x, float y, float w, float h) { return new Rectangle(P(x), P(y), P(w), P(h)); }
  public static Font F(float px, bool bold) { return new Font("Dubai", px * K, bold ? FontStyle.Bold : FontStyle.Regular, GraphicsUnit.Pixel); }
  public static readonly Color Ink = Color.FromArgb(233, 237, 245), Dim = Color.FromArgb(160, 170, 188), Card = Color.FromArgb(34, 41, 54), Cyan = Color.FromArgb(247, 181, 56), Back = Color.FromArgb(11, 14, 19);
}

class Btn : Button {
  public Btn(string t, bool p, Rectangle r, float size) {
    Text = t; FlatStyle = FlatStyle.Flat; FlatAppearance.BorderSize = 0; Cursor = Cursors.Hand; Font = Ui.F(size, p); Bounds = r; Look(p);
  }
  public void Look(bool p) {
    BackColor = p ? Ui.Cyan : Ui.Card; ForeColor = p ? Color.FromArgb(38, 26, 4) : Ui.Ink;
    FlatAppearance.MouseOverBackColor = p ? Color.FromArgb(252, 204, 110) : Color.FromArgb(46, 55, 72);
  }
  protected override void OnResize(EventArgs e) {
    base.OnResize(e); var g = new GraphicsPath(); int d = Ui.P(22), w = Width, h = Height; if (w <= d || h <= d) return;
    g.AddArc(0, 0, d, d, 180, 90); g.AddArc(w - d, 0, d, d, 270, 90); g.AddArc(w - d, h - d, d, d, 0, 90); g.AddArc(0, h - d, d, d, 90, 90); g.CloseFigure(); Region = new Region(g);
  }
}

class Win : Form {
  Label msg = new Label(); Btn a, b, ar, en; int pct = -1; bool un, up; Image logo; Func<string> say;
  [DllImport("dwmapi.dll")] static extern int DwmSetWindowAttribute(IntPtr h, int a, ref int v, int s);
  static string T(string e, string r) { return Core.T(e, r); }
  public Win(bool uninstall, bool update) {
    un = uninstall; up = update; Text = T(Core.Name, "ورقة"); AutoScaleMode = AutoScaleMode.None; ClientSize = Ui.R(0, 0, 520, 462).Size; FormBorderStyle = FormBorderStyle.FixedSingle; MaximizeBox = false; MinimizeBox = false;
    StartPosition = FormStartPosition.CenterScreen; BackColor = Ui.Back; DoubleBuffered = true;
    try { Icon = Icon.ExtractAssociatedIcon(Application.ExecutablePath); } catch { }
    using (var s = Assembly.GetExecutingAssembly().GetManifestResourceStream("logo.png")) if (s != null) logo = Image.FromStream(new MemoryStream(All(s)));
    msg.Bounds = Ui.R(30, 254, 460, 48); msg.TextAlign = ContentAlignment.MiddleCenter; msg.ForeColor = Ui.Dim; msg.Font = Ui.F(15, false); msg.BackColor = Ui.Back;
    a = new Btn("", true, Ui.R(145, 312, 230, 46), 16); b = new Btn("", false, Ui.R(145, 368, 230, 40), 15);
    ar = new Btn("العربية", false, Ui.R(147, 204, 110, 38), 15); en = new Btn("English", false, Ui.R(263, 204, 110, 38), 15);
    b.Visible = false; ar.Visible = en.Visible = !un;
    Controls.Add(ar); Controls.Add(en); Controls.Add(a); Controls.Add(b); Controls.Add(msg); a.Click += Go;
    ar.Click += delegate { Pick("ar"); }; en.Click += delegate { Pick("en"); };
    say = delegate { return un ? T("This removes the program and its shortcuts. Your PDF files stay.", "هيتشال البرنامج واختصاراته. ملفات الـ PDF بتاعتك مش هتتلمس.")
                               : T("One click, no admin rights needed.", "دوسة واحدة، ومن غير صلاحيات Admin."); };
    Words();
    if (up) { a.Visible = ar.Visible = en.Visible = false; ControlBox = false; msg.Text = T("Updating…", "بيتحدّث…"); Shown += delegate { Wait(); }; }
  }
  // the program started this and is closing: give it time, then go on as if the button was clicked
  void Wait() {
    var t = new System.Windows.Forms.Timer { Interval = 200 }; int n = 0;
    t.Tick += delegate { if (Core.Running() && ++n < 150) return; t.Stop(); if (Core.Running()) { ControlBox = true; a.Visible = true; } Go(null, null); }; t.Start();
  }
  void Pick(string l) { Core.Lang = l; Words(); }
  void Words() {
    ar.Look(Core.Lang == "ar"); en.Look(Core.Lang == "en"); msg.RightToLeft = Core.Lang == "ar" ? RightToLeft.Yes : RightToLeft.No; msg.Text = say();
    a.Text = un ? T("Remove", "شيل البرنامج") : T("Install", "ثبّت"); Invalidate();
  }
  static byte[] All(Stream s) { var m = new MemoryStream(); s.CopyTo(m); return m.ToArray(); }
  protected override void OnHandleCreated(EventArgs e) { base.OnHandleCreated(e); int on = 1, c = 11 | 14 << 8 | 19 << 16; DwmSetWindowAttribute(Handle, 20, ref on, 4); DwmSetWindowAttribute(Handle, 35, ref c, 4); }
  protected override void OnPaint(PaintEventArgs e) {
    var g = e.Graphics; g.SmoothingMode = SmoothingMode.AntiAlias; g.InterpolationMode = InterpolationMode.HighQualityBicubic;
    var mid = TextFormatFlags.HorizontalCenter | TextFormatFlags.VerticalCenter;
    if (logo != null) g.DrawImage(logo, Ui.R(215, 30, 90, 90));
    using (var f = Ui.F(31, true)) TextRenderer.DrawText(g, T(Core.Name, "ورقة"), f, Ui.R(0, 126, 520, 62), Ui.Ink, mid);
    string by = T("Developed by " + Core.Author + "  ·  " + Core.Version, "تطوير " + Core.AuthorAr + "  ·  نسخة " + Core.Version);
    using (var f = Ui.F(13, false)) TextRenderer.DrawText(g, by, f, Ui.R(0, 424, 520, 26), Ui.Dim, Core.Lang == "ar" ? mid | TextFormatFlags.RightToLeft : mid);
    if (pct >= 0 && pct < 100) { using (var x = new SolidBrush(Ui.Card)) g.FillRectangle(x, Ui.R(110, 332, 300, 6)); using (var y = new SolidBrush(Ui.Cyan)) g.FillRectangle(y, Ui.R(110, 332, 3 * pct, 6)); }
  }
  void Go(object s, EventArgs e) {
    if (Core.Running()) { msg.Text = T("The program is open. Close it, then click again.", "البرنامج مفتوح. اقفله الأول، وبعدين دوس تاني."); return; }
    Core.LangSet = !un && !up; a.Visible = ar.Visible = en.Visible = false; ControlBox = false; msg.Text = un ? T("Removing…", "بيتشال…") : up ? T("Updating…", "بيتحدّث…") : T("Installing…", "بيتثبّت…"); pct = 0; Invalidate();
    var t = new Thread(delegate() {
      Exception err = null;
      try { if (un) Core.Uninstall(); else Core.Install(delegate(int p) { if (p != pct) { pct = p; BeginInvoke((Action)Invalidate); } }); } catch (Exception x) { err = x; }
      BeginInvoke((Action)delegate { Done(err); });
    }); t.SetApartmentState(ApartmentState.STA); t.Start();
  }
  void Done(Exception err) {
    ControlBox = true; pct = -1; Invalidate(); a.Click -= Go; a.Visible = true;
    if (err != null) {
      msg.Text = T("Something went wrong: ", "ما ظبطش: ") + err.Message; a.Text = T("Try again", "جرّب تاني"); a.Click += Go;
      if (up && !b.Visible && File.Exists(Core.Exe)) { b.Text = T("Open Waraqa", "افتح ورقة"); b.Visible = true; b.Click += delegate { Process.Start(Core.Exe); Close(); }; }
      return;
    }
    if (up) { Process.Start(new ProcessStartInfo(Core.Exe) { WorkingDirectory = Core.Dir, UseShellExecute = false }); Close(); return; }
    if (un) { msg.Text = T("Removed.", "اتشال."); a.Text = T("Close", "اقفل"); a.Click += delegate { Close(); }; return; }
    msg.Text = T("Ready. It is on your desktop and in the Start menu.", "جاهز. هتلاقيه على سطح المكتب وفي قايمة Start.");
    a.Text = T("Open Waraqa", "افتح ورقة"); a.Click += delegate { Process.Start(Core.Exe); Close(); };
    b.Text = T("Make it the default for PDF", "خليه الأساسي لملفات PDF"); b.Visible = true;
    b.Click += delegate { Process.Start(new ProcessStartInfo("ms-settings:defaultapps?registeredAppUser=Waraqa") { UseShellExecute = true }); };
  }
}

static class Program {
  [DllImport("user32.dll")] static extern bool SetProcessDPIAware();
  [STAThread] static int Main(string[] args) {
    bool payload = Assembly.GetExecutingAssembly().GetManifestResourceInfo("payload.zip") != null, silent = false, payloadIn = payload; string lang = null; float scale = 0;
    foreach (var x in args) { if (x == "/silent") silent = true; if (x == "/update") Core.Update = payloadIn; if (x == "/filesonly") Core.Portable = true; if (x.StartsWith("/olddir=")) Core.OldDir = Path.GetFullPath(x.Substring(8)); if (x.StartsWith("/dir=")) Core.Dir = Path.GetFullPath(x.Substring(5));
      if (x == "/lang=en" || x == "/lang=ar") { lang = x.Substring(6); Core.LangSet = true; } if (x.StartsWith("/scale=")) scale = float.Parse(x.Substring(7), System.Globalization.CultureInfo.InvariantCulture); }
    Core.ReadLang(); if (lang != null) Core.Lang = lang;
    if (!payload) Core.Dir = AppDomain.CurrentDomain.BaseDirectory.TrimEnd('\\');
    if (silent && payload) { try { Core.Install(delegate { }); return 0; } catch (Exception e) { Console.Error.WriteLine(e); return 1; } }
    if (silent) { try { Core.Uninstall(); Core.Finish(); return 0; } catch (Exception e) { Console.Error.WriteLine(e); return 1; } }
    SetProcessDPIAware(); using (var g = Graphics.FromHwnd(IntPtr.Zero)) Ui.K = scale > 0 ? scale : g.DpiX / 96f;
    Application.EnableVisualStyles(); Application.SetCompatibleTextRenderingDefault(false); Application.Run(new Win(!payload, Core.Update)); Core.Finish(); return 0;
  }
}
