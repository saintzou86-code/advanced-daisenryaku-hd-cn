"""The unit list (map menu, second page): every type's name looks the same on a blue row and on a black one.

    python tools/test_list.py [--every N] [--out DIR]     needs the build of tools/build.ps1 (AD_TEST_BUILD=folder in build/)

Blue rows use a second copy of the font; the program must find the names in both.
"""
import argparse
import tempfile
from pathlib import Path

from PIL import Image

import hd_battle as h
from hd_session import session
from test_extras import own_units, pick
from test_hangar import TANK, record

LIST = 0x105FE
ROWS, TOP, LEFT, CELL = 17, 4, 9, 32            # rows of the list, its first cell on the screen, HD pixels per cell


def names(picture):
    """The letters of the name column, row by row."""
    im = Image.open(picture).convert("L")
    x0 = (im.width - 1280) // 2 + LEFT * CELL
    out = []
    for r in range(ROWS):
        cell = im.crop((x0, (TOP + r) * CELL, x0 + 8 * CELL, (TOP + r + 1) * CELL))
        out.append(cell.point(lambda v: 255 if v > 150 else 0).tobytes())
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--every", type=int, default=1, help="only every Nth type")
    ap.add_argument("--out", type=Path)
    args = ap.parse_args()
    out = args.out or Path(tempfile.mkdtemp())
    out.mkdir(parents=True, exist_ok=True)
    wrong, checked = [], 0
    with session(start="5") as g:
        units = [a for a, _ in own_units(g)]
        assert len(units) >= ROWS, len(units)
        at = [tuple(g.mem(a, 2)[::-1]) for a in units]
        types = list(range(0, 690, args.every))
        for n in range(0, len(types), 8):
            group = [t for t in types[n:n + 8] for _ in (0, 1)]
            for i, a in enumerate(units):
                h.write(g, a, record(at[i % 4], ([TANK] + group)[i], fuel=20) if i <= len(group) else b"\xff" + bytes(23))
            g.press("C", after=60)
            g.press("C", after=60)
            pick(g, LIST, 150)
            count = int.from_bytes(g.mem(0xFFEC00, 2), "big")
            listed = [int.from_bytes(g.mem(0xFF0000 | int.from_bytes(g.mem(0xFFEC04 + 6 * i + 4, 2), "big") + 2, 2), "big") for i in range(min(count, ROWS))]
            g.shot(out / "list.png")
            rows = names(out / "list.hd.png")
            for r in range(1, len(listed) - 1):
                if listed[r] == listed[r + 1]:
                    checked += 1
                    if rows[r] != rows[r + 1]:
                        wrong.append(listed[r])
                        (out / "list.hd.png").replace(out / f"wrong{listed[r]}.png") if len(wrong) < 4 else None
                        if len(wrong) < 4:
                            g.shot(out / "list.png")
            for _ in range(3):
                g.press("B", after=60)
    print(checked, "names compared, different:", sorted(set(wrong)))
    assert checked and not wrong
    print("OK")


if __name__ == "__main__":
    main()
