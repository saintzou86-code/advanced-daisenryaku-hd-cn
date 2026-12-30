"""Guns raise the barrel in two steps before a distant shot, and the flash sits at the raised mouth.

    python tools/test_raise.py [case ...] [--out DIR]      a case: unit number, or e595 = the enemy fires it

Needs the build of tools/build.ps1 (AD_TEST_BUILD=folder in build/) and its art file (AD_HD_ART). The animation frame
is awaited in RAM ($FFD105), the picture is compared with the art file on the screen. --out keeps the pictures.
"""
import argparse
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from PIL import Image

import battle
from hd_session import ROOT, session

sys.path.insert(0, str(ROOT / "tools" / "hd"))
import try_style

CASES = ("594", "595", "e595", "520", "530", "611", "620", "624", "630", "631", "632")
RAILWAY = (630, 631, 632)                       # laid by $016D52, +4 of the object = 1, 2, 3
TARGETS = (17, 393, 634, 671)                   # by the weapon's four strengths: against aircraft, armour, men, ships
STEPS = ("rest", "half", "full", "shot")
WEATHER, SEASON = 0xFFCDAA, 0xFFCDAB


def target_of(kind, slot):
    rom, at = battle.ROM.read_bytes(), 0x2B1F2 + 34 * kind + 26 + 2 * slot
    weapon = 0x30D96 + 14 * int.from_bytes(rom[at:at + 2], "big")
    return next(t for t, strength in zip(TARGETS, rom[weapon + 2:weapon + 6]) if strength)


def script(kind, enemy, far, slot, shift, weather, season):
    """The gun and its target alone on row 34, the attack, and a picture for every step."""
    units, prey = battle.catalog(), target_of(kind, slot)
    gun, target = units[kind].record, units[prey].record
    ours, theirs = (target, gun) if enemy else (gun, target)
    far = 3 if enemy else far
    spotter = battle.OTHERS[0]                  # without one the enemy's gun stays silent
    out = ["WAIT 700"]
    for base, data in ((0xFFB002, ours), (0xFFB108, bytes([34, 27 + far]) + theirs), (0xFFB118, b"\0"), (WEATHER, bytes([weather, season])),
                       (0xFFA000 + 34 * 64 + 27, bytes([1] * far + [34 if prey == 671 else 1])), *(() if enemy else ((0xFFCD1E, bytes([4, 5])), (0xFFCD20, bytes([23, 29])))),
                       *((x, battle.GONE) for x in battle.OTHERS[enemy:]),
                       *(((spotter, bytes([33, 28]) + units[634].record), (spotter + 16, b"\0")) if enemy else ())):
        out += [f"WRITE_RAM8 {base + i:X} {v:X}" for i, v in enumerate(data)]
    out += [f"WAIT {60 + shift}"]
    if enemy:
        out += ["PRESS START 6", "WAIT 60", "PRESS DOWN 6", "WAIT 20", "PRESS A 6"]
    else:
        out += ["PRESS A 6", "WAIT 60", "PRESS DOWN 6", "WAIT 30", "PRESS A 6", "WAIT 90", *["PRESS DOWN 6", "WAIT 24"] * slot,
                f"WAIT_RAM8 FFCD39 {slot:X}", "PRESS A 6", "WAIT 60", "PRESS A 6"]
    out += ["WRITE_RAM8 FF0022 0", "WRITE_RAM8 FF0023 0", "WAIT 1"] * (30 if enemy else 90)   # the roll whether a long shot comes near at all
    if kind in RAILWAY:
        out += ["WAIT_RAM8 FF0110 4", "WAIT_RAM8 FFD103 68"]
        waits = ("WAIT 40", "WAIT_RAM8 FFD105 2", "WAIT_RAM8 FFD105 3", "WAIT_RAM8 FFD608 D")
    else:
        out += ["WAIT_RAM8 FF0110 4", "WAIT_RAM8 FFD103 E6", "WAIT 60"]       # $0170E6: at rest for 90 V-ints
        waits = ("WAIT 1", "WAIT_RAM8 FFD105 4", "WAIT_RAM8 FFD105 8", "WAIT_RAM8 FFD608 D")
    for step, wait in zip(STEPS, waits):
        out += [wait, "WAIT 3", f"DUMP_RAM {step}.ram", f"SCREENSHOT {step}.png", "WAIT 1"]
    return "\n".join(out + ["WAIT 5", "EXIT 0"]) + "\n"


def shoot(kind, enemy, out, weather=0, season=0):
    weapon = max(battle.catalog()[kind].weapons, key=lambda w: w.distance)
    for shift in (0, 5, 10, 15):                # in some frames the game ignores a button
        with tempfile.TemporaryDirectory(prefix="ad-raise-") as folder:
            path = Path(folder) / "raise.input"
            path.write_text(script(kind, enemy, min(4, weapon.distance), weapon.slot, shift, weather, season), encoding="ascii")
            with session(boot=[], env={"AD_START": "0", "AD_CREW": "0", "AD_RECOIL": "0"}, script=path) as g:
                end = time.monotonic() + (120 if enemy else 60)
                while g.proc.poll() is None and time.monotonic() < end:
                    time.sleep(.1)
                if g.proc.poll() is None:
                    g.proc.terminate()
                    g.proc.wait()
                if (g.folder / "shot.hd.png").exists():
                    for p in (*g.folder.glob("*.png"), *g.folder.glob("*.ram")):
                        shutil.copy(p, out / p.name)
                    return
    raise AssertionError(f"{kind}: no distant shot")


