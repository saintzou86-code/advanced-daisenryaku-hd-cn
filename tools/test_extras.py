"""The port's own rules (recomp/game/ad_extra.c): airfield ring and quick march.

    python tools/test_extras.py [name ...]      needs the build of tools/build.ps1 (AD_TEST_BUILD=folder in build/)
"""
import time

import battle
import hd_battle as h
import hd_session
from drive import BITS
from hd_session import session

UNITS, TERRAIN, ARMIES = 0xFFB000, 0xFFA000, 0xFFC800
SUPPLY, MOVE, MARCH = 0x00E38C, 0x00AADA, 0x0EF29C
EVEN = ((0, -1), (1, 0), (0, 1), (-1, 1), (-1, 0), (-1, -1))
ODD = ((1, -1), (1, 0), (1, 1), (0, 1), (-1, 0), (0, -1))
AIRFIELD, PLAIN = 0x12, 0x01


def rows(g):
    data, out = g.mem(0xFFE420, 14 * 24), []
    for k in range(24):
        r = data[14 * k:14 * k + 14]
        if r[:2] == b"\xff\xff":
            break
        out.append((int.from_bytes(r[2:6], "big") & 0xFFFFFF, int.from_bytes(r[10:14], "big") & 0xFFFFFF))
    return out


def pick(g, action, after=90):
    want = next(i for i, r in enumerate(rows(g)) if r[1] == action)
    for _ in range(40):
        now = g.mem(0xFFCD3B, 1)[0] + g.mem(0xFFCD39, 1)[0]
        if now == want:
            g.press("A", after=after)
            return
        g.press("DOWN" if now < want else "UP", hold=2, after=20)
    raise RuntimeError("row not reached")


def go(g, x, y):
    for _ in range(6):
        g.goto_hex(x, y)
        g.wait(40)
        if g.cursor() == (x, y):
            return
    raise RuntimeError(f"cursor {g.cursor()}, not {(x, y)}")


def own_units(g):
    rec = g.mem(ARMIES, 32)
    base = int.from_bytes(rec[4:8], "big") & 0xFFFF
    return [(0xFF0000 | base + 24 * i, g.mem(0xFF0000 | base + 24 * i, 24)) for i in range(rec[8])]


def ring():
    plane = next(u for u in battle.catalog() if "Bf109E" in u.label)
    for label, features, owner, repaired, supplied in (
            ("switch off", "", 0, False, False), ("own", "ring", 0, False, True), ("allied", "ring", 2, False, True),
            ("enemy", "ring", 6, False, False), ("on the own airfield", "ring", 0, True, True)):
        for n in range(6 if label == "own" else 1):
            with session(start="3", env={"AD_FEATURES": features}) as g:
                addr, old = next(u for u in own_units(g) if u[1][0] < 0xFE)
                y, x = old[0], old[1]
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        h.write(g, TERRAIN + 64 * (y + dy) + x + dx, bytes([PLAIN]))
                dx, dy = (0, 0) if repaired else (ODD if y & 1 else EVEN)[n]
                h.write(g, TERRAIN + 64 * (y + dy) + x + dx, bytes([AIRFIELD + owner]))
                strength = 6
                h.write(g, addr + 2, plane.record[:2] + bytes([old[4] & 0x70 | strength, 5]) + bytes(4))
                go(g, x, y)
                g.press("A", after=100)
                pick(g, SUPPLY, 200)
                now = g.mem(addr, 24)
                got = now[5] > 5 and any(now[6:10])
                assert got == supplied, (label, n, now.hex())
                assert (now[4] & 15 > strength) == repaired, (label, "strength", now[4] & 15)
        print("ring:", label, "- supplied" if supplied else "- nothing", "ok")


