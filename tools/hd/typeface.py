"""Text fonts drawn from a real typeface instead of the game's pixel fonts (docs/notes/hd-graphics.md).

The game fonts look untidy in HD – letters fitted to the game glyphs get
different heights ("g" and "y" raised, the game font has no room for descenders) and uneven
spacing. Here the typeface sets the text itself:

  - one scale per size, chosen so capitals plus descenders fit the font's rows,
  - every glyph on one baseline, descenders below it,
  - the typeface's own advance widths (rounded to whole 1x pixels, so the 1x layout and the HD
    layout stay in register and every 1x cell still has exactly one HD version).

TextFont (a dict like translate_rom's glyph dicts: char -> 1x columns, a slot of the glyph's
advance width) also carries the 4x columns (hd) and the space width; `spaced` tells set_text
that the slots already contain the letter spacing. Characters the typeface lacks fall back to
the game glyph (pixel-scaled in HD).

HanFont sets Chinese: one character per 16x16 cell, runs of digits and Latin letters narrow.

Rasterizing: FreeType through Pillow; the Latin fonts are cached in build/hd/.
"""
import hashlib
import json
import os
import re

import numpy as np
from PIL import Image, ImageDraw, ImageFont

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
CACHE = os.path.join(ROOT, "build", "hd")
SCALE = 4
RENDER_PX = 160
THRESHOLD_HD = 110     # grey level counted as ink at 4x (0-255)
THRESHOLD_1X = 80      # at 1x a little lower, so thin strokes do not vanish

# Nunito Sans Medium (SIL OFL 1.1, tools/hd/fonts/): chosen from nine open
# typefaces – the rendered glyphs end up in the translated ROM and the HD pack, so the typeface
# must be free to distribute (before: Avenir Next, a system font). The small size (tight boxes,
# ~4 px per letter in the game's own small font) uses the condensed width of the same family.
# A face is a font file below tools/hd/fonts/.
# Per size: typeface, vertical room (1x rows, inclusive) and the largest cap height (1x px).
SIZES = {
    "big":   dict(face="NunitoSans-Medium-w94.ttf", top=1, bottom=15, max_cap=13),   # 16x16: menus, captions, briefings
    "small": dict(face="NunitoSansCondensed-Medium.ttf", top=5, bottom=14, max_cap=7),   # small font's rows
    "8x8":   dict(face="NunitoSans-Medium-w94.ttf", top=0, bottom=7, max_cap=7),     # game's 8x8 font: names, numbers
}
FONTS = os.path.join(ROOT, "tools", "hd", "fonts")
DESCENDERS = "gjpqy"
VERSION = 3

_raster = {}


def _font(path, px):
    if (path, px) not in _fonts:
        _fonts[(path, px)] = ImageFont.truetype(path, px, layout_engine=ImageFont.Layout.BASIC)
    return _fonts[(path, px)]


_fonts = {}
_missing = {}


def has_glyph(font, char):
    """The face has a glyph of its own for char (not the box for a missing one)."""
    key = (font.path, font.size)
    if key not in _missing:
        _missing[key] = bytes(font.getmask("\uFFFF"))
    return char == " " or bytes(font.getmask(char)) != _missing[key]


def rasterize(face, chars, px=RENDER_PX):
    """char -> (w, h, grey bytes, left, top, advance) at px, or (0, 0, b'', 0, 0, advance) for
    glyphs without ink, or None when the face has no glyph."""
    font = _font(os.path.join(FONTS, face), px)
    for c in chars:
        if (face, px, c) in _raster:
            continue
        if not has_glyph(font, c):
            _raster[(face, px, c)] = None
            continue
        adv, pad = font.getlength(c), px
        im = Image.new("L", (round(adv) + 2 * pad, 3 * px))
        ImageDraw.Draw(im).text((pad, 2 * px), c, font=font, fill=255, anchor="ls")
        box = im.getbbox()
        _raster[(face, px, c)] = ((0, 0, b"", 0.0, 0.0, adv) if box is None else
                                  (box[2] - box[0], box[3] - box[1], im.crop(box).tobytes(),
                                   float(box[0] - pad), float(2 * px - box[1]), adv))
    return {c: _raster[(face, px, c)] for c in chars}


