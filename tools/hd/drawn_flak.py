"""Self-propelled anti-aircraft guns, weapon carriers and two odd ones drawn in code: side view from the left,
guns left, light from the upper left.

draw() yields ((unit numbers), RGBA picture cropped to its box, length in metres of the whole picture, gun
included). Tracked vehicles are built on the Rig of drawn_tanks.py in centimetres from points (x, height, z):
x from the front of the vehicle to the right, z away from the viewer; wheeled ones on the Car of drawn_cars.py.
Proportions come from side views and photographs (panzernet.net, tanks-encyclopedia.com, Wikimedia Commons),
which are not part of the output; where only a description exists the function says so.
Run this file to write art/hd/units/drawn-flak-preview.png.
"""
from math import cos, pi, radians, sin
from pathlib import Path

import numpy as np
from PIL import Image

from drawn import patches
from drawn_cars import BRONZE, Car, aim, curve, dim, lamp, lit
from drawn_cars import GREEN as RUSSIAN
from drawn_tanks import DARK, GREEN, INK, STEEL, Rig, at, belt, eye, far_side, roller, sprocket, tread, wheel
from vehicles import LAY

PREVIEW = Path(__file__).resolve().parents[2] / "art" / "hd" / "units" / "drawn-flak-preview.png"

YELLOW, LEAF, BROWN = (164, 140, 92), (90, 96, 64), (112, 78, 58)
OLIVE, WOOD, BLACK = (88, 90, 62), (124, 98, 66), (30, 32, 28)
WHEEL, INNER = (146, 124, 80), (74, 64, 44)       # running gear in plain dark yellow, hull side behind it


def lin(a, b, n):
    return [a + (b - a) * i / (n - 1) for i in range(n)]


def camouflage(k, seed, size=120):
    """Green and red-brown patches on dark yellow as the paint of the whole vehicle."""
    a = np.asarray(patches(k, seed, .30, size, YELLOW, LEAF)).astype(float)
    b = np.asarray(patches(k, seed + 50, .24, size, YELLOW, BROWN)).astype(float)
    coat = np.where(b[..., :1] - b[..., 1:2] > 32, b, a)

    def paint(x, y):
        i = np.clip(((y - k.y0) * k.k).astype(int), 0, k.h - 1)
        j = np.clip(((x - k.x0) * k.k).astype(int), 0, k.w - 1)
        return coat[i, j]
    k.paint = paint


def raised(x, h, angle):
    """Points on an elevated gun: p(d, off, z) is d forward (left) of the trunnion and off above the bore."""
    c, s = cos(radians(angle + LAY["deg"])), sin(radians(angle + LAY["deg"]))
    return lambda d, off=0, z=0: (x - d * c + off * s, h + d * s + off * c, z)


def slab(k, p, a, b, hi, lo, z, col=None, **kw):
    """Side of a box that lies along an elevated gun."""
    k.poly([at(*p(a, hi, z)), at(*p(b, hi, z)), at(*p(b, lo, z)), at(*p(a, lo, z))], col or k.paint, 1.2, .78, **kw)


def ngon(cx, cz, rx, rz, n, turn=.5):
    return [(cx + rx * cos(2 * pi * (i + turn) / n), cz + rz * sin(2 * pi * (i + turn) / n)) for i in range(n)]


def interleaved(k, xs, h, r, z=6, deep=26, **kw):
    """Two rows of road wheels that overlap: every second one stands further in."""
    for x in xs[1::2]:
        wheel(k, x, h, r, z + deep, 14, **kw)
    k.shade(z + deep, (xs[0], h - r * .9), (xs[-1], h - r * .9), (xs[-1], h + r * .9), (xs[0], h + r * .9), k=.35, blur=4)
    for x in xs[::2]:
        wheel(k, x, h, r, z, 14, **kw)


def visor(k, x, h, z, wide=26):
    k.poly(k.on(z, (x, h), (x, h + 12), (x + wide, h + 12), (x + wide, h)), k.paint, 1.2, .85, ink=.7)
    k.line(k.on(z - 1, (x + 4, h + 6), (x + wide - 4, h + 6)), 2.2, INK)


def headlamp(k, x, h, z):
    k.rod((x, h, z), (x, h + 7, z), 1.6, ink=.6)
    k.cast([(h + 6, x - 7, x + 6, 6), (h + 11, x - 8, x + 7, 7), (h + 16, x - 6, x + 5, 6)], z, ink=.8)


def grille(k, x, wide, h, z0, z1):
    """Slatted opening in an engine deck."""
    k.poly(k.on(z0, (x, h), (x + wide, h)) + k.on(z1, (x + wide, h), (x, h)), DARK, 1.2, 1, ink=.5)
    for u in lin(x + 5, x + wide - 5, 4):
        k.line(k.on(z0 + 8, (u, h)) + k.on(z1 - 8, (u, h)), 2.6, (112, 98, 66))


# ---------------------------------------------------------------- hulls

def panther_gear(k):
    """Running gear of the Panther from a level photograph of the Coelian: eight wheels of 86 in overlapping rows."""
    path = belt([(46, 87, 40), (566, 66, 34), (501, 51, 47), (107, 51, 47)])
    far_side(k, path, 250, [(40, 70), (26, 112), (60, 124), (610, 124), (590, 80), (520, 56), (90, 54)])
    k.prism([(26, 84), (4, 118), (30, 126), (70, 126), (74, 84)], 54, 270, k=.95)
    k.prism([(70, 56), (60, 124), (600, 124), (590, 84), (540, 56)], 50, 62, INNER, k=.8, rim=.4)
    k.shade(48, (30, 126), (620, 126), (620, 96), (30, 96), k=.8, blur=7)
    sprocket(k, 46, 87, 37, 17, col=WHEEL, holes=8)
    wheel(k, 566, 66, 29, 8, 24, WHEEL, tyre=.08, spokes=7, hub=.3)
    interleaved(k, [107, 160, 216, 270, 326, 382, 438, 501], 51, 42.5, col=WHEEL, tyre=.13, hub=.3, bolts=8)
    tread(k, path, 60, 8, 15)


def panther_hull(k, deck=190):
    k.flank([(4, 122), (112, deck), (612, deck), (652, deck - 6), (622, 116), (560, 120)], 0, .5, 327)
    k.poly(k.on(-1, (0, 116), (6, 124), (560, 124), (624, 119), (618, 112), (556, 114)), k.paint, 1.25, .85, ink=.8)
    k.studs((30, 119), (548, 119), 9, -1, 1.6)
    for x in (506, 548, 590):
        grille(k, x, 30, deck + 1, 70, 250)


