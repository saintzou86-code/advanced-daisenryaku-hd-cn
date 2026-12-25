"""Battle backdrops in the painted style (docs/notes/hd-art.md, "Style" and "Battle backdrops").

grounds.py builds them first; here the open ground is painted anew: broad light, varied patches and fine grain instead of
the same strokes over and over. The class of every pixel (alpha) stays as grounds.py set it. Sky and far things are calmed
by one and the same rule in every picture, because two of them meet in the middle of the field. Units stand from row 340
down to the lower edge, so stones and the like are small and faint. Plain, forest, rough and road come in four versions.
"""
import functools
import os
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image, ImageDraw

import grounds
import places
import style
from grounds import FAR, GROUND, H, W, arr, places_blur
from style import LANCZOS, calm, lum, step

VERSIONS = 4
FOREST_SEEDS = (1, 5, 3, 8)                     # versions whose patches do not fall into step
PASS_SEED = 22
FIRM, SOFT = 1.12, .84                          # contrast of the meadow and of all other grounds
YS, XS = np.mgrid[0:H, 0:W].astype(float)
tiled = functools.lru_cache(None)(places.tiled)


# ---- tools ----

def soft(a, r):
    return np.dstack([places_blur(a[..., k], r) for k in range(3)])


def sample(f, x, y):
    """Bilinear and periodic: the fields are magnified near the viewer."""
    n, m = f.shape
    xi, yi = np.floor(x).astype(int), np.floor(y).astype(int)
    fx, fy = x - xi, y - yi
    g = lambda j, i: f[(yi + j) % n, (xi + i) % m]
    return (g(0, 0) * (1 - fx) + g(0, 1) * fx) * (1 - fy) + (g(1, 0) * (1 - fx) + g(1, 1) * fx) * fy


class Land:
    """Noise lying on the ground: patches get flatter and smaller with the distance."""

    def __init__(self, h, seed):
        self.h, self.seed = h, seed
        self.y, self.x = YS[:h], XS[:h]
        self.t = self.y / h
        far = 1 / (self.t + .22)
        self.u, self.v = (self.x - W / 2) * far * .1, far * 74
        self.big, self.mid, self.small = (tiled(c, seed * 10 + i) for i, c in enumerate((128, 64, 32)))
        self.broad = sample(self.big, self.u * 1.1, self.v * 1.3)

    def at(self, k, ox, oy):
        u, v = self.u, self.v
        return (sample(self.mid, u * k + ox, v * k * 1.4 + oy) * .6 + sample(self.small, u * k * 1.7 + oy, v * k * 2.3 + ox) * .28
                + sample(self.small, u * k * 5, v * k * 7) * .12)

    def grain(self, amount):
        return np.random.default_rng(self.seed).normal(0, amount, (self.h, W))


def lay(out, colour, amount, light):
    k = amount[..., None]
    return out * (1 - k) + np.array(colour, float) * light * k


def layer():
    im = Image.new("RGBA", (W * 2, H * 2))
    return im, ImageDraw.Draw(im)


def over(ground, im):
    a = np.asarray(im.crop((0, 0, W * 2, len(ground) * 2)).resize((W, len(ground)), LANCZOS)).astype(float)
    k = a[..., 3:] / 255
    return ground * (1 - k) + a[..., :3] * k


def split(g):
    """A painted ground as broad light, middle strokes (they are what repeats) and fine leaves and grains."""
    base = soft(g, 26) * .45 + soft(g, 80) * .55
    near = soft(g, 3)
    return base, near - base, g - near


def without_stones(g):
    """The pale stones of the painting stood where turrets are drawn: grass from beside them grows over the place."""
    stone = ((g.max(-1) - g.min(-1)) < 58) & (lum(g) > 78)
    k = places_blur((places_blur(stone * 255., 3) > 60) * 255., 7) / 255
    k = k * step(YS[:len(g)], 6, 36)            # the pale rim of the far edge is no stone
    hole = k > .04
    if not hole.any():
        return g
    broad, _ = grounds.spread(g, ~hole, 14)
    grass = g - soft(g, 10)
    todo, fill = hole.copy(), np.zeros_like(g)
    for way in (170, -210, 330, -390, 520, -610):
        free = todo & ~np.roll(hole, way, 1)
        fill[free] = np.roll(grass, way, 1)[free]
        todo &= ~free
    k = step(k, .04, .3)[..., None]
    return g * (1 - k) + (broad + fill) * k


def firm(a, what, k):
    """Contrast of the open ground alone; it sets in slowly behind the far edge, so that no line shows there."""
    ground = what <= GROUND
    l = lum(a)
    mean = l[ground].mean()
    middle = places_blur(np.where(ground, l, mean), 60) * .5 + mean * .5
    near = step(YS[:len(a)] - np.nonzero(ground.any(1))[0][0], 0, 60)[..., None]
    return np.where(ground[..., None], a * (1 - near) + calm(a, k, middle) * near, a)


def paler(a, rule, middle):
    out = calm(a, rule[0], middle)
    grey = lum(out)[..., None]
    return grey + (out - grey) * rule[1]


def distance(a, what, sky, far):
    """Sky and far things of every backdrop; the open ground begins as pale as what lies behind it."""
    m = (places_blur((what == FAR) * 255., .8) / 255 * (what == FAR))[..., None]       # nothing of it in the sky: that must be equal
    hills = paler(a, style.FIELD_FAR, far)
    back = paler(a, style.FIELD_SKY, sky) * (1 - m) + hills * m
    ground = what <= GROUND
    if not ground.any():
        return back
    edge = np.nonzero(ground.any(1))[0][0]
    k = step(YS - edge, 0, 80)[..., None]
    return np.where(ground[..., None], hills * (1 - k) + a * k, back)