def _shares(n, m):
    """m x n matrix: how much of source pixel i (of n) lies in target pixel j (of m), rows sum to 1."""
    a = np.arange(m)[:, None] * n / m
    b = a + n / m
    i = np.arange(n)[None]
    return np.clip(np.minimum(b, i + 1) - np.maximum(a, i), 0, None) * m / n


def resample(src, tw, th, threshold):
    """Area-average grey (w, h, bytes) into tw x th; returns rows of 0/1."""
    w, h, d = src
    a = np.frombuffer(d, np.uint8).reshape(h, w).astype(float)
    return (_shares(h, th) @ a @ _shares(w, tw).T >= threshold - 1e-6).astype(int).tolist()


def metrics(face, size):
    """(scale render px -> 1x px, baseline in 1x rows as float) of a face at a size."""
    sz = SIZES[size]
    g = rasterize(face, ["H"] + list(DESCENDERS))
    cap = g["H"][4] + 1                         # a render pixel for the soft edge
    desc = max(v[1] - v[4] for c, v in g.items() if c != "H" and v and v[1]) + 1
    room = sz["bottom"] + 1 - sz["top"]
    s = min(sz["max_cap"] / cap, room / (cap + desc))
    base = sz["bottom"] + 1 - desc * s          # descenders end on the last row
    return s, base


def draw(src, x, y, w_cols, rows, scale, threshold, xscale=None):
    """Glyph ink box src (w, h, grey) at (x, y) (pixels of this scale) into w_cols column masks.
    xscale: own horizontal scale (symbols squeezed into one cell)."""
    w, h, d = src
    tw, th = max(1, round(w * (xscale or scale))), max(1, round(h * scale))
    cols = [0] * w_cols
    bits = resample((w, h, d), tw, th, threshold)
    for yy in range(th):
        for xx in range(tw):
            cx, cy = x + xx, y + yy
            if bits[yy][xx] and 0 <= cx < w_cols and 0 <= cy < rows:
                cols[cx] |= 1 << cy
    return cols


class TextFont(dict):
    spaced = True

    def hd(self, ch):
        return self._hd[ch]


def _cache_path(size, chars, face):
    key = hashlib.sha1(json.dumps([VERSION, face, size, SIZES[size], RENDER_PX, THRESHOLD_HD,
                                   THRESHOLD_1X, sorted(chars)]).encode()).hexdigest()[:12]
    return os.path.join(CACHE, f"typeface-{size}-{key}.json")


