"""Waraqa.exe --selftest sample.pdf heavy.pdf outdir : checks the packaged build without a window."""
import json
import os
import time
import traceback


def run(ctx, args):
    from . import procs
    sample, heavy, out = (os.path.abspath(a) for a in args)
    os.makedirs(out, exist_ok=True)
    log = {}
    conns = {k: procs.spawn(ctx, k) for k in ("engine", "render", "jobs", "print")}
    n = 0

    def ask(kind, msg):
        nonlocal n
        n += 1
        c = conns[kind][1]
        c.send({"id": n, **msg})
        while True:
            if not c.poll(60):
                raise TimeoutError(kind)
            r = c.recv()
            b = c.recv_bytes() if r.get("bin") else None
            if "progress" in r:
                continue
            if r.get("err"):
                raise RuntimeError(r.get("trace") or r["err"])
            return r, b

    def step(name, fn):
        t = time.perf_counter()
        try:
            fn()
            log[name] = f"ok {time.perf_counter() - t:.2f}s"
        except Exception:
            log[name] = "FAILED " + traceback.format_exc()[-900:]
    job = lambda job_, **a: ask("jobs", {"job": job_, "args": a})[0]["res"]
    st = {}

    def edit():
        r = ask("engine", {"op": "open", "doc": 1, "args": {"path": sample, "dir": out + "/work"}})[0]["res"]
        u = r["state"]["pages"][0][0]
        ask("engine", {"op": "add_text", "doc": 1, "args": dict(uid=u, pt=(100, 300), text="تم الاعتماد\nApproved", style={
            "family": "Dubai", "size": 18, "color": (0, 0, .6)})})
        ask("engine", {"op": "erase", "doc": 1, "args": dict(uid=u, rects=[(60, 480, 300, 620)])})
        st["snap"] = ask("engine", {"op": "snapshot", "doc": 1})[0]["res"]["file"]

    def move():
        r = ask("engine", {"op": "open", "doc": 2, "args": {"path": sample, "dir": out + "/work2"}})[0]["res"]
        u = r["state"]["pages"][0][0]
        ask("engine", {"op": "objects", "doc": 2, "args": {"uid": u}})
        ask("engine", {"op": "move_area", "doc": 2, "args": dict(uid=u, rect=(40, 60, 400, 160), to=(60, 200, 420, 300))})

    def printing():
        p = "Microsoft Print to PDF"
        c = ask("print", {"job": "caps", "args": {"printer": p}})[0]["res"]
        ask("print", {"job": "print", "args": dict(printer=p, devmode=c["devmode"], papers=c["papers"], paper="auto", orient="auto", scale="fit",
                                                   copies=1, color=True, dpi=300, title="t", mode="auto", file=st["snap"], pages=[0], output=out + "\\print.pdf")})
    def read():
        from . import ocr
        have = ocr.languages()
        if have:                                           # a Windows with no reading language has nothing to check
            import pymupdf
            d = pymupdf.open()                             # the first page again, as a scan would have it
            d.new_page().insert_image((0, 0, 595, 842), filename=out + "/p_1.png")
            d.save(out + "/scan.pdf")
            d.close()
            r = job("read_words", file=out + "/scan.pdf", langs=ocr.choose(have), all=False)
            if not r["words"]:
                raise RuntimeError(f"nothing read {r['count']} {have}")
    step("edit", edit)
    step("move", move)
    step("render", lambda: ask("render", {"k": "render", "src": st["snap"], "idx": 0, "scale": 2, "auto": True}))
    step("save", lambda: job("save", file=st["snap"], dst=out + "/saved.pdf", pages=4, enc=None))
    step("png600", lambda: job("export_images", file=st["snap"], pages=[0], dpi=600, fmt="png", folder=out, name="p"))
    step("cad300", lambda: job("export_images", file=heavy, pages=[0], dpi=300, fmt="png", folder=out, name="cad"))
    step("tif", lambda: job("export_images", file=st["snap"], pages=[0], dpi=300, fmt="tif", folder=out, name="t"))
    step("compress", lambda: job("compress", file=st["snap"], dst=out + "/small.pdf", level="medium", before=1))
    step("compare", lambda: job("compare", old=sample, file=st["snap"], dst=out + "/cmp.pdf"))
    step("print", printing)
    step("ocr", read)
    with open(out + "/selftest.json", "w", encoding="utf-8") as f:
        json.dump(log, f, indent=1)
    for p, c in conns.values():
        c.close()
    return 0
