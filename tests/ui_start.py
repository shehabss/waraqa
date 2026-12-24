# the program must start, open a file and switch tools with any saved look: ui_probe.py OUT start dock=top size=1.45 ...
wait(.2); check("home", w.tab() is None and (w.ribbon is not None) == (st.value("dock") == "top")); shot("start_home")
w.open_files([S + "/eng/in0.pdf"]); check("opens", until(lambda: v().pages and v().cache[v().pages[0].uid].base is not None, 8))
for k in ("hl", "move", "edit", "select"): w.actions_[k].trigger(); wait(.05); check(k, v().tool == k)
w.close_tab(0); wait(.2); check("back home", w.tab() is None); shot("start_closed")
