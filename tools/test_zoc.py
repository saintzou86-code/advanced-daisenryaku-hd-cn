"""Aircraft do not stop units on the ground and at sea (recomp/game/ad_extra.c, AD_EXTRA_AIRZOC).

    python tools/test_zoc.py [name ...]      needs the build of tools/build.ps1 (AD_TEST_BUILD=folder in build/)

The reach the game shows is compared hex by hex with a flood of our own, for the game's rule and for the new one.
AD_TEST_SHOTS=folder keeps pictures.
"""
import argparse
import heapq
import os
import tempfile
from pathlib import Path

import battle
import hd_battle as h
import hd_session
from hd_session import session
from test_extras import ARMIES, EVEN, MARCH, MOVE, ODD, PLAIN, TERRAIN, go, pick, rows
from test_hangar import PLANE, SHIP, TANK, close, end_turn, menu, opened, record, shot

ROM = hd_session.ROM.read_bytes()
BOMBER = next(u.number for u in battle.catalog() if "PZL P37B" in u.label)
AA = next(n for n in range(690) if ROM[0x2B1F2 + 34 * n + 22] == 25)
SEA, ROAD, TRAIN = 0x22, 0x03, next(n for n in range(690) if ROM[0x2B1F2 + 34 * n + 22] == 35)
RAIL = 0x36
UNITS, OWN, ENEMY = 0xFFB000, 0xFFB000, 0xFFB108
WAIT = 0x00C6AC
SWITCH = {True: {"AD_FEATURES": "airzoc"}, False: {"AD_FEATURES": ""}}
Y = 34


def ammo(number):
    word = lambda a: int.from_bytes(ROM[a:a + 2], "big")
    return bytes(ROM[0x30D96 + 14 * word(0x2B1F2 + 34 * number + 26 + 2 * k) + 10] for k in range(4))


def full(number):
    return ROM[0x2B1F2 + 34 * number + 12]


def around(at):
    return [(at[0] + dx, at[1] + dy) for dx, dy in (ODD if at[1] & 1 else EVEN)]


def arena(g, own, enemies, ground=PLAIN, lane=None, fog=False):
    """The map is all `ground`, or `ground` with a lane {hex: terrain}, and only these units stand on it.
    own: (number, hex) or a list, enemies: [(number, hex)]."""
    army = g.mem(ENEMY + 15, 1)[0]
    x0, y0, x1, y1 = g.mem(0xFFCC20, 4)
    for y in range(y0, y1):
        h.write(g, TERRAIN + 64 * y + x0, bytes((lane or {}).get((x, y), ground) for x in range(x0, x1)))
    for slot in range(256):
        h.write(g, UNITS + 24 * slot, battle.GONE)
    for base, side, units in ((OWN, 0, own if isinstance(own, list) else [own]), (ENEMY, army, enemies)):
        for k, (number, at) in enumerate(units):
            h.write(g, base + 24 * k, record(at, number, strength=9, fuel=full(number), ammo=ammo(number), army=side))
    h.write(g, 0xFFCC27, bytes([fog]))
    h.write(g, 0xFFCDAA, b"\0")
    return army


def reach_map(g, at):
    assert MOVE in menu(g, at), [hex(r[1]) for r in rows(g)]
    pick(g, MOVE, 150)
    return g.mem(0xFF7000, 4096)


def bright(flags):
    return {(i & 63, i >> 6) for i, f in enumerate(flags) if f & 0x40}


def flood(g, start, zones, blocked):
    """What the game should show: costs and limit are the game's, zones and closed hexes ours."""
    cost, limit = g.mem(0xFF6000, 4096), int.from_bytes(g.mem(0xFFCD4C, 2), "big")
    stop = {n for z in zones for n in [z, *around(z)]} - {start}
    best, todo = {start: 0}, [(0, start)]
    while todo:
        spent, at = heapq.heappop(todo)
        if spent > best[at] or at in stop:
            continue
        for x, y in around(at):
            if 0 <= x < 64 and 0 <= y < 64 and cost[64 * y + x] != 255:
                now = spent + cost[64 * y + x]
                if now <= limit and now < best.get((x, y), 999):
                    best[x, y] = now
                    heapq.heappush(todo, (now, (x, y)))
    return set(best) - set(blocked), best


def lane(terrain=PLAIN, start=22, end=36):
    return {(x, Y): terrain for x in range(start, end)}


