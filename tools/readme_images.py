"""The pictures of README.md, taken from the running game (docs/images, JPEG, 1280 pixels wide).

    python tools/readme_images.py [--out docs/images] [--only title]      needs the build of tools/build.ps1

The Esc menu is opened with the virtual controller of tools/test_pad.py; the game writes its page to a file (AD_MENU_SHOT), which is
laid over the map here as the game does on the screen.
"""
import argparse
import tempfile
import time
from pathlib import Path

from PIL import Image

import hd_battle as h
from hd_session import ROOT, session
from test_pad import VIRTUAL, Pad
from zh_screens import hold

WIDTH = 1280


def keep(g, folder, name):
    g.shot(folder / f"{name}.png")
    return Image.open(folder / f"{name}.hd.png").convert("RGB")


def save(im, out, name):
    im = im.resize((WIDTH, im.height * WIDTH // im.width), Image.Resampling.LANCZOS)
    im.save(out / f"{name}.jpg", quality=88, optimize=True)
    print(out / f"{name}.jpg", (out / f"{name}.jpg").stat().st_size)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=ROOT / "docs" / "images")
    ap.add_argument("--only", choices=["title"], help="only the title menu")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        with session(boot=[("START", 120)]) as g:
            g.wait(max(0, 820 - g.frame()))
            save(keep(g, folder, "title"), args.out, "title")
        if args.only:
            return
        pad = Pad(folder / "pad.txt")
        env = {"AD_MENU_SHOT": str(folder / "page"), "AD_TEST_PAD": str(pad.path), **VIRTUAL}
        with session(start="8", turbo=False, env=env) as g:
            g.wait(120)
            board = keep(g, folder, "map")
            save(board, args.out, "map")
            pad("SELECT", after=.5)
            pad(*["DOWN"] * 6, "A", after=.3)   # the page of the switches
            page = Image.open(max(folder.glob("page*.bmp"))).convert("RGBA").resize(board.size)
            save(Image.alpha_composite(board.convert("RGBA"), page).convert("RGB"), args.out, "menu")
            pad("B", "B", after=.5)
        with session(turbo=False) as g:
            h.begin(g, 359, 408)                # Panzer IV E against Sherman
            g.wait(150)
            save(keep(g, folder, "battle"), args.out, "battle")
        with session(boot=[("START", 120), ("DOWN", 20), ("A", 400)], turbo=False) as g:
            g.wait(max(0, 1250 - g.frame()))    # as in zh_screens.py
            for n in (120, 800, 800):
                hold(g, "A", n)
                g.press("START", after=60) if n == 120 else None
            save(keep(g, folder, "briefing"), args.out, "briefing")


if __name__ == "__main__":
    main()
