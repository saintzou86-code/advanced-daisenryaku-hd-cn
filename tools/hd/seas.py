"""The sea behind the ships: open water in perspective, fair and rough, ice, and the harbour (docs/notes/hd-art.md, "Sea").

    python tools/hd/seas.py      the pictures alone, under the sky of an art file that exists -> build/tmp/seas

Computed, no painting used but the harbour's far shore (art/hd/bg-port.png): waves of five lengths as a height field on the
water's plane, seen by the camera of the ships (ships.py: HORIZON, about 45 m above the water).
"""
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
from ships import H, HORIZON, W

HIGH, FOCUS = 45.0, 1200.0
SS = 2
SKY, FAR, GROUND, WATER = 255, 254, 253, 252


def cloud(x, y, seed):
    """Smooth noise 0-1 on the plane."""
    x, y = x + 1000.37, y + 1000.71
    i, j = np.floor(x).astype(np.int64), np.floor(y).astype(np.int64)
    f, g = x - i, y - j
    f, g = f * f * (3 - 2 * f), g * g * (3 - 2 * g)

    def h(a, b):
        n = a * 374761393 + b * 668265263 + seed * 1274126177
        n = (n ^ (n >> 13)) * 1274126177 & 0xFFFFFFFF
        return ((n ^ (n >> 16)) & 0xFFFF) / 65535
    return (h(i, j) * (1 - f) + h(i + 1, j) * f) * (1 - g) + (h(i, j + 1) * (1 - f) + h(i + 1, j + 1) * f) * g


def ripples(x, y, sharp, seed):
    """One length of waves: rounded troughs, crests that meet at an angle."""
    n = cloud(x, y, seed) * 2 - 1
    x, y = x + n, y + n
    a, b = 1 - np.abs(np.sin(x)), 1 - np.abs(np.sin(y))
    c, d = np.abs(np.cos(x)), np.abs(np.cos(y))
    a, b = a + (c - a) * a, b + (d - b) * b
    return (1 - (a * b).clip(0, 1) ** .65) ** sharp


def heights(u, v, width, wave, tall, sharp, octaves=5, seed=3):
    """Height of the water at (u, v) in metres; width: metres one pixel covers there. Waves finer than that are left out."""
    k, h, c = np.pi / wave, 0, sharp
    x, y = u * .72 + v * .28, v - u * .22                            # the swell comes in from the left, not straight at us
    for i in range(octaves):
        keep = np.exp(-(width * k * 1.05) ** 2)
        h = h + (ripples(x * k + i * 5.1, y * k + 1.7 * i, c, seed + i) + ripples(x * k * .93 - 3 * i, y * k * 1.05 + 9, c, seed + 9 + i) - .55) * tall * keep
        x, y = 1.6 * x + 1.2 * y, -1.2 * x + 1.6 * y
        k *= .97
        tall *= .30
        c += (1 - c) * .2
    return h


def step(v, lo, hi):
    """0 at lo, 1 at hi, smooth between."""
    v = ((v - lo) / (hi - lo)).clip(0, 1)
    return v * v * (3 - 2 * v)


def plane():
    """Rays of the pixels below the horizon and where they meet the still water."""
    h, w = (H - HORIZON) * SS, W * SS
    ys, xs = np.mgrid[0:h, 0:w].astype(float)
    down = (ys + .5) / SS / FOCUS + 1e-5
    right = ((xs + .5) / SS - W / 2) / FOCUS
    return right, down


def down_to_size(a):
    h, w = a.shape[0] // SS, a.shape[1] // SS
    return a.reshape(h, SS, w, SS, -1).mean((1, 3))


