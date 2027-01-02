"""Armoured cars move in several steps (recomp/game/ad_extra.c, AD_EXTRA_SCOUT): movement left, fuel, zone of control, end of the turn.

    python tools/test_scouts.py      needs the build of tools/build.ps1 (AD_TEST_BUILD=folder in build/)
"""
import battle
import hd_battle as h
import hd_session
from hd_session import session
from test_extras import MOVE, PLAIN, go, pick, rows
from test_hangar import END_TURN, TANK, close, ground, menu, record

WAIT, ATTACK, SUPPLY, ARM, EVOLVE, REFIT = 0x00C6AC, 0x00D3BC, 0x00E38C, 0x00E110, 0x00EEB8, 0x00F092
CAR, CAR222, LIGHT, HEAVY, FIGHTER = 277, 278, 296, 84, 0        # PSW 6rad, SdKfz 222, Panzer I, Bf 110 C, Bf 109 E
ROM = hd_session.ROM.read_bytes()
SPEED = lambda k: ROM[0x2B1F2 + 34 * k + 8]
Y, X, ROAD = 34, 24, 3


def field(g, kind, fuel=90, enemy=(44, 34), terrain=ROAD):
    for a in battle.OTHERS:
        h.write(g, a, battle.GONE)
    for y in range(Y - 2, Y + 3):
        for x in range(X - 2, X + 18):
            ground(g, (x, y), terrain)
    h.write(g, h.ATTACKER, record((X, Y), kind, strength=9, fuel=fuel, ammo=bytes((5, 5, 0, 0))))
    h.write(g, h.DEFENDER, record(enemy, TANK, strength=9, fuel=30, ammo=bytes((9, 9, 9, 9)), army=g.mem(h.DEFENDER + 15, 1)[0]))


def unit(g):
    return g.mem(h.ATTACKER, 24)


def step(g, to, command=WAIT):
    """One move and the command after it; the movement it cost and the range the game gave it."""
    at, fuel = unit(g)[1::-1], unit(g)[5]
    menu(g, at)
    pick(g, MOVE, 200)
    limit = int.from_bytes(g.mem(0xFFCD4C, 2), "big")
    go(g, *to)
    g.press("A", after=300)
    assert unit(g)[1::-1] == bytes(to), (to, unit(g).hex())
    cost = fuel - unit(g)[5]
    if command:
        pick(g, command, 200)
    return cost, limit


def turn_ends(g):
    close(g)
    day = g.mem(0xFFCC14, 3)
    g.press("START", after=90)
    pick(g, END_TURN, 60)
    end = g.frame() + 6000
    while g.mem(0xFFCC17, 1) == b"\0" and g.mem(0xFFCC14, 3) == day:
        assert g.frame() < end, "the turn never ended"
        g.press("A", after=10)
    return unit(g)


def done(g):
    return bool(unit(g)[4] & 0x80)


def play(features="scout"):
    return session(start="0", env={"AD_FEATURES": features})


def steps():
    for kind in (CAR, CAR222):
        with play() as g:
            field(g, kind)
            first, limit = step(g, (X + 2, Y))
            assert limit == SPEED(kind) and first > 0, (limit, first)
            assert not done(g) and unit(g)[23] == first and unit(g)[4] & 0x40, unit(g).hex()
            got = menu(g, (X + 2, Y))
            assert MOVE in got and not {SUPPLY, ARM, EVOLVE, REFIT} & set(got), [hex(a) for a in got]
            close(g)
            second, limit = step(g, (X + 4, Y), None)
            assert limit == SPEED(kind) - first, limit
            for _ in range(3):                      # taken back: only this step
                g.press("B", after=90)
            close(g)
            assert unit(g)[1] == X + 2 and unit(g)[5] == 90 - first and unit(g)[23] == first and not done(g), unit(g).hex()
            spent, x = first, X + 2
            while not done(g):
                x += 1
                cost, limit = step(g, (x, Y))
                assert limit == SPEED(kind) - spent and cost <= limit, (limit, spent, cost)
                spent += cost
                assert unit(g)[5] == 90 - spent
            assert spent == SPEED(kind), spent
            assert unit(g)[5] == 90 - spent
            assert turn_ends(g)[23] == 0 and unit(g)[5] == 90 - spent and not done(g), unit(g).hex()
        print("steps:", kind, f"- {spent} of {SPEED(kind)} movement and as much fuel ok")


def others():
    for features, kind in (("", CAR), ("scout", LIGHT), ("scout", HEAVY), ("scout", FIGHTER)):
        with play(features) as g:
            field(g, kind)
            cost, _ = step(g, (X + 1, Y))
            least = (SPEED(kind) + 1) // 2 if kind in (HEAVY, FIGHTER) else cost
            assert done(g) and not unit(g)[23] and unit(g)[5] == 90 - least, unit(g).hex()
        print("one move only:", kind, features or "switch off", "ok")


