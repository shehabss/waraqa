# ورقة · Waraqa

برنامج PDF سريع لويندوز: فتح، طباعة، تعديل النص والصور، مراجعة، تحويل لصور، ونقل الصفحات بين الملفات. بالعربي والإنجليزي، وشغال كويس مع رسومات الكاد التقيلة.

A fast PDF reader and editor for Windows, in Arabic and English, made for heavy CAD sheets too.

## التنزيل · Download

[**Waraqa-Setup.exe**](https://github.com/shehabss/waraqa/releases/latest/download/Waraqa-Setup.exe) (Windows 10 / 11, 64-bit)

- دبل كليك وبيتسطّب، من غير صلاحيات Admin. · One click, no admin rights.
- لو ويندوز قال "Windows protected your PC": دوس **More info** وبعدين **Run anyway**. الرسالة دي بتظهر لأن البرنامج مش عليه توقيع مدفوع.
- لما تنزل نسخة جديدة، البرنامج بيقولك وبيتحدّث بدوسة. مش بيبعت أي حاجة عنك أو عن ملفاتك، وتقدر تقفل ده من الإعدادات. · It tells you about new versions; nothing about you or your files is sent, and this can be switched off in Settings.

## البناء من الكود · Build

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
powershell -ExecutionPolicy Bypass -File build_tools\build.ps1
```

## License

Copyright (C) 2026 Shehab Ismail. GNU Affero General Public License v3 (see `LICENSE`). The PDF engine is [PyMuPDF / MuPDF](https://pymupdf.io) by Artifex (AGPL v3). The interface uses [Qt for Python](https://www.qt.io/qt-for-python) (LGPL v3), printing uses [pypdfium2](https://github.com/pypdfium2-team/pypdfium2).