def water(wave=27.0, tall=1.0, sharp=3.6, deep=(18, 58, 88), body=(74, 146, 158), low_sky=(188, 210, 230), high_sky=(92, 134, 188), caps=.5, streaks=0.0, haze=(178, 200, 222),
          glitter=1.0, seed=3, patches=1.0):
    right, down = plane()
    dist = HIGH / down
    width = dist / FOCUS / SS * 1.3
    u, v = right * dist, dist
    for _ in range(3):                                               # where the ray meets the raised water
        h = heights(u, v, width * 2.2, wave, tall, sharp, 3, seed)
        d = (HIGH - h) / down
        u, v = right * d, d
    long = width * np.maximum(1, dist / HIGH * .35)                  # a pixel is longer away from us than wide
    h = heights(u, v, long, wave, tall, sharp, 6, seed)
    e = np.maximum(.10, width * .8)
    nx = (h - heights(u + e, v, long, wave, tall, sharp, 6, seed)) / e
    ny = (h - heights(u, v + e, long, wave, tall, sharp, 6, seed)) / e
    n = np.stack([nx, ny, np.ones_like(nx)], -1)                     # right, away, up
    n /= np.linalg.norm(n, axis=-1)[..., None]
    eye = np.stack([right, np.ones_like(right), -down], -1)
    eye /= np.linalg.norm(eye, axis=-1)[..., None]
    facing = -(eye * n).sum(-1)
    fresnel = (1 - facing.clip(0, 1)) ** 3.2 * .78
    r = eye + 2 * facing[..., None] * n
    deep, body, low_sky, high_sky = (np.array(c, float) for c in (deep, body, low_sky, high_sky))
    mirror = low_sky + (high_sky - low_sky) * step(np.abs(r[..., 2]), 0, .55)[..., None]
    sun = np.array((-.62, -.30, .72))
    lit = (n @ sun).clip(0, 1)
    under = deep * (.72 + .55 * lit[..., None]) + body * (step(h / max(tall, .1), .1, 1.7) * .52 * np.exp(-dist / 900))[..., None]
    c = under * (1 - fresnel[..., None]) + mirror * fresnel[..., None]
    lamp = np.array((-.50, .74, .45))                                # the bright part of the sky at the upper left
    shine = (r @ (lamp / np.linalg.norm(lamp))).clip(0, 1)
    c = c + ((shine ** 90 * 150 + shine ** 14 * 26) * glitter)[..., None] * np.array((1, .97, .88))
    broad = cloud(u / 210, v / 420, 31) * .65 + cloud(u / 70, v / 130, 32) * .35 - .5
    c = c * (1 + broad * .42 * patches * np.exp(-dist / 5000))[..., None]
    # foam: torn caps on the crests, and lines the wind has drawn
    torn = cloud(u * .9, v * .5, 41) * .55 + cloud(u * 2.6, v * 1.5, 42) * .45
    cap = step(h / max(tall, .1) + (torn - .5) * 1.25 + (cloud(u / 40, v / 60, 43) - .5) * 1.5, 2.02 - caps, 2.55 - caps)
    lace = step(torn, .42, .62)
    foam = cap * (.45 + .55 * lace)
    if streaks:
        a, b = u * .8 + v * .6, v * .8 - u * .6
        line = cloud(a * .035, b * .42, 45) * .6 + cloud(a * .11, b * 1.1, 46) * .4
        foam = np.maximum(foam, step(line, .60, .80) * streaks * (.3 + .7 * lace))
    foam = foam * np.exp(-dist / 2600)
    white = np.array((226, 236, 240)) * (.80 + .24 * lit[..., None])
    c = c + (white - c) * (foam * .92)[..., None]
    k = 1 - np.exp(-(dist / 3400) ** 1.25)
    c = c + (np.array(haze, float) - c) * (k * .93)[..., None]
    c = down_to_size(c)
    im = Image.fromarray(c.clip(0, 255).astype("uint8"))
    soft = np.asarray(im.filter(ImageFilter.GaussianBlur(1.2))).astype(float)
    ground = np.linspace(0, 1, len(c))[:, None, None]
    c = c + (c - soft) * .55 * ground ** .5
    mist = np.asarray(im.filter(ImageFilter.GaussianBlur((1.6, .7)))).astype(float)        # far waves run together: no grain of single pixels
    k = step(ground, .42, .06)
    return c + (mist - c) * k * .8


