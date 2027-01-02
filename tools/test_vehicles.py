"""Vehicles of units (recomp/game/ad_extra.c): infantry and towed guns own a vehicle and turn into it.

    python tools/test_vehicles.py [name ...]      needs the build of tools/build.ps1 (AD_TEST_BUILD=folder in build/)

AD_TEST_SHOTS=folder keeps pictures.
"""
import argparse

import hd_battle as h
import hd_session
from hd_session import session
from test_extras import ARMIES, PLAIN, TERRAIN, MOVE, go, own_units, pick, rows
from test_hangar import (TANK, TOWN, change_map, close, end_turn, first, ground, load, menu, opened, place, record, save, shot,
                         TEXT as TEXT_STORE, DEPLOY)

ROM = hd_session.ROM.read_bytes()
BUY, MOUNT, DISMOUNT = 0x2FFE20, 0x2FFE30, 0x2FFE40
MERGE, EVOLVE, REFIT, WAIT, LOAD = 0x00E88C, 0x00EEB8, 0x00F092, 0x00C6AC, 0x00BFC6
ON = {"AD_FEATURES": "vehicle"}
MAN, GUN, OPEL = 634, 576, 560
TYPES, WEAPONS = 0x2B1F2, 0x30D96
FULL = b"\xff" * 4


def word(a):
    return int.from_bytes(ROM[a:a + 2], "big")


def fuel_of(number):
    return ROM[TYPES + 34 * number + 12]


def ammo_of(number, load=0):
    return bytes(ROM[WEAPONS + 14 * word(TYPES + 34 * number + 26 + 2 * k) + 10 + load] for k in range(4))


def cost(number, terrain, season=0):
    return ROM[0x238FA + 60 * ROM[TYPES + 34 * number + 13] + ROM[0x2AB3A + 12 * terrain + 2 * season]]


def number(unit):
    return int.from_bytes(unit[2:4], "big")


def owner(at, kind=MAN, vehicle=1, **data):
    """A unit on foot that owns a vehicle with full tank."""
    return record(at, kind, **data)[:23] + bytes([vehicle])


def ready(g, addr):
    """The next turn for one unit, without the computer's."""
    unit = g.mem(addr, 24)
    h.write(g, addr + 4, bytes([unit[4] & 0x7F]))


