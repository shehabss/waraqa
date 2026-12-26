# new versions: looking, the message, download with a broken line, a damaged file, cancel, closing with unsaved work. Everything from a server on this computer
import hashlib, http.server, json, threading
from sonic import update as U, VERSION
from sonic.settings import Settings
body = os.urandom(3_000_000); D = dict(v="9.1.0", cut=0, slow=0, bad=False, down=False, ranges=[], hits=[], sha=hashlib.sha256(body).hexdigest())
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_GET(self):
        D["hits"].append(self.path); D["ua"] = dict(self.headers)
        if D["down"]: return self.send_error(503)
        if self.path.endswith("/update.json"): b = json.dumps(dict(version=D["v"], size=len(body), sha256=D["sha"], notes=dict(ar="زوم أعلى وتحديث لوحده", en="Deeper zoom"))).encode(); st = 0
        elif self.path == f"/download/v{D['v']}/Waraqa-Setup.exe": b = (b"x" * len(body) if D["bad"] else body); st = int((self.headers.get("Range") or "bytes=0-")[6:-1])
        else: return self.send_error(404)
        if st: D["ranges"].append(st)
        self.send_response(206 if st else 200); self.send_header("Content-Length", str(len(b) - st)); self.end_headers()
        for k in range(st, len(b), 1 << 17):
            if D["cut"] and k - st > 1_000_000: D["cut"] -= 1; self.connection.close(); return
            try: self.wfile.write(b[k:k + (1 << 17)])
            except OSError: return
            time.sleep(D["slow"])
srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), H); threading.Thread(target=srv.serve_forever, daemon=True).start()
os.environ["WARAQA_UPDATES"] = f"http://127.0.0.1:{srv.server_port}"
card = lambda: [b for b in w.card.findChildren(A.QPushButton) if b.isVisible()]; folder = os.path.join(A.data_dir(), "update")
check("numbers compare", U.number("1.10.0") > U.number("1.9.9") and U.number("1.9") == U.number("1.9.0"))
for bad in ("1", "1.x", "../1.2", 5):
    try: U.number(bad); check(f"refuses {bad}", False)
    except ValueError: pass
