"""The computer's thinking at 64 times the CPU clock (recomp/game/ad_spec.c, docs/notes/controls.md).

    python tools/test_thinking.py [name ...]      needs the build of tools/build.ps1 (AD_TEST_BUILD=folder in build/)
"""
import argparse
import re
import time

import battle
import hd_battle as h
from drive import BITS
from hd_session import session
from test_extras import pick, rows
from test_hangar import END_TURN, LOAD, RECORD, SAVE, map_runs, system_menu

FAST, CLOCK = {"AD_FEATURES": ""}, {"AD_FEATURES": "", "AD_THINK_X": "1"}
TROUBLE = ("watchdog", "crash", "stack overflow", "instruction guard", "dispatch miss")


def table(g):
    return b"".join(g.mem(0xFFB000 + o, 0x600) for o in range(0, 0x1800, 0x600))


def units(data):
    return [data[i:i + 24] for i in range(0, len(data), 24) if data[i] < 0xFE]


def turns(g):
    """(seconds, frames) of every computer's turn so far."""
    return [(float(s), int(n)) for s, n in re.findall(r"Computer's turn: ([\d.]+) s thinking, (\d+) frames", log(g))]


def log(g):
    return g.log.read_text(encoding="utf-8", errors="replace")


def leave_turn(g):
    g.press("START", after=90)
    pick(g, END_TURN, 60)
    while g.mem(0xFFCDD2, 1) != b"\1":
        g.press("A", after=10)


def own_turn(g, seen, limit=400000):
    """Wait for the player's next turn without touching a button while the computer moves."""
    end = g.frame() + limit
    while len(turns(g)) <= seen:
        assert g.frame() < end, "the computer never finished"
        g.wait(30)
    while g.mem(0xFFCC17, 1) != b"\0" or not map_runs(g):
        assert g.frame() < end, "the player's turn never came"
        g.press("A", after=20)
    bad = [line for line in log(g).splitlines() if any(w in line.lower() for w in TROUBLE)]
    assert not bad, bad[:3]


def speed():
    """The largest scenarios: much faster, and the turn still does something sensible."""
    for start in ("15", "24"):
        got = []
        for env in (CLOCK, FAST):
            with session(start=start, turbo=False, env=env) as g:
                before = units(table(g))
                leave_turn(g)
                own_turn(g, 0)
                after = units(table(g))
                assert all(u[4] & 15 <= 10 and u[15] < 8 for u in after), "broken unit records"
                got.append(turns(g)[0] + (len(before), len(after), sum(u[4] & 15 for u in after)))
        (slow, n0, _, u0, s0), (fast, n1, was, u1, s1) = got
        assert n1 * 5 < n0 and fast < slow, got
        assert abs(u1 - u0) < was / 10 and abs(s1 - s0) < was, got
        print(f"speed: scenario {start}, {was} units: {slow:.1f} s -> {fast:.1f} s, {n0} -> {n1} frames; left {u0} / {u1} units, strength {s0} / {s1} ok")


def same():
    """Without battles the moves stay those of the console's clock, but for the few that hang on random numbers
    (ending the turn at another moment changes as many)."""
    for start in ("0", "1", "2", "4", "7"):
        got = []
        for env in (CLOCK, FAST):
            with session(start=start, turbo=False, env=env) as g:
                for i in range(256):                    # the player's units out of the way, no battle
                    if g.mem(0xFFB000 + 24 * i + 15, 1) == b"\0" and g.mem(0xFFB000 + 24 * i, 1)[0] < 0xFE:
                        h.write(g, 0xFFB000 + 24 * i, b"\xff")
                before = units(table(g))
                leave_turn(g)
                own_turn(g, 0)
                got.append((before, units(table(g)), "HD battle" in log(g)))
        (b0, a0, f0), (b1, a1, f1) = got
        assert b0 == b1
        differ = sum(x[:5] != y[:5] for x, y in zip(a0, a1)) + abs(len(a0) - len(a1))
        assert not f0 and not f1 and differ <= len(a0) // 8 + 5, differ
        print(f"same: scenario {start}, {len(a0)} units, {sum(x not in b0 for x in a0)} moved, {differ} different ok")