def text_font(size, fallback, extra="", face=None):
    """TextFont for the 16x16 text (size "big" or "small"): the characters of fallback (the game
    glyph dict) plus extra, drawn from face; fallback glyphs for characters the face lacks."""
    face = face or SIZES[size]["face"]
    chars = sorted(set(fallback) | set(extra))
    path = _cache_path(size, chars, face)
    if os.path.exists(path):
        data = json.load(open(path))
    else:
        data = _build(size, chars, face, fallback)
        os.makedirs(CACHE, exist_ok=True)
        json.dump(data, open(path, "w"))
    f = TextFont()
    f._hd = {}
    for ch, (one, four) in data["glyphs"].items():
        if one is None:                       # not in the face: the game glyph
            one = list(fallback[ch]) + [0]
            four = [sum(((c >> (y // SCALE)) & 1) << y for y in range(16 * SCALE))
                    for c in one for _ in range(SCALE)]
        f[ch] = one
        f._hd[ch] = four
    f.space = data["space"]
    f.size = size
    return f


def _build(size, chars, face, fallback):
    s, base = metrics(face, size)
    g = rasterize(face, chars + [" "])
    out = {}
    for ch in chars:
        v = g.get(ch)
        if v is None or not v[1]:
            out[ch] = (None, None)
            continue
        w, h, d, left, top, adv = v
        slot = max(1, round(adv * s))
        one = draw((w, h, d), round(left * s), round(base - top * s), slot, 16, s, THRESHOLD_1X)
        four = draw((w, h, d), round(left * s * SCALE), round((base - top * s) * SCALE),
                    slot * SCALE, 16 * SCALE, s * SCALE, THRESHOLD_HD)
        if not any(one):                      # too thin at 1x: keep the 4x ink's footprint
            one = [1 << (base_row(base) - 1) if any(four[i * SCALE:(i + 1) * SCALE]) else 0 for i in range(slot)]
        out[ch] = (one, four)
    sp = g[" "]
    return {"glyphs": out, "space": max(1, round((sp[5] if sp else 0.28 / s) * s))}


def base_row(base):
    return int(round(base))


def compose(face, text):
    """Several letters set as one glyph (w, h, grey, left, top, advance) – for the game's
    one-cell symbols ("Ⅲ" = "III", "㎜" = "mm"); None if the face lacks a letter."""
    g = rasterize(face, list(text))
    if any(g[c] is None for c in text):
        return None
    pen, boxes = 0.0, []
    for c in text:
        w, h, d, left, top, adv = g[c]
        if h:
            boxes.append((round(pen + left), round(top), w, h, d))
        pen += adv
    if not boxes:
        return None
    x0, x1 = min(b[0] for b in boxes), max(b[0] + b[2] for b in boxes)
    t, b = max(b[1] for b in boxes), min(b[1] - b[3] for b in boxes)
    w, h = x1 - x0, t - b
    out = bytearray(w * h)
    for bx, bt, bw, bh, d in boxes:
        for y in range(bh):
            o = (t - bt + y) * w + bx - x0
            for x in range(bw):
                out[o + x] = max(out[o + x], d[y * bw + x])
    return w, h, bytes(out), float(x0), float(t), pen


def hd_glyph(size, ch, width, centre, face=None, max_width=None):
    """4x columns (width*SCALE columns) of ch for a glyph the game places itself (8x8 font,
    the original 16x16 digits): centred on centre (1x px), on the size's baseline; None if the
    face has no glyph. Several letters (a one-cell symbol such as "III" or "mm") are set as one
    glyph, at the size's height and squeezed to max_width (1x px) – in the condensed cut when
    the regular one is too wide."""
    face = face or SIZES[size]["face"]
    s, base = metrics(face, size)
    if len(ch) > 1:
        v = compose(face, ch)
        if v and max_width and v[0] * s > max_width:
            v = compose(SIZES["small"]["face"], ch) or v
    else:
        v = rasterize(face, [ch]).get(ch)
    if v is None or not v[1]:
        return None
    w, h, d, left, top, adv = v
    rows = (SIZES[size]["bottom"] + 1 if size == "8x8" else 16) * SCALE
    k = s * SCALE
    # glyphs taller than the row ("$", brackets reach above the capitals) shrink to fit,
    # still standing on the baseline ("$" was cut off in the status bar)
    above, below = top * k, (h - top) * k
    if above > base * SCALE:
        k *= base * SCALE / above
    if below > 0 and (h - top) * k > rows - base * SCALE:
        k *= (rows - base * SCALE) / ((h - top) * k)
    kx = k
    if len(ch) > 1 and max_width and w * kx > max_width * SCALE:
        kx = max_width * SCALE / w
    tw = round(w * kx)
    x = round(centre * SCALE - tw / 2)
    x = min(max(0, x), width * SCALE - tw) if tw <= width * SCALE else 0
    return draw((w, h, d), x, round(base * SCALE - top * k), width * SCALE, rows, k, THRESHOLD_HD, kx)


# ---- Chinese ----

HAN_FILE = os.path.join(ROOT, "art", "hd", "NotoSansSC-Medium.otf")    # SIL OFL 1.1, art/hd/FONT.txt
HAN_PX = 15                 # em at 1x: a row and a column of the 16 px cell stay free
LATIN_PX = 14               # digits and Latin letters: at most 8 px each on average
HAN_THRESHOLDS = (130, 118, 142, 106, 154, 94, 166)     # at 1x; the others tell look-alikes apart (未 末)
NARROW = re.compile(r"[\x20-\x7E\u00A0-\u00B6\u00B8-\u024F]+")      # what is set narrow (without the middle dot)


def han_cells(text):
    """Number of 16x16 cells text takes: one per character, a narrow run half a cell per character, rounded up."""
    narrow = [len(m) for m in NARROW.findall(text)]
    return len(text) - sum(narrow) + sum((n + 1) // 2 for n in narrow)


def _columns(im, threshold):
    """Column masks (bit y = row y) of a grey image."""
    a = np.asarray(im) >= threshold
    return [sum(1 << int(y) for y in np.flatnonzero(a[:, x])) for x in range(a.shape[1])]


class HanFont(dict):
    """Sets Chinese text on a grid of 16 px. `layout` returns 1x columns and their 4x columns. Equal
    1x cells share one glyph of the ROM, and the HD picture is found by the 1x cell, so no two characters
    may look the same at 1x."""
    spaced = True
    space = 8
    size = "han"

    def __init__(self, chars=()):
        super().__init__()
        self._cells, self._seen = {}, {}
        for char in sorted(set(chars)):
            if not NARROW.match(char) and char != "\u3000":
                self._cell(char)

    @staticmethod
    def _draw(text, width, scale, squeeze=1.0):
        """text centred on width px (1x) as a grey picture at scale; squeeze < 1: narrower than the face."""
        latin = bool(NARROW.match(text))
        font = _font(HAN_FILE, (LATIN_PX if latin else HAN_PX) * scale)
        im = Image.new("L", (round(width * scale / squeeze), 16 * scale))
        ImageDraw.Draw(im).text((im.width / 2, 8 * scale), text, font=font, fill=255, anchor="mm")
        return im if squeeze == 1.0 else im.resize((width * scale, 16 * scale), Image.Resampling.BOX)

    def _cell(self, char):
        if char not in self._cells:
            if not has_glyph(_font(HAN_FILE, HAN_PX * SCALE), char):
                raise ValueError(f"character not available: {char!r}")
            one, four = self._draw(char, 16, 1), self._draw(char, 16, SCALE)
            if char == "\u2014":                # a dash of two characters has no gap
                one, four = (im.crop((im.width // 4, 0, im.width * 3 // 4, im.height)).resize(im.size) for im in (one, four))
            for threshold in HAN_THRESHOLDS:
                cols = tuple(_columns(one, threshold))
                if any(cols) and self._seen.setdefault(cols, char) == char:
                    break
            else:
                raise ValueError(f"looks like {self._seen.get(cols)!r} in the 16x16 cell: {char!r}")
            self._cells[char] = (list(cols), _columns(four, 128))
        return self._cells[char]

    def _run(self, text):
        """A narrow run, centred in its cells; digits stand on a grid of 8 px, so that equal pairs share a glyph."""
        width = (len(text) + 1) // 2 * 16
        font = _font(HAN_FILE, LATIN_PX * SCALE)
        for char in text:
            if not has_glyph(font, char):
                raise ValueError(f"character not available: {char!r}")
        if text.isdigit():
            one, four, pad = [], [], width // 2 - 4 * len(text)
            for char in text:
                a, b = self._draw(char, 8, 1), self._draw(char, 8, SCALE)
                one += _columns(a, 120)
                four += _columns(b, 128)
            return [0] * pad + one + [0] * pad, [0] * pad * SCALE + four + [0] * pad * SCALE
        squeeze = min(1.0, (width - 1) * SCALE / max(1.0, font.getlength(text)))
        return _columns(self._draw(text, width, 1, squeeze), 120), _columns(self._draw(text, width, SCALE, squeeze), 128)

    def layout(self, text):
        one, four, at = [], [], 0
        while at < len(text):
            run = NARROW.match(text, at)
            part = run.group() if run else text[at]
            at += len(part)
            if not part.strip(" \u3000"):
                a, b = [0] * 16 * han_cells(part), [0] * 16 * SCALE * han_cells(part)
            else:
                a, b = self._run(part) if run else self._cell(part)
            one += a
            four += b
        return one, four
