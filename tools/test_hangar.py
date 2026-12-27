"""The hangar (recomp/game/ad_extra.c): units leave the map into a store and come back later.

    python tools/test_hangar.py [name ...]      needs the build of tools/build.ps1 (AD_TEST_BUILD=folder in build/)
    python tools/test_hangar.py same --reference FOLDER     RAM with the switch off against a build without the hangar

AD_TEST_SHOTS=folder keeps pictures of the menu and the list.
"""
import argparse
import os
import shutil
import tempfile
from pathlib import Path

from PIL import Image

import battle
import compare_runs
import hd_battle as h
from hd_session import HdGame, session
from test_extras import ARMIES, AIRFIELD, MARCH, MOVE, PLAIN, TERRAIN, go, own_units, pick, rows

STORE, SIZE, MORE, ROOM = 0xFFCC3A, 0xC6, 0xFF5000, 250      # MORE: units 25 on, at the map loop only
TEXT, DEPLOY, BUILD, END_TURN = 0x2FFE00, 0x010502, 0x00F948, 0x0088BE
RECORD, SAVE, LOAD, GIVE_UP, EXEC, CAMPAIGN, STANDARD = 0x0117AA, 0x011AAE, 0x0118F2, 0x011860, 0x01189E, 0x006088, 0x0060EA
TOWN, PORT = 0x09, 0x24
WAIT = 0x00C6AC
ON = {"AD_FEATURES": "hangar"}
TANK, SHIP = 296, 671
PLANE = next(u.number for u in battle.catalog() if "Bf109E" in u.label)
FULL = bytes((0xFF,)) * 4


def distance(a, b):
    ax, bx = 2 * a[0] + (a[1] & 1), 2 * b[0] + (b[1] & 1)
    dx, dy = abs(ax - bx), abs(a[1] - b[1])
    return dy if dx <= dy else (dx + dy) >> 1


def record(at, number, strength=7, fuel=11, ammo=(3, 2, 1, 4), experience=0x55, load=0, flags=0, cargo=FULL, army=0):
    return (bytes((at[1], at[0])) + number.to_bytes(2, "big") + bytes((strength | flags, fuel, *ammo)) + cargo
            + bytes((experience, army, load << 5)) + bytes(7))


def identity(unit):
    """Everything of a unit record but its place, "has acted" and the march."""
    return unit[2:4], unit[4] & 15, unit[5:10], unit[10:16], unit[16] >> 5 & 3


def place(g, near=True):
    """An empty hex of the map, near the capital (2-5 hexes) or out of its reach."""
    army = g.mem(ARMIES, 32)
    x0, y0, x1, y1 = g.mem(0xFFCC20, 4)
    data = b"".join(g.mem(0xFFB000 + o, 0x600) for o in range(0, 0x1800, 0x600))
    taken = {(data[i + 1], data[i]) for i in range(0, 0x1800, 24)}
    return next((x, y) for y in range(y0 + 2, y1 - 2) for x in range(x0 + 2, x1 - 2) if (x, y) not in taken
                and (2 <= distance((x, y), (army[13], army[12])) <= 5 if near else distance((x, y), (army[13], army[12])) in (6, 7, 8)))


def ground(g, at, terrain):
    h.write(g, TERRAIN + 64 * at[1] + at[0], bytes([terrain]))


def opened(g):
    return g.mem(0xFFD148, 1)[0]


def menu(g, at):
    """Actions of the menu A opens on a hex; [] when none opens."""
    go(g, *at)
    g.press("A", after=110)
    return [r[1] for r in rows(g)] if opened(g) else []


def close(g):
    for _ in range(4):                          # B on the bare map would jump to another unit
        if not opened(g):
            break
        g.press("B", after=70)
    g.wait(20)


def store(g):
    return g.mem(STORE, SIZE)


def first(g):
    return next(u for u in own_units(g) if u[1][0] < 0xFE and not u[1][4] & 0xB0)


def fill(g, keep=0):
    """Every free slot but `keep` gets a unit that counts and is not on the map (carried)."""
    free = [a for a, u in own_units(g) if u[0] == 0xFF]
    for a in free[keep:]:
        h.write(g, a, record((0, 0), TANK, flags=0x10))
    return free[:keep]


