"""The last touch on the battle pictures: units as they are after weeks in the field, scenes a little less colourful.

Vehicles, guns and trains get faded paint, oil and soot in patches, dirt that gathers under edges and runs down, paint gone at the
edges, rust, dust and clods from below. Men and horses only fade. Aircraft fade and get soot; the near ones are larger, the far ones
smaller and paler, and their noses lie a little higher or lower, so that the formation has depth. Scenes keep every detail and lose 15 %
of their colour. Players asked for it ("like toys, the units do not belong to the field"); the amount was chosen from samples.

Dirt sticks to the vehicle: its places come from the unit's number and are counted from the left and the lower edge, so that the steps of
the track, both raised barrels and the picture at rest carry the same."""
import re
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image, ImageFilter

AMOUNT = .6
COLOUR = .85                                    # of the scenes
DUST, MUD, RUST, STEEL = (np.array(c, np.float32) for c in ((134, 117, 86), (92, 76, 54), (104, 62, 38), (128, 126, 120)))
HAZE, SKY = np.array((160, 172, 178), np.float32), np.array((150, 178, 206), np.float32)
AIR_SIZE, AIR_NOSE, AIR_HAZE = (1.28, 1.04, .86, .70), (5, 2, -2, -5), (0, .10, .22, .34)       # by the rank, at full amount


def luma(c):
    return (c @ np.array((.3, .59, .11), np.float32))[..., None]


def blur(c, s):
    return np.asarray(Image.fromarray(c.round().clip(0, 255).astype("uint8"), "RGB").filter(ImageFilter.GaussianBlur(s))).astype(np.float32)


def noise(w, h, rest, scales, seed):
    """0-1, the same at the same distance from the left and the lower edge, however high the picture is."""
    r, tall = np.random.default_rng(seed), max(h, rest * 2)
    tall = rest * 2 if h <= rest * 2 else h
    out, total = np.zeros((tall, w), np.float32), 0
    for s, k in scales:
        n = Image.fromarray(r.random((max(2, int(tall / s) + 2), max(2, int(w / s) + 2))).astype(np.float32))
        out += k * np.asarray(n.resize((w, tall), Image.Resampling.BICUBIC))
        total += k
    return out[tall - h:] / total


def worn(a, rank, seed, rest, land=True, S=AMOUNT):
    """A vehicle (h, w, 4) float; rest: height of its picture at rest."""
    h, w = a.shape[:2]
    c, al = a[..., :3].copy(), a[..., 3] / 255
    g = luma(c)
    c = g + (c - g) * (1 - .24 * S)
    y = (1 - (h - 1 - np.arange(h, dtype=np.float32)) / max(rest - 1, 1)).clip(0, 1)[:, None] * np.ones((h, w), np.float32)
    big = noise(w, h, rest, ((max(3, w / 7), 1), (max(2, w / 20), .8)), seed)
    fine = noise(w, h, rest, ((2.5, 1), (5., .6)), seed + 3)
    c *= (1 - .55 * S * np.clip(big - .50, 0, 1) * 1.7)[..., None]                              # oil and soot
    lum = luma(blur(c, 1))[..., 0]
    under = np.zeros((h, w), np.float32)
    under[1:] = np.clip(lum[:-1] - lum[1:], 0, 60) / 60
    run, far = under.copy(), max(3, rest * .10)
    for t in range(1, int(far)):
        run[t:] = np.maximum(run[t:], under[:-t] * (1 - t / far) * .8)
    c *= (1 - .62 * S * np.clip(run * (fine * .9 + .35), 0, 1))[..., None]
    edge = np.zeros((h, w), np.float32)
    edge[:-1] = np.clip(lum[:-1] - lum[1:], 0, 50) / 50
    chip = (edge > .35) & (fine > .52) & (y < .75) & (al.sum(0) > rest * .35)[None]             # not on a barrel: it would look dashed
    c[chip] = c[chip] * (1 - .6 * S) + STEEL * .6 * S
    rust = np.clip((fine - .60) * 7, 0, 1) * np.clip((big - .45) * 4, 0, 1) * .55 * S
    c = c * (1 - rust[..., None]) + RUST * rust[..., None]
    if land:
        d = np.clip((y - .40) / .5, 0, 1) ** 1.2 * np.clip(.25 + big, 0, 1) * .62 * S
        c = c * (1 - d[..., None]) + DUST * ((.42 + .62 * g / 115).clip(.3, 1.3)) * d[..., None]
        m = np.clip((y - .62) / .25, 0, 1) * np.clip((noise(w, h, rest, ((max(3, w / 16), 1), (3., .5)), seed + 9) - .50) * 6, 0, 1) * .85 * S
        c = c * (1 - m[..., None]) + MUD * (.6 + .5 * g / 110).clip(.5, 1.2) * m[..., None]
    n = al[..., None]
    soft = blur(c * n, 1.2) / np.maximum(blur(np.repeat(n * 255, 3, 2), 1.2) / 255, .05)
    c = c + (c - soft) * .45 * S                                                                # stays crisp
    hz = (0, .03, .08, .13)[rank] * S if land else 0
    out = a.copy()
    out[..., :3] = c * (1 - hz) + HAZE * hz
    return out


