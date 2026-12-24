"""AutoCAD hides a comment behind every word it plots. python tests/test_shx.py WORKDIR"""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pymupdf as fitz
from sonic import engine as E
W = sys.argv[1]; os.makedirs(W, exist_ok=True); F = W + "/shx.pdf"; N = 9000; bad = []
d = fitz.open(); p = d.new_page(width=1600, height=1100); p.insert_text((100, 100), "Sheet title here", fontsize=14); p.insert_text((100, 300), "Second line stays", fontsize=14)
xs = []
for i in range(N):
    x = d.get_new_xref(); xs.append(x); a, b = 20 + i % 150 * 10, 400 + i // 150 * 10
    d.update_object(x, f"<</Type/Annot/Subtype/Square/F 64/Border[0 0 0]/T(AutoCAD SHX Text)/Contents(w{i})/Rect[{a} {b} {a + 8} {b + 5}]>>")
d.xref_set_key(p.xref, "Annots", "[" + " ".join(f"{x} 0 R" for x in xs) + "]"); d.save(F); docs = {}
def go(name, limit, op, **a):
    t = time.time(); r = E.handle(fitz, docs, {"op": op, "doc": 1, "args": a})[0]; docs[1].flush(); t = time.time() - t      # the real engine also writes the step down after answering
    ok = t < limit; print("PASS" if ok else "FAIL", name, round(t, 2)); ok or bad.append(name); return r
def check(n, ok): print("PASS" if ok else "FAIL", n); ok or bad.append(n)
u = go("open", 5, "open", path=F, dir=W + "/shxw")["state"]["pages"][0][0]; D = docs[1]; count = lambda: len(D.doc[0].annot_xrefs())
check("hidden ones are not listed", go("comments", 4, "annots", uid=u, scale=1)["items"] == [])
s = [x for b in D.doc[0].get_text("dict")["blocks"] for l in b.get("lines", []) for x in l["spans"] if "title" in x["text"]][0]
go("edit text", 6, "edit_line", uid=u, ln={"raw": s["bbox"], "bbox": s["bbox"], "text": s["text"], "font": s["font"], "origin": s["origin"], "dir": (1, 0), "size": s["size"]}, text="Changed", style={"family": "Arial", "size": 14, "color": (0, 0, 0)})
t = D.doc[0].get_text(); check("new text in, old out, neighbour stays", "Changed" in t and "title" not in t and "Second line stays" in t); check("comments all still there", count() == N)
x = go("add box", 5, "add_annot", uid=u, kind="rect", pts=[(50, 50), (150, 90)], style={"color": (1, 0, 0), "width": 2, "opacity": 1, "fill": None})["xref"]
go("move box", 6, "set_annot_rect", uid=u, xref=x, rect=(60, 60, 160, 100)); check("one comment listed", len(go("comments again", 4, "annots", uid=u, scale=1)["items"]) == 1)
go("erase", 8, "erase", uid=u, rects=[(95, 280, 300, 310)]); check("erased", "Second" not in D.doc[0].get_text() and count() == N + 1)
go("snapshot", 3, "snapshot"); go("undo", 4, "undo"); check("undo brings it back", ("Second line stays" in D.doc[0].get_text(), count()) == (True, N + 1)); print(D.doc[0].get_text()[:80].split(chr(10)), count(), [h["label"] for h in D.hist], D.pos); D.close(); print("FAILS", bad)