def end_turn(g):
    day = g.mem(0xFFCC14, 3)
    g.press("START", after=90)
    pick(g, END_TURN, 60)
    end = g.frame() + 60000
    while g.mem(0xFFCC14, 3) == day or g.mem(0xFFCC17, 1) != b"\0" or not map_runs(g):
        assert g.frame() < end, "the next turn never came"
        g.press("A", after=20)


def map_runs(g):
    """The map loop answers the d-pad, nothing is open."""
    if opened(g) or not int.from_bytes(g.mem(0xFFCDA6, 4), "big"):
        return False
    was = g.cursor()
    g.press("RIGHT", after=20)
    if g.cursor() == was:
        g.press("LEFT", after=20)
    return g.cursor() != was


def shot(g, name):
    if os.environ.get("AD_TEST_SHOTS"):
        Path(os.environ["AD_TEST_SHOTS"]).mkdir(parents=True, exist_ok=True)
        g.shot(Path(os.environ["AD_TEST_SHOTS"]) / f"{name}.png")


def put_in_store(g, at, number=TANK, terrain=TOWN, **data):
    addr, _ = first(g)
    ground(g, at, terrain)
    h.write(g, addr, record(at, number, **data))
    was = g.mem(addr, 24)
    assert TEXT in menu(g, at), "no row"
    pick(g, TEXT, 120)
    return addr, was


def refused(g, at):
    """Choose Deploy where nothing can be sent out: the message shown; nothing else may happen."""
    kept, said = store(g), g.log.read_text(encoding="utf-8", errors="replace").count("\n")
    got = menu(g, at)
    assert got and got[0] == DEPLOY, [hex(r) for r in got]
    pick(g, DEPLOY, 60)
    assert store(g) == kept and map_runs(g)
    return "\n".join(g.log.read_text(encoding="utf-8", errors="replace").splitlines()[said:])


def menu_row():
    """The row appears only where and when it may."""
    with session(start="0", env=ON) as g:
        addr, _ = first(g)
        near, far = place(g), place(g, near=False)
        cases = (("tank, own town", near, TANK, TOWN, {}, True), ("tank, plain", near, TANK, PLAIN, {}, False),
                 ("tank, own airfield", near, TANK, AIRFIELD, {}, False), ("plane, own airfield", near, PLANE, AIRFIELD, {}, True),
                 ("plane, own town", near, PLANE, TOWN, {}, False), ("ship, own port", near, SHIP, PORT, {}, True),
                 ("ship, own town", near, SHIP, TOWN, {}, False), ("tank, enemy town", near, TANK, TOWN + 6, {}, False),
                 ("tank, own town out of the capital's reach", far, TANK, TOWN, {}, False),
                 ("has acted", near, TANK, TOWN, {"flags": 0x80}, False),
                 ("carries a unit", near, TANK, TOWN, {"flags": 0x20, "cargo": b"\x3f\xff\xff\xff"}, False))
        for label, at, number, terrain, data, wanted in cases:
            old = g.mem(TERRAIN + 64 * at[1] + at[0], 1)
            ground(g, at, terrain)
            h.write(g, addr, record(at, number, **data))
            got = menu(g, at)
            assert (TEXT in got) == wanted, (label, [hex(r) for r in got])
            assert not wanted or got[-1] == TEXT
            if label == "tank, own town":
                while opened(g) and g.mem(0xFFCD3B, 1)[0] + g.mem(0xFFCD39, 1)[0] < len(got) - 1:
                    g.press("DOWN", hold=2, after=20)
                shot(g, "row")
            close(g)
            h.write(g, TERRAIN + 64 * at[1] + at[0], old)
            print("row:", label, "- yes" if wanted else "- no", "ok")
        assert not any(store(g)), "opening menus wrote into the store"
    with session(start="0", env=ON) as g:
        h.write(g, first(g)[0], b"\xff" + bytes(23))
        at = place(g)
        ground(g, at, TOWN)
        assert "没有部队" in refused(g, at)
        shot(g, "empty")
        print("row: deploy with an empty store - says so ok")
    with session(start="0", env={"AD_FEATURES": ""}) as g:
        at = place(g)
        ground(g, at, TOWN)
        h.write(g, first(g)[0], record(at, TANK))
        got = menu(g, at)
        assert got and TEXT not in got
        print("row: switch off - no ok")