def mark4_gear(k):
    """Chassis of the Panzer IV, 592 long: eight small wheels in four pairs, four return rollers."""
    path = belt([(52, 74, 40), (130, 103, 15), (428, 103, 15), (528, 65, 34), (466, 30, 28), (118, 30, 28)])
    far_side(k, path, 230, [(40, 56), (22, 92), (60, 118), (560, 118), (556, 70), (520, 44), (90, 42)])
    k.prism([(26, 66), (18, 90), (62, 114), (128, 122), (128, 66)], 46, 242)
    k.prism([(66, 44), (60, 120), (566, 120), (560, 72), (520, 44)], 46, 58, INNER, k=.8, rim=.4)
    k.shade(46, (30, 122), (580, 122), (580, 98), (30, 98), k=.7, blur=6)
    sprocket(k, 52, 74, 36, 16, col=WHEEL, holes=8)
    wheel(k, 528, 65, 29, 8, 22, WHEEL, tyre=.08, spokes=7, hub=.3)
    xs = lin(118, 466, 8)
    for a, b in zip(xs[::2], xs[1::2]):            # bogie arm between the wheels of a pair
        k.poly(k.on(22, (a, 26), (a + 12, 50), (b - 12, 50), (b, 26)), WHEEL, .8, .55, ink=.7)
    for i, x in enumerate(xs):
        wheel(k, x + (-1.5 if i % 2 else 1.5), 30, 23.5, 8, 18, WHEEL, tyre=.22, hub=.34)
    for x in (130, 228, 330, 428):
        roller(k, x, 102, 12, 6, WHEEL)
    tread(k, path, 40, 7, 12)


def mark4_hull(k):
    k.prism([(4, 108), (16, 119), (576, 119), (592, 108), (580, 113), (22, 113)], 0, 288, ink=.8)
    for z in (44, 242):                             # tracks guards and glacis with its two hatches
        k.line(k.on(z, (14, 119), (128, 119)), 1.5, INK, 200)
    for z in (196, 92):
        k.poly(k.on(z - 26, (58, 120), (102, 120)) + k.on(z + 26, (102, 120), (58, 120)), k.paint, 1.42, 1.3, ink=.6)
    k.prism([(440, 119), (440, 162), (560, 149), (574, 119)], 6, 282)
    k.prism([(126, 119), (131, 170), (444, 168), (444, 119)], 4, 284)
    k.groove(4, (134, 164), (440, 162))
    visor(k, 144, 142, 3)
    k.studs((136, 125), (438, 125), 22, 4)
    for x in lin(458, 540, 8):
        k.line(k.on(5, (x, 128), (x - 3, 150)), 2.2, INK, 200)
    for x in lin(462, 546, 7):
        h = 161 - (x - 440) * .11
        k.line(k.on(60, (x, h)) + k.on(220, (x, h)), 1.8, INK, 180)
    k.rod((330, 126, -1), (430, 125, -1), 2.2, col=WOOD, ink=.7)
    headlamp(k, 60, 122, 30)


def thirty(k, p, z, long=150):
    """3 cm MK 103 with its muzzle brake."""
    k.rod(p(long, 0, z), p(30, 0, z), 2.7, 3.4, STEEL)
    k.rod(p(long + 14, 0, z), p(long - 3, 0, z), 4.6, 4.6, STEEL)
    for d in (3, 9):
        k.ring(*p(long + d, 0, z - 5), 1.5, DARK, ink=0, rim=0)
    k.rod(p(52, 0, z), p(4, 0, z), 5.4, 5.8)


# ---------------------------------------------------------------- German anti-aircraft tanks

def zerstoerer():
    """3 cm quadruple mount in the nine-sided open turret of the Wirbelwind on the Panzer IV. The mount is known from
    descriptions only, the turret from a photograph of the Wirbelwind: short lower, tall upper plates."""
    k = Rig(-8, 602, 384, 542, YELLOW)
    camouflage(k, 542, 78)
    mark4_gear(k)
    mark4_hull(k)
    cx, cz = 286, 144
    low, mid, top = ngon(cx, cz, 104, 92, 9), ngon(cx, cz, 122, 110, 9), ngon(cx, cz, 88, 80, 9)
    k.shade(40, (170, 176), (420, 176), (420, 164), (170, 164), k=.5)
    k.loft(low, 170, mid, 194, lid=False)
    k.plate([(x, 264, z) for x, z in top], DARK, .8)
    for i in sorted(range(9), key=lambda i: -(top[i][1] + top[(i + 1) % 9][1]))[:4]:    # inner side of the far wall
        (a, u), (b, v) = top[i], top[(i + 1) % 9]
        k.plate([(a, 264, u), (b, 264, v), (b * .93 + cx * .07, 250, v - 8), (a * .93 + cx * .07, 250, u - 8)], k=.6, ink=.5)
    p = raised(304, 256, 3)
    k.drum(300, cz, 30, 214, 258)
    for z in (cz + 34, cz - 34):
        for off in (13, -11):
            def q(d, o=0, w=0, off=off):
                return p(d, o + off, w)
            thirty(k, q, z, 168)
            slab(k, q, 10, -58, 8, -8, z - 7)
    k.loft(mid, 194, top, 264, lid=False)
    k.studs((cx - 58, 201), (cx + 58, 201), 9, 38)
    return k.out()


def kugelblitz():
    """Two 3 cm guns in a ball between armoured cheeks; after a photograph of the vehicle, height 2.30 m."""
    k = Rig(-8, 602, 306, 543, YELLOW)
    camouflage(k, 543, 78)
    mark4_gear(k)
    mark4_hull(k)
    x, z = 288, 144
    k.shade(30, (164, 176), (420, 176), (420, 162), (164, 162), k=.5)
    k.cast([(169, x - 116, x + 116, 116), (178, x - 112, x + 112, 112), (194, x - 98, x + 98, 98), (200, x - 92, x + 92, 92)], z, p=2, steps=2)
    k.studs((x - 86, 174), (x + 86, 174), 14, 40)
    p = raised(x, 196, 3)
    for q in (z + 26, z - 26):
        thirty(k, p, q, 146)
    k.cast([(190, x - 80, x + 80, 80), (206, x - 76, x + 76, 76), (219, x - 64, x + 64, 64), (229, x - 42, x + 42, 42), (233, x - 16, x + 16, 16)], z, p=2)
    for q in (z + 26, z - 26):                      # slots of the barrels in the ball
        k.rod(p(84, 0, q), p(54, 0, q), 8.4, 7.4, DARK, ink=.6)
        k.rod(p(92, 0, q), p(66, 0, q), 5.2, 5.6)
    k.poly(k.on(66, (x - 40, 196), (x - 30, 222), (x + 34, 222), (x + 46, 196)), k.paint, 1.22, .82, ink=.9)
    k.ring(x + 2, 207, 65, 8, top=1.3, bot=.8, ink=.8)
    k.ring(x + 2, 207, 64, 3.4, DARK, ink=0, rim=0)
    k.drum(x + 30, z, 17, 229, 235, ink=.8)
    return k.out()


