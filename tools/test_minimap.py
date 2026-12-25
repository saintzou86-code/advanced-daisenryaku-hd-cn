"""The minimap beside the status bar (recomp/game/ad_minimap.c, docs/notes/frame.md "Minimap").

    python tools/test_minimap.py                needs the build of tools/build.ps1 (AD_TEST_BUILD=folder in build/)
    python tools/test_minimap.py same OTHER     AD_MINIMAP=0 draws the same pictures as the build in build/OTHER

Fog: taking the units the player cannot see off the map leaves the minimap as it is, taking away one he
can see does not; while the computer moves no unit is on it. RAM: the same in every dump with and
without the minimap. Mouse: the weapon menu follows the moved panel, takes no click from the minimap. Jump: a click on
the minimap brings cursor and view to that hex, also while a unit's destination is chosen. Count: units sent out / limit.
"""
import hashlib
import os
import subprocess
import sys
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

import battle
import compare_runs
import hd_battle as h
from hd_session import session
from test_extras import MOVE, go, own_units, pick

UNITS = 0xFFB000


def corner(g, folder, name):
    path = Path(folder) / f"{name}.png"
    g.shot(path)
    a = np.asarray(Image.open(path.with_name(f"{name}.hd.png")).convert("RGB")).astype(int)
    return a[672:, 1592 - 344:]


def units(ram):
    out = []
    for i in range(256):
        r = ram[0xB000 + 24 * i:0xB018 + 24 * i]
        if r[0] < 64 and not r[4] & 16:
            out.append((i, r))
    return out


def fog(start):
    with tempfile.TemporaryDirectory() as folder, session(start=start, env={"AD_MINIMAP": "1"}) as g:
        g.wait(60)
        ram = g.ram()
        side = ram[0xC800 + 32 * ram[0xCC17] + 11]
        hidden = [i for i, r in units(ram) if r[16] & 0x80]
        shown = [i for i, r in units(ram) if not r[16] & 0x80 and not side >> r[15] & 1]
        before = corner(g, folder, "before")
        for i in hidden:
            h.write(g, UNITS + 24 * i + 4, bytes([ram[0xB004 + 24 * i] | 0x10]))
        g.wait(5)
        without = corner(g, folder, "without")
        assert hidden and (before == without).all(), "a hidden unit is on the minimap"
        for i in shown[:1]:
            h.write(g, UNITS + 24 * i + 4, bytes([ram[0xB004 + 24 * i] | 0x10]))
            g.wait(5)
            assert (corner(g, folder, "one") != without).any(), "a unit in sight is not on the minimap"
        # the flags of the army in play are the computer's while it moves
        h.write(g, 0xFFC809 + 32 * ram[0xCC17], b"\2")
        g.wait(5)
        computer = corner(g, folder, "computer")
        for i, r in units(ram):
            h.write(g, UNITS + 24 * i + 4, bytes([r[4] | 0x10]))
        g.wait(5)
        assert (corner(g, folder, "none") == computer).all(), "units on the minimap in the computer's turn"
        print(f"fog, scenario {start}: {len(hidden)} hidden units not shown, {len(shown)} of other sides in sight")


def ram_same():
    script = compare_runs.battle_script(dump="DUMP_RAM")
    runs = [compare_runs.run(script, {"AD_MINIMAP": m})[0] for m in "01"]
    assert compare_runs.same(runs[0], runs[1])