def faded(a, rank, S=AMOUNT):
    c = a[..., :3]
    g, hz = luma(c), (0, .03, .08, .13)[rank] * S
    out = a.copy()
    out[..., :3] = (g + (c - g) * (1 - .24 * S)) * (1 - hz) + HAZE * hz
    return out


def flown(im, rank, S=AMOUNT):
    z, turn, hz = 1 + (AIR_SIZE[rank] - 1) * S, AIR_NOSE[rank] * S, AIR_HAZE[rank] * S
    a = np.asarray(im).astype(np.float32)
    a[..., :3] = a[..., :3] * (1 - hz) + SKY * hz
    a[..., :3] *= a[..., 3:] / 255                                                              # no fringe
    q = Image.fromarray(a.round().clip(0, 255).astype("uint8"), "RGBA")
    q = q.resize((max(2, round(q.width * z)), max(2, round(q.height * z))), Image.Resampling.LANCZOS).rotate(-turn, Image.Resampling.BICUBIC, expand=True)
    a = np.asarray(q).astype(np.float32)
    a[..., :3] = np.where(a[..., 3:] > 0, a[..., :3] * 255 / np.maximum(a[..., 3:], 1), 0)
    return Image.fromarray(a.round().clip(0, 255).astype("uint8"), "RGBA")


def scene(im):
    a = np.asarray(im.convert("RGBA")).astype(np.float32)
    g = luma(a[..., :3])
    a[..., :3] = g + (a[..., :3] - g) * COLOUR
    return Image.fromarray(a.round().clip(0, 255).astype("uint8"), "RGBA")


def packed_sea(im):
    """seas.packed: a row number in the first four bytes, then three bytes a pixel. Not a picture: only the colours may change."""
    b = np.asarray(im.convert("RGBA"))[..., [2, 1, 0, 3]].tobytes()
    top, w, h = int.from_bytes(b[:4], "little"), 1280, 728
    n = (h - top) * w * 3
    if not 0 < top < h or 4 + n > len(b):
        raise ValueError(f"not a packed sea: first row {top}")
    c = np.frombuffer(b, np.uint8, n, 4).reshape(-1, 3)[:, ::-1].astype(np.float32)
    g = luma(c)
    c = (g + (c - g) * COLOUR).round().clip(0, 255).astype("uint8")
    a = np.frombuffer(b[:4] + c[:, ::-1].tobytes() + b[4 + n:], np.uint8).reshape(im.height, im.width, 4)
    return Image.fromarray(a[..., [2, 1, 0, 3]].copy(), "RGBA")


def one(job):
    kind, im, rank, seed, rest = job
    if kind == "sea":
        return packed_sea(im)
    if kind == "scene":
        return scene(im)
    a = np.asarray(im.convert("RGBA")).astype(np.float32)
    a = faded(a, rank) if kind == "man" else worn(a, rank, seed, rest, land=kind != "air")
    out = Image.fromarray(a.round().clip(0, 255).astype("uint8"), "RGBA")
    return flown(out, rank) if kind == "air" else out


def kind_of(unit):
    """As unit_kind in ad_hd.c; None: a ship (drawn weathered, ships.py) or a fort."""
    if 671 <= unit <= 679:
        return None
    if unit < 277 or unit in (680, 682, 689):
        return "air"
    if 633 <= unit <= 670:
        return "man"
    return None if unit in FORTS else "land"


FORTS = {619, 620, 621, 622, 623, 624, 625, 681}


def apply(images):
    """All battle pictures of an art file, in place. Icons, map and lettering stay."""
    names, jobs = [], []
    for name, im in images.items():
        m = re.fullmatch(r"([ul])(\d+)_r(\d)_(\d+)", name)
        if name in ("sea_rough", "sea_ice", "sea_harbour"):
            job = ("sea", im, 0, 0, 0)
        elif name.startswith(("bg_", "fg_")):
            job = ("scene", im, 0, 0, 0)
        elif name.startswith("crew"):
            job = ("man", im, int(name[-1]), 0, 0)
        elif m and (kind := kind_of(int(m[2]))):
            unit, rank = int(m[2]), int(m[3])
            job = (kind, im, rank, unit * 7 + rank + (50 if m[1] == "l" else 0), images.get(f"{m[1]}{unit}_r{rank}_0", im).height)
        else:
            continue
        names.append(name)
        jobs.append(job)
    with ProcessPoolExecutor() as pool:
        for name, im in zip(names, pool.map(one, jobs, chunksize=32)):
            images[name] = im
    print(len(names), "pictures worn")