# ---- meadow, forest ----

def meadow(g, seed, flowers=4):
    land = Land(len(g), seed)
    u, v, mid, small = land.u, land.v, land.mid, land.small
    g = without_stones(g)
    base, middle, fine = split(g)
    rough = step(sample(mid, u * 1.3 + 140, v * 1.5 + 300) * .7 + sample(small, u * 1.9, v * 2.3 + 60) * .3, .38, .72)[..., None]
    out = base + middle * (.2 + .34 * rough) + fine * (.36 + .44 * rough)
    broad = land.broad * .65 + sample(mid, u * 1.6 + 70, v * 1.7) * .35
    hue = sample(mid, u * .9 + 200, v * 1.1 + 90) * .7 + sample(small, u * 1.3, v * 1.4) * .3
    bare = sample(mid, u * 1.2 + 330, v * 1.9 + 40) * .75 + sample(small, u * 2.2, v * 3) * .25
    out *= (1 + (broad - .5) * .42)[..., None]
    light = lum(out)[..., None] / 125
    soil = step(bare, .66, .82) * .5
    out = lay(out, (164, 158, 66), step(hue, .52, .8) * .5, light)
    out = lay(out, (82, 128, 44), step(-hue, -.46, -.2) * .42, light)
    out = lay(out, (158, 136, 86), soil, light)
    out = blades(out, seed, sample(mid, u * 1.5 + 20, v * 2.1 + 260), soil, flowers)
    k = step(land.y, 4, 150)[..., None]         # the far meadow stays as painted and passes over slowly
    return g * (1 - k) + out * k


def blades(ground, seed, dense, soil, flowers=0):
    """Tufts in loose groups with open grass between them; every blade takes the colour it stands on."""
    rng = np.random.default_rng(seed + 500)
    h = len(ground)
    im, d = layer()
    t = np.sort(rng.random(7600) ** .8)
    for x, t in zip(rng.random(len(t)) * W, t):
        y = t * (h - 1)
        here = dense[int(y), int(x)]
        if rng.random() > step(np.array(here), .42, .8) * .95 + .05 or soil[int(y), int(x)] > .3:
            continue
        size = 3 + 11 * t
        for _ in range(rng.integers(3, 8)):
            bx, by = x + rng.normal(0, size * .7), y + rng.normal(0, size * .16)
            c = ground[int(np.clip(by, 0, h - 1)), int(np.clip(bx, 0, W - 1))]
            c = c * rng.uniform(.74, 1.2) + np.array((14, 12, 0)) * rng.random()
            tall, lean = size * rng.uniform(.6, 1.25), rng.normal(.18, .3) * size
            d.line([(bx * 2, by * 2), ((bx + lean * .35) * 2, (by - tall * .6) * 2), ((bx + lean) * 2, (by - tall) * 2)],
                   fill=(*(int(q) for q in c.clip(0, 255)), int(rng.uniform(110, 215))), width=1 + (t > .45))
    for _ in range(flowers):
        cx, ct = rng.random() * W, rng.uniform(.15, .95)
        for _ in range(rng.integers(6, 14)):
            x, y, r = cx + rng.normal(0, 60), ct * h + rng.normal(0, 14), .7 + 1.1 * ct
            d.ellipse(((x - r) * 2, (y - r * .7) * 2, (x + r) * 2, (y + r * .7) * 2), fill=(226, 216, 150, 170))
    return over(ground, im) + np.random.default_rng(seed).normal(0, 2.2, (h, W))[..., None]


def forest(g, seed):
    land = Land(len(g), seed + 60)
    at, y = land.at, land.y
    bush = undergrowth(g)[..., None]
    base = soft(g, 24) * .5 + soft(g, 70) * .5
    fine = g - soft(g, 3)
    out = base + (g - fine - base) * .34 + fine * .74
    light = (lum(out)[..., None] / 118).clip(.55, 1.5)
    out = lay(out, (74, 104, 38), step(at(1.2, 40, 90), .42, .66) * .62, light)      # moss
    litter = step(at(1.5, 210, 30), .42, .74)
    out = lay(out, (134, 104, 56), litter * .44, light)                               # fallen leaves
    out = lay(out, (92, 78, 50), step(at(1.9, 330, 160), .56, .8) * .36, light)       # bare, damp earth
    glade = step(at(1.0, 120, 250) * .7 + land.broad * .3, .36, .66)                  # light falls through the crowns in patches
    near = step(y, 0, 90) * .8 + .2
    shade = ((1 - glade) * near)[..., None]
    out = out * (1 - shade * .27) + shade * np.array((-5, 2, 12))
    out = out + (glade * near)[..., None] * np.array((16, 12, -8))
    out = blades(out, seed + 60, step(at(1.4, 60, 10), .3, .7), litter * .5)
    out = leaves(out, litter, seed)
    k = step(y, 2, 70)[..., None]
    out = g * (1 - k) + out * k
    # lighter, and yellow turned to the green of moss and fern, most where no light falls through
    k = step(y, 0, 60)[..., None]
    l = lum(out).clip(1, 255)
    lifted = out * (255 * (l / 255) ** .92 / l)[..., None]
    yellow = (((lifted[..., 0] - lifted[..., 1] * .82) / 40).clip(0, 1) * (.75 - glade * .35) * .5)[..., None]
    lifted = lifted * (1 - yellow) + lum(lifted)[..., None] * np.array((.74, 1.12, .46)) * yellow
    lifted += (glade * .7)[..., None] * np.array((10, 11, 0))
    out = out * (1 - k) + lifted * k
    return out * (1 - bush) + g * bush, bush[..., 0]


