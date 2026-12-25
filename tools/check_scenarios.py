"""Every scenario given: map, menu, end of turn, the enemy's turn. Art on and off must leave the same RAM.

    python tools/check_scenarios.py --out DIR [--scenario N ...]
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from compare_runs import run


def script(kind, rounds):
    dump = "SCREENSHOT {}.png" if kind == "png" else "DUMP_RAM {}.ram"
    out = ["WAIT 1500", dump.format("a_map"), "WAIT 2"]
    for b in ("RIGHT", "DOWN"):
        out += [f"PRESS {b} 90", "WAIT 100"]
    out += [dump.format("b_moved"), "WAIT 2", "PRESS C 6", "WAIT 90", dump.format("c_menu"), "WAIT 2", "PRESS B 6", "WAIT 60"]
    # Start, second row = end the turn (docs/notes/work-environment.md), then the enemy plays.
    out += ["PRESS START 6", "WAIT 60", dump.format("d_end"), "WAIT 2", "PRESS DOWN 6", "WAIT 20", "PRESS A 6", "WAIT 200"]
    for n in range(rounds):
        out += [dump.format(f"e_enemy{n:02}"), "WAIT 2", "WAIT 200", "PRESS A 6"]
    return "\n".join(out + ["EXIT 0"]) + "\n"


def check(n, folder, rounds):
    shots, log = run(script("png", rounds), start=str(n))
    for name, data in shots.items():
        if name.endswith(".hd.png"):
            (folder / f"s{n}_{name}").write_bytes(data)
    on, _ = run(script("ram", rounds), start=str(n))
    off, _ = run(script("ram", rounds), {"AD_HD_ART": "none"}, start=str(n))
    bad = [k for k in on if on[k] != off.get(k)]
    days = {v[0xCC16] for v in on.values()}
    battles = [line.split("HD battle: ")[1] for line in log.splitlines() if "HD battle" in line]
    trouble = [line for line in log.splitlines() if any(w in line.lower() for w in ("crash", "watchdog", "fatal", "no picture"))]
    return n, len(on), bad, sorted(days), battles, trouble


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--scenario", type=int, nargs="*", default=list(range(10)))
    ap.add_argument("--rounds", type=int, default=12, help="dumps of the enemy's turn, 200 frames apart")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(2) as pool:
        for n, count, bad, days, battles, trouble in pool.map(lambda n: check(n, args.out, args.rounds), args.scenario):
            print(f"scenario {n}: {count} dumps, RAM differs: {bad or 'nowhere'}, days {days}, battles {battles}, trouble {trouble or 'none'}", flush=True)


if __name__ == "__main__":
    main()
