"""Pictures of a test map with all kinds of terrain in every season (docs/notes/hd-art.md, "Terrain").

    python tools/show_terrain.py --out DIR [--original]
"""
import argparse
from pathlib import Path

from PIL import Image

import hd_battle as h
from hd_session import session

# Codes on the 16x14 hexes of scenario 0, X 23-38, Y 25-38.
MAP = """
01 07 01 01 03 01 01 22 22 22 41 01 05 05 05 01
01 07 01 01 03 01 22 22 22 22 41 05 05 05 05 01
03 2c 03 03 03 01 22 24 22 22 22 05 05 05 01 01
01 07 01 01 2c 07 07 22 22 22 22 01 01 2f 2f 2f
01 07 07 07 07 01 01 01 22 22 2d 01 2f 2f 2f 01
36 36 36 36 36 36 36 36 3a 22 22 01 01 40 40 01
01 01 01 37 01 01 01 01 01 22 22 01 40 40 40 01
42 42 42 37 42 42 42 01 12 01 22 22 01 01 06 06
01 09 03 39 07 07 01 2e 01 11 01 22 22 06 06 06
04 04 01 37 01 07 07 01 01 01 1a 01 3f 3f 01 01
04 04 04 37 01 01 07 02 02 01 30 01 3f 3f 3f 01
01 01 01 38 01 31 03 03 02 02 34 33 01 01 00 00
01 43 01 37 01 07 01 01 02 01 35 22 3d 01 00 00
01 01 01 37 01 07 07 01 01 01 22 22 3e 01 00 00
"""


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--original", action="store_true")
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    with session(env={"AD_HD_ART": "none"} if args.original else None, turbo=False) as g:
        for n in range(256):                    # no units, no fog
            if n:
                h.write(g, 0xFFB000 + 24 * n, b"\xff")
        for y, row in enumerate(MAP.split("\n")[1:-1]):
            h.write(g, 0xFFA000 + (25 + y) * 64 + 23, bytes(int(c, 16) for c in row.split()))
        for season in range(6):
            h.write(g, 0xFFCDAB, bytes([season]))
            parts = []
            for y in (26, 38):
                g.goto_hex(30, y)
                h.write(g, 0xFF7000, b"\x41" * 4096)
                g.wait(40)
                g.shot(args.out / "part.png")
                parts.append(Image.open(args.out / "part.hd.png").convert("RGB").crop((0, 32, 1592, 672)))
                (args.out / "part.hd.png").unlink()
            both = Image.new("RGB", (1592, 1280))
            both.paste(parts[0], (0, 0))
            both.paste(parts[1], (0, 640))
            both.save(args.out / f"season{season}.png")
    (args.out / "part.png").unlink()


if __name__ == "__main__":
    main()