def reach():
    """The shown reach equals our flood: which enemy has a zone against whom."""
    at = (28, Y)
    sides = around(at)
    ring2 = sorted({n for s in sides for n in around(s)} - {at, *sides})
    #        label                          mover   enemies                                 zone off / on       ground
    cases = [("tank, bomber beside it", TANK, [(BOMBER, sides[1])], [0], [], PLAIN),
             ("tank, bomber two hexes away", TANK, [(BOMBER, ring2[5])], [0], [], PLAIN),
             ("tank, three bombers", TANK, [(BOMBER, sides[0]), (BOMBER, sides[2]), (BOMBER, ring2[9])], [0, 1, 2], [], PLAIN),
             ("tank, enemy tank", TANK, [(TANK, ring2[5])], [0], [0], PLAIN),
             ("tank, enemy tank beside it", TANK, [(TANK, sides[1])], [0], [0], PLAIN),
             ("tank, bomber and tank", TANK, [(BOMBER, sides[1]), (TANK, ring2[9])], [0, 1], [1], PLAIN),
             ("tank, bomber above the zone of a tank", TANK, [(BOMBER, sides[1]), (TANK, around(sides[1])[1])], [0, 1], [1], PLAIN),
             ("anti-aircraft gun, bomber", AA, [(BOMBER, sides[1])], [0], [], PLAIN),
             ("infantry, bomber", 634, [(BOMBER, sides[1])], [0], [], PLAIN),
             ("armoured train, bomber", TRAIN, [(BOMBER, sides[1])], [0], [], RAIL),
             ("destroyer, bomber", SHIP, [(BOMBER, sides[1])], [0], [], SEA),
             ("destroyer, enemy destroyer", SHIP, [(SHIP, ring2[5])], [0], [0], SEA),
             ("fighter, enemy fighter", PLANE, [(PLANE, ring2[5])], [0], [0], PLAIN),
             ("fighter, enemy bomber", PLANE, [(BOMBER, sides[1])], [0], [0], PLAIN),
             ("bomber, enemy anti-aircraft gun", BOMBER, [(AA, ring2[5])], [0], [0], PLAIN),
             ("bomber, enemy fighter", BOMBER, [(PLANE, sides[1])], [0], [0], PLAIN)]
    for on in (False, True):
        with session(start="0", env=SWITCH[on]) as g:
            for label, number, enemies, off_, on_, ground in cases:
                arena(g, (number, at), enemies, ground)
                shown = bright(reach_map(g, at))
                places = [e[1] for e in enemies]
                want, _ = flood(g, at, [places[i] for i in (on_ if on else off_)], places)
                other, _ = flood(g, at, [places[i] for i in (off_ if on else on_)], places)
                assert shown == want, (label, on, "too many", sorted(shown - want), "missing", sorted(want - shown))
                assert len(want) > 6 and (off_ == on_ or want != other), (label, "the case shows nothing")
                assert not shown & set(places), (label, "a move could end on an enemy")
                print("reach:", "on " if on else "off", f"{label} - {len(shown)} hexes ok")
                g.press("B", after=60)
                close(g)


def moved(g, goal, after=500):
    go(g, *goal)
    g.press("A", after=after)
    return g.mem(OWN, 24)


def through():
    """A lane one hex wide, a bomber in it."""
    start, bomber = (26, Y), (28, Y)
    for number, ground, way in ((TANK, SEA, ROAD), (SHIP, PLAIN, SEA)):
        for on in (True, False):
            with session(start="0", env=SWITCH[on]) as g:
                arena(g, (number, start), [(BOMBER, bomber)], ground, lane(way))
                shown = bright(reach_map(g, start))
                want, costs = flood(g, start, [] if on else [bomber], [bomber])
                assert shown == want and bomber not in shown
                assert ((29, Y) in shown) == on, sorted(shown)
                now = moved(g, bomber, 120)
                assert (now[1], now[0]) == start, "it moved onto the bomber"
                if opened(g):                   # the march's question about a hex out of range
                    g.press("B", after=80)
                goal = max(shown)
                now = moved(g, goal)
                assert (now[1], now[0]) == goal and now[5] == full(number) - costs[goal], (goal, now.hex())
                assert g.mem(ENEMY, 2) == bytes((Y, 28))
                assert opened(g), "no menu after moving"
                pick(g, WAIT, 200)
                assert g.mem(OWN + 4, 1)[0] & 0x80
                print("through:", "on " if on else "off", "tank" if number == TANK else "destroyer", start, "->", goal,
                      "past the bomber" if on else "stops before the bomber", "ok")