def undergrowth(g):
    """The painted bushes along the lower edge: dark from the edge upwards."""
    dark = places_blur(lum(g), 5) < 80
    dark[:len(g) - 105] = False
    dark[-14:] = True
    m = Image.fromarray((dark * 255).astype("uint8")).copy()     # floodfill does nothing on a read-only picture
    ImageDraw.floodfill(m, (0, len(g) - 1), 128)
    return places_blur((np.asarray(m) == 128) * 255., 2.5) / 255


def leaves(ground, where, seed):
    rng = np.random.default_rng(seed + 900)
    im, d = layer()
    tones = ((170, 112, 48), (146, 84, 40), (188, 146, 64), (110, 70, 38), (128, 122, 48))
    for t in np.sort(rng.random(5200) ** .8):
        x, y = rng.random() * W, t * (len(ground) - 1)
        if rng.random() > where[int(y), int(x)] * .9 + .04:
            continue
        r, shade = (.8 + 2.0 * t) * rng.uniform(.6, 1.2), lum(ground[int(y), int(x)]) / 105
        c = (int(q * min(shade, 1.15) * rng.uniform(.8, 1.1)) for q in tones[rng.integers(5)])
        d.ellipse(((x - r) * 2, (y - r * .45) * 2, (x + r) * 2, (y + r * .45) * 2), fill=(*(min(255, q) for q in c), int(rng.uniform(130, 215))))
    return over(ground, im)


# ---- bare ground ----

ROUGH = dict(earth=(178, 146, 102), patches=((164, 120, 80, .5), (200, 176, 134, .6), (156, 142, 120, .5)), grass=(146, 138, 72, .56))
PASS = dict(earth=(172, 150, 114), patches=((150, 128, 96, .5), (196, 178, 142, .6), (158, 148, 130, .6)), grass=(140, 136, 78, .4))


def waste(g, seed, look):
    """Dry ground with low rises, gravel and thin grass; only its fine light comes from the painted meadow."""
    land = Land(len(g), seed + 80)
    at = land.at
    l = lum(without_stones(g))
    near = places_blur(l, 3)
    strokes = (near - places_blur(l, 24)) * .28 + (l - near) * .8
    light = ((.94 + .11 * land.t) * (.8 + land.broad * .4))[..., None]
    red, crust, gravel = look["patches"]
    stony, grass = step(at(1.6, 90, 310), .46, .76), step(at(1.2, 160, 130), .48, .74)
    out = np.array(look["earth"], float) * light
    out = lay(out, red[:3], step(at(1.0, 30, 200), .4, .74) * red[3], light)
    out = lay(out, crust[:3], step(at(1.3, 250, 70), .44, .74) * crust[3], light)
    out = lay(out, gravel[:3], stony * gravel[3], light)
    out = lay(out, look["grass"][:3], grass * look["grass"][3], light)
    hollow = step(at(.8, 300, 20), .46, .8)[..., None]                                # hollows lie in cool shade
    out = out * (1 - hollow * .15) + hollow * np.array((-2, 0, 7)) + strokes[..., None] * np.array((1, .94, .8))
    out = blades(out, seed + 80, grass, stony * .5)
    out = pebbles(relief(out, seed, .8), stony, seed, 5200) + land.grain(3)[..., None]
    k = step(land.y + (at(1.1, 20, 60) - .5) * 70, 10, 52)[..., None]                 # the meadow runs out in tongues
    return g * (1 - k) + out * k


def relief(ground, seed, strength=1.0, cracks=.3):
    """Low rises and dry gullies: lit on the edge towards the light, shaded behind; strongest in the middle distance."""
    h = len(ground)
    land = Land(h, seed + 140)
    height = places_blur(land.at(.55, 40, 170) * .7 + land.at(1.3, 220, 80) * .3, 2)
    reach, rows, cols = np.linspace(3, 11, h).round().astype(int), np.arange(h), np.arange(W)
    slope = height[(rows + reach).clip(0, h - 1)] - height[(rows - reach).clip(0)]
    slope = slope + (height[:, (cols + 6).clip(0, W - 1)] - height[:, (cols - 6).clip(0)]) * .5
    side = step(np.minimum(cols, W - 1 - cols).astype(float), 0, 40)                  # the blur has no neighbours there
    slope = (slope * side / (np.abs(slope[:, 40:-40]).max() * .6)).clip(-1, 1) * strength
    middle = (.55 + .45 * np.exp(-((land.t - .42) / .3) ** 2)) * step(land.y, 8, 50)
    lit, dark = (slope.clip(0, 1) * middle)[..., None], ((-slope).clip(0, 1) * middle)[..., None]
    out = ground * (1 + lit * .2 - dark * .3) + lit * np.array((10, 7, -4)) + dark * np.array((-3, -2, 9))
    crack = np.abs(land.at(1.7, 310, 20) - .5)                                        # dried earth in a few places
    line = ((1 - crack / .008).clip(0, 1) * step(land.at(.9, 90, 260), .5, .7) * step(land.y, 30, 90))[..., None]
    return out * (1 - line * cracks)