def cycle():
    """Limit reached, store, build again, nothing the same day, the same unit the next day."""
    for number, terrain, load in ((TANK, TOWN, 0), (PLANE, AIRFIELD, 2), (SHIP, PORT, 0)):
        with session(start="0", env=ON) as g:
            at = place(g)
            fill(g)
            assert all(u[0] != 0xFF for _, u in own_units(g))
            addr, was = put_in_store(g, at, number, terrain, load=load)
            assert g.mem(addr, 24) == b"\xff" + bytes(23) and any(store(g))
            assert not g.mem(0xFFCD48, 1)[0]
            got = menu(g, at)
            assert BUILD in got and DEPLOY in got, ("the same day", [hex(r) for r in got])
            shot(g, f"menu-{number}")
            close(g)
            assert "明天" in refused(g, at)
            shot(g, f"tomorrow-{number}")
            end_turn(g)
            at = place(g)                       # an enemy may stand on the old one
            ground(g, at, terrain)
            # no free slot, nothing to send out
            h.write(g, addr, record((0, 0), TANK, flags=0x10))
            assert "名额" in refused(g, at)
            h.write(g, addr, b"\xff" + bytes(23))
            other = {TOWN: AIRFIELD, AIRFIELD: TOWN, PORT: TOWN}[terrain]
            ground(g, at, other)
            assert "这里" in refused(g, at), "sent out from a hex of another kind"
            ground(g, at, terrain)
            money = g.mem(ARMIES, 4)
            assert DEPLOY in menu(g, at), "not on offer the next day"
            shot(g, f"deploy-{number}")
            pick(g, DEPLOY, 200)
            assert len(rows(g)) == 1, rows(g)
            shot(g, f"list-{number}")
            g.press("A", after=200)
            now = g.mem(addr, 24)
            assert identity(now) == identity(was), (was.hex(), now.hex())
            assert (now[1], now[0]) == at and now[4] & 0x80 and g.mem(ARMIES, 4) == money
            assert not any(store(g)), "the store is not empty again"
            assert not menu(g, at), "the unit can act on the day it comes out"
            shot(g, f"back-{number}")
            print("cycle: unit", number, "ok")


def moved():
    """The row after moving: only where the unit could be stored, and B still takes the move back."""
    for number, terrain in ((TANK, TOWN), (PLANE, AIRFIELD), (SHIP, PORT)):
        with session(start="0", env=ON) as g:
            at, (addr, _) = place(g), first(g)
            beside = (at[0] + 1, at[1])
            for x in range(at[0] - 1, at[0] + 4):
                for y in range(at[1] - 1, at[1] + 2):
                    ground(g, (x, y), PORT if number == SHIP else PLAIN)
            for goal_terrain in (PORT + 6 if number == SHIP else PLAIN, terrain):
                ground(g, beside, goal_terrain)
                h.write(g, addr, record(at, number, fuel=40))
                was = g.mem(addr, 24)
                menu(g, at)
                pick(g, MOVE, 150)
                go(g, *beside)
                g.press("A", after=260)
                got = [r[1] for r in rows(g)]
                assert opened(g) and WAIT in got and (TEXT in got) == (goal_terrain == terrain), (number, goal_terrain, [hex(r) for r in got])
                if goal_terrain != terrain:
                    g.press("B", after=150)     # choose again, then the menu before moving
                    g.press("B", after=100)
                    close(g)
            shot(g, f"moved-row-{number}")
            now = g.mem(addr, 24)
            assert (now[1], now[0]) == beside
            g.press("B", after=150)             # back, and once more
            assert g.mem(addr, 24) == was and not any(store(g))
            go(g, *beside)
            g.press("A", after=260)
            pick(g, TEXT, 150)
            end = g.mem(addr, 24), g.mem(0xFFCD48, 1)[0], g.mem(0xFFD208, 1)[0]
            assert end[0][:16] == b"\xff" + bytes(15) and end[1:] == (0, 0), end      # +$10: the game marks every record as hidden or not
            kept = stored(g)
            assert len(kept) == 1 and kept[0][0] << 2 | kept[0][1] >> 6 == number and kept[0][2] < 40, kept
            assert map_runs(g)
            shot(g, f"moved-stored-{number}")
            end_turn(g)
            at = place(g)
            ground(g, at, terrain)
            assert DEPLOY in menu(g, at)
            pick(g, DEPLOY, 200)
            g.press("A", after=200)
            now = next(u for _, u in own_units(g) if (u[1], u[0]) == at)
            assert now[2:4] == was[2:4] and now[5] == kept[0][2] and now[6:10] == was[6:10], (was.hex(), now.hex())
            print("moved: unit", number, "stored after moving with fuel", now[5], "ok")


