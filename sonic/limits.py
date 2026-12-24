"""How big a picture this computer can make. Used by the export window (to say it up front) and by the export itself."""
import ctypes


def free_ram():
    class M(ctypes.Structure):
        _fields_ = [("n", ctypes.c_ulong), ("load", ctypes.c_ulong)] + [(k, ctypes.c_ulonglong) for k in "total avail tp ap tv av ex".split()]
    m = M()
    m.n = ctypes.sizeof(m)
    return m.avail if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)) else 4 << 30


def real_dpi(w, h, dpi, gray=False, ram=None):
    """w, h in points. Same dpi back, or the highest one that fits (2 GB per bitmap, and 70% of the free memory)."""
    n, peak = (1, 2) if gray else (3, 7)             # bytes per pixel in the bitmap / at the worst moment
    px = w * h * (dpi / 72) ** 2
    top = min(1_900_000_000 / n, (ram or free_ram()) * .7 / peak)
    return dpi if px <= top else max(72, int(dpi * (top / px) ** .5))