def pebbles(ground, where, seed, n=4200, size=1.0):
    rng = np.random.default_rng(seed + 700)
    im, d = layer()
    tone = lambda q: tuple(int(i) for i in np.clip(q, 0, 255))
    for t in np.sort(rng.random(n) ** .8):
        x, y = rng.random() * W, t * (len(ground) - 1)
        if rng.random() > where[int(y), int(x)] * .8 + .05:
            continue
        r = (.7 + 2.6 * t) * rng.uniform(.5, 1.25) * size
        c = ground[int(y), int(x)] * rng.uniform(.82, 1.12) + rng.uniform(-6, 10) * np.array((1, .8, .4))
        box = lambda dx, dy, k: ((x + dx - r * k) * 2, (y + dy - r * .62 * k) * 2, (x + dx + r * k) * 2, (y + dy + r * .62 * k) * 2)
        d.ellipse(box(r * .5, r * .3, 1.05), fill=(52, 40, 40, 120))
        d.ellipse(box(0, 0, 1), fill=(*tone(c * .84), 235))
        d.ellipse(box(-r * .2, -r * .2, .6), fill=(*tone(c * 1.14 + (8, 5, -4)), 230))
    return over(ground, im)


def boulders(a, edge, seed, shapes, groups=7, xs=(0, W)):
    """Weathered stones in loose groups, sunk into the ground and little lighter than it."""
    rng = np.random.default_rng(seed + 300)
    im = grounds.rgb(a)
    spots = []
    for _ in range(groups):
        cx, cy = rng.uniform(*xs), edge + 40 + rng.random() ** 1.2 * (H - edge - 60)
        spots += [(cy + rng.normal(0, 9), cx + rng.normal(0, 46)) for _ in range(rng.integers(1, 5))]
    for cy, cx in sorted(spots):
        if not (edge + 26 < cy < H - 4 and 4 < cx < W - 4):
            continue
        earth = a[int(cy), int(cx)]
        q = np.asarray(shapes[rng.integers(len(shapes))].convert("RGBA")).astype(float)
        if rng.random() < .5:
            q = q[:, ::-1]
        solid = q[..., 3] > 200
        l = lum(q)
        l = (l / max(1., np.percentile(l[solid], 96))).clip(0, 1) ** .8
        l = (lum(earth) - 38 + l * 62 + style.facing(q[..., 3] / 255) * 9)[..., None]
        down = np.arange(len(q))[:, None, None] / len(q)
        sunk = ((down - .5) / .5).clip(0, 1) * .6
        q[..., :3] = l * np.array((1.04, .97, .86)) * (1 - sunk) + earth * .9 * sunk
        w = (8 + 24 * (cy - edge) / (H - edge)) * rng.uniform(.6, 1.3)
        tall = w * q.shape[0] / q.shape[1] * rng.uniform(.6, .9)
        s = style.sized(Image.fromarray(q.clip(0, 255).astype("uint8")), max(6, round(w)), max(4, round(tall)))
        grounds.scatter(im, [s], 1, cy, cy + .5, s.width, s.width, seed, lambda s, w: s, lambda x, t, cx=cx: cx)
    return arr(im)


def desert(back, edge, seed, shapes):
    """Dunes in broad light, wind ripples here and there, a little dry scrub. The meadow behind has dried out too."""
    land = Land(H - edge, seed + 30)
    at, t = land.at, land.t
    ridge = at(.42, 90, 210) * .75 + at(.9, 20, 130) * .25
    light = ((.95 + .08 * t) * (.88 + land.broad * .24))[..., None]
    out = np.array((214, 184, 130), float) * light
    out = lay(out, (228, 202, 152), step(ridge, .46, .72) * .7, light)
    out = lay(out, (196, 158, 106), step(-ridge, -.46, -.26) * .55, light)
    phase = land.v * (5.2 + .3 * at(.6, 10, 10)) + land.u * .5 + at(1.6, 200, 90) * 13
    ripple = np.sin(phase) * step(at(1.1, 280, 160), .44, .66) * step(land.y, 40, 170)
    out += ripple[..., None] * np.array((7, 6.4, 5)) + land.grain(2.4)[..., None]
    out = relief(out, seed + 30, .8, 0)
    out = pebbles(out, step(at(1.8, 60, 40), .6, .8) * .5, seed + 30, 1500)
    out = blades(out * .97, seed + 30, step(at(1.3, 330, 220), .6, .8) * .62, np.zeros_like(t))
    a = back.copy()
    a[edge:] = out
    green = step(YS, 250, 285) * (YS < edge) * step(a[..., 1] - a[..., 2], 24, 60)
    l = lum(a)[..., None]
    a = lay(a, (206, 180, 130), green * .86, .34 + l / 205)
    fade = (np.exp(-land.y / 26))[..., None]
    a[edge:] += (a[edge - 10:edge].mean((0, 1)) - a[edge:edge + 10].mean((0, 1))) * fade
    return boulders(a, edge, seed, shapes, 4)


# ---- painted grounds with things of their own on them ----

def painted(g, seed, middle, fine, sway, tints=(), keep=None):
    """The painting itself with its repeated strokes damped, under broad light and patches of `tints` (colour, share, scale)."""
    land = Land(len(g), seed)
    base, strokes, grains = split(g)
    rough = step(land.at(1.3, 140, 300), .36, .68)[..., None]
    out = base + strokes * middle * (.7 + .6 * rough) + grains * fine * (.7 + .6 * rough)
    out *= (1 + (land.broad * .6 + land.at(.8, 70, 20) * .4 - .5) * sway)[..., None]
    light = lum(out)[..., None] / max(1, lum(out).mean())
    for i, (colour, share, scale) in enumerate(tints):
        out = lay(out, colour, step(land.at(scale, 90 * i + 30, 130 * i + 70), .5, .74) * share, light)
    if keep is not None:
        out = out * (1 - keep[..., None]) + (base + strokes * .85 + grains * .8) * keep[..., None]
    k = step(land.y, 0, 40)[..., None]
    return g * (1 - k) + (out + land.grain(1.8)[..., None]) * k


