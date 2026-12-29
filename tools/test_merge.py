"""Merging two units with the mouse: a click left or right of the middle moves one vehicle over, a click on the panel ends it, the right button
gives up; the pad still does it.

    python tools/test_merge.py        needs the build of tools/build.ps1
"""
import ctypes
import os
import tempfile
import time
from pathlib import Path

import hd_battle as h
import test_extras as x
from hd_session import session

MERGE = 0x00E88C
U = ctypes.WinDLL("user32")
EACH = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
KEYS = {"LEFT": (0x25, 0x14B), "RIGHT": (0x27, 0x14D), "UP": (0x26, 0x148), "DOWN": (0x28, 0x150), "Z": (0x5A, 0x2C), "X": (0x58, 0x2D)}


def keyboard(g):
    """key(name): the messages Windows sends for a key, to the game's window; it need not have the focus."""
    found = []

    def each(w, _):
        pid = ctypes.c_ulong()
        U.GetWindowThreadProcessId(ctypes.c_void_p(w), ctypes.byref(pid))
        name = ctypes.create_unicode_buffer(64)
        U.GetClassNameW(ctypes.c_void_p(w), name, 64)
        if pid.value == g.proc.pid and name.value == "SDL_app":
            found.append(w)
        return True
    U.EnumWindows(EACH(each), None)
    assert found, "no window"

    def key(name, hold=.1, after=.5):
        vk, scan = KEYS[name]
        flags = 1 | (scan & 0xFF) << 16 | (scan >> 8) << 24
        U.PostMessageW(ctypes.c_void_p(found[0]), 0x100, ctypes.c_void_p(vk), ctypes.c_void_p(flags))
        time.sleep(hold)
        U.PostMessageW(ctypes.c_void_p(found[0]), 0x101, ctypes.c_void_p(vk), ctypes.c_void_p(flags | 0xC0000000))
        time.sleep(after)
    return key


def main():
    with tempfile.TemporaryDirectory() as folder:
        mouse, clicks = Path(folder) / "mouse.txt", 0
        mouse.write_text("-1000 -1000 0")

        def click(px, py):
            nonlocal clicks
            clicks += 1
            part = mouse.with_suffix(".new")
            part.write_text(f"{px} {py} {clicks}")
            for _ in range(200):                # the game may be reading it
                try:
                    os.replace(part, mouse)
                    return
                except PermissionError:
                    pass
            raise RuntimeError("cannot move the test mouse")

        with session(env={"AD_MOUSE_FILE": str(mouse), "SDL_VIDEODRIVER": "windows", "SDL_RENDER_DRIVER": "direct3d11"}, start="8", turbo=False) as g:
            own = [(a, u) for a, u in x.own_units(g) if u[0] < 0xFE and not u[4] & 0xB0]
            kinds = [u[2:4] for _, u in own]
            (a, u), (b, _) = [(a, u) for a, u in own if kinds.count(u[2:4]) > 1 and u[2:4] == next(k for k in kinds if kinds.count(k) > 1)][:2]
            taken = {(w[0], w[1]) for _, w in own}
            beside = next((u[0], u[1] + d) for d in (1, -1) if (u[0], u[1] + d) not in taken)
            strength = lambda: tuple(g.mem(p + 4, 1)[0] & 15 for p in (a, b))
            shown = lambda: tuple(g.mem(p + 4, 1)[0] & 15 for p in (0xFFD0A0, 0xFFD0C0))
            ended = lambda: tuple(g.mem(p + 4, 1)[0] >> 7 for p in (a, b))

            def go():                           # short presses: with 4 V-ints the first one after a turn makes two steps
                for _ in range(60):
                    cx, cy = g.cursor()
                    if (cx, cy) == (u[1], u[0]):
                        return
                    g.press("RIGHT" if cx < u[1] else "LEFT" if cx > u[1] else "DOWN" if cy < u[0] else "UP", hold=2, after=25)
                raise AssertionError(("cursor", g.cursor()))

            def begin():
                for _ in range(4):              # giving up goes back to the unit's menu
                    if g.mem(0xFFD148, 1)[0]:
                        g.press("B", after=60)
                clicks_ = clicks                # the mouse out of the way of the menu
                mouse.write_text(f"-1000 -1000 {clicks_}")
                g.wait(5)
                h.write(g, b, bytes(beside))
                for p, n in ((a, 4), (b, 5)):
                    h.write(g, p + 4, bytes([g.mem(p + 4, 1)[0] & 0x70 | n]))
                go()
                g.wait(30)
                g.press("A", after=90)
                want = next(i for i, r in enumerate(x.rows(g)) if r[1] == MERGE)
                for _ in range(40):             # the list looks at the pad every 6th V-int
                    now = g.mem(0xFFCD3B, 1)[0] + g.mem(0xFFCD39, 1)[0]
                    if now == want:
                        break
                    g.press("DOWN" if now < want else "UP", hold=3, after=20)
                g.press("A", after=120)
                g.press("A", after=260)
                assert shown() == (4, 5), shown()
            begin()                             # the unit that asked stands on the right
            click(60, 80)
            g.wait(60)
            one = shown()
            assert one == (3, 6), ("a click on the left", one)
            click(250, 120)
            g.wait(60)
            click(200, 60)
            g.wait(60)
            assert shown() == (5, 4), ("two clicks on the right", shown())
            assert strength() == (4, 5) and ended() == (0, 0), "not over yet"
            g.press("LEFT", hold=3, after=60)
            assert shown() in ((4, 5), (3, 6)), shown()
            before = shown()
            click(160, 200)
            g.wait(260)
            assert strength() == before and ended() == (1, 1), (strength(), ended())
            print("mouse: left, right, panel ends it ok")
            begin()
            g.press("RIGHT", hold=3, after=60)
            g.press("B", after=200)
            assert strength() == (4, 5) and ended() == (0, 0), "B gives up"
            print("pad: moves, B gives up ok")
            assert b"input method off" in g.log.read_bytes(), "an input method would take the letters"
            key = keyboard(g)
            begin()
            key("LEFT")
            assert shown() == (3, 6), ("key left", shown())
            key("RIGHT")
            key("RIGHT")
            assert shown() == (5, 4), ("key right", shown())
            key("X", after=2)
            assert strength() == (4, 5) and ended() == (0, 0), "X gives up"
            for _ in range(4):
                if g.mem(0xFFD148, 1)[0]:
                    g.press("B", after=60)
            # the whole way by keys: the unit's menu, down to the row, the partner, all vehicles into one unit
            go()
            key("Z", after=1)
            row = next(i for i, r in enumerate(x.rows(g)) if r[1] == MERGE)
            for _ in range(row):
                key("DOWN")
            key("Z", after=1)
            key("Z", after=3)
            for _ in range(5):
                key("RIGHT")
            assert shown() == (9, 0), ("all to the right, the unit that asked", shown())
            key("Z", after=3)
            assert g.mem(a + 4, 1)[0] & 15 == 9 and g.mem(b, 1)[0] == 0xFF, "one unit of nine"
            print("keys: arrows move, X gives up, Z takes the row and ends it, one unit of nine ok")
    print("OK")


if __name__ == "__main__":
    main()
