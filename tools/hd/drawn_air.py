"""Aircraft drawn in code, second set: side view from the left, facing left, level flight, wheels up.

draw() yields ((unit numbers), RGBA picture cropped to its box, length in metres of the picture, guns
and propeller included). Canvas, shading and glass come from drawn.py. Every function works in the units
of the side drawing it was measured from (airwar.ru, name at its head); the drawings are not part of the
output. Crew is not shown. Run this file to write art/hd/units/drawn-air-preview.png.
"""
from math import cos, pi, sin
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw

from drawn import INK, RUBBER, SS, STEEL, Kit, about, curve, glazing, mix, oval, propeller

PREVIEW = Path(__file__).resolve().parents[2] / "art" / "hd" / "units" / "drawn-air-preview.png"
UNITS = []                                      # ((unit numbers), function)

# paint: two upper colours, lower colour
OD, NG = (96, 94, 62), (134, 139, 144)
DE, DG, OG, NIGHT = (116, 92, 64), (76, 84, 62), (108, 116, 122), (50, 52, 56)
MSG, SKY, SEA, SLATE = (146, 152, 156), (178, 190, 168), (92, 102, 108), (96, 106, 92)
METAL, SAND, IGREEN, IGREY = (176, 182, 188), (178, 146, 92), (78, 92, 56), (150, 154, 156)
FGREEN, FBLACK, FBLUE = (80, 92, 62), (52, 54, 52), (158, 176, 190)
SOOT = (68, 71, 77)                             # black engines, a little lighter so that they stand out
GUN, PIPE = (48, 50, 56), (98, 80, 66)


def unit(numbers, length, x0, x1):
    """Registers a type: length in metres between x0 and x1 of its drawing."""
    def add(f):
        UNITS.append((numbers, f, length / (x1 - x0)))
        return f
    return add


def draw():
    for numbers, f, scale in UNITS:
        k = f()
        im = k.done()
        yield numbers, im, round(im.width / k.k * SS * scale, 2)


class Air(Kit):
    def seam(self, pts, w=None):
        """Joint that never runs out over the edge of what is already drawn."""
        whole, self.im = self.im, Image.new("RGBA", self.im.size)
        super().seam(pts, w)
        self.im.putalpha(ImageChops.multiply(self.im.getchannel("A"), whole.getchannel("A")))
        whole.alpha_composite(self.im)
        self.im = whole


def canvas(x0, y0, x1, y1, seed):
    return Air((x0, y0, x1, y1), 1200 / (x1 - x0), seed)