def coelian():
    """Flakpanzer V with two 3.7 cm guns; hull, wheels and turret measured on the level photograph of the model."""
    k = Rig(-22, 670, 362, 544, YELLOW)
    camouflage(k, 544, 84)
    panther_gear(k)
    panther_hull(k)
    headlamp(k, 66, 158, 40)
    k.shade(50, (250, 196), (520, 196), (520, 184), (250, 184), k=.5)
    p = raised(330, 222, 3)
    for z in (188, 122):
        k.rod(p(318, 0, z), p(110, 0, z), 3.0, 4.4, STEEL)
        k.rod(p(326, 0, z), p(306, 0, z), 5.0, 3.6, STEEL)
        k.rod(p(168, 0, z), p(90, 0, z), 6.4, 7.6)
    m = raised(330, 222, 0)                         # the mantlet turns with the guns
    k.prism([m(124, -10)[:2], m(116, 16)[:2], m(30, 28)[:2], m(30, -20)[:2]], 98, 214)
    k.prism([(276, 190), (276, 249), (417, 290), (493, 290), (493, 190)], 70, 257)
    k.groove(70, (417, 288), (430, 192))
    k.studs((284, 196), (488, 196), 15, 70)
    for z in (206, 116):
        k.drum(452, z, 21, 290, 296, ink=.8)
    k.poly(k.on(69, (340, 226), (340, 244), (372, 244), (372, 226)), k.paint, 1.2, .84, ink=.7)
    eye(k, 300, 250, 74)
    eye(k, 478, 286, 74)
    return k.out()


# ---------------------------------------------------------------- 8.8 cm on the special chassis

def flak_carrier(seed, late):
    """Versuchsflakwagen, Pz.Sfl. IVc: 7.00 m hull, eight axles with wheels of 70, closed cab in front, walls of the
    gun platform raised. Chassis, cab and walls after five photographs; early: FlaK 37 L/56, late: FlaK 41 L/74."""
    def unit():
        k = Rig(-212 if late else -72, 712, 374 if late else 392, seed, YELLOW)
        camouflage(k, seed, 84)
        path = belt([(46, 84, 39), (642, 68, 33), (578, 43, 41), (122, 43, 41)])
        far_side(k, path, 258, [(40, 66), (20, 104), (60, 118), (690, 118), (672, 76), (600, 50), (90, 46)])
        k.prism([(22, 80), (10, 106), (34, 124), (84, 132), (90, 80)], 50, 250)
        k.prism([(70, 48), (60, 120), (680, 120), (660, 76), (600, 48)], 46, 58, INNER, k=.8, rim=.4)
        k.shade(46, (24, 122), (690, 122), (690, 96), (24, 96), k=.8, blur=7)
        sprocket(k, 46, 84, 36, 16, col=WHEEL, holes=8)
        wheel(k, 642, 68, 28, 8, 22, WHEEL, tyre=.08, spokes=6, hub=.3)
        interleaved(k, lin(122, 578, 8), 43, 35, col=WHEEL, tyre=.2, hub=.3, bolts=8)
        tread(k, path, 42, 7, 13)
        # track guards and cab
        k.prism([(0, 106), (14, 119), (694, 121), (700, 112)], 0, 300, ink=.8)
        k.prism([(76, 120), (112, 172), (214, 174), (214, 120)], 30, 270)
        k.studs((86, 126), (112, 166), 6, 30)
        visor(k, 140, 146, 29)
        for z in (210, 90):
            k.drum(170, z, 24, 174, 178, ink=.8)
        # far wall, gun, shield
        k.prism([(214, 121), (246, 232), (690, 232), (700, 121)], 288, 300, k=.7)
        k.plate([(214, 122, 20), (698, 122, 20), (698, 122, 286), (214, 122, 286)], DARK, .9)
        gun_x, bore = (404, 236) if late else (410, 262)
        p, z = raised(gun_x, bore, 4), 150
        k.prism([(gun_x - 60, 122), (gun_x - 30, bore - 14), (gun_x + 44, bore - 14), (gun_x + 76, 122)], 116, 184)
        if late:
            k.rod(p(214, -24, z), p(-112, -24, z), 11.5)
            k.rod(p(482, 0, z), p(200, 0, z), 7.2, 9.6)
            k.rod(p(490, 0, z), p(478, 0, z), 8.6)
            k.rod(p(216, 0, z), p(-120, 0, z), 13)
            k.rod(p(170, 24, z), p(-92, 24, z), 9.6)
            slab(k, p, -112, -172, 22, -22, z - 16)
        else:
            k.rod(p(150, -23, z), p(-92, -23, z), 10.5)
            k.rod(p(344, 0, z), p(140, 0, z), 7.0, 9.4)
            k.rod(p(351, 0, z), p(339, 0, z), 8.6)
            k.rod(p(146, 0, z), p(-100, 0, z), 12)
            k.rod(p(140, 24, z), p(-70, 24, z), 9.4)
            slab(k, p, -94, -146, 20, -20, z - 15)
        for d in ((170, 60) if late else (112, 40)):
            slab(k, p, d, d - 9, 34, -36, z - 13, ink=.7)
        top = bore + (58 if late else 62)
        k.prism([(gun_x - 96, 150), (gun_x - 58, top), (gun_x - 50, top), (gun_x - 86, 150)], 66, 234, ink=.9)
        k.poly(k.on(66, (gun_x - 96, 150), (gun_x - 58, top), (gun_x + 4, top - 12), (gun_x + 10, 150)), k.paint, 1.22, .86)
        k.studs((gun_x - 78, 214), (gun_x - 56, top - 6), 5, 66)
        # raised side wall: upper part upright, lower part drawn in over the track
        k.shade(4, (220, 124), (700, 124), (700, 112), (220, 112), k=.4)
        k.poly(k.on(0, (206, 152), (700, 152), (694, 121), (222, 121)), k.paint, .74, .56)
        k.poly(k.on(0, (206, 152), (236, 226), (268, 232), (690, 232), (700, 152)), k.paint, 1.08, .86)
        k.plate([(268, 232, 0), (690, 232, 0), (690, 232, 6), (268, 232, 6)], ink=.6)
        for x in (356, 524):
            k.groove(0, (x, 230), (x, 124))
        for x in (300, 420, 468, 590, 640):
            k.prism([(x, 116), (x, 126), (x + 18, 126), (x + 18, 116)], -4, 0, ink=.7)
        k.studs((276, 226), (682, 226), 28)
        k.studs((226, 158), (692, 158), 32)
        headlamp(k, 40, 124, 36)
        return k.out()
    return unit


# ---------------------------------------------------------------- weapon carriers