def wet(g):
    """Puddles and pools: the painting's only blue on the ground."""
    return step(places_blur(((g[..., 2] - g[..., 0]) > 6) * 255., 2.5) / 255, .25, .7)


def airport(g, seed):
    """Grass left and right of the runway, each calmed in its own way."""
    y, x = YS[:len(g)], XS[:len(g)]
    small = tiled(32, seed * 10 + 2)
    ragged = (sample(small, x * .5, y * .9) - .5) * 12 + (sample(small, x * 1.7, y * 2.6) - .5) * 7
    left, right = 613 + ragged, 746 + 3.24 * y + ragged * 1.6
    k = (step(x - left, -5, 5) * step(right - x, -7, 7))[..., None]
    runway = painted(g, seed + 20, .5, .55, .26, (((176, 166, 142), .3, 1.1), ((146, 140, 124), .4, 1.5)))
    grass, _ = grounds.spread(g, k[..., 0] < .02, 10)                                 # no concrete in the grass's own light
    inside = k > .02
    return firm_part(meadow(np.where(inside, grass, g), seed), FIRM) * (1 - k) + runway * k


def firm_part(g, k):
    return firm(g, np.full(g.shape[:2], GROUND), k)


def bocage(g, seed):
    """The lane between the hedges stays as painted."""
    y, x = YS[:len(g)], XS[:len(g)]
    lane = step(170 - np.abs(x - 850), 0, 60) * step(100 - y, 0, 40)
    return meadow(g, seed) * (1 - lane[..., None]) + g * lane[..., None]


# ---- built grounds ----

def road(plain, seed):
    """Trodden earth: broad light and dark places, two worn tracks that come and go, grass at the edges."""
    y, x = YS, XS
    big, mid, small = (tiled(c, seed * 10 + 5 + i) for i, c in enumerate((128, 64, 32)))
    bend = (sample(big, x * .22, np.full_like(x, 9.)) - .5) * 26
    ragged = (sample(small, x * .5, y * .9) - .5) * 20 + (sample(small, x * 1.7, y * 2.6) - .5) * 9
    k = step(y - 452 - bend + ragged, -4, 16) * step(668 + bend * 1.3 - y + ragged, -6, 20)
    tone = (sample(big, x * .3, y * 1.1) - .5) * 34 + (sample(mid, x * .5, y * 1.9) - .5) * 26 + (sample(small, x * 1.4, y * 4) - .5) * 14
    for at, wide in ((520, 11), (610, 16)):
        worn = np.exp(-((y - at - bend * 1.1) / wide) ** 2) * step(sample(mid, x * .3 + at, np.full_like(x, at)), .3, .65)
        tone -= worn * 20
    tone = tone * .8 + np.random.default_rng(seed).normal(0, 6, (H, W)) + (sample(small, x * 4.3, y * 6.1) - .5) * 26
    dirt = np.array((184, 163, 126)) + tone[..., None] * np.array((1, .96, .86))
    grass = step(sample(mid, x * .6 + 50, y * 2.4), .6, .85)
    dirt = dirt * (1 - grass[..., None] * .42) + plain * grass[..., None] * .42
    out = plain * (1 - k[..., None]) + dirt * k[..., None]
    top = 420                                   # gravel on the road, tufts along its edges and where grass has come up
    stony = k * (.25 + .5 * step(sample(mid, x * .9 + 150, y * 2.7), .4, .7))
    out[top:] = pebbles(out[top:], stony[top:], seed + 40, 3600, .55)
    out[top:] = blades(out[top:], seed + 40, (.42 + .38 * np.maximum(1 - np.abs(k * 2 - 1), grass * k * .6))[top:], np.zeros((H - top, W)))
    return out


def concrete(seed, long, rows, tone=(168, 162, 148)):
    """Slabs over the whole picture: every one a little different, stains, streaks of tyres, joints that lean with the view.
    rows: the joints that run along the picture."""
    rng = np.random.default_rng(seed)
    big, mid, small = (tiled(c, seed * 10 + i) for i, c in enumerate((128, 64, 32)))
    y, x = YS, XS
    reach = .5 + .5 * (y - 380) / 320
    along = (x - W / 2) / np.maximum(reach, .3)
    lane = np.searchsorted(rows, np.arange(H))[:, None]
    s = along / long + rng.random(len(rows) + 1)[lane]
    n = np.floor(s).astype(int)
    own = rng.normal(0, 1, (len(rows) + 1, 64))[lane, n % 64]
    far_u, far_v = along * .6, 74 / np.maximum(reach, .3) ** 2
    broad = sample(big, far_u * .5, far_v * 1.6) * .6 + sample(mid, far_u * .8 + 90, far_v * 2.6) * .4 - .5
    stain = step(sample(mid, far_u * 1.3 + 40, far_v * 4 + 30) * .7 + sample(small, far_u * 2.1, far_v * 6) * .3, .6, .84)
    streak = sample(small, x * .09, y * 2.3 / np.maximum(reach, .3)) - .5
    grit = sample(small, x * 11.3, y * 13.7) - .5
    l = broad * 34 + own * 4 - stain * 17 + streak * 9 + grit * 24 + rng.normal(0, 5, (H, W))
    worn = .45 + .55 * step(sample(mid, x * .7 + 200, y * 1.9), .3, .7)
    gap = np.abs(s - np.round(s)) * long * reach
    joint = np.exp(-(gap / 1.3) ** 2)
    for row in rows:
        joint = np.maximum(joint, np.exp(-((y - row - (sample(small, x * .3, np.full_like(x, row)) - .5) * 2) / 1.2) ** 2))
    crack = np.abs(sample(mid, far_u * 1.1 + 300, far_v * 3 + 170) * .8 + sample(small, x * .9, y * 1.8) * .2 - .5)
    crack = (1 - crack / .0045).clip(0, 1) * step(sample(big, far_u * .7 + 250, far_v + 60), .55, .75)
    l = l - joint * worn * 28 - crack * 24
    out = np.array(tone, float) + l[..., None] * np.array((1, .98, .9))
    weed = (joint * step(sample(mid, x * .8 + 70, y * 2.2 + 10), .62, .8) * .6)[..., None]
    return out * (1 - weed) + np.array((104, 116, 62)) * weed


