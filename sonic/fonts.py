"""Find Windows fonts by PDF font name and build small text PDFs from them."""
import functools
import html
import os
import re

from .textutil import clean, is_rtl

WINFONTS = os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts")


def _key(n):
    n = re.sub(r"^[A-Z]{6}\+", "", n).lower()
    n = re.sub(r"\(.*?\)", "", n)
    n = re.sub(r"[^a-z0-9]", "", n)
    n = n.replace("newromanps", "newroman")
    return re.sub(r"(psmt|mt|ps)$", "", re.sub(r"mt(?=bold|italic|$)", "", n))


@functools.lru_cache(1)
def index():
    import winreg
    out = {}
    roots = [(winreg.HKEY_LOCAL_MACHINE, WINFONTS), (winreg.HKEY_CURRENT_USER, "")]
    for root, base in roots:
        try:
            k = winreg.OpenKey(root, r"SOFTWARE\Microsoft\Windows NT\CurrentVersion\Fonts")
        except OSError:
            continue
        i = 0
        while True:
            try:
                name, val, _ = winreg.EnumValue(k, i)
            except OSError:
                break
            i += 1
            if not isinstance(val, str) or not val.lower().endswith((".ttf", ".otf", ".ttc")):
                continue
            path = val if os.path.isabs(val) else os.path.join(base, val)
            for part in name.split("(")[0].split("&"):
                part = part.strip()
                low = part.lower()
                b, it = " bold" in low, " italic" in low or " oblique" in low
                fam = re.sub(r"\b(bold|italic|oblique|regular)\b", "", low)
                out.setdefault((_key(fam), b, it), path)
    return out


def split_name(pdfname):
    """'ABCDEF+Arial-BoldMT' -> ('arial', bold, italic)"""
    n = re.sub(r"^[A-Z]{6}\+", "", pdfname)
    low = n.lower()
    b = any(w in low for w in ("bold", "black", "heavy")) or ",b" in low
    i = "italic" in low or "oblique" in low
    fam = re.sub(r"(?i)(semi|demi)?(bold|black|heavy|italic|oblique|regular)", "", n)
    fam = re.sub(r"[,\-]+$", "", fam)
    fam = re.sub(r"[,\-](?=MT|PS|$)", "", fam)
    key = _key(fam)
    alias = {"helvetica": "arial", "nimbussans": "arial", "times": "timesnewroman", "timesroman": "timesnewroman",
             "nimbusroman": "timesnewroman", "courier": "couriernew", "nimbusmono": "couriernew", "symbolset": "symbol"}
    return alias.get(key, key), b, i


def find(name, bold=False, italic=False):
    ix = index()
    fam, _, _ = split_name(name)
    for b, i in ((bold, italic), (bold, False), (False, italic), (False, False)):
        p = ix.get((fam, b, i))
        if p and os.path.exists(p):
            return p
    return None


def _covers(font, text):
    return all(c.isspace() or font.has_glyph(ord(c)) for c in text)


@functools.lru_cache(16)
def glyph_letters(path):
    """glyph id -> the letters it stands for, following Arabic joining forms and ligatures."""
    from fontTools.ttLib import TTFont
    f = TTFont(path, fontNumber=0, lazy=True)
    names = {}
    for u, g in sorted(f.getBestCmap().items(), key=lambda t: (t[0] == 0xA0, 0xFB50 <= t[0] <= 0xFEFC, t[0])):
        names.setdefault(g, chr(u))

    def rank(t):
        # shared joining shapes: prefer everyday Arabic letters over Farsi/Urdu look-alikes
        return sum(0 if "\u0621" <= c <= "\u0652" else 1 for c in clean(t))

    def put(g, t):
        if g not in names or rank(t) < rank(names[g]):
            names[g] = t
            return True
        return False
    if "GSUB" in f:
        subs = []
        for lk in f["GSUB"].table.LookupList.Lookup:
            for st in lk.SubTable:
                subs.append(getattr(st, "ExtSubTable", st))
        for _ in range(5):
            moved = False
            for st in subs:
                t = st.LookupType
                if t == 1:
                    for a, b in st.mapping.items():
                        if a in names:
                            moved |= put(b, names[a])
                elif t == 2:
                    for a, bs in st.mapping.items():
                        if a in names and bs:
                            names.setdefault(bs[0], names[a])
                            for b in bs[1:]:
                                names.setdefault(b, "")
                elif t == 4:
                    for a, ligs in st.ligatures.items():
                        for l in ligs:
                            parts = [a] + l.Component
                            if all(q in names for q in parts):
                                moved |= put(l.LigGlyph, "".join(names[q] for q in parts))
            if not moved:
                break
    ids = f.getReverseGlyphMap()
    ps = f["name"].getDebugName(6) or ""
    return ps, {ids[g]: u for g, u in names.items() if g in ids}


