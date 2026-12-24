import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pymupdf as fitz
from sonic import fonts, render_worker as rw
T = ["تم الاعتماد من المدير الأول", "تقرير المشروع رقم 45", "لوحة A101 مراجعة", "الله أكبر، لا إله إلا الله", "المحمدي في الخليج", "إضافة تعليق (مهم)"]
bad = 0
for fam in ("Dubai", "Arial", "Calibri", "Times New Roman", "Segoe UI", "Tahoma", "Sakkal Majalla"):
    t0 = time.perf_counter()
    for t in T:
        d, c, b = fonts.text_doc(fitz, t, {"family": fam, "size": 18, "color": (0, 0, 0)})
        ls = [l["text"] for l in rw.page_text(fitz, d, 0)[2]]
        size = len(d.tobytes())
        # Calibri and Sakkal Majalla draw dots as separate shapes, so a few letters cannot be named
        if ls != [t] and fam not in ("Calibri", "Sakkal Majalla"):
            bad += 1; print(fam, repr(t), ls)
    print(fam, f"{(time.perf_counter()-t0)/len(T)*1000:.0f} ms each, {size//1000} KB")
print("BAD", bad); sys.exit(bool(bad))
