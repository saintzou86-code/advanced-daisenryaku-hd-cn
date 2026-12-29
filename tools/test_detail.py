"""The map's "地图细节": low is the standard, the switch changes the ground at once and is kept.

    python tools/test_detail.py [--out FOLDER]        needs the build of tools/build.ps1
"""
import argparse
import tempfile
import time
from pathlib import Path

import numpy as np
from PIL import Image

from hd_session import session
from test_pad import VIRTUAL, Pad


def look(im):
    """(grain, colour) of the field's middle."""
    a = np.asarray(im.convert("RGB")).astype(float)[60:640, 200:1400]
    g = a @ (.3, .59, .11)
    return np.abs(np.diff(g, axis=1)).mean(), np.abs(a - g[..., None]).mean()


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path)
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        out = ap.parse_args().out or folder
        out.mkdir(parents=True, exist_ok=True)
        pad = Pad(folder / "pad.txt")
        env = {"AD_TEST_PAD": str(pad.path), "AD_MENU_SHOT": str(out / "page"), **VIRTUAL}
        seen = {}
        for start in ("", "map_detail = high\n"):
            (folder / "ad-port.ini").write_text(start)
            with session(start="8", turbo=False, env=env, files=[folder / "ad-port.ini"]) as g:
                def shot(name):
                    g.wait(150)
                    g.shot(out / f"{name}.png")
                    seen[name] = look(Image.open(out / f"{name}.hd.png"))
                first, second = ("high", "low again") if start else ("low", "high again")
                shot(first)
                pad("SELECT", after=.5)
                pad(*["DOWN"] * 6, "A", after=.3)       # the page of the switches
                pad("DOWN", "DOWN", "RIGHT", after=.3)  # the third row
                pad("B", "B", after=.5)
                kept = (g.folder / "ad-port.ini").read_text(encoding="utf-8")
                assert f"map_detail = {'low' if start else 'high'}" in kept, kept
                shot(second)
                time.sleep(.2)
        for name, (grain, colour) in seen.items():
            print(f"{name:12} grain {grain:.2f} colour {colour:.2f}")
        assert seen["low"][0] < seen["high"][0] * .8 and seen["low"][1] < seen["high"][1] * .92, "low is calmer"
        for a, b in (("low", "low again"), ("high", "high again")):
            assert np.allclose(seen[a], seen[b], rtol=.02), ("the switch works at once", a)
    print("OK")


if __name__ == "__main__":
    main()
