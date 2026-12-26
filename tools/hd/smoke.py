"""Smoke, fire and thrown-up water of the sea battles, as pictures the program scales and colours (docs/notes/hd-art.md, "Sea").

    python tools/hd/smoke.py FILE.png      a sheet of them

puff0-7: clouds computed as solids of noise, lit from the upper left. Alpha = how dense, red = light on it, green = where fire
shows first: the program makes powder smoke, black smoke and fire out of the same picture.
column0-9: a shell or a torpedo throws up water: rising, standing, falling back.
"""
import sys

import numpy as np
from PIL import Image

from render3d import noise3

SIZE = 96


def puff(seed):
    """A lump of cumulus: density in a box, marched from the front, the light marched from the upper left."""
    n = 56
    g = (np.mgrid[0:n, 0:n, 0:n] + .5) / n * 2 - 1                     # z to the viewer, y down, x right
    z, y, x = g
    rng = np.random.default_rng(seed)
    d = np.full((n, n, n), -1.)
    for i in range(7):                                                # a handful of balls
        a, b, r = rng.random() * 6.28, rng.random() * .42, rng.uniform(.30, .50)
        cx, cy, cz = np.cos(a) * b * 1.1, np.sin(a) * b * .9, rng.uniform(-.25, .25)
        d = np.maximum(d, 1 - np.sqrt((x - cx) ** 2 + (y - cy) ** 2 + (z - cz) ** 2) / r)
    p = np.stack([x, y, z], -1).reshape(-1, 3)
    rough = sum(k * (noise3(p + seed * 7.3, c, seed + i) - .5) for i, (c, k) in enumerate(((.42, 1.25), (.20, .75), (.10, .42))))
    d = ((d + rough.reshape(d.shape) - .02) * 5).clip(0, 1) * ((1.02 - np.sqrt(x * x + y * y + z * z)) * 6).clip(0, 1)
    shade = np.zeros_like(d)                                          # what lies between a place and the light
    acc = d
    for i in range(1, 16):
        shift = np.roll(acc, (-round(i * .55), i, round(i * .85) * 1), (0, 1, 2))
        shade += shift
    light = np.exp(-shade * .16)
    through, col, hot = np.ones((n, n)), np.zeros((n, n)), np.zeros((n, n))
    heat = noise3(p + 31, .3, seed + 5).reshape(d.shape)
    for k in range(n - 1, -1, -1):
        a = 1 - np.exp(-d[k] * .42)
        col += through * a * light[k]
        hot += through * a * heat[k]
        through *= 1 - a
    alpha = 1 - through
    col, hot = col / np.maximum(alpha, 1e-3), hot / np.maximum(alpha, 1e-3)
    out = np.dstack([col.clip(0, 1) * 255, hot.clip(0, 1) * 255, np.zeros_like(col), alpha * 255])
    im = Image.fromarray(out.clip(0, 255).astype("uint8")).resize((SIZE, SIZE), Image.Resampling.BICUBIC)
    a = np.asarray(im).copy()
    a[..., 3] = (a[..., 3] * ((1 - np.hypot(*(np.mgrid[0:SIZE, 0:SIZE] - SIZE / 2 + .5)) / (SIZE / 2)) * 8).clip(0, 1)).astype("uint8")
    return Image.fromarray(a)


COLUMN = (136, 208)
STAGES = 10


