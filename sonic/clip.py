"""Puts a picture on the Windows clipboard as real data. Qt only leaves a promise there and encodes some twenty formats when
another program asks, which froze both programs for seconds on big pictures, and is gone once this program closes."""
import ctypes as C
import struct
import time
from ctypes import wintypes as W

MAX_PX = 16e6


def _api():
    u, k = C.WinDLL("user32", use_last_error=True), C.WinDLL("kernel32", use_last_error=True)
    k.GlobalAlloc.restype = k.GlobalLock.restype = C.c_void_p
    k.GlobalAlloc.argtypes = [W.UINT, C.c_size_t]
    k.GlobalLock.argtypes = k.GlobalUnlock.argtypes = k.GlobalFree.argtypes = [C.c_void_p]
    u.OpenClipboard.argtypes = [C.c_void_p]
    u.SetClipboardData.argtypes = [W.UINT, C.c_void_p]
    u.SetClipboardData.restype = C.c_void_p
    u.RegisterClipboardFormatW.argtypes = [W.LPCWSTR]
    return u, k


def put_image(im, owner=0):
    """im: QImage. True when Windows really took it."""
    from PySide6.QtCore import QBuffer, QByteArray, Qt
    from PySide6.QtGui import QImage
    px = im.width() * im.height()
    if px > MAX_PX:
        f = (MAX_PX / px) ** .5
        dpm = round(im.dotsPerMeterX() * f)
        im = im.scaled(int(im.width() * f), int(im.height() * f), Qt.IgnoreAspectRatio, Qt.SmoothTransformation)
        im.setDotsPerMeterX(dpm)
        im.setDotsPerMeterY(dpm)
    b = im.convertToFormat(QImage.Format_BGR888).mirrored(False, True)             # DIBs are stored bottom-up
    dib = struct.pack("<IiiHHIIiiII", 40, b.width(), b.height(), 1, 24, 0, b.sizeInBytes(), b.dotsPerMeterX(), b.dotsPerMeterY(), 0, 0) + bytes(b.constBits())
    raw = QByteArray()
    buf = QBuffer(raw)
    buf.open(QBuffer.WriteOnly)
    im.save(buf, "PNG", 80)
    u, k = _api()
    for _ in range(25):                                # another program may be holding it for a moment
        if u.OpenClipboard(owner or None):
            break
        time.sleep(.02)
    else:
        return False
    ok = False
    try:
        u.EmptyClipboard()
        for fmt, data in ((8, dib), (u.RegisterClipboardFormatW("PNG"), bytes(raw))):
            h = k.GlobalAlloc(2, len(data))
            if not h:
                continue
            C.memmove(k.GlobalLock(h), data, len(data))
            k.GlobalUnlock(h)
            if u.SetClipboardData(fmt, h):
                ok = True                              # Windows owns the memory now
            else:
                k.GlobalFree(h)
    finally:
        u.CloseClipboard()
    return ok