def stored(g):
    """All packed units, those beyond the 24 in the game's RAM too."""
    g.wait(12)
    data, more = store(g)[6:], g.mem(MORE, 8 + 8 * (ROOM - 24)) if g.mem(MORE, 4) == b"ADH1" else b""
    data = data[:192] + more[8:]
    return [data[i:i + 8] for i in range(0, len(data), 8) if data[i + 1] >> 2 & 15]


def capacity():
    """24 units go in one by one; the list shows them all and any of them comes out."""
    with session(start="0", env=ON) as g:
        at = place(g)
        put = []
        for n in range(24):
            slot = first(g)[0]
            ground(g, at, TOWN)
            h.write(g, slot, record(at, 296 + n, strength=1 + n % 10, fuel=n, experience=n))
            put.append(g.mem(slot, 24))
            assert TEXT in menu(g, at), n
            pick(g, TEXT, 110)
            h.write(g, slot, record(at, TANK))
        h.write(g, slot, b"\xff" + bytes(23))
        end_turn(g)
        at = place(g)
        ground(g, at, TOWN)
        assert DEPLOY in menu(g, at)
        pick(g, DEPLOY, 200)
        assert len(rows(g)) == 24, len(rows(g))
        shot(g, "list-24")
        for _ in range(13):
            g.press("DOWN", hold=2, after=20)
        g.press("A", after=200)
        now = next(u for _, u in own_units(g) if (u[1], u[0]) == at)
        assert identity(now) in [identity(u) for u in put]
        assert sum(1 for i in range(24) if store(g)[6 + 8 * i + 1] >> 2 & 15) == 23
        print("capacity: 24 in, one of them out ok")


def system_menu(g, action):
    for wait in (60, 60, 90):
        g.press("C", after=wait)
    pick(g, RECORD, 90)
    pick(g, action, 90)


def save(g):
    system_menu(g, SAVE)
    g.press("A", after=90)
    if len(rows(g)) == 2:                       # the slot is in use
        g.press("DOWN", after=20)
        g.press("A", after=90)
    g.wait(150)
    to_map(g)


def to_map(g):
    end = g.frame() + 3000
    while not map_runs(g):
        assert g.frame() < end, "no way back to the map"
        g.press("B", after=50)


def load(g):
    system_menu(g, LOAD)
    g.press("A", after=90)
    g.press("DOWN", after=20)
    g.press("A", after=300)
    to_map(g)


def saves():
    with session(start="0", env=ON) as g:
        at = place(g)
        # a save from before the hangar, with other bytes in that place
        noise = bytes((7 * i + 3) & 255 for i in range(SIZE))
        h.write(g, STORE, noise)
        save(g)
        h.write(g, STORE, bytes(SIZE))
        load(g)
        assert store(g) == noise
        ground(g, at, TOWN)
        assert "没有部队" in refused(g, at), "random bytes were taken as units"
        _, was = put_in_store(g, at)
        kept = store(g)
        assert kept != noise and not any(kept[14:]), kept.hex()
        print("save: an old save has an empty store ok")
        save(g)
        h.write(g, STORE, bytes(SIZE))
        load(g)
        assert store(g) == kept, "the game's own save lost the store"
        assert "明天" in refused(g, at), "saving and loading opened the lock"
        print("save: the game's own save keeps store and lock ok")
        state = str(g.folder / "test.state")
        assert g.call("save_state", path=state)["ok"]
        h.write(g, STORE, bytes(SIZE))
        assert g.call("load_state", path=state)["ok"]
        g.wait(60)
        assert store(g) == kept
        print("save: a quick state keeps the store ok")
        end_turn(g)
        at = place(g)
        ground(g, at, TOWN)
        assert DEPLOY in menu(g, at)
        pick(g, DEPLOY, 200)
        g.press("A", after=200)
        assert identity(next(u for _, u in own_units(g) if (u[1], u[0]) == at)) == identity(was)
        print("save: the unit comes out after it ok")


