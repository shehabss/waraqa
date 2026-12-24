import os
from PyInstaller.utils.hooks import collect_submodules
root = os.path.dirname(SPECPATH)
a = Analysis([os.path.join(root, "main.py")], pathex=[root],
             hiddenimports=["sonic.app", "sonic.view", "sonic.engine", "sonic.render_worker", "sonic.jobs", "sonic.winprint", "sonic.dialogs", "sonic.update",
                            "pypdfium2.raw", "PIL.PngImagePlugin", "PIL.JpegImagePlugin", "PIL.TiffImagePlugin", "fontTools.ttLib"] + collect_submodules("fontTools.ttLib.tables"),
             excludes=["numpy", "onnxruntime", "networkx", "pymupdf.layout", "pymupdf4llm", "tkinter", "tabulate", "google", "yaml", "psutil",
                       "PySide6.QtNetwork", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtSql", "PySide6.QtTest", "PySide6.QtDBus",
                       "PySide6.QtOpenGL", "PySide6.QtSvg", "PySide6.QtPrintSupport", "setuptools", "pydoc", "unittest", "lxml"])
drop = ("opengl32sw", "qt6qml", "qt6quick", "qt6network", "qt6pdf", "qt6svg", "qt6opengl", "qt6virtualkeyboard", "d3dcompiler",
        "plugins\\tls", "plugins\\networkinformation", "plugins\\platforminputcontexts", "plugins\\generic", "plugins\\iconengines",
        "qminimal", "qoffscreen", "qdirect2d", "qtuiotouch", "plugins\\imageformats\\qpdf", "plugins\\imageformats\\qsvg", "translations")
keep = lambda t: not any(d in t[0].lower().replace("/", "\\") for d in drop)
a.binaries = [t for t in a.binaries if keep(t)]
a.datas = [t for t in a.datas if keep(t)]
exe = EXE(PYZ(a.pure), a.scripts, exclude_binaries=True, name="Waraqa", console=False, upx=False,
          icon=os.path.join(SPECPATH, "sonic.ico"), version=os.path.join(SPECPATH, "version.txt"))
COLLECT(exe, a.binaries, a.datas, name="Waraqa", upx=False)
