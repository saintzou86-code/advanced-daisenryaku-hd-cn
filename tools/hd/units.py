"""Units cut out of the painted sheets in art/hd/units (docs/notes/hd-art.md, "Units").

SHEETS lists what stands on every sheet, row by row. A number is the unit's index in the ROM's type
table, the length in metres sets its size in battle. A sheet may bring its list as <sheet>.json
instead ([{"units": [..], "metres": ..}, ..]). A sheet's subjects are found as separate things
on the transparent ground, not by cutting a grid: some reach over the middle line.
"""
import hashlib
import importlib
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image

UNITS = Path(__file__).resolve().parents[2] / "art" / "hd" / "units"

# sheet: ((unit numbers that share the picture), length in metres), left to right, top to bottom
SHEETS = {
    "ger-tanks": [((297,), 4.42), ((300,), 4.81), ((301,), 4.65), ((306,), 4.61), ((352,), 5.38), ((358,), 5.92)],
    "ger-cars": [((277,), 5.57), ((278,), 4.80), ((279,), 5.85), ((560,), 6.02), ((561,), 6.85), ((562,), 5.80)],
    "gbr-tanks": [((315, 316), 4.01), ((434,), 5.79), ((435,), 6.02), ((447,), 5.51), ((448,), 4.85), ((449,), 5.61)],
    "fra-tanks2": [((346, 347), 4.22), ((423,), 5.38), ((424, 425), 5.76), ((426, 427), 6.37), ((428,), 10.27), ((342,), 4.57)],
    "supply": [((570,), 6.0), ((571,), 6.6), ((572,), 6.8), ((573,), 6.2), ((574,), 6.4), ((626,), 16)],
    "ships1": [((671,), 110), ((672,), 170), ((673,), 200), ((674,), 230), ((675,), 235), ((676,), 230)],
    "forts": [((619,), 7), ((620,), 11), ((621,), 9), ((622,), 14), ((624,), 15), ((625,), 40)],
    "pol-early": [((332,), 2.58), ((333,), 4.56), ((589,), 4.30), ((56,), 7.55), ((169,), 9.68), ((170,), 12.92)],
}


# The lists give hull lengths, but a picture is scaled with its gun: length over all where that differs.
WITH_GUN = {393: 6.65, 395: 8.15, 402: 8.49, 403: 9.8, 405: 9.85, 473: 8.15, 474: 9.45}


# Same type in another air force: the picture is shared, the markings stay those of its first user.
SHARED = {11: (126,), 12: (60, 13, 14, 73, 95, 96, 127, 128), 15: (16, 17), 65: (59,), 139: (171,), 140: (177, 178), 141: (142, 179),
          195: (196, 197), 235: (236, 237), 238: (239,), 2: (76, 80), 306: (351,), 362: (364,)}
# Pictures that turned out wrong for a unit listed with them.
WRONG = {"ita-air3": (115,)}
# Lists with hull lengths of long-gun vehicles: the hull is measured at the tracks.
HULL = ("ger-tanks2", "ger-tanks3", "ger-td", "ger-td2", "ger-spg", "ger-cars2", "ger-heavy")


def over_all(im, metres):
    """Length of the whole picture when `metres` is the hull's."""
    low = np.nonzero((np.asarray(im.getchannel("A"))[int(im.height * .62):] > 60).any(0))[0]
    return metres * im.width / (low[-1] - low[0] + 1)


VEHICLES = (*range(277, 575), 683, 684, 686, 687, 688)


