"""Chinese names and labels of the 8x8 font (docs/notes/hd-art.md, "Chinese 8x8 text").

The ROM keeps the English names (8 characters); recomp/game/ad_hd.c finds them on the screen and draws the Chinese
ones of translation/zh over them. `tables` makes what it needs, as pictures of the art file whose pixels are 32-bit words:

    zh_names    per name     its 8 codes (2 words), number of characters (+ 256: a scenario), up to 8 characters
    zh_labels   per label    number of codes, number of characters, 20 codes (5 words), up to 20 characters
    zh_small    per character  character, advance (1x px), 32 rows of 32 pixels (first pixel = highest bit)
    zh_big      the same for names in 16x16 cells: 64 rows of 64 pixels
"""
import glob
import os
import tomllib

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import adtext
import typeface

ZH = os.path.join(adtext.ROOT, "translation", "zh")
NAME, LABEL = 8, 20
EXTRA = {" ": "\u3000", "-": "―", "'": "’"}


def encode(text, inv):
    """8x8 codes of an English name: ASCII as the full-width characters of the charmap, plus Ⅰ–Ⅹ, ㎜, ㎏ as they are."""
    codes = []
    for ch in text:
        ch = EXTRA.get(ch, chr(ord(ch) + 0xFEE0) if "!" <= ch <= "~" else ch)
        code = inv.get(ch)
        if code is None or code >= 0xA8:
            raise ValueError(f"not in the 8x8 font: {ch!r} in {text!r}")
        codes.append(code)
    return codes


def plain(text):
    """A name of the ROM as it is written in the tables (the reverse of `encode`)."""
    back = {v: k for k, v in EXTRA.items()}
    return "".join(back.get(c, chr(ord(c) - 0xFEE0) if "！" <= c <= "～" else c) for c in text).rstrip()


def load():
    """({section: {English name: Chinese}}, {English label: Chinese}) of translation/zh."""
    found, labels = {}, {}
    for path in sorted(glob.glob(os.path.join(ZH, "*.toml"))):
        with open(path, "rb") as f:
            data = tomllib.load(f)
        for section, more in data.get("names", {}).items():
            found.setdefault(section, {}).update(more)
        labels.update(data.get("labels", {}))
    return found, labels


def names(rom, jp, tables, wanted, chars):
    """({(8 codes, is a scenario): (Chinese, section)}, [what is wrong]). rom: with the English names in place, None =
    without that check. A scenario may share its English name with something else, nothing else may."""
    inv = {c: i for i, c in chars.items()}
    known, out, wrong = {}, {}, []
    if rom is not None:
        for section, start, count, stride, fmt in adtext.TEXT_TABLES:
            if section not in wanted:
                continue
            first = start + (fmt == "len")
            known[section] = {plain(adtext.decode(list(rom[a:a + NAME]), chars)): bytes(rom[a:a + NAME])
                              for a in range(first, first + count * stride, stride)}
    font = typeface._font(typeface.HAN_FILE, 32)
    for section, more in wanted.items():
        used = {}
        for name, text in more.items():
            where = f"name {section} {name!r} = {text!r}: "
            try:
                code = bytes(encode(name.rstrip(), inv)).ljust(NAME, b"\x14")
            except ValueError as e:
                wrong.append(where + str(e))
                continue
            key = code, section == "scenarios"
            missing = [c for c in text if not typeface.has_glyph(font, c)]
            if rom is not None and code not in known.get(section, {}).values():
                wrong.append(where + "no such name in the ROM")
            elif not 0 < len(text) <= NAME:
                wrong.append(where + f"{len(text)} characters, room for {NAME}")
            elif missing:
                wrong.append(where + f"no glyph for {''.join(missing)!r}")
            elif key in out and out[key][0] != text:
                wrong.append(where + f"the same English name is {out[key][0]!r} in {out[key][1]}, that one is shown")
            else:
                if text in used:
                    wrong.append(where + f"also the name of {used[text]!r} (shown all the same)")
                used.setdefault(text, name)
                out.setdefault(key, (text, section))
    return out, wrong


def _glyph(char, size, bits):
    """[character, advance in 1x px, rows] in a cell of `bits` px; Latin letters stand at its left edge."""
    font = typeface._font(typeface.HAN_FILE, size)
    latin = bool(typeface.NARROW.match(char))
    im = Image.new("L", (bits, bits))
    ImageDraw.Draw(im).text((1, bits / 2) if latin else (bits / 2, bits / 2), char, font=font, fill=255, anchor="lm" if latin else "mm")
    full = bits // 4
    advance = min(full, max(2, -int(-(font.getlength(char) + 1) // 4))) if latin else full
    a = np.asarray(im) >= 128
    words = np.packbits(a, axis=1).reshape(bits, bits // 32, 4).astype(np.uint32)
    words = words[..., 0] << 24 | words[..., 1] << 16 | words[..., 2] << 8 | words[..., 3]
    return [ord(char), advance, *words.ravel().tolist()]


def _picture(rows, width):
    """Rows of 32-bit words as a picture of the art file."""
    a = np.zeros((max(1, len(rows)), width), np.uint32)
    for i, row in enumerate(rows):
        a[i, :len(row)] = row
    return Image.fromarray(np.stack([a >> 16 & 255, a >> 8 & 255, a & 255, a >> 24], -1).astype(np.uint8), "RGBA")


def _words(codes):
    return [int.from_bytes(codes[i:i + 4], "big") for i in range(0, len(codes), 4)]


def tables():
    """{name in the art file: picture}."""
    chars = adtext.load_charmap()
    inv = {c: i for i, c in chars.items()}
    wanted, labels = load()
    found, wrong = names(None, None, None, wanted, chars)
    for line in wrong:
        if "shown all the same" not in line:
            print("rejected:", line)
    rows = [[*_words(code), len(text) + 256 * scenario, *map(ord, text)] for (code, scenario), (text, _) in sorted(found.items())]
    marks = []
    for label, text in labels.items():
        code = bytes(encode(label, inv))
        assert len(code) <= LABEL and len(text) <= LABEL, label
        marks.append([len(code), len(text), *_words(code.ljust(LABEL, b"\0")), *map(ord, text)])
    marks.sort(key=lambda r: -r[0])             # the longest first
    small = sorted({c for text, _ in found.values() for c in text} | {c for text in labels.values() for c in text})
    big = sorted({c for text, _ in found.values() for c in text})
    return {"zh_names": _picture(rows, 3 + NAME), "zh_labels": _picture(marks, 2 + LABEL // 4 + LABEL),
            "zh_small": _picture([_glyph(c, 31, 32) for c in small], 34), "zh_big": _picture([_glyph(c, 60, 64) for c in big], 130)}