def cloud(k, seed, size):
    """Smooth noise about 0; size of its spots in the unit's measure."""
    rng = np.random.default_rng(seed)
    step = max(2, int(size * k.k))
    small = rng.normal(0, 1, (k.h // step + 4, k.w // step + 4)).astype("float32")
    return np.asarray(Image.fromarray(small).resize((k.w, k.h), Image.Resampling.BICUBIC))


def coat(k, a, b, under, belly, period=120, lean=.8, wave=.32, seed=1, share=.5, spots=0):
    """Coat of paint: slanting waves of a and b (or spots of b on a), the lower colour below the line belly."""
    yy, xx = np.mgrid[0:k.h, 0:k.w]
    xx, yy = xx / k.k + k.x0, yy / k.k + k.y0
    if spots:
        n = cloud(k, seed, spots) + .5 * cloud(k, seed + 1, spots * .45)
        n = (n - np.quantile(n, 1 - share)) * spots * .5
    else:
        n = np.sin(2 * pi * ((xx + lean * yy) / period + wave * cloud(k, seed, period * .45))) - (1 - 2 * share)
        n = n * period * .16
    t = np.clip(n * k.k / (3 * SS) + .5, 0, 1)[..., None]
    rgb = np.array(a) * (1 - t) + np.array(b) * t
    bx, by = zip(*belly)
    t = np.clip((yy - np.interp(xx, bx, by)) * k.k / (3 * SS) + .5, 0, 1)[..., None]
    return Image.fromarray((rgb * (1 - t) + np.array(under) * t).astype("uint8"))


def flat(k, c, pts, col):
    ImageDraw.Draw(c).polygon([k.px(p) for p in pts], fill=tuple(map(int, col)))


def star(k, c, x, y, r, bars=True):
    """US national insignia with its side bars."""
    blue, white = (38, 48, 78), (222, 224, 222)
    if bars:
        flat(k, c, [(x - 2.12 * r, y - .37 * r), (x + 2.12 * r, y - .37 * r), (x + 2.12 * r, y + .37 * r), (x - 2.12 * r, y + .37 * r)], blue)
        flat(k, c, [(x - 2 * r, y - .25 * r), (x + 2 * r, y - .25 * r), (x + 2 * r, y + .25 * r), (x - 2 * r, y + .25 * r)], white)
    flat(k, c, oval(x, y, r * (1.12 if bars else 1)), blue)
    flat(k, c, [(x + r * (1 if i % 2 == 0 else .382) * sin(i * pi / 5), y - r * (1 if i % 2 == 0 else .382) * cos(i * pi / 5))
                for i in range(10)], white)


def roundel(k, c, x, y, r, rings=((1, (206, 170, 62)), (.88, (42, 52, 92)), (.5, (222, 222, 216)), (.36, (164, 48, 44)))):
    for q, col in rings:
        flat(k, c, oval(x, y, r * q), col)


def savoy(k, c, x, y, r):
    """White cross of Savoy on the rudder."""
    for a, b in ((r * .72, r * .17), (r * .17, r)):
        flat(k, c, [(x - a, y - b), (x + a, y - b), (x + a, y + b), (x - a, y + b)], (222, 222, 214))


def flash(k, c, x, y, w, h, cols=((164, 48, 44), (222, 222, 216), (42, 52, 92)), share=(.4, .2, .4)):
    """Vertical stripes, the first one in front."""
    for col, s in zip(cols, share):
        flat(k, c, [(x, y), (x + w * s, y), (x + w * s, y + h), (x, y + h)], col)
        x += w * s


def skin(k, top, low, c, seams=(), lo=.55, hi=1.22):
    k.body(top + low, c, lo=lo, hi=hi)
    for s in seams:
        k.seam(s)


def ribs(k, xs, top, low):
    """Frame joints across a body at xs, a little inside its outline."""
    t, b = sorted(top), sorted(low)
    for x in xs:
        a, z = (np.interp(x, *zip(*q)) for q in (t, b))
        k.seam([(x, a + (z - a) * .04), (x, a + (z - a) * .96)])


def wing(k, top, low, upper, under, t, chord=(), shadow=True):
    """Near wing seen from its tip: lower side, lit strip of the upper side along the edge top. t: depth of the strip."""
    if shadow:
        k.dark([(x + t * .3, y - t * .4) for x, y in top] + [(x, y + t) for x, y in low], .42, 5)
    k.poly(top + low, under, 1.12, .74)
    n = len(top) - 1
    strip = [(x, y + t * sin(pi * min(1, (i + .5) / n * 1.02)) ** .6) for i, (x, y) in enumerate(top)]
    k.poly(top + strip[::-1], upper, 1.4, 1.1, ink=0, rim=.5)
    k.line(strip, .7 * SS / k.k, INK, 90)
    for s in chord:
        k.seam(s)


def radial(k, x0, x1, y0, y1, c, gills=True, lip=None, front=.10):
    """Round cowling with a dark mouth, front ring and cooling gills."""
    h, w = y1 - y0, x1 - x0
    top = curve([(x0, y0 + h * front), (x0 + w * .05, y0 + h * .03), (x0 + w * .2, y0), (x0 + w * .6, y0 + h * .005), (x1, y0 + h * .03)])
    low = curve([(x1, y1 - h * .03), (x0 + w * .6, y1 - h * .005), (x0 + w * .2, y1), (x0 + w * .05, y1 - h * .03), (x0, y1 - h * front)])
    k.body(top + low, c, lo=.5, hi=1.35)
    k.poly([(x0, y0 + h * front), (x0 + w * .05, y0 + h * .05), (x0 + w * .05, y1 - h * .05), (x0, y1 - h * front)], lip or INK, 1, .8, rim=0, ink=.5)
    k.seam([(x0 + w * .22, y0 + h * .01), (x0 + w * .22, y1 - h * .01)])
    if gills:
        k.seam([(x0 + w * .8, y0 + h * .02), (x0 + w * .8, y1 - h * .02)])
        for i in range(1, 8):
            y = y0 + h * (.5 - .48 * cos(pi * i / 8))
            k.line([(x0 + w * .81, y), (x1, y)], .8 * SS / k.k, INK, 150)


def spinner(k, x0, x1, y, r, col=STEEL, r0=0):
    k.body(curve([(x1, y + r), (x0 + (x1 - x0) * .5, y + r * .82), (x0 + (x1 - x0) * .12, y + r * .42), (x0, y + r0), (x0, y - r0),
                  (x0 + (x1 - x0) * .12, y - r * .42), (x0 + (x1 - x0) * .5, y - r * .82), (x1, y - r)]), col, lo=.5, hi=1.7)


def airscrew(k, x, y, r):
    """Propeller that stays readable in front of black paint: a pale edge on it, yellow tips."""
    under = k.im.getchannel("A")
    propeller(k, x, y, r)
    whole, k.im = k.im, Image.new("RGBA", k.im.size)
    k.line([(x - r * .035, y - r * .93), (x - r * .05, y), (x - r * .035, y + r * .93)], r * .03, (176, 182, 188), 165)
    k.im.putalpha(ImageChops.multiply(k.im.getchannel("A"), under))
    whole.alpha_composite(k.im)
    k.im = whole
    for s in (-1, 1):
        k.line([(x, y + s * r * .87), (x, y + s * r * .95)], r * .04, (206, 172, 70), 150)


def rimmed(k, pts, w=1.5, col=(158, 165, 174), alpha=190):
    """Light on the upper edge of a dark body; pts start at its upper front end and run back."""
    n = max(range(len(pts)), key=lambda i: pts[i][0])
    k.line([(x, y + w * .9) for x, y in pts[:n + 1]], w, col, alpha)


def cowled(k, x0, x1, y0, y1):
    """The same for a round cowling: front ring and upper edge."""
    h, w = y1 - y0, x1 - x0
    k.line([(x0 + w * .06, y0 + h * .06), (x0 + w * .06, y1 - h * .06)], 1.5, (158, 165, 174), 190)
    k.line(curve([(x0 + w * .06, y0 + h * .06), (x0 + w * .2, y0 + 1.4), (x0 + w * .6, y0 + 1.6), (x1, y0 + h * .03 + 1.4)]), 1.4, (158, 165, 174), 175)


def stubs(k, x0, x1, y0, y1, n, r):
    """Row of exhaust stubs from x0 to x1."""
    for i in range(n):
        t = (i + .5) / n
        x, y = x0 + (x1 - x0) * t, y0 + (y1 - y0) * t
        s = (x1 - x0) / n * .42
        k.tube((x - s, y - r * .3), (x + s, y + r * .4), r, col=PIPE, ink=.6)


def guns(k, *lines, r=None):
    r = r or 1.5 * SS / k.k
    for a, b in lines:
        k.tube(a, b, r, col=GUN, ink=.8)
        k.tube(mix(a, b, .1), mix(a, b, .45), r * 1.45, col=GUN, ink=.5)


def glass(k, pts, frame, bars=(), bar=None):
    glazing(k, pts, frame, bars=bars, bar=bar or 1.6 * SS / k.k)


def turret(k, cx, cy, rx, ry, frame, n=3, base=True, a0=180, a1=360, bar=None):
    """Glazed dome; angles as in oval()."""
    p = oval(cx, cy, rx, ry, a0, a1, 28)
    if base:
        k.poly(oval(cx, cy, rx * 1.12, ry * .3), frame, 1.1, .7)
    mid = [(cx + rx * (i / (n + 1) * 2 - 1), cy) for i in range(1, n + 1)]
    bars = [[(x, y), (cx + (x - cx) * .62, cy + (ry if a1 <= 180 else -ry) * .95 * (1 - ((x - cx) * .62 / rx) ** 2) ** .5)] for x, y in mid]
    glass(k, p, frame, bars, bar)


def ball(k, cx, cy, r, col, gun=None):
    if gun:
        guns(k, ((cx, cy), gun))
    k.disc(cx, cy, r, col, top=1.25, bot=.6)
    k.disc(cx - r * .1, cy + r * .1, r * .42, (120, 142, 158), top=1.2, bot=.7, ink=.7)
    k.seam(oval(cx, cy, r * .72))


def windows(k, boxes, frame=None):
    for x0, y0, x1, y1 in boxes:
        q = min(x1 - x0, y1 - y0) * .22
        p = [(x0 + q, y0), (x1 - q, y0), (x1, y0 + q), (x1, y1 - q), (x1 - q, y1), (x0 + q, y1), (x0, y1 - q), (x0, y0 + q)]
        k.poly(p, (74, 90, 104), .8, 1.35, ink=.8, rim=.2, tex=.3)


def fin(k, pts, c, hinge=None, rib=(), top=1.2, bot=.85, far=None):
    """Fin with rudder; far: offset of the far one, drawn first."""
    if far:
        k.poly([(x + far[0], y + far[1]) for x, y in pts], c, .72, .5)
        return
    k.poly(pts, c, top, bot)
    if hinge:
        k.seam(hinge)
    for r in rib:
        k.seam(r)


def tailplane(k, x0, x1, y, t, upper, under):
    """Near half of the tailplane from its tip."""
    k.dark([(x0, y), (x1, y), (x1 - (x1 - x0) * .1, y + t * 3), (x0 + (x1 - x0) * .2, y + t * 2.6)], .4, 4)
    top = curve([(x0, y), (x0 + (x1 - x0) * .12, y - t * .62), (x0 + (x1 - x0) * .45, y - t * .6), (x1, y)])
    low = curve([(x1, y), (x0 + (x1 - x0) * .5, y + t * .5), (x0 + (x1 - x0) * .1, y + t * .5), (x0, y)])
    k.poly(top + low, under, 1.05, .8)
    k.poly(top + [(x1, y + t * .05), (x0 + (x1 - x0) * .06, y)], upper, 1.35, 1.1, ink=0, rim=.7)


def mast(k, x, y0, y1, col, to=None, r=1.4):
    k.tube((x, y0), (x, y1), r * 1.3, r * .7, col=col, ink=.8)
    if to:
        k.line([(x, y1), to], .8 * SS / k.k, (60, 62, 64), 170)


def tailwheel(k, x, y, r, leg):
    k.tube(leg, (x, y), r * .28, col=STEEL)
    k.disc(x, y, r, RUBBER)
    k.disc(x, y, r * .42, STEEL)


# ---------------------------------------------------------------- the types

@unit((256, 257, 258, 259, 260), 20.47, 31, 751)
def b24():
    """B-24 J (b24-1)."""
    k = canvas(0, -12, 780, 200, 256)
    c = coat(k, OD, mix(OD, INK, .06), NG, [(0, 150), (180, 150), (430, 148), (640, 122), (780, 112)], 300, seed=3)
    star(k, c, 592, 103, 17)
    r = [(631, 70), (634, 40), (646, 18), (664, 7), (684, 4), (704, 10), (722, 28), (731, 50), (731, 86), (720, 112), (700, 128), (678, 131), (656, 124), (640, 104)]
    r = curve(r, closed=True)
    fin(k, r, c, far=(-9, -9))
    guns(k, ((36, 113), (5, 113)), ((36, 117), (5, 117)), ((744, 94), (775, 94)), ((744, 98), (775, 98)), ((250, 64), (279, 63)))
    top = curve([(70, 101), (100, 95), (150, 89)]) + curve([(166, 75), (200, 72), (300, 68), (480, 68), (640, 70), (735, 75)])
    low = curve([(735, 126), (640, 138), (550, 154), (480, 167), (430, 173), (330, 177), (180, 176), (74, 171)]) + [(37, 145), (34, 131)]
    turret(k, 239, 71, 18, 14, OD)
    ball(k, 468, 172, 17, NG, (500, 178))
    skin(k, top, low, c)
    ribs(k, (92, 197, 240, 430, 508, 550, 608), top, low)
    k.seam([(74, 122), (240, 124)])
    k.seam([(240, 158), (430, 154)])
    k.seam([(430, 96), (640, 104)])
    glass(k, [(154, 90), (167, 77), (199, 74), (195, 95), (166, 97)], OD, [[(168, 77), (166, 97)], [(182, 76), (179, 96)], [(161, 84), (197, 84)]])
    glass(k, curve([(70, 96), (52, 93), (38, 98), (31, 112), (32, 128), (40, 134)]) + [(68, 134)], OD, [[(50, 93), (48, 134)], [(32, 112), (68, 112)], [(60, 94), (60, 134)]])
    glass(k, [(35, 134), (72, 134), (74, 146), (74, 166), (38, 145)], OD, [[(54, 134), (54, 154)], [(36, 145), (74, 148)]])
    windows(k, [(94, 105, 109, 121), (450, 94, 468, 106), (512, 93, 548, 119), (145, 128, 160, 134)])
    guns(k, ((530, 106), (566, 111)))
    k.poly(curve([(731, 74), (742, 78), (750, 90), (751, 102), (742, 110)]) + [(728, 110), (728, 74)], OD, 1.1, .8)
    glass(k, curve([(733, 77), (742, 80), (749, 91), (749, 101), (742, 107)]) + [(732, 107)], OD, [[(740, 79), (740, 107)], [(733, 92), (749, 92)]])
    # inner nacelle peeps out below the outer one
    propeller(k, 194, 110, 62)
    radial(k, 198, 236, 86, 134, c)
    k.poly([(236, 88), (300, 90), (318, 128), (280, 134), (236, 132)], c, 1, .7)
    propeller(k, 200, 101, 62)
    nac = curve([(238, 78), (280, 77), (320, 80), (350, 90), (362, 106), (335, 116), (312, 123), (280, 125), (238, 125)])
    k.dark([(x + 2, y + 6) for x, y in nac], .35, 5)
    k.body(nac, c, lo=.55)
    k.seam([(262, 78), (262, 124)])
    radial(k, 203, 244, 77, 126, c)
    spinner(k, 183, 204, 101, 8, STEEL, 3)
    k.tube((268, 118), (322, 118), 4, col=PIPE)
    wing(k, curve([(281, 88), (288, 77), (300, 70), (322, 67), (346, 70), (366, 80), (390, 97), (411, 112)]), [(411, 114), (355, 113), (328, 105), (285, 97)], OD, NG, 8,
         [[(300, 76), (292, 97)], [(344, 77), (358, 112)], [(292, 88), (372, 90)]])
    k.dark([(x - 6, y + 3) for x, y in r], .4, 4)
    fin(k, r, c, [(693, 6), (693, 130)], [[(694, y), (729, y)] for y in (34, 54, 76, 98)])
    return k


@unit((261, 262, 263), 22.66, 5, 828)
def b17():
    """B-17 G (b17g-1), turned level."""
    R = about(400, 130, -6.6)
    f = lambda *p: [R(x, y) for x, y in p]
    k = canvas(-8, -36, 868, 226, 261)
    c = coat(k, OD, mix(OD, INK, .06), NG, [(0, 160), (400, 166), (650, 160), (860, 146)], 320, seed=5)
    x, y = R(452, 154)
    star(k, c, x, y, 18)
    guns(k, (R(40, 137), R(8, 133)), (R(40, 141), R(8, 137)), (R(818, 194), R(850, 196)), (R(818, 199), R(850, 200)), (R(212, 60), R(246, 64)), (R(425, 200), R(455, 213)))
    turret(k, *R(205, 68), 18, 15, OD)
    ball(k, *R(418, 194), 18, NG)
    fil = curve(f((520, 112), (590, 110), (630, 103), (660, 85), (685, 57), (703, 28), (720, 12), (745, 5), (765, 9), (785, 26), (797, 55), (802, 100), (804, 166)))
    k.poly(fil + f((700, 176), (520, 130)), c, 1.2, .85)
    k.seam(f((774, 24), (752, 164)))
    for a, b in ((52, 796), (80, 800), (108, 803), (136, 804)):
        k.seam(f((770 - (a - 40) * .15, a), (b - 2, a + 4)))
    k.seam(curve(f((590, 116), (640, 106), (682, 72), (712, 26))))
    top = curve(f((5, 93), (15, 82), (35, 76), (70, 71), (118, 70))) + curve(f((140, 60), (165, 60), (190, 64), (225, 70), (300, 80), (350, 88), (407, 108), (500, 112), (600, 124), (700, 146), (815, 164)))
    low = curve(f((818, 210), (700, 208), (620, 204), (480, 200), (400, 192), (300, 180), (200, 167), (100, 150), (32, 128), (12, 106), (5, 94)))
    skin(k, top, low, c)
    ribs(k, [R(x, 130)[0] for x in (62, 190, 232, 300, 400, 480, 560, 620, 756)], top, low)
    k.seam(f((225, 84), (755, 158)))
    k.poly(curve(f((28, 122), (60, 130), (64, 142), (58, 151), (40, 152), (30, 143)), closed=True), OD, 1.1, .7)
    glass(k, f((5, 94), (15, 83), (34, 77), (30, 121), (12, 105)), OD, [f((18, 81), (18, 112))])
    glass(k, f((119, 71), (131, 63), (145, 61), (150, 83), (133, 82)), OD, [f((136, 62), (138, 82))])
    glass(k, f((152, 66), (168, 68), (166, 84), (151, 82)), OD)
    glass(k, f((169, 70), (184, 72), (184, 86), (168, 85)), OD)
    glass(k, f((36, 88), (58, 84), (58, 106), (44, 106), (33, 100)), OD, [f((46, 86), (46, 106))])
    glass(k, f((352, 90), (404, 108), (396, 109), (352, 96)), OD, [f((372, 97), (370, 101))])
    glass(k, f((510, 139), (547, 143), (545, 167), (507, 161)), OD, [f((528, 141), (526, 164))])
    guns(k, (R(530, 155), R(566, 164)))
    windows(k, [(*R(74, 95), *R(87, 104)), (*R(91, 97), *R(104, 107)), (*R(344, 114), *R(357, 123))])
    glass(k, f((779, 162), (816, 164), (818, 178), (780, 172)), OD, [f((792, 163), (792, 174)), f((805, 163), (805, 176))])
    glass(k, curve(f((815, 183), (826, 188), (828, 198), (822, 208), (814, 208))), OD)
    X, Y = R(112, 122)
    propeller(k, X, Y, 63)
    radial(k, X + 7, X + 46, Y - 28, Y + 28, c)
    k.poly([(X + 44, Y - 24), (X + 150, Y - 10), (X + 200, Y + 14), (X + 110, Y + 26), (X + 44, Y + 26)], c, 1, .7)
    spinner(k, X - 14, X + 7, Y, 6, STEEL, 3)
    X, Y = R(134, 120)
    propeller(k, X, Y - 4, 63)
    nac = curve([(X + 44, Y - 30), (X + 90, Y - 28), (X + 150, Y - 14), (X + 175, Y + 6), (X + 130, Y + 20), (X + 80, Y + 24), (X + 44, Y + 24)])
    k.dark([(x + 2, y + 6) for x, y in nac], .35, 5)
    k.body(nac, c, lo=.55)
    radial(k, X + 7, X + 48, Y - 33, Y + 25, c)
    spinner(k, X - 13, X + 8, Y - 4, 6, STEEL, 3)
    k.tube((X + 70, Y + 20), (X + 118, Y + 17), 5, col=PIPE)
    wing(k, curve(f((214, 124), (226, 113), (248, 105), (285, 104), (322, 112), (352, 128), (382, 156), (408, 182))), f((395, 187), (330, 184), (262, 168), (222, 138)), OD, NG, 9,
         [f((255, 114), (240, 150)), f((330, 122), (352, 184)), f((232, 136), (368, 146))])
    x, y = R(648, 165)
    tailplane(k, x, x + 114, y - 4, 13, OD, NG)
    return k


@unit((264, 265), 30.18, 4, 950)
def b29():
    """B-29 (b29-1)."""
    k = canvas(-6, -4, 1000, 296, 264)
    c = coat(k, METAL, mix(METAL, INK, .05), mix(METAL, INK, .04), [(0, 400), (1000, 400)], 260, seed=2)
    star(k, c, 622, 208, 22)
    guns(k, ((150, 172), (108, 172)), ((580, 170), (612, 169)), ((150, 270), (190, 270)), ((752, 228), (780, 227)), ((940, 183), (986, 182)), ((940, 187), (986, 186)), r=1.6)
    for x, y in ((142, 173), (578, 171), (156, 267), (752, 227)):
        k.poly(oval(x, y, 17, 7), METAL, 1.2, .75)
    k.poly(oval(196, 174, 9, 5), (120, 140, 156), 1.2, .8)
    k.poly(oval(533, 171, 11, 6), (120, 140, 156), 1.2, .8)
    f = curve([(622, 171), (680, 158), (722, 141), (757, 116), (781, 86), (795, 54), (809, 27), (827, 14), (850, 11), (872, 18), (890, 38), (903, 75), (914, 113), (922, 143)])
    k.poly(f + [(926, 172), (700, 190)], c, 1.18, .88)
    k.seam([(853, 14), (856, 145), (922, 145)])
    k.seam(curve([(664, 172), (720, 152), (764, 120), (790, 82), (806, 42), (826, 20)]))
    for y in (36, 72, 122):
        k.seam([(800 if y < 60 else 792, y), (852, y)])
    k.seam([(868, 32), (880, 143)])
    top = curve([(4, 212), (11, 196), (27, 186), (52, 180), (100, 176), (200, 175), (400, 175), (610, 172), (760, 166), (924, 160)]) + curve([(924, 160), (942, 168), (951, 182), (944, 194), (930, 199)])
    low = curve([(930, 199), (840, 211), (740, 225), (640, 240), (560, 250), (450, 260), (300, 266), (150, 266), (80, 261), (32, 251), (12, 239), (4, 222)])
    skin(k, top, low, c, lo=.6)
    ribs(k, (79, 174, 513, 578, 664, 788, 856), top, low)
    k.seam([(80, 187), (174, 185), (360, 186), (513, 190), (788, 184)])
    k.seam([(20, 224), (174, 226)])
    k.seam([(174, 254), (513, 250)])
    glass(k, curve([(4, 213), (11, 196), (27, 186), (52, 181), (78, 178)]) + [(78, 202), (38, 210), (20, 216), (20, 246), (10, 236), (4, 222)], METAL,
          [[(14, 194), (20, 216)], [(27, 187), (30, 212)], [(43, 183), (46, 208)], [(60, 180), (62, 205)], [(20, 197), (78, 189)], [(5, 216), (20, 220)], [(12, 200), (12, 238)]])
    windows(k, [(134, 194, 147, 205), (680, 177, 697, 191), (680, 203, 697, 226), (890, 152, 906, 166)])
    k.disc(548, 215, 12, (112, 136, 154), top=1.3, bot=.8)
    k.seam([(536, 215), (560, 215)])
    # inner nacelle, then the outer one in front of it
    propeller(k, 208, 213, 79)
    nac = curve([(236, 187), (300, 190), (400, 206), (459, 231), (410, 244), (340, 254), (290, 256), (236, 251)])
    k.dark([(x + 2, y + 6) for x, y in nac], .3, 5)
    k.body(nac, c, lo=.6)
    radial(k, 213, 258, 186, 252, c)
    spinner(k, 194, 214, 213, 7, STEEL, 3)
    k.seam([(296, 192), (296, 254)])
    propeller(k, 224, 202, 79)
    nac = curve([(258, 178), (310, 178), (345, 184), (397, 214), (355, 226), (310, 237), (258, 239)])
    k.dark([(x + 2, y + 6) for x, y in nac], .35, 5)
    k.body(nac, c, lo=.6)
    radial(k, 231, 278, 177, 240, c)
    spinner(k, 211, 232, 202, 7, STEEL, 3)
    k.disc(296, 197, 9, mix(METAL, INK, .25), ink=.6)
    k.tube((296, 226), (322, 226), 4, col=PIPE)
    wing(k, curve([(309, 205), (330, 192), (358, 180), (388, 175), (414, 180), (427, 194), (436, 226)]), [(435, 231), (396, 215), (330, 212)], METAL, mix(METAL, INK, .22), 9,
         [[(356, 184), (346, 212)], [(405, 182), (414, 222)], [(330, 200), (430, 208)]])
    tailplane(k, 792, 898, 177, 14, METAL, mix(METAL, INK, .2))
    return k


@unit((214, 215), 19.43, 4, 805)
def c47():
    """C-47 (c47-1)."""
    k = canvas(-8, -4, 815, 286, 214)
    c = coat(k, OD, mix(OD, INK, .06), NG, [(0, 186), (130, 190), (450, 188), (700, 164), (815, 142)], 300, seed=7)
    star(k, c, 612, 142, 18)
    k.tube((680, 176), (694, 190), 3, col=STEEL)
    tailwheel(k, 698, 194, 11, (684, 176))
    turret(k, 139, 105, 11, 9, OD, n=2, base=False)
    mast(k, 418, 104, 79, OD)
    f = curve([(640, 100), (652, 92), (690, 35), (707, 18), (745, 5), (775, 6), (791, 14)]) + curve([(791, 14), (798, 60), (805, 108), (803, 134), (788, 146)])
    k.poly(f + [(740, 160), (650, 130)], c, 1.2, .85)
    k.seam([(750, 6), (750, 122)])
    for y in (34, 58, 84, 110):
        k.seam([(751, y), (797 if y < 60 else 803, y + 1)])
    top = curve([(4, 165), (15, 153), (45, 141)]) + curve([(51, 128), (64, 118), (95, 110), (140, 104), (200, 103), (400, 104), (560, 104), (650, 104), (740, 118), (800, 140)])
    low = curve([(800, 148), (755, 160), (680, 180), (560, 196), (450, 209), (340, 218), (250, 222), (130, 212), (60, 197), (20, 183), (4, 170)])
    skin(k, top, low, c)
    ribs(k, (24, 95, 135, 210, 330, 436, 600, 660, 755), top, low)
    k.seam([(95, 118), (470, 119), (660, 122)])
    k.seam([(135, 142), (475, 143)])
    k.seam([(24, 168), (120, 168)])
    k.seam([(475, 118), (562, 119), (562, 184), (478, 190), (475, 118)])
    k.seam([(516, 119), (516, 188)])
    glass(k, [(47, 141), (52, 129), (90, 129), (92, 146), (72, 145)], OD, [[(68, 129), (68, 144)], [(73, 129), (73, 145)]])
    windows(k, [(x, 146, x + 18, 158) for x in (211, 252, 293, 334, 375, 415)] + [(489, 142, 505, 155)])
    # half sunk wheel, nacelle, wing
    k.disc(212, 217, 22, RUBBER)
    k.disc(212, 217, 9, STEEL)
    propeller(k, 119, 199, 70)
    nac = curve([(162, 174), (200, 172), (250, 180), (280, 200), (250, 216), (205, 222), (162, 226)])
    k.dark([(x + 2, y + 6) for x, y in nac], .35, 5)
    k.body(nac, c, lo=.55)
    radial(k, 126, 166, 171, 229, c)
    spinner(k, 106, 127, 199, 7, STEEL, 3)
    k.tube((166, 220), (196, 222), 5, col=PIPE)
    wing(k, curve([(200, 203), (212, 190), (258, 166), (316, 152), (352, 149), (374, 158), (381, 180), (383, 212)]), [(382, 217), (300, 217), (232, 216), (206, 212)], OD, NG, 9,
         [[(268, 170), (240, 214)], [(358, 158), (350, 216)], [(230, 196), (378, 190)]])
    tailplane(k, 670, 800, 146, 15, OD, NG)
    return k


@unit((216,), 23.27, 5, 617)
def c46():
    """C-46 (c46-1)."""
    k = canvas(-4, -26, 626, 222, 216)
    c = coat(k, OD, mix(OD, INK, .06), NG, [(0, 150), (100, 158), (400, 152), (540, 132), (626, 116)], 260, seed=8)
    star(k, c, 446, 116, 14)
    tailwheel(k, 512, 156, 9, (500, 146))
    k.poly(oval(127, 82, 7, 4), (120, 140, 156), 1.2, .8)
    mast(k, 254, 80, 65, OD)
    f = curve([(478, 78), (492, 72), (507, 56), (545, 2), (557, -11), (570, -16), (584, -11), (598, 8), (610, 40), (617, 82), (612, 118)])
    k.poly(f + [(560, 130), (470, 100)], c, 1.2, .85)
    k.seam([(574, -14), (574, 104)])
    for y in (22, 41, 63, 84):
        k.seam([(575, y), (600 + (y - 22) * .2, y)])
    top = curve([(5, 133), (15, 120), (35, 107), (60, 97), (90, 87), (140, 81), (200, 79), (300, 80), (400, 82), (480, 80), (560, 96), (613, 114)])
    low = curve([(612, 121), (590, 130), (540, 140), (470, 155), (400, 168), (320, 177), (200, 181), (110, 171), (60, 160), (20, 147), (5, 137)])
    skin(k, top, low, c)
    ribs(k, (18, 76, 120, 189, 257, 310, 402, 448, 475, 528), top, low)
    crease = [(18, 136), (106, 137), (437, 139), (540, 131)]
    k.dark([(x, y) for x, y in crease] + [(x, y + 6) for x, y in crease[::-1]], .4, 2)
    k.seam(crease)
    k.seam([(120, 97), (400, 96)])
    k.seam([(338, 87), (402, 87), (402, 138), (338, 138), (338, 87)])
    k.seam([(371, 87), (371, 138)])
    glass(k, curve([(24, 113), (38, 105), (52, 99), (64, 96)]) + [(64, 124), (41, 124), (40, 113)], OD, [[(42, 104), (42, 124)], [(53, 99), (53, 124)], [(38, 112), (64, 112)]])
    windows(k, [(136, 107, 147, 118), (190, 107, 201, 118), (243, 107, 254, 117), (299, 108, 309, 118), (381, 100, 392, 112)])
    propeller(k, 100, 153, 54)
    nac = curve([(156, 133), (190, 134), (240, 140), (276, 158), (240, 170), (200, 180), (156, 182)])
    k.dark([(x + 2, y + 5) for x, y in nac], .35, 5)
    k.body(nac, c, lo=.55)
    radial(k, 105, 160, 131, 182, c)
    spinner(k, 87, 106, 153, 5, STEEL, 2)
    k.tube((160, 176), (182, 177), 3.4, col=PIPE)
    wing(k, curve([(172, 149), (186, 137), (224, 118), (248, 113), (268, 118), (284, 135), (304, 158)]), [(300, 161), (268, 164), (225, 163), (180, 157)], OD, NG, 7,
         [[(226, 122), (206, 160)], [(266, 122), (272, 163)], [(200, 143), (284, 143)]])
    tailplane(k, 513, 604, 124, 11, OD, NG)
    return k


@unit((213,), 15.19, 5, 1002)
def lodestar():
    """Lockheed 18 / C-60 (lodestar-2)."""
    k = canvas(-8, -14, 1014, 320, 213)
    c = coat(k, OD, mix(OD, INK, .06), NG, [(0, 236), (300, 246), (600, 228), (900, 170), (1014, 150)], 380, seed=9)
    star(k, c, 806, 176, 23)
    f = curve([(896, 112), (900, 70), (914, 34), (935, 10), (955, 4), (975, 15), (992, 50), (1001, 90), (1002, 125), (993, 150), (975, 166), (950, 168), (925, 159), (905, 138)], closed=True)
    fin(k, f, c, far=(-12, -8))
    mast(k, 288, 114, 56, OD, (905, 56), 2.2)
    tailwheel(k, 974, 192, 14, (962, 170))
    top = curve([(5, 215), (15, 195), (40, 180), (90, 163), (140, 153), (188, 148)]) + curve([(200, 136), (225, 122), (265, 115), (400, 112), (520, 113), (700, 119), (830, 124), (920, 122), (972, 128), (988, 142)])
    low = curve([(985, 152), (950, 182), (880, 204), (760, 235), (600, 262), (480, 278), (350, 286), (250, 284), (160, 277), (90, 262), (40, 248), (10, 228)])
    skin(k, top, low, c)
    ribs(k, (36, 171, 268, 519, 880), top, low)
    k.seam([(268, 135), (520, 134), (690, 137), (880, 145)])
    k.seam([(480, 224), (690, 218)])
    k.seam([(692, 133), (747, 134), (747, 226), (692, 232), (692, 133)])
    glass(k, [(191, 149), (203, 136), (229, 135), (264, 136), (263, 158), (221, 158), (216, 150)], OD, [[(217, 136), (208, 150)], [(229, 135), (221, 158)]])
    windows(k, [(x, 163, x + 25, 184) for x in (432, 491, 547, 603, 659)] + [(80, 180, 126, 236)][:0])
    k.seam([(80, 184), (122, 180), (126, 236), (84, 240), (80, 184)])
    propeller(k, 142, 216, 92)
    nac = curve([(200, 180), (245, 176), (290, 180), (360, 200), (420, 240), (330, 266), (280, 268), (228, 279), (200, 266)])
    k.dark([(x + 2, y + 8) for x, y in nac], .35, 5)
    k.body(nac, c, lo=.55)
    radial(k, 151, 206, 165, 267, c)
    spinner(k, 121, 152, 216, 9, STEEL, 4)
    k.seam([(248, 177), (248, 272)])
    k.tube((206, 262), (252, 266), 6, col=PIPE)
    wing(k, curve([(260, 206), (276, 188), (310, 163), (345, 154), (388, 157), (416, 170), (448, 202), (480, 223)]), [(478, 227), (425, 243), (394, 249), (330, 240), (268, 214)], OD, NG, 11,
         [[(330, 162), (312, 236)], [(400, 168), (424, 242)], [(290, 202), (440, 206)]])
    for i in range(4):
        k.line([(438 + i * 11, 196 + i * 8), (462 + i * 11, 204 + i * 8)], 5, INK)
        k.line([(438 + i * 11, 196 + i * 8), (461 + i * 11, 204 + i * 8)], 3, OD)
    k.dark([(x - 7, y + 4) for x, y in f], .4, 5)
    fin(k, f, c, [(951, 6), (951, 166)], [[(953, y), (992, y)] for y in (36, 66, 98, 130)])
    tailplane(k, 896, 990, 120, 10, OD, NG)
    return k


@unit((97, 98), 9.73, 4, 878)
def typhoon():
    """Typhoon with the framed cockpit (typhoon-2)."""
    k = canvas(-8, -4, 890, 352, 97)
    c = coat(k, DG, OG, MSG, [(0, 190), (150, 196), (400, 200), (690, 180), (890, 172)], 250, seed=4)
    flat(k, c, [(664, 90), (686, 90), (686, 220), (664, 220)], SKY)
    roundel(k, c, 560, 152, 34)
    flash(k, c, 752, 62, 44, 44)
    tailwheel(k, 786, 206, 11, (770, 194))
    f = curve([(722, 116), (740, 78), (760, 45), (785, 18), (808, 6), (828, 8), (850, 24), (868, 56), (877, 100), (878, 150), (872, 182), (855, 196), (828, 200)])
    k.poly(f + [(720, 190)], c, 1.2, .85)
    k.seam([(823, 8), (823, 199)])
    for y in (38, 66, 94, 130, 158, 176):
        k.seam([(824, y), (850 if y < 50 else 872, y)])
    top = curve([(58, 113), (90, 105), (150, 101), (220, 99), (275, 99)]) + curve([(480, 97), (505, 103), (560, 107), (650, 112), (722, 116), (822, 118)])
    low = curve([(822, 200), (790, 200), (720, 199), (680, 203), (560, 216), (440, 228), (350, 234), (250, 236), (170, 230), (110, 210), (58, 190)])
    skin(k, top, low, c)
    ribs(k, (225, 256, 354, 683), top, low)
    k.seam([(58, 145), (354, 145)])
    k.seam([(60, 120), (225, 113)])
    k.seam([(354, 124), (683, 126)])
    k.seam([(354, 156), (683, 150)])
    # chin radiator
    chin = curve([(70, 200), (73, 194), (110, 188), (160, 192), (200, 214), (212, 234), (188, 250), (166, 258), (120, 262), (84, 259), (72, 250)])
    k.body(chin, MSG, lo=.6)
    k.poly([(68, 200), (76, 195), (78, 254), (70, 248)], INK, rim=0, ink=.5)
    k.seam([(96, 190), (96, 260)])
    stubs(k, 92, 190, 151, 151, 6, 5)
    # cockpit with car door
    glass(k, [(277, 99), (302, 74), (306, 71), (360, 72), (354, 106), (300, 106)], DG, [[(303, 74), (301, 106)], [(303, 80), (356, 80)]])
    glass(k, [(362, 72), (400, 76), (440, 84), (480, 97), (400, 101), (358, 103)], DG, [[(372, 78), (404, 99)], [(396, 76), (396, 100)], [(440, 85), (440, 99)]])
    k.seam([(300, 106), (296, 145), (354, 145), (354, 106)])
    mast(k, 402, 77, 24, DG)
    # wing with its cannon
    guns(k, ((172, 208), (84, 208)), ((178, 216), (92, 216)), r=2.2)
    wing(k, curve([(172, 196), (184, 182), (202, 174), (250, 173), (300, 178), (330, 188), (360, 206), (384, 216)]), [(384, 219), (330, 228), (250, 233), (200, 228), (174, 212)], DG, MSG, 11,
         [[(206, 186), (204, 230)], [(284, 190), (322, 228)], [(190, 200), (350, 204)]])
    tailplane(k, 696, 806, 137, 12, DG, MSG)
    propeller(k, 46, 154, 146)
    spinner(k, 4, 59, 151, 37, SKY)
    k.seam([(36, 124), (36, 178)])
    return k


@unit((99,), 10.26, 4, 946)
def tempest(radials=False):
    """Tempest V (tempest-2); radials=True: Tempest II with the Centaurus engine (tempest-3)."""
    k = canvas(-46 if radials else -8, -4, 958, 338, 99 + radials)
    c = coat(k, DG, OG, MSG, [(0, 206), (150, 212), (400, 214), (740, 194), (958, 186)], 270, seed=6)
    flat(k, c, [(712, 100), (736, 100), (736, 240), (712, 240)], SKY)
    roundel(k, c, 600, 168, 36)
    flash(k, c, 824, 72, 48, 46)
    tailwheel(k, 844, 232, 13, (824, 216))
    f = curve([(690, 127), (740, 111), (782, 82), (815, 46), (838, 18), (860, 6), (885, 8), (908, 24), (930, 60), (943, 110), (946, 160), (938, 196), (915, 215), (890, 220)])
    k.poly(f + [(760, 210)], c, 1.2, .85)
    k.seam([(889, 8), (889, 219)])
    k.seam([(814, 48), (814, 128), (889, 128)])
    for y in (22, 48, 74, 108, 146, 178):
        k.seam([(890, y), (912 if y < 30 else 938, y)])
    top = curve([(62, 133), (90, 126), (150, 120), (240, 117), (326, 115)]) + curve([(490, 115), (560, 119), (640, 124), (740, 131), (889, 136)])
    low = curve([(889, 221), (780, 218), (680, 227), (560, 240), (440, 250), (330, 257), (240, 256), (160, 236), (62, 207)])
    if radials:
        top = curve([(110, 118), (200, 117), (326, 115)]) + top[-41:]
        low = curve([(889, 221), (780, 218), (680, 227), (560, 240), (440, 250), (330, 256), (200, 256), (110, 255)])
    skin(k, top, low, c)
    ribs(k, (236, 282, 410, 742), top, low)
    k.seam([(110 if radials else 62, 164), (410, 164)])
    k.seam([(410, 140), (742, 142)])
    k.seam([(410, 170), (742, 166)])
    if radials:
        radial(k, 42, 152, 118, 256, c, gills=False, front=.16)
        k.seam([(78, 121), (78, 253)])
        k.seam([(152, 120), (152, 254)])
        k.poly([(158, 146), (174, 146), (174, 206), (158, 206)], mix(OG, INK, .6), 1, .8, ink=.6)
        for y in range(152, 206, 9):
            k.tube((160, y), (177, y + 1.5), 3.6, col=PIPE, ink=.6)
        k.poly([(182, 152), (212, 152), (212, 200), (182, 200)], c, 1.15, .9, ink=.5)
        for x in range(188, 212, 6):
            k.line([(x, 155), (x, 197)], 1.3, INK, 150)
    else:
        k.seam([(64, 141), (236, 133)])
        chin = curve([(74, 222), (76, 214), (120, 206), (190, 214), (222, 250), (204, 262), (190, 278), (130, 285), (86, 280), (75, 270)])
        k.body(chin, MSG, lo=.6)
        k.poly([(72, 222), (80, 214), (82, 276), (74, 268)], INK, rim=0, ink=.5)
        k.seam([(104, 210), (104, 283)])
        stubs(k, 100, 200, 170, 170, 6, 5)
    glass(k, curve([(326, 115), (345, 101), (364, 91)]) + curve([(364, 91), (385, 86), (415, 89), (445, 98), (470, 108), (490, 116)]) + [(440, 126), (362, 124)], DG,
          [[(362, 92), (360, 124)], [(414, 89), (414, 125)]])
    guns(k, ((196, 226), (178, 226)), ((198, 236), (182, 236)), r=2.4)
    wing(k, curve([(192, 224), (200, 208), (218, 198), (250, 195), (300, 198), (350, 205), (420, 214), (506, 224)]), [(506, 226), (440, 238), (380, 247), (300, 251), (235, 248), (200, 240)], DG, MSG, 11,
         [[(236, 206), (236, 246)], [(300, 206), (330, 248)], [(214, 220), (450, 222)]])
    tailplane(k, 748, 880, 153, 12, DG, MSG)
    x, y = (-24, 9) if radials else (0, 0)
    propeller(k, 46 + x, 170 + y, 160 if not radials else 154)
    spinner(k, 4 + x * 1.5, 65 + x, 170 + y, 37, SKY)
    k.seam([(40 + x, 142 + y), (40 + x, 197 + y)])
    return k


@unit((100,), 10.49, -32, 946)
def tempest2():
    return tempest(radials=True)


@unit((240, 241, 242), 21.82, 17, 816)
def halifax():
    """Halifax III (halifax-3)."""
    k = canvas(-2, -10, 846, 206, 240)
    c = coat(k, DE, DG, NIGHT, [(0, 118), (46, 104), (180, 92), (430, 88), (700, 88), (846, 96)], 150, seed=11)
    roundel(k, c, 500, 118, 17)
    f = curve([(690, 26), (692, 12), (700, 6), (725, 6)], 6) + curve([(745, 8), (758, 16), (765, 32), (765, 70), (764, 104), (756, 118), (740, 124)], 6) + curve([(718, 130), (700, 131), (692, 124), (690, 100)], 6)
    fin(k, f, c, far=(-9, -7))
    guns(k, ((816, 80), (836, 80)), ((816, 86), (836, 86)), ((462, 56), (482, 56)), ((462, 60), (482, 60)), ((20, 130), (4, 130)))
    tailwheel(k, 756, 132, 10, (746, 122))
    turret(k, 444, 64, 18, 17, DG)
    top = curve([(44, 99), (80, 90), (130, 80)]) + curve([(136, 72), (150, 66), (176, 64), (300, 64), (450, 64), (640, 65), (776, 67)])
    low = curve([(815, 114), (780, 120), (690, 130), (600, 145), (480, 158), (380, 166), (300, 166), (100, 164), (54, 162)])
    skin(k, top, low, c)
    k.poly(curve([(466, 158), (470, 170), (482, 178), (500, 178), (530, 166), (548, 152)]), NIGHT, 1.1, .8)
    ribs(k, (80, 178, 292, 380, 514, 622), top, low)
    k.seam([(180, 80), (690, 78)])
    k.seam([(80, 146), (300, 148), (514, 142)])
    glass(k, curve([(45, 99), (30, 106), (20, 120), (17, 134), (24, 150), (38, 160), (50, 163)]) + [(56, 163), (50, 130)], DG, [[(22, 116), (46, 116)], [(17, 132), (46, 130)], [(30, 106), (34, 157)], [(22, 147), (46, 147)]])
    glass(k, [(131, 80), (138, 71), (150, 66), (174, 65), (174, 85), (150, 85)], DG, [[(150, 66), (150, 85)], [(162, 65), (162, 85)], [(138, 74), (174, 74)]])
    turret(k, 206, 64, 9, 8, DG, n=2, base=False)
    windows(k, [(116, 122, 128, 134), (133, 121, 148, 133), (568, 93, 578, 103), (609, 94, 619, 103)])
    for x, y, a in ((193, 121, 0), (228, 118, 1)):
        airscrew(k, x - 2, y, 52)
        nac = curve([(x + 44, y - 27), (x + 90, y - 26), (x + 140, y - 10), (x + 190, y + 8), (x + 150, y + 26), (x + 100, y + 32), (x + 44, y + 32)])
        k.dark([(p + 2, q + 5) for p, q in nac], .4, 5)
        k.body(nac, SOOT, lo=.6, hi=1.4)
        rimmed(k, nac)
        radial(k, x + 5, x + 50, y - 29, y + 32, SOOT)
        cowled(k, x + 5, x + 50, y - 29, y + 32)
        spinner(k, x - 16, x + 6, y, 6, STEEL, 3)
        k.tube((x + 52, y + 24), (x + 78, y + 25), 4.5, col=PIPE)
    wing(k, curve([(291, 109), (300, 102), (330, 92), (354, 89), (384, 91), (408, 100), (428, 116), (445, 131)]), [(443, 138), (420, 142), (380, 126), (330, 124), (300, 117)], DG, NIGHT, 8,
         [[(334, 98), (326, 123)], [(390, 98), (412, 138)], [(306, 108), (420, 112)]])
    k.poly(curve([(780, 66), (792, 60), (806, 62), (816, 72), (818, 86), (812, 98)]) + [(778, 100)], DG, 1.1, .8)
    glass(k, curve([(783, 67), (793, 62), (806, 64), (814, 73), (816, 86), (811, 97)]) + [(782, 98)], DG, [[(794, 62), (794, 98)], [(805, 64), (805, 98)], [(783, 80), (816, 80)]])
    k.dark([(x - 5, y + 3) for x, y in f], .4, 4)
    fin(k, f, c, [(738, 8), (738, 124)], [[(739, y), (763, y)] for y in (30, 52, 92, 108)])
    tailplane(k, 675, 780, 75, 9, DG, NIGHT)
    return k


@unit((244, 245, 247, 248), 21.11, 19, 836)
def lancaster(radials=False):
    """Lancaster I/III (lancaster-4); radials=True: Lancaster II with Hercules engines (lancaster-3)."""
    k = canvas(4, -6, 850, 192, 244)
    c = coat(k, DE, DG, NIGHT, [(0, 90), (100, 86), (430, 84), (700, 84), (850, 88)], 150, seed=13)
    roundel(k, c, 470, 108, 17)
    f = curve([(735, 5), (722, 14), (712, 40), (706, 80), (706, 115), (714, 133), (732, 141), (752, 136), (766, 116), (769, 90), (764, 55), (754, 22), (745, 7)], closed=True)
    fin(k, f, c, far=(-9, -7))
    guns(k, ((36, 86), (16, 85)), ((36, 90), (16, 89)), ((570, 52), (586, 52)), ((570, 56), (586, 56)), ((826, 84), (842, 76)), ((828, 88), (844, 80)))
    tailwheel(k, 732, 152, 10, (724, 138))
    turret(k, 549, 62, 19, 24, DG)
    k.poly(curve([(516, 63), (534, 58), (566, 58), (600, 62), (570, 70), (536, 70)]), c, 1.2, .9)
    top = curve([(66, 71), (104, 68), (180, 62), (250, 62), (400, 61), (520, 62), (700, 66), (800, 70)])
    low = curve([(832, 124), (780, 132), (700, 139), (560, 152), (440, 158), (320, 162), (240, 161), (160, 156), (90, 149), (44, 142), (28, 134), (20, 120), (22, 108), (34, 97)])
    skin(k, top, low, c)
    ribs(k, (70, 104, 258, 346, 494, 588), top, low)
    k.seam([(104, 82), (706, 78)])
    k.seam([(104, 128), (494, 138), (700, 126)])
    glass(k, curve([(33, 100), (24, 108), (20, 120), (26, 134), (36, 138)]) + [(34, 120)], NIGHT, [[(20, 119), (34, 119)]])
    glass(k, curve([(34, 96), (36, 80), (46, 71), (58, 69), (68, 72)]) + [(68, 98)], DG, [[(48, 71), (48, 97)], [(58, 69), (58, 97)], [(35, 84), (68, 84)]])
    glass(k, curve([(104, 68), (114, 54), (130, 47), (160, 46), (200, 50), (236, 54), (250, 60)]) + [(244, 66), (200, 75), (170, 78), (118, 77)], DG,
          [[(120, 50), (120, 77)], [(140, 47), (140, 78)], [(156, 46), (156, 78)], [(174, 47), (174, 77)], [(192, 49), (192, 76)], [(212, 51), (212, 72)], [(230, 53), (230, 68)], [(110, 58), (240, 62)]])
    windows(k, [(x, 77, x + 14, 84) for x in (418, 450, 480)] + [(x, 88, x + 14, 94) for x in (520, 553, 600, 628, 656)])
    # inner nacelle below, outer one in front
    if radials:
        for x, y, r in ((146, 117, 22), (173, 109, 24)):
            airscrew(k, x, y, 54)
            nac = curve([(x + 50, y - r + 1), (x + 90, y - r), (x + 140, y - r + 8), (x + 172, y + 4), (x + 140, y + r - 2), (x + 90, y + r + 4), (x + 50, y + r)])
            k.dark([(p + 2, q + 5) for p, q in nac], .4, 5)
            k.body(nac, SOOT, lo=.6, hi=1.4)
            rimmed(k, nac)
            radial(k, x + 7, x + 54, y - r, y + r, SOOT)
            cowled(k, x + 7, x + 54, y - r, y + r)
            spinner(k, x - 21, x + 8, y, 10, SOOT)
            rimmed(k, curve([(x - 20, y - 2), (x - 10, y - 7), (x + 7, y - 10)]), 1.2)
            k.tube((x + 20, y + r), (x + 78, y + r + 1), 3.4, col=PIPE)
    else:
        airscrew(k, 150, 116, 54)
        n1 = curve([(148, 99), (200, 96), (300, 100), (346, 120), (346, 150), (300, 160), (242, 160), (190, 148), (156, 142), (150, 128)])
        k.dark([(x + 2, y + 5) for x, y in n1], .4, 5)
        k.body(n1, SOOT, lo=.6, hi=1.4)
        rimmed(k, n1)
        spinner(k, 126, 152, 111, 13, SOOT)
        rimmed(k, curve([(127, 109), (136, 102), (151, 98)]), 1.2)
        k.poly([(150, 126), (158, 126), (158, 143), (152, 141)], INK, rim=0, ink=.5)
        k.seam([(242, 140), (242, 160)])
        airscrew(k, 176, 106, 54)
        n2 = curve([(174, 91), (190, 87), (246, 85), (300, 92), (346, 111), (310, 128), (270, 137), (220, 141), (186, 137), (177, 122)])
        k.dark([(x + 2, y + 5) for x, y in n2], .4, 5)
        k.body(n2, SOOT, lo=.55, hi=1.35)
        rimmed(k, n2)
        spinner(k, 150, 177, 104, 14, SOOT)
        rimmed(k, curve([(151, 102), (160, 94), (176, 90)]), 1.2)
        k.poly([(176, 119), (184, 119), (184, 137), (178, 134)], INK, rim=0, ink=.5)
        stubs(k, 182, 224, 100, 100, 4, 4)
        k.seam([(246, 87), (246, 139)])
    wing(k, curve([(256, 93), (266, 85), (296, 75), (330, 71), (364, 74), (388, 84), (406, 101), (422, 119)]), [(420, 124), (400, 136), (376, 124), (346, 111), (300, 110), (264, 102)], DG, NIGHT, 8,
         [[(296, 84), (280, 107)], [(372, 82), (382, 126)], [(276, 94), (400, 100)]])
    k.poly(curve([(800, 72), (812, 68), (824, 72), (831, 86), (833, 104), (832, 112)]) + [(798, 112)], DG, 1.1, .8)
    glass(k, curve([(802, 74), (812, 70), (823, 74), (829, 87), (831, 108)]) + [(801, 109)], DG, [[(813, 70), (813, 109)], [(822, 74), (823, 109)], [(802, 90), (830, 90)]])
    k.dark([(x - 5, y + 3) for x, y in f], .4, 4)
    fin(k, f, c, [(746, 9), (746, 137)], [[(747, y), (763, y)] for y in (38, 62, 88, 112)])
    tailplane(k, 692, 794, 108, 9, DG, NIGHT)
    return k


@unit((246,), 21.11, 19, 836)
def lancaster2():
    return lancaster(radials=True)


@unit((243,), 21.14, 13, 893)
def manchester():
    """Manchester IA (manchester-2)."""
    k = canvas(-2, -6, 916, 206, 243)
    c = coat(k, DE, DG, NIGHT, [(0, 108), (110, 106), (450, 104), (750, 102), (916, 104)], 165, seed=15)
    roundel(k, c, 505, 124, 18)
    f = curve([(786, 5), (772, 13), (760, 40), (752, 85), (751, 120), (757, 142), (775, 155), (795, 155), (812, 140), (820, 108), (817, 65), (808, 28), (798, 9)], closed=True)
    fin(k, f, c, far=(-10, -8))
    guns(k, ((32, 101), (6, 101)), ((32, 106), (6, 106)), ((594, 60), (622, 57)), ((594, 64), (622, 61)), ((890, 94), (910, 94)), ((890, 100), (910, 100)))
    tailwheel(k, 780, 168, 11, (770, 152))
    glass(k, [(562, 74), (562, 52)] + curve([(562, 52), (570, 40), (582, 38), (594, 48), (599, 66)]) + [(599, 74)], DG, [[(572, 40), (572, 74)], [(585, 39), (585, 74)], [(562, 58), (597, 58)]])
    k.poly(curve([(540, 73), (560, 68), (600, 68), (632, 73), (600, 81), (565, 81)]), c, 1.2, .9)
    top = curve([(70, 88), (104, 84), (180, 78), (260, 73), (400, 72), (540, 72), (700, 73), (850, 76)])
    low = curve([(893, 126), (884, 138), (850, 146), (750, 155), (640, 166), (520, 177), (400, 182), (300, 184), (160, 184), (100, 181), (55, 172), (28, 164), (16, 150), (13, 138), (22, 124), (34, 120)])
    skin(k, top, low, c)
    ribs(k, (73, 104, 268, 515, 688), top, low)
    k.seam([(268, 88), (750, 88)])
    k.seam([(30, 158), (110, 165), (250, 165)])
    glass(k, curve([(29, 124), (18, 132), (13, 142), (20, 156), (29, 164)]), NIGHT, [[(14, 144), (29, 144)]])
    glass(k, curve([(29, 122), (30, 102), (42, 91), (56, 88), (69, 90)]) + [(69, 122)], DG, [[(44, 90), (44, 122)], [(56, 88), (56, 122)], [(30, 106), (69, 106)]])
    glass(k, curve([(102, 84), (114, 68), (130, 61), (160, 59), (200, 60), (240, 66), (256, 72)]) + [(246, 78), (180, 95), (116, 95)], DG,
          [[(124, 63), (124, 95)], [(145, 60), (145, 95)], [(168, 59), (168, 95)], [(192, 60), (192, 92)], [(218, 62), (218, 85)], [(110, 72), (244, 76)]])
    windows(k, [(x, 102, x + 11, 108) for x in (404, 440, 549, 596, 656, 688, 720)])
    airscrew(k, 164, 138, 66)
    nac = curve([(166, 121), (190, 112), (215, 99), (256, 104), (300, 104), (370, 140), (370, 192), (320, 199), (256, 193), (214, 186), (200, 170), (180, 160), (168, 152)])
    k.dark([(x + 2, y + 6) for x, y in nac], .4, 5)
    k.body(nac, SOOT, lo=.6, hi=1.45)
    rimmed(k, nac)
    spinner(k, 142, 168, 137, 17, SOOT)
    rimmed(k, curve([(143, 134), (150, 126), (167, 121)]), 1.2)
    k.seam([(205, 102), (205, 176)])
    k.seam([(256, 166), (370, 166)])
    k.poly([(212, 172), (254, 178), (254, 187), (218, 187)], (62, 64, 68), 1.1, .7, ink=.6)
    for y in (127, 153):
        k.tube((182, y), (220, y), 5, 6, col=PIPE)
    wing(k, curve([(246, 124), (260, 112), (300, 93), (335, 80), (358, 78), (382, 86), (410, 106), (432, 124), (445, 136)]), [(443, 140), (418, 152), (412, 141), (370, 145), (320, 146), (270, 138)], DG, NIGHT, 9,
         [[(338, 88), (320, 145)], [(366, 86), (372, 144)], [(396, 104), (414, 144)], [(276, 118), (424, 120)]])
    k.poly(curve([(850, 77), (866, 74), (880, 80), (890, 94), (892, 112), (890, 128)]) + [(850, 128)], DG, 1.1, .8)
    glass(k, curve([(852, 79), (866, 76), (879, 82), (888, 95), (890, 124)]) + [(852, 125)], DG, [[(864, 76), (864, 125)], [(878, 81), (878, 125)], [(852, 96), (888, 96)]])
    k.dark([(x - 5, y + 3) for x, y in f], .4, 4)
    fin(k, f, c, [(794, 8), (794, 154)], [[(795, y), (814, y)] for y in (42, 68, 98, 126)])
    tailplane(k, 742, 846, 122, 9, DG, NIGHT)
    return k


@unit((212,), 23.93, 5, 884)
def york():
    """York (york-1)."""
    k = canvas(-4, -6, 892, 214, 212)
    c = coat(k, DE, DG, (150, 172, 190), [(0, 178), (100, 186), (450, 184), (700, 162), (892, 132)], 170, seed=17)
    roundel(k, c, 668, 130, 17)
    f = curve([(815, 5), (800, 14), (792, 45), (784, 85), (784, 110), (794, 130), (812, 138), (832, 130), (845, 108), (846, 80), (840, 45), (830, 14)], closed=True)
    fin(k, f, c, far=(-9, -7))
    turret(k, 116, 95, 9, 8, DG, n=2, base=False)
    mast(k, 127, 95, 54, DG)
    tailwheel(k, 844, 166, 10, (834, 150))
    top = curve([(5, 145), (12, 130), (26, 119), (43, 114)]) + curve([(50, 104), (62, 100), (90, 97), (130, 94), (220, 91), (330, 90), (450, 91), (590, 94), (750, 100), (860, 108), (878, 112), (884, 122)])
    low = curve([(884, 126), (872, 136), (840, 150), (750, 166), (640, 180), (540, 191), (440, 199), (330, 203), (220, 202), (130, 196), (80, 188), (40, 174), (14, 158), (5, 146)])
    skin(k, top, low, c)
    ribs(k, (42, 131, 340, 394, 594, 750), top, low)
    k.seam([(131, 111), (750, 116)])
    k.seam([(131, 180), (394, 182), (594, 170)])
    glass(k, [(42, 129), (45, 114), (52, 104), (64, 100), (84, 99), (84, 129)], DG, [[(56, 102), (56, 129)], [(70, 100), (70, 129)], [(46, 113), (84, 113)]])
    xs = (142, 164, 187, 209, 231, 254, 276, 299)
    for x, y in [(95, 147)] + [(x, 157) for x in xs] + list(zip((404, 426, 448, 470, 493, 514, 537, 560), (157, 156, 154, 152, 150, 148, 146, 144))):
        k.disc(x, y, 9 if x == 95 else 6.6, (74, 90, 104), top=.8, bot=1.35, ink=.8, rim=.2)
    k.seam([(666, 118), (700, 118), (700, 150), (666, 153), (666, 118)][:0] or [(706, 118), (728, 119), (728, 152), (706, 154), (706, 118)])
    U = (150, 172, 190)
    propeller(k, 204, 120, 54)
    n1 = curve([(203, 104), (240, 100), (330, 108), (400, 124), (410, 150), (340, 160), (280, 156), (240, 152), (212, 148), (207, 130)])
    k.dark([(x + 2, y + 5) for x, y in n1], .35, 5)
    k.body(n1, U, lo=.6)
    spinner(k, 180, 206, 117, 13, NIGHT)
    k.poly([(207, 131), (215, 131), (215, 149), (210, 147)], INK, rim=0, ink=.5)
    propeller(k, 227, 110, 54)
    n2 = curve([(226, 96), (250, 92), (298, 92), (350, 98), (400, 108), (380, 124), (340, 136), (280, 142), (242, 140), (230, 126)])
    k.dark([(x + 2, y + 5) for x, y in n2], .35, 5)
    k.body(n2, c, lo=.55, hi=1.35)
    spinner(k, 202, 228, 108, 14, NIGHT)
    k.poly([(230, 122), (238, 122), (238, 140), (232, 138)], INK, rim=0, ink=.5)
    stubs(k, 234, 280, 103, 103, 4, 4)
    k.seam([(298, 93), (298, 141)])
    wing(k, curve([(304, 90), (316, 80), (338, 68), (360, 61), (385, 59), (412, 62), (434, 74), (450, 96), (464, 120)]), [(462, 126), (440, 138), (420, 118), (400, 106), (350, 104), (314, 98)], DG, U, 8,
         [[(352, 70), (334, 102)], [(410, 70), (436, 136)], [(330, 86), (446, 92)]])
    k.dark([(x - 5, y + 3) for x, y in f], .4, 4)
    fin(k, f, c, [(821, 8), (821, 136)], [[(822, y), (842, y)] for y in (38, 62, 90, 112)])
    tailplane(k, 772, 856, 106, 9, DG, U)
    return k


@unit((145, 146, 147), 12.47, 26, 905)
def mosquito():
    """Mosquito VI (mosquito-1)."""
    k = canvas(-6, 0, 914, 304, 145)
    c = coat(k, DG, OG, MSG, [(0, 236), (300, 236), (560, 226), (780, 204), (914, 194)], 300, seed=19)
    roundel(k, c, 560, 196, 30)
    flash(k, c, 742, 84, 32, 38)
    f = curve([(714, 164), (722, 130), (735, 92), (750, 58), (764, 34), (780, 17), (796, 12), (812, 20), (826, 50), (833, 92), (838, 140), (840, 166)])
    k.poly(f + [(830, 190), (720, 190)], c, 1.2, .85)
    k.seam([(777, 42), (779, 166)])
    for y in (28, 50, 70, 90, 110, 130, 150):
        k.seam([(784, y), (816 if y < 45 else 828, y)])
    guns(k, ((36, 214), (6, 213)), ((38, 219), (10, 219)), ((64, 246), (38, 248)))
    top = curve([(26, 222), (32, 206), (50, 190), (80, 178), (125, 172)]) + curve([(275, 154), (370, 154), (500, 156), (620, 160), (714, 164), (800, 167), (860, 173), (904, 183)])
    low = curve([(904, 187), (870, 200), (820, 208), (770, 218), (660, 234), (540, 250), (430, 264), (300, 272), (200, 274), (130, 262), (70, 248), (36, 236), (27, 226)])
    skin(k, top, low, c)
    ribs(k, (72, 376, 770), top, low)
    mast(k, 352, 154, 100, DG)
    glass(k, curve([(122, 172), (132, 156), (142, 144), (156, 139), (176, 137), (210, 139), (242, 145), (276, 154)]) + [(240, 166), (206, 172), (160, 175)], DG,
          [[(165, 138), (152, 174)], [(209, 139), (207, 171)], [(152, 145), (146, 173)], [(142, 146), (276, 154)][:0] or [(209, 154), (262, 157)]])
    propeller(k, 60, 211, 108)
    nac = curve([(76, 186), (120, 180), (180, 178), (260, 182), (340, 196), (400, 206), (437, 215), (426, 240), (404, 260), (370, 276), (300, 278), (200, 277), (140, 266), (90, 248), (76, 240)])
    k.dark([(x + 3, y + 7) for x, y in nac], .4, 6)
    k.body(nac, c, lo=.55)
    spinner(k, 30, 78, 213, 27, SKY)
    k.seam([(155, 180), (155, 268)])
    k.seam([(280, 184), (280, 277)])
    k.seam([(200, 266), (340, 263)])
    stubs(k, 92, 150, 207, 209, 5, 6)
    k.poly([(92, 252), (138, 262), (138, 272), (104, 268)], INK, 1, .7, ink=.6)
    wing(k, curve([(178, 200), (192, 186), (212, 176), (250, 176), (290, 184), (330, 192), (380, 204)]), [(380, 207), (330, 210), (260, 212), (200, 210)], DG, MSG, 8,
         [[(236, 182), (232, 211)], [(300, 190), (318, 210)]])
    tailplane(k, 762, 888, 184, 14, DG, MSG)
    return k


@unit((192, 193, 194), 12.7, 5, 818)
def beaufighter():
    """Beaufighter (beaufighter-1), clear observer's dome."""
    k = canvas(-4, -8, 826, 306, 192)
    c = coat(k, DG, OG, MSG, [(0, 172), (200, 178), (460, 180), (640, 170), (826, 158)], 260, seed=23)
    roundel(k, c, 520, 148, 30)
    flash(k, c, 706, 56, 34, 36)
    tailwheel(k, 648, 190, 12, (640, 176))
    f = curve([(652, 106), (672, 70), (696, 42), (722, 18), (745, 4), (766, 2), (784, 14), (798, 44), (808, 84), (816, 118), (812, 142), (798, 162), (772, 172), (750, 174)])
    k.poly(f + [(660, 170)], c, 1.2, .85)
    k.seam([(724, 20), (738, 82), (750, 82), (750, 174)])
    for y in (20, 38, 58, 84, 110, 138):
        k.seam([(738 if y < 82 else 751, y), (782 + (y - 20) * .22, y)])
    top = curve([(60, 118), (100, 112), (124, 104), (142, 82)]) + curve([(150, 78), (200, 76), (300, 75), (375, 76), (440, 86), (520, 94), (600, 103), (652, 108), (750, 118)])
    low = curve([(752, 174), (700, 180), (600, 192), (500, 204), (400, 214), (300, 217), (200, 212), (110, 202), (70, 190)])
    skin(k, top, low, c)
    ribs(k, (182, 266, 316, 444, 502, 614, 674), top, low)
    k.seam([(182, 90), (380, 90)])
    k.seam([(444, 104), (614, 114)])
    mast(k, 292, 76, 34, DG, r=2)
    glass(k, [(118, 110), (140, 84), (148, 80), (182, 77), (182, 116), (148, 118), (124, 118)], DG, [[(148, 80), (148, 118)], [(140, 86), (182, 86)]])
    glass(k, curve([(376, 80), (384, 69), (402, 63), (424, 65), (438, 76), (442, 90)]) + [(410, 92)], DG, [[(396, 65), (396, 88)], [(420, 64), (420, 92)]])
    guns(k, ((160, 206), (128, 204)), ((160, 211), (130, 210)))
    propeller(k, 30, 167, 128)
    nac = curve([(118, 118), (160, 118), (220, 118), (300, 140), (322, 176), (296, 214), (268, 232), (240, 236), (190, 229), (150, 220), (118, 214)])
    k.dark([(x + 3, y + 7) for x, y in nac], .4, 6)
    k.body(nac, c, lo=.55)
    k.seam([(156, 119), (156, 222)])
    k.seam([(156, 200), (290, 202)])
    k.poly(curve([(68, 119), (72, 108), (110, 110), (140, 116)]) + [(140, 122), (70, 122)], c, 1.2, .9)
    radial(k, 43, 122, 118, 214, c)
    k.tube((44, 124), (44, 208), 2.6, col=PIPE, rim=0, ink=.4)
    spinner(k, 5, 44, 167, 13, STEEL, 5)
    k.tube((124, 206), (166, 210), 6, col=PIPE)
    wing(k, curve([(146, 170), (150, 154), (166, 146), (182, 126), (204, 117), (240, 115), (278, 119), (310, 134), (344, 150), (412, 166)]), [(412, 169), (340, 178), (280, 181), (200, 180), (160, 176)], DG, MSG, 11,
         [[(196, 126), (176, 178)], [(280, 127), (330, 178)], [(170, 154), (360, 160)]])
    tailplane(k, 656, 764, 122, 15, DG, MSG)
    return k


@unit((81,), 8.2, 4, 838)
def dxxi():
    """Fokker D.XXI, Twin Wasp version (dxxi-1), without markings."""
    k = canvas(-4, -2, 846, 342, 81)
    c = coat(k, (92, 98, 66), (52, 54, 50), (170, 178, 182), [(0, 178), (200, 182), (400, 184), (660, 166), (846, 158)], 230, seed=29, share=.42)
    tailwheel(k, 698, 198, 15, (686, 172))
    k.disc(186, 304, 29, (32, 32, 36), top=1.1, bot=.8)
    f = curve([(678, 84), (700, 56), (722, 28), (742, 12), (764, 5), (786, 8), (806, 26), (818, 56), (828, 100), (836, 136), (832, 154), (816, 160), (780, 164)])
    k.poly(f + [(690, 168)], c, 1.2, .85)
    k.seam([(757, 6), (757, 164)])
    for y in (30, 54, 78, 104, 130):
        k.seam([(758, y), (802 + (y - 30) * .27, y)])
    top = curve([(142, 80), (180, 76), (240, 73), (292, 71)]) + curve([(450, 48), (500, 57), (560, 71), (610, 80), (678, 84), (757, 88)])
    low = curve([(757, 164), (700, 170), (600, 180), (500, 191), (400, 199), (300, 204), (220, 206), (142, 208)])
    skin(k, top, low, c)
    ribs(k, (190, 318, 506, 556, 624), top, low)
    k.seam([(142, 104), (320, 102)])
    k.seam([(190, 152), (480, 152), (757, 150)])
    for y in (112, 124, 137):
        k.line([(388, y + 4), (756, y - 6)], .8, INK, 90)
    glass(k, [(292, 71), (318, 52), (322, 44)] + curve([(322, 44), (344, 38), (380, 36), (416, 38), (450, 44)]) + [(446, 84), (318, 84)], (92, 98, 66),
          [[(322, 45), (318, 84)], [(352, 38), (352, 84)], [(384, 37), (384, 84)], [(322, 48), (448, 48)]])
    k.tube((238, 65), (292, 65), 2.6, col=GUN, ink=.7)
    k.tube((250, 66), (250, 73), 2, col=GUN, ink=.6)
    radial(k, 45, 144, 76, 206, c)
    for y in (90, 124, 170):
        k.poly(oval(85, y, 8, 4), c, 1.4, .8, ink=.6)
    k.tube((140, 205), (122, 218), 6, col=PIPE)
    k.tube((174, 206), (160, 222), 6, col=PIPE)
    propeller(k, 35, 142, 143)
    spinner(k, 4, 46, 142, 8, STEEL, 3)
    # fixed leg in its spat
    k.poly([(176, 204), (244, 202)] + curve([(244, 202), (218, 218), (208, 236), (208, 262), (214, 274)]) + [(176, 274)], c, 1.1, .8)
    k.disc(184, 306, 30, RUBBER)
    k.poly(curve([(182, 270), (158, 276), (142, 292), (139, 306), (146, 318), (168, 324), (210, 322), (238, 312), (260, 299), (236, 284), (210, 273)], closed=True), c, 1.2, .8)
    k.seam([(182, 272), (184, 323)])
    wing(k, curve([(174, 188), (184, 176), (208, 167), (240, 165), (276, 169), (310, 180), (380, 199)]), [(380, 202), (300, 205), (220, 202), (184, 196)], (92, 98, 66), (170, 178, 182), 9,
         [[(216, 170), (212, 201)], [(270, 172), (330, 202)]])
    k.tube((662, 108), (690, 164), 2.4, col=c.getpixel((5, 5)), ink=.7)
    k.tube((690, 106), (692, 164), 2.4, col=c.getpixel((5, 5)), ink=.7)
    tailplane(k, 628, 742, 103, 12, (92, 98, 66), (170, 178, 182))
    return k


@unit((82,), 8.35, 5, 840)
def myrsky():
    """VL Myrsky II (myrsky-1), without markings."""
    k = canvas(-4, -2, 848, 344, 82)
    g = (92, 98, 66)
    c = coat(k, g, (52, 54, 50), (150, 172, 190), [(0, 206), (200, 214), (400, 214), (660, 196), (848, 186)], 250, seed=31, share=.42)
    tailwheel(k, 690, 232, 15, (670, 206))
    f = curve([(664, 110), (680, 70), (698, 36), (720, 16), (742, 9), (770, 10), (796, 26), (814, 58), (826, 100), (838, 136), (836, 158), (820, 174), (780, 182), (740, 188)])
    k.poly(f + [(670, 190)], c, 1.2, .85)
    k.seam([(758, 10), (752, 186)])
    for y in (36, 60, 84, 112, 138, 162):
        k.seam([(758, y), (800 + (y - 36) * .3, y)])
    top = curve([(142, 100), (200, 99), (260, 98), (302, 100)]) + curve([(476, 78), (520, 85), (580, 97), (650, 109), (752, 116)])
    low = curve([(752, 190), (680, 204), (580, 220), (480, 232), (380, 238), (280, 240), (200, 238), (142, 234)])
    skin(k, top, low, c)
    ribs(k, (166, 210, 350, 522, 650), top, low)
    k.seam([(210, 132), (354, 132)])
    k.seam([(350, 120), (522, 122), (650, 130)])
    k.seam([(354, 172), (740, 168)])
    k.seam([(440, 134), (478, 134), (478, 174), (442, 174), (440, 134)])
    mast(k, 272, 98, 38, g, (742, 10), 2)
    glass(k, [(302, 101), (330, 82), (354, 72)] + curve([(354, 72), (380, 69), (420, 71), (476, 78), (520, 86)]) + [(520, 119), (356, 114), (304, 104)], g,
          [[(356, 72), (356, 114)], [(438, 72), (438, 117)], [(476, 78), (476, 118)], [(356, 84), (438, 84)]])
    radial(k, 52, 144, 99, 233, c)
    for i in range(4):
        k.tube((150, 150 + i * 10), (160, 151 + i * 10), 4, col=PIPE, ink=.6)
    propeller(k, 37, 168, 152)
    spinner(k, 5, 54, 168, 26, g)
    guns(k, ((172, 118), (150, 118)))
    wing(k, curve([(178, 216), (194, 196), (212, 180), (240, 175), (280, 176), (330, 190), (380, 208), (440, 194), (442, 220)][:7] + [(410, 218), (436, 222)]), [(436, 226), (380, 233), (300, 238), (230, 236), (190, 226)], g, (150, 172, 190), 10,
         [[(226, 184), (216, 235)], [(320, 192), (350, 236)], [(200, 204), (380, 212)]])
    tailplane(k, 672, 794, 98, 13, g, (150, 172, 190))
    return k


@unit((682,), 8.02, 5, 855)
def buffalo():
    """Brewster 239 / F2A (buffalo-4), in Finnish paint without markings."""
    k = canvas(-4, -2, 866, 366, 682)
    g = (92, 98, 66)
    c = coat(k, g, (52, 54, 50), (150, 172, 190), [(0, 226), (200, 234), (400, 234), (660, 214), (866, 196)], 250, seed=37, share=.42)
    tailwheel(k, 748, 264, 11, (730, 246))
    f = curve([(560, 122), (640, 88), (700, 48), (734, 22), (756, 18), (780, 26), (804, 58), (818, 104), (826, 152), (836, 172)])
    k.poly(f + [(840, 200), (600, 180)], c, 1.2, .85)
    k.seam([(738, 24), (744, 168)])
    for y in (32, 54, 76, 98, 120, 140):
        k.seam([(754, y), (784 + (y - 32) * .3, y)])
    k.seam([(744, 164), (806, 176), (836, 168)])
    top = curve([(136, 118), (200, 113), (292, 108)]) + curve([(484, 76), (546, 100), (620, 124), (700, 148), (790, 172), (856, 194)])
    low = curve([(856, 198), (844, 218), (800, 228), (720, 240), (600, 262), (480, 278), (380, 288), (280, 293), (200, 290), (136, 286)])
    skin(k, top, low, c)
    ribs(k, (188, 240, 300, 486, 780), top, low)
    k.seam([(300, 162), (486, 162), (780, 186)])
    k.seam([(240, 238), (486, 238), (700, 226)])
    glass(k, [(288, 109), (346, 76), (350, 76), (484, 76), (548, 100), (546, 144), (410, 142), (346, 142), (312, 124)], g,
          [[(350, 76), (346, 142)], [(396, 76), (396, 142)], [(414, 76), (414, 142)], [(434, 76), (434, 142)], [(460, 76), (460, 142)], [(484, 77), (484, 143)], [(516, 88), (516, 143)], [(350, 92), (484, 92)]])
    k.poly(curve([(168, 264), (172, 244), (196, 236), (238, 236), (262, 248), (264, 266), (250, 286), (200, 290)]), (60, 62, 62), .9, .7, ink=.6)
    k.disc(218, 262, 28, RUBBER)
    k.disc(218, 262, 12, STEEL)
    k.disc(188, 344, 0.01, INK, ink=0, rim=0)
    radial(k, 56, 142, 120, 288, c)
    propeller(k, 47, 202, 160)
    spinner(k, 5, 58, 202, 20, STEEL, 8)
    guns(k, ((176, 106), (152, 107)))
    wing(k, curve([(200, 190), (208, 174), (232, 166), (280, 167), (330, 172), (370, 182), (400, 208), (428, 226)]), [(428, 229), (380, 233), (300, 236), (220, 228), (204, 210)], g, (150, 172, 190), 10,
         [[(236, 172), (232, 230)], [(330, 178), (372, 232)], [(214, 196), (390, 202)]])
    tailplane(k, 718, 862, 196, 12, g, (150, 172, 190))
    return k


@unit((72,), 7.88, 4, 819)
def ik2():
    """Ikarus IK-2 (ik2-1)."""
    k = canvas(-4, -2, 828, 366, 72)
    A, B, U = (92, 100, 66), (116, 88, 62), (150, 172, 190)
    c = coat(k, A, B, U, [(0, 198), (200, 214), (400, 208), (700, 186), (828, 172)], 210, seed=41)
    for q, col in ((1, (44, 58, 106)), (.72, (222, 222, 216)), (.42, (170, 48, 44))):
        flat(k, c, oval(590, 158, 23 * q), col)
    for a, b in ((23, 4), (4, 23)):
        flat(k, c, [(590 - a, 158 - b), (590 + a, 158 - b), (590 + a, 158 + b), (590 - a, 158 + b)], (222, 222, 216))
    flash(k, c, 742, 8, 66, 24, ((44, 58, 106),), (1,)) if False else None
    for i, col in enumerate(((44, 58, 106), (222, 222, 216), (170, 48, 44))):
        flat(k, c, [(742, 62 + i * 14), (806, 62 + i * 14), (808, 76 + i * 14), (742, 76 + i * 14)], col)
    tailwheel(k, 716, 222, 14, (700, 194))
    # far leg and far wing edge
    k.disc(236, 312, 38, (32, 32, 36), top=1.1, bot=.8)
    f = curve([(652, 134), (672, 90), (690, 52), (704, 26), (724, 9), (748, 4), (774, 12), (790, 36), (802, 84), (812, 126), (816, 150), (804, 170), (780, 180), (740, 188)])
    k.poly(f + [(660, 190)], c, 1.2, .85)
    k.seam([(738, 36), (738, 188)])
    k.seam([(700, 36), (738, 36)])
    for y in (16, 38, 66, 96, 128, 156):
        k.seam([(740, y), (772 + (y - 16) * .27, y)])
    top = curve([(34, 146), (60, 136), (100, 130), (150, 126), (200, 122), (380, 100)]) + curve([(456, 94), (520, 104), (580, 116), (650, 132), (738, 140)])
    low = curve([(738, 190), (640, 202), (500, 214), (380, 226), (320, 232), (220, 236), (140, 234), (90, 222), (56, 202), (36, 184)])
    skin(k, top, low, c)
    ribs(k, (64, 120, 220, 382, 456, 516), top, low)
    k.seam([(64, 168), (382, 168)])
    k.seam([(70, 210), (382, 212)])
    for y in (150, 164, 178):
        k.line([(456, y), (700, y + 2)], .8, INK, 90)
    k.tube((116, 98), (200, 98), 1.8, col=GUN, ink=.7)
    for x in (82, 106, 116, 142, 154, 176):
        k.poly(oval(x, 156, 5, 3.4), PIPE, .8, .5, ink=.6)
    for x0 in (56, 140, 200):
        for i in range(4):
            k.line([(x0 + i * 6, 172), (x0 + i * 6, 184)], 2, INK)
    glass(k, [(350, 108), (384, 95), (454, 94), (454, 140), (384, 126)], A, [[(384, 95), (384, 126)], [(384, 103), (454, 103)], [(384, 117), (454, 121)]])
    # wing on top of the fuselage, struts, legs
    k.tube((228, 116), (228, 258), 5.5, col=A)
    k.tube((316, 118), (316, 226), 5, col=A)
    k.line([(236, 120), (312, 218)], 1.4, INK)
    k.line([(310, 120), (236, 186)], 1.4, INK)
    k.tube((232, 186), (314, 226), 5, col=A)
    k.tube((314, 230), (248, 296), 5, col=A)
    k.tube((228, 250), (228, 300), 7, col=A)
    k.disc(228, 324, 42, RUBBER)
    k.disc(228, 324, 27, A)
    k.disc(228, 324, 5, STEEL)
    k.poly(curve([(172, 214), (176, 208), (200, 210), (198, 218), (180, 224)]) + [(172, 224)], c, 1.2, .8, ink=.8)
    wing(k, curve([(196, 98), (204, 87), (230, 81), (264, 81), (310, 88), (360, 98), (420, 110)]), [(420, 113), (350, 114), (270, 114), (212, 111)], A, U, 8, [[(228, 86), (226, 112)], [(316, 92), (320, 113)]])
    propeller(k, 25, 166, 120)
    spinner(k, 4, 37, 166, 20, STEEL, 3)
    tailplane(k, 682, 786, 140, 11, A, U)
    return k


@unit((77,), 7.6, 6, 842)
def p24():
    """PZL P.24 E (p24-2), Romanian."""
    k = canvas(-4, -2, 852, 408, 77)
    A, B, U = (92, 100, 66), (116, 88, 62), (150, 172, 190)
    c = coat(k, A, B, U, [(0, 236), (300, 240), (700, 190), (852, 180)], 240, seed=43)
    for q, col in ((1, (44, 58, 106)), (.68, (206, 176, 62)), (.36, (170, 48, 44))):
        flat(k, c, oval(612, 178, 25 * q), col)
    flash(k, c, 762, 50, 50, 26, ((44, 58, 106), (206, 176, 62), (170, 48, 44)), (.34, .33, .33))
    k.disc(178, 352, 34, (32, 32, 36), top=1.1, bot=.8)
    k.tube((704, 206), (738, 236), 2.4, col=STEEL)
    k.tube((744, 208), (736, 236), 2.4, col=STEEL)
    k.poly([(726, 232), (746, 238), (740, 244), (730, 240)], STEEL, 1, .7, ink=.7)
    f = curve([(645, 140), (668, 132), (682, 112), (694, 72), (704, 42), (720, 20), (742, 10), (764, 10), (784, 22), (796, 36)]) + [(800, 44), (836, 134)] + curve([(836, 134), (842, 156), (836, 176), (818, 190), (758, 207)])
    k.poly(f + [(660, 206)], c, 1.2, .85)
    k.seam([(758, 32), (758, 207)])
    for y in (45, 74, 103, 132):
        k.seam([(706 - (y - 45) * .2, y), (758, y)])
        k.seam([(762, y), (802 + (y - 45) * .36, y)])
    top = curve([(142, 144), (150, 124), (180, 114), (280, 112), (350, 113)]) + curve([(418, 112), (500, 122), (580, 131), (645, 139), (758, 150)])
    low = curve([(758, 207), (640, 224), (520, 240), (400, 257), (300, 269), (230, 274), (180, 274), (142, 262)])
    skin(k, top, low, c)
    ribs(k, (302, 422, 552, 676), top, low)
    k.seam([(302, 164), (758, 163)])
    k.seam([(302, 250), (758, 192)])
    k.poly([(188, 164), (232, 164), (232, 222), (188, 222)], mix(A, INK, .3), 1, .8, ink=.6)
    for i in range(12):
        k.line([(189, 168 + i * 4.6), (231, 168 + i * 4.6)], 1.4, INK, 160)
    for y in (166, 190, 216):
        for x in (152, 161):
            k.line([(x, y - 7), (x, y + 7)], 3, INK)
    glass(k, [(326, 134), (348, 116), (352, 112), (418, 112), (418, 158), (350, 158), (334, 156)], A, [[(350, 113), (350, 158)], [(394, 113), (394, 158)], [(350, 122), (418, 122)]])
    glass(k, [(424, 124), (486, 129), (486, 146), (424, 145)], A)
    radial(k, 41, 142, 142, 284, c, gills=False)
    k.poly(curve([(160, 268), (156, 284), (140, 298), (126, 299)]) + [(128, 288), (142, 284), (146, 270)], PIPE, 1.1, .7)
    propeller(k, 12, 212, 156, 8)
    spinner(k, 22, 42, 212, 12, STEEL, 6)
    # struts, legs, wheel
    k.tube((180, 122), (177, 236), 6, col=A)
    k.tube((256, 122), (251, 238), 6, col=A)
    for x in (178, 256):
        k.poly(curve([(x - 18, 236), (x + 22, 234), (x + 20, 246), (x + 6, 256), (x - 16, 256)]), c, 1.2, .8, ink=.8)
    k.tube((250, 260), (192, 332), 7, col=A)
    k.tube((177, 258), (177, 340), 8, col=A)
    k.disc(172, 363, 40, RUBBER)
    k.disc(172, 363, 26, A)
    k.disc(172, 363, 5, STEEL)
    k.tube((132, 110), (156, 110), 3, col=GUN, ink=.7)
    wing(k, curve([(150, 113), (158, 103), (180, 96), (215, 95), (260, 99), (310, 108), (370, 121)]), [(370, 124), (300, 122), (220, 118), (160, 118)], A, U, 7, [[(184, 100), (184, 117)], [(254, 103), (258, 119)]])
    k.tube((746, 156), (757, 192), 4, col=A)
    tailplane(k, 678, 806, 151, 11, A, U)
    return k


@unit((74,), 8.0, 4, 823)
def ik3():
    """Rogozarski IK-3 (ik3-1)."""
    k = canvas(-4, -4, 832, 304, 74)
    A, B, U = (92, 100, 66), (116, 88, 62), (150, 172, 190)
    c = coat(k, A, B, U, [(0, 186), (200, 200), (450, 200), (832, 166)], 230, seed=45)
    for q, col in ((1, (44, 58, 106)), (.72, (222, 222, 216)), (.42, (170, 48, 44))):
        flat(k, c, oval(570, 146, 25 * q), col)
    for a, b in ((25, 4), (4, 25)):
        flat(k, c, [(570 - a, 146 - b), (570 + a, 146 - b), (570 + a, 146 + b), (570 - a, 146 + b)], (222, 222, 216))
    for i, col in enumerate(((44, 58, 106), (222, 222, 216), (170, 48, 44))):
        flat(k, c, [(770, 48 + i * 12), (822, 48 + i * 12), (822, 60 + i * 12), (770, 60 + i * 12)], col)
    tailwheel(k, 728, 207, 12, (716, 188))
    f = curve([(684, 100), (719, 55), (745, 16), (772, 4), (794, 11), (806, 34), (816, 90), (823, 139), (816, 160), (794, 172), (766, 177)])
    k.poly(f + [(690, 180)], c, 1.2, .85)
    k.seam([(770, 5), (766, 177)])
    for y in (32, 60, 88, 118, 148):
        k.seam([(771, y), (820, y)])
    top = curve([(63, 119), (92, 114), (219, 106), (323, 101)]) + curve([(427, 75), (474, 75), (544, 80), (614, 89), (684, 100), (768, 108)])
    low = curve([(768, 177), (702, 191), (614, 204), (526, 213), (447, 222), (351, 228), (219, 228), (167, 222), (114, 209), (79, 188), (63, 175)])
    skin(k, top, low, c)
    ribs(k, (213, 250, 424, 668), top, low)
    k.seam([(63, 131), (424, 131)])
    k.seam([(63, 180), (424, 180)])
    for y in (138, 156, 174):
        k.line([(430, y), (690, y - 8)], .8, INK, 80)
    stubs(k, 98, 206, 143, 143, 6, 4)
    glass(k, [(323, 102), (346, 75), (427, 75), (427, 124), (346, 123), (330, 112)], A, [[(346, 75), (346, 123)], [(346, 83), (427, 83)]])
    propeller(k, 50, 147, 144)
    spinner(k, 4, 64, 147, 28, A)
    wing(k, curve([(200, 214), (219, 200), (250, 194), (298, 197), (351, 206), (400, 216), (447, 225)]), [(447, 227), (380, 233), (300, 235), (222, 227)], A, U, 9,
         [[(240, 200), (234, 229)], [(330, 204), (360, 233)]])
    tailplane(k, 700, 806, 109, 11, A, U)
    return k


@unit((78, 79), 8.97, 5, 735)
def iar80():
    """IAR 80 (iar80-2)."""
    k = canvas(-4, -2, 744, 272, 78)
    A, B, U = (92, 100, 66), (116, 88, 62), (150, 172, 190)
    c = coat(k, A, B, U, [(0, 154), (200, 162), (400, 160), (744, 142)], 210, seed=47)
    for q, col in ((1, (44, 58, 106)), (.68, (206, 176, 62)), (.36, (170, 48, 44))):
        flat(k, c, oval(520, 132, 21 * q), col)
    flash(k, c, 684, 46, 40, 22, ((44, 58, 106), (206, 176, 62), (170, 48, 44)), (.34, .33, .33))
    for a, b in (((640, 158), (662, 176)), ((674, 154), (662, 176))):
        k.tube(a, b, 2.4, col=STEEL)
    f = curve([(612, 101), (624, 88), (635, 64), (655, 29), (675, 14), (694, 13), (710, 22), (720, 53), (732, 96), (734, 123), (718, 144), (678, 156)])
    k.poly(f + [(612, 160)], c, 1.2, .85)
    k.seam([(682, 14), (680, 156)])
    for y in (34, 60, 84, 106, 128):
        k.seam([(683, y), (733, y)])
    top = curve([(144, 89), (220, 88), (340, 89)]) + curve([(451, 82), (518, 91), (596, 101), (680, 108)])
    low = curve([(680, 156), (596, 166), (471, 177), (340, 183), (240, 187), (144, 187)])
    skin(k, top, low, c)
    ribs(k, (190, 340, 596), top, low)
    k.seam([(190, 111), (596, 112)])
    k.seam([(340, 148), (596, 144)])
    for x in (164, 170, 176):
        for y in (98, 122):
            k.line([(x, y - 5), (x, y + 5)], 1.8, INK)
    mast(k, 366, 74, 38, A, (690, 14))
    glass(k, curve([(340, 90), (365, 71), (392, 64), (424, 69), (451, 82)]) + [(430, 106), (374, 106), (356, 100)], A, [[(372, 68), (374, 106)], [(420, 68), (416, 106)]])
    radial(k, 45, 146, 88, 189, c)
    k.tube((126, 192), (156, 194), 6, col=PIPE)
    propeller(k, 38, 134, 122)
    spinner(k, 5, 46, 134, 20, A)
    guns(k, ((172, 160), (148, 160)))
    wing(k, curve([(163, 170), (172, 156), (190, 147), (227, 145), (275, 151), (340, 172)]), [(340, 175), (290, 180), (220, 183), (172, 180)], A, U, 8, [[(200, 151), (194, 182)], [(262, 155), (286, 179)]])
    tailplane(k, 614, 716, 115, 10, A, U)
    return k


@unit((75,), 7.99, 25, 727)
def re2000():
    """Reggiane Re.2000 / Heja (re2000-1), Hungarian."""
    k = canvas(14, -6, 736, 284, 75)
    A, B, U = (84, 94, 62), (120, 92, 62), (150, 172, 190)
    c = coat(k, A, B, U, [(0, 186), (300, 184), (560, 168), (736, 142)], 170, seed=51)
    flat(k, c, [(490, 118), (536, 118), (536, 164), (490, 164)], (34, 34, 36))
    for a, b in ((20, 5), (5, 20)):
        flat(k, c, [(513 - a, 141 - b), (513 + a, 141 - b), (513 + a, 141 + b), (513 - a, 141 + b)], (222, 222, 216))
    for i, col in enumerate(((170, 48, 44), (222, 222, 216), (70, 112, 70))):
        flat(k, c, [(660, 60 + i * 13), (726, 60 + i * 13), (726, 73 + i * 13), (660, 73 + i * 13)], col)
    tailwheel(k, 629, 195, 11, (618, 176))
    f = curve([(551, 106), (597, 63), (637, 23), (660, 9), (689, 20), (714, 63), (727, 109), (723, 146)])
    k.poly(f + [(660, 164), (556, 160)], c, 1.2, .85)
    k.seam([(660, 9), (658, 138)])
    for y in (36, 62, 90, 116):
        k.seam([(662, y), (724, y)])
    top = curve([(150, 70), (190, 71), (235, 76)]) + curve([(339, 53), (402, 67), (450, 84), (551, 107), (640, 126), (722, 145)])
    low = curve([(722, 148), (654, 164), (574, 178), (459, 194), (367, 203), (230, 209), (150, 208)])
    skin(k, top, low, c)
    ribs(k, (182, 216, 350, 420, 540), top, low)
    k.seam([(216, 128), (570, 134)])
    k.seam([(350, 100), (460, 104), (560, 116)])
    mast(k, 398, 66, 6, A, (660, 10), 2)
    glass(k, [(235, 77), (266, 54), (339, 52), (339, 91), (273, 90)], A, [[(273, 54), (273, 90)], [(306, 53), (306, 91)]])
    radial(k, 78, 156, 72, 200, c)
    k.body(curve([(104, 196), (112, 208), (160, 210), (216, 206)]) + [(216, 200), (104, 190)], U, lo=.6)
    propeller(k, 63, 137, 134)
    spinner(k, 25, 80, 137, 20, A)
    guns(k, ((160, 168), (126, 168)))
    wing(k, curve([(184, 184), (194, 162), (230, 152), (287, 157), (340, 172), (400, 194)]), [(400, 197), (320, 206), (230, 207), (190, 198)], A, U, 9, [[(230, 158), (222, 206)], [(300, 164), (340, 204)]])
    tailplane(k, 572, 708, 145, 11, A, U)
    return k


@unit((115, 116), 8.16, 6, 767)
def re2002():
    """Reggiane Re.2002 (re2002-1)."""
    k = canvas(-4, -4, 776, 300, 115)
    A, U = (84, 94, 62), IGREY
    c = coat(k, A, A, U, [(0, 192), (300, 192), (600, 176), (776, 150)], 200, seed=53)
    flat(k, c, [(520, 80), (552, 80), (552, 220), (520, 220)], (216, 216, 208))
    savoy(k, c, 727, 88, 24)
    tailwheel(k, 667, 205, 12, (650, 180))
    f = curve([(569, 115), (624, 69), (679, 17), (707, 7), (732, 22), (756, 81), (767, 124), (759, 154)])
    k.poly(f + [(690, 176), (575, 170)], c, 1.2, .85)
    k.seam([(704, 8), (702, 146)])
    for y in (36, 64, 112, 134):
        k.seam([(705, y), (764, y)])
    top = curve([(165, 90), (210, 91), (251, 95)]) + curve([(357, 63), (428, 83), (496, 105), (569, 116), (680, 136), (758, 153)])
    low = curve([(758, 158), (685, 175), (539, 196), (404, 209), (245, 219), (165, 217)])
    skin(k, top, low, c)
    ribs(k, (208, 356, 420, 560), top, low)
    k.seam([(208, 138), (590, 140)])
    k.seam([(420, 176), (590, 166)])
    mast(k, 377, 68, 5, A, (706, 8), 2)
    glass(k, [(251, 96), (291, 65), (357, 62), (357, 101), (294, 101)], A, [[(294, 65), (294, 101)], [(326, 63), (326, 101)], [(294, 73), (357, 71)]])
    radial(k, 55, 172, 92, 216, c)
    for y in (106, 134, 186, 204):
        k.poly(oval(100, y, 10, 4), c, 1.4, .8, ink=.6)
    k.tube((152, 214), (176, 222), 6, col=PIPE)
    propeller(k, 44, 156, 142)
    spinner(k, 6, 57, 156, 24, (222, 222, 214))
    guns(k, ((206, 198), (176, 198)))
    wing(k, curve([(198, 204), (212, 180), (257, 169), (318, 172), (370, 186), (430, 205)]), [(430, 208), (340, 219), (250, 221), (206, 214)], A, U, 10, [[(246, 176), (240, 220)], [(326, 178), (370, 216)]])
    tailplane(k, 602, 748, 155, 12, A, U)
    return k


@unit((124,), 8.02, 4, 939)
def sai207():
    """Ambrosini S.A.I. 207 (sai207-1)."""
    k = canvas(-4, -2, 950, 324, 124)
    A, U = (84, 94, 62), IGREY
    c = coat(k, A, A, U, [(0, 206), (300, 206), (700, 194), (950, 184)], 200, seed=55)
    flat(k, c, [(640, 90), (680, 90), (680, 240), (640, 240)], (216, 216, 208))
    savoy(k, c, 876, 112, 25)
    k.disc(809, 236, 11, RUBBER)
    k.poly(curve([(790, 210), (788, 226), (808, 234), (836, 226), (826, 210)]), c, 1.1, .8)
    f = curve([(743, 136), (770, 131), (798, 91), (826, 47), (848, 33), (876, 43), (892, 74), (902, 120), (911, 165)])
    k.poly(f + [(900, 190), (760, 190)], c, 1.2, .85)
    k.seam([(849, 34), (849, 165), (911, 165)])
    for y in (64, 86, 140):
        k.seam([(850, y), (906, y)])
    top = curve([(48, 131), (67, 125), (150, 120), (255, 118), (368, 116)]) + curve([(477, 96), (560, 108), (665, 124), (743, 136), (849, 160), (939, 184)])
    low = curve([(939, 188), (865, 204), (776, 212), (554, 226), (333, 235), (200, 236), (94, 236), (58, 236), (50, 222), (48, 176)])
    skin(k, top, low, c)
    ribs(k, (92, 254, 368, 560), top, low)
    k.seam([(48, 162), (254, 164)])
    k.seam([(254, 142), (560, 142)])
    k.poly([(47, 184), (54, 184), (57, 234), (50, 224)], INK, rim=0, ink=.5)
    for x in (105, 174, 244):
        k.poly([(x - 4, 164), (x + 4, 164), (x + 4, 174), (x - 4, 174)], INK, rim=0, ink=0)
    k.poly(oval(90, 125, 24, 4), c, 1.4, .8, ink=.7)
    mast(k, 491, 98, 66, A, (826, 48))
    glass(k, [(368, 117), (394, 96), (477, 96), (477, 141), (394, 138), (374, 128)], A, [[(394, 97), (394, 138)], [(434, 96), (434, 140)], [(394, 107), (477, 107)]])
    glass(k, curve([(482, 108), (520, 114), (549, 124), (546, 132), (482, 128)]) + [(482, 108)], A)
    propeller(k, 34, 153, 150)
    spinner(k, 4, 49, 153, 23, A)
    wing(k, curve([(262, 220), (275, 202), (290, 192), (355, 178), (410, 190), (477, 226)]), [(477, 229), (400, 236), (330, 237), (274, 230)], A, U, 10, [[(320, 187), (300, 235)], [(396, 192), (420, 234)]])
    tailplane(k, 780, 910, 182, 10, A, U)
    return k


@unit((272,), 16.2, 4, 852)
def sm79():
    """SM.79 III (sm79-1), no ventral gondola."""
    k = canvas(-4, -4, 864, 256, 272)
    A, B, U = SAND, IGREEN, IGREY
    c = coat(k, A, B, U, [(0, 150), (200, 180), (470, 158), (864, 128)], 200, seed=57, spots=30, share=.5)
    flat(k, c, [(588, 60), (622, 60), (622, 190), (588, 190)], (216, 216, 208))
    savoy(k, c, 806, 62, 28)
    k.disc(802, 148, 15, RUBBER)
    guns(k, ((346, 44), (318, 40)), ((354, 44), (382, 41)))
    f = curve([(689, 80), (720, 50), (758, 16), (795, 7), (832, 7), (848, 14), (852, 34), (852, 118)])
    k.poly(f + [(848, 134), (700, 140)], c, 1.2, .85)
    k.seam([(776, 12), (776, 140)])
    for y in (30, 50, 72, 112):
        k.seam([(777, y), (851, y)])
    top = curve([(98, 90), (140, 86), (174, 84)]) + curve([(205, 50), (248, 36), (304, 35), (360, 43), (429, 56), (571, 71), (696, 83), (780, 94), (851, 106)])
    low = curve([(851, 130), (795, 145), (621, 161), (470, 176), (340, 190), (240, 194), (150, 184), (98, 168)])
    skin(k, top, low, c)
    ribs(k, (180, 320, 428, 590, 776), top, low)
    k.seam([(320, 78), (680, 92)])
    k.seam([(320, 108), (776, 116)])
    glass(k, [(174, 86), (190, 66), (205, 52), (232, 54), (232, 84), (200, 90)], A, [[(192, 65), (200, 90)], [(212, 53), (214, 87)]])
    windows(k, [(256, 58, 278, 80), (282, 54, 306, 76), (518, 104, 548, 128), (510, 142, 542, 156), (550, 140, 582, 154)])
    k.seam([(466, 100), (476, 88), (496, 88), (507, 100), (507, 156), (496, 168), (476, 168), (466, 156), (466, 100)])
    radial(k, 33, 104, 88, 168, c)
    k.tube((60, 164), (88, 164), 5, col=PIPE)
    propeller(k, 26, 127, 86)
    spinner(k, 4, 34, 127, 17, STEEL)
    nac = curve([(184, 114), (240, 122), (320, 150), (390, 182), (330, 200), (250, 206), (184, 204)])
    k.dark([(x + 2, y + 6) for x, y in nac], .35, 5)
    k.body(nac, c, lo=.55)
    radial(k, 120, 188, 112, 204, c)
    k.tube((146, 200), (176, 201), 5, col=PIPE)
    propeller(k, 114, 158, 86)
    spinner(k, 95, 121, 158, 15, STEEL)
    wing(k, curve([(193, 150), (206, 134), (240, 124), (290, 128), (350, 150), (401, 178)]), [(401, 182), (340, 188), (250, 186), (204, 168)], A, U, 9, [[(246, 131), (230, 180)], [(316, 142), (344, 187)]])
    k.tube((722, 98), (724, 142), 3, col=U)
    tailplane(k, 686, 846, 94, 13, A, U)
    return k


@unit((273,), 17.93, 4, 960)
def sm84():
    """SM.84 (sm84-1)."""
    k = canvas(-4, -6, 972, 264, 273)
    A, B, U = SAND, IGREEN, IGREY
    c = coat(k, A, B, U, [(0, 160), (300, 180), (600, 164), (972, 108)], 220, seed=59, spots=32, share=.5)
    flat(k, c, [(700, 40), (738, 40), (738, 190), (700, 190)], (216, 216, 208))
    f = curve([(799, 68), (807, 32), (837, 10), (878, 4), (890, 20), (892, 60), (891, 95), (879, 121), (837, 126), (808, 106)], closed=True)
    savoy(k, c, 866, 48, 25)
    fin(k, f, c, far=(-12, -8))
    tailwheel(k, 847, 158, 12, (836, 138))
    turret(k, 304, 60, 24, 12, A)
    guns(k, ((326, 52), (362, 51)))
    k.poly(curve([(560, 182), (578, 198), (613, 202), (660, 184), (715, 158)]) + [(700, 150), (560, 170)], c, 1.05, .7)
    top = curve([(86, 97), (140, 91), (198, 86)]) + curve([(211, 68), (255, 59), (370, 56), (511, 59), (715, 68), (798, 80), (894, 84), (958, 96)])
    low = curve([(958, 100), (894, 122), (817, 142), (690, 164), (511, 186), (319, 195), (190, 192), (86, 184)])
    skin(k, top, low, c)
    ribs(k, (206, 420, 584, 800), top, low)
    k.seam([(206, 104), (800, 106)])
    k.seam([(420, 146), (800, 132)])
    glass(k, [(198, 86), (211, 69), (240, 62), (248, 80), (244, 92), (208, 94)], A, [[(211, 69), (214, 93)], [(230, 64), (230, 92)]])
    windows(k, [(x, 84, x + 30, 97) for x in (300, 370, 428, 486)])
    k.seam([(540, 106), (550, 98), (564, 98), (573, 106), (573, 172), (540, 172), (540, 106)])
    glass(k, [(588, 92), (648, 92), (648, 128), (588, 128)], A, [[(608, 92), (608, 128)], [(628, 92), (628, 128)]])
    guns(k, ((620, 112), (600, 114)))
    radial(k, 20, 92, 98, 184, c)
    k.tube((88, 176), (120, 178), 5, col=PIPE)
    propeller(k, 13, 140, 86)
    spinner(k, 4, 21, 140, 8, STEEL, 4)
    nac = curve([(208, 138), (260, 142), (330, 160), (400, 184), (330, 204), (260, 210), (208, 208)])
    k.dark([(x + 2, y + 6) for x, y in nac], .35, 5)
    k.body(nac, c, lo=.55)
    radial(k, 138, 212, 134, 210, c)
    propeller(k, 131, 172, 86)
    spinner(k, 122, 139, 172, 8, STEEL, 4)
    k.tube((206, 206), (236, 208), 5, col=PIPE)
    wing(k, curve([(220, 160), (243, 139), (294, 131), (370, 144), (428, 174)]), [(428, 178), (380, 192), (300, 194), (236, 182)], A, U, 9, [[(290, 138), (274, 190)], [(352, 148), (380, 192)]])
    k.dark([(x - 6, y + 4) for x, y in f], .4, 4)
    fin(k, f, c, [(850, 7), (850, 125)], [[(851, y), (891, y)] for y in (24, 74, 98)])
    tailplane(k, 764, 908, 89, 12, A, U)
    return k


@unit((276,), 22.3, 14, 893)
def p108():
    """Piaggio P.108 B (p108-1)."""
    k = canvas(4, 18, 906, 318, 276)
    A, U = (84, 94, 62), IGREY
    c = coat(k, A, A, U, [(0, 236), (300, 240), (600, 222), (906, 170)], 220, seed=61)
    flat(k, c, [(640, 150), (672, 150), (672, 250), (640, 250)], (216, 216, 208))
    savoy(k, c, 858, 110, 22)
    tailwheel(k, 826, 216, 11, (812, 196))
    f = curve([(715, 174), (749, 146), (797, 70), (820, 36), (838, 29), (863, 40), (879, 77), (886, 118), (890, 168)])
    k.poly(f + [(880, 182), (720, 200)], c, 1.2, .85)
    k.seam([(834, 30), (834, 176)])
    for y in (54, 76, 98, 122, 146):
        k.seam([(764 if y > 120 else 790, y), (834, y)])
    turret(k, 426, 168, 14, 11, A)
    turret(k, 455, 168, 14, 11, A)
    guns(k, ((60, 196), (36, 195)), ((60, 200), (36, 199)))
    top = curve([(82, 183), (121, 183)]) + curve([(140, 166), (179, 165), (412, 166), (604, 172), (721, 174), (820, 172), (892, 167)])
    low = curve([(892, 171), (879, 180), (797, 200), (604, 238), (481, 254), (316, 262), (160, 263), (69, 262), (56, 258)])
    skin(k, top, low, c)
    ribs(k, (100, 190, 420, 560, 720), top, low)
    k.seam([(190, 186), (720, 186)])
    k.seam([(420, 224), (720, 206)])
    glass(k, curve([(82, 214), (50, 214), (27, 220), (14, 238), (27, 254), (56, 261)]) + [(82, 260)], A, [[(34, 217), (34, 257)], [(54, 214), (54, 260)], [(68, 214), (68, 260)], [(14, 238), (82, 238)]])
    k.poly(curve([(34, 216), (54, 206), (84, 206)]) + [(84, 216)], c, 1.2, .9, ink=.8)
    glass(k, curve([(52, 206), (56, 192), (72, 185), (86, 188)]) + [(86, 208)], A, [[(66, 187), (66, 206)]])
    glass(k, [(118, 194), (134, 168), (176, 167), (176, 196)], A, [[(134, 168), (134, 195)], [(148, 167), (148, 196)], [(162, 167), (162, 196)], [(126, 182), (176, 182)]])
    windows(k, [(482, 196, 508, 216), (592, 194, 612, 212)])
    k.seam([(520, 194), (530, 184), (542, 194), (542, 230), (520, 230), (520, 194)])
    propeller(k, 118, 214, 58)
    k.poly([(170, 188), (250, 190), (300, 210), (280, 244), (170, 242)], c, 1, .7)
    radial(k, 125, 178, 186, 244, c)
    spinner(k, 108, 126, 214, 7, STEEL, 3)
    propeller(k, 166, 222, 58)
    nac = curve([(238, 194), (290, 196), (340, 214), (400, 238), (330, 252), (280, 256), (238, 252)])
    k.dark([(x + 2, y + 6) for x, y in nac], .35, 5)
    k.body(nac, c, lo=.55)
    radial(k, 173, 243, 192, 253, c)
    spinner(k, 156, 174, 222, 7, STEEL, 3)
    k.tube((244, 246), (272, 248), 4, col=PIPE)
    wing(k, curve([(264, 218), (282, 196), (330, 186), (366, 197), (390, 220), (418, 246)]), [(418, 250), (343, 251), (290, 242), (270, 230)], A, U, 9, [[(306, 196), (300, 244)], [(362, 200), (384, 250)]])
    tailplane(k, 752, 890, 163, 11, A, U)
    return k


@unit((18, 19, 20, 21), 9.55, 4, 1006)
def spitfire_late():
    """Spitfire IX with pointed rudder (spit9-1)."""
    k = canvas(-6, -4, 1018, 340, 18)
    c = coat(k, DG, OG, MSG, [(0, 212), (200, 226), (480, 232), (780, 206), (1018, 192)], 280, seed=63)
    flat(k, c, [(792, 110), (816, 110), (816, 240), (792, 240)], SKY)
    roundel(k, c, 690, 176, 36)
    flash(k, c, 872, 92, 46, 40)
    tailwheel(k, 925, 230, 13, (908, 208))
    f = curve([(838, 130), (874, 87), (903, 36), (925, 19), (947, 22), (975, 51), (997, 94), (1006, 137), (1001, 173), (975, 198), (925, 210)])
    k.poly(f + [(840, 212)], c, 1.2, .85)
    k.seam([(903, 38), (932, 44), (929, 209)])
    for y in (66, 92, 118, 150, 176):
        k.seam([(932, y), (1003, y)])
    top = curve([(69, 135), (110, 130), (173, 127), (270, 126), (368, 126)]) + curve([(535, 106), (650, 115), (740, 124), (809, 131), (930, 146)])
    low = curve([(930, 209), (867, 215), (694, 240), (560, 253), (477, 258), (275, 253), (159, 233), (100, 212), (69, 196)])
    skin(k, top, low, c)
    ribs(k, (276, 370, 534, 640, 822), top, low)
    k.seam([(69, 154), (276, 156)])
    k.seam([(100, 200), (276, 224)])
    k.seam([(370, 170), (534, 176), (822, 172)])
    k.poly([(164, 232), (290, 250)] + curve([(290, 256), (240, 263), (184, 262), (164, 254)]), MSG, 1.05, .7)
    k.poly([(163, 235), (169, 235), (170, 256), (164, 252)], INK, rim=0, ink=.5)
    k.poly([(320, 250), (440, 252), (436, 276), (420, 284), (336, 284), (322, 276)], MSG, 1, .7)
    k.poly([(319, 252), (326, 252), (328, 280), (321, 275)], INK, rim=0, ink=.5)
    stubs(k, 108, 212, 164, 164, 6, 6)
    mast(k, 543, 108, 36, DG, r=2)
    glass(k, [(368, 126), (412, 98)] + curve([(412, 98), (445, 92), (480, 94), (535, 106)]) + [(535, 140), (420, 138)], DG, [[(412, 98), (420, 138)], [(494, 96), (494, 139)]])
    propeller(k, 58, 167, 164)
    spinner(k, 4, 70, 166, 31, SKY)
    guns(k, ((246, 218), (150, 217)), r=3)
    wing(k, curve([(220, 232), (246, 203), (289, 191), (361, 194), (434, 218), (520, 252)]), [(520, 255), (420, 262), (310, 260), (236, 248)], DG, MSG, 12, [[(280, 198), (268, 255)], [(380, 204), (420, 260)]])
    tailplane(k, 822, 962, 152, 12, DG, MSG)
    return k


def seafire(mark):
    """Seafire (sea1-1): Spitfire V airframe with the hook under the rear fuselage. IB with the B wing, IIC and III
    with the C wing, III with six exhaust stubs a side."""
    k = canvas(-4, -14, 1006, 326, 128 + mark)
    c = coat(k, SEA, SLATE, SKY, [(0, 196), (200, 210), (480, 214), (780, 184), (1006, 168)], 270, seed=80 + mark)
    roundel(k, c, 690, 156, 34)
    flash(k, c, 880, 64, 44, 38)
    tailwheel(k, 929, 211, 14, (906, 188))
    f = curve([(840, 106), (860, 92), (878, 63), (906, 24), (922, 12), (941, 8), (973, 22), (992, 70), (996, 114), (985, 158), (960, 179), (913, 189)])
    k.poly(f + [(840, 194)], c, 1.2, .85)
    k.seam([(906, 26), (938, 26), (938, 186)])
    for y in (44, 62, 84, 108, 136, 160):
        k.seam([(948, y), (992, y)])
    top = curve([(68, 120), (120, 117), (265, 114), (363, 114)]) + curve([(467, 89), (508, 90), (632, 98), (740, 106), (802, 110), (936, 118)])
    low = curve([(936, 187), (869, 193), (695, 218), (556, 235), (471, 243), (316, 248), (215, 243), (126, 221), (82, 201), (67, 188)])
    skin(k, top, low, c)
    ribs(k, (262, 364, 516, 632, 824), top, low)
    k.seam([(70, 139), (262, 141)])
    k.seam([(70, 180), (170, 216)])
    k.seam([(262, 160), (364, 162), (824, 168)])
    k.seam([(549, 106), (593, 106), (593, 151), (549, 151), (549, 106)])
    # arrester hook lying in its fairing, catapult spool
    k.tube((612, 228), (752, 209), 3.6, 2.8, col=STEEL, ink=.8)
    k.poly([(742, 206), (764, 203), (770, 209), (760, 216), (744, 214)], STEEL, 1.1, .7, ink=.8)
    if mark > 1:
        k.disc(446, 226, 5, STEEL, ink=.7)
    # oil cooler and radiator, both seen from the left
    k.poly([(208, 238), (303, 246)] + curve([(303, 250), (262, 257), (222, 258), (208, 254)]), SKY, 1.05, .7)
    k.poly([(207, 242), (213, 242), (214, 257), (208, 254)], INK, rim=0, ink=.5)
    k.poly([(306, 246), (426, 243), (418, 264), (404, 270), (324, 274), (309, 266)], SKY, 1, .7)
    k.poly([(305, 247), (312, 247), (315, 271), (308, 265)], INK, rim=0, ink=.5)
    stubs(k, 98, 208, 147, 147, 6 if mark == 3 else 3, 5.6)
    mast(k, 532, 92, 19, SEA, (941, 9), 2.4)
    glass(k, [(363, 114), (402, 86)] + curve([(402, 86), (436, 81), (467, 88)]) + [(508, 91), (508, 116), (467, 124), (412, 124)], SEA,
          [[(402, 86), (412, 124)], [(467, 88), (467, 124)], [(410, 96), (467, 96)]])
    propeller(k, 57, 155, 163)
    spinner(k, 5, 67, 155, 33, SKY)
    k.seam([(37, 131), (37, 179)])
    if mark == 1:
        guns(k, ((123, 221), (204, 221)), r=3)
    else:
        guns(k, ((126, 221), (204, 221)), r=3.4)
        k.tube((186, 229), (206, 229), 4.4, col=SKY, ink=.8)
    k.poly([(420, 192), (520, 198), (635, 215), (560, 230), (471, 243)], c, 1.05, .8, ink=.5)
    wing(k, curve([(196, 222), (208, 202), (253, 184), (310, 179), (373, 186), (436, 208), (471, 241)]), [(471, 245), (380, 250), (300, 250), (240, 246), (204, 238)], SEA, SKY, 12,
         [[(262, 190), (252, 247)], [(350, 190), (396, 249)]] + ([[(330, 183), (336, 250)]] if mark == 3 else []))
    tailplane(k, 836, 972, 128, 12, SEA, SKY)
    return k


@unit((129,), 9.21, 5, 997)
def seafire1b():
    return seafire(1)


@unit((130,), 9.21, 5, 997)
def seafire2c():
    return seafire(2)


@unit((131,), 9.21, 5, 997)
def seafire3():
    return seafire(3)


@unit((22, 23), 12.57, 5, 853)
def meteor():
    """Meteor F.III (meteor-1)."""
    k = canvas(-4, -4, 864, 250, 22)
    c = coat(k, DG, OG, MSG, [(0, 196), (200, 204), (480, 190), (700, 168), (864, 150)], 240, seed=65)
    flat(k, c, [(652, 90), (676, 90), (676, 210), (652, 210)], SKY)
    roundel(k, c, 580, 152, 25)
    flash(k, c, 738, 92, 30, 28)
    f = curve([(690, 120), (718, 68), (753, 23), (787, 6), (815, 11), (838, 40), (849, 80), (847, 120), (838, 146), (798, 171), (741, 190), (708, 183), (692, 168)])
    k.poly(f, c, 1.2, .85)
    k.seam([(776, 9), (776, 178)])
    for y in (28, 50, 98, 122, 146):
        k.seam([(777, y), (848, y)])
    top = curve([(5, 182), (16, 170), (34, 160), (80, 141), (108, 133)]) + curve([(251, 118), (400, 118), (560, 118), (684, 120), (720, 124)])
    low = curve([(720, 168), (640, 180), (479, 202), (380, 214), (285, 220), (180, 223), (86, 220), (40, 210), (14, 196), (5, 184)])
    skin(k, top, low, c)
    ribs(k, (78, 148, 384, 494, 590, 694), top, low)
    k.seam([(148, 140), (690, 142)])
    for y in (172, 194):
        k.poly(oval(76, y, 22, 5), INK, .9, .6, rim=.5, ink=.6)
    mast(k, 393, 118, 68, DG, r=2)
    glass(k, [(108, 134), (143, 104)] + curve([(143, 104), (165, 99), (190, 101), (220, 108), (251, 118)]) + [(190, 132), (146, 137)], DG, [[(143, 104), (147, 136)], [(188, 101), (190, 132)]])
    nac = curve([(220, 172), (245, 155), (308, 147), (388, 156), (456, 176), (502, 188)]) + curve([(502, 206), (456, 221), (376, 236), (285, 238), (238, 230), (220, 216)])
    k.dark([(x + 2, y + 6) for x, y in nac], .4, 6)
    k.body(nac, c, lo=.55)
    k.poly(curve([(222, 172), (217, 184), (217, 204), (222, 216)]) + curve([(228, 218), (232, 194), (228, 168)]), INK, rim=0, ink=.6)
    k.tube((494, 197), (506, 197), 9.5, col=PIPE)
    k.seam([(262, 152), (262, 235)])
    k.seam([(440, 172), (440, 225)])
    wing(k, curve([(240, 200), (274, 174), (325, 163), (388, 171), (430, 184), (479, 197)]), [(479, 200), (400, 206), (320, 208), (256, 206)], DG, MSG, 8, [[(312, 170), (302, 207)], [(380, 176), (402, 206)]])
    tailplane(k, 714, 854, 74, 11, DG, MSG)
    return k


@unit((183,), 11.46, 5, 944)
def firefly():
    """Firefly F.I (firefly-1)."""
    k = canvas(-4, -4, 956, 366, 183)
    c = coat(k, SEA, SLATE, SKY, [(0, 222), (300, 232), (600, 216), (956, 176)], 260, seed=67)
    roundel(k, c, 650, 180, 32)
    flash(k, c, 812, 76, 40, 36)
    tailwheel(k, 850, 216, 11, (836, 200))
    f = curve([(760, 139), (795, 107), (827, 44), (852, 13), (878, 3), (903, 13), (928, 69), (944, 145), (941, 170), (909, 186), (868, 196)])
    k.poly(f + [(770, 200)], c, 1.2, .85)
    k.seam([(860, 9), (868, 196)])
    for y in (30, 54, 80, 106, 134, 160):
        k.seam([(866, y), (942, y)])
    top = curve([(61, 160), (126, 149), (259, 143)]) + curve([(347, 120), (448, 119), (606, 121), (707, 133), (766, 139), (866, 148)])
    low = curve([(866, 197), (758, 226), (568, 252), (467, 264), (366, 274), (227, 281), (114, 284), (80, 280), (72, 262), (68, 236), (61, 230)])
    skin(k, top, low, c)
    ribs(k, (228, 352, 446, 600, 736), top, low)
    k.seam([(61, 170), (736, 168)])
    k.seam([(74, 238), (228, 240)])
    k.poly([(67, 238), (76, 238), (82, 278), (73, 266)], INK, rim=0, ink=.5)
    stubs(k, 98, 198, 188, 188, 6, 6)
    glass(k, [(259, 144), (284, 118)] + curve([(284, 118), (306, 112), (328, 112), (347, 120)]) + [(347, 167), (290, 163)], SEA, [[(284, 118), (290, 163)], [(340, 116), (340, 166)]])
    glass(k, [(448, 120), (581, 121), (581, 167), (448, 167)], SEA, [[(x, 120), (x, 167)] for x in (468, 498, 528, 556)] + [[(448, 134), (581, 134)]])
    propeller(k, 52, 195, 156)
    spinner(k, 5, 62, 195, 36, SKY)
    guns(k, ((262, 230), (190, 230)), r=3)
    wing(k, curve([(240, 248), (259, 216), (309, 198), (379, 206), (450, 226), (540, 246)]), [(540, 250), (442, 266), (350, 274), (262, 268)], SEA, SKY, 12, [[(306, 206), (296, 270)], [(396, 216), (440, 266)]])
    tailplane(k, 704, 848, 146, 12, SEA, SKY)
    return k


@unit((199, 200), 12.12, 24, 592)
def barracuda():
    """Barracuda II (barracuda-2)."""
    k = canvas(18, -2, 600, 204, 199)
    c = coat(k, SEA, SLATE, SKY, [(0, 134), (200, 138), (400, 130), (600, 106)], 160, seed=69)
    roundel(k, c, 420, 116, 19)
    flash(k, c, 524, 56, 24, 22)
    tailwheel(k, 535, 147, 7, (530, 132))
    f = curve([(480, 94), (497, 75), (505, 45), (512, 25), (525, 12), (545, 5), (565, 10), (580, 30), (586, 60), (590, 100), (592, 114), (586, 120)])
    k.poly(f + [(520, 128), (486, 128)], c, 1.2, .85)
    k.seam([(550, 6), (556, 122)])
    for y in (22, 48, 62, 76, 90):
        k.seam([(554, y), (590, y)])
    top = curve([(52, 96), (100, 88), (155, 83)]) + curve([(355, 86), (440, 91), (485, 94), (556, 104)])
    low = curve([(556, 126), (520, 132), (430, 143), (345, 149), (250, 153), (145, 156), (120, 160), (95, 162), (70, 158), (60, 148), (58, 130), (52, 129)])
    skin(k, top, low, c)
    ribs(k, (145, 214, 272, 346, 396, 452), top, low)
    k.seam([(66, 105), (145, 105), (480, 107)])
    k.seam([(108, 106), (143, 154)])
    k.poly([(57, 134), (62, 134), (66, 154), (60, 148)], INK, rim=0, ink=.5)
    stubs(k, 68, 110, 108, 108, 6, 2.6)
    windows(k, [(228, 116, 261, 139), (303, 120, 331, 136)])
    glass(k, curve([(155, 83), (165, 73), (180, 67), (205, 65), (270, 69), (315, 76), (355, 86)]) + [(330, 90), (165, 90)], SEA,
          [[(x, a), (x, 90)] for x, a in ((180, 67), (196, 65), (216, 66), (234, 67), (252, 68), (270, 69), (288, 72), (306, 75), (326, 79))] + [[(166, 78), (326, 82)]])
    mast(k, 313, 76, 40, SEA, (506, 38))
    propeller(k, 50, 112, 84)
    spinner(k, 24, 53, 112, 17, SKY)
    wing(k, curve([(177, 98), (186, 87), (205, 80), (235, 77), (265, 83), (300, 97), (332, 115)]), [(330, 119), (290, 108), (232, 111), (194, 107)], SEA, SKY, 7, [[(214, 84), (210, 109)], [(262, 88), (280, 108)]])
    k.tube((515, 40), (517, 104), 2.2, col=SKY)
    tailplane(k, 501, 577, 38, 8, SEA, SKY)
    return k


@unit((211,), 18.25, 5, 897)
def albemarle():
    """Albemarle (albemarle-1)."""
    k = canvas(-4, -8, 908, 186, 211)
    c = coat(k, DE, DG, NIGHT, [(0, 124), (150, 126), (450, 118), (700, 112), (908, 100)], 170, seed=71)
    roundel(k, c, 590, 112, 22)
    f = curve([(797, 77), (805, 34), (824, 10), (848, 4), (868, 14), (880, 48), (880, 87), (873, 111), (858, 125), (829, 125), (805, 106)], closed=True)
    fin(k, f, c, far=(-10, -7))
    guns(k, ((428, 46), (450, 43)), ((428, 50), (450, 47)))
    turret(k, 412, 58, 20, 18, DG)
    top = curve([(5, 110), (22, 96), (39, 85), (77, 72), (149, 64), (241, 46), (318, 41), (395, 43), (444, 62), (608, 69), (771, 77), (840, 80), (896, 88)])
    low = curve([(896, 93), (850, 122), (800, 133), (675, 154), (530, 165), (340, 164), (145, 162), (58, 156), (34, 140), (14, 120)])
    skin(k, top, low, c)
    ribs(k, (146, 444, 608, 790), top, low)
    k.seam([(146, 146), (528, 150)])
    k.seam([(444, 88), (790, 94)])
    glass(k, curve([(5, 111), (22, 97), (39, 86), (77, 73), (138, 66)]) + [(138, 110), (40, 114)], DG, [[(x, a), (x, 113)] for x, a in ((30, 92), (48, 82), (66, 77), (84, 72), (102, 70), (120, 68))] + [[(24, 98), (138, 90)]])
    glass(k, [(6, 112), (38, 115), (44, 146), (30, 134)], NIGHT)
    windows(k, [(482, 84, 498, 92), (528, 84, 544, 92)])
    glass(k, [(718, 101), (789, 101), (789, 125), (718, 126)], DG, [[(x, 101), (x, 126)] for x in (736, 754, 772)])
    nac = curve([(236, 54), (290, 60), (360, 84), (430, 122), (370, 134), (300, 138), (236, 130)])
    k.dark([(x + 2, y + 6) for x, y in nac], .35, 5)
    k.body(nac, c, lo=.55)
    k.poly(curve([(178, 56), (184, 40), (204, 34), (238, 40)]) + [(240, 58)], c, 1.2, .9)
    radial(k, 149, 241, 52, 130, c)
    airscrew(k, 142, 90, 84)
    spinner(k, 126, 150, 90, 8, STEEL, 3)
    k.tube((214, 128), (240, 134), 5, col=PIPE)
    wing(k, curve([(243, 96), (265, 75), (318, 58), (371, 67), (420, 94), (463, 121)]), [(463, 124), (386, 112), (320, 112), (262, 106)], DG, NIGHT, 9, [[(306, 68), (296, 110)], [(372, 74), (400, 113)]])
    k.dark([(x - 6, y + 4) for x, y in f], .4, 4)
    fin(k, f, c, [(846, 5), (846, 125)], [[(847, y), (880, y)] for y in (28, 50, 98)])
    tailplane(k, 780, 884, 80, 10, DG, NIGHT)
    return k


@unit((143, 144), 14.48, 6, 923)
def boston():
    """Boston III (a20c-1), RAF."""
    k = canvas(-4, -4, 934, 372, 143)
    c = coat(k, DE, DG, SKY, [(0, 282), (300, 292), (600, 282), (800, 250), (934, 220)], 260, seed=73)
    roundel(k, c, 652, 240, 32)
    flash(k, c, 764, 72, 40, 40)
    guns(k, ((546, 206), (598, 182)), ((552, 210), (604, 186)))
    k.tube((562, 214), (562, 196), 3, col=GUN, ink=.7)
    f = curve([(715, 196), (744, 141), (766, 38), (781, 16), (803, 10), (839, 15), (864, 38), (884, 97), (906, 178), (923, 217)])
    k.poly(f + [(880, 254), (720, 250)], c, 1.2, .85)
    k.seam([(806, 11), (806, 200)])
    for y in (38, 62, 88, 114, 142, 168):
        k.seam([(807, y), (900, y)])
    top = curve([(104, 217), (137, 212)]) + curve([(169, 186), (233, 183), (360, 181), (486, 181)]) + curve([(545, 200), (648, 200), (722, 197), (820, 204), (922, 216)])
    low = curve([(922, 220), (869, 258), (795, 275), (707, 293), (560, 309), (295, 317), (88, 312), (50, 303)])
    skin(k, top, low, c)
    ribs(k, (110, 240, 480, 620, 720, 820), top, low)
    k.seam([(240, 212), (720, 218)])
    k.seam([(480, 262), (720, 258)])
    glass(k, curve([(112, 215), (52, 230), (22, 250), (6, 274), (26, 290), (56, 304)]) + [(112, 264)], DG, [[(52, 230), (52, 300)], [(80, 222), (80, 284)], [(14, 262), (112, 238)], [(8, 275), (100, 270)], [(26, 248), (28, 290)]])
    glass(k, [(137, 220), (169, 187), (233, 184), (236, 222), (147, 222)], DG, [[(169, 187), (171, 222)], [(202, 185), (202, 222)]])
    glass(k, [(486, 182), (522, 184), (546, 202), (540, 210), (486, 208)], DG, [[(504, 183), (504, 209)], [(524, 185), (524, 209)]])
    nac = curve([(300, 212), (380, 214), (480, 232), (571, 262), (480, 288), (390, 302), (300, 302)])
    k.dark([(x + 2, y + 7) for x, y in nac], .4, 6)
    k.body(nac, c, lo=.55)
    radial(k, 231, 306, 208, 304, c)
    k.seam([(420, 220), (420, 298)])
    k.tube((306, 292), (340, 296), 6, col=PIPE)
    propeller(k, 220, 256, 106)
    spinner(k, 200, 232, 256, 12, STEEL, 4)
    wing(k, curve([(286, 226), (300, 206), (330, 192), (378, 188), (430, 202), (504, 228)]), [(504, 232), (420, 238), (340, 240), (296, 234)], DG, SKY, 10, [[(344, 196), (332, 239)], [(424, 206), (446, 236)]])
    tailplane(k, 738, 884, 188, 13, DG, SKY)
    return k


@unit((54, 55), 11.62, 3, 931)
def p59():
    """P-59 Airacomet (p59-1)."""
    k = canvas(-4, 8, 942, 284, 54)
    c = coat(k, OD, mix(OD, INK, .06), NG, [(0, 214), (300, 230), (600, 208), (942, 176)], 300, seed=75)
    star(k, c, 690, 168, 20)
    guns(k, ((30, 184), (3, 184)), ((30, 190), (3, 190)), ((30, 196), (3, 196)))
    f = curve([(740, 128), (797, 83), (827, 26), (849, 16), (880, 15), (909, 18), (924, 39), (931, 128), (927, 185)])
    k.poly(f + [(880, 192), (750, 190)], c, 1.2, .85)
    k.seam([(872, 16), (866, 190)])
    for y in (40, 62, 84, 108, 156):
        k.seam([(871, y), (929, y)])
    top = curve([(12, 190), (36, 174), (89, 158), (160, 150), (224, 147)]) + curve([(350, 125), (402, 127), (520, 129), (656, 131), (745, 128), (868, 138)])
    low = curve([(868, 192), (715, 218), (566, 238), (430, 254), (298, 265), (224, 262), (89, 232), (22, 207), (12, 194)])
    skin(k, top, low, c)
    ribs(k, (52, 124, 214, 490, 576, 760), top, low)
    k.seam([(52, 196), (214, 200)])
    k.seam([(400, 144), (760, 150)])
    mast(k, 532, 130, 90, OD, r=2)
    glass(k, [(224, 148), (268, 120), (343, 119), (350, 126), (394, 130), (390, 148), (343, 153), (250, 155)], OD, [[(268, 120), (270, 154)], [(306, 119), (306, 154)], [(343, 119), (343, 153)], [(268, 131), (343, 130)]])
    nac = curve([(236, 184), (258, 170), (298, 164), (400, 160), (492, 173), (560, 192), (618, 212)]) + curve([(618, 216), (566, 240), (470, 255), (373, 264), (290, 264), (246, 255), (236, 238)])
    k.dark([(x + 2, y + 6) for x, y in nac], .4, 6)
    k.body(nac, c, lo=.55)
    k.poly(curve([(238, 184), (232, 200), (232, 224), (240, 246)]) + curve([(248, 250), (252, 214), (246, 178)]), INK, rim=0, ink=.6)
    k.poly([(562, 212), (578, 208), (576, 232), (562, 238)], PIPE, 1.1, .7)
    k.seam([(330, 163), (330, 263)])
    wing(k, curve([(296, 206), (318, 178), (387, 160), (440, 164), (500, 184), (580, 212)]), [(580, 216), (480, 222), (380, 222), (310, 216)], OD, NG, 10, [[(370, 169), (356, 221)], [(460, 176), (486, 220)]])
    tailplane(k, 728, 896, 131, 12, OD, NG)
    return k


# ---------------------------------------------------------------- end of the types

def preview(cols=5, w=560, h=250):
    things = list(draw())
    sheet = Image.new("RGBA", (cols * w, (len(things) + cols - 1) // cols * h))
    for i, (_, im, _) in enumerate(things):
        im = im.copy()
        im.thumbnail((w - 30, h - 20), Image.Resampling.LANCZOS)
        sheet.alpha_composite(im, (i % cols * w + (w - im.width) // 2, i // cols * h + (h - im.height) // 2))
    sheet.save(PREVIEW)


if __name__ == "__main__":
    preview()