def autobahn(plain, seed):
    out, small = plain.copy(), tiled(32, seed * 10 + 2)
    slab = concrete(seed, 230, (496, 630), (163, 157, 143))
    for y0, y1 in ((456, 536), (572, 690)):
        wob = (sample(small, XS * .8, YS * 1.7 + y0) - .5) * 5
        k = (step(YS - y0 + wob, -2, 2) * step(y1 + wob - YS, -2, 2))[..., None]
        verge = (np.exp(-((YS - y1 - 4) / 5).clip(0) ** 2) * (YS >= y1))[..., None]
        out = (out * (1 - verge * .24)) * (1 - k) + slab * k
        for row, wide in ((y0 + 5, 1.3), (y1 - 6, 1.8)):                              # painted edge lines, worn
            line = np.exp(-((YS - row) / wide) ** 4) * step(sample(small, XS * .7 + row, YS * 2), .3, .7) * .5
            out = lay(out, (222, 217, 200), line, 1)
    return out


def rail(plain, seed):
    """Two tracks: no sleeper is like the next, grass creeps into the ballast."""
    out = plain.copy()
    rng = np.random.default_rng(seed)
    mid, small = tiled(64, seed * 10 + 1), tiled(32, seed * 10 + 2)
    for y, s in ((452, 1.0), (606, 1.75)):
        ragged = (sample(small, XS * .5, YS * .9 + y) - .5) * 9 * s + (sample(small, XS * 1.7, YS * 2.6) - .5) * 5 * s
        bed = step(YS - y + 24 * s + ragged, -3, 9) * step(y + 22 * s + ragged - YS, -3, 9)
        stones = (sample(small, XS * 5.1 / s, YS * 7.3 / s) - .5) * 66 + rng.normal(0, 14, (H, W)) + (sample(mid, XS * .5, YS * 2) - .5) * 30
        gravel = np.array((146, 135, 119)) + stones[..., None] * np.array((1, .97, .9))
        k = bed * (1 - step(sample(mid, XS * .7 + 40, YS * 2.4 + y), .68, .9) * .3)
        out = out * (1 - k[..., None]) + gravel * k[..., None]
        width = 17 * s
        lean = (XS - 640) * (1 + (YS - y) * .0007) / width
        n = np.floor(lean).astype(int) % 128
        shift, wide, tone, long = rng.normal(0, .06, 128)[n], rng.normal(.46, .04, 128)[n], rng.normal(0, 7, 128)[n], rng.normal(14, 1.2, 128)[n] * s
        part = np.abs(lean % 1 - .5 - shift)
        tie = step(wide / 2 - part, -.03, .03) * step(long - np.abs(YS - y), -.8, .8)
        wood = np.array((112, 90, 68)) + (tone + (sample(small, XS * .8, YS * 6) - .5) * 46)[..., None]
        wood = wood * (1 - .35 * step(YS - y - long + 4, 0, 3))[..., None]
        out = out * (1 - tie[..., None] * .92) + wood * tie[..., None] * .92
        for dy in (-8 * s, 7 * s):
            thick = 2.4 * s
            row = (YS - y - dy) / thick
            sheen = 158 + (sample(mid, XS * .4, np.full_like(XS, y + dy)) - .5) * 40
            top = np.array((1, 1.02, 1.03)) * sheen[..., None]
            for lo, hi, colour, share in ((-1, -.3, top, .95), (-.3, .7, (98, 82, 70), .95), (.7, 1.7, (60, 50, 42), .45)):
                k = ((row >= lo) & (row < hi))[..., None] * share
                out = out * (1 - k) + np.asarray(colour, float) * k
    return out


