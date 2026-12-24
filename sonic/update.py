"""New versions: look, download, hand over to the installer. Imported only when needed, so starting stays quick.

The place (UPDATES in __init__) holds, as GitHub releases do:
  latest/download/update.json              {"version", "size", "sha256", "notes": {"ar", "en"}}
  download/v<version>/Waraqa-Setup.exe
Nothing about the user or their files is sent: these are two plain downloads."""
import hashlib
import json
import os
import re
import subprocess
import sys
import threading
import time

from PySide6.QtCore import QObject, Signal

from . import UPDATES, VERSION

NAME = "Waraqa-Setup.exe"
TOP = 600 << 20               # nothing we make is bigger
LOCAL = "http://127.0.0.1:"   # the only other place that is ever asked, and only by the tests


def place():
    t = os.environ.get("WARAQA_UPDATES", "")
    return t if t.startswith(LOCAL) else UPDATES


def number(v):
    if not isinstance(v, str) or not re.fullmatch(r"\d{1,4}(\.\d{1,4}){1,3}", v):
        raise ValueError("version")
    n = [int(x) for x in v.split(".")]
    return tuple(n + [0] * (4 - len(n)))


def fetch(url, start=0):
    from urllib.request import Request, urlopen
    base = place()
    if not url.startswith(base) or not url.startswith(("https://", LOCAL)):
        raise ValueError("address")
    r = urlopen(Request(url, headers={"User-Agent": "Waraqa", **({"Range": f"bytes={start}-"} if start else {})}), timeout=25)
    if not r.geturl().startswith(("https://", LOCAL)):
        r.close()
        raise ValueError("address")
    return r


def look():
    """What is new, or None."""
    with fetch(place() + "/latest/download/update.json") as r:
        m = json.loads(r.read(100_000).decode("utf-8"))
    if number(m["version"]) <= number(VERSION):
        return None
    if not re.fullmatch(r"[0-9a-f]{64}", m["sha256"]) or not 0 < int(m["size"]) < TOP:
        raise ValueError("update.json")
    notes = m.get("notes") if isinstance(m.get("notes"), dict) else {}
    return {"version": m["version"], "sha256": m["sha256"], "size": int(m["size"]), "notes": {k: str(notes.get(k, ""))[:600] for k in ("ar", "en")}}


def good(path, m):
    if not os.path.exists(path) or os.path.getsize(path) != m["size"]:
        return False
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest() == m["sha256"]


def download(m, folder, step, stop):
    """The installer, checked. A broken connection goes on from where it was, also after the program was closed."""
    os.makedirs(folder, exist_ok=True)
    done = os.path.join(folder, f"Waraqa Setup {m['version']}.exe")
    if good(done, m):
        return done
    part = os.path.join(folder, m["sha256"][:16] + ".part")
    for f in os.listdir(folder):                    # what an older update left
        if os.path.join(folder, f) != part and f.endswith((".part", ".exe")):
            os.remove(os.path.join(folder, f))
    tries = 0
    while True:
        have = os.path.getsize(part) if os.path.exists(part) else 0
        if have >= m["size"]:
            break
        try:
            with fetch(f"{place()}/download/v{m['version']}/{NAME}", have) as r:
                if have and r.status != 206:
                    have = 0
                with open(part, "ab" if have else "wb") as f:
                    while b := r.read(1 << 18):
                        if stop.is_set():
                            return None
                        f.write(b)
                        have += len(b)
                        tries = 0
                        if have > m["size"]:
                            break
                        step(have)
            if have < m["size"]:
                raise OSError("cut off")
        except OSError as e:
            if getattr(e, "code", 0) in (403, 404, 410) or tries == 4:
                raise
            tries += 1
            if stop.wait(2 * tries):
                return None
    if not good(part, m):
        os.remove(part)
        raise ValueError("The file did not arrive whole")
    os.replace(part, done)
    return done


def launch(setup):
    """Runs after the program has closed: the installer waits for it, puts the new one in place and opens it."""
    here = os.path.dirname(os.path.abspath(sys.executable))
    args = [setup, "/update", "/dir=" + here]
    if not registered(here):
        args.append("/filesonly")
    subprocess.Popen(args, cwd=os.path.dirname(setup), close_fds=True)


def registered(here):
    """Installed the normal way, and not a copy of the folder somewhere else."""
    import winreg
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Microsoft\Windows\CurrentVersion\Uninstall\Waraqa") as k:
            return os.path.normcase(winreg.QueryValueEx(k, "InstallLocation")[0].rstrip("\\")) == os.path.normcase(here)
    except OSError:
        return False


class Updater(QObject):
    found = Signal(dict)
    nothing = Signal()
    failed = Signal(str)           # could not look
    lost = Signal(str)             # could not download
    moved = Signal(int, int)
    ready = Signal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.stop = threading.Event()
        self.looking = self.loading = False

    def look(self):
        if self.looking:
            return
        self.looking = True

        def go():
            try:
                m, err = look(), None
            except Exception as e:
                m, err = None, f"{type(e).__name__}: {e}"
            self.looking = False
            self.failed.emit(err) if err else self.found.emit(m) if m else self.nothing.emit()
        threading.Thread(target=go, daemon=True).start()

    def download(self, m, folder):
        if self.loading:
            return
        self.loading = True
        stop = self.stop = threading.Event()
        last = [0]

        def step(n):
            if time.monotonic() - last[0] > .2:
                last[0] = time.monotonic()
                self.moved.emit(n, m["size"])

        def go():
            try:
                f, err = download(m, folder, step, stop), None
            except Exception as e:
                f, err = None, f"{type(e).__name__}: {e}"
            self.loading = False
            if err:
                self.lost.emit(err)
            elif f:
                self.ready.emit(f)
        threading.Thread(target=go, daemon=True).start()