def map_change():
    with session(start="campaign", env=ON) as g:
        at = place(g)
        _, was = put_in_store(g, at)
        kept, number = store(g), g.mem(0xFFCC37, 1)
        change_map(g)
        assert store(g) == kept, "the map change touched the store"
        at = place(g)
        ground(g, at, TOWN)
        free = {a for a, u in own_units(g) if u[0] == 0xFF}
        assert DEPLOY in menu(g, at)
        pick(g, DEPLOY, 200)
        want = next(i for i, r in enumerate(rows(g)) if int.from_bytes(g.mem(0xFFE420 + 14 * i + 2, 4), "big") and
                    0x2F8000 <= int.from_bytes(g.mem(int.from_bytes(g.mem(0xFFE420 + 14 * i + 2, 4), "big") + 2, 4), "big") < 0x2F8000 + 24 * ROOM)
        for _ in range(60):
            row = g.mem(0xFFCD3B, 1)[0] + g.mem(0xFFCD39, 1)[0]
            if row == want:
                break
            g.press("DOWN" if row < want else "UP", hold=2, after=20)
        assert row == want, (row, want)
        g.press("A", after=200)
        now = [(a, u) for a, u in own_units(g) if (u[1], u[0]) == at]
        assert len(now) == 1 and now[0][0] in free and identity(now[0][1]) == identity(was), now
        assert not any(store(g))
        print(f"map change: map {number[0]} -> {g.mem(0xFFCC37, 1)[0]}, the unit came along ok")


def new_game():
    for features in ("hangar", ""):
        with session(start="0", env=ON) as g:
            put_in_store(g, place(g))
            kept = store(g)
        with session(start="0", env={"AD_FEATURES": features}) as g:
            h.write(g, STORE, kept)
            system_menu(g, GIVE_UP)
            pick(g, EXEC, 60)
            end = g.frame() + 6000
            while STANDARD not in [r[1] for r in rows(g)]:
                assert g.frame() < end, "no title menu"
                g.press("A", after=30)
            assert not any(store(g)), "the beaten army's units are still there"
            for action in (STANDARD, CAMPAIGN):
                h.write(g, STORE, kept)
                pick(g, action, 200)
                assert not any(store(g)), hex(action)
                if action == STANDARD:
                    for _ in range(8):
                        if STANDARD in [r[1] for r in rows(g)]:
                            break
                        g.press("B", after=90)
        print("new game: switch", "on" if features else "off", "- emptied ok")


def reserve(at, number, **data):
    return b"\xfe" + record(at, number, **data)[1:]


def limit():
    """The campaign's stored units leave the unit records, up to 250 of them; all can still be sent out."""
    for features in ("limit", ""):
        with session(start="8", env={"AD_FEATURES": features}) as g:
            at = place(g)
            ground(g, at, TOWN)
            slots = [a for a, u in own_units(g)]
            for i, a in enumerate(slots):
                h.write(g, a, reserve((0, 0), 296 + i % 24, strength=1 + i % 10, fuel=i + 1) if i else record((0, 0), TANK, flags=0x10))
            put = [g.mem(a, 24) for a in slots[1:]]
            got = menu(g, at)
            assert (BUILD in got) == bool(features), [hex(r) for r in got]
            free = sum(u[0] == 0xFF for _, u in own_units(g))
            assert free == (len(put) if features else 0), free
            if features:
                pick(g, DEPLOY, 200)
                listed = int.from_bytes(g.mem(0xFFEC00, 2), "big")
                assert listed == len(put), (listed, len(put))
                shot(g, "limit")
                g.press("A", after=200)
                now = next(u for _, u in own_units(g) if (u[1], u[0]) == at)
                assert identity(now) in [identity(u) for u in put]
                left = len(stored(g)) + sum(u[0] == 0xFE for _, u in own_units(g))
                assert left == len(put) - 1, left
            else:
                assert not any(store(g))
        print(f"limit: switch {'on' if features else 'off'}, {len(slots)} records, {free} free ok")
    for features in ("limit", ""):
        with session(start="campaign", env={"AD_FEATURES": features}) as g:
            slots = [a for a, u in own_units(g)]
            h.write(g, slots[0], record((0, 0), TANK, flags=0x10, strength=6, fuel=3, ammo=(0, 0, 0, 0)))
            for a in slots[1:]:
                h.write(g, a, record((0, 0), TANK + 1, flags=0x10, strength=6, fuel=3))
            change_map(g)
            free = [u[0] for _, u in own_units(g)].count(0xFF)
            packed = stored(g)
            assert len(packed) == (len(slots) if features else 0), len(packed)
            assert all(p[2] > 3 and p[1] >> 2 & 15 >= 6 for p in packed), "not refuelled"
            print(f"limit: map change, switch {'on' if features else 'off'}: {len(own_units(g))} records, {free} free, {len(packed)} units outside ok")


