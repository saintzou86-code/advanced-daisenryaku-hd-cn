"""The weapon menu below the map follows the mouse: hovering row n selects weapon n, a click takes it.

    python tools/test_mouse_weapons.py        needs the build of tools/build.ps1
"""
import os
import tempfile
from pathlib import Path

import battle
import hd_battle as h
from hd_session import session

LEFT = 125                                      # inside the weapon's name, 320x224 screen
ROWS = [180, 188, 196, 204]


def main():
    with tempfile.TemporaryDirectory() as folder:
        mouse, clicks = Path(folder) / "mouse.txt", 0
        mouse.write_text("-1000 -1000 0")

        def move(x, y, click=False):
            nonlocal clicks
            clicks += click
            part = mouse.with_suffix(".new")
            part.write_text(f"{x} {y} {clicks}")
            for _ in range(200):                # the game may be reading it
                try:
                    os.replace(part, mouse)
                    return
                except PermissionError:
                    pass
            raise RuntimeError("cannot move the test mouse")

        with session(env={"AD_MOUSE_FILE": str(mouse)}, turbo=False) as g:
            tank, horse = battle.catalog()[305], battle.catalog()[669]
            h.write(g, h.ATTACKER + 2, tank.record)
            h.write(g, h.DEFENDER + 1, bytes([28]) + horse.record)
            h.write(g, h.DEFENDER + 16, b"\0")
            assert g.goto_hex(27, 34)
            g.wait(60)
            g.press("A", after=180)
            g.press("DOWN", hold=2, after=50)
            g.press("A", after=250)
            for row in (1, 0, 3, 2, 1):
                move(LEFT, ROWS[row])
                g.wait(40)
                at = g.mem(0xFFCD39, 1)[0]
                print("row", row, "->", at)
                assert at == row
            ammo = g.mem(h.ATTACKER + 6, 4)
            move(LEFT, ROWS[1], click=True)     # opens the target question, as A does
            g.wait(200)
            g.press("A", after=2)
            end = g.frame() + 900
            while not h.in_battle(g):
                assert g.frame() < end, "the click did not take the weapon"
            g.wait(400)
            now = g.mem(h.ATTACKER + 6, 4)
            print("ammunition", ammo.hex(" "), "->", now.hex(" "))
            assert now[1] < ammo[1] and now[0] == ammo[0], "another weapon was fired"
    print("OK")


if __name__ == "__main__":
    main()
