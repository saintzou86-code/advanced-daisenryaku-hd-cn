"""The card above the title menu (docs/notes/menu.md, "Title card").

    python tools/test_titlecard.py [--out DIR] [--old BUILD_FOLDER]      needs the build of tools/build.ps1

In every language and on every row the card is there, whole and the same, and the menu below it is untouched; with the original
pixels (F10), on the screens behind the menu and in a game it is not. Also without the 16:9 margins, and after Record -> Quit;
the mouse works as before, and the card goes with the menu. --old: a build without the card; everything but the card's place has to be equal to it.
"""
import argparse
import os
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from hd_session import BUILD, ROOT, session
from test_extras import pick
from test_hangar import RECORD

X, Y, ROWS = 80, 12, 6                          # CARD_X, CARD_Y of ad_hd.c; rows of the menu
QUIT, QUIT_YES = 0x0118B6, 0x0118E8             # rows of the Record menu and of its question
LANGUAGES = "zh", "en", "de", "fr", "es", "jp"


def picture(g, path):
    g.shot(path)
    return np.asarray(Image.open(path.with_suffix(".hd.png")).convert("RGB")).astype(int)


def card():
    """The art file's card, without the field the program sets the version into."""
    sys.path.insert(0, str(ROOT / "tools" / "hd"))
    import try_style
    a = np.asarray(try_style.read(Path(os.environ.get("AD_HD_ART", ROOT / "build" / "hd" / "art.bin")))["titlecard"]).astype(int)
    a = a.copy()
    a[8:42, 1040:1108, 3] = 0
    return a


def place(shot, want):
    left = (shot.shape[1] - 1280) // 2 + X
    return shot[Y:Y + want.shape[0], left:left + want.shape[1]]


def shown(shot, want):
    solid = want[..., 3] == 255
    return float((np.abs(place(shot, want) - want[..., :3]).max(-1)[solid] < 3).mean())


def title(**env):
    return session(boot=[("START", 120)], env=env)


def ready(g):
    g.wait(max(0, 820 - g.frame()))


def step(g):
    """One row down; a press may move two."""
    g.press("DOWN", hold=4, after=30)
    return g.mem(0xFFCD39, 1)[0]


def mouse(out):
    """The pointer chooses every row; a click on the card does nothing."""
    path, clicks = out / "mouse.txt", 0
    path.write_text("-1000 -1000 0")

    def move(x, y, click=False):
        nonlocal clicks
        clicks += click
        new = path.with_suffix(".new")
        new.write_text(f"{x} {y} {clicks}")
        for _ in range(200):                    # the game may be reading it
            try:
                os.replace(new, path)
                return
            except PermissionError:
                pass
        raise RuntimeError("cannot move the test mouse")

    with session(boot=[("START", 120)], env={"AD_MOUSE_FILE": str(path)}, turbo=False) as g:
        ready(g)
        for row in (3, 1, 5, 0, 4, 2):
            move(150, 84 + 16 * row)
            g.wait(40)
            assert g.mem(0xFFCD39, 1)[0] == row, (row, g.mem(0xFFCD39, 1)[0])
        table = g.mem(0xFFE420, 96)
        move(150, 40)
        g.wait(20)
        move(150, 40, click=True)
        g.wait(120)
        assert g.mem(0xFFCD39, 1)[0] == 2 and g.mem(0xFFE420, 96) == table, "a click on the card did something"
        move(150, 84 + 32)
        g.wait(40)
        move(150, 84 + 32, click=True)
        g.wait(260)
        assert g.mem(0xFFE420, 96) != table, "the click on 'standard' did nothing"
    print("mouse: every row, no click through the card")


def comes_and_goes(want):
    """The game cuts to this menu and away from it: the card is there in the pictures that show the menu, in no other."""
    seen = []
    with session(boot=[("START", 1)], turbo=False) as g, tempfile.TemporaryDirectory() as folder:
        def look():
            path = Path(folder).resolve() / f"{len(seen)}.png"
            shot = picture(g, path)
            seen.append((shown(shot, want) > .999, bool(shot[330:700, 600:1100].max() > 250)))

        while g.frame() < 604:
            pass
        while len(seen) < 60 and not (seen and seen[-1][1]):
            look()
        g.wait(200)
        while step(g) != 2:
            pass
        g.press("A", hold=2, after=0)
        for _ in range(20):
            look()
    assert (True, True) in seen and (False, False) in seen and all(card == menu for card, menu in seen), seen
    print("the card comes and goes with the menu")