def columns(seed=4):
    """A plume with a ragged outline: up quickly, a crown that opens, then it falls back into itself and drifts off as mist."""
    w, h = COLUMN
    k = 2
    ys, xs = np.mgrid[0:h * k, 0:w * k].astype(float) / k
    x, up = xs - w / 2 + .25, h - 9 - ys                               # pixels from the axis, above the water
    pics = []

    def cloud(cx, cy, cell, s, drift=0.0):
        return noise3(np.column_stack([(cx / cell).ravel(), ((cy - drift) / cell).ravel(), np.full(cx.size, s * 3.7)]), 1, seed + s).reshape(cx.shape)
    for i in range(STAGES):
        t = (i + .8) / STAGES
        rise = 1 - (1 - min(1, t / .42)) ** 2.4
        fall = max(0, (t - .5) / .5)
        top = (h - 26) * rise * (1 - .34 * fall ** 1.6)
        q = (up / max(top, 1)).clip(0, 1.6)
        half = 6 + 15 * (1 - q).clip(0, 1) ** 2.2 + 5 * t + (5 + 13 * t) * q ** 1.6
        half = half * (.55 + .45 * min(1, t / .25))
        run = t * 95
        rough = (cloud(x, up, 15, 1, run) - .5) * 15 + (cloud(x * 1.3, up * .7, 6.5, 2, run) - .5) * 9 + (cloud(x, up * .5, 2.8, 3, run) - .5) * 4.5
        side = (half + rough - np.abs(x)) / (2.2 + 5 * t)
        head = (top + (cloud(x, up, 7, 4, run) - .5) * 26 - up) / (6 + 14 * t)
        a = side.clip(0, 1) * head.clip(0, 1) * (up > -5)
        torn = cloud(x, up * .45, 5, 5, run) * .6 + cloud(x, up * .4, 2.2, 6, run) * .4
        a = a * (1 - ((torn - .70 + .36 * t * (.25 + .75 * q)) * 3.0).clip(0, 1) * (.2 + .7 * t))
        a = a * (1 - .62 * fall ** 1.6)
        jets = np.zeros_like(a)                                       # single jets beside the plume
        for n in range(9):
            r = np.random.default_rng(seed * 50 + n)
            lean, high = r.uniform(-.42, .42), r.uniform(.35, .85)
            y1 = top * high * (1 - .7 * fall)
            line = np.abs(x - lean * up * (.8 + .4 * t) - r.uniform(-5, 5))
            jets = np.maximum(jets, ((2.4 - line) / 2).clip(0, 1) * ((y1 - up) / 14).clip(0, 1) * (up > 0) * (cloud(x, up * .4, 3, 20 + n, run) > .42) * (1 - t) ** .5)
        a = np.maximum(a, jets * .85)
        ring = 20 + 40 * t ** .6                                      # the foot: a low ring of foam that runs outwards
        e = np.sqrt((x / ring) ** 2 + (up / (ring * .17 + 1)) ** 2)
        foot = ((1.08 - e) * 4).clip(0, 1) * (.35 + .65 * (cloud(x, up * 3, 5, 7, 0) > .38 + .22 * t)) * (1 - .75 * t ** 1.5)
        skirt = np.exp(-(np.abs(x) / (ring * .72)) ** 4) * ((9 * (1 - t) + 5 + rough * .35 - up) / 5).clip(0, 1) * (up > -4) * (1 - .6 * t)
        a = np.maximum(a, np.maximum(foot, skirt))
        relief = cloud(x - 1.6, up + 1.6, 8, 1, run * .55) - cloud(x + 1.6, up - 1.6, 8, 1, run * .55) + (cloud(x - .8, up + .8, 3.4, 2, run) - cloud(x + .8, up - .8, 3.4, 2, run)) * .8
        light = (.80 - .20 * (x / half).clip(-1, 1) + relief * .55).clip(.36, 1)
        col = light[..., None] * np.array((246, 250, 252.)) + (1 - light[..., None]) * np.array((70, 108, 132.))
        q4 = np.dstack([col * a[..., None], a * 255])
        q4 = q4.reshape(h, k, w, k, 4).mean((1, 3))
        q4[..., :3] *= 255 / np.maximum(q4[..., 3:], 1)
        pics.append(Image.fromarray(q4.clip(0, 255).astype("uint8")))
    return pics


def pictures():
    out = {f"puff{i}": puff(20 + i) for i in range(8)}
    out.update({f"column{i}": im for i, im in enumerate(columns())})
    return out


if __name__ == "__main__":
    sheet = Image.new("RGB", (1180, 440), (60, 98, 128))
    x = 0
    for name, im in pictures().items():
        if name.startswith("puff"):
            a = np.asarray(im).astype(float)
            q = np.dstack([a[..., 0] * .75 + 40, a[..., 0] * .72 + 40, a[..., 0] * .68 + 40, a[..., 3]]).clip(0, 255).astype("uint8")
            sheet.paste(Image.fromarray(q), (int(name[4:]) * 104 + 4, 4), Image.fromarray(q))
        else:
            sheet.paste(im, (int(name[6:]) * 118 - 10, 216), im)
    sheet.save(sys.argv[1] if len(sys.argv) > 1 else "smoke.png")
