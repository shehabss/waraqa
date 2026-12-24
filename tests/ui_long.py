# 1500 pages in the side list: opens, resizes and moves without a wait, and the memory for small pages has a limit
import pymupdf
from sonic import pages as P
f = O + "/long1500.pdf"; d = pymupdf.open()
for i in range(1500): d.new_page().insert_text((60, 300), f"p{i + 1}", fontsize=150)
d.save(f); d.close(); w.resize(1300, 850); w.open_files([f]); t = w.tab(); check("open", until(lambda: t.ready and t.view.pages, 20))
def took(n, fn, most):
    a = time.perf_counter(); fn(); app.processEvents(); x = time.perf_counter() - a; print(f"{n}: {x * 1000:.0f} ms"); check(n, x < most, x)
took("panel opens", w.toggle_side, .5); L = w.side.list
took("wider", lambda: w.side.set_width(500), .4); took("two beside each other", lambda: w.side.bigger(-1), .4); took("one", lambda: w.side.bigger(1), .4)
took("last page", lambda: L.verticalScrollBar().setValue(L.verticalScrollBar().maximum()), .3); check("drawn there", until(lambda: t.thumbs.get(t.view.pages[-1].uid), 6))
a = time.perf_counter(); w.put_pages(t, t.uids([1499]), t, 0); check("moved", until(lambda: t.dirty, 8)); print(f"move 1500 to 1: {time.perf_counter() - a:.2f} s")
P.ROOM = 12 << 20
for k in range(12): L.verticalScrollBar().setValue(L.verticalScrollBar().maximum() * k // 12); wait(.35)
got = sum(v[1].sizeInBytes() for v in t.thumbs.values()) >> 20; check("memory has a limit", got <= 12, got); a, b = L.span(); check("what is seen stays", until(lambda: all(t.view.pages[i].uid in t.thumbs for i in range(a, b)), 5)); t.dirty = False