def ends():
    """Real moves end where the reach said, for every edge of it, bombers and a tank around."""
    start = (28, Y)
    enemies = [(BOMBER, (30, Y)), (BOMBER, (28, Y - 2)), (TANK, (25, Y + 2))]
    with session(start="0", env=SWITCH[True]) as g:
        arena(g, (TANK, start), enemies)
        shown = bright(reach_map(g, start))
        goals = sorted(shown, key=lambda p: (abs(p[0] - 28) + abs(p[1] - Y), p))[-8:] + [(31, Y), (29, Y - 2)]
        g.press("B", after=60)
        close(g)
        for goal in goals:
            assert goal in shown
            arena(g, (TANK, start), enemies)
            assert bright(reach_map(g, start)) == shown
            _, costs = flood(g, start, [(25, Y + 2)], [])
            now = moved(g, goal)
            assert (now[1], now[0]) == goal and now[5] == full(TANK) - costs[goal], (goal, now.hex())
            pick(g, WAIT, 200)
        print("ends:", len(goals), "moves ended where the reach said, for the fuel it said ok")


def hide(g, count):
    """As under fog of war: nothing is seen but the start, the first `count` enemies are hidden."""
    h.write(g, 0xFF4000, bytes(512))
    for k in range(count):
        a = ENEMY + 24 * k + 16
        h.write(g, a, bytes([g.mem(a, 1)[0] | 0x80]))


def fog():
    """A hidden enemy: the reach does not betray it, and only one on the ground stops the unit."""
    start, spot = (26, Y), (29, Y)
    seen = {}
    for label, number, on in (("nobody", None, True), ("bomber", BOMBER, True), ("bomber", BOMBER, False), ("tank", TANK, True), ("tank", TANK, False)):
        for goal in ((30, Y), spot):
            with session(start="0", turbo=False, env=SWITCH[on]) as g:
                arena(g, (TANK, start), [(number, spot)] if number else [], SEA, lane(ROAD), fog=True)
                hide(g, 1 if number else 0)
                shown = bright(reach_map(g, start))
                seen.setdefault("reach", shown)
                assert shown == seen["reach"] and spot in shown and (30, Y) in shown, (label, on, sorted(shown ^ seen["reach"]))
                go(g, *goal)
                g.press("A", after=2)
                end, fight = g.frame() + 700, False
                while g.frame() < end and not fight:
                    fight = h.in_battle(g)
                    g.wait(4)
                now = g.mem(OWN, 24)
                stops = number is not None and (number == TANK or not on)
                place = (28, Y) if stops or number and goal == spot else goal
                assert fight == stops, (label, on, goal, "battle", fight)
                assert (now[1], now[0]) == place, (label, on, goal, now.hex())
                print("fog:", "on " if on else "off", f"hidden {label}, to {goal} - same reach, ends on {place}", "and is attacked" if fight else "in peace", "ok")
    # stopped by a tank with a stronger bomber beside it as well: the tank attacks
    with session(start="0", turbo=False, env=SWITCH[True]) as g:
        arena(g, (TANK, start), [(BOMBER, around((28, Y))[0]), (TANK, spot)], SEA, lane(ROAD), fog=True)
        hide(g, 2)
        reach_map(g, start)
        go(g, 30, Y)
        g.press("A", after=2)
        end = g.frame() + 700
        while not h.in_battle(g):
            assert g.frame() < end, "no battle"
            g.wait(4)
        assert int.from_bytes(g.mem(0xFFCD44, 2), "big") == ENEMY + 24 & 0xFFFF, "the bomber attacked"
        print("fog: on  hidden bomber and tank - the tank stops the unit and attacks ok")