def empty():
    """The turn ends with no fuel left: beside a friendly airfield an aircraft stays, elsewhere it crashes."""
    from test_hangar import END_TURN
    plane = next(u for u in battle.catalog() if "Bf109E" in u.label)
    for label, features, owner, stays in (("switch off", "", 0, False), ("own", "ring", 0, True), ("allied", "ring", 2, True),
                                          ("enemy", "ring", 6, False), ("none", "ring", None, False)):
        for n in range(6 if label == "own" else 1):
            with session(start="3", env={"AD_FEATURES": features}) as g:
                addr, old = next(u for u in own_units(g) if u[1][0] < 0xFE)
                y, x = old[0] & 63, old[1]
                for dy in range(-2, 3):
                    for dx in range(-2, 3):
                        h.write(g, TERRAIN + 64 * (y + dy) + x + dx, bytes([PLAIN]))
                dx, dy = (ODD if y & 1 else EVEN)[n]
                if owner is not None:
                    h.write(g, TERRAIN + 64 * (y + dy) + x + dx, bytes([AIRFIELD + owner]))
                h.write(g, addr + 2, plane.record[:2] + bytes([old[4] & 0x70 | 6, 0]))
                g.press("START", after=90)
                pick(g, END_TURN, 60)
                end = g.frame() + 6000
                while g.mem(0xFFCC17, 1) == b"\0":                  # the next army's turn
                    assert g.frame() < end, "the turn never ended"
                    g.press("A", after=10)
                now = g.mem(addr, 24)
                assert (now[0] < 0xFE) == stays, (label, n, now.hex())
        print("no fuel at the end of the turn:", label, "- stays" if stays else "- crashes", "ok")


def march():
    for choice in ("march", "cancel"):
        with session(start="0") as g:
            for addr, unit in own_units(g):
                if unit[0] >= 0xFE or unit[4] & 0x90:
                    continue
                go(g, unit[1], unit[0])
                g.press("A", after=100)
                pick(g, MOVE, 150)
                reach = g.mem(0xFF7000, 4096)
                x0, y0, x1, y1 = g.mem(0xFFCC20, 4)
                far = [(x, y) for y in range(y0, y1) for x in range(x0, x1)
                       if not reach[64 * y + x] & 0x40 and 4 <= abs(x - unit[1]) + abs(y - unit[0]) <= 9]
                for x, y in far[::5]:
                    go(g, x, y)
                    g.press("A", after=90)
                    if g.mem(0xFFD148, 1)[0]:
                        break
                else:
                    raise RuntimeError("no goal was offered")
                break
            assert [r[0] for r in rows(g)] == [MARCH, 0x0EF250], rows(g)
            if choice == "march":
                pick(g, MARCH, 260)
                now = g.mem(addr, 24)
                assert now[16] & 0x10 and (now[16] << 8 | now[17]) & 0xFFF == 64 * y + x, now.hex()
                assert g.mem(0xFFCD48, 1)[0] == 0 and now[:2] == unit[:2] and not now[4] & 0x80
            else:
                g.press("B", after=60)
                assert g.mem(addr, 24) == unit and g.mem(0xFFCD48, 1)[0] == 1
                assert g.mem(0xFF7000, 4096) == reach, "the range changed"
            before = g.cursor()
            g.press("LEFT", after=40)
            assert g.cursor() != before, "the map does not go on"
            print("quick march:", choice, "ok")


