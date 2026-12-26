"""Rewards for campaign maps (recomp/game/ad_extra.c): a captured unit waits in the hangar on the next map.

    python tools/test_rewards.py [name ...]     needs the build of tools/build.ps1 (AD_TEST_BUILD=folder in build/)

AD_TEST_SHOTS=folder keeps pictures of the message.
"""
import argparse
import re

import battle
import hd_battle as h
from hd_session import ROOT, session
from test_extras import own_units, pick
from test_hangar import DEPLOY, STORE, SIZE, TOWN, ground, map_runs, menu, place, selected, shot, stored

MAP = 0xFFCC37


def rewards():
    source = (ROOT / "recomp" / "game" / "ad_extra.c").read_text(encoding="utf-8")
    body = re.search(r"s_reward\[43\]\[2\] = \{(.*?)\n\};", source, re.S)[1]
    return {int(n): (int(a), int(b)) for n, a, b in re.findall(r"\[(\d+)\] = \{ (\d+), (\d+) \}", body)}


def table():
    """No unit before its date, none twice, each has a name in the message."""
    rom, names = battle.ROM.read_bytes(), (ROOT / "recomp" / "game" / "ad_menu.c").read_text(encoding="utf-8")
    given = [(n, u) for n, pair in rewards().items() for u in pair]
    assert len(given) == 72 and len({u for _, u in given}) == len(given)
    for n, u in given:
        start, known = rom[0x7EF28 + 0x70 * n + 9:][:2], rom[0x280EC + 12 * u + 4:][:2]
        assert known <= start, (n, u, tuple(known), tuple(start))
        assert f'{{ {u}, "' in names, u
        assert rom[0x2B1F2 + 34 * u + 18] & 15 and rom[0x2B1F2 + 34 * u + 12], u
    print("table: 72 units, dates and names ok")


def win(g, great=True):
    """The map is won by AD_CHEAT; then on to the first day of the next map."""
    was = g.mem(MAP, 1)
    maps = g.log.read_bytes().count(b"Restart: start of map")
    (g.folder / "win").write_text("g" if great else "n")
    end, n = g.frame() + 12000, 0
    while g.log.read_bytes().count(b"Restart: start of map") == maps:
        assert g.frame() < end, "no new map"
        n += 1
        g.press("START" if n % 2 else "A", hold=6, after=100)
    while not map_runs(g) or g.mem(0xFFCC17, 1) != b"\0":
        assert g.frame() < end
        g.press("A", hold=6, after=60)
    if b"Reward: map" in g.log.read_bytes():
        shot(g, f"reward-{was[0]}")
    return was[0], g.mem(MAP, 1)[0]


def send_out(g, unit):
    """The unit comes out on the first day, at full strength."""
    kind = battle.ROM.read_bytes()[0x2B1F2 + 34 * unit + 24] & 3
    at = place(g)
    ground(g, at, {2: 0x12, 3: 0x24}.get(kind, TOWN))
    assert DEPLOY in menu(g, at), "nothing to send out"
    pick(g, DEPLOY, 200)
    for _ in range(80):
        if selected(g)[0] == unit:
            break
        g.press("DOWN", hold=3, after=24)
    assert selected(g)[0] == unit, "not in the list"
    g.press("A", after=200)
    got = next(u for _, u in own_units(g) if (u[1], u[0]) == at)
    rom = battle.ROM.read_bytes()
    kind = 0x2B1F2 + 34 * unit
    assert int.from_bytes(got[2:4], "big") == unit and got[4] & 15 == rom[kind + 18] & 15 and got[5] == rom[kind + 12], got.hex()
    assert any(got[6:10]) and got[15] == 0, got.hex()


def wins():
    r = rewards()
    for label, number, great, features, unit in (
            ("great victory", 4, True, "hangar,limit,reward", r[4][0]), ("victory", 4, False, "hangar,limit,reward", r[4][1]),
            ("an aircraft", 10, True, "hangar,reward", r[10][0]), ("without the hangar", 24, True, "reward", r[24][0]),
            ("map without a reward", 0, True, "hangar,limit,reward", 0), ("switch off", 4, True, "hangar,limit", 0)):
        with session(start="campaign", env={"AD_FEATURES": features, "AD_CHEAT": "1"}) as g:
            h.write(g, MAP, bytes([number]))
            before = win(g, great)
            said = b"Reward: map" in g.log.read_bytes()
            assert said == bool(unit), label
            if unit:
                assert "过关奖励" in g.log.read_text(encoding="utf-8", errors="replace"), "no message"
                if "hangar" not in features:
                    assert not any(g.mem(STORE, SIZE)) and any(u[0] == 0xFE and int.from_bytes(u[2:4], "big") == unit for _, u in own_units(g))
                send_out(g, unit)
            elif "limit" not in features:
                assert not stored(g)
            print("reward:", label, before, "unit", unit, "ok", flush=True)


TESTS = {t.__name__: t for t in (table, wins)}

if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("names", nargs="*", choices=[*TESTS, []])
    for name in ap.parse_args().names or TESTS:
        TESTS[name]()
    print("OK")
