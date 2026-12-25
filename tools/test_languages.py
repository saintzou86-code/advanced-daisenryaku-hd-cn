"""The languages of the translated ROM: its records offline, and the switch in the System settings in the game.

    python tools/test_languages.py [--rom JP_ROM] [--out DIR]      needs the build of tools/build.ps1

Offline: Chinese rows break where they may; every record lies in the ROM, the Japanese ones restore the original names, strings and briefings lead to
glyphs that exist, the port's own ROM range is free. In the game: A on the row "Language" steps through all of
them and back to English; the screen changes with each.
"""
import argparse
import hashlib
from pathlib import Path

import adtext
import translate_rom as tr
import typeface
from hd_session import ROM, ROOT, session
from test_extras import pick
from test_hangar import rows

SETTINGS = 0x01245A


def long(rom, a):
    return int.from_bytes(rom[a:a + 4], "big")


def records(rom):
    """{language: [(address, bytes, kind)]} of the language block."""
    at = long(rom, tr.LANGUAGE_POINTER)
    n = int.from_bytes(rom[at:at + 2], "big")
    codes = [rom[at + 8 + 8 * i:at + 10 + 8 * i].decode() for i in range(n)]
    at += 8 + 8 * n
    out = {codes[0]: []}
    for code in codes[1:]:
        out[code] = []
        while long(rom, at):
            size = int.from_bytes(rom[at + 4:at + 6], "big")
            out[code].append((long(rom, at), rom[at + 8:at + 8 + size], int.from_bytes(rom[at + 6:at + 8], "big")))
            at += 8 + size + (size & 1)
        at += 4
    return out


def shown(rom, more):
    image = bytearray(rom)
    for at, data, _ in more:
        image[at:at + len(data)] = data
    return image


def glyphs(image, at):
    """Numbers of the extended glyphs of the string at `at`."""
    out, count = [], image[at] + 1
    at += 1
    for _ in range(count):
        if image[at:at + 2] == bytes(tr.ESCAPE):
            out.append(int.from_bytes(image[at + 2:at + 4], "big"))
            at += 4
        else:
            at += 2 if image[at] >= 0xFD else 1
    return out


def breaks():
    """Rows of the Chinese briefings: at most 17 cells, no sign where it must not stand, words and numbers whole."""
    assert tr.wrap_han("一二三四五六七八九十一二三四五六七。") == ["一二三四五六七八九十一二三四五六", "七。"]
    assert tr.wrap_han("一二三四五六七八九十一二三四五六《七》") == ["一二三四五六七八九十一二三四五六", "《七》"]
    assert tr.wrap_han("一二三四五六七八九十一二三四五六1939年") == ["一二三四五六七八九十一二三四五六", "1939年"]
    n = 0
    for b in tr.load_language(ROOT, "zh")["briefing"].values():
        for item in b["text"]:
            if item and item[0] not in "^<":
                rows = tr.wrap_han(item)
                assert "".join(rows).replace(" ", "") == item.replace(" ", ""), item
                for i, row in enumerate(rows):
                    assert typeface.han_cells(row) <= tr.BRIEF_CELLS, row
                    assert not (i and row[0] in tr.CLOSING) and not (i + 1 < len(rows) and row[-1] in tr.OPENING), row
                    assert not (i and row[0].isascii() and row[0].isalnum() and rows[i - 1][-1].isascii() and rows[i - 1][-1].isalnum()
                                and rows[i - 1] + row in item), row
                n += len(rows)
    print(f"breaks: {n} rows ok")


def offline(jp):
    rom = ROM.read_bytes()
    found = records(rom)
    assert list(found) == [c for c, _ in tr.LANGUAGES], list(found)
    room = (tr.EXT_END - tr.EXT_GLYPHS) // 32
    assert set(rom[tr.EXT_END:]) == {0xFF}, "the port's ROM range is not free"
    for code, more in found.items():
        image, strings = shown(rom, more), 0
        assert all(0 < at and at + len(data) <= tr.TEXT_END for at, data, _ in more), code
        at = tr.TABLE
        while long(image, at):
            numbers = glyphs(image, long(image, at + 4))
            assert image[long(image, at + 4)] == jp[long(image, at)], f"{code}: {long(image, at):06X} has another length"
            assert all(n < room and image[tr.EXT_GLYPHS + 32 * n:][:32] != b"\xFF" * 32 for n in numbers), code
            strings += 1
            at += 8
        assert bool(strings) == (code != "jp"), code
        if code == "jp":
            for _, start, count, stride, fmt in adtext.TEXT_TABLES:
                size = 8 if fmt != "len" else 9
                for k in range(count):
                    a = start + k * stride
                    assert image[a:a + size] == jp[a:a + size], f"jp: {a:06X}"
        print(f"{code}: {len(more)} records, {strings} strings ok")


def game(out):
    want = [c for c, _ in tr.LANGUAGES]
    with session(start="0", env={"AD_LANG": "en"}) as g:
        for _ in range(3):
            g.press("C", after=90)
        assert SETTINGS in [r[1] for r in rows(g)]
        pick(g, SETTINGS, 260)
        g.press("UP", hold=4, after=60)          # goes round to the last row
        seen = []
        for k in range(len(want)):
            g.shot(out / f"{want[k]}.png")
            seen.append(hashlib.md5((out / f"{want[k]}.hd.png").read_bytes()).hexdigest())
            g.press("A", after=90)
        said = [line.split()[-1] for line in g.log.read_text(errors="replace").splitlines() if "[ADS] Language:" in line]
    assert said[-len(want):] == want[1:] + want[:1], said
    assert len(set(seen)) == len(want), "two languages look the same"
    print("switch:", " -> ".join(said[-len(want):]), "ok")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--rom", type=Path, default=ROOT.parent / "AD-jp-native" / "ad-jp.md")
    ap.add_argument("--out", type=Path, default=ROOT / "build" / "screens" / "languages")
    ap.add_argument("--offline", action="store_true")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    breaks()
    offline(args.rom.read_bytes())
    if not args.offline:
        game(args.out.resolve())
    print("OK")