def held():
    """The button that ends the turn, still held when the computer starts: no menu. Pressed anew: the menu."""
    def menu(g):
        return g.mem(0xFFD148, 1) != b"\0" and RECORD in [r[1] for r in rows(g)]

    for start, seconds in (("2", .4), ("2", 1), ("7", .4), ("7", 1.5)):
        with session(start=start, turbo=False, env=FAST) as g:
            g.press("START", after=90)
            want = next(i for i, r in enumerate(rows(g)) if r[1] == END_TURN)
            while g.mem(0xFFCD3B, 1)[0] + g.mem(0xFFCD39, 1)[0] != want:
                g.press("DOWN", hold=2, after=20)
            g.call("set_input", keys="%x" % (1 << BITS["A"]))
            time.sleep(seconds)                     # real time, as a finger
            assert not menu(g), f"the menu opened, A held {seconds} s"
            g.call("set_input", keys="0")
            if start == "7":
                g.wait(3)
                g.call("set_input", keys="%x" % (1 << BITS["C"]))
                end = time.time() + 5
                while not menu(g):
                    assert time.time() < end and not turns(g), "a new press does not open the menu"
                g.call("set_input", keys="0")
            else:
                own_turn(g, 0)
            print(f"held: scenario {start}, A held {seconds} s - no menu{', C pressed anew - menu' if start == '7' else ''} ok")


def saves():
    """The game's own save made while the computer thinks, loaded afterwards."""
    with session(start="7", turbo=False, env=FAST) as g:
        leave_turn(g)
        for _ in range(60):                         # the game looks at the buttons once per unit
            g.press("C", hold=40, after=20)
            if RECORD in [r[1] for r in rows(g)] and g.mem(0xFFD148, 1) != b"\0":
                break
        else:
            raise AssertionError("the menu never opened")
        pick(g, RECORD, 90)
        pick(g, SAVE, 90)
        g.press("A", after=90)
        if len(rows(g)) == 2:                       # the slot is in use
            g.press("DOWN", after=20)
            g.press("A", after=90)
        g.wait(150)
        day, kept = g.mem(0xFFCC14, 3), table(g)
        while not turns(g):
            g.press("B", after=50)
        own_turn(g, 0)
        assert g.mem(0xFFCC14, 3) != day
        n = len(units(table(g)))
        print(f"save: made while the computer moves, its turn went on, {len(units(kept))} -> {n} units ok")
        assert "[SRAM] flushed" in log(g)
        system_menu(g, LOAD)
        for button in ("A", "DOWN", "A"):
            g.press(button, after=60)
        while g.mem(0xFFCDD2, 1) != b"\1":
            g.wait(5)
        assert g.mem(0xFFCC14, 3) == day
        own_turn(g, 1)                              # the loaded turn goes on to its end
        assert g.mem(0xFFCC14, 3) != day and abs(len(units(table(g))) - n) < 10
        print("save: loaded, the computer finished its turn, the player's came ok")
        state = str(g.folder / "test.state")
        assert g.call("save_state", path=state)["ok"]
        was = table(g)
        leave_turn(g)
        g.wait(200)
        assert g.call("load_state", path=state)["ok"]     # out of the thinking
        g.wait(60)
        assert table(g) == was and map_runs(g)
        print("save: a quick state loaded while the computer thinks ok")


def battles():
    """Battles of the computer's turn run at the console's clock."""
    ours, theirs = (297, 358, 277), (346, 332, 314)
    cat = battle.catalog()
    with session(turbo=False, env=FAST) as g:
        for i, (a, d) in enumerate(zip(ours, theirs)):
            y = 28 + 2 * i
            h.write(g, 0xFFB000 + 24 * i, bytes((y, 27)) + cat[a].record)
            h.write(g, 0xFFB0C0 + 24 * i, bytes((y, 28)) + cat[d].record)
            h.write(g, 0xFFB0D0 + 24 * i, b"\0")
        leave_turn(g)
        lengths, inside = [], None
        while not turns(g):
            now = h.in_battle(g)
            if now and inside is None:
                inside = g.frame()
            if not now and inside is not None:
                lengths.append(g.frame() - inside)
                inside = None
        assert lengths and max(lengths) > 100, lengths
        print("battles: frames", lengths, "ok")


CASES = (speed, same, held, saves, battles)

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*")
    names = ap.parse_args().names
    for case in CASES:
        if not names or case.__name__ in names:
            case()
    print("OK")