def drawn(folder, step, whole=0):
    """Where the first gun stands: middle and foot in the HD picture, does it stand left; its picture is `pixels`."""
    m, pixels = (folder / f"{step}.ram").read_bytes(), np.asarray(Image.open(folder / f"{step}.hd.png").convert("RGB")).astype(int)
    if whole:                                   # a railway gun is one picture in a fixed place (draw_whole)
        assert m[0xCDC5], "a distant fight"
        gone = int.from_bytes(m[0xD110:0xD112], "big") - int.from_bytes((folder / "rest.ram").read_bytes()[0xD110:0xD112], "big")      # with the camera
        return pixels, 1280 - 24 - whole // 2 + (pixels.shape[1] - 1280) // 2 + 4 * gone, 608, False
    word = lambda a: int.from_bytes(m[a:a + 2], "big", signed=True) - 128
    mean = [np.mean([word(o + 16) for o in range(b, b + 640, 64) if any(m[o:o + 4])] or [9999]) for b in (0xD100, 0xD380)]
    left = mean[0] < mean[1] if mean[1] < 9999 else mean[0] < 160
    assert m[0xD105] & 3 == 0 and m[0xCDC5], "a distant fight, the first gun in front"
    return pixels, word(0xD110) * 4 + (20 if left else -20) + (pixels.shape[1] - 1280) // 2, word(0xD114) * 4 + 2, left


def shown(pixels, x, foot, left, im, wipe=False):
    """Share of the picture's own pixels found on the screen; wipe: blackens them there."""
    a = np.asarray(im.convert("RGBA")).astype(int)
    a = a[:, ::-1] if left else a
    solid = a[..., 3] > 250
    solid[-12:] = False                         # grass
    x -= a.shape[1] // 2
    edge = (pixels.shape[1] + 1280) // 2 - x    # the frame beside the field hides the rest
    if edge < a.shape[1]:
        a, solid = a[:, :edge], solid[:, :edge]
    screen = pixels[foot - len(a):foot, x:x + a.shape[1]]
    same = np.abs(screen - a[..., :3]).max(-1) <= 10
    if wipe:
        screen[same & solid] = 0
    return same[solid].mean()


def mouth(im, rest):
    """(x from the front, height above the foot) of a raised barrel."""
    a, r = (np.asarray(i.convert("RGBA"))[..., 3] for i in (im, rest))
    m = a > 140
    m[len(a) - len(r):] &= r <= 40
    x = np.nonzero(m.any(0))[0][0]
    return x, len(a) - np.nonzero(m[:, x:x + 4])[0].mean()


def check(case, art, out, weather, season):
    kind, enemy = int(case.lstrip("e")), case[0] == "e"
    shoot(kind, enemy, out, weather, season)
    poses = [art[f"u{kind}_r0_{f}"] for f in (0, 4, 5)]
    whole = poses[0].width if kind in RAILWAY else 0
    if weather < 2:
        for step, want in zip(STEPS, range(3)):
            pixels, x, foot, left = drawn(out, step, whole)
            found = [shown(pixels, x, foot, left, im) for im in poses]
            assert found[want] > .97 and max(found[:want] + found[want + 1:]) < found[want], (case, step, found)
    half, full = (mouth(im, poses[0]) for im in poses[1:])
    assert full[1] > half[1] + 2, (case, half, full)
    pixels, x, foot, left = drawn(out, "shot", whole)
    if weather < 2:                             # the camera is moving, the picture one V-int behind the RAM
        x += max(range(-64, 65, 4), key=lambda d: shown(pixels, x + d, foot, left, poses[2]))
        assert shown(pixels, x, foot, left, poses[2], wipe=True) > .8, (case, "not raised at the shot")
    ahead = poses[0].width // 2 - full[0]
    x, y = round(x + ahead * (1 if left else -1)), round(foot - full[1])
    r, g, b = (pixels[y - 45:y + 45, max(x - 70, 0):x + 70].transpose(2, 0, 1))
    hot = (r > 235) & (g > 200) & (b > 120) & (r - b > 15)
    hot[:33] = hot[58:] = False                 # the flame itself, not the roofs and barrels it lights up
    ys, xs = np.nonzero(hot & (hot.sum(0) > 4))
    assert len(xs) > 60, (case, "no flash at the raised mouth")
    way = (xs - (x - max(x - 70, 0))) * (1 if left else -1)          # forward of the mouth
    root = way.min()
    off = ys[way < root + 8].mean() - 45
    assert (-20 if kind in RAILWAY else -10) <= root <= 16 and abs(off) < 8, (case, "flash", root, off)
    print(f"{case}: rest, half, full on the {'left' if left else 'right'}, mouth {full[1]:.0f} above the foot; flash begins {root} px ahead, {off:+.0f} px down ok", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cases", nargs="*", default=CASES)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--weather", type=int, default=0)
    ap.add_argument("--season", type=int, default=0)
    args = ap.parse_args()
    art = try_style.read(os.environ.get("AD_HD_ART", ROOT / "build" / "hd" / "art.bin"))
    with tempfile.TemporaryDirectory(prefix="ad-raise-") as folder:
        for case in args.cases:
            out = (args.out or Path(folder)) / case
            out.mkdir(parents=True, exist_ok=True)
            check(case, art, out, args.weather, args.season)
    print("OK")


if __name__ == "__main__":
    main()
