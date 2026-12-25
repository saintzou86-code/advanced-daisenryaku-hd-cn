"""Many battles of every kind of unit: which of the game's own sprites are still on the HD screen?

    python tools/sweep_battles.py [--jobs=N] [ATTACKER-DEFENDER[-TERRAIN] ...]

Without arguments: one attacker and one defender of every class that has art. Prints the lines "original
sprite" of the game's log (ad_hd_hides_sprite in ad_hd.c); a clean battle prints "clean".
"""
import sys
from concurrent.futures import ThreadPoolExecutor

import battle
from hd_battle import begin
from hd_session import session


def pairs():
    have, first = battle.hd_units(), {}
    for unit in battle.catalog():
        if unit.number in have:
            first.setdefault(unit.label.split(" \u00b7 ")[1].split(" / ")[0], []).append(unit)
    for kind, group in first.items():
        sea = any(w in kind for w in ("\u8230", "\u822a\u6bcd", "\u6f5c\u8247"))
        armed = [u for u in group if u.weapons]
        ground = 34 if sea else 1
        if armed:
            u = armed[len(armed) // 2]
            yield u.number, 676 if sea else 297, ground
            yield u.number, 634 if not sea else 671, ground if sea else 2
        yield (674 if sea else 132), group[-1].number, ground


def fight(job):
    a, d, terrain = job
    silent = 0
    for shift in (0, 5, 10, 15, 0):
        try:
            with session(turbo=False) as g:
                begin(g, a, d, terrain, shift=shift)
                end = g.frame() + 1500
                while g.frame() < end and g.mem(0xFF0110, 1) == b"\x04":
                    g.wait(20)
                text = g.log.read_text(encoding="utf-8", errors="replace")
            text = text[text.rfind("HD battle: unit"):]
            return job, [line.split("sprite ")[1] for line in text.splitlines() if "original sprite" in line] or "clean"
        except RuntimeError as e:
            problem = str(e)
        except (TimeoutError, ConnectionError, ValueError) as e:       # the computer slept, or the game hangs
            silent += 1
            problem = f"NO ANSWER {silent}x ({type(e).__name__})"
            if silent > 1:
                break
    return job, problem


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--jobs=")]
    at_once = next((int(a[7:]) for a in sys.argv[1:] if a.startswith("--jobs=")), 3)
    jobs = [tuple(map(int, (a + "-1").split("-")[:3])) for a in args] or list(pairs())
    names = battle.catalog()
    with ThreadPoolExecutor(at_once) as pool:
        for (a, d, t), found in pool.map(fight, jobs):
            print(f"{names[a].label.split(' / ')[0]} -> {names[d].label.split(' / ')[0]} on {t}: {found}", flush=True)


if __name__ == "__main__":
    main()