def buy():
    for kind in (MAN, GUN):
        with session(start="5", env=ON) as g:
            at = place(g)
            addr, _ = first(g)
            ground(g, at, TOWN)
            h.write(g, addr, record(at, kind, fuel=9))
            h.write(g, ARMIES, (5000).to_bytes(4, "big"))
            was = g.mem(addr, 24)
            assert BUY in menu(g, at) and MOUNT not in [r[1] for r in rows(g)]
            shot(g, f"buy-row-{kind}")
            pick(g, BUY, 200)
            data = g.mem(0xFFEC00, 4 + 4 * 16)
            types = [int.from_bytes(data[4 + 4 * i:8 + 4 * i], "big") for i in range(int.from_bytes(data[:2], "big"))]
            assert [(t - TYPES) // 34 for t in types] == [560, 561, 562], types
            shot(g, f"buy-list-{kind}")
            g.press("B", after=200)             # nothing bought: back in the unit's menu
            assert g.mem(addr, 24) == was and int.from_bytes(g.mem(ARMIES, 4), "big") == 5000
            assert opened(g) and BUY in [r[1] for r in rows(g)]
            pick(g, BUY, 200)
            g.press("DOWN", after=30)
            col, row = g.mem(0xFFCD38, 2)
            got = (row * int.from_bytes(g.mem(0xFFCD32, 2), "big") + col)
            g.press("A", after=260)
            now = g.mem(addr, 24)
            assert now[23] == 1 + got and now[:23] == was[:23], (was.hex(), now.hex())
            price = word(types[got] + 14) * (ROM[types[got] + 18] & 15)
            assert int.from_bytes(g.mem(ARMIES, 4), "big") == 5000 - price
            left = [r[1] for r in rows(g)]
            assert opened(g) and BUY not in left and {MOUNT, MOVE} <= set(left), [hex(r) for r in left]
            shot(g, f"bought-{kind}")
            pick(g, MOVE, 150)                  # the unit goes on: it moves, back, moves again and waits
            reach = g.mem(0xFF7000, 4096)
            goal = next((x, y) for y in range(at[1] - 3, at[1] + 4) for x in range(at[0] - 3, at[0] + 4)
                        if (x, y) != at and reach[64 * y + x] & 0x46 == 0x40)
            go(g, *goal)
            g.press("A", after=260)
            assert WAIT in [r[1] for r in rows(g)]
            g.press("B", after=150)
            assert g.mem(addr, 24) == now, "taking the move back changed the unit"
            go(g, *goal)
            g.press("A", after=260)
            pick(g, WAIT, 200)
            end = g.mem(addr, 24)
            assert (end[1], end[0]) == goal and end[4] & 0x80 and end[23] == now[23], end.hex()
            print("buy: unit", kind, "vehicle", 560 + got, "for", price, "- and moves on ok")
    with session(start="5", env=ON) as g:
        at, addr = place(g, near=False), first(g)[0]
        ground(g, at, TOWN)
        h.write(g, addr, record(at, MAN))
        assert BUY not in menu(g, at), "out of the capital's reach"
        close(g)
        at = place(g)
        ground(g, at, TOWN)
        h.write(g, addr, record(at, TANK))
        assert BUY not in menu(g, at), "a tank"
        print("buy: only for infantry and guns where units are produced ok")


def ride():
    for kind, load_, ammo in ((MAN, 0, (3, 0, 0, 0)), (GUN, 0, (4, 0, 0, 3)), (638, 2, (1, 0, 2, 0))):
        assert all(a <= b for a, b in zip(ammo, ammo_of(kind, load_)))
        with session(start="5", env=ON) as g:
            at = place(g)
            addr, _ = first(g)
            ground(g, at, PLAIN)
            foot = owner(at, kind, strength=6, fuel=7, ammo=ammo, experience=0x37, load=load_)
            h.write(g, addr, foot)
            got = menu(g, at)
            assert MOUNT in got and DISMOUNT not in got, [hex(r) for r in got]
            shot(g, f"mount-row-{kind}")
            pick(g, MOUNT, 220)
            now = g.mem(addr, 24)
            assert number(now) == OPEL and now[4] == 0x86 and now[23] & 0x80 and now[14:16] == foot[14:16], now.hex()
            assert now[5] == fuel_of(OPEL) and now[6:10] == ammo_of(OPEL) and all(b & 0x80 for b in now[10:14])
            shot(g, f"riding-{kind}")
            ready(g, addr)
            got = menu(g, at)
            assert DISMOUNT in got and not {MOUNT, BUY, MERGE, EVOLVE, REFIT} & set(got), [hex(r) for r in got]
            pick(g, MOVE, 150)                  # drive one hex, then get off there
            reach = g.mem(0xFF7000, 4096)
            goal = next((x, y) for y in range(at[1] - 3, at[1] + 4) for x in range(at[0] - 3, at[0] + 4)
                        if (x, y) != at and reach[64 * y + x] & 0x46 == 0x40 and cost(kind, g.mem(TERRAIN + 64 * y + x, 1)[0] & 127) != 255)
            go(g, *goal)
            g.press("A", after=260)
            got = [r[1] for r in rows(g)]
            assert DISMOUNT in got and WAIT in got, [hex(r) for r in got]
            pick(g, DISMOUNT, 220)
            now = g.mem(addr, 24)
            assert (now[1], now[0]) == goal and number(now) == kind and now[4] == 0x86 and now[23] == 1, now.hex()
            assert now[5:10] == foot[5:10] and now[14:16] == foot[14:16] and now[16] >> 5 == load_, (foot.hex(), now.hex())
            assert not menu(g, goal), "a unit that got off can act"
            g.press("B", after=70)              # its data at the bottom of the screen
            ready(g, addr)
            assert MOUNT in menu(g, goal)
            pick(g, MOUNT, 220)
            again = g.mem(addr, 24)
            assert fuel_of(OPEL) - 8 <= again[5] < fuel_of(OPEL), ("the vehicle's fuel", again[5])
            print("ride: unit", kind, "on, drives, off, on again ok")


def limits():
    with session(start="5", env=ON) as g:
        at, addr = place(g), first(g)[0]
        rough = next(t for t in range(0x45) if cost(MAN, t) != 255 and cost(OPEL, t) == 255)
        ground(g, at, rough)
        h.write(g, addr, owner(at))
        assert MOUNT not in menu(g, at), hex(rough)
        close(g)
        print(f"limits: no vehicle on terrain {rough:02X} ok")
        # another unit cannot board a vehicle that is in use
        other = next(a for a, u in own_units(g) if a != addr)
        beside = (at[0] + 1, at[1])
        for hexes in (at, beside):
            ground(g, hexes, PLAIN)
        for used in (False, True):
            h.write(g, addr, record(at, OPEL, fuel=50, ammo=(0, 0, 0, 4))[:23] + bytes([0x81 if used else 0]))
            h.write(g, other, record(beside, MAN, fuel=9))
            menu(g, beside)
            pick(g, MOVE, 150)
            free = g.mem(0xFF7000 + 64 * at[1] + at[0], 1)[0] & 2
            assert bool(free) != used, (used, free)
            g.press("B", after=60)
            close(g)
        print("limits: a vehicle in use takes nobody else ok")
        # supplied in town: both halves
        ground(g, at, TOWN)
        h.write(g, addr, owner(at, fuel=5, ammo=(1, 0, 0, 0)))
        h.write(g, ARMIES, (9000).to_bytes(4, "big"))
        assert MOUNT in menu(g, at)
        pick(g, MOUNT, 220)
        ready(g, addr)
        menu(g, at)
        pick(g, 0x00E38C, 220)
        close(g)
        ready(g, addr)
        menu(g, at)
        pick(g, DISMOUNT, 220)
        now = g.mem(addr, 24)
        assert now[5] == fuel_of(MAN) and now[6:10] == ammo_of(MAN), now.hex()
        print("limits: supply fills both halves ok")
        price = lambda k: word(TYPES + 34 * k + 14)
        for kind, partner, mark in ((MAN, OPEL, 1), (GUN, OPEL, 1), (OPEL, MAN, 0x81), (MAN, 0, 0)):
            close(g)
            h.write(g, addr, record(at, kind, strength=3, fuel=fuel_of(kind), ammo=ammo_of(kind))[:23] + bytes([mark]))
            h.write(g, ARMIES, (9000).to_bytes(4, "big"))
            menu(g, at)
            pick(g, 0x00E38C, 220)
            more = (g.mem(addr + 4, 1)[0] & 15) - 3
            paid = 9000 - int.from_bytes(g.mem(ARMIES, 4), "big")
            assert more > 0 and paid == more * (price(kind) + (price(partner) if partner else 0)), (kind, partner, more, paid)
            print(f"limits: {more} losses of {kind} with {partner or 'nothing'} replaced for {paid} ok")
    with session(start="5", env={"AD_FEATURES": ""}) as g:
        at, addr = place(g), first(g)[0]
        ground(g, at, TOWN)
        h.write(g, addr, owner(at))
        assert not {BUY, MOUNT} & set(menu(g, at))
        close(g)
        h.write(g, addr, record(at, OPEL, fuel=50, ammo=(0, 0, 0, 4))[:23] + b"\x81")
        assert DISMOUNT in menu(g, at), "stuck aboard with the switch off"
        print("limits: switch off - nothing new, but everybody can get off ok")


def terrain():
    """What the unit owns must get there too, and nobody takes it aboard."""
    everything = set(range(0x45))
    def reach(g, at, addr, unit):
        close(g)
        h.write(g, addr, unit)
        assert MOVE in menu(g, at)
        pick(g, MOVE, 150)
        got = g.mem(0xFF7000, 4096)
        g.press("B", after=60)
        close(g)
        return got
    gun = lambda at: record(at, MAN, fuel=40)[:23] + b"\x20"
    with session(start="5", env={"AD_FEATURES": "vehicle,gun"}) as g:
        at, addr = place(g), first(g)[0]
        beside = (at[0] + 1, at[1])
        for x in range(at[0] - 2, at[0] + 3):
            for y in range(at[1] - 2, at[1] + 3):
                ground(g, (x, y), PLAIN)
        for a, u in own_units(g):
            if a != addr and abs(u[1] - at[0]) < 4 and abs(u[0] - at[1]) < 4:
                h.write(g, a, b"\xff")
        for label, unit, own in (("vehicle", owner(at, fuel=40), OPEL), ("gun", gun(at), 576)):
            for kind in sorted(t for t in everything if cost(MAN, t) != 255 and cost(MAN, t) < 4 and cost(own, t) == 255)[:3]:
                ground(g, beside, kind)
                spot = 64 * beside[1] + beside[0]
                assert reach(g, at, addr, record(at, MAN, fuel=40))[spot] & 0x40, f"infantry cannot enter {kind:02X}"
                assert not reach(g, at, addr, unit)[spot] & 0x40, f"{label} on {kind:02X}"
                print(f"terrain: infantry with a {label} stays out of {kind:02X} ok")
        ground(g, beside, PLAIN)
        other = next(a for a, u in own_units(g) if a != addr)
        h.write(g, other, record(beside, OPEL, fuel=50, ammo=(0, 0, 0, 4)))
        for label, unit, free in (("nothing", record(at, MAN, fuel=40), True), ("a vehicle", owner(at, fuel=40), False), ("a gun", gun(at), False)):
            got = reach(g, at, addr, unit)[64 * beside[1] + beside[0]] & 2
            assert bool(got) == free, (label, got)
            print("terrain: infantry with", label, "- a truck takes it aboard" if free else "- no truck takes it", "ok")
    march()


LANDING_SHIP, PORT, UNLOAD, DISBAND, EXEC = 677, 0x24, 0x00C062, 0x00E7E8, 0x00E81C
ITS_GUN, ALL = 0x2FFE60, 0x2FFE70


def ship():
    """Who owns a vehicle or a gun goes aboard a landing ship as one unit, and ashore where all of it can stand."""
    with session(start="5", env={"AD_FEATURES": "vehicle,gun"}) as g:
        at, units = place(g), own_units(g)
        addr = first(g)[0]
        other = [a for a, u in units if a != addr][:3]
        base = units[0][0]
        beside, shore = (at[0] + 1, at[1]), (at[0] + 2, at[1])
        for a, u in units:
            if a != addr and abs(u[1] - at[0]) < 5 and abs(u[0] - at[1]) < 5:
                h.write(g, a, b"\xff")
        for x in range(at[0] - 2, at[0] + 4):
            for y in range(at[1] - 2, at[1] + 3):
                ground(g, (x, y), PLAIN)
        ground(g, beside, PORT)
        rough = next(t for t in range(0x45) if cost(MAN, t) < 4 and cost(OPEL, t) == 255 and cost(576, t) == 255)
        vessel = other[0]
        cases = (("infantry with a vehicle", MAN, 1), ("infantry with a gun", MAN, 0x20), ("infantry with both", MAN, 0x21),
                 ("infantry in its vehicle", OPEL, 0x81), ("a gun with a vehicle", GUN, 1), ("infantry with nothing", MAN, 0))
        for label, kind, mark in cases:
            unit = record(at, kind, fuel=30, ammo=ammo_of(kind))[:23] + bytes([mark])
            h.write(g, addr, unit)
            h.write(g, vessel, record(beside, LANDING_SHIP, fuel=90, ammo=bytes(4)))
            ground(g, shore, rough)
            menu(g, at)
            pick(g, MOVE, 150)
            go(g, *beside)
            g.press("A", after=300)
            assert LOAD in [r[1] for r in rows(g)], (label, [hex(r[1]) for r in rows(g)])
            pick(g, LOAD, 250)
            now, by = g.mem(addr, 24), g.mem(vessel, 24)
            held = [b for b in by[10:14] if not b & 0x80]
            assert now[4] & 0x10 and held == [(addr - base) // 24] and by[4] & 0x20, (label, now.hex(), by.hex())
            assert now[2:4] == unit[2:4] and now[10:14] == unit[10:14] and now[23] == mark, (label, now.hex())
            ready(g, vessel)
            for land in (False, True):
                if land:
                    ground(g, shore, PLAIN)
                elif not mark:
                    continue
                menu(g, beside)
                shot(g, f"ship-{kind}-{mark:02x}")
                pick(g, UNLOAD, 150)
                g.press("A", after=100)
                for _ in range(8):
                    if g.cursor() == shore:
                        break
                    g.press("RIGHT", after=60)
                assert g.cursor() == shore, g.cursor()
                g.press("A", after=250)
                now = g.mem(addr, 24)
                assert bool(now[4] & 0x10) != land, (label, land, now.hex())
                g.wait(150)                     # the game's message
                for _ in range(4):              # out of the choice of the hex and the list of passengers, to the menu
                    if land or opened(g):
                        break
                    g.press("B", after=110)
                close(g)
                if not land:
                    ready(g, vessel)
            assert now[1::-1] == bytes(shore) and now[2:4] == unit[2:4] and now[10:14] == unit[10:14] and now[23] == mark, (label, now.hex())
            print("ship:", label, "- aboard in one place, ashore, not on ground it cannot enter ok" if mark else "- aboard and ashore ok")
            h.write(g, addr, b"\xff")
        # three of them fill it
        for n, a in enumerate((addr, *other[1:])):
            h.write(g, a, record(beside, MAN, flags=0x10)[:23] + b"\x01")
        cargo = bytes((a - base) // 24 for a in (addr, *other[1:])) + b"\xff"
        h.write(g, vessel, record(beside, LANDING_SHIP, fuel=90, ammo=bytes(4), flags=0x20, cargo=cargo))
        last = next(a for a, u in own_units(g) if a not in (addr, *other) and a != base)
        h.write(g, last, owner(at, fuel=30))
        menu(g, at)
        pick(g, MOVE, 150)
        assert not g.mem(0xFF7000 + 64 * beside[1] + beside[0], 1)[0] & 2, "a fourth one"
        print("ship: three fill it ok")


def disband():
    """"Disband" asks what: the vehicle, the gun or all."""
    with session(start="5", env={"AD_FEATURES": "vehicle,gun"}) as g:
        at, addr = place(g), first(g)[0]
        ground(g, at, PLAIN)
        foot = lambda mark: record(at, MAN, fuel=30, ammo=(3, 3, 9 if mark & 0x70 else 0, 0))[:23] + bytes([mark])
        cases = ((foot(0x21), BUY, 0x20), (foot(0x21), ITS_GUN, 0x01), (foot(0x01), BUY, 0), (foot(0x20), ITS_GUN, 0), (owner(at, GUN, fuel=30), BUY, 0))
        for unit, what, left in cases:
            for sure in (False, True):
                close(g)
                h.write(g, addr, unit)
                menu(g, at)
                pick(g, DISBAND, 120)
                got = [r[1] for r in rows(g)]
                assert got == [t for t, has in ((BUY, unit[23] & 15), (ITS_GUN, unit[23] & 0x70), (ALL, 1)) if has], [hex(t) for t in got]
                shot(g, f"disband-{unit[23]:02x}")
                pick(g, what, 120)
                shot(g, f"disband-sure-{unit[23]:02x}")
                if not sure:
                    g.press("B", after=120)
                    assert g.mem(addr, 24) == unit and MOVE in [r[1] for r in rows(g)]
                    continue
                pick(g, EXEC, 200)
                now = g.mem(addr, 24)
                assert now[23] == left and not now[4] & 0x80 and now[2:4] == unit[2:4] and now[5] == unit[5], now.hex()
                if what == ITS_GUN:
                    assert now[8] == 0, now.hex()
                assert opened(g) and MOVE in [r[1] for r in rows(g)], "its menu is open again"
            print(f"disband: {number(unit)} {unit[23]:02X} without", "its vehicle" if what == BUY else "its gun", f"- {left:02X} ok")
        close(g)
        h.write(g, addr, foot(0x21))
        menu(g, at)
        pick(g, MOUNT, 220)
        riding = g.mem(addr, 24)
        assert number(riding) == OPEL
        for what, kind, mark in ((ITS_GUN, OPEL, riding[23]), (BUY, MAN, 0)):
            ready(g, addr)
            menu(g, at)
            pick(g, DISBAND, 120)
            pick(g, what, 120)
            pick(g, EXEC, 220)
            now = g.mem(addr, 24)
            assert number(now) == kind and now[23] == mark and bool(now[4] & 0x80) == (what == BUY), now.hex()
            close(g)
        assert now[5] == 30 and now[6] == 3 and now[8] == 0, now.hex()
        print("disband: the gun while riding, then the vehicle ok")
        for unit in (foot(0x21), foot(0)):
            h.write(g, addr, unit)
            menu(g, at)
            pick(g, DISBAND, 120)
            if unit[23]:
                pick(g, ALL, 120)
            pick(g, EXEC, 220)
            assert g.mem(addr, 1) == b"\xff"
            close(g)
        print("disband: all, and a unit with nothing of its own, as before ok")


def march():
    """The automation's march (map menu, F3, Y on the pad) finds the one gap in a wall that only men can pass."""
    import tempfile
    from pathlib import Path
    from test_pad import Pad, VIRTUAL
    wall = next(t for t in range(0x45) if cost(MAN, t) < 4 and cost(OPEL, t) == 255)
    with tempfile.TemporaryDirectory() as folder:
        pad = Pad(Path(folder) / "pad.txt")
        for vehicle in (0, 1):
            with session(start="5", turbo=False, env={"AD_FEATURES": "vehicle", "AD_TEST_PAD": str(pad.path), **VIRTUAL}) as g:
                at, addr = place(g), first(g)[0]
                for a, u in own_units(g):
                    if a != addr:
                        h.write(g, a, b"\xff")
                for dx in range(-1, 5):
                    for dy in range(-6, 7):
                        ground(g, (at[0] + dx, at[1] + dy), wall if dx == 1 and dy != 3 else PLAIN)
                unit = bytearray(owner(at, fuel=60, vehicle=vehicle))
                goal = 64 * at[1] + at[0] + 3
                unit[16], unit[17] = 0x10 | goal >> 8, goal & 255
                h.write(g, addr, bytes(unit))
                h.write(g, 0xFF0000 | int.from_bytes(g.mem(0xFFCC12, 2), "big") + 0x18, b"\x01")
                pad("Y", after=8)
                now = g.mem(addr, 24)
                on = g.mem(TERRAIN + 64 * (now[0] & 63) + (now[1] & 63), 1)[0]
                assert (now[1], now[0]) != at and now[4] & 0x80, ("it did not march", now.hex())
                straight = now[0] == at[1]
                assert straight == (not vehicle) and not (vehicle and on == wall), (vehicle, at, now.hex())
                print("terrain: march", "with a vehicle, around the wall to" if vehicle else "on foot, straight through to", (now[1], now[0]), "ok")

def keep():
    with session(start="5", env={"AD_FEATURES": "vehicle,hangar"}) as g:
        at, addr = place(g), first(g)[0]
        ground(g, at, TOWN)
        h.write(g, addr, owner(at, vehicle=2, strength=6, fuel=7, ammo=(3, 0, 0, 0)))
        assert MOUNT in menu(g, at)
        pick(g, MOUNT, 220)
        was = g.mem(addr, 24)
        save(g)
        h.write(g, addr, record(at, TANK))
        load(g)
        assert g.mem(addr, 24) == was, "the game's save lost the rider"
        print("keep: the game's own save ok")
        ready(g, addr)
        assert TEXT_STORE in menu(g, at)
        pick(g, TEXT_STORE, 150)
        assert g.mem(addr, 1) == b"\xff"
        end_turn(g)
        at = place(g)
        ground(g, at, TOWN)
        assert DEPLOY in menu(g, at)
        pick(g, DEPLOY, 200)
        g.press("A", after=200)
        now = next(u for _, u in own_units(g) if (u[1], u[0]) == at)
        assert number(now) == MAN and now[23] == 2 and now[5:10] == bytes((7, 3, 0, 0, 0)), now.hex()
        print("keep: through the hangar ok")
    with session(start="campaign", env=ON) as g:
        slots = [a for a, _ in own_units(g)]
        at = place(g)
        h.write(g, slots[0], owner(at, fuel=5))
        for a in slots[1:]:
            h.write(g, a, record((0, 0), TANK, flags=0x10))
        ground(g, at, PLAIN)
        assert MOUNT in menu(g, at)
        pick(g, MOUNT, 220)
        change_map(g)
        now = [u for _, u in own_units(g) if u[23]]
        assert len(now) == 1 and number(now[0]) == MAN and now[0][23] == 1 and now[0][0] == 0xFE and now[0][10:14] == FULL, now
        print("keep: map change ok")


def fight():
    """Attacked while riding: the battle shows the vehicle; on foot, the men."""
    for rides in (True, False):
        with session(turbo=False, env=ON) as g:
            def setup(g):
                unit = g.mem(h.DEFENDER, 24)
                h.write(g, h.DEFENDER + 10, FULL)
                h.write(g, h.DEFENDER + 23, b"\x81" if rides else b"\x01")
                assert number(unit) == (OPEL if rides else MAN)
            h.begin(g, TANK, OPEL if rides else MAN, setup=setup)
            g.wait(60)
            shot(g, f"fight-{'riding' if rides else 'foot'}")
            line = next(l for l in g.log.read_text(encoding="utf-8", errors="replace").splitlines() if "HD battle: unit" in l)
            assert f"unit {OPEL if rides else MAN} (art)" in line, line
            end = g.frame() + 6000
            while h.in_battle(g):
                assert g.frame() < end
                g.wait(20)
            g.wait(200)
            now = g.mem(h.DEFENDER, 24)
            assert now[0] == 0xFF or (now[23] == (0x81 if rides else 1) and number(now) == (OPEL if rides else MAN)), now.hex()
            print("fight:", "riding - the truck" if rides else "on foot - the men", "in the picture, strength", now[4] & 15 if now[0] != 0xFF else 0, "left ok")


TESTS = {t.__name__: t for t in (buy, ride, limits, terrain, ship, disband, keep, fight)}

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*", choices=[*TESTS, []])
    for name in ap.parse_args().names or TESTS:
        TESTS[name]()
    print("OK")
