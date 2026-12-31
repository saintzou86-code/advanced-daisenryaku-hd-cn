"""The hidden map editor (docs/notes/menu.md, "Map editor"): it opens, terrain is placed, and on its settings page the name that is typed
shows its letters while the other names stay Chinese. Then what a stack reset used to break (the editor runs in the interpreter, and a
longjmp out of it left it switched off for good): the editor opens a second time after Quit; with a campaign's save loaded in it the list of
terrain has its names, Settings and "who plays" open, a computer's army plays; in the campaign itself "who plays" stays closed.

    python tools/test_editor.py [--out DIR]     needs the build of tools/build.ps1 (AD_TEST_BUILD=folder in build/)
"""
import argparse
import tempfile
from pathlib import Path

from PIL import Image, ImageChops

from hd_session import session
from test_extras import pick, rows
from test_hangar import RECORD, STANDARD, end_turn, load, map_runs, save, to_map

LIST, MODE, NAMES = 0xFFE422, 0xFFCDE6, 0xFFC810
EDIT, SETTINGS, WHO, QUIT, QUIT_YES = 0x006304, 0x010246, 0x012064, 0x0118B6, 0x0118E8
WHO_ROWS = 0x01221E, 0x0121FC                                           # its rows' handler, in the editor and in play
CAMPAIGN_OFF, LISTED, CONTINUE = 0xFFCC38, 0xFF8D06, 0x00603C


def cells(picture, row, first, count):
    """HD picture of `count` 8x8 cells of a text row."""
    im = Image.open(picture).convert("L")
    x = (im.width - 1280) // 2 + 32 * first
    return im.crop((x, 32 * row, x + 32 * count, 32 * row + 32))


def differ(a, b):
    return sum(v > 60 for v in ImageChops.difference(a, b).tobytes())


def title(g):
    end = g.frame() + 9000
    while g.mem(LIST, 4) != bytes.fromhex("000ef12f"):
        assert g.frame() < end, "no title menu"
        g.press("START", after=90)
    g.wait(90)


def enter(g):
    """From the title menu: right, left, STANDARD, Edit."""
    title(g)
    for _ in range(6):
        g.press("RIGHT", after=20)
        g.press("LEFT", after=20)
        if g.mem(0xFFCAF4, 1) == b"\1":
            break
        g.wait(60)
    pick(g, STANDARD, 300)
    pick(g, EDIT, 400)
    g.press("A", after=150)
    assert g.mem(MODE, 1) == b"\1" and map_runs(g), "the editor does not open"


def leave(g):
    system(g, RECORD)
    pick(g, QUIT, 90)
    pick(g, QUIT_YES, 400)


def system(g, action, after=90):
    """A row of the map menu's third page."""
    for wait in (60, 60, 90):
        g.press("C", after=wait)
    pick(g, action, after)


def who(g):
    system(g, WHO, 150)
    return len(rows(g)) == 8 and rows(g)[0][1] in WHO_ROWS


def works(g, what):
    """The list of terrain has its names, Settings and "who plays" open."""
    g.press("B", after=90)
    assert any(g.mem(LISTED, 16)), f"{what}: the list of terrain is empty"
    g.press("B", after=90)
    to_map(g)
    for wait in (60, 90):
        g.press("C", after=wait)
    pick(g, SETTINGS, 200)
    assert g.mem(LIST, 4) == bytes.fromhex("00ffc810"), f"{what}: Settings does not open"
    to_map(g)
    assert who(g), f"{what}: who plays does not open"


def again():
    with tempfile.TemporaryDirectory() as folder:
        with session(start="campaign", env={"AD_MOUSE": "0"}) as g:
            g.sock.settimeout(60)
            assert g.mem(CAMPAIGN_OFF, 1) == b"\0"
            assert not who(g), "who plays opens in the campaign"
            to_map(g)
            save(g)
            slot = Path(folder) / "ad-tr.srm"
            slot.write_bytes((g.folder / "ad-tr.srm").read_bytes())
        with session(boot=[("START", 60)], env={"AD_MOUSE": "0"}, files=[slot]) as g:
            g.sock.settimeout(60)
            for n in range(3):
                enter(g)
                if n < 2:
                    leave(g)
            print("editor: opens three times ok")
            load(g)
            assert g.mem(MODE, 1) == b"\1" and g.mem(CAMPAIGN_OFF, 1) == b"\0", "not the campaign's save in the editor"
            works(g, "campaign's save")
            assert g.mem(CAMPAIGN_OFF, 1) == b"\0", "the campaign's mark is lost"
            plays = lambda: [g.mem(0xFFC809 + 32 * i, 1)[0] for i in range(8)]
            before = plays()
            seen = set()
            for _ in range(3):
                g.press("A", after=50)
                seen.add(plays()[0])
            assert seen == {0, 1, 2} and plays() == before, (seen, before, plays())
            to_map(g)
            print("campaign's save in the editor: terrain, settings, who plays ok", before)
            save(g)
            leave(g)
            title(g)
            pick(g, CONTINUE, 200)
            g.press("A", after=90)
            g.press("DOWN", after=20)
            g.press("A", after=400)
            to_map(g)
            assert g.mem(MODE, 1) == b"\0" and g.mem(CAMPAIGN_OFF, 1) == b"\0" and plays() == before, "the save does not go on"
            assert not who(g), "who plays opens in the campaign"
            to_map(g)
            others = lambda: [u for u in (g.mem(0xFFB000 + 24 * i, 24) for i in range(256)) if u[15]]
            was = others()
            end_turn(g)
            assert others() != was, "the computer does nothing"
            print("the save goes on in the campaign, the computer plays ok")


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
    again()
    print("OK")


if __name__ == "__main__":
    main()