def geraet811():
    """15 cm sFH 18 in an open turning turret on Panther parts. It was never built: hull and wheels are the Panther's,
    the turret follows the written requirement (all-round fire, no muzzle brake) and is a free reconstruction."""
    k = Rig(-46, 668, 350, 522, YELLOW)
    camouflage(k, 522, 84)
    panther_gear(k)
    panther_hull(k, 176)
    visor(k, 118, 156, 26)
    for z in (226, 100):
        k.drum(168, z, 24, 176, 181, ink=.8)
    headlamp(k, 66, 154, 40)
    k.shade(40, (300, 182), (640, 182), (640, 170), (300, 170), k=.55)
    k.drum(452, 163, 112, 176, 184)
    low = [(318, 104), (396, 52), (590, 52), (622, 92), (622, 234), (590, 274), (396, 274), (318, 222)]
    top = [(352, 118), (410, 78), (584, 78), (610, 108), (610, 218), (584, 248), (410, 248), (352, 208)]
    k.plate([(x, 282, z) for x, z in top], DARK, .8)
    k.plate([(410, 282, 248), (584, 282, 248), (582, 258, 240), (412, 258, 240)], k=.6, ink=.5)
    p, z = raised(424, 246, 6), 163
    k.rod(p(196, -25, z), p(20, -25, z), 11)
    k.rod(p(424, 0, z), p(150, 0, z), 10.6, 13)
    k.rod(p(432, 0, z), p(416, 0, z), 12.4)
    k.rod(p(170, 0, z), p(10, 0, z), 16.5, 17)
    k.rod(p(166, 28, z), p(10, 28, z), 9.6)
    slab(k, p, 150, 138, 38, -37, z - 17, ink=.8)
    slab(k, p, -20, -110, 24, -22, z - 16)
    k.prism([(330, 206), (340, 276), (372, 284), (372, 206)], 122, 204)
    k.loft(low, 184, top, 282, lid=False)
    k.groove(66, (470, 278), (466, 190))
    k.studs((404, 192), (588, 192), 14, 54)
    k.poly(k.on(62, (512, 224), (512, 248), (546, 248), (546, 224)), k.paint, 1.2, .82, ink=.8)
    eye(k, 420, 276, 74)
    eye(k, 574, 276, 74)
    return k.out()


def geraet809():
    """17 cm K 72 on the lengthened Tiger II chassis (Grille 17): 13.0 m with gun, 3.15 m high, eleven axles. Low bow and
    compartment after the photograph of the unfinished hull; its rear end and the gun's place inside are estimated."""
    k = Rig(-404, 912, 420, 523, YELLOW)
    camouflage(k, 523, 96)
    path = belt([(50, 92, 44), (822, 70, 36), (744, 50, 45), (126, 50, 45)])
    far_side(k, path, 260, [(40, 76), (24, 112), (60, 128), (880, 128), (860, 84), (770, 56), (90, 54)])
    k.prism([(28, 88), (4, 122), (30, 130), (80, 130), (84, 88)], 62, 264, k=.95)
    k.prism([(74, 56), (64, 130), (880, 130), (850, 84), (770, 56)], 60, 74, INNER, k=.8, rim=.4)
    k.shade(58, (30, 132), (890, 132), (890, 104), (30, 104), k=.8, blur=7)
    sprocket(k, 50, 92, 40, 18, col=WHEEL, holes=8)
    wheel(k, 822, 70, 31, 8, 26, WHEEL, tyre=.08, spokes=7, hub=.3)
    interleaved(k, lin(126, 744, 11), 50, 40, col=WHEEL, tyre=.07, hub=.34, bolts=8)
    tread(k, path, 66, 8.5, 17)
    k.flank([(4, 126), (116, 192), (470, 194), (880, 194), (902, 124)], 0, .32, 327)
    k.poly(k.on(-1, (0, 120), (6, 128), (902, 128), (902, 119)), k.paint, 1.25, .85, ink=.8)
    visor(k, 126, 168, 14)
    for z in (226, 100):
        k.drum(176, z, 25, 193, 198, ink=.8)
    for x in (250, 312, 374):
        grille(k, x, 46, 195, 60, 260)
    k.shade(24, (420, 204), (900, 204), (900, 190), (420, 190), k=.45)
    # gun lying low over the bow, inside the open-topped compartment
    k.prism([(440, 194), (478, 306), (890, 306), (898, 194)], 298, 308, k=.72)
    p, z = raised(560, 250, 4), 163
    k.rod(p(300, -31, z), p(-120, -31, z), 15)
    k.rod(p(952, 0, z), p(300, 0, z), 11.5, 16)
    k.rod(p(962, 0, z), p(944, 0, z), 13.6)
    k.rod(p(320, 0, z), p(-120, 0, z), 19.5, 20)
    k.rod(p(262, 33, z), p(-90, 33, z), 13)
    for d in (240, 120):
        slab(k, p, d, d - 12, 46, -47, z - 20, ink=.8)
    for a, b in ((200, 300), (40, 128)):
        k.prism([(422, 194), (446, 262), (470, 262), (470, 194)], a, b)
    # near wall
    k.flank([(430, 192), (482, 312), (560, 315), (600, 304), (888, 304), (900, 192)], 14, .10, 300)
    k.groove(18, (606, 302), (602, 198))
    k.groove(18, (756, 302), (756, 198))
    k.studs((492, 304), (880, 298), 24, 24)
    k.studs((444, 200), (890, 200), 28, 15)
    for x in (640, 690, 790, 840):
        k.prism([(x, 188), (x, 202), (x + 14, 202), (x + 14, 188)], 10, 14, ink=.7)
    k.rod((470, 134, -3), (640, 134, -3), 2.6, col=WOOD, ink=.7)
    return k.out()


# ---------------------------------------------------------------- British tracked vehicles

def besa(k, p, z, long=92):
    k.rod(p(long, 0, z), p(34, 0, z), 1.6, 1.8, STEEL, ink=.8)
    k.rod(p(long + 8, 0, z), p(long - 1, 0, z), 2.6, 1.8, STEEL, ink=.7)
    k.rod(p(60, 0, z), p(12, 0, z), 2.7, 2.9, STEEL, ink=.7)
    slab(k, p, 22, -34, 5, -7, z - 3, STEEL, ink=.7)


