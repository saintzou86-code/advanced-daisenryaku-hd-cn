"""Start a chosen battle in the HD build: two unit types, terrain, weather (tests and simulator).

    python tools/hd_battle.py ATTACKER DEFENDER [--terrain N] [--weapon N] [--out DIR] [--every N]

The two units of scenario 0 at (27,34) and (30,34) are replaced in RAM and the attack is given
through the game's own menus, so the fight is the game's. Needs scenario 0 (hd_session's default).
"""
import argparse
import os
from pathlib import Path

import battle
from hd_session import session

ATTACKER, DEFENDER = 0xFFB000, 0xFFB108


def write(g, addr, data):
    for i in range(0, len(data), 256):
        g.call("write_memory", addr=hex(addr + i), hex=data[i:i + 256].hex())


def in_battle(g):
    return g.mem(0xFF0110, 1) == b"\x04" and g.mem(0xFFCD04, 1) in (b"\x46", b"\x66")


def begin(g, attacker, defender, terrain=1, weapon=None, terrain2=None, setup=None, shift=0):
    """Returns once the battle runs. attacker / defender: unit numbers."""
    units = battle.catalog()
    a, d = units[attacker], units[defender]
    weapon = weapon or a.weapons[0]
    far = weapon.distance
    write(g, ATTACKER + 2, a.record)
    write(g, DEFENDER + 1, bytes([27 + far]) + d.record)
    write(g, DEFENDER + 0x10, b"\0")
    for addr in battle.OTHERS:
        write(g, addr, battle.GONE)
    write(g, 0xFFA000 + 34 * 64 + 27, bytes([terrain]) * far + bytes([terrain if terrain2 is None else terrain2]))
    if setup:
        setup(g)
    if not g.goto_hex(27, 34):
        raise RuntimeError("cannot select the attacker")
    g.wait(60 + shift)                          # in some frames the last confirmation is ignored
    g.press("A", after=180)
    g.press("DOWN", hold=2, after=50)
    g.press("A", after=250)
    for _ in range(8):
        if g.mem(0xFFCD39, 1)[0] == weapon.slot:
            break
        g.press("DOWN", hold=4, after=75)
    else:
        raise RuntimeError("weapon not in the menu")
    g.press("A", after=200)
    g.press("A", after=2)
    end = g.frame() + 700                       # 9 hexes: the shell flies for more than 300 frames
    while not in_battle(g):
        if g.frame() > end:
            raise RuntimeError("no battle")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("attacker", type=int)
    ap.add_argument("defender", type=int)
    ap.add_argument("--terrain", type=int, default=1)
    ap.add_argument("--terrain2", type=int)
    ap.add_argument("--every", type=int, default=40)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with session(turbo=False) as g:
        begin(g, args.attacker, args.defender, args.terrain, terrain2=args.terrain2)
        n = away = 0
        while away < 6 and n < 100:
            away = 0 if in_battle(g) else away + 1
            g.shot(args.out / f"{n:03}.png")
            n += 1
            g.wait(args.every if not away else 2)
        print(n, "shots,", (g.log.read_text(errors="replace").splitlines() or [""])[-3:])


if __name__ == "__main__":
    main()