def change_map(g):
    h.write(g, 0xFFCC18, b"\x01")               # last turn
    g.press("START", after=90)
    pick(g, END_TURN, 60)
    end = g.frame() + 60000
    while g.log.read_bytes().count(b"Restart: start of map") < 2:
        assert g.frame() < end, "no new map"
        g.press("START" if g.frame() % 4 == 0 else "A", after=20)
    while not map_runs(g) or g.mem(0xFFCC17, 1) != b"\0":
        assert g.frame() < end
        g.press("A", after=30)


def fill_store(g, at, count=ROOM):
    """Different ground units, through the campaign's own records and the switch "limit"."""
    ground(g, at, TOWN)
    n = 0
    while n < count:
        for a, u in own_units(g)[1:]:
            h.write(g, a, reserve((0, 0), 296 + n % 150, strength=1 + n % 10, fuel=n % 50, experience=n) if n < count else b"\xff" + bytes(23))
            n += 1
        menu(g, at)
        close(g)
    got = stored(g)
    assert len(got) == count == len(set(got)), (len(got), len(set(got)))
    return got


def selected(g):
    """Type and experience of the unit under the list's cursor."""
    row = g.mem(0xFFCD3B, 1)[0] + g.mem(0xFFCD39, 1)[0]
    entry = int.from_bytes(g.mem(0xFFE420 + 14 * row + 2, 4), "big")
    unit = g.mem(int.from_bytes(g.mem(entry + 2, 4), "big"), 24)
    return int.from_bytes(unit[2:4], "big"), unit[14]


def picture(g, folder):
    g.wait(60)
    path = Path(folder) / "list.png"
    g.shot(path)
    with Image.open(path) as im:
        return im.convert("RGB").tobytes()


def step(g, button):
    """One press that the list has answered: it is slow to look at the pad while it draws."""
    was = selected(g)
    for _ in range(8):
        g.press(button, hold=3, after=12)
        for _ in range(4):
            if selected(g) != was:
                g.wait(12)
                return selected(g)
            g.wait(6)
    return was


BOTH = {"AD_FEATURES": "hangar,limit"}


