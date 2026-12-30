"""Fire, recoil and flight of the battles (ad_fx.c): python tools/test_effects.py [--out DIR]

Distant fight (520 at a tank): the ground rushes by while the rounds fly and is the first picture again at the end; nothing burns before the
targets are in sight; then there is fire. Near fight (tank at tank): the firing tank is thrown back and comes home.
"""
import argparse
import sys
import tempfile
import time
from pathlib import Path

import numpy as np
from PIL import Image

import test_raise
from hd_session import session

COUNT, STEP = 100, 4


def pictures(kind, far, out, slot=0):
    for shift in (0, 5, 10, 15):                # in some frames the game ignores a button
        text = test_raise.script(kind, False, far, slot, shift, 0, 0)
        text = text[:text.index("WAIT_RAM8 FF0110 4")] + "WAIT_RAM8 FF0110 4\nWAIT 50\n" + "".join(
            f"WAIT {STEP}\nDUMP_RAM {i:02}.ram\nSCREENSHOT {i:02}.png\n" for i in range(COUNT)) + "WAIT 5\nEXIT 0\n"
        with tempfile.TemporaryDirectory(prefix="ad-effects-", ignore_cleanup_errors=True) as folder:
            path = Path(folder) / "e.input"
            path.write_text(text, encoding="ascii")
            with session(boot=[], env={"AD_START": "0", "AD_CREW": "0"}, script=path) as g:
                end = time.monotonic() + 120
                while g.proc.poll() is None and time.monotonic() < end:
                    time.sleep(.1)
                if g.proc.poll() is None:
                    g.proc.terminate()
                    g.proc.wait()
                files = sorted(g.folder.glob("??.hd.png"))
                if len(files) < COUNT:
                    continue
                got = []
                for f in files:
                    im = Image.open(f).convert("RGB")
                    left = (im.width - 1280) // 2
                    im = im.crop((left, 0, left + 1280, 728))
                    if out:
                        im.save(out / f"{kind}_{f.name[:2]}.png")
                    got.append((np.asarray(im).astype(int), (g.folder / (f.name[:2] + ".ram")).read_bytes()))
                return got
    raise AssertionError(f"{kind}: no battle")


def fire(a):
    """Share of the ground that burns."""
    g = a[330:]
    return float(((g[..., 0] > 200) & (g[..., 0] > g[..., 2] * 2.2) & (g[..., 1] < g[..., 0] * .92)).mean())


def word(m, at):
    return int.from_bytes(m[at:at + 2], "big", signed=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    if args.out:
        args.out.mkdir(parents=True, exist_ok=True)
    bad = []

    def check(what, ok, value=""):
        print(("ok     " if ok else "FAILED ") + what, value, flush=True)
        if not ok:
            bad.append(what)
    far = pictures(520, 4, args.out)
    place = [word(m, 0xD110) if m[0x0110] == 4 and any(m[0xD100:0xD104]) else 9999 for _, m in far]
    gone = [p - min(place) for p in place]                      # the guns have driven in; then the camera leaves them behind
    before = max(i for i in range(COUNT) if gone[i] == 0)
    fly = [i for i in range(1, COUNT) if 60 < gone[i] < 560 and gone[i] > gone[i - 1]]
    check("the rounds fly for some pictures", len(fly) > 8, len(fly))
    strip = [far[i][0][600:700, 200:1080].mean((0, 2)) for i in range(COUNT)]
    moved = [float(np.abs(strip[i] - strip[i - 1]).mean()) for i in fly]
    check("the ground rushes by", min(moved) > .8, f"{min(moved):.1f} .. {max(moved):.1f}")
    early = [fire(far[i][0]) for i in fly if word(far[i][1], 0xD390) - 128 < -60]
    check("nothing burns on the way", len(early) > 5 and max(early) < .001, f"{max(early):.4f}")
    check("the targets burn", max(fire(a) for a, _ in far) > .004, f"{max(fire(a) for a, _ in far):.4f}")
    there = [i for i in range(COUNT) if far[i][1][0x0110] == 4 and 620 <= gone[i] <= 660]
    a, b = far[before][0][430:560, 480:640], far[there[-1]][0][430:560, 480:640]     # between the two sides: grass
    check("the ground is the first one again", len(there) > 3 and float(np.abs(a - b).mean()) < 1, f"{float(np.abs(a - b).mean()):.2f}")
    near = [(p, m) for p, m in pictures(369, 1, args.out) if m[0x0110] == 4]
    # the first tank of the attacker: its picture moves although its object rests ($017564 waiting, before that $016C16 halting)
    rest = [i for i, (_, m) in enumerate(near) if any(m[0xD100:0xD104]) and abs(word(m, 0xD110) - word(near[-1][1], 0xD110)) <= 1]
    x = (word(near[rest[0]][1], 0xD110) - 128) * 4
    hull = [near[i][0][655:690, max(0, x - 60):min(1280, x + 90)] for i in rest]            # wheels: no flash, no smoke there
    where = []
    for p in hull:                                              # how far to the right it stands of its place at the end
        where.append(min(range(-4, 17), key=lambda d: float(np.abs(p[:, 20:-20] - hull[-1][:, 20 - d:hull[-1].shape[1] - 20 - d]).mean())))
    check("the tank recoils and comes home", len(rest) > 10 and max(where) >= 5 and where[0] == where[-1] == 0, f"{where}")
    print("OK" if not bad else f"FAILED: {len(bad)}")
    sys.exit(bool(bad))


if __name__ == "__main__":
    main()
