"""The controller, a virtual one: the game's buttons, the port's actions, the menu and its page "手柄设置".

    python tools/test_pad.py [--out DIR]      needs the build of tools/build.ps1 (AD_TEST_BUILD=folder in build/)
"""
import argparse
import tempfile
import time
from pathlib import Path

from hd_session import session
from test_extras import own_units

BUTTONS = {n: 1 << i for i, n in enumerate(("A", "B", "X", "Y", "SELECT", "GUIDE", "START", "L3", "R3", "LB", "RB", "UP", "DOWN", "LEFT", "RIGHT"))}
AXES = ("LX", "LY", "RX", "RY", "LT", "RT")
REST = [0, 0, 0, 0, -32768, -32768]
# only the virtual pad, not the one that is plugged in
VIRTUAL = dict.fromkeys(("SDL_JOYSTICK_HIDAPI", "SDL_XINPUT_ENABLED", "SDL_DIRECTINPUT_ENABLED", "SDL_JOYSTICK_RAWINPUT", "SDL_JOYSTICK_WGI"), "0")
VIRTUAL["SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS"] = "1"


class Pad:
    def __init__(self, path):
        self.path = path
        self.set()

    def set(self, *names):
        axes, bits = list(REST), 0
        for n in names:
            if n[-1] in "+-":
                axes[AXES.index(n[:-1])] = 32767 if n[-1] == "+" else -32768
            else:
                bits |= BUTTONS[n]
        new = self.path.with_suffix(".new")
        new.write_text(f"{bits:x} " + " ".join(map(str, axes)))
        for _ in range(50):
            try:
                new.replace(self.path)          # the game may be reading it
                return
            except PermissionError:
                time.sleep(.005)
        raise RuntimeError("the pad's file is locked")

    def __call__(self, *names, hold=.12, after=.15):
        for n in names:
            self.set(n)
            time.sleep(hold)
            self.set()
            time.sleep(after)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path)
    out = ap.parse_args().out or Path(tempfile.mkdtemp())
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("page*.bmp"):
        old.unlink()
    pad = Pad(out / "pad.txt")
    env = {"SDL_VIDEODRIVER": "windows", "SDL_RENDER_DRIVER": "direct3d11", "AD_MENU_SHOT": str(out / "page"),
           "AD_TEST_PAD": str(pad.path), **VIRTUAL}
    with session(turbo=False, env=env) as g:
        g.sock.settimeout(60)
        port = lambda: (g.folder / "ad-port.ini").read_text(encoding="utf-8") if (g.folder / "ad-port.ini").exists() else ""
        said = lambda t: g.log.read_text(encoding="utf-8", errors="replace").count(t)
        frame = lambda: g.call("ping").get("frame", 0)

        def running():
            f = frame()
            time.sleep(.3)
            return frame() > f + 5
        time.sleep(.5)
        assert said("[gamepad] P1: ") == 1, "no pad"
        # the game: d-pad and stick move the cursor, A opens the unit's menu, B closes it, X the map menu
        unit = next(u for _, u in own_units(g) if u[0] < 0xFE and not u[4] & 0xB0)
        assert g.goto_hex(unit[1], unit[0])
        time.sleep(.5)
        opened = lambda: g.mem(0xFFD148, 1)[0]
        pad("A", after=.8)
        assert opened(), "A opens the unit's menu"
        pad("B", after=.8)
        assert not opened(), "B closes it"
        pad("X", after=1)
        g.shot(out / "map-menu.png")
        pad("B", after=1)
        at = g.cursor()
        pad("RIGHT", after=.4)
        right = g.cursor()
        assert right != at, "d-pad"
        pad("LX-", after=.4)
        assert g.cursor() != right, "left stick"
        print("game: d-pad, stick, A, B ok")
        # the port's actions
        pad("L3", after=1)
        assert (g.folder / "quick1.state").exists(), "L3 saves"
        pad("RB", after=.4)
        assert "quick_slot = 2" in port(), "RB: next slot"
        pad("LB", after=.5)
        zoom = [l for l in port().splitlines() if l.startswith("hd_zoom")]
        assert zoom, "LB: size of the map"
        pad("LT+", after=.4)
        assert said("速度 2x") == 1
        pad(*["LT+"] * 4, hold=.4, after=.3)          # held longer than .2 s: "unlimited" looks at the pad five times a second
        assert said("速度 1x") == 1
        f, start = frame(), time.time()
        pad.set("RT+")
        time.sleep(1)
        pad.set()
        rate = (frame() - f) / (time.time() - start) / 60
        assert rate > 2, f"RT: {rate:.1f}x"          # up to 8 as set, here what the PC manages: 2.3 to 4.0 from run to run, also with the 0.1.1 build
        pad("Y", after=.6)
        assert said("全自动") >= 1, "Y: automation"
        print(f"actions: save, slot, map, speed, automation, hold {rate:.1f}x ok")
        # Select opens and closes the menu; the stick moves in it
        assert running()
        pages = lambda: len(list(out.glob("page*.bmp")))      # an open menu does not answer calls
        before = pages()
        pad("SELECT", after=.4)
        assert pages() == before + 1, "SELECT opens the menu"
        pad("SELECT", after=.5)
        assert running(), "SELECT closes it"
        pad("SELECT", after=.4)
        pad("DOWN", "DOWN", "DOWN", "LY+", "LY+", "A", after=.2)       # page of the controller
        pad("DOWN", "DOWN", "DOWN", "DOWN", "A", after=.2)              # confirm: another button
        pad("B", after=.2)                                                # taken by cancel: they change places
        pad("RIGHT", "A", after=.2)                                       # second column, fifth row: slot
        pad("RY-", after=.2)
        pad("DOWN", "A", after=.2)                                        # automation: gives up
        pad("SELECT", after=.2)
        pad("SELECT", after=.6)
        assert running()
        settings = (g.folder / "settings.ini").read_text()
        assert "pad.A = button:1" in settings and "pad.B = button:0" in settings, "A and B have changed places"
        assert "pad_slot = axis:3:-" in port() and "pad_auto" not in port(), port()
        pad("RY-", after=.4)
        assert "quick_slot = 3" in port(), "right stick: next slot"
        assert g.goto_hex(unit[1], unit[0])
        time.sleep(.5)
        pad("B", after=.8)
        assert opened(), "B confirms now"
        pad("A", after=.8)
        assert not opened()
        print("page: button changed, exchanged, axis given, given up ok")
        pad("SELECT", after=.4)
        pad("DOWN", "DOWN", "DOWN", "DOWN", "DOWN", "A", "UP", "A", after=.2)     # standard layout
        pad("SELECT", after=.6)
        settings = (g.folder / "settings.ini").read_text()
        assert "pad.A = button:0" in settings and "pad.B = button:1" in settings and "pad.C = button:2" in settings
        assert "pad_slot = button:10" in port()
        print("page: standard layout ok")
    print("pages in", out)


if __name__ == "__main__":
    main()
    print("OK")
