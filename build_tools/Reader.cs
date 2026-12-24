// Reads the words in a picture with the reader that is part of Windows (Windows.Media.Ocr). Nothing leaves the computer.
//   Reader.exe list                -> the biggest side a picture may have, then the languages this Windows can read, one per line
//   Reader.exe                     -> pictures on standard input, words on standard output, until the input ends
// A picture: int32 width, int32 height, int32 length of the language tag, the tag, then width*height bytes of grey.
// The answer: "a", tab, how far the lines lean in degrees; then one line per word (line number, x, y, width, height, text; tabs between), then "." or "! what went wrong".
using System;
using System.Globalization;
using System.IO;
using System.Text;
using System.Threading;
using Windows.Foundation;
using Windows.Globalization;
using Windows.Graphics.Imaging;
using Windows.Media.Ocr;
using Windows.Storage.Streams;

static class Reader {
    static byte[] Take(Stream s, int n) {
        var b = new byte[n]; int at = 0;
        while (at < n) { int k = s.Read(b, at, n - at); if (k <= 0) return null; at += k; }
        return b;
    }
    static int Main(string[] a) {
        var o = new StreamWriter(Console.OpenStandardOutput(), new UTF8Encoding(false)); o.NewLine = "\n"; o.AutoFlush = false;
        if (a.Length > 0 && a[0] == "list") {
            o.WriteLine(OcrEngine.MaxImageDimension);
            foreach (Language l in OcrEngine.AvailableRecognizerLanguages) o.WriteLine(l.LanguageTag);
            o.Flush(); return 0;
        }
        var i = Console.OpenStandardInput(); int top = (int)OcrEngine.MaxImageDimension; OcrEngine e = null; string was = null;
        for (;;) {
            var h = Take(i, 12); if (h == null) return 0;
            int w = BitConverter.ToInt32(h, 0), t = BitConverter.ToInt32(h, 4); string lang = Encoding.UTF8.GetString(Take(i, BitConverter.ToInt32(h, 8)));
            var px = Take(i, w * t); if (px == null) return 0;
            try {
                if (w > top || t > top) throw new Exception("size " + top);
                if (lang != was) { e = OcrEngine.TryCreateFromLanguage(new Language(lang)); was = lang; }
                if (e == null) throw new Exception("language");
                using (var bmp = new SoftwareBitmap(BitmapPixelFormat.Gray8, w, t, BitmapAlphaMode.Ignore)) {
                    using (var d = new DataWriter()) { d.WriteBytes(px); bmp.CopyFromBuffer(d.DetachBuffer()); }
                    var job = e.RecognizeAsync(bmp); while (job.Status == AsyncStatus.Started) Thread.Sleep(2);
                    var r = job.GetResults();
                    // the boxes are those of the straightened picture: turn their middle back onto the page
                    double q = (r.TextAngle ?? 0) * Math.PI / 180, c = Math.Cos(q), s = Math.Sin(q); int n = 0;
                    o.WriteLine(string.Format(CultureInfo.InvariantCulture, "a\t{0:0.####}", r.TextAngle ?? 0));
                    foreach (var line in r.Lines) {
                        foreach (var x in line.Words) {
                            var b = x.BoundingRect; double mx = b.X + b.Width / 2 - w / 2.0, my = b.Y + b.Height / 2 - t / 2.0;
                            double nx = mx * c - my * s + w / 2.0 - b.Width / 2, ny = mx * s + my * c + t / 2.0 - b.Height / 2;
                            o.WriteLine(string.Format(CultureInfo.InvariantCulture, "{0}\t{1:0.#}\t{2:0.#}\t{3:0.#}\t{4:0.#}\t{5}", n, nx, ny, b.Width, b.Height, x.Text.Replace('\t', ' ').Replace('\n', ' ')));
                        }
                        n++;
                    }
                }
                o.WriteLine(".");
            } catch (Exception x) { while (x.InnerException != null) x = x.InnerException; o.WriteLine("! " + x.Message.Replace('\n', ' ').Replace('\r', ' ')); }
            o.Flush();
        }
    }
}