def light6():
    """Light Tank AA Mk I: hull of the Mk VI (3.95 m), four 7.92 mm Besas on a small open turret; hull after the
    preserved Mk VIB, turret after one photograph from the front quarter."""
    k = Rig(-10, 404, 290, 545, OLIVE)
    path = belt([(42, 66, 33), (212, 96, 10), (346, 35, 33), (112, 35, 33)])
    far_side(k, path, 170, [(40, 44), (22, 74), (50, 98), (330, 98), (340, 60), (310, 42), (80, 40)])
    k.prism([(20, 62), (10, 84), (34, 100), (64, 100), (64, 60)], 30, 178)
    k.prism([(60, 40), (52, 100), (340, 100), (350, 66), (320, 40)], 30, 42, k=.7, rim=.4)
    k.shade(30, (30, 102), (360, 102), (360, 82), (30, 82), k=.65, blur=5)
    sprocket(k, 42, 66, 30, 15, holes=8)
    roller(k, 212, 91, 9, 6)
    for a, b in ((112, 184), (268, 346)):
        for x in (a, b):
            wheel(k, x, 35, 29, 8, 18, tyre=.2, spokes=6, hub=.26)
        m = (a + b) / 2
        for x in (a, b):                            # crank arms and the slanted double spring
            k.rod((x, 35, 3), (m, 58, 3), 4.6, 4.2, ink=.8)
        for (x0, h0), (x1, h1) in (((a + 6, 48), (m + 14, 80)), ((m - 12, 46), (b - 12, 76))):
            k.rod((x0, h0, 0), (x1, h1, 0), 4.6, col=STEEL)
            for t in lin(.1, .9, 8):
                x, h = x0 + (x1 - x0) * t, h0 + (h1 - h0) * t
                k.line(k.on(-5, (x - 3, h + 4.4), (x + 3, h - 4.4)), 1.3, INK)
        k.ring(m, 58, 2, 6, ink=.8)
    tread(k, path, 24, 6, 9)
    # hull: long slope, casemate, falling tail
    k.prism([(40, 98), (120, 142), (150, 148), (312, 148), (366, 118), (388, 96)], 26, 182)
    k.prism([(150, 98), (156, 146), (310, 146), (326, 98)], 6, 202)
    k.poly(k.on(-1, (0, 78), (10, 100), (30, 106), (340, 106), (376, 96), (392, 74), (386, 74), (370, 91), (336, 100), (34, 100), (16, 94), (7, 77)),
           k.paint, 1.25, .85, ink=.8)
    k.groove(6, (228, 144), (228, 102))
    k.studs((160, 140), (306, 140), 15, 6)
    k.studs((156, 104), (320, 104), 16, 6)
    visor(k, 128, 126, 25, 20)
    k.rod((250, 122, 2), (352, 116, 2), 7, ink=.9)
    for x in lin(262, 340, 7):
        k.line(k.on(-5, (x, 128 - (x - 250) * .06), (x, 115 - (x - 250) * .06)), 1.2, INK, 190)
    # turret: low drum, upright cheeks, the guns side by side
    x, z = 218, 104
    k.drum(x, z, 62, 146, 152)
    k.loft(ngon(x, z, 62, 60, 8), 152, ngon(x + 2, z, 52, 50, 8), 188, lid=False)
    k.plate([(q, 188, w) for q, w in ngon(x + 2, z, 52, 50, 8)], DARK, .9)
    p = raised(x, 204, 34)
    k.prism([(x - 30, 176), (x - 24, 212), (x + 14, 216), (x + 24, 176)], z + 54, z + 58, ink=.8)
    for w in (z + 42, z + 14, z - 14, z - 42):
        besa(k, p, w)
    k.prism([(x - 36, 172), (x - 26, 210), (x + 14, 216), (x + 28, 172)], z - 58, z - 54, ink=.9)
    k.ring(x - 2, 200, z - 60, 7, top=1.3, bot=.8, ink=.8)
    k.studs((x - 24, 178), (x + 20, 178), 5, z - 59)
    k.rod(p(16, 22, z), p(-22, 22, z), 1.6, col=STEEL, ink=.7)
    s = p(20, 26)
    k.line(k.on(z, *[(s[0] + 9 * cos(t), s[1] + 9 * sin(t)) for t in lin(0, 2 * pi, 20)]), 1.2, INK)
    headlamp(k, 34, 106, 14)
    return k.out()


def centaur():
    """Centaur AA Mk I: Cromwell hull (6.35 m), five wheels of 95, turret of the Crusader AA Mk II with two 20 mm Polstens;
    turret after a photograph of that tank, hull from its known measures."""
    k = Rig(-8, 646, 318, 547, GREEN)
    path = belt([(40, 74, 33), (300, 99, 6), (592, 74, 37), (520, 49, 52), (124, 49, 52)])
    far_side(k, path, 236, [(40, 56), (24, 88), (60, 108), (620, 108), (610, 64), (560, 46), (90, 44)])
    k.prism([(18, 72), (12, 92), (48, 110), (112, 114), (112, 72)], 42, 248)
    k.prism([(70, 44), (56, 112), (620, 112), (612, 66), (560, 44)], 40, 52, k=.6, rim=.4)
    k.shade(40, (30, 114), (630, 114), (630, 94), (30, 94), k=.75, blur=6)
    wheel(k, 40, 74, 27, 8, 20, tyre=.1, spokes=6, hub=.3)
    sprocket(k, 592, 74, 34, 16)
    for x in lin(124, 520, 5):
        wheel(k, x, 49, 47, 8, 24, tyre=.17, hub=.24, bolts=8, dish=.8)
        u, v = at(x, 49, 7)
        for i in range(10):
            k.disc(u + 26 * cos(pi * i / 5), v + 26 * sin(pi * i / 5), 2.4, DARK, rim=0, ink=0)
    tread(k, path, 36, 7, 11)
    k.prism([(104, 106), (108, 146), (600, 146), (628, 118), (628, 106)], 6, 284)
    k.poly(k.on(-1, (0, 88), (10, 106), (40, 114), (600, 114), (632, 104), (640, 84), (632, 84), (622, 98), (596, 107), (44, 107), (18, 100), (7, 87)),
           k.paint, 1.25, .85, ink=.8)
    k.groove(6, (190, 144), (190, 116))
    k.groove(6, (402, 144), (402, 116))
    k.studs((116, 139), (590, 139), 34, 6)
    visor(k, 122, 124, 5)
    for x in lin(440, 560, 8):
        k.line(k.on(70, (x, 147)) + k.on(220, (x, 147)), 1.8, INK, 180)
    k.prism([(420, 112), (420, 132), (520, 132), (520, 112)], -10, 6, ink=.9)
    k.drum(142, 92, 22, 146, 151, ink=.8)
    headlamp(k, 58, 116, 24)
    # turret with undercut sides, high front, slots for the guns
    x, z = 278, 145
    k.shade(40, (190, 152), (400, 152), (400, 140), (190, 140), k=.5)
    low = [(196, 110), (232, 72), (342, 72), (376, 104), (376, 186), (342, 218), (232, 218), (196, 180)]
    mid = [(172, 104), (222, 54), (356, 54), (400, 96), (400, 194), (356, 236), (222, 236), (172, 186)]
    top = [(214, 118), (246, 82), (344, 82), (378, 112), (378, 178), (344, 208), (246, 208), (214, 172)]
    k.loft(low, 147, mid, 172, lid=False)
    p = raised(x - 18, 200, 3)
    for w in (z + 24, z - 24):
        k.rod(p(178, 0, w), p(60, 0, w), 2.2, 3.0, STEEL)
        k.rod(p(190, 0, w), p(174, 0, w), 3.8, 2.6, STEEL)
    k.loft(mid, 172, top, 234)
    for w in (z + 24, z - 24):
        k.poly([at(*p(d, o, w - 5)) for d, o in ((104, 9), (54, 11), (52, -8), (88, -9))], DARK, 1, .8, ink=.7)
        k.rod(p(118, 0, w), p(64, 0, w), 4.6, 5.2)
    for w in (176, 116):
        k.drum(316, w, 20, 234, 239, ink=.8)
    k.poly(k.on(66, (306, 190), (306, 210), (332, 210), (332, 190)), k.paint, 1.2, .84, ink=.7)
    k.studs((232, 178), (352, 178), 10, 56)
    eye(k, 252, 226, 80)
    k.rod((366, 236, 150), (372, 306, 150), .9, .6, INK, ink=.3)
    return k.out()


