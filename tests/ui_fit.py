# the top bar in every language, size and tab: do the names fit, and how wide must the window be?
st.setValue("dock", "top"); w.open_files([S + "/eng/in0.pdf"]); until(lambda: v().pages, 8)
for lang in ("en", "ar"):
    for size in (.85, 1.0, 1.25):
        st.setValue("lang", lang); st.setValue("size", size); w.look(); wait(.05); R = w.ribbon; w.resize(1900, 800); wait(.1); need = {}
        for key, *_ in R.TABS:
            R.open_(key); wait(.05)
            for b in R.b.values(): b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
            R.rh.invalidate(); need[key] = w.width() - R.row.width() + R.rh.sizeHint().width()
        print(lang, size, need)
        for width in (1900, 1500, 1366, 1200, 980):
            w.resize(width, 800); wait(.05)
            for key, *_ in R.TABS:
                R.open_(key); app.processEvents(); app.processEvents(); a, b = R.rh.sizeHint().width(), R.row.width(); wait(.04); a2 = R.rh.sizeHint().width()
                check(f"{lang} {size} {width} {key}", a <= b and a2 <= R.row.width(), (a, a2, b, R.row.width(), w.width()))
