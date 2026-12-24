"""Saving carries nothing twice, and every page still looks exactly the same. python tests/test_size.py OUTDIR [more.pdf ...]"""
import os, shutil, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pymupdf as fitz
from sonic import engine as E, jobs
fitz.TOOLS.mupdf_display_errors(False); fitz.TOOLS.mupdf_display_warnings(False)
O = sys.argv[1] + "/size"; os.makedirs(O, exist_ok=True); fails = []; docs = {}; N = [0]
def check(n, ok, x=""): print("PASS" if ok else "FAIL", n, "" if ok else x); ok or fails.append(n)
def op(d, o, **a): return E.handle(fitz, docs, {"op": o, "doc": d, "args": a})[0]
def new(p): N[0] += 1; op(N[0], "open", path=p, dir=f"{O}/w{N[0]}"); return N[0]
def out(d, name="o", enc=None): s = op(d, "snapshot"); f = f"{O}/{name}.pdf"; jobs.save(fitz, {"file": s["file"], "dst": f, "pages": len(docs[d].pages), "enc": enc}, None); return s["file"], f
def pix(p): z = min(1, 900 / max(p.rect.width, p.rect.height)); return p.get_pixmap(matrix=fitz.Matrix(z, z)).samples
def same(a, b, most=8): a, b = fitz.open(a), fitz.open(b); return len(a) == len(b) and all(pix(a[i]) == pix(b[i]) and a[i].get_text() == b[i].get_text() and len(list(a[i].annots())) == len(list(b[i].annots())) for i in range(min(most, len(a))))
f = O + "/base.pdf"; d = fitz.open(); p = d.new_page(); p.insert_font("F", "C:/Windows/Fonts/arial.ttf"); p.insert_text((50, 100), "Shared font", fontname="F"); p.add_rect_annot((50, 200, 100, 250)); p.add_freetext_annot((50, 300, 200, 350), "hi"); d.new_page(); d.new_page(); d.save(f, deflate=True); d.close(); one = os.path.getsize(f)
d = new(f); u = [q["uid"] for q in docs[d].pages]
for _ in range(4): op(d, "insert_files", paths=[f], at=1)
a, b = out(d, "five"); check("five times the same file is hardly larger", os.path.getsize(b) < one * 1.15, (one, os.path.getsize(b))); check("looks the same", same(a, b, 15))
# equal pages stay independent after saving and opening again: comments, drawing, text
e = new(b); q = docs[e].pages; uu = [x["uid"] for x in q]; eq = [i for i in range(len(q)) if "Shared" in docs[e].doc[i].get_text()]; before = [pix(docs[e].doc[i]) for i in range(len(q))]
x = next(iter(docs[e].doc[eq[0]].annots())).xref; op(e, "set_annot_rect", uid=uu[eq[0]], xref=x, rect=(300, 200, 400, 300)); op(e, "erase", uid=uu[eq[1]], rects=[(40, 80, 200, 110)])
_, c = out(e, "five2"); r = fitz.open(c); check("changing one leaves its twins alone", [pix(r[i]) == before[i] for i in range(len(r))] == [i not in eq[:2] for i in range(len(r))], [pix(r[i]) == before[i] for i in range(len(r))]); r.close()
_, c = out(e, "locked", ("abc", "abc", -4)); r = fitz.open(c); check("with a password", r.needs_pass and r.authenticate("abc") and len(r) == len(q) and "Shared" in r[eq[2]].get_text()); r.close()
jobs.merge(fitz, {"paths": [f, f, f], "dst": O + "/m.pdf"}, lambda *_: None); check("merge", os.path.getsize(O + "/m.pdf") < one * 1.15 and len(fitz.open(O + "/m.pdf")) == 9)
for p in sys.argv[2:]:
    t = time.time(); d = new(p); a, b = out(d); s = time.time() - t; check(f"{os.path.basename(p)}: {os.path.getsize(p) // 1024} -> {os.path.getsize(b) // 1024} KB in {s:.1f}s, same look", os.path.getsize(b) <= os.path.getsize(p) * 1.01 and same(a, b))
for d in docs.values(): d.close()
print("FAILS:", fails)
