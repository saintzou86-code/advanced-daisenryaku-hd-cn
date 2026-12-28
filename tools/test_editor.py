"""The hidden map editor (docs/notes/menu.md, "Map editor"): it opens, terrain is placed, and on its settings page the name that is typed
shows its letters while the other names stay Chinese.

    python tools/test_editor.py [--out DIR]     needs the build of tools/build.ps1 (AD_TEST_BUILD=folder in build/)
"""
import argparse
import tempfile
from pathlib import Path

from PIL import Image, ImageChops

from hd_session import session

LIST, MODE, NAMES = 0xFFE422, 0xFFCDE6, 0xFFC810


def cells(picture, row, first, count):
    """HD picture of `count` 8x8 cells of a text row."""
    im = Image.open(picture).convert("L")
    x = (im.width - 1280) // 2 + 32 * first
    return im.crop((x, 32 * row, x + 32 * count, 32 * row + 32))


def differ(a, b):
    return sum(v > 60 for v in ImageChops.difference(a, b).tobytes())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path)
    out = ap.parse_args().out or Path(tempfile.mkdtemp())
    out.mkdir(parents=True, exist_ok=True)
    with session(boot=[("START", 60)], turbo=False, env={"AD_MOUSE": "0"}) as g:
        g.sock.settimeout(60)

        def shot(name):
            g.shot(out / f"{name}.png")
            return out / f"{name}.hd.png"

        while g.mem(LIST, 4) != bytes.fromhex("000ef12f"):
            g.press("START", after=60)
        g.wait(120)
        for _ in range(5):
            g.press("RIGHT", after=20)
            g.press("LEFT", after=20)
            if g.mem(0xFFCAF4, 1) == b"\1":
                break
            g.wait(60)
        assert g.mem(0xFFCAF4, 1) == b"\1", "right, left at the title menu"
        while g.mem(0xFFCD39, 1)[0] != 2:       # STANDARD
            g.press("DOWN", after=20)
        g.press("A", after=120)
        g.press("UP", after=20)                 # "Edit", the last row
        g.press("A", after=240)
        g.press("A", after=120)                 # the day's screen
        assert g.mem(MODE, 1) == b"\1", "the editor does not open"
        g.press("B", after=60)
        g.press("RIGHT", after=30)
        g.press("RIGHT", after=30)
        g.press("A", after=40)                  # forest
        x, y = g.cursor()
        before = g.mem(0xFFA000 + 64 * y + x, 1)
        g.press("A", after=40)
        assert g.mem(0xFFA000 + 64 * y + x, 1) != before, "no terrain placed"
        print("editor: opens, terrain placed ok")

        for wait in (60, 60):
            g.press("C", after=wait)
        g.press("A", after=150)                 # its first row: the settings
        assert g.mem(LIST, 4) == bytes.fromhex("00ffc810"), "not the settings"
        one = shot("first")
        g.press("RIGHT", after=30)
        two = shot("second")
        g.press("DOWN", after=30)
        below = shot("below")
        rows = lambda p: [cells(p, 3 + i, 4, 8) for i in range(2)]
        a, b, c = rows(one), rows(two), rows(below)
        assert differ(a[0], b[0]) > 200, "the cursor in the name is not to be seen"
        assert differ(a[1], b[1]) == 0, "the name below changed"
        assert differ(b[0], c[0]) > 200 and differ(b[1], c[1]) > 200, "the names do not change their looks with the cursor"
        old = g.mem(NAMES + 0x20, 8)
        g.press("A", after=40)
        assert g.mem(NAMES + 0x20, 8) != old and differ(cells(below, 4, 4, 8), cells(shot("typed"), 4, 4, 8)) > 60, "the new letter is not to be seen"
        print("settings: the letters of the name that is typed ok")
    print("OK")


if __name__ == "__main__":
    main()
