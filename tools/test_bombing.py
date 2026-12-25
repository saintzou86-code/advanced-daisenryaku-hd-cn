"""Bombing the ground after another fight: is the bomber shown, and the ground under it?

    python tools/test_bombing.py [--out DIR]
"""
import argparse
import re
from pathlib import Path

import battle
from hd_battle import begin, in_battle, write
from hd_session import session


def bomb(g, slot, x, y, number, out=None):
    """The command of the game's own menu (third row) for a bomber put at (x, y)."""
    write(g, 0xFFB000 + 24 * slot, bytes((y, x)) + battle.catalog()[number].record + b"\xff" * 4 + bytes(10))
    g.wait(30)
    g.goto_hex(x, y)
    g.wait(40)
    g.press("A", after=90)
    g.press("DOWN", hold=2, after=40)
    g.press("DOWN", hold=2, after=40)
    g.press("A", after=1)
    end, n = g.frame() + 300, 0
    while not in_battle(g):
        if g.frame() > end:
            raise RuntimeError("no bombing")
        g.wait(1)
    while in_battle(g):
        g.wait(40)
        if out and in_battle(g):
            g.shot(out / f"bomb{number}_{n:02}.png")
            n += 1


def over(g):
    while g.mem(0xFF0110, 1) != b"\0" or g.mem(0xFFCD04, 1) in (b"\x46", b"\x66"):
        g.wait(5)
    g.wait(120)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
    wrong = 0
    # aircraft fought last (sky), then a tank did
    for fight, number in (((0, 235), 218), ((358, 297), 254)):
        with session(turbo=False) as g:
            for shift in (0, 5, 10, 15):
                try:
                    begin(g, *fight, 1, shift=shift)
                    break
                except RuntimeError:
                    pass
            over(g)
            bomb(g, 3, 25, 32, number, args.out)
            log = g.log.read_text(encoding="utf-8", errors="replace")
            unit, other = map(int, re.findall(r"HD battle: unit (-?\d+) .*?, unit (-?\d+) ", log)[-1])
            left = "original sprite" in log[log.rfind("HD battle: unit"):]
            good = unit == number and other == -1 and not left
            wrong += not good
            print(f"after {fight}: {number} bombs, shown {unit} against {other}{', original sprites' if left else ''} {'ok' if good else 'WRONG'}")
    print("FAILED" if wrong else "OK")


if __name__ == "__main__":
    main()
