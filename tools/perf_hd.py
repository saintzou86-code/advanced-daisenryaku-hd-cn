"""Per-frame times of the HD build: median, 99 %, worst (docs/notes/hd-art.md, "Speed").

    python tools/perf_hd.py [--scenario N ...] [--sea]

Paced like in play, without a window: `machine` is the game plus the HD picture, the part that has
to fit into 16.7 ms.
"""
import argparse
import sys

import hd_battle as h
from hd_session import session


def rows(g, since):
    return [r for r in g.call("frame_performance")["rows"] if r[0] >= since]


def report(name, data):
    us = sorted(r[2] for r in data)
    if not us:
        return
    late = sum(u > 16683 for u in us)
    print(f"{name:26} n {len(us):4}  median {us[len(us) // 2] / 1000:5.1f}  99% {us[len(us) * 99 // 100] / 1000:5.1f}"
          f"  max {us[-1] / 1000:5.1f} ms  over 16.7: {late}", flush=True)


def measure(g, name, action):
    g.wait(5)
    start = g.frame()
    action()
    report(name, rows(g, start + 1))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--scenario", type=int, nargs="*", default=[0, 9])
    ap.add_argument("--sea", action="store_true", help="only sea battles")
    args = ap.parse_args()
    for a, d, terrain, slot in ((674, 673, 34, 0), (671, 673, 34, 1), (184, 674, 34, 1)) if args.sea else ():
        with session(turbo=False) as g:
            h.begin(g, a, d, terrain, h.battle.catalog()[a].weapons[slot])
            g.wait(20)
            measure(g, f"{a} against {d}", lambda: g.wait(400))
    for n in () if args.sea else args.scenario:
        with session(turbo=False, start=str(n)) as g:
            print(f"scenario {n}")
            measure(g, "map, idle", lambda: g.wait(300))

            def roam():
                for b in ("RIGHT", "DOWN", "LEFT", "UP") * 2:
                    g.press(b, hold=70, after=10)
            measure(g, "map, scrolling", roam)

            def menu():
                g.press("C", after=150)
                g.press("B", after=60)
            measure(g, "map menu", menu)
            if n == 0:
                h.begin(g, 296, 669)
                g.wait(20)
                measure(g, "battle", lambda: g.wait(400))


if __name__ == "__main__":
    sys.exit(main())
