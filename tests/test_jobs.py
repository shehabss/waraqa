"""Jobs + printing. Prints only to 'Microsoft Print to PDF' (a file), never to paper."""
import os, sys, time
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pymupdf as fitz
from sonic import jobs, winprint
if __name__ == "__main__":
    S = sys.argv[1]; O = S + "/jobs"; os.makedirs(O, exist_ok=True)
    inp = S + "/eng/in0.pdf"; pr = lambda *a: None; fails = []
    def check(n, ok, x=""):
        print("PASS" if ok else "FAIL", n, "" if ok else x)
        if not ok: fails.append(n)
    def T(n, f):
        t = time.perf_counter(); r = f(); print(f"  [{n}: {(time.perf_counter()-t)*1000:.0f} ms]"); return r
    part = sys.argv[2]
    if part == "jobs":
        dst = O + "/saved.pdf"
        T("save", lambda: jobs.save(fitz, {"file": inp, "dst": dst, "pages": 4, "enc": ("abc", "abc", -4)}, pr))
        d = fitz.open(dst); check("encrypted", d.needs_pass and d.authenticate("abc") and d.page_count == 4)
        jobs.extract(fitz, {"file": inp, "dst": O + "/ex.pdf", "pages": [2, 0]}, pr); d = fitz.open(O + "/ex.pdf"); check("extract", "line 2" in d[0].get_text().replace("\xa0", " "))
        jobs.merge(fitz, {"paths": [inp, S + "/eng/pic.png", inp], "dst": O + "/m.pdf"}, pr); d = fitz.open(O + "/m.pdf"); check("merge", d.page_count == 9 and len(d.get_toc()) == 7, d.get_toc())
        r = jobs.export_images(fitz, {"file": inp, "pages": [0], "dpi": 600, "fmt": "png", "folder": O, "name": "p"}, pr); check("600dpi", r["files"][0][1] == 4959 or abs(r["files"][0][1] - 4958) < 3, r)
        for f in ("jpg", "tif"):
            r = jobs.export_images(fitz, {"file": inp, "pages": [0, 1], "dpi": 300, "fmt": f, "folder": O, "name": "p", "gray": f == "tif"}, pr); check(f, len(r["files"]) == 2)
        from PIL import Image; im = Image.open(O + "/p_1.jpg"); check("dpi tag", round(im.info["dpi"][0]) == 300, im.info)
        r = jobs.compress(fitz, {"file": inp, "dst": O + "/c.pdf", "level": "medium", "before": os.path.getsize(inp)}, pr); check("compress", r["after"] <= r["before"] * 1.05, r)
        jobs.to_text(fitz, {"file": inp, "dst": O + "/t.txt"}, pr); check("text", "المشروع" in open(O + "/t.txt", encoding="utf-8-sig").read())
        d = fitz.open(inp); d[1].insert_text((100, 700), "NEW PART", fontsize=30); d[1].draw_rect(fitz.Rect(70, 495, 280, 610), color=(1, 1, 1), fill=(1, 1, 1)); d.save(O + "/rev.pdf")
        r = jobs.compare(fitz, {"old": inp, "file": O + "/rev.pdf", "dst": O + "/cmp.pdf"}, pr); check("compare", r["changed"] == [2], r["changed"]); fitz.open(O + "/cmp.pdf")[1].get_pixmap(dpi=60).save(O + "/cmp.png")
    elif part == "cadimg":
        r = T("CAD A1 300dpi png", lambda: jobs.export_images(fitz, {"file": S + "/cad.pdf", "pages": [0], "dpi": 300, "fmt": "png", "folder": O, "name": "cad"}, pr)); check("cad", r["files"][0][1] > 9900, r)
    else:
        n, dflt = T("printer list", winprint.printers); check("printers", "Microsoft Print to PDF" in n and dflt != "", (n, dflt))
        P = "Microsoft Print to PDF"; c = T("caps", lambda: winprint.caps(P)); print("  papers", [p[1] for p in c["papers"]], c["color"], c["duplex"])
        base = dict(printer=P, devmode=c["devmode"], papers=c["papers"], paper="auto", orient="auto", scale="shrink", copies=1, color=True, dpi=300, title="Sonic test")
        for mode, f, pages in (("vector", inp, [0, 1]), ("image", S + "/eng/in90.pdf", [0]), ("auto", S + "/cad.pdf", [0])):
            o = f"{O}/print_{mode}.pdf"
            if os.path.exists(o): os.remove(o)
            r = T("print " + mode, lambda: winprint.print_doc(fitz, dict(base, file=f, pages=pages, mode=mode, output=os.path.abspath(o), color=mode != "image"), pr, lambda: False))
            for _ in range(100):
                try:
                    d = fitz.open(o)
                    if d.page_count: break
                except Exception: pass
                time.sleep(.2)
            check("print " + mode, d.page_count == len(pages), d.page_count); print("  size", d[0].rect, os.path.getsize(o)); d[0].get_pixmap(dpi=60).save(f"{O}/print_{mode}.png")
    print("FAILS", fails); sys.exit(bool(fails))