def crocodile():
    """Churchill Crocodile: Mk VII tank of 7.44 m, flame projector in the bow, two-wheeled armoured fuel trailer behind.
    Trailer after two photographs, tank from photographs and its known measures; both together about 12.3 m."""
    k = Rig(-10, 1244, 330, 504, GREEN)
    path = belt([(46, 102, 44), (150, 137, 16), (590, 137, 16), (700, 86, 42), (640, 26, 24), (104, 26, 24)])
    far_side(k, path, 268, [(60, 60), (60, 120), (690, 120), (690, 60)])
    guard = [(4, 128), (30, 151), (146, 160), (596, 160), (702, 134), (744, 112), (740, 105), (698, 126), (594, 152), (148, 152), (36, 143), (10, 123)]
    k.prism([(20, 80), (30, 149), (146, 158), (596, 158), (702, 132), (720, 80)], 268, 318, k=.7)
    k.prism([(60, 60), (72, 122), (140, 150), (604, 150), (690, 108), (690, 60)], 60, 268, k=.7)
    k.prism([(70, 40), (52, 98), (140, 146), (604, 146), (696, 94), (660, 40)], 34, 48, k=.8, rim=.4)
    k.shade(34, (40, 152), (700, 152), (700, 132), (40, 132), k=.5, blur=5)
    wheel(k, 46, 102, 36, 8, 26, tyre=.08, spokes=8, hub=.3)
    sprocket(k, 700, 86, 38, 17)
    for i, x in enumerate(lin(104, 640, 11)):
        wheel(k, x, 27 if 0 < i < 10 else 32, 13, 10, 16, tyre=.12, hub=.4, bolts=0)
        k.poly(k.on(9, (x - 8, 36), (x - 6, 58), (x + 6, 58), (x + 8, 36)), k.paint, 1, .75, ink=.7)
    # side plate inside the track with the round door, air intake
    k.prism([(84, 48), (92, 98), (150, 131), (594, 131), (654, 96), (652, 48)], 6, 30)
    k.studs((92, 54), (644, 54), 34, 6)
    k.studs((154, 126), (590, 126), 28, 6)
    k.groove(6, (330, 129), (330, 50))
    k.ring(258, 90, 5, 26, top=1.2, bot=.8)
    k.ring(258, 90, 4, 19, top=1.05, bot=.9, ink=.6)
    k.ring(269, 90, 3, 3, DARK, ink=0, rim=0)
    tread(k, path, 56, 8, 14)
    k.prism([(430, 62), (430, 142), (512, 142), (512, 62)], -14, 6)
    for h in lin(70, 134, 8):
        k.line(k.on(-14, (436, h), (506, h)), 2.4, INK, 210)
    for (x, h), (u, g) in zip(guard[1:5], guard[2:6]):
        k.plate([(x, h, 0), (u, g, 0), (u, g, 54), (x, h, 54)], ink=.6)
    k.poly(k.on(-1, *guard), k.paint, 1.28, .86, ink=.8)
    # hull between the tracks, flame projector, turret
    k.prism([(112, 140), (116, 178), (330, 180), (600, 178), (640, 152), (640, 140)], 58, 268)
    k.studs((122, 172), (590, 172), 30, 58)
    k.cast([(142, 98, 122, 18), (152, 92, 124, 22), (162, 98, 122, 18)], 94)
    k.rod((52, 153, 94), (108, 152, 94), 4.4, 6)
    k.rod((44, 153, 94), (58, 153, 94), 6.4, 5.4)
    z = 163
    k.shade(70, (216, 182), (440, 182), (440, 168), (216, 168), k=.5)
    k.drum(318, z, 92, 174, 180)
    k.cast([(178, 226, 420, 90), (190, 222, 428, 96), (214, 228, 428, 94), (234, 238, 422, 86), (241, 252, 410, 76)], z, p=4.4, taper=.12)
    k.rod((38, 212, z), (200, 212, z), 5.0, 6.6)
    k.rod((36, 212, z), (52, 212, z), 7.4)
    k.cast([(196, 204, 240, 42), (212, 194, 242, 48), (228, 206, 242, 42)], z, p=3.2)
    k.drum(362, 190, 28, 241, 250)
    k.drum(300, 122, 22, 241, 246, ink=.8)
    k.poly(k.on(66, (330, 200), (330, 220), (352, 220), (352, 200)), k.paint, 1.18, .84, ink=.8)
    k.prism([(424, 190), (424, 226), (474, 226), (474, 190)], 106, 220)
    k.prism([(500, 172), (504, 188), (586, 184), (590, 168)], 80, 250, ink=.9)
    # armoured link, faceted trailer with a keel, one tyred wheel a side
    k.prism([(730, 66), (736, 90), (800, 92), (800, 64)], 128, 196)
    k.drum(766, 150, 17, 86, 100, ink=.8)
    wheel(k, 1062, 53, 53, 206, 26, tyre=.4, hub=.2)
    k.prism([(806, 72), (846, 34), (1150, 34), (1210, 74)], 46, 262, k=.62)
    k.flank([(790, 74), (836, 142), (1176, 146), (1232, 80), (1210, 72)], 26, .34, 286)
    k.poly(k.on(26, (790, 76), (1232, 82), (1212, 68), (1150, 52), (846, 52), (806, 66)), k.paint, .82, .58)
    k.studs((806, 82), (1218, 86), 30, 27)
    k.studs((848, 138), (1168, 141), 22, 48)
    k.groove(36, (930, 142), (924, 80))
    k.groove(36, (1090, 143), (1098, 82))
    k.rod((850, 154, 150), (1176, 157, 150), 7, ink=.9)
    for x in (884, 1010, 1134):
        k.prism([(x, 144), (x, 160), (x + 9, 160), (x + 9, 144)], 138, 160, ink=.8)
    k.rod((1000, 66, 12), (1034, 64, 12), 9)
    wheel(k, 1062, 53, 53, -4, 28, tyre=.42, hub=.24, bolts=8)
    u, v = at(1062, 53, -4)
    for i in range(30):
        a = 2 * pi * i / 30
        k.line([(u + 47 * cos(a), v + 47 * sin(a)), (u + 52.4 * cos(a + .05), v + 52.4 * sin(a + .05))], 2.2, (18, 18, 18))
    headlamp(k, 60, 140, 60)
    return k.out()