def march():
    """The game's march (automation, Y on the pad) over several turns' worth of road."""
    from test_pad import Pad, VIRTUAL
    start, bomber, goal = (24, Y), (27, Y), (33, Y)
    with tempfile.TemporaryDirectory() as folder:
        pad = Pad(Path(folder) / "pad.txt")
        for number, on in ((BOMBER, True), (BOMBER, False), (TANK, True)):
            with session(start="0", turbo=False, env={**SWITCH[on], "AD_TEST_PAD": str(pad.path), **VIRTUAL}) as g:
                arena(g, (TANK, start), [(number, bomber)], SEA, lane(ROAD))
                shown = bright(reach_map(g, start))
                g.press("B", after=60)
                close(g)
                to = 64 * goal[1] + goal[0]
                h.write(g, OWN + 16, bytes((0x10 | to >> 8, to & 255)))
                h.write(g, 0xFF0000 | int.from_bytes(g.mem(0xFFCC12, 2), "big") + 0x18, b"\x01")
                pad("Y", after=1)
                end = g.frame() + 1500
                while not g.mem(OWN + 4, 1)[0] & 0x80:
                    assert g.frame() < end, "it did not march"
                    g.wait(10)
                now = g.mem(OWN, 24)
                want = max(p for p in shown if p[1] == Y)
                free = on and number == BOMBER
                assert (now[1], now[0]) == want and (want[0] > bomber[0]) == free, (number, on, want, now.hex())
                print("march:", "on " if on else "off", "past the bomber" if free else "stops before the " + ("bomber" if number == BOMBER else "tank"), "at", want, "ok")
    # the question of the quick march after Move: a goal behind the bomber
    with session(start="0", env=SWITCH[True]) as g:
        arena(g, (TANK, start), [(BOMBER, bomber)], SEA, lane(ROAD))
        reach_map(g, start)
        go(g, *goal)
        g.press("A", after=90)
        assert [r[0] for r in rows(g)] == [MARCH, 0x0EF250]
        print("march: a goal behind the bomber can be given ok")


def computer():
    """A computer's tank alone goes back to its capital; the player's aircraft stands in its lane."""
    y = 32                                      # the capitals of scenario 0: (24,31) and (37,32)
    road = {(x, y): ROAD for x in range(24, 38)}
    for on, number in ((True, BOMBER), (False, BOMBER), (True, TANK)):
        with session(start="0", env=SWITCH[on]) as g:
            for (x, row), what in (((24, 31), 0x1A), ((37, 32), 0x20)):
                road[x, row] = g.mem(TERRAIN + 64 * row + x, 1)[0]
                assert road[x, row] == what, hex(road[x, row])
            blocker = (31, y)
            arena(g, (number, blocker), [(TANK, (28, y))], SEA, road)
            keep, way = g.mem(OWN, 24), []
            for _ in range(3):
                h.write(g, OWN, keep)
                h.write(g, ENEMY + 5, bytes([full(TANK), *ammo(TANK)]))
                h.write(g, ENEMY + 4, bytes([g.mem(ENEMY + 4, 1)[0] & 0xF0 | 9]))
                h.write(g, ARMIES + 32 * 6, bytes(4))           # it buys nothing
                h.write(g, 0xFFCDAA, b"\0")      # in bad weather aircraft cannot attack the ground: no zone in the original
                end_turn(g)
                now = g.mem(ENEMY, 24)
                assert now[0] == y, now.hex()
                assert g.mem(OWN, 2) == keep[:2], "the aircraft is gone"
                way.append(now[1])
                if now[1] > blocker[0]:
                    break
            passed = way[-1] > blocker[0]
            assert blocker[0] not in way
            assert passed == (on and number == BOMBER), (on, number, way)
            print("computer:", "on " if on else "off", "its tank stood at x =", *way, "- the player's",
                  "bomber" if number == BOMBER else "tank", f"at {blocker[0]}", "is passed" if passed else "stops it", "ok")


def switch():
    """The row in the Esc menu: on without a setting, kept in ad-port.ini, at work at once."""
    from test_menu import Keys
    start, bomber = (26, Y), (28, Y)
    out = Path(os.environ.get("AD_TEST_SHOTS") or tempfile.mkdtemp()).resolve()
    out.mkdir(parents=True, exist_ok=True)
    env = {"SDL_VIDEODRIVER": "windows", "SDL_RENDER_DRIVER": "direct3d11", "AD_MENU_SHOT": str(out / "zoc-page")}
    with session(start="0", turbo=False, env=env) as g:
        g.sock.settimeout(60)
        key = Keys(g)
        arena(g, (TANK, start), [(BOMBER, bomber)], SEA, lane(ROAD))
        for step, want in ((None, True), ("off", False), ("on", True)):
            if step:
                key("ESC", "UP", "UP", "UP", "UP", "ENTER", "UP", "ENTER", "ESC", "ESC", after=.3)
                kept = (g.folder / "ad-port.ini").read_text()
                assert f"air_no_zoc = {step}" in kept, kept
            shown = bright(reach_map(g, start))
            assert ((29, Y) in shown) == want, (step, sorted(shown))
            g.press("B", after=60)
            close(g)
            print("switch:", step or "without a setting", "- the bomber", "is passed" if want else "stops the tank", "ok")


TESTS = {t.__name__: t for t in (reach, through, ends, fog, march, computer, switch)}

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*", choices=[*TESTS, []])
    for name in ap.parse_args().names or TESTS:
        TESTS[name]()
    print("OK")