def fix_unicode(fitz, doc, paths):
    """Give embedded fonts a correct letter table, so copy and search work on Arabic."""
    done = {}
    for f in doc.get_page_fonts(0, full=True):
        if f[2] != "Type0":
            continue
        base = f[3].split("+")[-1].lower().replace(" ", "")
        for p in paths:
            if p not in done:
                done[p] = glyph_letters(p)
            ps, table = done[p]
            if ps.lower() == base or fitz.Font(fontfile=p).name.lower().replace(" ", "") == base:
                rows = [f"<{g:04X}> <{u.encode('utf-16-be').hex().upper()}>" for g, u in sorted(table.items()) if u]
                out = ["/CIDInit /ProcSet findresource begin 12 dict begin begincmap /CMapName /Sonic def /CMapType 2 def",
                       "1 begincodespacerange <0000> <FFFF> endcodespacerange"]
                for i in range(0, len(rows), 100):
                    out += [f"{len(rows[i:i + 100])} beginbfchar", *rows[i:i + 100], "endbfchar"]
                out.append("endcmap CMapName currentdict /CMap defineresource pop end end")
                k, v = doc.xref_get_key(f[0], "ToUnicode")
                x = int(v.split()[0]) if k == "xref" else doc.get_new_xref()
                if k != "xref":
                    doc.update_object(x, "<<>>")
                    doc.xref_set_key(f[0], "ToUnicode", f"{x} 0 R")
                doc.update_stream(x, "\n".join(out).encode(), new=True)
                break


def _pick(fitz, text, cands):
    for c in cands:
        try:
            f = fitz.Font(fontfile=c)
        except Exception:
            continue
        if _covers(f, text):
            return f, c
    return fitz.Font(fontfile=cands[0]), cands[0]


def _rtl_line(fitz, line, path, size, color):
    """One shaped right-to-left line. Returns (doc, ink rect, baseline y)."""
    W = 200 + size * len(line) * 1.6
    doc = fitz.open()
    page = doc.new_page(width=W, height=size * 6)
    css = (f"@font-face{{font-family:uf;src:url({os.path.basename(path)});}}"
           f"p{{margin:0;padding:0;font-family:uf;font-size:{size}px;"
           f"color:rgb({','.join(str(round(c * 255)) for c in color)});}}")
    page.insert_htmlbox(page.rect, f'<p dir="rtl">{html.escape(line)}</p>', css=css,
                        archive=fitz.Archive(os.path.dirname(path)), scale_low=1)
    box, base = fitz.Rect(), size
    for b in page.get_text("rawdict")["blocks"]:
        for l in b.get("lines", ()):
            for s in l["spans"]:
                for c in s["chars"]:
                    if not c["c"].isspace():
                        box |= fitz.Rect(c["bbox"])
                        base = c["origin"][1]
    return doc, box, base


def text_doc(fitz, text, style, embedded=None):
    """Lay text out in a throw-away PDF.
    Returns (doc, clip_rect, baseline_point) where clip tightly wraps the text."""
    size = style["size"]
    color = tuple(style.get("color", (0, 0, 0)))
    bold, italic = style.get("bold", False), style.get("italic", False)
    lines = text.split("\n")
    cands = [find(style.get("family", "Arial"), bold, italic)]
    cands += [find(f, bold, italic) for f in ("Arial", "Segoe UI", "Segoe UI Symbol")]
    cands = [c for c in dict.fromkeys(cands) if c]
    main = None
    if not is_rtl(text) and embedded:
        try:
            f = fitz.Font(fontbuffer=embedded)
            if _covers(f, text):
                main = f, None
        except Exception:
            pass
    main = main or _pick(fitz, text, cands)
    font = main[0]
    asc = max(.7, min(1.25, font.ascender)) * size
    desc = max(.15, min(.6, -font.descender)) * size
    H = max(1.15 * size, asc + desc)
    parts = []
    for l in lines:
        if not l.strip():
            parts.append(None)
        elif is_rtl(l):
            f, p = main if main[1] and _covers(font, l) else _pick(fitz, l, cands)
            d, box, base = _rtl_line(fitz, l, p, size, color)
            parts.append(("rtl", box.width, d, box, base, l))
        else:
            f = font if _covers(font, l) else _pick(fitz, l, cands)[0]
            parts.append(("ltr", f.text_length(l, size), f, None, None, l))
    w = max([p[1] for p in parts if p] + [1])
    h = asc + desc + H * (len(lines) - 1)
    doc = fitz.open()
    page = doc.new_page(width=w + 20, height=h + 20)
    for i, p in enumerate(parts):
        if not p:
            continue
        y = 10 + asc + i * H
        if p[0] == "ltr":
            tw = fitz.TextWriter(page.rect)
            tw.append((10, y), p[5], font=p[2], fontsize=size)
            tw.write_text(page, color=color)
        else:
            _, bw, d, box, base, line = p
            r = fitz.Rect(10 + w - bw, y - (base - box.y0), 10 + w, y + (box.y1 - base))
            page.show_pdf_page(r, d, 0, clip=box, keep_proportion=False)
    clip = fitz.Rect(10, 10, 10 + w, 10 + h)
    base = fitz.Point(10, 10 + asc)
    try:
        doc.subset_fonts()
    except Exception:
        pass
    try:
        fix_unicode(fitz, doc, cands)
    except Exception:
        pass            # only affects copy/search, never the look
    # Re-open so the subsetted fonts are what gets copied
    doc = fitz.open(stream=doc.tobytes(garbage=3, deflate=True))
    return doc, clip, base
