"""Attack with the mouse when several enemies are in reach: weapon, then the target on the map.

    python tools/test_mouse_target.py         needs the build of tools/build.ps1
"""
import os
import tempfile
from pathlib import Path

import battle
import hd_battle as h
from hd_session import session

LEFT, FIRST = 125, 180                          # the first weapon's name, 320x224 screen
TARGETS = {8: (27, 33), 9: (27, 35), 11: (28, 34)}      # unit slot: hex


def main():
    units = battle.catalog()
    for slot, zoom in ((9, "near"), (11, "near"), (8, "near"), (9, "game")):
        with tempfile.TemporaryDirectory() as folder:
            mouse, clicks = Path(folder) / "mouse.txt", 0
            mouse.write_text("-1000 -1000 0")

            def move(x, y, click=False):
                nonlocal clicks
                clicks += click
                part = mouse.with_suffix(".new")
                part.write_text(f"{x} {y} {clicks}")
                for _ in range(200):            # the game may be reading it
                    try:
                        os.replace(part, mouse)
                        return
                    except PermissionError:
                        pass
                raise RuntimeError("cannot move the test mouse")

            env = {"AD_MOUSE_FILE": str(mouse)}
            if zoom == "game":
                env["AD_MAP_ZOOM"] = "0"
            with session(env=env, turbo=False) as g:
                for addr in battle.OTHERS:
                    h.write(g, addr, battle.GONE)
                h.write(g, h.ATTACKER + 2, units[0].record)
                for s, number in ((8, 643), (9, 297), (11, 669)):
                    x, y = TARGETS[s]
                    h.write(g, 0xFFB000 + 24 * s, bytes((y, x)) + units[number].record + b"\xff" * 4 + bytes((0, 6)) + bytes(8))
                g.wait(30)
                assert g.goto_hex(27, 34)
                g.wait(60)
                g.press("A", after=90)
                g.press("DOWN", hold=2, after=50)
                g.press("A", after=150)
                move(LEFT, FIRST)
                g.wait(40)
                move(LEFT, FIRST, click=True)
                g.wait(150)
                assert g.mem(0xFFE426, 4) == bytes.fromhex("0000d5d8"), "no choice of a target"

                def point(hx, hy):
                    """Screen point of a hex: found by the game's own cursor sprite, one hex apart is 24 x 16."""
                    cx, cy = g.cursor()
                    v = g.call("vdp_state", include="vram")
                    v = v.get("vdp", v)
                    vram, sat, link = bytes.fromhex(v["vram"]), v["sprite_table"], 0
                    for _ in range(80):
                        e = vram[sat + 8 * link:sat + 8 * link + 8]
                        if e[2] & 15 == 15 and (e[4] << 8 | e[5]) & 0x7FF == 1:
                            x, y = ((e[6] << 8 | e[7]) & 0x1FF) - 128 + 20, ((e[0] << 8 | e[1]) & 0x3FF) - 128 + 16
                            return x + 24 * (hx - cx) + 12 * ((hy & 1) - (cy & 1)), y + 16 * (hy - cy)
                        link = e[3] & 127
                        if not link:
                            break
                    raise RuntimeError("no cursor")

                at = point(*TARGETS[slot]) if zoom == "game" else None
                if at is None:                  # the zoomed map: the hex is where the choice jumps to the unit
                    if g.cursor() == TARGETS[slot]:
                        g.press("DOWN", hold=4, after=40)
                    for x, y in ((x, y) for y in range(20, 168, 8) for x in range(12, 308, 12)):
                        before = g.cursor()
                        move(x, y)
                        g.wait(16)
                        if g.cursor() == TARGETS[slot] != before:
                            at = x, y
                            break
                    assert at, "hovering never reaches the target"
                move(*at)
                g.wait(90)
                assert g.cursor() == TARGETS[slot], (g.cursor(), TARGETS[slot])
                move(5, 5, click=True)          # beside every unit: nothing may happen
                g.wait(60)
                assert g.mem(0xFFE426, 4) == bytes.fromhex("0000d5d8") and not h.in_battle(g), "a click beside the units did something"
                move(*at)
                g.wait(60)
                move(*at, click=True)
                end = g.frame() + 900
                while not h.in_battle(g):
                    assert g.frame() < end, "the click did not start the attack"
                    g.wait(2)
                shown = int.from_bytes(g.mem(0xFFCD42, 4), "big") & 0xFFFF
                assert shown == 0xB000 + 24 * slot, hex(shown)
                print(f"{zoom}: clicked unit {slot} at {TARGETS[slot]}, attacked it")
    print("OK")


if __name__ == "__main__":
    main()