def large():
    """250 units: the list from end to end, one of them out, the game's save, a save state, a new program start."""
    rom = battle.ROM.read_bytes()
    with tempfile.TemporaryDirectory() as folder:
        with session(start="8", env=BOTH) as g:
            at = place(g)
            all_units = fill_store(g, at)
            slot = own_units(g)[1][0]
            h.write(g, slot, record(at, TANK))
            ground(g, at, TOWN)
            assert TEXT not in menu(g, at), "a 251st unit"
            close(g)
            h.write(g, slot, b"\xff" + bytes(23))
            save(g)
            state = str(Path(folder) / "test.state")
            g.wait(20)
            assert g.call("save_state", path=state)["ok"]
            assert DEPLOY in menu(g, at)
            pick(g, DEPLOY, 200)
            want = sorted(((p[0] << 2 | p[1] >> 6, p[3]) for p in all_units), key=lambda u: (rom[0x2B1F2 + 34 * u[0] + 22], u))
            seen = []
            start = picture(g, folder)
            for n in range(ROOM):
                seen.append(selected(g))
                if n in (0, 125, ROOM - 1):
                    shot(g, f"large-{n}")
                step(g, "DOWN")
            assert [u[0] for u in seen] == [u[0] for u in want] and sorted(seen) == sorted(want), "the list skips or repeats units"
            assert selected(g) == seen[0], "no way round at the end"
            assert picture(g, folder) == start, "something of the three-digit numbers stays on the screen"
            shot(g, "large-again")
            assert step(g, "UP") == seen[-1], "no way round at the start"
            for _ in range(60):
                step(g, "UP")
            assert selected(g) == seen[-61]
            at_now, pages = ROOM - 61, 0
            while selected(g) != seen[0]:
                now = seen.index(step(g, "LEFT"))
                assert now < at_now, "left does not turn the page"
                at_now, pages = now, pages + 1
            while selected(g) != seen[-1]:
                step(g, "RIGHT")
                pages += 1
                assert pages < 60, "right does not reach the end"
            for _ in range(4):
                step(g, "LEFT")
                turned = picture(g, folder)
                step(g, "UP")
                step(g, "DOWN")
                assert picture(g, folder) == turned, "a number is short after a page"
            while selected(g) != seen[-1]:
                step(g, "RIGHT")
            for _ in range(99):
                step(g, "UP")
            chosen = selected(g)
            assert chosen == seen[-100]
            g.press("A", after=200)
            now = next(u for _, u in own_units(g) if (u[1], u[0]) == at)
            assert (int.from_bytes(now[2:4], "big"), now[14]) == chosen, "another unit came out"
            assert len(stored(g)) == ROOM - 1
            print("large: 250 in the list, pages, one out ok")
            assert g.call("load_state", path=state)["ok"]
            g.wait(60)
            assert stored(g) == all_units, "the save state lost units"
            print("large: a save state keeps them ok")
            srm = Path(shutil.copy(next(g.folder.glob("*.srm")), folder))
        assert srm.stat().st_size == 0x10000
        for label, count in (("the game's save", ROOM), ("a save without the new part", 24)):
            if count == 24:
                data = bytearray(srm.read_bytes())
                data[0::2] = bytes(0x8000)
                srm.write_bytes(data)
            with session(start="8", env=BOTH, files=[srm]) as g:
                assert not stored(g)
                load(g)
                assert stored(g) == all_units[:count], (label, len(stored(g)))
            print("large:", label, "in a new program start:", count, "ok")


def restart():
    """Restart brings back the units of the map's first day."""
    with session(start="campaign", env=BOTH) as g:
        all_units = fill_store(g, place(g), 60)
        change_map(g)
        kept = stored(g)
        assert len(kept) >= len(all_units)
        at = place(g)
        ground(g, at, TOWN)
        assert DEPLOY in menu(g, at)
        pick(g, DEPLOY, 200)
        g.press("A", after=200)
        assert len(stored(g)) == len(kept) - 1
        system_menu(g, GIVE_UP)
        pick(g, EXEC, 60)
        end = g.frame() + 20000
        while g.log.read_bytes().count(b"from its start") < 1 or not map_runs(g):
            assert g.frame() < end, "no restart"
            g.press("A", after=30)
        assert stored(g) == kept, "another store after the restart"
        print("restart:", len(kept), "units again ok")


def switch():
    """Off keeps what is stored and offers nothing."""
    with session(start="0", env=ON) as g:
        put_in_store(g, place(g))
        kept = store(g)
    for features in ("", "hangar"):
        with session(start="0", env={"AD_FEATURES": features}) as g:
            h.write(g, STORE, kept)
            end_turn(g)
            at = place(g)
            ground(g, at, TOWN)
            assert (DEPLOY in menu(g, at)) == bool(features)
            assert store(g) == kept
    print("switch: off keeps the store, on offers it again ok")


