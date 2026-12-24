t = time.perf_counter(); w.open_files([S + "/cad.pdf"])
c = lambda i=0: v().cache[v().pages[i].uid]
check("cad visible", until(lambda: v().pages and c().base is not None)); print(f"CAD open->visible {time.perf_counter()-t:.2f}s"); shot("cad_fast")
def sharp():
    s = v().zoom * v().dpr(); vis = v().visible()
    return not v().settle.isActive() and all((not (T_ := v()._tiles(i, s)) and c(i).base is not None) or (T_ and all(k in c(i).tiles for k, _ in T_)) for i in vis)
check("cad sharp", until(sharp)); print(f"CAD open->sharp {time.perf_counter()-t:.2f}s"); shot("cad_sharp")
check("hq cached", until(lambda: c().hq_ck is not None, 20)); print(f"hq ready {time.perf_counter()-t:.2f}s")
# worst frame while zooming and scrolling
worst = 0; blank = 0
def frame():
    global worst
    a = time.perf_counter(); v().viewport().repaint(); app.processEvents(); worst = max(worst, time.perf_counter() - a)
for k in range(12): v().set_zoom(v().zoom * 1.15, QPointF(700, 400)); frame()
for k in range(40): v().verticalScrollBar().setValue(v().verticalScrollBar().value() + 25); frame()
print(f"zoom/scroll worst frame {worst*1000:.0f} ms"); check("stays fluid", worst < .1, worst)
shot("cad_zoom_instant"); t = time.perf_counter(); check("zoom sharp", until(sharp)); print(f"sharp after zoom {time.perf_counter()-t:.2f}s"); shot("cad_zoom")
v().fit("page"); t = time.perf_counter(); wait(.12); check("back to fit is instant", until(sharp, 3)); print(f"back to fit sharp {time.perf_counter()-t:.2f}s")
w.set_tool("rect"); t = time.perf_counter(); drag(P(0, 300, 300), P(0, 700, 600)); check("markup on cad", until(lambda: any(i["live"] for i in c().items))); print(f"markup {time.perf_counter()-t:.2f}s"); check("no re-render", c().base is not None and c().hq_ck == v().ck(v().pages[0]))