# ---------------------------------------------------------------- wheeled vehicles

def humber_aa():
    """Humber AA Mk I: hull of the armoured car as in drawn_cars.py, low turret with four 7.92 mm Besas. No photograph of
    this turret was at hand; it follows the description and the same mounting on the light tank."""
    k, c = Car(0, 460, 290, 546), BRONZE
    for x in (92, 352):
        k.wheel(x, 48, c, near=False, deep=170)
    k.plate([(24, 62), (36, 90), (440, 90), (444, 64), (340, 48), (80, 48)], BLACK, .9, .6)
    k.solid([(18, 76), (8, 96), (88, 132), (132, 172), (262, 172), (430, 134), (452, 116), (444, 80), (260, 64), (130, 66)], 150, c)
    k.seam((10, 98), (130, 112), (450, 114))
    k.seam((132, 171), (136, 68))
    k.seam((262, 171), (264, 66))
    k.slots(300, 400, 146, 168, 11, 4)
    k.plate([(98, 128), (128, 158), (132, 158), (132, 128)], lit(c), ink=.7)
    k.plate([(150, 134), (150, 152), (186, 152), (186, 134)], lit(c), ink=.7)
    k.stroke([(156, 143), (180, 143)], 2.6)
    for a, b, n in (((24, 94), (128, 107), 9), ((142, 166), (256, 166), 12), ((270, 108), (442, 109), 15), ((142, 72), (142, 106), 4)):
        k.bolts(a, b, n)
    k.dark([(134, 180), (290, 180), (280, 160), (146, 162)], .5)
    k.drum(150, 262, 180, 188, c, 1, hatch=False)
    p = aim(204, 226, 3)
    k.solid([(158, 186), (166, 224), (184, 230), (246, 230), (262, 208), (258, 186)], 96, c, 1.18, .78)
    k.plate([(186, 233), (190, 243), (240, 243), (244, 233)], BLACK, 1.1, .8, ink=.6)
    for off in (22, 14, 6, -2):                     # four guns side by side, the far ones higher
        k.tube(p(96, off), p(40, off), 1.7, col=STEEL, ink=.8)
        k.tube(p(105, off), p(94, off), 2.8, 1.9, col=STEEL, ink=.8)
        k.tube(p(64, off), p(8, off), 2.8, col=dim(STEEL, .1), ink=.8)
    k.plate([(172, 190), (180, 228), (196, 240), (222, 236), (232, 190)], c, 1.24, .84)
    k.disc(204, 218, 9, c)
    k.disc(204, 218, 4, STEEL, ink=.6)
    k.bolts((178, 195), (226, 195), 7)
    k.bolts((238, 192), (238, 222), 4)
    k.tube((254, 230), (260, 280), .9, col=BLACK, ink=.4)
    k.solid([(164, 62), (164, 110), (274, 110), (274, 62)], 30, c)
    k.seam((219, 109), (219, 63))
    for x in (212, 226):
        k.disc(x, 88, 2.4, STEEL, ink=.6)
    lamp(k, 24, 116, 8, c)
    for x in (92, 352):
        k.wheel(x, 48, c, holes=6, lugs=24)
    k.fender([(10, 86), (38, 112), (134, 112), (160, 74)], 8, c, 34)
    k.fender([(282, 74), (306, 112), (414, 112), (446, 84)], 8, c, 34)
    return k.done()


def bofors(k, x, h, angle, c):
    """40 mm Bofors pointing forward, without its shield."""
    p = aim(x, h, angle)
    k.plate([(x - 22, 96), (x - 14, h - 6), (x + 18, h - 6), (x + 26, 96)], dim(c, .1), 1.1, .75)
    k.tube(p(150), p(60), 3.4, 4.4, col=STEEL)
    k.tube(p(246), p(144), 2.7, 3.4, col=STEEL)
    k.tube(p(262), p(236), 6.6, 3.0, col=STEEL)
    k.tube(p(74), p(30), 6, 6.6, col=dim(STEEL, .1))
    for d in lin(38, 70, 8):
        k.stroke([p(d, 6), p(d - 2, -6)], 1.2)
    k.tube(p(56, -13), p(-6, -13), 4.6, col=c)
    k.plate([p(32, 15), p(-52, 15), p(-54, -5), p(-40, -16), p(32, -16)], c, 1.22, .78)
    k.plate([p(-4, 15), p(-38, 15), p(-46, 46), p(-14, 46)], c, 1.2, .85, ink=.8)
    for i in range(4):
        k.tube(p(-8, 22 + i * 6.4), p(-44, 22 + i * 6.4), 2.3, col=(150, 126, 70), ink=.6)
    k.disc(x, h, 14, c)
    k.disc(x, h, 6, STEEL, ink=.7)
    k.stroke([p(26, 16), p(26, 40)], 2.4, STEEL)
    k.stroke([p(26, 40), p(-20, 40)], 2, STEEL)