def zone():
    with play() as g:
        field(g, CAR, enemy=(X + 3, Y))
        step(g, (X + 2, Y))
        assert done(g), "it goes on in an enemy's zone of control"
    print("zone of control: the move is over ok")


def short():
    """Two hexes of open ground cost this car 6 of its 8, a third one would cost 3."""
    with play() as g:
        field(g, CAR, terrain=PLAIN)
        cost, _ = step(g, (X + 2, Y))
        assert cost == 6 and done(g), (cost, unit(g).hex())
    print("not enough for another hex: the unit has acted ok")


def fight():
    with play() as g:
        field(g, CAR, enemy=(X + 4, Y))
        step(g, (X + 1, Y))
        step(g, (X + 3, Y), None)
        assert ATTACK in [r[1] for r in rows(g)]
        pick(g, ATTACK, 260)
        g.press("A", after=260)
        g.press("A", after=2)
        end = g.frame() + 6000
        while not done(g):
            assert g.frame() < end, "the fight never ended"
            g.press("A", after=10)
            if unit(g)[0] == 0xFF:
                break
    print("fight after two moves: the unit has acted ok")


def computer():
    """The computer's armoured cars (and some aircraft): three turns leave the same RAM with the switch on and off."""
    import compare_runs
    with play("") as g:
        foe = next(a for a in range(1, 8) if g.mem(0xFFC800 + 32 * a + 9, 1)[0] == 2)
        rec = g.mem(0xFFC800 + 32 * foe, 32)
        base, count = int.from_bytes(rec[4:8], "big") & 0xFFFF, rec[8]
        units = [g.mem(0xFF0000 | base + 24 * i, 24) for i in range(count)]
        land = [i for i, u in enumerate(units) if u[0] < 0xFE]
        g.press("START", after=90)
        down = next(i for i, r in enumerate(rows(g)) if r[1] == END_TURN)
    kinds = [287, 291, 286, 84, 192, 195, 292, 109]
    mine = list(zip(land, kinds))
    assert len(mine) >= 4, land
    out = [f"WAIT {compare_runs.START}"]
    for i, kind in mine:
        u = bytearray(units[i])
        u[2:10] = kind.to_bytes(2, "big") + bytes((u[4] & 0x70 | 8, ROM[0x2B1F2 + 34 * kind + 12], 5, 5, 0, 0))
        out += [f"WRITE_RAM8 {0xFF0000 + base + 24 * i + k:X} {v:X}" for k, v in enumerate(u)]
    out += ["DUMP_RAM 0.ram", "WAIT 2"]
    for turn in range(1, 4):
        out += ["PRESS B 6", "WAIT 90"] * 6 + ["PRESS START 6", "WAIT 100"] + ["PRESS DOWN 6", "WAIT 30"] * down + ["PRESS A 6", "WAIT 600"] + ["PRESS A 6", "WAIT 240"] * 25
        out += [f"DUMP_RAM {turn}.ram", "WAIT 2"]
    script = "\n".join(out + ["EXIT 0"]) + "\n"
    on, off = (compare_runs.run(script, {"AD_FEATURES": f})[0] for f in ("scout", ""))
    assert compare_runs.same(on, off), "the computer plays differently"
    days = {bytes(r[0xCC14:0xCC17]) for r in on.values()}
    at = lambda r, i: r[base + 24 * i:base + 24 * i + 24]
    moved = [kind for i, kind in mine if any(at(r, i)[0] < 0xFE and at(r, i)[:2] != units[i][:2] for r in on.values())]
    assert len(days) > 2 and len(moved) > 1, (days, moved)
    assert not any(r[base + 24 * i + 23] for r in on.values() for i in range(count)), "movement spent by the computer's units"
    print(f"computer: {len(days) - 1} turns, {moved} moved, the same with and without the switch ok")


def leftovers():
    """+$17 of the last map's records does not stay in the units of the next one."""
    with session(start="campaign", env={"AD_FEATURES": "scout,vehicle,gun", "AD_CHEAT": "1"}) as g:
        for i in range(256):
            h.write(g, 0xFFB000 + 24 * i + 23, b"\x05")
        (g.folder / "win").write_text("g")
        end = g.frame() + 60000
        while g.log.read_bytes().count(b"Restart: start of map") < 2:
            assert g.frame() < end, "no new map"
            g.press("START" if g.frame() % 4 == 0 else "A", after=20)
        g.wait(300)
        for a in range(1, 8):
            rec = g.mem(0xFFC800 + 32 * a, 32)
            if rec[9]:
                base = int.from_bytes(rec[4:8], "big") & 0xFFFF
                bad = [i for i in range(rec[8]) if g.mem(0xFF0000 | base + 24 * i + 23, 1)[0]]
                assert not bad, (a, bad)
    print("the next map: nothing is left in the computer's units ok")


if __name__ == "__main__":
    import sys
    for name in sys.argv[1:] or ("steps", "others", "zone", "short", "fight", "computer", "leftovers"):
        globals()[name]()
    print("OK")
