"""Anti-tank guns of infantry (recomp/game/ad_extra.c): one weapon more, drawn as the gun when it fires.

    python tools/test_guns.py [name ...]      needs the build of tools/build.ps1 (AD_TEST_BUILD=folder in build/)

AD_TEST_SHOTS=folder keeps pictures.
"""
import argparse
from types import SimpleNamespace

import hd_battle as h
from hd_session import session
from test_extras import ARMIES, MOVE, PLAIN, go, own_units, pick, rows
from test_hangar import DEPLOY, TANK, TEXT as TEXT_STORE, TOWN, change_map, close, end_turn, first, ground, load, menu, opened, place, record, save, shot
from test_vehicles import DISMOUNT, FULL, MAN, MERGE, MOUNT, OPEL, ROM, TYPES, ammo_of, fuel_of, number, ready, word

BUY, SUPPLY, ATTACK_ROW = 0x2FFE50, 0x00E38C, 1
GUNS = {n: 574 + n for n in (1, 2, 3, 4)}       # the German ones
MORTAR = 638                                    # load 2 needs the third slot
ON = {"AD_FEATURES": "gun"}


def price(kind):
    return word(TYPES + 34 * kind + 14)


def gunner(at, kind=MAN, gun=1, vehicle=0, ammo=None, slot=2, load=0, **data):
    rounds = bytearray(ammo_of(kind, load))
    rounds[slot] = ammo_of(GUNS[gun])[0] if ammo is None else ammo
    return record(at, kind, ammo=bytes(rounds), load=load, **data)[:23] + bytes([gun << 4 | vehicle])


def money(g, value=None):
    if value is not None:
        h.write(g, ARMIES, value.to_bytes(4, "big"))
    return int.from_bytes(g.mem(ARMIES, 4), "big")