def for_map(im, metres):
    """A vehicle's picture as its map icon shows it, and the icon's width: hulls to one scale that favours small ones,
    guns that reach beyond the hull at less than half their length. metres: length of the whole picture."""
    im = im.convert("RGBA").crop(im.getbbox())
    low = np.nonzero((np.asarray(im.getchannel("A"))[int(im.height * .62):] > 60).any(0))[0]
    a, b, w = int(low[0]), int(low[-1]) + 1, im.width
    hull = 40 + 5.6 * metres * (b - a) / w
    k = min(hull / (b - a), 60 / im.height)
    front, rear = (min(v * k, 8 + v * k * .42) for v in (a, w - b))
    wide = front + (b - a) * k + rear
    new = round(wide / k)
    old = np.interp(np.arange(new + 1), (0, front / k, front / k + b - a, wide / k), (0, a, b, w))
    q = np.asarray(im).astype(float)
    q[..., :3] *= q[..., 3:] / 255
    total = np.concatenate([np.zeros((im.height, 1, 4)), q.cumsum(1)], 1)
    i = np.minimum(old.astype(int), w - 1)
    at = total[:, i] + (total[:, i + 1] - total[:, i]) * (old - i)[None, :, None]
    q = np.diff(at, axis=1) / np.maximum(np.diff(old), 1e-6)[None, :, None]
    q[..., :3] = q[..., :3] * 255 / np.maximum(q[..., 3:], 1)
    return Image.fromarray(q.round().clip(0, 255).astype("uint8")), round(min(wide, 106))


# Aircraft that share the picture of a much shorter version. All others: the picture's own length is the real one.
LENGTH = {119: 7.04, 120: 7.88}                 # Me 163C, Me 263 (picture: Me 163B, 5.85)


def air_icon(im, metres):
    """Width of an aircraft's map icon: by the cube root of its length, up to 109 for a B-29. What fills more of its
    picture than others (two wings, a high wing on struts, a short thick body) looks larger than it is long: it gets less."""
    im = im.crop(im.getbbox())
    filled = (np.asarray(im.getchannel("A")) > 60).sum() / im.width ** 2        # Bf 109 .13, P-47 .22, P.11 .27, I-15bis .32
    return round(34.5 * metres ** (1 / 3) * min(1, .195 / filled) ** .6)


def subjects(im, step=4):
    """Boxes of the separate things on a sheet, in reading order."""
    return [box for box, _ in things_on(im, step)]


def cut_out(im, found, i, step=4):
    """Thing number i without the parts of its neighbours that reach into its box."""
    box = found[i][0]
    part = im.crop(box)
    a = np.asarray(part).copy()
    for j, (other, cells) in enumerate(found):
        if j == i or other[0] >= box[2] or other[2] <= box[0] or other[1] >= box[3] or other[3] <= box[1]:
            continue
        for y, x in cells:
            x0, y0 = x * step - box[0], y * step - box[1]
            if x0 + step > 0 and y0 + step > 0:
                a[max(0, y0):y0 + step, max(0, x0):x0 + step] = 0
    return Image.fromarray(a)


def things_on(im, step=4):
    solid = np.asarray(im.getchannel("A")) > 60
    h, w = solid.shape[0] // step, solid.shape[1] // step
    m = solid[:h * step, :w * step].reshape(h, step, w, step).any((1, 3))
    grown = m.copy()
    for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
        grown |= np.roll(m, (dy, dx), (0, 1))
    left, found = grown.copy(), []
    for y, x in zip(*np.nonzero(grown)):
        if not left[y, x]:
            continue
        stack, xs, ys = [(y, x)], [], []
        left[y, x] = False
        while stack:
            b, a = stack.pop()
            xs.append(a)
            ys.append(b)
            for d, c in ((b, a + 1), (b, a - 1), (b + 1, a), (b - 1, a)):
                if 0 <= d < h and 0 <= c < w and left[d, c]:
                    left[d, c] = False
                    stack.append((d, c))
        if len(xs) > 400:
            found.append(((min(xs) * step, min(ys) * step, (max(xs) + 1) * step, (max(ys) + 1) * step), list(zip(ys, xs))))
    found.sort(key=lambda t: t[0][1] + t[0][3])
    rows = []                                   # a row: things whose middles are close together
    for t in found:
        if rows and t[0][1] + t[0][3] - rows[-1][0][0][1] - rows[-1][0][0][3] < im.height * .3:
            rows[-1].append(t)
        else:
            rows.append([t])
    return [t for row in rows for t in sorted(row, key=lambda t: t[0])]


