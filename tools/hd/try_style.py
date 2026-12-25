"""Try one part of the style without building everything: reads a finished legacy art file, applies the parts asked for.

    python tools/hd/try_style.py --parts style_icons [--base build/hd/art-legacy.bin] [--out build/hd/art-try.bin]

The base is made by `build_art.py --legacy --out build/hd/art-legacy.bin`. Without --parts: all of them.
"""
import argparse
import importlib
import struct
from pathlib import Path

import numpy as np
from PIL import Image

import style

ROOT = Path(__file__).resolve().parents[2]


def read(path):
    data = Path(path).read_bytes()
    out = {}
    for i in range(struct.unpack_from("<I", data, 8)[0]):
        name, w, h, o = struct.unpack_from("<24sIII", data, 12 + 36 * i)
        a = np.frombuffer(data, np.uint8, w * h * 4, o).reshape(h, w, 4)[..., [2, 1, 0, 3]]
        out[name.split(b"\0")[0].decode()] = Image.fromarray(a.copy())
    return out


def write(path, images):
    offset = 12 + 36 * len(images)
    with open(path, "wb") as f:
        f.write(b"ADHDART1" + struct.pack("<I", len(images)))
        for name, im in images.items():
            f.write(struct.pack("<24sIII", name.encode(), im.width, im.height, offset))
            offset += im.width * im.height * 4
        for im in images.values():
            f.write(np.asarray(im.convert("RGBA"))[..., [2, 1, 0, 3]].tobytes())


def load(name):
    return Image.open(ROOT / "art" / "hd" / f"{name}.png")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--parts", nargs="*", default=style.PARTS)
    ap.add_argument("--base", type=Path, default=ROOT / "build" / "hd" / "art-legacy.bin")
    ap.add_argument("--out", type=Path, default=ROOT / "build" / "hd" / "art-try.bin")
    args = ap.parse_args()
    images = read(args.base)
    for part in args.parts:
        importlib.import_module(part).apply(images, load)
    write(args.out, images)
    print(args.out, len(images), "pictures")