def morris():
    """Morris C9/B with the 40 mm Bofors: measured on a side drawing (wheels 98, axles 315 apart); the gun, which points
    to the rear on the march, is turned to the front."""
    k, c = Car(0, 566, 330, 548), OLIVE
    for x in (110, 425):
        k.wheel(x, 49, c, near=False)
    k.plate([(20, 62), (20, 84), (560, 84), (560, 62)], BLACK, .95, .6)
    k.tube((8, 78), (40, 78), 6, col=dim(c, .1))
    k.disc(22, 78, 12, dim(c, .2))
    # bonnet, scuttle, open cab
    k.solid([(38, 84), (38, 152), (44, 157), (108, 163), (108, 84)], 110, c)
    k.plate([(36, 86), (36, 153), (43, 156), (46, 86)], lit(c, .05), 1.2, .8)
    k.slots(58, 98, 104, 146, 9)
    k.solid([(108, 84), (108, 168), (128, 168), (134, 84)], 150, c)
    k.plate([(134, 96), (134, 110), (204, 110), (204, 96)], BLACK, 1, .8, ink=.6)
    k.stroke([(126, 150), (142, 172)], 3, STEEL)
    k.stroke([(131, 184), (153, 160)], 4)
    k.plate([(176, 108), (184, 186), (196, 190), (202, 108)], (118, 104, 74), 1.2, .8)
    k.solid([(134, 84), (146, 158), (154, 164), (190, 164), (198, 156), (198, 84)], 12, c)
    k.seam((158, 158), (156, 92))
    k.disc(166, 134, 2.6, STEEL, ink=.6)
    # frame, gun platform, raised rear deck with ammunition boxes
    k.solid([(168, 84), (168, 95), (390, 95), (390, 84)], 170, dim(c, .06))
    k.solid([(384, 84), (384, 97), (420, 124), (560, 126), (560, 84)], 190, c)
    k.plate([(470, 86), (470, 112), (556, 112), (556, 86)], dim(c, .2), 1.05, .8, ink=.7)
    for x in (418, 466, 514):
        k.solid([(x, 126), (x, 152), (x + 46, 152), (x + 46, 126)], 60, (104, 88, 60))
        k.seam((x + 3, 146), (x + 43, 146))
        k.plate([(x + 24, 132), (x + 24, 143), (x + 38, 143), (x + 38, 132)], dim(c, .1), 1.1, .9, ink=.6)
    k.drum(262, 352, 95, 104, c, 1, hatch=False)
    bofors(k, 312, 178, 7, c)
    # shield, seat, jack amidships
    k.plate([(262, 98), (238, 102), (250, 214), (258, 222), (280, 222), (292, 98)], c, 1.24, .82)
    k.seam((258, 221), (262, 100))
    k.bolts((244, 110), (254, 208), 8)
    k.bolts((268, 104), (268, 214), 9)
    k.stroke([(326, 100), (336, 122), (352, 122)], 4)
    k.plate([(332, 120), (332, 126), (362, 126), (362, 120)], WOOD, 1.2, .8)
    k.plate([(238, 60), (238, 84), (256, 84), (256, 60)], c)
    for w, col in ((5, BLACK), (2.8, c)):
        k.stroke([(222, 58), (247, 72), (272, 58), (247, 44), (222, 58)], w, col)
    k.plate([(232, 36), (238, 42), (258, 42), (264, 36)], c, 1.1, .8)
    lamp(k, 34, 112, 8, c)
    for x in (110, 425):
        k.wheel(x, 49, c, holes=8, lugs=30)
    k.fender([(52, 88), (84, 120), (148, 122), (170, 92)], 6, c, 34)
    k.fender([(360, 90), (398, 106), (462, 106), (484, 84)], 6, c, 34)
    return k.done()


def su12():
    """SU-12: 76 mm regimental gun on a pedestal behind the cab of a three-axled lorry; proportions by eye from two
    photographs. The gun stood with its shield to the rear on the march, here it fires over the cab."""
    k, c = Car(0, 590, 262, 526), RUSSIAN
    for x in (88, 402, 504):
        k.wheel(x, 45, c, near=False, deep=140)
    k.plate([(40, 60), (40, 82), (580, 82), (580, 60)], BLACK, .95, .6)
    k.solid([(48, 78), (46, 142), (54, 150), (180, 158), (180, 78)], 84, c)
    k.plate([(40, 80), (40, 144), (48, 150), (52, 80)], STEEL, 1.25, .75)
    k.disc(46, 154, 4, STEEL, ink=.8)
    k.seam((56, 128), (178, 134))
    k.slots(84, 158, 92, 124, 12)
    k.solid([(176, 74), (176, 160), (184, 208), (300, 210), (300, 74)], 146, c)
    k.solid([(168, 206), (170, 215), (304, 217), (304, 208)], 152, dim(c, .1), 1.1, .8)
    k.plate([(196, 80), (196, 202), (280, 202), (280, 80)], c, 1.14, .9)
    k.glass([(203, 158), (203, 195), (273, 195), (273, 158)])
    k.stroke([(260, 142), (274, 142)], 3, STEEL)
    # platform, ammunition box behind the cab, pedestal, gun
    k.solid([(302, 82), (302, 104), (586, 104), (586, 82)], 170, c)
    k.bolts((310, 98), (580, 98), 24)
    k.solid([(308, 104), (308, 142), (352, 142), (352, 104)], 120, c, ink=.9)
    k.seam((310, 134), (350, 134))
    k.drum(424, 500, 104, 112, c, 1, hatch=False)
    k.plate([(438, 110), (450, 164), (474, 164), (488, 110)], dim(c, .06), 1.15, .72)
    p = aim(462, 176, 2)
    k.tube(p(60, -11), p(-26, -11), 6.4, col=dim(c, .1))
    k.tube(p(96), p(10), 6.2, 7.4, col=c)
    k.tube(p(100), p(92), 7.4, col=c)
    k.tube(p(14), p(-34), 8.8, col=c)
    k.plate([p(-26, 11), p(-46, 11), p(-46, -11), p(-26, -11)], c, 1.2, .8)
    k.disc(488, 150, 10, STEEL)
    k.disc(488, 150, 7, dim(c, .3), ink=.5)
    k.disc(488, 150, 2.4, STEEL, ink=.5)
    k.plate([(412, 118), (408, 206), (416, 222), (424, 222), (426, 118)], lit(c, .05), 1.2, .85)
    k.plate([(424, 118), (424, 222), (470, 218), (478, 192), (478, 118)], c, 1.2, .84)
    k.bolts((430, 124), (430, 214), 9)
    k.bolts((438, 214), (466, 212), 4)
    k.bolts((438, 124), (472, 124), 5)
    k.plate([(506, 126), (506, 131), (532, 131), (532, 126)], WOOD, 1.2, .8)
    k.stroke([(519, 126), (512, 106)], 4)
    k.tube((14, 62), (48, 62), 5, col=dim(c, .1))
    lamp(k, 34, 122, 11, c)
    k.wheel(88, 45, c, holes=6)
    k.fender(curve([(20, 74), (32, 98), (64, 112), (104, 110), (138, 88), (166, 62), (184, 56)]) + [(300, 56)], 5, c, 44)
    for x in (402, 504):
        k.wheel(x, 45, c, holes=6)
    return k.done()


UNITS = [((522,), geraet811), ((523,), geraet809), ((542,), zerstoerer), ((543,), kugelblitz), ((544,), coelian),
         ((555,), flak_carrier(555, False)), ((556,), flak_carrier(556, True)), ((504,), crocodile), ((545,), light6),
         ((546,), humber_aa), ((547,), centaur), ((548,), morris), ((526,), su12)]


def draw():
    """Yields (unit numbers, picture, length in metres); the length is that of the picture, guns included."""
    for numbers, unit in UNITS:
        yield (numbers, *unit())


def preview(cols=4, w=600, h=340):
    things = list(draw())
    sheet = Image.new("RGBA", (cols * w, (len(things) + cols - 1) // cols * h))
    for i, (_, im, _) in enumerate(things):
        im = im.copy()
        im.thumbnail((w - 30, h - 30), Image.Resampling.LANCZOS)
        sheet.alpha_composite(im, (i % cols * w + (w - im.width) // 2, i // cols * h + (h - im.height) // 2))
    sheet.save(PREVIEW)


if __name__ == "__main__":
    preview()
