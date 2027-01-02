# Waraqa · ورقة

**English** · [العربية](#بالعربي)

A fast PDF reader and editor for Windows and Android, in English and Arabic. Made to stay quick on heavy CAD sheets.

### [⬇ Download for Windows](https://github.com/shehabss/waraqa/releases/latest/download/Waraqa-Setup.exe)

Windows 10 or 11, 64-bit. One click to install, no admin rights needed. Choose **English** or **العربية** in the installer; you can switch later in Settings.

> If Windows says "Windows protected your PC", click **More info**, then **Run anyway**. This appears because the installer has no paid signature.

### [⬇ Download for Android](https://github.com/shehabss/waraqa/releases/latest/download/Waraqa.apk)

Android 10 or newer. Open the file on the phone and allow the install when it asks. It opens, prints and signs PDF files, edits text, moves and erases parts of a page, arranges pages, fills in forms and exports pictures and text.

### What it does

- Opens and prints PDF files quickly, including dense CAD drawings, and zooms up to 20000%
- Edits text, and moves or erases pictures, tables and other parts of a page
- Shows a line when a picture is in line with the others; stretches it whole, or only its width or height
- Reads the words in scanned files (OCR), in English and Arabic, on your own computer, so you can search and copy them
- Highlights along the words, or by hand like a real highlighter
- An eraser that rubs out just the bit you pass over of what you drew
- Review tools: clouds, shapes, notes, measuring, snipping
- Right click files in a folder to merge, convert, shrink or print them (Windows)
- Exports pages as pictures at 300, 600 or 1200 DPI
- Reorders pages and drags them from one file to another
- Reading mode with warm, grey and night colours
- A short animated tour the first time you open it, and a look at what is new after each update

### Updates

Waraqa looks for a new version when it opens and asks whether to update now or later. Nothing about you or your files is sent, and you can switch this off in Settings.

### Build from source

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
powershell -ExecutionPolicy Bypass -File build_tools\build.ps1
```

---

<div dir="rtl">

## بالعربي

برنامج سريع لفتح وتعديل ملفات PDF على ويندوز وأندرويد، بالعربي والإنجليزي، وبيفضل سريع مع رسومات الكاد التقيلة.

### [⬇ نزّل ورقة لويندوز](https://github.com/shehabss/waraqa/releases/latest/download/Waraqa-Setup.exe)

ويندوز 10 أو 11، ‏64 بت. بيتسطّب بدوسة ومن غير صلاحيات Admin. اختار اللغة وانت بتسطّب، وتقدر تغيّرها بعدين من الإعدادات.

لو ويندوز قال "Windows protected your PC"، دوس **More info** وبعدين **Run anyway**. الرسالة دي بتظهر لأن البرنامج مش عليه توقيع مدفوع.

### [⬇ نزّل ورقة للأندرويد](https://github.com/shehabss/waraqa/releases/latest/download/Waraqa.apk)

أندرويد 10 أو أحدث. افتح الملف على الموبايل ووافق على التسطيب لما يسألك. بيفتح ويطبع ويمضي ملفات PDF، وبيعدّل النص، وبينقل ويمسح أي جزء في الصفحة، وبيرتّب الصفحات، وبيملا الفورمات، وبيطلّع صور ونص.

### بيعمل إيه

- بيفتح ويطبع ملفات PDF بسرعة، حتى رسومات الكاد الزحمة، وزوم لحد 20000%
- تعديل النص، ونقل أو مسح الصور والجداول وأي جزء في الصفحة
- قراءة الكلام من ملفات السكان (OCR) عربي وإنجليزي على جهازك، فتقدر تدوّر فيه وتنسخه
- هايلايت على الكلام نفسه، أو بإيدك زي القلم
- استيكة بتمسح الحتة اللي بتعدّي عليها بس من اللي رسمته
- مراجعة: سحابة وأشكال وملاحظات وقياس وقص صورة
- كليك يمين على الملفات من بره: دمج وتحويل وتصغير وطباعة (ويندوز)
- تصدير الصفحات صور 300 أو 600 أو 1200 DPI
- ترتيب الصفحات وسحبها من ملف لملف
- وضع قراءة بألوان مريحة للعين وليلي
- جولة سريعة برسومات متحركة أول مرة تفتحه، و"إيه الجديد" بعد كل تحديث

### التحديثات

ورقة بتدوّر على نسخة جديدة كل ما تفتحها، وبتسألك تحدّث دلوقتي ولا بعدين. مش بتبعت أي حاجة عنك أو عن ملفاتك، وتقدر تقفل ده من الإعدادات.

</div>

---

## License

Copyright (C) 2026 Shehab Ismail. GNU Affero General Public License v3, see [LICENSE](LICENSE). The PDF engine is [PyMuPDF / MuPDF](https://pymupdf.io) by Artifex (AGPL v3), the interface uses [Qt for Python](https://www.qt.io/qt-for-python) (LGPL v3), and printing uses [pypdfium2](https://github.com/pypdfium2-team/pypdfium2).