def ice(seed=7, haze=(222, 230, 238)):
    """Pack ice: floes with raised rims, snow in drifts, dark water in the gaps."""
    right, down = plane()
    dist = HIGH / down
    u, v = right * dist, dist
    width = dist / FOCUS / SS * 1.3
    c = np.zeros((*u.shape, 3)) + (232, 238, 243)
    wob = (cloud(u / 7, v / 7, 51) - .5) * 5 + (cloud(u / 2, v / 2, 52) - .5) * 1.4
    drift = cloud(u / 26 + v / 90, v / 11, 53) * .6 + cloud(u / 6, v / 3, 54) * .4
    c = c - (np.abs(drift - .5) * 58)[..., None] * np.array((1, .72, .42))
    c = c + ((cloud(u * .9 + .3, v * .6, 55) - .5) * 15 * np.exp(-dist / 500))[..., None]
    for cell, share, tall, s in ((46.0, .62, 1.0, 61), (15.0, .34, .7, 62)):
        x, y = (u + wob) / cell, (v + wob) / cell * .8
        i, j = np.floor(x), np.floor(y)
        best, second, side = np.full(u.shape, 9.), np.full(u.shape, 9.), np.zeros(u.shape)
        for dj in (-1, 0, 1):
            for di in (-1, 0, 1):
                a, b = i + di, j + dj
                px, py = a + cloud(a * 1.0, b * 1.0, s), b + cloud(a * 1.0 + .0, b * 1.0, s + 5)
                d = np.hypot(x - px, y - py)
                nearer = d < best
                second = np.where(nearer, best, np.minimum(second, d))
                side = np.where(nearer, x - px, side)
                best = np.minimum(best, d)
        gap = (second - best) * cell
        open_ = cloud(u / 60 + s, v / 60, s + 9)
        lead = step(open_, 1 - share, 1 - share + .22) * (1.5 if cell > 30 else .7)
        fine = np.maximum(.35, width * 1.2)
        rim = np.exp(-((gap - lead - .8) / (.9 + width)) ** 2) * tall
        c = c + (rim * np.where(side < 0, 22, -34))[..., None] * np.array((1, .9, .72))
        k = step(lead - gap, 0, fine)
        dark = np.array((36, 70, 92)) + (cloud(u / 3, v / 1.2, s + 3)[..., None] - .4) * np.array((30, 40, 44))
        c = c + (dark - c) * (k * np.exp(-dist / 2400))[..., None]
        shade = step(lead + .9 - gap, 0, .9) * (1 - k) * (side > 0)
        c = c - (shade * 30 * tall)[..., None] * np.array((1, .8, .5))
    broad = cloud(u / 160, v / 260, 71) - .5
    c = c * (1 + broad * .16)[..., None]
    near = step(np.linspace(0, 1, u.shape[0]), .35, 1)[:, None, None]
    c = c * (1 - near * np.array((.20, .10, .04)))                   # bluer in front, as in the original
    k = 1 - np.exp(-(dist / 3600) ** 1.2)
    c = c + (np.array(haze, float) - c) * (k * .92)[..., None]
    return down_to_size(c)


def under_sky(sky, c, soft=5):
    """Sky (rows above the horizon count) over water: the horizon's rows run into each other."""
    out = np.array(sky, float)
    out[HORIZON:] = c
    line = out[HORIZON - 1].mean(0)
    for i in range(soft * 3):
        out[HORIZON + i] += (line - out[HORIZON + i]) * np.exp(-i / soft) * .55
    for i in range(soft):
        out[HORIZON - 1 - i] += (out[HORIZON + 2].mean(0) - out[HORIZON - 1 - i]) * np.exp(-i / 2) * .3
    return out


def clear_sky(picture):
    """The common sky down to the horizon of the open sea: below the row where that picture's own water began it goes on as it was."""
    a = np.asarray(picture)[..., :3].astype(float)
    what = np.asarray(picture)[..., 3]
    end = int(np.nonzero((what != SKY).any(1))[0][0]) - 3
    slope = (a[end - 24:end].mean((0, 1)) - a[end - 48:end - 24].mean((0, 1))) / 24
    for y in range(end, H):
        a[y] = a[end - 1 - (y - end) % 6].mean(0) + slope * min(y - end, HORIZON - end) * .6
    return a


FAIR = dict(seed=14)
ROUGH = dict(wave=50.0, tall=3.2, sharp=2.7, deep=(44, 76, 92), body=(122, 176, 170), caps=.62, streaks=.5, glitter=.5, low_sky=(196, 208, 218), high_sky=(112, 134, 158), haze=(168, 184, 198), seed=5)
BASIN = dict(wave=9.0, tall=.26, sharp=2.4, deep=(30, 62, 78), body=(70, 118, 116), caps=-1.0, glitter=.5, seed=8, patches=.7)