def buy():
    with session(start="5", env=ON) as g:
        at, addr = place(g), first(g)[0]
        ground(g, at, TOWN)
        for kind, wanted in ((MAN, True), (TANK, False), (576, False), (OPEL, False)):
            h.write(g, addr, record(at, kind))
            assert (BUY in menu(g, at)) == wanted, kind
            close(g)
        h.write(g, addr, record(at, MAN, fuel=9, ammo=ammo_of(MAN)))
        money(g, 5000)
        menu(g, at)
        shot(g, "gun-row")
        pick(g, BUY, 200)
        data = g.mem(0xFFEC00, 4 + 4 * 8)
        types = [(int.from_bytes(data[4 + 4 * i:8 + 4 * i], "big") - TYPES) // 34 for i in range(int.from_bytes(data[:2], "big"))]
        assert types and set(types) <= set(GUNS.values()), types
        shot(g, "gun-list")
        g.press("A", after=260)
        now, gun = g.mem(addr, 24), types[0]
        assert number(now) == MAN and now[23] == (gun - 574) << 4 and not now[4] & 0x80 and now[5] == 9, now.hex()
        assert now[8] == ammo_of(gun)[0] and now[6:8] == ammo_of(MAN)[:2], now.hex()
        assert money(g) == 5000 - price(gun) * (ROM[TYPES + 34 * gun + 18] & 15)
        left = [r[1] for r in rows(g)]
        assert opened(g) and {MOVE, 0x00D3BC} <= set(left), [hex(r) for r in left]
        shot(g, "gun-bought")
        print("buy: guns", types, "- bought", gun, "for", 5000 - money(g), "- the unit can still act ok")
    with session(start="5", env={"AD_FEATURES": "vehicle"}) as g:
        at, addr = place(g), first(g)[0]
        ground(g, at, TOWN)
        h.write(g, addr, record(at, MAN))
        assert BUY not in menu(g, at)
        print("buy: switch off - no row ok")


def shown(g):
    return next(l for l in g.log.read_text(encoding="utf-8", errors="replace").splitlines() if "HD battle: unit" in l)


def finish(g):
    end = g.frame() + 6000
    while h.in_battle(g):
        assert g.frame() < end
        g.wait(20)
    g.wait(200)


def fight():
    """Who is drawn: the gun when it fires, else the men; the truck while riding. Only armour is always answered
    with the gun, everything else with the strongest weapon: 576 has shells against men, the British 579 has none."""
    gun, BRITON = 576, 642
    def give(addr, vehicle=0, riding=False, briton=False):
        def setup(g):
            unit = g.mem(addr, 24)
            h.write(g, addr + 10, FULL)
            if briton:
                h.write(g, addr + 6, ammo_of(BRITON)[:2] + ammo_of(579)[:1] + ammo_of(BRITON)[3:])
                h.write(g, addr + 23, b"\x10")
            elif not riding:
                h.write(g, addr, unit[:6] + gunner((0, 0), gun=2)[6:10] + unit[10:])
                h.write(g, addr + 23, bytes([0x20 | vehicle]))
            else:                               # mounted: gun 2 in bits 25-27
                h.write(g, addr + 10, bytes([0x80 | (2 << 25 | 40 << 18 | 6 << 14) >> s & 127 for s in (21, 14, 7, 0)]) )
                h.write(g, addr + 23, b"\x81")
        return setup
    cases = (("attacks with the gun", MAN, TANK, h.ATTACKER, 2, gun, 0, False), ("attacks with the rifle", MAN, TANK, h.ATTACKER, 0, MAN, 0, False),
             ("answers a tank", TANK, MAN, h.DEFENDER, None, gun, 1, False), ("answers infantry", MAN, MAN, h.DEFENDER, None, gun, 1, False),
             ("has no shell against infantry", MAN, BRITON, h.DEFENDER, None, BRITON, 1, False), ("answers a tank with it", TANK, BRITON, h.DEFENDER, None, 579, 1, False),
             ("is attacked while riding", TANK, OPEL, h.DEFENDER, None, OPEL, 1, True))
    for label, a, d, addr, slot, want, side, riding in cases:
        briton = BRITON in (a, d)
        with session(turbo=False, env=ON) as g:
            weapon = None if slot is None else SimpleNamespace(slot=slot, distance=1)
            h.begin(g, a, d, setup=give(addr, riding=riding, briton=briton), weapon=weapon)
            g.wait(60)
            shot(g, "fight-" + label.replace(" ", "-"))
            line = shown(g)
            names = [int(p.split()[0]) for p in line.split("unit ")[1:]]
            assert names[side] == want and names[1 - side] == (d if side == 0 else a) and "original" not in line, (label, line)
            g.wait(90)
            shot(g, "fight-" + label.replace(" ", "-") + "-2")
            finish(g)
            now, left = g.mem(addr, 24), ammo_of(579 if briton else gun)[0]
            if now[0] != 0xFF:
                foot = BRITON if briton else MAN
                assert number(now) == (OPEL if riding else foot), now.hex()
                if not riding:
                    assert now[23] == (0x10 if briton else 0x20) and now[8] == left - (want in (gun, 579)), (label, now.hex())
                    assert now[6] == ammo_of(foot)[0] - (want == foot), (label, now.hex())
            print("fight:", label, "- drawn as", want, "strength", now[4] & 15 if now[0] != 0xFF else 0, "experience", now[14], "ok")


def stands():
    """After moving, the gun stays silent and the rifle works."""
    with session(start="0", env=ON) as g:
        def setup(moved):
            h.write(g, h.ATTACKER, gunner((26 if moved else 27, 34), gun=2, strength=9, fuel=30))
            h.write(g, h.DEFENDER, record((28, 34), TANK, strength=5, fuel=30, army=g.mem(h.DEFENDER + 15, 1)[0]))
        import battle
        for a in battle.OTHERS:
            h.write(g, a, battle.GONE)
        for x in range(25, 31):
            ground(g, (x, 34), PLAIN)
        setup(True)
        menu(g, (26, 34))
        pick(g, MOVE, 150)
        go(g, 27, 34)
        g.press("A", after=260)
        got = [r[1] for r in rows(g)]
        assert 0x00D3BC in got, [hex(r) for r in got]
        pick(g, 0x00D3BC, 250)
        for _ in range(2):
            g.press("DOWN", hold=4, after=75)
        assert g.mem(0xFFCD39, 1)[0] == 2
        shot(g, "moved-weapons")
        g.press("A", after=300)
        assert int.from_bytes(g.mem(0xFFEC02, 2), "big") == 6, "the gun may fire after moving"
        assert g.mem(h.ATTACKER, 24)[8] == ammo_of(576)[0]
        print("stands: no shot after moving ok")


def keep():
    with session(start="5", env={"AD_FEATURES": "gun,vehicle,hangar,evolve"}) as g:
        at, addr = place(g), first(g)[0]
        ground(g, at, TOWN)
        h.write(g, addr, gunner(at, gun=4, vehicle=1, ammo=5, fuel=7))
        assert MOUNT in menu(g, at)
        shot(g, "gun-and-vehicle")
        pick(g, MOUNT, 220)
        ready(g, addr)
        assert number(g.mem(addr, 24)) == OPEL
        shot(g, "gun-riding")
        assert DISMOUNT in menu(g, at)
        pick(g, DISMOUNT, 220)
        now = g.mem(addr, 24)
        assert number(now) == MAN and now[23] == 0x41 and now[8] == 5 and now[5] == 7, now.hex()
        print("keep: on and off the vehicle ok")
        close(g)
        for kind, vehicle in ((MAN, 0), (MAN, 1)):
            h.write(g, addr, gunner(at, gun=3, vehicle=vehicle, strength=3, fuel=fuel_of(kind)))
            money(g, 9000)
            menu(g, at)
            pick(g, SUPPLY, 220)
            more = (g.mem(addr + 4, 1)[0] & 15) - 3
            each = price(kind) + price(577) + (price(OPEL) if vehicle else 0)
            assert more > 0 and 9000 - money(g) == more * each, (more, 9000 - money(g), each)
            print(f"keep: {more} losses replaced for {each} each ok")
            close(g)
        h.write(g, addr, gunner(at, gun=3, ammo=2, strength=5, fuel=fuel_of(MAN)))
        menu(g, at)
        pick(g, SUPPLY, 220)
        assert g.mem(addr + 6, 4) == gunner(at, gun=3)[6:10], "ammunition"
        print("keep: supply loads the gun ok")
        close(g)
        for new, slot in ((2, 1), (0, 2)):      # another load: the gun changes its slot
            unit = g.mem(addr, 24)
            if new:
                unit = gunner(at, MORTAR, gun=3, fuel=fuel_of(MORTAR), strength=5)
                h.write(g, addr, unit)
            else:
                ready(g, addr)
                h.write(g, addr + 4, bytes([g.mem(addr + 4, 1)[0] & 0x0F]))
            act = next(a for a in menu(g, at) if a == 0x00E110)
            pick(g, act, 300)
            for _ in range(6):
                if g.mem(0xFFCD3B, 1)[0] == new:
                    break
                g.press("DOWN" if new else "UP", hold=3, after=40)
            g.press("A", after=300)
            now = g.mem(addr, 24)
            want = gunner(at, MORTAR, gun=3, slot=slot, load=new)[6:10]
            assert now[16] >> 5 == new and now[6:10] == want and now[23] == 0x30, (new, now.hex(), want.hex())
            print("keep: load", new, "- gun in slot", slot, "ok")
            close(g)
        h.write(g, addr, gunner(at, gun=4, vehicle=2, ammo=6, strength=6, fuel=7))
        ready(g, addr)
        was = g.mem(addr, 24)
        close(g)
        save(g)
        h.write(g, addr, record(at, TANK))
        load(g)
        assert g.mem(addr, 24) == was, "the game's save lost the gun"
        print("keep: the game's own save ok")
        assert TEXT_STORE in menu(g, at)
        pick(g, TEXT_STORE, 150)
        end_turn(g)
        at = place(g)
        ground(g, at, TOWN)
        assert DEPLOY in menu(g, at)
        pick(g, DEPLOY, 200)
        g.press("A", after=200)
        now = next(u for _, u in own_units(g) if (u[1], u[0]) == at)
        assert number(now) == MAN and now[23] == 0x42 and now[5:10] == was[5:10], now.hex()
        print("keep: through the hangar ok")
    with session(start="5", env=ON) as g:       # evolution and merger
        at, addr = place(g), first(g)[0]
        ground(g, at, TOWN)
        money(g, 9000)
        h.write(g, addr, gunner(at, 633, gun=2, ammo=1, experience=250))
        assert 0x00EEB8 in menu(g, at)
        pick(g, 0x00EEB8, 150)
        pick(g, 0x00EF2A, 260)
        now = g.mem(addr, 24)
        assert number(now) != 633 and now[14] == 0 and now[23] == 0x20 and now[8] == ammo_of(576)[0], now.hex()
        print("keep: evolved to", number(now), "ok")
        close(g)
        other = next(a for a, u in own_units(g) if a != addr)
        beside = (at[0] + 1, at[1])
        ground(g, beside, PLAIN)
        for key, stays in (("RIGHT", other), ("LEFT", addr)):     # the men go to the acting unit / to its partner
            h.write(g, addr, gunner(at, gun=2, strength=4, fuel=9))
            h.write(g, other, record(beside, MAN, strength=3, fuel=9, ammo=ammo_of(MAN)))
            assert MERGE in menu(g, beside)
            pick(g, MERGE, 250)
            g.press("A", after=300)
            for _ in range(5):
                g.press(key, hold=4, after=60)
            shot(g, "merge-" + key)
            g.press("A", after=300)
            now, gone = g.mem(stays, 24), g.mem(addr if stays == other else other, 24)
            assert gone[0] == 0xFF and now[4] & 15 == 7 and now[23] == 0x20 and 0 < now[8] <= ammo_of(576)[0], (now.hex(), gone.hex())
            print("keep: merged,", "the gun goes along" if stays == other else "the gun stays", "- rounds", now[8], "ok")
            close(g)
    with session(start="campaign", env=ON) as g:
        slots = [a for a, _ in own_units(g)]
        at = place(g)
        h.write(g, slots[0], gunner(at, gun=1, ammo=1, fuel=5))
        for a in slots[1:]:
            h.write(g, a, record((0, 0), TANK, flags=0x10))
        change_map(g)
        now = [u for _, u in own_units(g) if u[23]]
        assert len(now) == 1 and now[0][23] == 0x10 and now[0][8] == ammo_of(575)[0], [u.hex() for u in now]
        print("keep: map change ok")


TESTS = {t.__name__: t for t in (buy, fight, stands, keep)}

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*", choices=[*TESTS, []])
    for name in ap.parse_args().names or TESTS:
        TESTS[name]()
    print("OK")
