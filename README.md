# Waraqa · ورقة

**English** · [العربية](#بالعربي)

A fast PDF reader and editor for Windows, in English and Arabic. Made to stay quick on heavy CAD sheets.

### [⬇ Download for Windows](https://github.com/shehabss/waraqa/releases/latest/download/Waraqa-Setup.exe)

Windows 10 or 11, 64-bit. One click to install, no admin rights needed. Choose **English** or **العربية** in the installer; you can switch later in Settings.

> If Windows says "Windows protected your PC", click **More info**, then **Run anyway**. This appears because the installer has no paid signature.

### What it does

- Opens and prints PDF files quickly, including dense CAD drawings, and zooms up to 20000%
- Edits text, and moves or erases pictures, tables and other parts of a page
- Review tools: highlight, clouds, shapes, notes, measuring, snipping
- Exports pages as pictures at 300, 600 or 1200 DPI
- Reorders pages and drags them from one file to another
- Reading mode with warm, grey and night colours

### Updates

Waraqa looks for a new version once a day and updates with one click. Nothing about you or your files is sent, and you can switch this off in Settings.

### Build from source

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
powershell -ExecutionPolicy Bypass -File build_tools\build.ps1
```

---

<div dir="rtl">

## بالعربي

برنامج سريع لفتح وتعديل ملفات PDF على ويندوز، بالعربي والإنجليزي، وبيفضل سريع مع رسومات الكاد التقيلة.

### [⬇ نزّل ورقة لويندوز](https://github.com/shehabss/waraqa/releases/latest/download/Waraqa-Setup.exe)

ويندوز 10 أو 11، ‏64 بت. بيتسطّب بدوسة ومن غير صلاحيات Admin. اختار اللغة وانت بتسطّب، وتقدر تغيّرها بعدين من الإعدادات.

لو ويندوز قال "Windows protected your PC"، دوس **More info** وبعدين **Run anyway**. الرسالة دي بتظهر لأن البرنامج مش عليه توقيع مدفوع.

### بيعمل إيه

- بيفتح ويطبع ملفات PDF بسرعة، حتى رسومات الكاد الزحمة، وزوم لحد 20000%
- تعديل النص، ونقل أو مسح الصور والجداول وأي جزء في الصفحة
- مراجعة: هايلايت وسحابة وأشكال وملاحظات وقياس وقص صورة
- تصدير الصفحات صور 300 أو 600 أو 1200 DPI
- ترتيب الصفحات وسحبها من ملف لملف
- وضع قراءة بألوان مريحة للعين وليلي

### التحديثات

ورقة بتدوّر على نسخة جديدة مرة في اليوم وبتتحدّث بدوسة. مش بتبعت أي حاجة عنك أو عن ملفاتك، وتقدر تقفل ده من الإعدادات.

</div>

---

## License

Copyright (C) 2026 Shehab Ismail. GNU Affero General Public License v3, see [LICENSE](LICENSE). The PDF engine is [PyMuPDF / MuPDF](https://pymupdf.io) by Artifex (AGPL v3), the interface uses [Qt for Python](https://www.qt.io/qt-for-python) (LGPL v3), and printing uses [pypdfium2](https://github.com/pypdfium2-team/pypdfium2).
