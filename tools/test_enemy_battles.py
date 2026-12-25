"""The enemy's turn at full speed: does every battle show the units that fight?

    python tools/test_enemy_battles.py [--out DIR]

Scenario 0 with six different enemy units beside six different ones of the player; the turn is ended and
the pictures' units (the log's "HD battle" lines) are compared with the battle records in RAM.
"""
import argparse
import re
from pathlib import Path

import battle
from hd_battle import in_battle, write
from hd_session import session

OURS, THEIRS = (297, 358, 277, 595, 634, 301), (346, 332, 314, 589, 661, 335)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    units, fought, wrong = battle.catalog(), [], 0
    with session(turbo=False) as g:
        for i, (a, d) in enumerate(zip(OURS, THEIRS)):
            y = 28 + 2 * i
            write(g, 0xFFB000 + 24 * i, bytes((y, 27)) + units[a].record)
            write(g, 0xFFB0C0 + 24 * i, bytes((y, 28)) + units[d].record)
            write(g, 0xFFB0D0 + 24 * i, b"\0")
            write(g, 0xFFA000 + y * 64 + 26, bytes([1 + i % 3] * 4))
        g.press("START", after=60)
        g.press("DOWN", after=20)
        g.press("A", after=30)
        end, last = g.frame() + 12000, None
        while g.frame() < end and len(fought) < 6 and (g.mem(0xFFCDD2, 1) == b"\1" or not fought):
            if not in_battle(g):
                last = None if g.mem(0xFF0110, 1) != b"\4" else last
                g.wait(1)
                continue
            real = tuple(int.from_bytes(g.mem(int.from_bytes(g.mem(rec, 4), "big") + 2, 2), "big") for rec in (0xFFD068, 0xFFD088))
            if real == last:
                g.wait(2)
                continue
            last = real
            g.wait(8)
            lines = re.findall(r"HD battle: unit (\d+) .*?, unit (\d+) ", g.log.read_text(encoding="utf-8", errors="replace"))
            shown = tuple(map(int, lines[-1])) if lines else None
            wrong += shown != real
            fought.append(real)
            print(f"battle {len(fought)}: fighting {real}, shown {shown} {'ok' if shown == real else 'WRONG'}", flush=True)
            if args.out:
                args.out.mkdir(parents=True, exist_ok=True)
                g.wait(90)
                g.shot(args.out / f"enemy{len(fought)}.png")
    print("OK" if fought and not wrong else f"FAILED: {wrong} of {len(fought)}")


if __name__ == "__main__":
    main()