def deck(back, edge, seed):
    """A stone bridge: its parapet on the far side, a gutter, then the roadway."""
    out, small = back.copy(), tiled(32, seed * 10 + 2)
    out[edge + 26:] = concrete(seed, 250, (434, 500, 590), (158, 153, 142))[edge + 26:]
    rng = np.random.default_rng(seed)
    y = YS - edge
    post = ((XS + 40) % 64) < 17
    tone = (rng.normal(0, 7, 32)[((XS + 40) // 64).astype(int)] + (sample(small, XS * 2.1, YS * 3.7) - .5) * 24)[..., None]
    side = ((XS + 40) % 64 >= 14) & post
    for lo, hi, colour, where in ((2, 26, (170, 163, 146), post), (2, 26, (112, 106, 96), side), (10, 22, (146, 140, 126), ~post),
                                  (0, 5, (192, 185, 167), True), (5, 7, (116, 110, 100), True)):
        m = (y >= lo) & (y < hi) & where
        out[m] = (np.array(colour, float) + tone)[m]
    shade = (1 - .3 * np.exp(-((y - 26).clip(0) / 9) ** 2) * (y >= 26))[..., None]
    return out * shade


def sea(back, edge, seed):
    """Open water: waves of all lengths lying on the surface, seen flat; light on their near faces, few small crests."""
    t = ((YS - edge + 1) / (H - edge)).clip(1e-4, 1)
    dist = 1 / (t + .05)
    u, v = (XS - W / 2) * dist * .055, dist * 26
    big, mid, small = (tiled(c, seed * 10 + i) for i, c in enumerate((128, 64, 32)))
    warp = sample(mid, u * 2.1 + 40, v * 2.6) * 60
    height = 0
    for f, cell, k, m, ox, tall, lean in ((mid, 64, 7, 17, 20, .5, .3), (small, 32, 9, 21, 130, .6, -.24), (small, 32, 21, 43, 250, .62, .2),
                                          (small, 32, 44, 84, 330, .5, -.3), (small, 32, 90, 150, 70, .34, .15)):
        wide, deep = cell / (dist * .055 * k), cell / (dist ** 2 * 26 / (H - edge) * m)          # size of a wave in pixels
        wave = sample(f, u * k + warp + ox + v * m * lean, v * m + warp + ox - u * k * lean) - .5
        height = height + wave * tall * step(np.minimum(wide, deep * 1.6), 1.5, 5)
    fade = (t * 5).clip(.25, 1)
    patch = sample(big, u * 1.3, v * 1.7) - .5                                        # squalls darken, calms shine
    k = t[..., None] ** .6
    c = np.array((58, 100, 146.)) * (1 - k) + np.array((38, 86, 116.)) * k
    c = c + (height * fade)[..., None] * np.array((34, 50, 52.)) + (patch * (.35 + .65 * t))[..., None] * np.array((20, 28, 28.))
    crest = step(height, .34, .6) * step(sample(mid, u * 5, v * 6 + 40), .5, .72) * step(t, .08, .4) * .55
    c = lay(c, (196, 216, 222), crest, 1)
    haze = (np.exp(-(YS - edge).clip(0) / 9) * .5)[..., None]
    c = c * (1 - haze) + np.array((128, 168, 206.)) * haze
    return np.where((YS >= edge)[..., None], c + np.random.default_rng(seed).normal(0, 1.4, (H, W))[..., None], back)


# ---- mountains ----

def slopes(floor, edge, seed, rock):
    """The first version's two slopes of painted rock (grounds.slopes), calmer and in the common light; at the foot the rock
    breaks up into scree that lies on the floor. Returns the picture and the share of rock, 0-1."""
    tex = arr(rock.convert("RGB").resize((620, 620), LANCZOS))
    out, whole = floor.copy(), np.zeros((H, W))
    for side in (0, 1):
        x = XS if side == 0 else W - 1 - XS
        cloud = lambda cell, i: grounds.cloudy(cell, i + side) - .5
        n = cloud(90, 21) * 74 + cloud(22, 23) * 26 + cloud(8, 25) * 9
        crest = edge - 176 + x * .36 + n[:1].repeat(H, 0) * .9
        base = edge + 14 + (470 - x) * 1.02 + n * .5
        far = (x / 505).clip(0, 1)
        k = 1.5 - .5 * far
        col = tex[((YS - crest) / k * .9 + x * .32).astype(int) % 620, (x / k + side * 211).astype(int) % 620]
        light = (1.04 if side == 0 else .86) + cloud(60, 27) * .3
        light = light * (1 - .3 * np.exp(-((base - YS) / 60).clip(0, 9)))
        col = calm(col, .8, 104) * light[..., None]
        l = lum(col)[..., None]
        sun = ((l - 104) / 90).clip(-1, 1)
        col = l + (col - l) * .86 + sun.clip(0) * np.array((8, 5, -6)) + (-sun).clip(0) * np.array((-3, 0, 11))
        moss = (cloud(40, 29) * 4 + cloud(7, 31) * 2.2 - .3).clip(0, .6) * step(170 - l[..., 0], 0, 70)
        col = lay(col, (92, 110, 50), moss, .5 + l / 200)
        col = lay(col, (150, 168, 190), .16 * far, 1)
        ragged = cloud(26, seed + 2) * 60 + cloud(9, seed + 4) * 34 + cloud(4, seed + 6) * 16
        share = step(base - 16 + ragged - YS, -3, 5) * step(YS - crest, -.8, .8) * step(505 - x, 0, 3)
        reach = np.exp(-((YS - base + 14).clip(0) / 46)) * (YS > edge + 8) * step(540 - x, 0, 60)
        top = edge + 8
        out[top:] = pebbles(out[top:], reach[top:] * .95, seed + side, 5200, 1.5)
        out = out * (1 - np.exp(-((YS - base + 10).clip(0) / 18)) * .3 * (YS > edge + 8) * step(530 - x, 0, 40))[..., None]
        out = out * (1 - share[..., None]) + col * share[..., None]
        whole = np.maximum(whole, share)
    return out, whole


# ---- all together ----

# What is painted together, and the legacy pictures it is made from.
JOBS = {**{f"meadow {i}": ("plain", "road", "autobahn", "rail") for i in range(VERSIONS)},
        **{f"forest {i}": ("forest",) for i in range(VERSIONS)}, **{f"rough {i}": ("rough", "plain") for i in range(VERSIONS)},
        "mountain": ("mountain", "plain"), "water": ("river", "bridge", "sea", "seabridge"),
        **{n: (n,) for n in ("desert", "city", "capital", "port", "airport", "fort", "swamp", "bocage", "sky")}}
# Grounds that keep their painting: seed, share of the strokes and of the grain, sway of the light, patches; do puddles stay?
KEPT = {"city": (6, .42, .7, .3, (((164, 140, 108), .4, 1.2), ((186, 172, 146), .4, 1.5), ((134, 128, 78), .3, 1.4)), True),
        "capital": (7, .5, .85, .22, (((186, 174, 154), .35, 1.0), ((168, 164, 156), .4, 1.4)), False),
        "port": (8, .36, .85, .34, (((158, 146, 128), .4, 1.1), ((116, 112, 112), .35, 1.4)), True),
        "river": (10, .56, .95, .2, (), False),
        "fort": (11, .36, .55, .34, (((168, 126, 80), .4, 1.0), ((190, 160, 108), .45, 1.4), ((132, 130, 66), .42, 1.2)), False),
        "swamp": (12, .5, .62, .32, (((92, 112, 50), .4, 1.1), ((140, 130, 66), .36, 1.5)), True)}


def paint(job, pictures, parts, sky, far):
    """One job of JOBS: {name: RGBA array}. parts: stones and rock from art/hd."""
    what = {n: a[..., 3] for n, a in pictures.items()}
    old = {n: a[..., :3].astype(float) for n, a in pictures.items()}
    edge = {n: int(np.nonzero((k <= GROUND).any(1))[0][0]) if (k <= GROUND).any() else H for n, k in what.items()}
    shapes, rock = parts
    kind, _, number = job.partition(" ")
    i = int(number or 0)
    tail, seed = f"_{i}" if i else "", i + 1
    new = {}

    def on(name, front, k=1.0):
        """front: the open ground from its far edge down."""
        a = old[name].copy()
        a[edge[name]:] = front
        return a if k == 1 else firm(a, what[name], k)

    def kept(name):
        g = old[name][edge[name]:]
        number, middle, fine, sway, tints, pools = KEPT[name]
        return on(name, painted(g, number, middle, fine, sway, tints, wet(g) if pools else None), SOFT)

    if kind == "meadow":
        plain = new["plain" + tail] = on("plain", meadow(old["plain"][edge["plain"]:], seed), FIRM)
        new["road" + tail] = road(plain, seed)
        if not i:
            new.update(autobahn=autobahn(plain, 14), rail=rail(plain, 15))
    elif kind == "forest":
        front, bush = forest(old["forest"][edge["forest"]:], FOREST_SEEDS[i])
        a = new["forest" + tail] = on("forest", front, SOFT)
        near = a[edge["forest"]:]
        near += (calm(old["forest"], SOFT, 60)[edge["forest"]:] - near) * bush[..., None]           # the same bushes in all versions
    elif kind == "rough":
        new["rough" + tail] = boulders(on("rough", waste(old["plain"][edge["plain"]:], seed, ROUGH), SOFT), edge["rough"], seed, shapes)
    elif kind == "desert":
        new["desert"] = desert(old["desert"], edge["desert"], 5, shapes)
    elif kind == "airport":
        new["airport"] = on("airport", airport(old["airport"][edge["airport"]:], 9))
    elif kind == "bocage":
        new["bocage"] = on("bocage", bocage(old["bocage"][edge["bocage"]:], 13))
    elif kind == "water":
        new["river"] = kept("river")
        new["sea"] = sea(old["sea"], edge["sea"], 16)
        parapet = int(np.nonzero((what["seabridge"] == GROUND).any(1))[0][0])
        new.update(bridge=deck(new["river"], parapet, 17), seabridge=deck(new["sea"], parapet, 17))
    elif kind == "mountain":
        e = edge["mountain"]
        bare = old["plain"].copy()
        bare[e:] = waste(old["plain"][edge["plain"]:], PASS_SEED, PASS)
        bare = boulders(firm(bare, what["plain"], SOFT), e, PASS_SEED, shapes, 6, (330, W - 330))
        new["mountain"], share = slopes(bare, e, 18, rock)
        what["mountain"] = np.where(share > .5, FAR, what["plain"])
    elif kind == "sky":
        new["sky"] = old["sky"]
    else:
        new[kind] = kept(kind)
    out = {}
    for name, a in new.items():
        k = what[name.split("_")[0]]
        out[name] = np.dstack([distance(a, k, sky, far).clip(0, 255).astype("uint8"), k])
    return out


def apply(images, load):
    old = {n: np.asarray(images["bg_" + n].convert("RGBA")) for n in {n for need in JOBS.values() for n in need}}
    parts = [c.crop(c.getbbox()) for c in grounds.cells(load("features"), 4, 4)[12:]], load("mountain")
    sky = lum(grounds.heaven(load("bg-sky").convert("RGB"))[:260]).mean()
    far = lum(old["plain"].astype(float))[old["plain"][..., 3] == FAR].mean() * .7 + sky * .3      # a little into the haze
    with ProcessPoolExecutor(min(8, os.cpu_count() or 1)) as pool:
        todo = [pool.submit(paint, job, {n: old[n] for n in need}, parts, sky, far) for job, need in JOBS.items()]
        for done in todo:
            images.update({"bg_" + n: Image.fromarray(a) for n, a in done.result().items()})
    # The bushes before the nearest rank are those of the backdrop itself.
    strip = images["bg_forest"].crop((0, 660, W, H)).convert("RGB")
    strip.putalpha(images["fg_forest"].getchannel("A"))
    images["fg_forest"] = strip
