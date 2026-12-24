# a heavy sheet moves to its own window at once, already drawn, while the first window stays usable
w.resize(1300, 850); w.open_files([S + "/cad.pdf", S + "/eng/in0.pdf"]); t = w.docs[0]; w.tabs.setCurrentIndex(0)
check("sheet drawn", until(lambda: t.view.pages and t.view.cache[t.view.pages[0].uid].base is not None, 20)); wait(.3); old = t.view.cache[t.view.pages[0].uid].base
a = time.perf_counter(); w.send(t); app.processEvents(); d = time.perf_counter() - a; print(f"moved in {d:.2f}s"); n = w.hub.windows[1]
check("quick", d < .8, d); check("picture came along", t.view.cache[t.view.pages[0].uid].base is not None and n.isVisible()); n.grab().save(f"{O}/winheavy.png")
a = time.perf_counter(); check("other file draws", until(lambda: v().pages and v().cache[v().pages[0].uid].base is not None, 5)); print(f"other window ready {time.perf_counter()-a:.2f}s")
a = time.perf_counter(); n.send(t, w); app.processEvents(); print(f"back in {time.perf_counter()-a:.2f}s"); wait(.2); check("one window again", len(w.hub.windows) == 1 and w.tab() is t)
