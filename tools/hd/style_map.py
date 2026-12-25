"""The ground of the map in the painted style (docs/notes/hd-art.md, "Style" and "Terrain").

Towns, forts, ports and airfields stand on dark trodden earth; what lies under snow has the same shape and place as in summer.
"""
import re

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import places
from style import (EARTH, FOREST, MAP_GROUND, MAP_PLACE, ROOF, SLATE, WALL, blur, calmer, cloud, facing, lum, picture, ramp, sized, step)

K = 4                                           # painting scale
TERRAIN = re.compile(r"(tex_|tree|peak|stone|bush|reed)")
SUN, SHADE, MEADOW = np.array((20, 9, -20)), np.array((-7, -2, 13)), np.array((58, 92, 26))

# Dark to light, as the tones in style.py.
SNOW = ((96, 112, 142), (136, 150, 174), (172, 181, 193), (202, 203, 201), (222, 218, 207))
SOOT = ((20, 16, 22), (44, 36, 38), (78, 62, 54), (116, 94, 76), (150, 128, 102))
ASH = ((38, 36, 28), (58, 52, 38), (80, 70, 50), (100, 88, 62))
TRODDEN = ((122, 112, 98), (146, 137, 122), (168, 160, 146), (186, 180, 168))    # earth and snow mixed
STONE = ((36, 36, 46), (70, 67, 72), (112, 104, 96), (148, 136, 114), (178, 164, 132), (200, 186, 150))
IRON = ((18, 20, 30), (40, 46, 56), (66, 76, 84), (96, 106, 106), (126, 132, 122), (154, 154, 134))
HALL = ((24, 30, 38), (46, 58, 60), (74, 88, 80), (106, 118, 98), (138, 144, 114), (166, 168, 132))
TURF = ((30, 48, 20), (54, 76, 24), (82, 106, 32), (112, 134, 44), (136, 152, 60))
DIRT = ((32, 26, 28), (62, 48, 40), (98, 78, 56), (134, 110, 76), (162, 138, 98))
WOOD = ((36, 28, 32), (68, 50, 42), (104, 78, 54), (136, 106, 70), (160, 132, 88))
KINDS = {"wall": WALL, "red": ROOF, "slate": SLATE, "stone": STONE, "iron": IRON, "hall": HALL, "turf": TURF, "dirt": DIRT,
         "wood": WOOD, "soot": SOOT}

TOWN = ((0, 16, 58, .56), (4, 95, 50, .5), (1, 12, 82, .6), (6, 101, 80, .56), (2, 30, 92, .5), (5, 82, 93, .52))   # tree, x, foot, size
CAPITAL = ((3, 12, 70, .52), (6, 110, 66, .5), (1, 18, 92, .56), (2, 104, 92, .54), (0, 38, 101, .42), (5, 86, 101, .44))
FORT = ((1, 9, 44, .42), (5, 94, 60, .44), (2, 13, 78, .4))


# ---- painting ----

def paint(t, sun, down, tones, seed, meadow=.4):
    """Tones by brightness, warm towards the light, cold away from it, green from the meadow below."""
    h, w = t.shape
    dab = (cloud(h, w, 14, seed) - .5) * .7 + (cloud(h, w, 7, seed + 1) - .5) * .3
    warm = (sun.clip(0, 1) * .7 + (t - .5).clip(0, .5) * 1.1 + dab * .5).clip(0, 1)
    cold = ((-sun).clip(0, 1) * .6 + (.5 - t).clip(0, .5) * 1.1 - dab * .5).clip(0, 1)
    col = ramp(t, tones) + warm[..., None] * SUN + cold[..., None] * SHADE
    k = (((down - .55) / .45).clip(0, 1) * (1 - t) * meadow)[..., None]
    return col * (1 - k) + MEADOW * k


def finish(col, solid, w, seed):
    a = np.asarray(sized(picture(col, solid * 255), w)).astype("float32")
    detail = a[..., :3] - np.dstack([blur(a[..., k], 1) for k in range(3)])
    a[..., :3] += np.minimum(detail * .45, 7)   # dark lines get crisper, light ones do not flare
    a[..., :3] += np.random.default_rng(seed).normal(0, 1, a.shape[:2])[..., None] * np.array((4.5, 3.5, -2))
    return picture(a[..., :3], a[..., 3])


