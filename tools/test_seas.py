"""Rough sea, ice and harbour: their backdrops are packed data, and damaged ones once ended the game.

    python tools/test_seas.py          (AD_HD_ART: another art file)

Checks the data, then lets two destroyers fight in each (only ships bring the harbour's water up); the game must still answer.
"""
import os
import sys
from pathlib import Path

import numpy as np
from PIL import Image

import hd_battle
from hd_session import ROM, ROOT, session

sys.path.insert(0, str(ROOT / "tools" / "hd"))
import try_style

ROM_TERRAIN = 0x2AB3A                           # 12 bytes per code of the map: 6 seasons x (class, name)
SHIP, WINTER = 671, 5
# name, terrain name wanted (ad_ground_name), season, weather
CASES = (("fair", 0x28, None, None), ("rough", 0x28, None, 3), ("ice", 0x29, WINTER, None), ("harbour", None, None, None))


def code_of(wanted, season):
    """A map code that has this name in this season; None: a harbour."""
    rom = ROM.read_bytes()
    for code in range(0x45):
        n = rom[ROM_TERRAIN + 12 * code + 2 * season + 1]
        if n == wanted or (wanted is None and 0x2A <= n <= 0x3B):
            return code
    raise SystemExit(f"no terrain {wanted} in season {season}")


def main():
    bad, out = 0, ROOT / "build" / "tmp" / "seas_test"
    out.mkdir(parents=True, exist_ok=True)
    art = try_style.read(os.environ.get("AD_HD_ART", ROOT / "build" / "hd" / "art.bin"))
    for name in ("sea_rough", "sea_ice", "sea_harbour"):
        b = np.asarray(art[name].convert("RGBA"))[..., [2, 1, 0, 3]].tobytes()
        top = int.from_bytes(b[:4], "little")
        ok = 300 < top < 450 and 4 + (728 - top) * 1280 * 3 <= len(b)
        bad += not ok
        print(name, "first row", top, "ok" if ok else "DAMAGED", flush=True)
    for name, wanted, season, weather in CASES:
        try:
            with session(turbo=False) as g:
                g.sock.settimeout(40)
                now = g.mem(0xFFCDAB, 1)[0] if season is None else season

                def setup(g):
                    hd_battle.write(g, 0xFFCDAB, bytes((now,)))
                press = g.press

                def last_press(button, hold=6, after=30):
                    if after == 2 and weather is not None:              # nobody can attack in a storm: it breaks with the order given
                        hd_battle.write(g, 0xFFCDAA, bytes((weather,)))
                    press(button, hold, after)
                g.press = last_press
                hd_battle.begin(g, SHIP, SHIP, terrain=code_of(wanted, now), setup=setup)
                g.wait(60)
                shot = out / f"{name.replace(' ', '_')}.png"
                g.shot(shot)
                a = np.asarray(Image.open(shot.with_name(shot.stem + ".hd.png")).convert("RGB")).astype(float)
                print(name, "runs;", g.log.read_text(encoding="utf-8", errors="replace").split("HD battle: ")[-1].splitlines()[0], "; colour", a[300:750].mean((0, 1)).round().tolist(), flush=True)
        except Exception as e:
            bad += 1
            print(name, "FAILED:", type(e).__name__, str(e)[:80], flush=True)
    print("OK" if not bad else f"FAILED: {bad}")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
