"""The Esc menu in a real window: every page, a saved and a loaded state, a changed key, restart, quit.

    python tools/test_menu.py [--out DIR]     opens a window without focus; keys are posted to it alone
"""
import argparse
import ctypes
import tempfile
import time
from ctypes import wintypes
from pathlib import Path

from hd_session import session
from test_extras import own_units
from test_hangar import record

U = ctypes.windll.user32
VK = dict(ESC=(0x1B, 1), ENTER=(0x0D, 28), UP=(0x26, 72 | 256), DOWN=(0x28, 80 | 256), LEFT=(0x25, 75 | 256),
          RIGHT=(0x27, 77 | 256), Q=(0x51, 16), F3=(0x72, 61), F4=(0x73, 62), F5=(0x74, 63), F7=(0x76, 65), Z=(0x5A, 44), TAB=(0x09, 15))


def window(pid):
    found = []

    @ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
    def each(h, _):
        p = wintypes.DWORD()
        U.GetWindowThreadProcessId(h, ctypes.byref(p))
        if p.value == pid and U.IsWindowVisible(h):
            found.append(h)
        return True
    U.EnumWindows(each, 0)
    return found[0]


class Keys:
    def __init__(self, g):
        self.h = window(g.proc.pid)

    def __call__(self, *names, hold=.08, after=.12):
        for n in names:
            vk, scan = VK[n]
            lp = 1 | (scan & 255) << 16 | (0x1000000 if scan & 256 else 0)
            U.PostMessageW(self.h, 0x100, vk, lp)
            time.sleep(hold)
            U.PostMessageW(self.h, 0x101, vk, lp | 0xC0000000)
            time.sleep(after)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path)
    out = ap.parse_args().out or Path(tempfile.mkdtemp())
    out.mkdir(parents=True, exist_ok=True)
    env = {"SDL_VIDEODRIVER": "windows", "SDL_RENDER_DRIVER": "direct3d11", "AD_MENU_SHOT": str(out / "page")}
    with session(turbo=False, env=env) as g:
        key = Keys(g)
        cursor = g.cursor()

        def running():
            f = g.call("ping").get("frame", 0)
            time.sleep(.3)
            return g.call("ping").get("frame", 0) > f + 5

        g.sock.settimeout(60)
        key("ESC")
        key("DOWN", "ENTER", "ENTER")                       # save, slot 1
        key("ESC", "DOWN", "DOWN", "DOWN", "ENTER")         # keys
        key("DOWN", "DOWN", "DOWN", "DOWN", "ENTER", "Q")   # A = Q
        key("ESC", "DOWN", "DOWN", "ENTER", "RIGHT", "RIGHT")       # switches: art off and on
        key("ESC", "UP", "UP", "UP", "RIGHT", "LEFT")       # speed there and back
        key("ESC", after=.6)
        assert running(), "the game goes on after the menu"
        assert (g.folder / "quick1.state").exists() and (g.folder / "quick1.bmp").exists()
        assert "key.A = 20" in (g.folder / "settings.ini").read_text(), "A is on Q"
        print("saved, key changed")
        g.goto_hex(30, 30)
        assert g.cursor() != cursor
        key("ESC", "DOWN", "DOWN", "ENTER", "ENTER", after=.4)
        time.sleep(.6)
        assert g.cursor() == cursor and running(), "state 1 is back"
        print("loaded from the menu")
        g.goto_hex(30, 30)
        key("F7", after=.6)
        assert g.cursor() == cursor and running()
        print("loaded with F7")
        key(*["F4"] * 9, "F5", after=.3)
        time.sleep(.6)
        assert (g.folder / "quick10.state").exists() and "quick_slot = 10" in (g.folder / "ad-port.ini").read_text()
        key("F4", after=.3)
        assert "quick_slot = 1\n" in (g.folder / "ad-port.ini").read_text(), "after 10 comes 1"
        print("F4 steps through ten slots")
        army = 0xFF0000 | int.from_bytes(g.mem(0xFFCC12, 2), "big")
        said = lambda t: g.log.read_text(encoding="utf-8", errors="replace").count(t)
        g.call("write_memory", addr=hex(army + 0x18), hex="00")
        key("F3", after=.5)
        assert said("没有打开任何项目") == 1 and running()
        unit = next(a for a, u in own_units(g) if u[0] < 0xFE and not u[4] & 0xB0)
        y, x = g.mem(unit, 2)
        g.call("write_memory", addr=hex(unit), hex=record((x, y), 296, strength=9, fuel=11).hex())
        g.call("write_memory", addr=hex(0xFFA000 + 64 * y + x), hex="09")
        g.call("write_memory", addr=hex(army + 0x18), hex="02")
        key("F3", after=6)
        print("automation:", said("全自动执行"), "started, unit", g.mem(unit, 24).hex())
        assert g.mem(unit + 5, 1)[0] > 11 and running(), "F3: supply all"
        print("F3 runs the automation")
        f = g.frame()
        key("TAB", hold=1.0)
        n = g.frame() - f
        assert n > 200, f"Tab: {n} frames in a second"
        print("Tab runs", n, "frames in 1.1 s")
        key("ESC", "UP", "UP", "ENTER", "DOWN", "ENTER", after=.3)
        time.sleep(3)
        g.shot(out / "restarted.png")
        assert running() and g.mem(0xFFCC10, 4) == bytes(4), "back at the title menu"
        print("restarted")
        key("ESC", "UP", "ENTER", "DOWN")
        vk, scan = VK["ENTER"]
        U.PostMessageW(key.h, 0x100, vk, 1 | scan << 16)
        g.proc.wait(timeout=8)
        print("quit, code", g.proc.returncode)
        print(*[line for line in g.log.read_text(errors="replace").splitlines() if "[ADS]" in line][-5:], sep="\n")
    print("pages in", out)


if __name__ == "__main__":
    main()
