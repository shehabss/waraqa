// "Waraqa" in the menu Windows shows for a right click on a file.
//   Menu.exe /on ar|en        puts it there (for this user only)
//   Menu.exe /off             takes it away
//   Menu.exe /do <line> file  a click. Windows starts one of these for every selected file; the first one waits for the others
//                             and hands all of them to the program together.
using System; using System.Collections.Generic; using System.Diagnostics; using System.IO; using System.Reflection; using System.Runtime.InteropServices;
using System.Text; using System.Threading; using Microsoft.Win32;
[assembly: AssemblyTitle("Waraqa menu")] [assembly: AssemblyProduct("Waraqa")] [assembly: AssemblyCompany("Shehab Ismail")]

static class Menu {
  const string Classes = @"Software\Classes\";
  static readonly string[] Pdf = { ".pdf" }, Pics = { ".jpg", ".jpeg", ".png", ".bmp", ".tif", ".tiff", ".webp" };
  // name, English, Arabic, for pdf, for pictures
  static readonly object[][] Lines = {
    new object[] { "open", "Open", "افتح", true, false },
    new object[] { "merge", "Merge into one PDF", "ادمج في ملف PDF واحد", true, true },
    new object[] { "pics", "Convert to pictures", "حوّل لصور", true, false },
    new object[] { "each", "Convert to PDF", "حوّل لـ PDF", false, true },
    new object[] { "small", "Make smaller", "صغّر الحجم", true, false },
    new object[] { "print", "Print", "اطبع", true, false },
  };
  static string key = "Waraqa", here = AppDomain.CurrentDomain.BaseDirectory;

  [DllImport("shell32.dll")] static extern void SHChangeNotify(int e, int f, IntPtr a, IntPtr b);
  [DllImport("shlwapi.dll", CharSet = CharSet.Unicode)] static extern int StrCmpLogicalW(string a, string b);
  [DllImport("user32.dll")] static extern bool AllowSetForegroundWindow(int pid);

  static void Set(string k, string name, string v) { using (var r = Registry.CurrentUser.CreateSubKey(Classes + k)) r.SetValue(name, v); }

  static void Off() {
    using (var c = Registry.CurrentUser.OpenSubKey(Classes.TrimEnd('\\'), true)) {
      if (c == null) return;
      foreach (var set in new[] { Pdf, Pics }) foreach (var e in set) c.DeleteSubKeyTree(@"SystemFileAssociations\" + e + @"\shell\" + key, false);
    }
  }
  static void On(bool en) {
    Off(); string me = Path.Combine(here, "Menu.exe"), icon = Path.Combine(here, "Waraqa.exe") + ",0";
    foreach (var set in new[] { Pdf, Pics }) foreach (var e in set) {
      string k = @"SystemFileAssociations\" + e + @"\shell\" + key; int n = 0;
      Set(k, "MUIVerb", en ? "Waraqa" : "ورقة"); Set(k, "Icon", icon); Set(k, "SubCommands", ""); Set(k, "MultiSelectModel", "Player");
      foreach (var l in Lines) if ((bool)l[set == Pdf ? 3 : 4]) {
        string s = k + @"\shell\" + ++n + (string)l[0]; Set(s, "MUIVerb", (string)l[en ? 1 : 2]); Set(s, "MultiSelectModel", "Player"); Set(s + @"\command", "", "\"" + me + "\" /do " + l[0] + " \"%1\"");
      }
    }
  }

  static void Go(string verb, List<string> files) {
    files.Sort(StrCmpLogicalW);                      // as the folder shows them: 2 before 10
    string list = Path.Combine(Path.GetTempPath(), "waraqa-menu-" + Guid.NewGuid().ToString("N") + ".txt");
    File.WriteAllLines(list, files, new UTF8Encoding(false));
    AllowSetForegroundWindow(-1);
    Process.Start(new ProcessStartInfo(Path.Combine(here, "Waraqa.exe"), "--do=" + verb + " \"--list=" + list + "\"") { UseShellExecute = false, WorkingDirectory = here });
  }

  static void Click(string verb, string file) {
    string box = Path.Combine(Path.GetTempPath(), "waraqa-menu", verb); Directory.CreateDirectory(box);
    string tmp = Path.Combine(box, Guid.NewGuid().ToString("N")); File.WriteAllText(tmp, Path.GetFullPath(file), Encoding.UTF8); File.Move(tmp, tmp + ".txt");
    using (var first = new Mutex(false, @"Local\WaraqaMenu-" + verb))
      while (Directory.GetFiles(box, "*.txt").Length > 0) {      // looked at again after letting go, so one that came in late is never forgotten
        bool mine; try { mine = first.WaitOne(0); } catch (AbandonedMutexException) { mine = true; }
        if (!mine) return;                           // another one is collecting
        try {
          int n = -1; for (int quiet = 0; quiet < 8; quiet++) { int k = Directory.GetFiles(box, "*.txt").Length; if (k != n) { n = k; quiet = 0; } Thread.Sleep(50); }
          var files = new List<string>();
          foreach (var f in Directory.GetFiles(box, "*.txt")) { if (DateTime.UtcNow - File.GetLastWriteTimeUtc(f) < TimeSpan.FromMinutes(2)) files.Add(File.ReadAllText(f)); File.Delete(f); }
          if (files.Count > 0) Go(verb, files);
        } finally { first.ReleaseMutex(); }
      }
  }

  [STAThread] static int Main(string[] a) {
    try {
      if (Array.IndexOf(a, "/test") >= 0) key = "WaraqaTest";
      if (a.Length > 0 && (a[0] == "/on" || a[0] == "/off")) { if (a[0] == "/on") On(a.Length > 1 && a[1] == "en"); else Off(); SHChangeNotify(0x08000000, 0, IntPtr.Zero, IntPtr.Zero); return 0; }
      if (a.Length < 3 || a[0] != "/do" || !Array.Exists(Lines, l => (string)l[0] == a[1])) return 1;
      Click(a[1], a[2]); return 0;
    } catch (Exception e) { Console.Error.WriteLine(e); return 3; }
  }
}
