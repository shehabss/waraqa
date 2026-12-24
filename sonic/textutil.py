import unicodedata

_FOLD = {"أ": "ا", "إ": "ا", "آ": "ا", "ٱ": "ا", "ى": "ي", "ة": "ه", "ـ": "", "\xa0": " "}


def clean(s):
    """Turn Arabic presentation forms / ligatures back into normal letters."""
    out = []
    for c in s:
        o = ord(c)
        if 0xFB00 <= o <= 0xFB06 or 0xFB50 <= o <= 0xFDFF or 0xFE70 <= o <= 0xFEFE:
            out.append(unicodedata.normalize("NFKC", c))
        elif o == 0xA0:
            out.append(" ")
        elif o == 0xFEFF or (o < 32 and c not in "\n\t"):
            continue
        else:
            out.append(c)
    return "".join(out)


def fold(s):
    """Loose form used for searching (case, tashkeel and alef variants ignored)."""
    out = []
    for c in clean(s).lower():
        if unicodedata.combining(c):
            continue
        out.append(_FOLD.get(c, c))
    return "".join(out)


def is_rtl(s):
    return any("\u0590" <= c <= "\u08ff" or "\ufb1d" <= c <= "\ufefc" for c in s)