def lit(im, w):
    """(pixels, brightness 0-1, outline, facing, height) of a picture at painting scale."""
    a = np.asarray(sized(im, w * K)).astype("float32")
    solid, l = a[..., 3] / 255, lum(a)
    lo, hi = np.percentile(l[solid > .8], (3, 98))
    t = ((l - lo) / (hi - lo)).clip(0, 1)
    gy, gx = np.gradient(blur(solid, min(solid.shape) * .11))
    sun = gx * .62 + gy * .78
    sun = sun / (np.abs(sun).max() + 1e-6)
    down = np.arange(len(t))[:, None] / len(t)
    broad = blur(t, 5)
    return a, (broad + (t - broad) * .85 + sun * .16 + (.45 - down) * .1).clip(0, 1), solid, sun, down


def buildings(im, w, red, tones, seed, burnt=False):
    a, t, solid, sun, down = lit(im, w)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    roof = (r > g * 1.32) if red else (b > r * 1.1)
    leaf = (g > r * 1.12) & (g > b * 1.2)
    roof, leaf = (blur(m.astype("float32"), 1.4)[..., None] for m in (roof, leaf))
    col = paint(t * .96, sun, down, WALL, seed, .25) * (1 - roof) + paint((t * 1.1 + .05).clip(0, 1), sun, down, tones, seed + 3, .15) * roof
    col = col * (1 - leaf) + ramp(t, FOREST) * leaf
    if burnt:
        t, hole, solid = burn(t, solid, seed)
        col = paint(t, sun, down, SOOT, seed, .1) * .74 + col * .26 * (.5 + t * .5)[..., None]
        col = col * (1 - hole[..., None]) + ramp(t, SOOT) * hole[..., None]
    return finish(col, solid, w, seed)


def burn(t, solid, seed):
    """Roofs fallen in, broken wall heads around the holes, a ragged skyline, rubble at the foot."""
    h, w = t.shape
    rough, fine = cloud(h, w, 26, seed + 11), cloud(h, w, 7, seed + 12)
    down = np.arange(h)[:, None] / h
    inside = step(blur(solid, 4), .7, .98)
    hole = step(rough + (fine - .5) * .3, .5, .56) * inside * step(down, .95, .7)
    head = (step(rough + (fine - .5) * .3, .43, .5) * inside - hole).clip(0, 1)
    t = t * .74 * (1 - hole) + (fine * .3) * hole
    t = t + head * .34 * fine
    rubble = step(down, .62, .86) * step(cloud(h, w, 9, seed + 13), .5, .7)
    t = t * (1 - rubble) + (.24 + cloud(h, w, 5, seed + 14) * .6) * rubble
    first = np.where((solid > .5).any(0), (solid > .5).argmax(0), h)
    bite = (cloud(1, w, 13, seed + 15)[0] - .3).clip(0, 1) * h * .16
    return t.clip(0, 1), hole, solid * (np.arange(h)[:, None] >= first + bite)


