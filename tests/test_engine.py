"""Drives the engine and render helper directly (no window)."""
import os, shutil, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pymupdf as fitz
from sonic import engine, render_worker as rw
from sonic.textutil import fold, clean
OUT = sys.argv[1] if len(sys.argv) > 1 else tempfile.mkdtemp()
os.makedirs(OUT, exist_ok=True)
AR = "السلام عليكم المشروع 123"
def sample(p, rot=0):
    d = fitz.open()
    for i in range(4):
        pg = d.new_page()
        pg.insert_text((72, 100), f"Hello World line {i}", fontsize=14)
        pg.insert_text((72, 116), "Second line close below", fontsize=14)
        pg.insert_text((300, 400), "Vertical text", fontsize=14, rotate=90)
        pg.insert_htmlbox(fitz.Rect(72, 150, 500, 200), f'<p dir="rtl" style="font-family:uf;font-size:18px">{AR}</p>',
                          css="@font-face{font-family:uf;src:url(arial.ttf)}", archive=fitz.Archive("C:/Windows/Fonts"))
        pg.draw_rect(fitz.Rect(72, 500, 272, 600), color=(0, 0, 1), fill=(.8, .9, 1))
        if rot: pg.set_rotation(rot)
    d.set_toc([[1, "First", 1], [1, "Third", 3]])
    d.save(p)
docs = {}
def call(op, **a):
    r, b = engine.handle(fitz, docs, {"op": op, "doc": 1, "args": a})
    if 1 in docs: docs[1].flush()
    return (r, b) if op == "annots" else r
def text(n=0):
    return clean(docs[1].doc[n].get_text())
def lines(st, n=0):
    p = st["pages"][n]; return rw.page_text(fitz, src.doc(p[1]), p[2])
src = rw.Sources(fitz)
ST = {"color": (1, 0, 0), "width": 2}
fails = []
def check(name, ok, extra=""):
    print(("PASS " if ok else "FAIL ") + name, extra if not ok else "")
    if not ok: fails.append(name)
def shot(name, n=0):
    docs[1].doc[n].get_pixmap(dpi=80).save(f"{OUT}/{name}.png")