def ram(out, old):
    """The game's RAM in the title menu, picture by picture the same as without the card."""
    script = ["WAIT 600", "PRESS START 6", "WAIT 214"]
    for i in range(24):
        script += [f"PRESS {'DOWN' if i % 4 else 'UP'} 4", "WAIT 20", f"DUMP_RAM {i:02}.ram", "WAIT 2"]
    script = "\n".join(script + ["EXIT 0"]) + "\n"
    runs = []
    for build in (BUILD, old):
        with tempfile.TemporaryDirectory(prefix="ad-run-") as folder:
            path = Path(folder) / "test.input"
            path.write_text(script, encoding="ascii")
            with session(boot=[], script=path, build=build) as g:
                g.proc.wait(timeout=120)
                runs.append({f.name: f.read_bytes() for f in sorted(g.folder.glob("*.ram"))})
    assert len(runs[0]) == 24 and runs[0] == runs[1], [n for n in runs[0] if runs[0][n] != runs[1].get(n)]
    print("RAM equal to the other build in 24 dumps of the title menu")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--old", type=Path)
    args = ap.parse_args()
    out = (args.out or Path(tempfile.mkdtemp())).resolve()
    out.mkdir(parents=True, exist_ok=True)
    want = card()

    def outside(a, b):
        d = np.abs(a - b).max(-1)
        place(d[..., None], want)[...] = 0
        return int((d > 0).sum())

    for lang in LANGUAGES:
        with title(AD_LANG=lang) as g:
            ready(g)
            rows = {}
            for _ in range(30):
                row = g.mem(0xFFCD39, 1)[0]
                if row not in rows:
                    rows[row] = picture(g, out / f"{lang}-row{row}.png")
                if len(rows) == ROWS:
                    break
                step(g)
            assert sorted(rows) == list(range(ROWS)), (lang, sorted(rows))
            for row, shot in rows.items():
                assert shown(shot, want) > .999, (lang, row, shown(shot, want))
            assert len({rows[r][Y + want.shape[0]:].tobytes() for r in rows}) == ROWS, "the highlight does not move"
            print(f"{lang}: card whole on {ROWS} rows", flush=True)

    if args.old:
        for lang in LANGUAGES:
            shots = []
            for build in (BUILD, args.old.resolve()):
                with session(boot=[("START", 120)], env={"AD_LANG": lang}, build=build) as g:
                    ready(g)
                    shots.append((picture(g, out / f"old-{lang}.png"), g.mem(0xFFE420, 96)))
            assert outside(shots[0][0], shots[1][0]) == 0 and shots[0][1] == shots[1][1], lang
            assert shown(shots[1][0], want) < .5
        print("outside the card equal to the other build in every language")
        ram(out, args.old.resolve())

    with title(GENESIS_HD_MARGIN="0") as g:
        ready(g)
        shot = picture(g, out / "no-margin.png")
        assert shot.shape[1] == 1280 and shown(shot, want) > .999
        print("without the margins: card whole")

    with title() as g:                          # the screens behind the menu
        ready(g)
        while step(g) != 2:
            pass
        g.press("A", after=260)
        assert shown(picture(g, out / "standard.png"), want) < .5
        g.press("A", after=260)
        assert shown(picture(g, out / "scenarios.png"), want) < .5
        print("settings menu, scenario list: no card")

    settings = out / "ad-port.ini"
    settings.write_text("hd_art = off\n", encoding="ascii")
    with session(boot=[("START", 120)], files=[settings]) as g:
        ready(g)
        assert "off, F10" in g.log.read_text(errors="replace")
        assert shown(picture(g, out / "f10.png"), want) < .5
        print("original pixels (F10): no card")

    with session(start="0") as g:
        assert shown(picture(g, out / "map.png"), want) < .5
        for _ in range(3):
            g.press("C", after=90)
        pick(g, RECORD, 150)
        pick(g, QUIT, 150)
        pick(g, QUIT_YES, 400)
        assert shown(picture(g, out / "quit.png"), want) > .999
        print("map: no card; back by Record -> Quit: card whole")

    mouse(out)
    comes_and_goes(want)
    print("OK")


if __name__ == "__main__":
    main()