def snowed(im, amount, seed, top=.16, reach=(35, 88), frost=0):
    """Snow on what looks up or to the light, and along the upper edge of every column; blue in the shade.
    frost: how far the dark parts rise, so that units stand out in a wood full of snow."""
    a = np.asarray(im.convert("RGBA")).astype(float)
    h, w = a.shape[:2]
    solid = a[..., 3] > 100
    l = lum(a)
    lo, hi = np.percentile(l[solid], reach)
    t = ((l - lo) / max(1, hi - lo)).clip(0, 1)
    first = np.where(solid.any(0), solid.argmax(0), h)
    depth = np.arange(h)[:, None] - first[None]
    lies = np.maximum(t * .92, (1 - depth / max(2, h * top)).clip(0, 1) * (depth >= 0))
    lies = (lies * (.72 + cloud(h, w, max(3, w // 12), seed) * .6) * amount).clip(0, .92)[..., None]
    snow = ramp((.42 + t * .34 + facing(solid.astype(float)) * .24).clip(0, 1), SNOW)
    cold = (a[..., :3] * .9 + np.array((4, 8, 16))) * (1 - frost) + np.array((132, 148, 158)) * frost
    return picture(cold * (1 - lies) + snow * lies, a[..., 3])


# ---- places ----

def patch(w, h, seed, tones=EARTH, wide=.46, high=.36, middle=.62):
    """Trodden earth that frays into the grass. Below alpha 141 the program takes a pixel for ground."""
    x, y = np.meshgrid(np.arange(w), np.arange(h))
    d = ((x - w / 2) / (w * wide)) ** 2 + ((y - h * middle) / (h * high)) ** 2
    d = d + (cloud(h, w, 13, seed) - .5) * .9 + (cloud(h, w, 4, seed + 1) - .5) * .5
    return picture(ramp((.5 + (cloud(h, w, 5, seed + 2) - .5) * .8).clip(0, 1), tones), ((1 - d) * 300).clip(0, 132))


def settle(ground, house, foot, trees, spots):
    """The building in the middle, its lower edge `foot` rows above the picture's, among trees."""
    w, h = ground.size
    things = [(h - foot, house, w // 2)] + [(y, sized(trees[n], round(trees[n].width * k)), x) for n, x, y, k in spots]
    for y, im, x in sorted(things, key=lambda q: q[0]):
        ground.alpha_composite(im, (max(0, x - im.width // 2), max(0, y - im.height)))
    return ground


class Sketch:
    """A small oblique drawing in tones and materials, without outlines: x to the right, y down the picture."""

    def __init__(self, w, h):
        self.w = w
        self.tone, self.kind, self.white, self.solid = (Image.new("L", (w * K, h * K)) for _ in range(4))

    def _each(self, kind, tone, snow):
        values = (round(255 * min(1, max(0, tone))), list(KINDS).index(kind), round(255 * snow), 255)
        return [(ImageDraw.Draw(im), v) for im, v in zip((self.tone, self.kind, self.white, self.solid), values)]

    def poly(self, pts, kind, tone, snow=0):
        for d, v in self._each(kind, tone, snow):
            d.polygon([(x * K, y * K) for x, y in pts], fill=v)

    def line(self, pts, kind, tone, width=1.0, snow=0):
        for d, v in self._each(kind, tone, snow):
            d.line([(x * K, y * K) for x, y in pts], fill=v, width=max(1, round(width * K)), joint="curve")

    def disc(self, x, y, rx, ry, kind, tone, snow=0):
        for d, v in self._each(kind, tone, snow):
            d.ellipse(((x - rx) * K, (y - ry) * K, (x + rx) * K, (y + ry) * K), fill=v)

    def block(self, x, y, w, depth, h, kind, tone=.5, snow=.9, slant=1.5):
        """Front h high on the ground line y, top going back `depth`, the right side in the shade."""
        self.poly([(x, y - h), (x + w, y - h), (x + w, y), (x, y)], kind, tone)
        self.poly([(x + w * .7, y - h), (x + w, y - h), (x + w, y), (x + w * .7, y)], kind, tone - .1)
        self.poly([(x, y - h), (x + w, y - h), (x + w - slant, y - h - depth), (x + slant, y - h - depth)], kind, tone + .32, snow)

    def house(self, x, y, w, depth, h, roof):
        self.poly([(x, y - h), (x + w, y - h), (x + w, y), (x, y)], "wall", .62)
        self.poly([(x + w * .66, y - h), (x + w, y - h), (x + w, y), (x + w * .66, y)], "wall", .5)
        ridge, back = y - h - depth * .55, y - h - depth
        self.poly([(x + .6, ridge), (x + w - .6, ridge), (x + w, back), (x, back)], roof, .86, 1)
        self.poly([(x - .7, y - h + .5), (x + w + .7, y - h + .5), (x + w - .6, ridge), (x + .6, ridge)], roof, .55, .8)
        self.line([(x, y - h + .9), (x + w, y - h + .9)], "wall", .16, .7)
        for i in range(int(w // 3.4)):
            left, right, top, low = x + 1.2 + i * 3.4, x + 2.5 + i * 3.4, y - h * .66, y - h * .26
            self.poly([(left, top), (right, top), (right, low), (left, low)], "wall", .1)

    def barrel(self, x, y, w, depth, h):
        """Round-roofed hall, its doors to the front."""
        arc = [(np.cos(a), np.sin(a)) for a in np.linspace(np.pi, 0, 15)]
        for (c0, s0), (c1, s1) in zip(arc, arc[1:]):
            up, side = (s0 + s1) / 2, -(c0 + c1) / 2
            pts = [(x + w / 2 * (1 + c), y - h * s - back) for c, s, back in ((c0, s0, 0), (c1, s1, 0), (c1, s1, depth), (c0, s0, depth))]
            self.poly(pts, "hall", .3 + .34 * up + .3 * side, max(0, up - .3) * 1.4)
        front = [(x + w / 2 * (1 + c), y - h * s) for c, s in arc]
        self.poly(front, "hall", .6)
        self.poly([(x + w / 2 * (1 + c * .72), y - h * s * .74) for c, s in arc], "iron", .1)
        self.line([(x + w * .5, y - h * .72), (x + w * .5, y)], "hall", .32, .8)
        self.line(front, "hall", .8, .7, .6)

    def burn(self, seed):
        """As burn() for a painted picture; the piers and the ground stay whole."""
        kind, tone, solid = (np.asarray(im).astype(float) for im in (self.kind, self.tone, self.solid))
        names = list(KINDS)
        built = np.isin(kind, [names.index(n) for n in ("wall", "red", "slate", "hall", "iron")]) & (solid > 128)
        t, hole, left = burn(tone / 255, built.astype(float), seed)
        soot = built & ((hole > .5) | (cloud(*tone.shape, 18, seed + 5) > .42))
        white = np.asarray(self.white) * np.where(built, .45, 1) * np.where(hole > .5, .5, 1)
        gone = built & (left < .5)
        self.tone = Image.fromarray(np.where(built, t * 255, tone * .82).clip(0, 255).astype("uint8"))
        self.kind = Image.fromarray(np.where(soot, names.index("soot"), kind).astype("uint8"))
        self.white = Image.fromarray(white.clip(0, 255).astype("uint8"))
        self.solid = Image.fromarray(np.where(gone, 0, solid).astype("uint8"))

    def painted(self, seed, snow):
        solid = np.asarray(self.solid) / 255
        h, w = solid.shape
        t = np.asarray(self.tone) / 255 + (cloud(h, w, 9, seed) - .5) * .13 + (cloud(h, w, 30, seed + 1) - .5) * .12
        t, sun, down = t.clip(0, 1), facing(solid) * .7, np.arange(h)[:, None] / h
        kind, col = np.asarray(self.kind), np.zeros((h, w, 3))
        for i, tones in enumerate(KINDS.values()):
            here = kind == i
            if (here & (solid > 0)).any():
                col[here] = paint(t, sun, down, tones, seed + 2 * i, .2)[here]
        if snow:
            lies = blur(np.asarray(self.white) / 255, 1.5) * (.62 + cloud(h, w, 11, seed + 7) * .6)
            lies = lies.clip(0, .93)[..., None]
            col = (col * .9 + np.array((4, 8, 16))) * (1 - lies) + ramp((t * .62 + .3).clip(0, 1), SNOW) * lies
        for k in range(3):                      # the colour goes on below the outline: no dark fringe
            col[..., k] = np.where(solid > 0, col[..., k], blur(col[..., k] * solid, 2) / np.maximum(blur(solid, 2), .02))
        return finish(col, solid, self.w, seed)


def hangar(ruin, snow):
    s = Sketch(62, 30)
    for x in (1, 17.5, 34):
        s.barrel(x, 28.5, 15.5, 10, 11)
    s.house(52, 28.5, 8.5, 5, 10, "slate")
    s.poly([(53, 17.5), (59.6, 17.5), (59.6, 13.6), (53, 13.6)], "iron", .34)       # control tower
    s.poly([(52.2, 13.8), (60.4, 13.8), (59.4, 11.4), (53.2, 11.4)], "slate", .8, .9)
    if ruin:
        s.burn(5)
    return settle(patch(82, 42, 91, earth(ruin, snow), .47, .46, .6), s.painted(61, snow), 2, (), ())


def earth(ruin, snow):
    return TRODDEN if snow else ASH if ruin else EARTH


def port(ruin, snow):
    s = Sketch(92, 70)
    s.poly([(2, 15), (90, 9), (91, 28), (3, 31)], "stone", .12)
    s.poly([(2, 12), (18, 5), (89, 5), (91, 24), (3, 27)], "stone", .66, .8)
    s.line([(3, 26.6), (91, 23.6)], "stone", .86, .8, .5)
    for x, end in ((11, 60), (37, 66), (63, 58)):                          # piers
        s.poly([(x, 27), (x + 11, 26), (x + 11, end + 4), (x, end + 4)], "stone", .1)
        s.poly([(x, 25), (x + 11, 24), (x + 11, end), (x, end)], "stone", .62, .8)
        s.poly([(x + 8.6, 25), (x + 11, 25), (x + 11, end), (x + 8.6, end)], "stone", .48, .6)
        s.line([(x + .7, 26), (x + .7, end - .5)], "stone", .84, .8)
        s.line([(x + 4.6, 26), (x + 4.6, end - 2)], "wood", .3, .7)
        for y in range(30, end - 2, 6):
            s.disc(x + 9.8, y, .8, .7, "iron", .14)
    for x, w, roof in ((8, 18, "red"), (29, 21, "slate"), (54, 18, "red")):
        s.house(x + 2, 21, w - 2, 9, 6.5, roof)
    for x in (47, 21):                                                     # cranes
        if ruin and x == 47:
            s.line([(x - 4, 36), (x + 12, 31), (x + 19, 34)], "iron", .34, 1.3)
            continue
        s.line([(x, 35), (x + 3, 20), (x + 6, 35)], "iron", .3, 1.1)
        s.line([(x + 3, 21), (x + 17, 13.5)], "iron", .5, 1.3)
        s.line([(x + 3, 21), (x - 3, 24)], "iron", .4, 1.3)
        s.line([(x + 16, 14), (x + 16, 25)], "iron", .22, .45)
    for x, y, n in ((26, 35, 25), (52.5, 39, 23), (78, 33, 25)):             # ships at the piers
        if ruin and x != 52.5:
            continue
        hull = [(x, y), (x + 3.6, y - 4.6), (x + 7.2, y), (x + 7.2, y + n - 3), (x + 5.2, y + n), (x + 2, y + n), (x, y + n - 3)]
        s.poly([(a + .8, b + 1.6) for a, b in hull], "iron", .06)
        s.poly(hull, "iron", .42)
        s.poly([(x + 1.3, y + .6), (x + 3.6, y - 2.6), (x + 5.9, y + .6), (x + 5.9, y + n - 4), (x + 1.3, y + n - 4)], "wood", .6, .6)
        s.block(x + 1.6, y + n * .74, 4, n * .22, 2.6, "wall", .52, .8, .3)
        s.disc(x + 3.6, y + n * .5, 1.3, 1.1, "red", .5)
        s.disc(x + 3.6, y + n * .5 - .3, .7, .5, "iron", .1)
    if ruin:
        s.burn(9)
    return s.painted(67, snow)


def fort(trees, snow):
    s = Sketch(86, 62)
    corners = (4, 27), (16, 9), (36, 2), (56, 2), (76, 10), (85, 28), (77, 47), (57, 58), (32, 58), (12, 47)
    ring = [(x * .95 + 1, y * .92 + 3) for x, y in corners]
    cx, cy = 43, 31

    def at(p, k, up=0):
        return cx + (p[0] - cx) * k, cy + (p[1] - cy) * k - up
    pairs = list(zip(ring, ring[1:] + ring[:1]))
    for p, q in pairs:                          # turf outside, a stone wall inside
        nx, ny = (p[0] + q[0]) / 2 - cx, ((p[1] + q[1]) / 2 - cy) * 1.4
        sun = -(nx * .62 + ny * .78) / np.hypot(nx, ny)
        s.poly([p, q, at(q, .87, 3), at(p, .87, 3)], "turf", .5 + sun * .3, .42 + sun * .2)
        s.poly([at(p, .87, 3), at(q, .87, 3), at(q, .8, 3), at(p, .8, 3)], "stone", .74 + sun * .14, .5)
    s.poly([at(p, .8, 3) for p in ring], "stone", .2)
    s.poly([at(p, .76) for p in ring], "dirt", .5, .3)
    for x, y, w, h in ((13, 27, 15, 5), (58, 27, 15, 5), (15, 46, 15, 5), (57, 46, 15, 5)):     # casemates
        s.block(x, y, w, 6.5, h, "stone", .42, .9)
        s.poly([(x + 2.5, y - h * .66), (x + w - 2.5, y - h * .66), (x + w - 2.5, y - h * .3), (x + 2.5, y - h * .3)], "stone", 0)
    s.block(31, 38, 24, 11, 7.5, "stone", .46, .9, 2.4)                      # the keep
    s.poly([(40.4, 38), (40.4, 33.6), (43, 32.4), (45.6, 33.6), (45.6, 38)], "stone", .02)
    for x in (33.4, 49.4):
        s.poly([(x, 34), (x + 3.4, 34), (x + 3.4, 32.4), (x, 32.4)], "stone", .02)
    for x, y in ((21, 18.5), (66, 18.5), (43, 26)):                          # gun turrets
        s.disc(x + .6, y + 1, 3.8, 2.6, "stone", .3)
        s.disc(x, y, 3.6, 2.4, "iron", .56, .4)
        s.disc(x - .8, y - .6, 1.8, 1.1, "iron", .76, .6)
        s.line([(x - 2, y - .4), (x - 9, y - 2.4)], "iron", .2, 1.3)
    s.poly([(39, 60), (47, 60), (46, 50), (40, 50)], "dirt", .62, .6)        # the way in
    return settle(patch(104, 82, 97, earth(False, snow), .46, .4, .55), s.painted(73, snow), 8, trees, FORT)


def crater(w, seed):
    """Lit as a hollow: the wall away from the light is the bright one, the far rim shines outside."""
    W, H = w * K, round(w * .7) * K
    x, y = np.meshgrid(np.linspace(-1, 1, W), np.linspace(-1, 1, H))
    r = np.hypot(x, y) * (1 + (cloud(H, W, max(4, W // 7), seed) - .5) * .34)
    high = np.exp(-((r - .62) / .17) ** 2) - 1.3 * step(r, .6, .1)
    gy, gx = np.gradient(blur(high, 2))
    slope = gx * .62 + gy * .78
    t = (.5 + slope / np.abs(slope).max() * .5 - .34 * step(r, .55, .15) + (cloud(H, W, 5, seed + 1) - .5) * .3).clip(0, 1)
    return finish(ramp(t, DIRT), step(r, 1, .7) * .95, w, seed)


# ---- ground textures, 512x512, meeting at their edges ----

def around(a, r):
    """Blur of a texture across its edges."""
    n = 4 * r
    return blur(np.pad(a, n, mode="wrap"), r)[n:-n, n:-n]


def joined(im, band=20):
    """Its edges meet: a strip along them comes from the middle of the same picture, with equal spread."""
    a = np.asarray(im.convert("RGB")).astype(float)
    mean = a.mean((0, 1))
    a = a - mean
    for axis in (0, 1):
        n = a.shape[axis]
        near = np.minimum(np.arange(n), np.arange(n)[::-1])
        t = step(near, 2, band).reshape((-1, 1, 1) if axis == 0 else (1, -1, 1)) * np.pi / 2
        a = a * np.sin(t) + np.roll(a, n // 2, axis) * np.cos(t)
    return picture(a + mean, np.full(a.shape[:2], 255.))


def relief(high, reach=2):
    """Slopes of a periodic height field towards the light, spread 1."""
    s = high - np.roll(high, (reach, reach), (0, 1))
    return (s - s.mean()) / s.std()


def even(a):
    return (a - a.mean()) / a.std()


def textures(images):
    n = lambda cell, seed, stretch=1: places.tiled(cell, seed, stretch) - .5
    strokes = even(lum(np.asarray(images["tex_grass"]).astype(float)))       # the brush of the meadow
    strokes = even(strokes - around(strokes, 24))
    out = {}

    def add(name, t, tones):
        out[name] = picture(ramp(t.clip(0, 1), tones), np.full(t.shape, 255.))
        return out[name]

    drift = n(32, 105) * .8 + n(16, 106, 2) * .8 + n(8, 104, 2) * .5
    snow = add("tex_snow", .5 + relief(drift) * .13 + around(strokes, 1) * .11 + n(64, 107) * .1 + places.grain(108) * .035,
               ((156, 168, 188), (178, 186, 198), (196, 199, 202), (211, 209, 202), (224, 219, 208)))
    blades = (step(strokes, 1.5, 2.6) * step(places.tiled(32, 109) * .6 + places.tiled(8, 110) * .4, .54, .68))[..., None] * .5
    snow = np.asarray(snow).astype(float)[..., :3] * (1 - blades) + np.array((138, 134, 104)) * blades
    out["tex_snow"] = picture(snow, np.full(strokes.shape, 255.))

    lump = n(32, 111) + n(16, 112, 2) * .8 + n(8, 113, 2) * .4
    mud = add("tex_mud", .55 + relief(lump) * .075 + strokes * .07 + n(64, 114) * .14 + places.grain(115) * .03,
              ((82, 63, 49), (115, 91, 66), (143, 117, 85), (166, 141, 104), (184, 161, 121)))
    grass = step(places.tiled(64, 116) * .6 + places.tiled(16, 117) * .4, .56, .8)[..., None] * .22      # what is left of the meadow
    a = np.asarray(mud).astype(float)[..., :3]
    out["tex_mud"] = picture(a * (1 - grass) + np.asarray(images["tex_grass"]).astype(float)[..., :3] * grass, np.full(grass.shape[:2], 255.))

    add("tex_sand", .54 + relief(n(32, 121, 2) + n(16, 122, 2) * .5) * .08 + n(64, 123) * .22 + strokes * .03 + places.grain(124) * .04,
        ((134, 108, 78), (164, 136, 96), (188, 160, 112), (206, 180, 128), (218, 196, 146)))

    old = {k: even(lum(np.asarray(images[k]).astype(float))) for k in ("tex_water", "tex_ice", "tex_stone")}
    add("tex_water", .46 + old["tex_water"].clip(-3, 2) * .1 + n(64, 131) * .18,
        ((28, 58, 84), (42, 80, 106), (58, 100, 122), (84, 126, 138), (128, 160, 156)))
    crack = np.minimum(np.abs(places.tiled(64, 15) - .5), np.abs(places.tiled(32, 16) - .5) * 1.6)
    add("tex_ice", .56 + n(64, 141) * .4 + n(16, 142) * .14 - step(crack, .014, .004) * .34 + step(crack, .03, .014) * .06
        + places.grain(143) * .02,
        ((84, 112, 138), (116, 144, 166), (142, 167, 184), (164, 184, 194), (188, 200, 202)))
    add("tex_stone", .5 + old["tex_stone"] * .09 + n(64, 151) * .2,
        ((108, 102, 98), (134, 126, 114), (156, 147, 130), (174, 164, 144), (188, 178, 156)))
    return out


def apply(images, load):
    objects = load("objects").convert("RGBA")
    w, h = objects.width // 2, objects.height // 2
    town, capital = (im.crop(im.getbbox()) for im in (objects.crop((0, 0, w, h)), objects.crop((w, 0, 2 * w, h))))
    trees = [images[f"tree{i}"].convert("RGBA") for i in range(8)]
    winter = [snowed(im, .82, 60 + i, .14, (30, 86), .3) for i, im in enumerate(trees)]
    charred = [picture(np.asarray(im)[..., :3] * np.array((.62, .5, .56)), np.asarray(im)[..., 3]) for im in trees]
    homes = {"town": (buildings(town, 80, True, ROOF, 21), (112, 96), TOWN, 31, EARTH, trees),
             "capital": (buildings(capital, 96, False, SLATE, 23), (122, 104), CAPITAL, 37, EARTH, trees),
             "ruin": (buildings(town, 80, True, ROOF, 21, True), (112, 96), TOWN[:2] + TOWN[3:5], 31, ASH, charred)}
    new = {}
    for name, (house, size, spots, seed, tones, wood) in homes.items():
        new[name] = settle(patch(*size, seed, tones), house, 10, wood, spots)
        white = snowed(house, .62 if name == "ruin" else .85, 71, .08, (45, 92))
        new[name + "_s"] = settle(patch(*size, seed, TRODDEN), white, 10, winter, spots)
    for snow, end in enumerate(("", "_s")):
        new["port" + end], new["port_ruin" + end] = port(False, snow), port(True, snow)
        new["hangar" + end], new["hangar_ruin" + end] = hangar(False, snow), hangar(True, snow)
        new["fort" + end] = fort(winter if snow else trees, snow)
    images.update({name: calmer(im, MAP_PLACE) for name, im in new.items()})
    for i, w in enumerate((26, 21, 17)):
        images[f"crater{i}"] = crater(w, 41 + i)
    images.update({name: calmer(im, MAP_GROUND) for name, im in images.items() if TERRAIN.match(name) and not name.endswith("_s")})
    images.update({name: joined(images[name]) for name in ("tex_rough", "tex_road", "tex_soil")})
    images.update(textures(images))
    for kind, count, amount, top, reach, frost in (("tree", 8, .82, .14, (30, 86), .3), ("peak", 4, .95, .1, (30, 80), .12),
                                                   ("stone", 4, .8, .16, (35, 88), 0), ("bush", 4, .9, .25, (25, 80), .4)):
        for i in range(count):
            images[f"{kind}{i}_s"] = snowed(images[f"{kind}{i}"], amount, 60 + i, top, reach, frost)