def harbour(port):
    """What a ship in port lies in: the far shore of the painted port, a quay wall, the water of the basin. Returns the first row that differs."""
    what = np.asarray(port)[..., 3]
    top = int(np.nonzero((what == GROUND).any(1))[0][0]) + 1
    a = np.asarray(port)[..., :3].astype(float)
    a[HORIZON:] = np.where((np.arange(HORIZON, H) >= top)[:, None, None], water(**BASIN), a[HORIZON:])
    wall = 30
    rng = np.random.default_rng(12)
    ys, xs = np.mgrid[0:wall, 0:W].astype(float)
    grain = cloud(xs / 5, ys / 3, 81) * .6 + cloud(xs / 40, ys / 9, 82) * .4
    stone = np.array((132, 124, 112.)) * (.72 + .42 * grain)[..., None]
    joint = (np.abs(ys % 10 - .5) < .8) | (np.abs((xs + (ys // 10) * 21) % 42 - .5) < .8)
    stone[joint] *= .72
    stone[:3] = np.array((188, 180, 164.)) * (.9 + .2 * grain[:3])[..., None]              # the coping catches the light
    stone[3:5] *= .55
    weed = step(ys + (grain - .5) * 9, wall - 12, wall - 5)[..., None]
    stone = stone * (1 - weed) + np.array((44, 54, 44.)) * weed
    for x in range(38, W, 118):                                       # timber fenders
        w = 5
        stone[2:wall - 1, x:x + w] = np.array((74, 56, 42.)) * np.linspace(1.25, .8, w)[:, None] * (.8 + .4 * rng.random((wall - 3, 1, 1)))
        stone[4:wall - 1, x + w:x + w + 4] *= .62
    a[top:top + wall] = stone
    y = np.arange(H - top - wall)[:, None, None]                      # the wall mirrored, and dark at its foot
    k = np.exp(-y / 26) * .62
    mirror = stone[::-1][np.minimum(np.arange(len(y)) // 2, wall - 1)].mean(1, keepdims=True) * .62
    a[top + wall:] = a[top + wall:] * (1 - k) + mirror * k
    a[top + wall:top + wall + 2] *= .6
    return a, top


def packed(a, top=HORIZON):
    """Rows from `top` on in three bytes a pixel, for ad_sea_backdrop (ad_sea.c)."""
    import ships
    a = np.asarray(a).clip(0, 255).round().astype("uint8")
    return ships.as_image(int(top).to_bytes(4, "little") + a[top:, :, ::-1].tobytes())


def task(name):
    return {"fair": lambda: water(**FAIR), "rough": lambda: water(**ROUGH), "ice": ice}[name]()


def build(sea, port):
    """{name: picture} from the finished backdrops bg_sea (its sky) and bg_port."""
    sky = clear_sky(sea)
    with ProcessPoolExecutor(4) as pool:
        basin = pool.submit(harbour, port)
        fair, rough, frozen = (under_sky(sky, c) for c in pool.map(task, ("fair", "rough", "ice")))
        shore, top = basin.result()
    what = np.full((H, W), SKY, "uint8")
    what[HORIZON:] = WATER
    whole = np.dstack([fair.clip(0, 255).round().astype("uint8"), what])
    return {"bg_sea": Image.fromarray(whole), "sea_rough": packed(rough), "sea_ice": packed(frozen), "sea_harbour": packed(shore, top)}


if __name__ == "__main__":
    import try_style
    root = Path(__file__).resolve().parents[2]
    out = root / "build" / "tmp" / "seas"
    out.mkdir(parents=True, exist_ok=True)
    pics = try_style.read(root / "build" / "hd" / "art.bin")
    for name, im in build(pics["bg_sea"], pics["bg_port"]).items():
        if im.width == W:
            im.convert("RGB").save(out / f"{name}.png")
            whole = np.asarray(im)[..., :3].copy()
            continue
        b = np.asarray(im)[..., [2, 1, 0, 3]].tobytes()
        top = b[0] | b[1] << 8
        a = (np.asarray(pics["bg_port"])[..., :3] if "harbour" in name else whole).copy()
        a[top:] = np.frombuffer(b, np.uint8, W * (H - top) * 3, 4).reshape(-1, W, 3)[..., ::-1]
        Image.fromarray(a).save(out / f"{name}.png")
        print(name, top)
