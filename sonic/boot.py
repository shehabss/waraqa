"""Fast start: hand the file to a running window, or warm up workers before Qt loads."""
import getpass
import json
import multiprocessing as mp
import os
import sys
import time

T0 = time.perf_counter()
PIPE = r"\\.\pipe\Waraqa-" + "".join(c for c in getpass.getuser() if c.isalnum())


def hand_over(files):
    from multiprocessing.connection import Client
    try:
        c = Client(PIPE, "AF_PIPE")
    except OSError:
        return False
    try:
        import ctypes
        ctypes.windll.user32.AllowSetForegroundWindow(-1)
        c.send_bytes(json.dumps(files).encode())
        c.close()
        return True
    except OSError:
        return False


def main():
    if "--selftest" in sys.argv:
        from .selftest import run
        return run(mp.get_context("spawn"), sys.argv[sys.argv.index("--selftest") + 1:])
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    files = [os.path.abspath(a) for a in args if os.path.exists(a)]
    if "--new" not in sys.argv and hand_over(files):
        return 0
    from . import procs
    ctx = mp.get_context("spawn")
    warm = {"engine": procs.spawn(ctx, "engine"), "render": [procs.spawn(ctx, "render")]}
    from .app import run
    return run(ctx, warm, files, T0)