def shop():
    """Every developed transport and towed anti-tank gun of the nation is on sale; without the switch one of each."""
    from test_hangar import BUILD, TOWN, menu, place
    rom, seen = (hd_session.ROM).read_bytes(), {}
    for features in ("shop", ""):
        with session(start="5", env={"AD_FEATURES": features}) as g:
            at = place(g)
            h.write(g, TERRAIN + 64 * at[1] + at[0], bytes([TOWN]))
            assert BUILD in menu(g, at)
            pick(g, BUILD, 200)
            data = g.mem(0xFFEC00, 4 + 4 * 128)
            types = [int.from_bytes(data[4 + 4 * i:8 + 4 * i], "big") for i in range(int.from_bytes(data[:2], "big"))]
            seen[features] = types
            wanted = {rom[t + 22] for t in types} & {26, 29}
            assert wanted, "the scenario sells neither"
            numbers = [(t - 0x2B1F2) // 34 for t in types]
            print("shop:", "on" if features else "off", [n for n in numbers if rom[0x2B1F2 + 34 * n + 22] in (26, 29)])
            if not features:
                continue
            assert len(set(types)) == len(types)
            want = max(i for i, t in enumerate(types) if rom[t + 22] == 26)
            h.write(g, ARMIES, (9000).to_bytes(4, "big"))
            cols = int.from_bytes(g.mem(0xFFCD32, 2), "big")
            for _ in range(80):
                col, row, _, scroll = g.mem(0xFFCD38, 4)
                if (row + scroll, col) == divmod(want, cols):
                    break
                g.press(("DOWN" if row + scroll < want // cols else "UP") if row + scroll != want // cols else
                        "RIGHT" if col < want % cols else "LEFT", hold=2, after=20)
            g.press("A", after=200)
            now = next(u for _, u in own_units(g) if (u[1], u[0]) == at)
            price = int.from_bytes(rom[types[want] + 14:types[want] + 16], "big") * (rom[types[want] + 18] & 15)
            assert int.from_bytes(now[2:4], "big") == numbers[want], now.hex()
            assert int.from_bytes(g.mem(ARMIES, 4), "big") == 9000 - price
    rest = lambda types: [t for t in types if rom[t + 22] not in (26, 29)]
    assert rest(seen["shop"]) == rest(seen[""]) and set(seen[""]) < set(seen["shop"])
    print("shop: bought one ok")


def supply():
    from test_hangar import end_turn, place, record
    for features in ("supply", ""):
        with session(start="0", env={"AD_FEATURES": features}) as g:
            addr, _ = next(u for u in own_units(g) if u[1][0] < 0xFE and not u[1][4] & 0xB0)
            at, far = place(g), place(g, near=False)
            other = next(a for a, u in own_units(g) if a != addr)
            h.write(g, TERRAIN + 64 * at[1] + at[0], bytes([0x09]))         # own town
            h.write(g, TERRAIN + 64 * far[1] + far[0], bytes([PLAIN]))
            h.write(g, addr, record(at, 296, strength=9, fuel=11))
            h.write(g, other, record(far, 296, strength=9, fuel=11))
            end_turn(g)
            now, away = g.mem(addr, 24), g.mem(other, 24)
            if now[0] == 0xFF or away[0] == 0xFF:
                raise RuntimeError("a unit was lost in the enemy's turn, nothing to check")
            assert (now[5] > 11 and now[4] & 0x40 != 0) == bool(features), (features, now.hex())
            assert away[5] <= 11 and not away[4] & 0x40, "supplied in the open"
            assert not now[4] & 0x80, "the unit has lost its action"
            text = g.log.read_text(encoding="utf-8", errors="replace")
            assert ("自动补给" in text) == bool(features)
            before = g.cursor()
            g.press("LEFT", after=40)
            assert g.cursor() != before
        print("supply at the start of the turn:", "on" if features else "off", "ok")


def cursor():
    """The game runs at normal speed while a held direction moves a cursor."""
    def pace(g, button=None):
        g.call("set_input", keys="%x" % (1 << BITS[button]) if button else "0")
        g.wait(4)
        f, t = g.frame(), time.time()
        time.sleep(1)
        speed = (g.frame() - f) / (time.time() - t) / 60
        g.call("set_input", keys="0")
        return speed

    for speed in (1, 2, 8, 1000000):
        with session(start="0", turbo=False, env={"AD_TEST_SPEED": str(speed)}) as g:
            x0, y0, _, _ = g.mem(0xFFCC20, 4)
            go(g, x0 + 1, y0 + 4)
            rate = [pace(g, "RIGHT")]
            idle = pace(g)
            unit = next(u for _, u in own_units(g) if u[0] < 0xFE and not u[4] & 0x90)
            go(g, unit[1], unit[0])
            g.press("A", after=100 * min(speed, 8))
            assert len(rows(g)) > 4, rows(g)
            rate.append(pace(g, "DOWN"))
            g.press("B", after=60 * min(speed, 8))
            g.press("C", after=60 * min(speed, 8))
            rate.append(pace(g, "RIGHT"))
            print(f"cursor at {speed}x: map {rate[0]:.1f}x, menu {rate[1]:.1f}x, overview {rate[2]:.1f}x, otherwise {idle:.1f}x")
            assert idle > min(speed, 4) * .7, idle
            assert max(rate) < 1.15, rate


def evolve():
    """Experience after evolution: 200 for infantry, 150 for the rest, 0 with the switch off. A refit keeps it."""
    from test_hangar import TOWN, close, first, ground, menu, place, record
    rom = hd_session.ROM.read_bytes()
    word = lambda a: int.from_bytes(rom[a:a + 2], "big")
    EVOLVE, YES, REFIT = 0x00EEB8, 0x00EF2A, 0x00F092
    for features, want in (("evolve", {True: 200, False: 150}), ("", {True: 0, False: 0})):
        with session(start="5", env={"AD_FEATURES": features}) as g:
            at, addr = place(g), first(g)[0]
            ground(g, at, TOWN)
            sale = g.mem(0xFF9E00, 8 * 64)
            line = [[int.from_bytes(sale[8 * c + 2 * i:8 * c + 2 * i + 2], "big") for i in range(4)] for c in range(64)]

            def target(k):                      # as $00EF3C
                own, types = rom[0x280EC + 12 * k:0x280EC + 12 * k + 2], line[rom[0x2B1F2 + 34 * k + 22]]
                if own[1] & 0x80 or types[0] >= 690:
                    return None
                step = max(0, own[1] - rom[0x280EC + 12 * types[0]])
                return types[step] if step < 4 and types[step] < 690 and types[step] != k else None
            can = [k for k in range(690) if rom[0x2B1F2 + 34 * k + 24] & 3 < 2 and target(k)]
            for infantry in (True, False):
                k = next(k for k in can if (rom[0x2B1F2 + 34 * k + 22] == 36) == infantry)
                h.write(g, ARMIES, (9000).to_bytes(4, "big"))
                h.write(g, addr, record(at, k, experience=249))
                assert EVOLVE in menu(g, at)
                pick(g, EVOLVE, 200)
                g.press("B", after=100)
                close(g)
                assert int.from_bytes(g.mem(addr + 2, 2), "big") == k, "evolved below 250"
                h.write(g, addr, record(at, k, experience=250))
                menu(g, at)
                pick(g, EVOLVE, 150)
                pick(g, YES, 260)
                now = g.mem(addr, 24)
                assert int.from_bytes(now[2:4], "big") == target(k) and now[14] == want[infantry], (k, target(k), now.hex())
                assert now[4] & 0x80
                close(g)
                print("evolution:", "on" if features else "off", "infantry" if infantry else "other", k, "->", target(k), "experience", now[14], "ok")
            developed = g.mem(0xFFCA00, 173)
            state = lambda k: developed[k // 4] >> 2 * (k & 3) & 3
            for k in range(690):
                a = 0x2A144 + 10 * rom[0x280EC + 12 * k + 7]
                if rom[0x2B1F2 + 34 * k + 24] & 3 < 2 and any(t < 690 and t != k and state(t) in (1, 3) for t in (word(a + 2 * i) for i in range(5))):
                    h.write(g, addr, record(at, k, experience=99))
                    if REFIT not in menu(g, at):
                        close(g)
                        continue
                    pick(g, REFIT, 260)
                    g.press("DOWN", after=30)
                    g.press("A", after=300)
                    now = g.mem(addr, 24)
                    if int.from_bytes(now[2:4], "big") != k:
                        assert now[14] == 99, now.hex()
                        print("refit:", k, "->", int.from_bytes(now[2:4], "big"), "keeps its experience ok")
                        break
                    g.press("B", after=200)
                    close(g)
            else:
                raise RuntimeError("no refit was possible")


def mobile():
    """After moving: tank destroyers have the row; they and self-propelled guns initiative 1. Distant weapons stay refused."""
    from test_hangar import TANK, close, ground, menu, record
    rom = hd_session.ROM.read_bytes()
    word = lambda a: int.from_bytes(rom[a:a + 2], "big")
    ATTACK = 0x00D3BC
    values = lambda k: rom[0x30D96 + 14 * word(0x2B1F2 + 34 * k + 26) + 9]
    load = lambda k: bytes(rom[0x30D96 + 14 * word(0x2B1F2 + 34 * k + 26 + 2 * i) + 10] for i in range(4))
    for features, kind, moves in (("mobile", 459, True), ("mobile", 459, False), ("", 459, True), ("mobile", 520, True), ("", 520, True), ("mobile", 594, True), ("mobile", TANK, True)):
        far, initiative = values(kind) >> 4, values(kind) & 15
        with session(start="0", turbo=False, env={"AD_FEATURES": features}) as g:
            for a in battle.OTHERS:
                h.write(g, a, battle.GONE)
            for x in range(24, 35):
                ground(g, (x, 34), PLAIN)
            at, goal = (26, 34), (27, 34)
            h.write(g, h.ATTACKER, record(at if moves else goal, kind, strength=9, fuel=30, ammo=load(kind)))
            h.write(g, h.DEFENDER, record((27 + min(far, 3), 34), TANK, strength=9, fuel=30, ammo=load(TANK), army=g.mem(h.DEFENDER + 15, 1)[0]))
            got = menu(g, at if moves else goal)
            if moves:
                pick(g, MOVE, 200)
                go(g, *goal)
                g.press("A", after=300)
                got = [r[1] for r in rows(g)]
            may = kind == TANK or not moves or (features and kind == 459)
            if not may and ATTACK not in got:
                print("mobile:", features or "off", kind, "- no attack after moving ok")
                continue
            assert ATTACK in got, [hex(r) for r in got]
            pick(g, ATTACK, 260)
            g.press("A", after=260)
            if not may:
                assert int.from_bytes(g.mem(0xFFEC02, 2), "big") == 6, "a distant weapon after moving"
                print("mobile:", features or "off", kind, "- weapon refused after moving ok")
                continue
            assert int.from_bytes(g.mem(0xFFEC02, 2), "big") == 12, "no list of targets"
            g.press("A", after=2)
            end = g.frame() + 900
            while not h.in_battle(g) and g.frame() < end and not g.mem(h.ATTACKER + 4, 1)[0] & 0x80:
                g.wait(2)
            shows = g.mem(0xFFD067, 1)[0]
            want = 1 if moves and kind != TANK else initiative
            if far < 2:
                assert shows == want, (kind, shows, want)
            print("mobile:", features or "off", kind, "moved" if moves else "stood", "- fires,", f"initiative {shows} of {initiative}", "ok")

    # both kinds of weapon in one unit: only the near one after moving, self-propelled guns with initiative 1
    for features in ("mobile", ""):
        for kind, near in ((520, 1), (508, 1), (638, 0)):
            for slot in (near, 2 if kind == 638 else 0):
                option = 2 if kind == 638 else 0
                r = lambda i: rom[0x30D96 + 14 * word(0x2B1F2 + 34 * kind + 26 + 2 * i):][:14]
                with session(start="0", turbo=False, env={"AD_FEATURES": features}) as g:
                    for a in battle.OTHERS:
                        h.write(g, a, battle.GONE)
                    for x in range(24, 35):
                        ground(g, (x, 34), PLAIN)
                    h.write(g, h.ATTACKER, record((26, 34), kind, strength=9, fuel=30, ammo=bytes(r(i)[10 + option] for i in range(4)), load=option))
                    h.write(g, h.DEFENDER, record((28, 34), TANK, strength=9, fuel=30, ammo=load(TANK), army=g.mem(h.DEFENDER + 15, 1)[0]))
                    menu(g, (26, 34))
                    pick(g, MOVE, 200)
                    go(g, 27, 34)
                    g.press("A", after=300)
                    assert ATTACK in [r_[1] for r_ in rows(g)], "an enemy is beside it"
                    pick(g, ATTACK, 260)
                    for _ in range(slot):
                        g.press("DOWN", hold=4, after=75)
                    assert g.mem(0xFFCD39, 1)[0] == slot
                    g.press("A", after=260)
                    listed = int.from_bytes(g.mem(0xFFEC02, 2), "big") == 12
                    assert r(slot)[10 + option] and listed == (slot == near), (kind, slot, listed)
                    if not listed:
                        print("mobile:", features or "off", kind, f"moved, range {r(slot)[9] >> 4} - refused ok")
                        continue
                    g.press("A", after=2)
                    end = g.frame() + 900
                    while not h.in_battle(g) and g.frame() < end:
                        g.wait(2)
                    shows, own = g.mem(0xFFD067, 1)[0], r(slot)[9] & 15
                    assert h.in_battle(g) and shows == (1 if features and kind != 638 else own), (kind, shows, own)
                    print("mobile:", features or "off", kind, f"moved, range 1 - fires, initiative {shows} of {own} ok")


def settings():
    """ad-port.ini with every setting there is: a switch with a long name works from it, a change keeps all lines."""
    from test_hangar import ground, menu, opened, record
    from test_languages import SETTINGS
    import re
    import tempfile
    from pathlib import Path
    game = Path(hd_session.ROOT / "recomp" / "game")
    keys = set(re.findall(r'"((?:key|pad)_[a-z]+)"', (game / "ad_menu.c").read_text(encoding="utf-8")))
    keys |= set(re.findall(r'ad_port_store\("([a-z_]+)"', "".join(p.read_text(encoding="utf-8") for p in game.glob("*.c"))))
    keys |= set(re.findall(r'\] = "([a-z_]{7,})"', (game / "ad_extra.c").read_text(encoding="utf-8")))
    keys -= {"destroyers_fire_after_moving", "language", "pad_layout"}
    more = {f"spare_{chr(97 + i)}" for i in range(max(0, 38 - len(keys)))}
    lines = [f"{k} = x" for k in sorted(keys | more)] + ["pad_layout = 3", "language = en", "destroyers_fire_after_moving = on"]
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "ad-port.ini"
        file.write_text("\n".join(lines) + "\n")
        with session(start="0", turbo=False, env={"AD_LANG": ""}, files=[file]) as g:
            for a in battle.OTHERS:
                h.write(g, a, battle.GONE)
            for x in range(24, 35):
                ground(g, (x, 34), PLAIN)
            h.write(g, h.ATTACKER, record((26, 34), 459, strength=9, fuel=30, ammo=bytes((9, 9, 9, 9))))
            h.write(g, h.DEFENDER, record((28, 34), 296, strength=9, fuel=30, army=g.mem(h.DEFENDER + 15, 1)[0]))
            menu(g, (26, 34))
            pick(g, MOVE, 200)
            go(g, 27, 34)
            g.press("A", after=300)
            assert 0x00D3BC in [r[1] for r in rows(g)], "the switch in the file is off"
            for _ in range(8):                  # out of the menu, the choice of the hex and the unit's menu
                if opened(g) or g.mem(0xFFCD48, 1) != b"\0":
                    g.press("B", after=90)
            for _ in range(3):
                g.press("C", after=90)
            pick(g, SETTINGS, 260)
            g.press("UP", hold=4, after=60)
            g.press("A", after=90)
            kept = [line for line in (g.folder / "ad-port.ini").read_text().splitlines() if "=" in line]
        assert len(kept) == len(lines) and "language = de" in kept, (len(kept), len(lines))
        assert set(lines) - set(kept) <= {"language = en", "pad_layout = 3"}, set(lines) - set(kept)
    print(f"settings: {len(lines)} lines read and kept ok")


if __name__ == "__main__":
    import sys
    for name in sys.argv[1:] or ("cursor", "march", "ring", "empty", "supply", "shop", "evolve", "mobile", "settings"):
        globals()[name]()
    print("OK")
