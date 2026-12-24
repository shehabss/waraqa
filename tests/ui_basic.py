from sonic import theme
if theme.LANG != "ar": w.toggle_lang()
w.look()
wait(.3); shot("home")
t = time.perf_counter(); w.open_files([S + "/eng/in0.pdf"])
check("open", until(lambda: v().pages and v().cache[v().pages[0].uid].base is not None)); print(f"open->visible {time.perf_counter()-t:.2f}s")
until(lambda: v().cache[v().pages[0].uid].text)
shot("doc")
c = lambda i=0: v().cache[v().pages[i].uid]
# box
w.set_tool("rect"); drag(P(0, 80, 220), P(0, 240, 280)); check("box", until(lambda: len(c().items) == 1), c().items)
w.set_tool("cloud"); drag(P(0, 300, 220), P(0, 480, 300)); check("cloud", until(lambda: len(c().items) == 2))
w.set_tool("arrow"); drag(P(0, 260, 330), P(0, 200, 285)); check("arrow", until(lambda: len(c().items) == 3))
w.set_tool("hl"); drag(P(0, 74, 95), P(0, 170, 96)); check("smart highlight", until(lambda: len(c().items) == 4)); wait(.1); check("options strip", w.caps.width() > 250, w.caps.size()); shot("review")
r = c().items[-1]["rect"]; check("highlight follows text", r[3] - r[1] < 30 and r[2] - r[0] > 70, r)
# type text
w.set_tool("text"); QTest.mouseClick(v().viewport(), Qt.LeftButton, Qt.NoModifier, P(0, 90, 330)); wait(.1)
check("inline editor", v().editor is not None)
v().editor.setPlainText("ملاحظة: راجع المقاس هنا\nCheck this dimension"); wait(.1); shot("typing")
QTest.mouseClick(v().viewport(), Qt.LeftButton, Qt.NoModifier, P(0, 500, 700)); check("text added", until(lambda: len(c().items) == 5))
# edit existing
w.set_tool("edit"); wait(.1); QTest.mouseClick(v().viewport(), Qt.LeftButton, Qt.NoModifier, P(0, 100, 96)); wait(.1)
check("edit opens", v().editor is not None and v().editor.toPlainText() == "Hello World line 0", v().editor and v().editor.toPlainText()); shot("editing")
QTest.keyClicks(v().editor, "Sonic is fast"); QTest.keyClick(v().editor, Qt.Key_Return)
check("text edited", until(lambda: c().text and any("Sonic is fast" == l["text"] for l in c().text["lines"])), c().text and [l["text"] for l in c().text["lines"]])
check("markups kept", until(lambda: len(c().items) == 5))
w.set_tool("select"); drag(P(0, 80, 250), P(0, 110, 420)); check("move box", until(lambda: any(abs(i["rect"][1] - 389) < 6 for i in c().items)), [i["rect"] for i in c().items])
wait(.3); shot("after")
n = len(c().items); QTest.keyClick(v(), Qt.Key_Delete); check("delete annot", until(lambda: len(c().items) == n - 1))
w.tab().undo(); check("undo", until(lambda: len(c().items) == n))
w.set_tool("erase"); drag(P(0, 60, 480), P(0, 300, 620)); check("erase", until(lambda: "erase" == w.tab().can_undo))
w.toggle_side(); wait(.6); shot("side")
w.find.open_(); w.find.e.setText("المشروع"); check("find arabic", until(lambda: len(v().hits) == 4), len(v().hits)); wait(.2); shot("find"); w.find.close_()
w.palette.popup(); wait(.1); shot("palette"); w.palette.e.setText("صور"); wait(.05); check("palette search", w.palette.l.count() >= 2, w.palette.l.count()); w.palette.hide()
out = O + "/saved.pdf"; os.path.exists(out) and os.remove(out)
w.tab().save(out); check("save", until(lambda: os.path.exists(out) and not w.tab().dirty))
class Clip:                      # never touch the real clipboard
    im = None
    def setText(self, t): pass
clip = Clip(); A.clip.put_image = lambda im, o=0: setattr(clip, "im", im) or True; A.QApplication.clipboard = staticmethod(lambda: clip)
w.set_tool("snip"); drag(P(0, 60, 200), P(0, 260, 300)); check("snip", until(lambda: clip.im and clip.im.width() > 700), clip.im)
check("snip card", w.card.isVisible() and w.card.pic.isVisible()); shot("snipcard"); st.setValue("theme","light"); w.look(); wait(.4); shot("light"); w.toggle_lang(); wait(.4); shot("en")
check("tabs survive rebuild", len(w.all_tabs()) == 1 and v().pages)