def mouse():
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "mouse.txt"

        def move(x, y, clicks=0):
            part = file.with_suffix(".new")
            part.write_text(f"{x} {y} {clicks}")
            for _ in range(200):
                try:
                    return os.replace(part, file)
                except PermissionError:
                    pass
            raise RuntimeError("cannot move the test mouse")

        move(-1000, -1000)
        with session(env={"AD_MINIMAP": "1", "AD_MOUSE_FILE": str(file)}, turbo=False) as g:
            tank, horse = battle.catalog()[305], battle.catalog()[669]
            h.write(g, h.ATTACKER + 2, tank.record)
            h.write(g, h.DEFENDER + 1, bytes([28]) + horse.record)
            h.write(g, h.DEFENDER + 16, b"\0")
            assert g.goto_hex(27, 34)
            g.wait(60)
            g.press("A", after=180)
            g.press("DOWN", hold=2, after=50)
            g.press("A", after=250)
            for row in (1, 0, 3, 2):
                move(125 - 45, 180 + 8 * row)   # the panel stands 45 pixels further left
                g.wait(40)
                assert g.mem(0xFFCD39, 1)[0] == row, f"weapon {row} not under the mouse"
            move(310, 188, 1)
            g.wait(60)
            assert g.mem(0xFFCD39, 1)[0] == 2 and not h.in_battle(g), "a click on the minimap took a weapon"
            print("mouse: the weapon menu follows the moved panel")


class Mouse:
    def __init__(self, folder):
        self.file, self.clicks = Path(folder) / "mouse.txt", 0
        self(-1000, -1000)

    def __call__(self, x, y, click=False):
        self.clicks += click
        part = self.file.with_suffix(".new")
        part.write_text(f"{x} {y} {self.clicks}")
        for _ in range(200):
            try:
                return os.replace(part, self.file)
            except PermissionError:
                pass
        raise RuntimeError("cannot move the test mouse")


def place_of(ram, x, y):
    """Screen point (1x, as the test mouse has it) of a hex on the minimap, as fit() lays it out; the hexes under that point."""
    inside = [i for i in range(4096) if not ram[0xA000 + i] & 0x80]
    x0, x1, y0, y1 = min(i & 63 for i in inside), max(i & 63 for i in inside), min(i >> 6 for i in inside), max(i >> 6 for i in inside)
    w, h_ = 24 * (x1 - x0) + 36, 16 * (y1 - y0) + 16
    k = min(332 / w, 212 / h_)
    left, top = 1592 - 344 + 6 + (332 - int(w * k)) // 2, 672 + (224 - int(h_ * k)) // 2
    px, py = left + (24 * (x - x0) + 12 + 12 * (y & 1)) * k, top + (16 * (y - y0) + 8) * k
    gx, gy = round((px - 2) / 4) - 39, round((py - 2) / 4)
    return gx, gy, 1 + 3 / (24 * k), 1 + 3 / (16 * k)