def cut():
    """Yields (unit numbers, picture, length in metres): the sheets, then what is drawn in code. The
    first picture of a unit counts."""
    seen = set()
    for numbers, im, metres in every():
        numbers = tuple(numbers) + tuple(m for n in numbers for m in SHARED.get(n, ()))
        numbers = tuple(n for n in numbers if n not in seen)
        seen.update(numbers)
        if numbers:
            yield numbers, im, metres


def every():
    sheets = dict(SHEETS)
    for path in sorted(UNITS.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, list):              # an object describes poses of men
            sheets[path.stem] = [(tuple(d["units"]), d["metres"]) for d in data]
    for name, things in sheets.items():
        sheet = Image.open(UNITS / f"{name}.png").convert("RGBA")
        boxes = things_on(sheet)
        if len(boxes) != len(things):
            print(f"{name} left out: {len(boxes)} things on the sheet, {len(things)} expected")
            continue
        for i, (numbers, metres) in enumerate(things):
            im = cut_out(sheet, boxes, i)
            im = im.crop(im.getbbox())
            numbers = tuple(n for n in numbers if n not in WRONG.get(name, ()))
            metres = next((WITH_GUN[n] for n in numbers if n in WITH_GUN), metres)
            yield numbers, im, over_all(im, metres) if name in HULL else metres
    ready = [name for name in DRAWN if (HERE / f"{name}.py").exists()]
    with ProcessPoolExecutor(len(ready)) as pool:       # every module on its own core
        done = list(pool.map(prepare, ready))
    for numbers, path, metres in (row for rows in done for row in rows):
        yield numbers, Image.open(path).convert("RGBA"), metres


HERE = Path(__file__).resolve().parent
STORE = HERE.parents[1] / "build" / "hd" / "drawn"
DRAWN = ("drawn", "drawn_guns", "drawn_air", "drawn_tanks", "drawn_cars", "drawn_more", "drawn_armour", "drawn_flak")


def prepare(name):
    """Pictures of a module that draws in code, as (unit numbers, file, metres). Drawing takes minutes, so
    they are kept in build/hd/drawn until one of the drawing files changes. Others may edit the module or
    clear the store meanwhile: then it is drawn again."""
    for _ in range(4):
        key = version(name)
        index = STORE / f"{name}-{key}.json"
        if not index.exists():
            STORE.mkdir(parents=True, exist_ok=True)
            for old in STORE.glob(f"{name}-*"):     # somebody else may be reading a recent one
                if time.time() - old.stat().st_mtime > 6 * 3600:
                    old.unlink(missing_ok=True)
            for other in (*DRAWN, "vehicles"):
                sys.modules.pop(other, None)
            rows = []
            for i, (numbers, im, metres) in enumerate(importlib.import_module(name).draw()):
                im.save(STORE / f"{name}-{key}-{i}.png", compress_level=1)
                rows.append([list(numbers), metres])
            if version(name) != key:
                continue
            index.write_text(json.dumps(rows), encoding="utf-8")
        rows = [(tuple(numbers), STORE / f"{name}-{key}-{i}.png", metres)
                for i, (numbers, metres) in enumerate(json.loads(index.read_text(encoding="utf-8")))]
        if all(path.exists() for _, path, _ in rows):
            return rows
        index.unlink(missing_ok=True)
    raise RuntimeError(f"{name} keeps changing while it is drawn")


def version(name):
    sources = [HERE / f"{name}.py", HERE / "vehicles.py"]
    text = sources[0].read_text(encoding="utf-8")
    sources += [HERE / f"{other}.py" for other in DRAWN if other != name and other in text and (HERE / f"{other}.py").exists()]
    return hashlib.sha1(b"".join(path.read_bytes() for path in sources)).hexdigest()[:12]
