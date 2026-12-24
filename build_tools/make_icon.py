import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtGui import QGuiApplication
a = QGuiApplication([])
from sonic import theme
from PIL import Image
here = os.path.dirname(os.path.abspath(__file__))
theme.logo(256, 1.0).save(here + "/logo.png")
with tempfile.TemporaryDirectory() as d:                 # every size drawn on its own, not shrunk from the big one
    ims = []
    for n in theme.LOGO_SIZES:
        theme.logo(n, 1.0).save(f"{d}/{n}.png")
        with Image.open(f"{d}/{n}.png") as x:
            ims.append(x.convert("RGBA"))
ims[-1].save(here + "/sonic.ico", sizes=[x.size for x in ims], append_images=ims[:-1])

# one version number for everything: sonic/__init__.py
import re
here = os.path.dirname(os.path.abspath(__file__))
with open(os.path.join(here, "..", "sonic", "__init__.py"), encoding="utf8") as f:
    ver = re.search(r'VERSION = "([\d.]+)"', f.read())[1]
for name in ("Setup.cs", "version.txt"):
    with open(os.path.join(here, name), encoding="utf8") as f:
        s = f.read()
    s = re.sub(r'(AssemblyVersion\(")[\d.]+', rf'\g<1>{ver}.0', s)
    s = re.sub(r'(const string Version = "|Version\',\')[\d.]+', rf'\g<1>{ver}', s)
    s = re.sub(r'vers=\([\d,]+\)', f'vers=({ver.replace(".", ",")},0)', s)
    with open(os.path.join(here, name), "w", encoding="utf8") as f:
        f.write(s)