os.environ["WARAQA_UPDATES"] = "http://example.com"; from sonic import UPDATES; check("no other address from outside", U.place() == UPDATES); os.environ["WARAQA_UPDATES"] = f"http://127.0.0.1:{srv.server_port}"
D["v"] = VERSION; w.look_for_update(); until(lambda: st.value("updlast"), 5); wait(.1); check("same version: silent", not w.card.isVisible() and not w.toast_.isVisible())
n = len(D["hits"]); w.look_for_update(); wait(.3); check("once a day", len(D["hits"]) == n)
D["down"] = True; st.remove("updlast"); w.look_for_update(); wait(.5); check("no connection: silent", not w.card.isVisible() and not w.toast_.isVisible()); D["down"] = False
st.setValue("updates", "0"); n = len(D["hits"]); w.look_for_update(); wait(.3); check("switched off", len(D["hits"]) == n); st.setValue("updates", "1")
d = Settings(w, 3); d.show(); wait(.1); d.check(); until(lambda: d.said.text().strip() and d.upd.isEnabled(), 5); check("button says newest", d.said.text() in ("عندك آخر نسخة.", "You have the newest version."), d.said.text()); d.grab().save(O + "/upd_about.png")
D["down"] = True; d.check(); until(lambda: d.upd.isEnabled(), 5); check("button says no internet", "النت" in d.said.text() or "internet" in d.said.text(), d.said.text()); D["down"] = False; d.close()
d = Settings(w, 0); d.show(); wait(.1); d.grab().save(O + "/upd_general.png"); d.close()
import shutil; shutil.copyfile(S + "/eng/in0.pdf", O + "/up1.pdf"); shutil.copyfile(S + "/eng/in90.pdf", O + "/up2.pdf"); w.open_files([O + "/up1.pdf", O + "/up2.pdf"]); until(lambda: all(t.ready for t in w.docs) and len(w.docs) == 2)
D["v"] = "9.1.0"; st.remove("updlast"); w.look_for_update(); until(lambda: w.card.isVisible(), 5); wait(.3); check("message comes", w.card.isVisible() and "9.1.0" in w.card.t.text(), w.card.t.text()); shot("upd_offer")
[b for b in card() if b.text() in ("بعدين", "Later")][0].click(); check("later: gone", not w.card.isVisible()); n = len(D["hits"]); w.look_for_update(True); until(lambda: len(D["hits"]) > n, 5); wait(.4); check("looks at every start, but keeps to later", len(D["hits"]) == n + 1 and not w.card.isVisible())
st.setValue("updwait", f"9.1.0 {int(time.time()) - 80000}"); w.look_for_update(True); until(lambda: w.card.isVisible(), 5); check("asks again the next day", w.card.isVisible()); st.setValue("updwait", f"9.0.9 {int(time.time())}"); w.card.hide(); w.look_for_update(True); until(lambda: w.card.isVisible(), 5); check("a newer one is told at once", w.card.isVisible()); wait(.2)
ua = D["ua"]; check("nothing personal is sent", set(k.lower() for k in ua) <= {"host", "user-agent", "accept-encoding", "connection"} and ua.get("User-Agent") == "Waraqa", ua)
D["slow"] = .04; card()[0].click(); until(lambda: D["hits"][-1].endswith("exe"), 5); wait(.5); check("shows progress", w.toast_.p.isVisible() and 0 < w.toast_.p.value() < w.toast_.p.maximum()); shot("upd_load")
w.toast_.b.click(); wait(.5); check("cancel stops it", not w.hub.updater.loading and not w.card.isVisible() and not w.toast_.isVisible()); part = [f for f in os.listdir(folder) if f.endswith(".part")]; check("what came is kept", len(part) == 1 and os.path.getsize(folder + "/" + part[0]) > 0)
D["slow"] = 0; D["cut"] = 1; w.get_update(); until(lambda: w.card.isVisible(), 15); check("goes on after a cut", w.card.isVisible() and len(D["ranges"]) >= 2 and D["ranges"][0] > 0, D["ranges"]); wait(.2); shot("upd_ready")
got = [f for f in os.listdir(folder)]; check("file is whole", got == ["Waraqa Setup 9.1.0.exe"] and open(folder + "/" + got[0], "rb").read() == body, got)
os.remove(folder + "/" + got[0]); D["bad"] = True; w.card.hide(); w.get_update(); until(lambda: not w.hub.updater.loading, 8); wait(.2); check("damaged file refused", not os.listdir(folder) and not w.card.isVisible() and w.toast_.isVisible(), os.listdir(folder)); D["bad"] = False
w.get_update(); until(lambda: w.card.isVisible(), 8)
# closing for it: cancel at "save?" keeps everything, then "don't save" closes both windows
w.send(w.docs[1]); until(lambda: len(w.hub.windows) == 2, 3); wait(.3); t = w.docs[0]; r = []; t.op("rotate", lambda x: r.append(x), uids=[t.view.pages[0].uid], deg=90); until(lambda: r, 5); wait(.2); check("something is unsaved", t.dirty)
from PySide6.QtCore import QTimer
def press(k, seen=[]):
    m = app.activeModalWidget()
    if not isinstance(m, A.QMessageBox): return QTimer.singleShot(40, lambda: press(k))
    seen.append(1); m.buttons(); [b for b in m.buttons() if m.buttonRole(b) == k][0].click()
f = folder + "/Waraqa Setup 9.1.0.exe"; w.hub.last = w; w.front(); QTimer.singleShot(50, lambda: press(A.QMessageBox.RejectRole)); w.leave_for(f); wait(.5); check("cancel keeps it open", w.isVisible() and w.docs and w.hub.update is None)
w.hub.last = w; QTimer.singleShot(50, lambda: press(A.QMessageBox.DestructiveRole)); w.leave_for(f); until(lambda: not any(m.isVisible() for m in w.hub.windows), 6); check("all windows closed", not any(m.isVisible() for m in w.hub.windows)); check("hands over", w.hub.update and w.hub.update[0] == f)
o = json.loads(w.hub.update[1]); check("same files will open", sorted(map(os.path.basename, o["files"])) == ["up1.pdf", "up2.pdf"] and o["from"] == VERSION, o)
# the first start afterwards
w = m = w.hub.windows[-1]; w.gone = False; w.show(); st.setValue("reopen", json.dumps({**o, "from": "1.0.0"})); w.came_back(); until(lambda: len(w.docs) == 2 and all(t.ready for t in w.docs), 8); check("files are back", len(w.docs) == 2); check("says it is updated", w.card.isVisible() and VERSION in w.card.t.text()); wait(.2); shot("upd_after"); check("only once", not st.value("reopen"))
w.card.hide(); st.setValue("reopen", json.dumps(o)); w.came_back(); check("says it did not work", w.toast_.isVisible())