def mouse():
    with tempfile.TemporaryDirectory() as folder:
        file, clicks = Path(folder) / "mouse.txt", 0
        file.write_text("-1000 -1000 0")

        def move(x, y, click=False):
            nonlocal clicks
            clicks += click
            part = file.with_suffix(".new")
            part.write_text(f"{x} {y} {clicks}")
            for _ in range(200):                # the game may be reading it
                try:
                    os.replace(part, file)
                    return
                except PermissionError:
                    pass
            raise RuntimeError("cannot move the test mouse")

        def row(g):
            return g.mem(0xFFCD3B, 1)[0] + g.mem(0xFFCD39, 1)[0]

        with session(start="0", env=dict(ON, AD_MOUSE_FILE=str(file), AD_MAP_ZOOM="0"), turbo=False) as g:
            at = place(g)
            addr, _ = first(g)
            ground(g, at, TOWN)
            h.write(g, addr, record(at, TANK))
            was = g.mem(addr, 24)
            want = menu(g, at).index(TEXT)
            while row(g) < want:                # scroll it into the window, then leave it
                g.press("DOWN", hold=2, after=20)
            line = g.mem(0xFFCD39, 1)[0]
            move(60, 34 + 24 * (line - 1))
            g.wait(40)
            assert row(g) == want - 1, "hovering the row above"
            move(60, 34 + 24 * line)
            g.wait(40)
            assert row(g) == want, "hovering the new row"
            move(60, 34 + 24 * line, click=True)
            g.wait(120)
            assert g.mem(addr, 1) == b"\xff" and any(store(g)), "the click did not store the unit"
            move(-1000, -1000)
            put_in_store(g, at, TANK + 9)
            end_turn(g)
            at = place(g)
            ground(g, at, TOWN)
            assert DEPLOY in menu(g, at)
            pick(g, DEPLOY, 220)
            top = g.mem(0xFFCD35, 1)[0] * 8 + 4
            move(150, top + 8)
            g.wait(40)
            assert row(g) == 1, "hovering the second unit"
            move(150, top)
            g.wait(40)
            assert row(g) == 0, "hovering the first unit"
            move(150, top, click=True)
            g.wait(220)
            now = next(u for _, u in own_units(g) if (u[1], u[0]) == at)
            assert identity(now) == identity(was)
            print("mouse: row and list ok")


def same(reference):
    """Unit menu, attack, empty production hex, end of turn: the same RAM with and without the hangar's code."""
    script = compare_runs.battle_script(dump="DUMP_RAM").rsplit("EXIT", 1)[0]
    with session(start="0", env={"AD_FEATURES": ""}) as g:
        at, addr = place(g), first(g)[0]
    out = [f"WRITE_RAM8 {TERRAIN + 64 * at[1] + at[0]:X} {TOWN:X}"]
    out += [f"WRITE_RAM8 {addr + 48 + i:X} {v:X}" for i, v in enumerate(record(at, TANK))]
    view = [max(0, at[0] - 5), max(0, at[1] - 5)]
    out += [f"WRITE_RAM8 {0xFFCD1E + i:X} {v:X}" for i, v in enumerate((at[0] - view[0], at[1] - view[1], *view))]
    n = 0
    for button, wait in (("LEFT", 30), ("RIGHT", 60), ("A", 120), ("DOWN", 30), ("B", 90), ("B", 60), ("START", 100), ("DOWN", 30), ("A", 900), ("A", 900)):
        n += 1
        out += [f"PRESS {button} 6", f"WAIT {wait}", f"DUMP_RAM end{n:02}.ram", "WAIT 2"]
    script += "\n".join(out + ["EXIT 0"]) + "\n"

    def run(build):
        real = compare_runs.session
        compare_runs.session = lambda **kw: real(**kw, **({"build": build} if build else {}))
        try:
            return compare_runs.run(script, {"AD_FEATURES": ""})[0]
        finally:
            compare_runs.session = real
    assert compare_runs.same(run(None), run(Path(reference))), "the RAM differs"
    print("same: switch off = a build without the hangar ok")


TESTS = {t.__name__: t for t in (menu_row, moved, cycle, capacity, saves, map_change, new_game, limit, large, restart, switch, mouse)}

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*", choices=[*TESTS, "same", []])
    ap.add_argument("--reference")
    args = ap.parse_args()
    for name in args.names or TESTS:
        same(args.reference) if name == "same" else TESTS[name]()
    print("OK")