def jump():
    with tempfile.TemporaryDirectory() as folder:
        mouse_at = Mouse(folder)
        for start in ("0", "8", "28"):
            with session(start=start, env={"AD_MINIMAP": "1", "AD_MOUSE_FILE": str(mouse_at.file)}, turbo=False) as g:
                g.wait(60)
                ram = g.ram()
                x0, y0, x1, y1 = ram[0xCC20:0xCC24]
                spots = [(x0 + 1, y0 + 1), (x1 - 2, y1 - 2), ((x0 + x1) // 2, (y0 + y1) // 2), (x0 + 1, y1 - 2), (x1 - 2, y0 + 1)]
                for x, y in spots:
                    gx, gy, dx, dy = place_of(ram, x, y)
                    mouse_at(gx, gy, True)
                    g.wait(30)
                    cx, cy = g.cursor()
                    assert abs(cx - x) <= dx and abs(cy - y) <= dy, (start, (x, y), (cx, cy))
                    vx, vy = g.mem(0xFFCD20, 2)
                    assert x0 <= vx <= max(x0, x1 - 12) and y0 <= vy <= max(y0, y1 - 10), (vx, vy)
                    assert not g.mem(0xFFD148, 1)[0], "the click opened a menu"
                # while a destination is chosen: the choice goes on, and B ends it
                unit = next(u for _, u in own_units(g) if u[0] < 0xFE and not u[4] & 0xB0)
                go(g, unit[1], unit[0])
                g.press("A", after=100)
                pick(g, MOVE, 150)
                reach = g.mem(0xFF7000, 4096)
                gx, gy, dx, dy = place_of(ram, *spots[1])
                mouse_at(gx, gy, True)
                g.wait(40)
                cx, cy = g.cursor()
                assert abs(cx - spots[1][0]) <= dx and abs(cy - spots[1][1]) <= dy, "no jump while choosing"
                assert g.mem(0xFFCD48, 1)[0] == 1 and g.mem(0xFF7000, 4096) == reach, "the choice is gone"
                goal = next((i & 63, i >> 6) for i in range(4096) if reach[i] & 0x40 and (i & 63, i >> 6) != (unit[1], unit[0]))
                go(g, *goal)
                g.press("A", after=300)
                assert any((u[1], u[0]) == goal for _, u in own_units(g)), "the unit did not go"
                print(f"jump: scenario {start}, {len(spots)} places, and while choosing a destination ok")


def count():
    """The picture of the count changes with the units, not otherwise; it is away while a menu stands in the bar."""
    def shown(g, folder):
        path = Path(folder) / "count.png"
        g.shot(path)
        a = np.asarray(Image.open(path.with_name("count.hd.png")).convert("RGB")).astype(int)[796:834, 156 + 1008 - 180:156 + 1008 + 232 - 180]
        return a, bool((a.min(-1) > 200).any() or ((a[..., 0] > 230) & (a[..., 2] < 120)).any())

    for features in ("", "limit"):
        with tempfile.TemporaryDirectory() as folder, session(start="8", env={"AD_MINIMAP": "1", "AD_FEATURES": features}) as g:
            g.wait(40)
            slots = own_units(g)
            first, up = shown(g, folder)
            assert up, "no count"
            free = next(a for a, u in slots if u[0] == 0xFF)
            h.write(g, free, b"\xfe" + bytes(3) + b"\x05" + bytes(19))
            g.wait(5)
            waiting, _ = shown(g, folder)
            assert (waiting != first).any() == (features == ""), "units waiting to be sent out"
            for a, u in slots:
                if u[0] == 0xFF:
                    h.write(g, a, b"\x00\x00" + bytes(2) + b"\x15" + bytes(19))
            g.wait(5)
            full, up = shown(g, folder)
            assert up and (full != waiting).any() and ((full[..., 0] > 230) & (full[..., 2] < 120)).any(), "not marked when full"
            h.write(g, 0xFFC809 + 32 * g.mem(0xFFCC17, 1)[0], b"\2")
            g.wait(5)
            assert not shown(g, folder)[1], "the computer's count is shown"
        print("count: switch", features or "off", "ok")


def pictures(start):
    scripts = {"0": compare_runs.battle_script(dump="SCREENSHOT")}
    look = [f"WAIT {compare_runs.START}"]
    for n, b in enumerate(("RIGHT", "DOWN", "A", "B", "C", "B", "LEFT", "UP", "START", "B")):
        look += [f"PRESS {b} {40 if b in ('RIGHT', 'DOWN', 'LEFT', 'UP') else 6}", "WAIT 90", f"SCREENSHOT {n:03}.png", "WAIT 2"]
    scripts["8"] = "\n".join(look + ["EXIT 0"]) + "\n"
    files = compare_runs.run(scripts[start], start=start)[0]
    return {k: v for k, v in files.items() if k.endswith(".hd.png")}


def same_as(other):
    if other == "-":                            # child: print the hashes of this build's pictures
        for start in ("0", "8"):
            for name, data in sorted(pictures(start).items()):
                print(start, name, hashlib.md5(data).hexdigest())
        return
    got = []
    for build in (os.environ.get("AD_TEST_BUILD", "recomp-tr"), other):
        env = dict(os.environ, AD_TEST_BUILD=build, AD_MINIMAP="0")
        got.append(subprocess.run([sys.executable, __file__, "same", "-"], env=env, capture_output=True, text=True, check=True).stdout.splitlines())
    bad = [a for a, b in zip(*got) if a != b]
    print(f"{len(got[0])} HD pictures, {len({x.split()[2] for x in got[0]})} different contents, not the same in both builds: {bad or 'none'}")
    assert got[0] and got[0] == got[1]


if __name__ == "__main__":
    if sys.argv[1:2] == ["same"]:
        same_as(sys.argv[2])
    else:
        for s in ("0", "8", "28"):
            fog(s)
        mouse()
        jump()
        count()
        ram_same()
