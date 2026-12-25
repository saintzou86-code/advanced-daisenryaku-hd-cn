"""HD screenshots of every kind of screen in one language, and a contact sheet of them.

    python tools/zh_screens.py [--lang zh] [--out DIR] [--sheet FILE.png] [--only NAME ...]

Needs the build of tools/build.ps1. The names are the functions below; the game runs isolated, without a window.
"""
import argparse
import os
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

import hd_battle as h
from hd_session import ROOT, session
from test_extras import ARMIES, go, pick, rows
from test_hangar import BUILD, DEPLOY, ON, TANK, TOWN, close, end_turn, first, ground, menu, opened, place, put_in_store, record

LIST, INCOME, STATUS, SETTINGS = 0x0105FE, 0x010280, 0x010BC0, 0x01245A
SHOTS = []
OUT = None
LANG = "zh"


def shot(g, name):
    path = OUT / f"{len(SHOTS):02d}-{name}.png"
    g.shot(path)
    SHOTS.append((name, path.with_name(path.stem + ".hd.png")))


def start(**kw):
    kw["env"] = dict(kw.get("env", {}), AD_LANG=LANG)
    return session(**kw)


def hold(g, button, frames, after=30):
    g.press(button, hold=frames, after=after)


def intro():
    with start(boot=[], turbo=False) as g:
        for frame, name in ((330, "credits"), (2620, "logo"), (4000, "caption")):
            g.wait(max(0, frame - g.frame()))
            shot(g, name)


def menus():
    with start(boot=[("START", 120)]) as g:
        g.wait(max(0, 820 - g.frame()))
        shot(g, "title menu")
        for _ in range(12):                      # a press may move two rows
            if g.mem(0xFFCD39, 1) == b"\2":
                break
            g.press("DOWN", hold=4, after=30)
        g.press("A", after=260)
        shot(g, "standard menu")
        g.press("A", after=260)
        shot(g, "scenario list")


def campaign():
    with start(boot=[("START", 120), ("DOWN", 20), ("A", 400)], turbo=False) as g:
        g.wait(max(0, 1250 - g.frame()))        # the menu's buttons come from the script
        for page in range(5):                    # the scenario, two pages, up to the first turn
            hold(g, "A", 800 if page in (2, 3) else 120)
            if page in (2, 3):                  # START after page 1 only ends its typing
                shot(g, f"briefing {page - 1}")
            g.press("START", after=60)
        g.wait(120)
        shot(g, "turn screen")


def map_menus():
    with start(start="5") as g:
        shot(g, "map")
        for wait in (90, 90):
            g.press("C", after=wait)
        shot(g, "map menu")
        page = [r[1] for r in rows(g)]
        for action, name in ((LIST, "unit list"), (STATUS, "status"), (INCOME, "income")):
            while [r[1] for r in rows(g)] != page:
                close(g)
                g.press("C", after=90)
                g.press("C", after=90)
            pick(g, action, 260)
            shot(g, name)
            for _ in range(3):
                g.press("B", after=70)
        close(g)
        for _ in range(3):
            g.press("C", after=90)
        shot(g, "system menu")
        pick(g, SETTINGS, 260)
        shot(g, "settings")


def unit():
    with start(start="0", turbo=False, env=ON) as g:
        menu(g, (27, 34))
        shot(g, "unit menu")
        close(g)
        for number in (369, 634, 353):
            put_in_store(g, place(g), number)
        end_turn(g)                              # a stored unit comes out on the next day
        at = place(g)
        ground(g, at, TOWN)
        menu(g, at)
        shot(g, "production hex")
        pick(g, DEPLOY, 200)
        shot(g, "hangar list")
    with start(start="0", turbo=False) as g:
        at = place(g)
        ground(g, at, TOWN)
        menu(g, at)
        pick(g, BUILD, 200)
        shot(g, "production")


def battle():
    with start(start="0", turbo=False) as g:
        press, seen = g.press, []

        def watched(button, hold=6, after=30):
            press(button, hold=hold, after=after)
            if button == "A":
                seen.append(1)
                if len(seen) in (2, 3):
                    shot(g, "weapon menu" if len(seen) == 2 else "target list")
        g.press = watched
        h.begin(g, TANK, 669)
        g.press = press
        g.wait(60)
        shot(g, "battle")


def victory():
    for where, name in (("0", "victory"), ("campaign", "result text")):
        conquer(where, name)


def conquer(where, name):
    """The last enemy capital falls: the result of a scenario, or the campaign's text."""
    from test_rewards import CAPTURE, INFANTRY
    with start(start=where, turbo=False) as g:
        enemies = [n for n in range(8) if g.mem(ARMIES + 32 * n + 9, 1)[0] and not g.mem(ARMIES + 11, 1)[0] >> n & 1]
        for n in enemies[1:]:
            h.write(g, ARMIES + 32 * n + 9, b"\0")
        enemy, slot = ARMIES + 32 * enemies[0], first(g)[0]
        for _ in range(60):
            army = g.mem(enemy, 32)
            at = army[13], army[12]
            for o in range(0, 0x1800, 24):
                if tuple(g.mem(0xFFB000 + o, 2)) == (at[1], at[0]):
                    h.write(g, 0xFFB000 + o, b"\xff" + bytes(23))
            h.write(g, slot, record(at, INFANTRY, strength=10))
            menu(g, at)
            pick(g, CAPTURE, 30)
            late = g.frame() + 900
            while g.mem(enemy + 9, 1)[0] and not g.mem(slot + 4, 1)[0] & 0x80 and g.frame() < late:
                g.wait(10)
            g.wait(60)
            if not g.mem(enemy + 9, 1)[0]:
                break
        g.wait(700)
        if where == "campaign":
            hold(g, "A", 400)
        shot(g, name)


SCREENS = (intro, menus, campaign, map_menus, unit, battle, victory)


def sheet(path, columns=5, width=400):
    height = width * 896 // 1592                # 16:9 with the side margins
    out = Image.new("RGB", (columns * width, (len(SHOTS) + columns - 1) // columns * (height + 20)), (24, 24, 24))
    font = ImageFont.truetype(str(ROOT / "tools" / "hd" / "fonts" / "NunitoSans-Medium-w94.ttf"), 14)
    for i, (name, file) in enumerate(SHOTS):
        im = Image.open(file).convert("RGB")
        x, y = i % columns * width, i // columns * (height + 20)
        out.paste(im.resize((width - 4, height), Image.Resampling.LANCZOS), (x, y + 20))
        ImageDraw.Draw(out).text((x + 4, y + 2), name, font=font, fill=(240, 220, 120))
    out.save(path)
    print(path)


def main():
    global OUT, LANG
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--lang", default="zh")
    ap.add_argument("--out", type=Path, default=ROOT / "build" / "screens")
    ap.add_argument("--sheet", type=Path)
    ap.add_argument("--only", nargs="*", choices=[f.__name__ for f in SCREENS])
    args = ap.parse_args()
    OUT, LANG = args.out.resolve(), args.lang
    OUT.mkdir(parents=True, exist_ok=True)
    for old in OUT.glob("*.png"):
        old.unlink()
    for f in SCREENS:
        if not args.only or f.__name__ in args.only:
            f()
            print(f.__name__, "ok", flush=True)
    sheet(args.sheet or OUT / "sheet.png")


if __name__ == "__main__":
    main()