def run(rot):
    f = f"{OUT}/in{rot}.pdf"; sample(f, rot); tag = f"r{rot} "
    docs.clear()
    st = call("open", path=f, dir=f"{OUT}/w{rot}")["state"]; u = st["pages"][0][0]
    ch, bx, ln, lk = lines(st)
    check(tag + "lines", [l["text"] for l in ln][:2] == ["Hello World line 0", "Second line close below"], [l["text"] for l in ln])
    check(tag + "find arabic", len(rw.find_in(ch, bx, fold("المشروع"))) == 1)
    L = next(l for l in ln if l["text"].startswith("Hello"))
    s = {"family": "Arial", "size": L["size"], "color": (0, 0, 0)}
    st = call("edit_line", uid=u, ln=L, text="Edited line OK", style=s)["state"]
    t = text(); check(tag + "edit latin", "Edited line OK" in t and "Hello" not in t and "Second line close below" in t, t)
    ln = lines(st)[2]; L = next(l for l in ln if "المشروع" in l["text"])
    st = call("edit_line", uid=u, ln=L, text="تم تعديل النص بنجاح", style={"family": "Arial", "size": 18, "color": (0, .4, 0)})["state"]
    tt = [l["text"] for l in lines(st)[2]]; check(tag + "edit arabic", "تم تعديل النص بنجاح" in tt, tt)
    L = next(l for l in lines(st)[2] if l["text"] == "Vertical text")
    st = call("edit_line", uid=u, ln=L, text="Vertical NEW", style={"family": "Arial", "size": 14, "color": (1, 0, 0)})["state"]
    N = [l for l in lines(st)[2] if l["text"] == "Vertical NEW"]
    check(tag + "edit vertical", bool(N) and abs(N[0]["origin"][0] - L["origin"][0]) < 1 and abs(N[0]["origin"][1] - L["origin"][1]) < 1.5 and N[0]["dir"] == L["dir"], (L, N))
    for i, k in enumerate(["rect", "ellipse", "line", "arrow", "cloud"]):
        r = call("add_annot", uid=u, kind=k, pts=[(60 + i * 90, 300), (130 + i * 90, 360)], style=ST); x = r["xref"]
        it = next(q for q in call("annots", uid=u, scale=1)[0]["items"] if q["xref"] == x)["rect"]
        check(tag + k + " place", abs(it[0] - (60 + i * 90)) < 12 and abs(it[3] - 360) < 15, it)
        call("set_annot_rect", uid=u, xref=x, rect=[it[0], it[1] + 80, it[2], it[3] + 80])
        i2 = next(q for q in call("annots", uid=u, scale=1)[0]["items"] if q["xref"] == x)["rect"]
        check(tag + k + " move", abs(i2[1] - it[1] - 80) < 2.5 and abs(i2[0] - it[0]) < 2.5, (it, i2))
    call("add_annot", uid=u, kind="highlight", pts=[], style={"color": (1, .9, 0), "rects": [(300, 90, 400, 110)]})
    call("add_annot", uid=u, kind="pen", pts=[(300, 200), (320, 220), (350, 205)], style=ST)
    call("add_annot", uid=u, kind="note", pts=[(450, 100)], style=ST, text="hi")
    r = call("add_text", uid=u, pt=(300, 230), text="Note نص\nسطر تاني", style={"family": "Arial", "size": 16, "color": (.5, 0, .5)})
    it = next(q for q in call("annots", uid=u, scale=1)[0]["items"] if q["xref"] == r["xref"])["rect"]
    check(tag + "text place", abs(it[0] - 300) < 2 and abs(it[1] - 230) < 2 and it[2] - it[0] > it[3] - it[1], it)
    call("add_image", uid=u, rect=(400, 480, 560, 600), path=f"{OUT}/pic.png")
    st = call("erase", uid=u, rects=[(60, 60, 200, 80)])["state"]
    shot(f"all_r{rot}"); p = st["pages"][0]
    dl = rw.build_dl(fitz, src.doc(p[1]), p[2], p[7]); dl.get_pixmap(matrix=fitz.Matrix(1, 1)).save(f"{OUT}/content_r{rot}.png")
    n0 = len(call("annots", uid=u, scale=1)[0]["items"]); k = 0
    while True:
        st = call("undo")["state"]; k += 1
        if not st["undo"]: break
    check(tag + "undo all", "Hello World line 0" in text() and not call("annots", uid=u, scale=1)[0]["items"] and not st["dirty"], k)
    for _ in range(k): st = call("redo")["state"]
    check(tag + "redo all", len(call("annots", uid=u, scale=1)[0]["items"]) == n0 and st["redo"] is None)
fitz.Pixmap(fitz.csRGB, fitz.IRect(0, 0, 200, 100), False).save(f"{OUT}/pic.png")
run(0); run(90)
# pages
us = [p[0] for p in docs[1].state()["pages"]]
st = call("move_pages", uids=[us[0]], before=4)["state"]; check("move", [p[0] for p in st["pages"]] == us[1:] + us[:1] and "line 1" in text(0) and "Edited" in text(3))
st = call("rotate", uids=[us[1]], deg=90)["state"]; check("rotate", st["pages"][0][3] < st["pages"][0][4])
r = call("insert_files", paths=[f"{OUT}/in0.pdf", f"{OUT}/pic.png"], at=2); check("insert", len(r["state"]["pages"]) == 9 and docs[1].doc.page_count == 9)
r = call("duplicate", uids=[us[0]]); check("dup", len(r["state"]["pages"]) == 10)
r = call("insert_blank", at=0); st = r["state"]; check("blank", not text(0).strip())
st = call("delete_pages", uids=r["new"])["state"]; check("delete", len(st["pages"]) == 10)
st = call("crop", uids=[us[1]], rect=(50, 50, 400, 500))["state"]; p = next(p for p in st["pages"] if p[0] == us[1]); check("crop", abs(p[3] - 350) < 1 and abs(p[4] - 450) < 1, p)
al = [p[0] for p in st["pages"]]
call("overlay_text", text="DRAFT مسودة", style={"family": "Arial", "size": 60, "color": (1, 0, 0)}, where="center", uids=al, angle=45, opacity=.25)
call("overlay_text", text="Page {n} / {total}", style={"family": "Arial", "size": 10, "color": (0, 0, 0)}, where="bottom-center", uids=al)
check("numbers", "Page 3 / 10" in text(2), text(2)); shot("wm", 2); shot("wm9", 9)
call("flatten"); check("flatten", not list(docs[1].doc[0].annots()))
call("close"); print("FAILS:", fails); sys.exit(bool(fails))
