"""Makes the folder `release` out of a finished build (what one version on GitHub consists of) and brings the code in the
folder `github` up to date (what the page shows). Uploads nothing.
    python build_tools/release.py "what is new, Arabic" "what is new, English" """
import hashlib
import json
import os
import re
import shutil
import sys

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, root)
from sonic import UPDATES, VERSION  # noqa: E402

if len(sys.argv) != 3:
    sys.exit(__doc__)
if not re.fullmatch(r"https://github\.com/[\w-]+/[\w.-]+/releases", UPDATES):
    sys.exit("UPDATES in sonic/__init__.py is not filled in: this build would never find the next version")
setup = os.path.join(root, "Waraqa Setup.exe")
newest = max(os.path.getmtime(os.path.join(root, "sonic", f)) for f in os.listdir(os.path.join(root, "sonic")) if f.endswith(".py"))
with open(setup, "rb") as f:
    data = f.read()
if VERSION.encode("utf-16-le") not in data or os.path.getmtime(setup) < newest:
    sys.exit("The installer is older than the code: run build.ps1 first")
apk, java = os.path.join(root, "Waraqa.apk"), os.path.join(root, "android", "src", "com", "waraqa", "pdf")
with open(os.path.join(java, "Main.java"), encoding="utf-8") as f:
    phone = re.search(r'VERSION = "([\d.]+)"', f.read()).group(1)
if os.path.getmtime(apk) < max(os.path.getmtime(os.path.join(java, f)) for f in os.listdir(java)):
    sys.exit("Waraqa.apk is older than its code: run android/build.py first")
out = os.path.join(root, "release")
os.makedirs(out, exist_ok=True)
shutil.copyfile(setup, os.path.join(out, "Waraqa-Setup.exe"))
shutil.copyfile(apk, os.path.join(out, "Waraqa.apk"))
with open(os.path.join(out, "update.json"), "w", encoding="utf-8") as f:
    json.dump({"version": VERSION, "size": len(data), "sha256": hashlib.sha256(data).hexdigest(), "notes": {"ar": sys.argv[1], "en": sys.argv[2]},
               "android": {"version": phone, "url": UPDATES + "/latest/download/Waraqa.apk"}}, f, ensure_ascii=False, indent=1)
page = os.path.join(root, "github")
for d in ("sonic", "tests", "build_tools", "android"):
    shutil.rmtree(os.path.join(page, d), ignore_errors=True)
    shutil.copytree(os.path.join(root, d), os.path.join(page, d), ignore=shutil.ignore_patterns("__pycache__"))
shutil.copyfile(os.path.join(root, "main.py"), os.path.join(page, "main.py"))
print(f"v{VERSION}: {out}, {page}")
