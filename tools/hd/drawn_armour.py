"""German light armour, self-propelled guns and flame throwers drawn in code: side view from the left, guns
left, light from the upper left.

draw() yields ((unit numbers), RGBA picture cropped to its box, length in metres of the whole picture, gun
included). Solids are built with the Rig of drawn_tanks.py in centimetres: x from the front to the right, h up
from the ground, z away from the viewer (0 = outer face of the near track), camera 10 degrees above the
horizon. Side outlines are given in the units of the plate they were measured from (wwii.site, Wikimedia
Commons; not part of the output) and turned into centimetres by plate(). No crew is shown.
Run this file to write art/hd/units/drawn-armour-preview.png.
"""
from math import cos, pi, sin
from pathlib import Path

import numpy as np
from PIL import Image

from drawn import INK, mix, patches
from drawn_tanks import BACK, DARK, STEEL, WOOD, Rig, at, belt, gun, lamp, roller, sprocket, tread, wheel

PREVIEW = Path(__file__).resolve().parents[2] / "art" / "hd" / "units" / "drawn-armour-preview.png"

GREY, YELLOW, GREEN, BROWN, RUSSIAN = (86, 98, 118), (188, 162, 106), (88, 98, 64), (118, 78, 56), (80, 94, 60)
METAL, RUST = (66, 68, 72), (108, 80, 64)


# ---------------------------------------------------------------- shared parts

def plate(x0, ground, s):
    """Points of a side plate to centimetres: x0 = front end, ground = its y, s = centimetres per unit."""
    return lambda *p: [((x - x0) * s, (ground - y) * s) for x, y in p]


def camo(seed, size=70, base=YELLOW, green=.30, brown=.20):
    """Paint for Rig: base with green and brown patches."""
    def paint(k):
        im = patches(k, seed, green, size, base, GREEN) if green else Image.new("RGB", (k.w, k.h), base)
        if brown:
            m = patches(k, seed + 50, brown, size * .8, (0, 0, 0), (255, 255, 255)).convert("L")
            im.paste(Image.new("RGB", im.size, BROWN), (0, 0), m.point(lambda v: 255 if v > 150 else 0))
        return im
    return paint


def rig(x0, x1, top, seed, paint):
    k = Rig(x0, x1, top, seed, paint if isinstance(paint, tuple) else GREY)
    if callable(paint):
        k.paint = paint(k)
    return k


def darker(k, t=.4):
    return mix(k.paint, INK, t) if isinstance(k.paint, tuple) else k.paint


def running(k, circles, wide, tw, belly, thick=5.5, pitch=11, nose=None):
    """Far track, lower hull and nose between the tracks; returns what lays on the near track."""
    path = belt(circles)
    z = wide - tw
    up = [(x, y - z * BACK) for x, y in path]
    k.poly(up, (27, 27, 26), 1, .8, rim=.2)
    k.line(up + up[:2], thick, (44, 41, 38))
    k.prism(belly, tw + 3, wide - tw - 3, k=.72, rim=.4)
    k.shade(tw + 3, *[(x, h) for x, h in belly], k=.35, blur=6)
    if nose:
        k.prism(nose, tw, wide - tw)
    return lambda: tread(k, path, tw, thick, pitch)


def fender(k, line, z0, z1, t=3, **kw):
    """Mudguard: line = its upper edge from front to rear."""
    k.prism(line + [(x, h - t) for x, h in line[::-1]], z0, z1, **kw)


def octagon(x0, x1, z, w, front=.55, rear=.55, cut=.24):
    """Plan of a turret: w half width, front / rear = share of the width at the ends."""
    d = (x1 - x0) * cut
    return [(x0, z - w * front), (x0 + d, z - w), (x1 - d, z - w), (x1, z - w * rear),
            (x1, z + w * rear), (x1 - d, z + w), (x0 + d, z + w), (x0, z + w * front)]


def cross(k, x, h, z, s):
    """Black cross with white edges; s = half its size."""
    for w, col in ((.42, (216, 217, 212)), (.24, (26, 26, 28))):
        e = s if w > .3 else s * .97
        for a, b in ((e, s * w), (s * w, e)):
            k.poly(k.on(z, (x - a, h - b), (x - a, h + b), (x + a, h + b), (x + a, h - b)), col, 1.0, .9, ink=0, rim=0)


def port(k, x0, h0, x1, h1, z, slit=True):
    """Vision port: raised plate with its slit."""
    k.prism([(x0, h0), (x0, h1), (x1, h1), (x1, h0)], z - 2.5, z, ink=.7)
    if slit:
        m = (h0 + h1) / 2
        k.line(k.on(z - 2.5, (x0 + (x1 - x0) * .18, m), (x1 - (x1 - x0) * .18, m)), 1.6, INK)


def tools(k, z, *rows):
    """Shafts and bars lying on the mudguard: (x0, x1, h, r, colour)."""
    for x0, x1, h, r, col in rows:
        k.rod((x0, h, z), (x1, h, z), r, col=col, ink=.7)


def brake(k, x0, x1, h0, h1, z, r):
    """Double baffle muzzle brake."""
    m = lambda t: (x0 + (x1 - x0) * t, h0 + (h1 - h0) * t, z)
    k.rod(m(0), m(.2), r, r)
    k.rod(m(.2), m(.62), r * .86, r * .86)
    k.rod(m(.62), m(1), r, r * .72)
    a, b = m(.24), m(.56)
    k.poly([at(a[0], a[1] + r * .5, z - r), at(b[0], b[1] + r * .5, z - r), at(b[0], b[1] - r * .5, z - r), at(a[0], a[1] - r * .5, z - r)],
           DARK, 1, .9, ink=.4, rim=0)


# ---------------------------------------------------------------- group 1: light tanks and self-propelled guns

def pz1_new(wide, tw, s, paint, seed, heavy=False):
    """Pz I Ausf. C (plate i-4) and Ausf. F, which has the same overlapping running gear, wide tracks, thicker
    plates and a rounded turret (photographs)."""
    f = plate(106, 243, s)
    mid = wide / 2

    def unit():
        k = rig(-6, f((576, 0))[0][0] + 4, 236 if heavy else 226, seed, paint)
        (sx, sh), (lx, lh) = f((151, 171), (530, 191))
        inner = f((230, 199), (343, 199), (450, 199))
        outer = f((287, 199), (395, 199))
        r = 37 * s
        c = [(sx, sh, 38 * s), *[(x, h, 3) for x, h in f((215, 152), (480, 155))], (lx, lh, r + 3), (inner[-1][0] + 20, inner[-1][1], r + 3), (inner[0][0], inner[0][1], r + 3)]
        far = f((118, 121), (240, 119), (560, 119), (572, 146))
        near = running(k, c, wide, tw, f((132, 206), (116, 168), (120, 128), (560, 122), (556, 170), (520, 206)),
                       nose=f((150, 150), (128, 148), (150, 121), (246, 108), (246, 150)))
        fender(k, far, wide - tw, wide + 1)
        sprocket(k, sx, sh, 38 * s, 17, 3, wide=tw - 6, holes=8)
        wheel(k, lx, lh, r, 15, 12, tyre=.13, spokes=7, hub=.2)
        for x, h in inner:
            wheel(k, x, h, r, 15, 12, tyre=.13, spokes=7, hub=.2)
        for x, h in outer:
            wheel(k, x, h, r, 3, 12, tyre=.13, hub=.2, dish=.84)
        near()
        fender(k, f((108, 134), (120, 121), (240, 119), (560, 119), (573, 148)), -1, tw + 2)
        k.shade(4, *f((230, 118), (560, 118), (560, 124), (230, 124)), k=.4, blur=3)
        a = tw - 4 if heavy else 8
        body = f((246, 118), (254, 80), (428, 80), (440, 118)) if heavy else f((244, 118), (262, 79), (428, 79), (440, 118))
        k.prism(f((424, 118), (426, 82), (470, 80), (548, 94), (558, 118)), a, wide - a)
        for x in (452, 470, 488, 506, 524):
            (u, v), = f((x, 80 + max(0, x - 470) * .18))
            k.line([at(u, v, a + 14), at(u, v, wide - a - 14)], 1.8, INK, 190)
        k.prism(body, a, wide - a)
        k.studs(*f((262, 113), (432, 113)), 15, a)
        port(k, *f((300, 96))[0], *f((322, 88))[0], a)
        cross(k, *f((362, 98))[0], a - .5, 9)
        # stowage and tools on the mudguard
        k.prism(f((466, 118), (466, 100), (508, 100), (508, 118)), 3, a + 10 if not heavy else a - 2, ink=.9)
        tools(k, 6, (*(p[0] for p in f((158, 0), (240, 0))), f((0, 114))[0][1], 1.8, WOOD))
        k.rod((*f((172, 116))[0], tw + 8), (*f((172, 106))[0], tw + 8), 3.4)
        lamp(k, *f((140, 122))[0], 12)
        # turret
        h0, h1 = f((0, 79))[0][1], f((0, 28))[0][1]
        k.shade(a, *f((262, 82), (426, 82), (426, 88), (262, 88)), k=.5, blur=4)
        gz = (mid - 9, mid + 9)
        if heavy:
            x0, x1 = f((272, 0))[0][0], f((416, 0))[0][0]
            for z in gz[::-1]:
                k.rod((*f((196, 53))[0], z), (*f((280, 53))[0], z), 2.6, 3, METAL)
                k.rod((*f((226, 53))[0], z), (*f((280, 53))[0], z), 4.6, 4.6)
            k.cast([(h0, x0 + 4, x1, 47), (h0 + 8, x0 + 2, x1, 48), (h1 - 6, x0 + 7, x1 - 8, 43), (h1, x0 + 14, x1 - 14, 38)], mid, p=3.0, taper=.1)
            k.prism([(x0 - 7, h0 + 6), (x0 - 5, h1 - 8), (x0 + 12, h1 - 4), (x0 + 12, h0 + 4)], mid - 34, mid + 34, ink=.9)
            k.drum((x0 + x1) / 2 + 8, mid + 4, 19, h1, h1 + 4)
            port(k, x0 + 34, h0 + 20, x0 + 52, h0 + 30, mid - 47)
        else:
            x0, x1 = f((266, 0))[0][0], f((424, 0))[0][0]
            k.rod((*f((172, 55))[0], mid - 8), (*f((284, 55))[0], mid - 8), 1.7, 2.2, METAL)
            k.rod((*f((214, 55))[0], mid - 8), (*f((284, 55))[0], mid - 8), 3.4, 3.8)
            k.rod((*f((226, 55))[0], mid + 9), (*f((284, 55))[0], mid + 9), 2.4, 2.8, METAL)
            k.loft(octagon(x0, x1, mid, 46, .62, .5, .2), h0, octagon(x0 + 14, x1 - 5, mid, 36, .62, .5, .22), h1)
            k.cast([(h0 + 6, x0 - 6, x0 + 16, 24), (h0 + 18, x0 - 9, x0 + 18, 26), (h0 + 32, x0 - 1, x0 + 20, 24)], mid, p=3)
            k.drum(*[f((374, 0))[0][0], mid], 19, h1, h1 + 6)
            port(k, *f((374, 64))[0], *f((396, 52))[0], mid - 43)
        return k.out()
    return unit


def aufkl38():
    """Aufklaerungspanzer 38(t): running gear and rear of the Pz 38(t) (plate t38-1), higher sloped fighting
    compartment (from memory of photographs) with the open 2 cm turret of the armoured cars."""
    f = plate(106, 300, .757)
    wide, tw = 214, 29
    mid = wide / 2
    k = rig(-6, 460, 246, 311, camo(311, 42))
    sx, sh = f((147, 218))[0]
    ix, ih = f((656, 234))[0]
    ws = f((228, 249), (337, 249), (463, 249), (577, 249))
    c = [(sx, sh, 33), *[(x, h, 9) for x, h in f((281, 193), (402, 193))], (*f((590, 203))[0], 5), (ix, ih, 30), (ws[-1][0], ws[-1][1], 37), (ws[0][0], ws[0][1], 37)]
    near = running(k, c, wide, tw, f((140, 260), (112, 226), (124, 188), (696, 184), (690, 240), (640, 268)),
                   nose=f((150, 200), (120, 196), (136, 166), (212, 158), (212, 200)))
    fender(k, f((112, 186), (124, 172), (700, 180), (702, 186)), wide - tw, wide + 1)
    sprocket(k, sx, sh, 33, 19, 3, wide=20, holes=8)
    sprocket(k, ix, ih, 27, 19, 4, wide=18, holes=12)
    for x, h in f((281, 196), (402, 196)):
        roller(k, x, h, 10, 7)
    for x, h in ws:
        wheel(k, x, h, 34.5, 4, 14, tyre=.17, hub=.3, bolts=8, dish=.8)
        for i in range(14):
            a = i * pi / 7
            k.disc(*at(x + 24 * cos(a), h + 24 * sin(a), 4), .9, INK, rim=0, ink=0)
    near()
    k.prism(f((470, 180), (470, 132), (560, 130), (664, 164), (664, 180)), 8, wide - 8)
    k.studs(*f((484, 172), (656, 172)), 14, 8)
    for x in (500, 516, 532, 548):
        k.line([at(*f((x, 131))[0], 26), at(*f((x, 131))[0], wide - 26)], 1.8, INK, 190)
    fender(k, f((106, 188), (122, 174), (150, 171), (700, 180), (703, 186)), -1, tw + 1)
    k.shade(6, *f((200, 172), (660, 178), (660, 184), (200, 178)), k=.4, blur=3)
    # exhaust silencer at the tail
    k.rod((*f((676, 156))[0], 60), (*f((676, 156))[0], 150), 9, col=RUST)
    k.ring(*f((676, 156))[0], 60, 9, RUST)
    # compartment with sloped walls
    k.flank(f((196, 174), (246, 106), (470, 106), (500, 178)), 3, .30, wide - 6)
    k.groove(12, *f((248, 140), (484, 140)))
    k.studs(*f((222, 168), (484, 172)), 18, 6)
    port(k, *f((262, 134))[0], *f((290, 120))[0], 16)
    cross(k, *f((372, 142))[0], 12, 10)
    k.prism(f((516, 178), (516, 160), (576, 160), (576, 178)), 0, 7, ink=.8)
    tools(k, 2, (*(p[0] for p in f((160, 0), (230, 0))), f((0, 167))[0][1], 1.7, WOOD), (*(p[0] for p in f((588, 0), (660, 0))), f((0, 170))[0][1], 1.7, STEEL))
    lamp(k, *f((140, 172))[0], 12)
    # open turret: far wall, gun, near wall, wire screens
    h0, h1 = f((0, 106))[0][1], f((0, 62))[0][1]
    x0, x1 = f((272, 0))[0][0], f((440, 0))[0][0]
    k.shade(20, *f((262, 108), (450, 108), (450, 116), (262, 116)), k=.5, blur=4)
    k.rod((*f((160, 62))[0], mid - 4), (*f((292, 72))[0], mid - 4), 1.7, 2.6, METAL)
    k.rod((*f((158, 62))[0], mid - 4), (*f((172, 63))[0], mid - 4), 2.8, 2.8, METAL)
    k.rod((*f((222, 72))[0], mid + 10), (*f((292, 77))[0], mid + 10), 2, 2, METAL)
    k.loft(octagon(x0, x1, mid, 60, .5, .5, .25), h0, octagon(x0 + 12, x1 - 12, mid, 48, .5, .5, .25), h1, lid=False)
    top = octagon(x0 + 12, x1 - 12, mid, 48, .5, .5, .25)
    k.plate([(x, h1, z) for x, z in top], mix(YELLOW, INK, .72), ink=.6)
    for t in np.linspace(.08, .92, 9):
        x = x0 + 12 + (x1 - x0 - 24) * t
        k.line([at(x, h1, mid - 40), at(x, h1, mid + 40)], .8, (150, 140, 112), 210)
    k.line([at(x0 + 14, h1, mid), at(x1 - 14, h1, mid)], 1.8, (150, 136, 100))
    k.prism([(x0 - 4, h0 + 8), (x0 + 4, h1 + 8), (x0 + 16, h1 + 8), (x0 + 14, h0 + 8)], mid - 15, mid + 12, ink=.9)
    k.groove(mid - 56, (x0 + 34, h0 + 5), (x0 + 38, h1 - 3))
    k.groove(mid - 56, (x1 - 34, h0 + 5), (x1 - 38, h1 - 3))
    port(k, x0 + 52, h0 + 14, x0 + 72, h0 + 22, mid - 55)
    return k.out()


def christie2(k, wide, tw, front, rear, wheels, tops, belly, nose):
    """Chassis of the Pz II Ausf. D / E: four large wheels without return rollers (plates marder-2, ii-7)."""
    (sx, sh), (ix, ih, ir) = front, rear
    c = [(sx, sh, 43), *[(x, h, 4) for x, h in tops], (ix, ih, ir + 4), (*wheels[-1], 39.5), (*wheels[0], 39.5)]
    near = running(k, c, wide, tw, belly, 5.5, 9.5, nose)
    sprocket(k, sx, sh, 43, 22, 3, wide=20, holes=11)
    k.ring(ix, ih, 14, ir, top=1.2, bot=.7)
    wheel(k, ix, ih, ir, 5, 14, tyre=.08, hub=.3, spokes=0, dish=.86)
    for i in range(10):
        a = i * pi / 5
        k.line([at(ix + 9 * cos(a), ih + 9 * sin(a), 5), at(ix + ir * .84 * cos(a), ih + ir * .84 * sin(a), 5)], 1.5, INK, 170)
    for x, h in wheels:
        wheel(k, x, h, 36.5, 4, 14, tyre=.15, hub=.24, dish=.86)
        for i in range(6):
            a = i * pi / 3 + .4
            k.rod((x + 10 * cos(a), h + 10 * sin(a), 4), (x + 25 * cos(a), h + 25 * sin(a), 4), 2.1, 1.3, ink=.6)
    near()


def marder2d():
    """7.62 cm Pak 36(r) on the Pz II Ausf. D chassis, Sd.Kfz. 132 (plate marder-2)."""
    f = plate(130, 580, .831)
    wide, tw = 230, 30
    k = rig(-112, 468, 304, 481, GREY)
    christie2(k, wide, tw, f((184, 508))[0], (*f((634, 512))[0], 27), f((286, 529), (372, 529), (458, 529), (543, 529)), f((340, 476), (560, 480)),
              f((170, 540), (142, 512), (150, 454), (680, 452), (676, 520), (630, 548)), f((160, 500), (150, 462), (176, 436), (262, 424), (262, 500)))
    line = f((156, 446), (176, 438), (250, 440), (470, 447), (680, 452), (686, 462))
    fender(k, line, -1, tw + 2)
    k.prism(f((258, 440), (258, 408), (300, 404), (330, 380), (330, 440)), 50, wide - 40)
    # far wall, then the high box
    k.prism(f((626, 448), (626, 356), (680, 364), (680, 452)), wide - 14, wide - 10, k=.8)
    z = 116
    k.rod((*f((343, 329))[0], z), (*f((450, 336))[0], z), 5.5)
    k.rod((*f((343, 329))[0], z), (*f((350, 329.5))[0], z), 6.8)
    k.flank(f((266, 440), (332, 344), (622, 352), (624, 449)), 2, .10, wide - 4)
    k.poly([at(x, h, 2.5 + h * .02) for x, h in f((274, 438), (337, 346), (350, 346), (288, 438))], k.paint, 1.3, 1.05, ink=.5)
    k.studs(*f((300, 444), (614, 446)), 20, 3)
    k.studs(*f((346, 350), (614, 356)), 16, 11)
    for x in (380, 468, 594):
        k.prism(f((x, 366), (x, 356), (x + 12, 356), (x + 12, 366)), 4, 10, ink=.6)
    cross(k, *f((474, 394))[0], 6, 15)
    k.prism(f((622, 449), (622, 352), (680, 363), (680, 452)), 6, 9, ink=.8)     # wire basket at the back
    b = f((628, 440), (628, 362), (674, 371), (674, 444))
    k.poly(k.on(5.5, *b), (92, 96, 100), 1, .8, ink=.6)
    for i in range(1, 12):
        t = i / 12
        lo, hi = mix(b[0], b[3], t), mix(b[1], b[2], t)
        k.line(k.on(5.5, lo, hi), .8, INK, 170)
        k.line(k.on(5.5, mix(b[0], b[1], t), mix(b[3], b[2], t)), .8, INK, 170)
    # gun, slightly raised, in its three-sided shield
    g = f((6, 284), (34, 285.5), (62, 287), (356, 304), (470, 309))
    k.rod((*g[2], z), (*g[3], z), 5.0, 7.6)
    k.rod((*g[1], z), (*g[2], z), 6.0, 6.0)
    brake(k, g[0][0], g[1][0], g[0][1], g[1][1], z, 10)
    k.rod((*g[3], z), (*g[4], z), 9.2, 9.6)
    k.prism(f((540, 346), (540, 306), (582, 312), (582, 342)), z - 12, z + 12, ink=.9, col=METAL)
    k.loft([(f((444, 0))[0][0], 46), (f((562, 0))[0][0], 30), (f((562, 0))[0][0], 196), (f((444, 0))[0][0], 184)], f((0, 346))[0][1],
           [(f((484, 0))[0][0], 58), (f((553, 0))[0][0], 44), (f((553, 0))[0][0], 184), (f((484, 0))[0][0], 172)], f((0, 271))[0][1], lid=False)
    k.plate([(*f((484, 271))[0], 58), (*f((553, 274))[0], 44), (*f((553, 274))[0], 184), (*f((484, 271))[0], 172)], mix(GREY, INK, .55), ink=.6)
    k.groove(42, *f((502, 344), (508, 274)))
    tools(k, 2, (*(p[0] for p in f((196, 0), (258, 0))), f((0, 434))[0][1], 1.8, WOOD))
    lamp(k, *f((194, 438))[0], 14)
    return k.out()


def sfl4a():
    """10.5 cm K 18 on Pz.Sfl. IVa (side drawing Pz-IV Sfl K18, Wikimedia Commons)."""
    f = plate(190, 382, .939)
    wide, tw = 286, 38
    k = rig(-170, 596, 306, 486, GREY)
    pz4_gear(k, f, wide, tw, (240, 306), (757, 320), (306, 359, 412, 466, 519, 573, 627, 679), 353, ((341, 284), (440, 284), (545, 284), (653, 287)),
             f((232, 344), (196, 312), (206, 268), (792, 262), (786, 330), (740, 360)), f((214, 300), (204, 276), (222, 254), (372, 240), (372, 300)))
    line = f((200, 268), (212, 253), (340, 249), (762, 252), (788, 268), (815, 291))
    fender(k, line, -1, tw + 2)
    k.shade(6, *f((350, 250), (770, 252), (770, 259), (350, 257)), k=.4, blur=3)
    # dummy cab on the far side, cab of the driver on the near side
    k.prism(f((362, 250), (372, 199), (440, 199), (440, 250)), wide - 80, wide - 10)
    k.prism(f((362, 250), (372, 199), (440, 199), (440, 250)), 10, 82)
    z = wide / 2
    # gun
    k.rod((*f((80, 179))[0], z), (*f((277, 180))[0], z), 8.8, 11)
    k.rod((*f((277, 180))[0], z), (*f((334, 180))[0], z), 13, 13.4)
    k.rod((*f((334, 180))[0], z), (*f((354, 180))[0], z), 14.6, 14.6)
    k.rod((*f((354, 179))[0], z), (*f((410, 179))[0], z), 17, 17.6)
    brake(k, f((16, 0))[0][0], f((82, 0))[0][0], f((0, 181))[0][1], f((0, 180))[0][1], z, 16.5)
    k.prism(f((390, 199), (402, 151), (446, 146), (446, 199)), z - 48, z + 48)
    # fighting compartment, open above and behind
    k.flank(f((425, 250), (447, 131), (533, 118), (752, 156), (767, 200), (764, 246)), 4, .17, wide - 8)
    top = [(533, 119), (750, 156)]
    a, b = f(*top)
    k.plate([(a[0], a[1], 34), (b[0], b[1], 27), (b[0], b[1], wide - 27), (a[0], a[1], wide - 34)], mix(GREY, INK, .55), ink=.8)
    k.groove(13, *f((430, 199), (766, 199)))
    k.seam([at(*f((519, 250))[0], 4), at(*f((519, 199))[0], 12), at(*f((533, 120))[0], 25)])
    k.studs(*f((438, 244), (756, 242)), 22, 4)
    port(k, *f((388, 222))[0], *f((414, 210))[0], 10)
    cross(k, *f((636, 172))[0], 16, 12)
    k.rod((*f((597, 128))[0], 60), (*f((597, 104))[0], 60), 1.6, col=METAL, ink=.7)
    k.prism(f((590, 106), (590, 100), (602, 100), (602, 106)), 54, 66, ink=.7)
    k.drum(f((488, 0))[0][0], 90, 8, f((0, 125))[0][1], f((0, 118))[0][1], ink=.8)
    tools(k, 3, (*(p[0] for p in f((440, 0), (512, 0))), f((0, 246))[0][1], 1.8, WOOD), (*(p[0] for p in f((530, 0), (640, 0))), f((0, 246))[0][1], 1.8, STEEL),
          (*(p[0] for p in f((656, 0), (740, 0))), f((0, 246))[0][1], 2, WOOD))
    k.prism(f((282, 249), (282, 238), (312, 238), (312, 249)), 6, 30, ink=.8)
    lamp(k, *f((256, 252))[0], 14)
    return k.out()


def pz4_gear(k, f, wide, tw, front, rear, wheels, wy, rollers, belly, nose):
    """Running gear of the Pz IV family: eight small wheels in pairs, four return rollers."""
    sx, sh = f(front)[0]
    ix, ih = f(rear)[0]
    ws = f(*[(x, wy) for x in wheels])
    rs = f(*rollers)
    r = 23.5
    c = [(sx, sh, 36), (rs[0][0], rs[0][1], 13.5), (rs[-1][0], rs[-1][1], 13.5), (ix, ih, 34), (ws[-1][0], ws[-1][1], r + 3), (ws[0][0], ws[0][1], r + 3)]
    near = running(k, c, wide, tw, belly, 6, 11.5, nose)
    sprocket(k, sx, sh, 36, 20, 4, wide=26, holes=8)
    wheel(k, ix, ih, 31, 6, 20, tyre=.1, spokes=9, hub=.24)
    for x, h in rs:
        roller(k, x, h, 11, 8)
    for a, b in zip(ws[::2], ws[1::2]):
        m = (a[0] + b[0]) / 2
        k.prism([(m - 14, a[1] + 14), (m - 12, a[1] + 34), (m + 12, a[1] + 34), (m + 14, a[1] + 14)], 16, 34, ink=.8)
        k.rod((m - 10, a[1] + 30, 14), (m + 10, a[1] + 30, 14), 3)
    for x, h in ws:
        wheel(k, x, h, r, 4, 20, tyre=.26, hub=.34, bolts=8, dish=.8)
    near()


def pz3_gear(k, f, wide, tw, front, rear, wheels, wy, rollers, belly, nose):
    """Running gear of the Pz III family: six wheels on torsion bars, three return rollers."""
    sx, sh = f(front)[0]
    ix, ih = f(rear)[0]
    ws = f(*[(x, wy) for x in wheels])
    rs = f(*rollers)
    r = 26
    c = [(sx, sh, 40), (rs[0][0], rs[0][1], 16), (rs[-1][0], rs[-1][1], 16), (ix, ih, 38), (ws[-1][0], ws[-1][1], r + 3), (ws[0][0], ws[0][1], r + 3)]
    near = running(k, c, wide, tw, belly, 6, 11.5, nose)
    sprocket(k, sx, sh, 40, 21, 4, wide=26, holes=6)
    for i in range(6):                              # openings of the late sprocket
        a = i * pi / 3 + .5
        k.disc(*at(sx + 22 * cos(a), sh + 22 * sin(a), 4), 5.2, (34, 34, 33), rim=.3, ink=.5)
    wheel(k, ix, ih, 34, 6, 20, tyre=.12, spokes=8, hub=.24)
    for x, h in rs:
        roller(k, x, h, 14.5, 8)
    for x, h in ws:
        wheel(k, x, h, r, 4, 24, tyre=.27, hub=.3, bolts=6, dish=.84)
        for i in range(6):
            a = i * pi / 3
            k.disc(*at(x + 12.6 * cos(a), h + 12.6 * sin(a), 4), 2.2, (34, 34, 33), rim=0, ink=.3)
    near()


def sig33b():
    """15 cm sIG 33 in the box-shaped compartment on the StuG III chassis (chassis: plate stug-3; upper part from a
    photograph of the Kubinka vehicle, 5.4 m long and 2.3 m high)."""
    f = plate(2, 482, .905)
    wide, tw = 292, 38
    k = rig(-6, 556, 296, 513, GREY)
    pz3_gear(k, f, wide, tw, (57, 413), (523, 404), (150, 211, 273, 335, 396, 457), 452, ((163, 376), (300, 374), (409, 376)),
             f((50, 452), (8, 420), (14, 352), (590, 350), (584, 420), (540, 456)), f((22, 410), (12, 376), (30, 350), (172, 336), (172, 410)))
    line = f((4, 362), (28, 348), (60, 344), (560, 344), (588, 352), (600, 376))
    fender(k, line, -1, tw + 2)
    # engine deck
    k.prism(f((396, 344), (400, 306), (540, 318), (572, 344)), 14, wide - 14)
    k.prism(f((430, 312), (434, 300), (470, 302), (474, 316)), 60, 130, ink=.9)
    k.prism(f((430, 312), (434, 300), (470, 302), (474, 316)), 162, 232, ink=.9)
    k.shade(6, *f((180, 344), (570, 344), (570, 352), (180, 352)), k=.4, blur=3)
    # howitzer, right of the middle
    z = 176
    h = f((0, 268))[0][1]
    k.rod((f((92, 0))[0][0], h - 17, z), (f((200, 0))[0][0], h - 17, z), 7.5)
    k.prism([(f((86, 0))[0][0], h - 27), (f((86, 0))[0][0], h - 16), (f((104, 0))[0][0], h - 14), (f((104, 0))[0][0], h - 27)], z - 13, z + 13, ink=.9)
    k.rod((f((78, 0))[0][0], h, z), (f((200, 0))[0][0], h, z), 11.4, 12.4)
    k.rod((f((76, 0))[0][0], h, z), (f((86, 0))[0][0], h, z), 12.6, 12.6)
    # driver's front, then the box
    k.prism(f((150, 344), (166, 306), (200, 306), (200, 344)), 14, 92)
    port(k, *f((168, 326))[0], *f((184, 315))[0], 14)
    k.flank(f((182, 344), (190, 226), (392, 230), (408, 344)), 3, .13, wide - 6)
    k.prism([(x - 7, y) for x, y in f((184, 330), (192, 216), (206, 216), (200, 330))], z - 34, z + 34, ink=.9)
    k.groove(12, *f((226, 340), (230, 230)))
    for x in (242, 276, 310, 344, 378):
        for y, d in ((252, 13), (290, 9), (330, 5)):
            k.ring(*f((x, y))[0], d, 1.7, ink=.5)
    cross(k, *f((330, 268))[0], 10, 12)
    k.groove(4, *f((196, 338), (402, 338)))
    k.drum(f((300, 0))[0][0], 90, 26, f((0, 229))[0][1], f((0, 224))[0][1])
    k.rod((*f((262, 226))[0], 70), (*f((262, 206))[0], 70), 2.2, col=METAL, ink=.7)
    tools(k, 4, (*(p[0] for p in f((420, 0), (520, 0))), f((0, 338))[0][1], 2, WOOD), (*(p[0] for p in f((432, 0), (500, 0))), f((0, 331))[0][1], 1.7, STEEL))
    k.prism(f((526, 344), (526, 326), (560, 326), (560, 344)), 2, 24, ink=.8)
    lamp(k, *f((78, 344))[0], 24)
    return k.out()


# ---------------------------------------------------------------- group 2: flame throwers

def nozzle(k, x0, h0, x1, h1, z, r=2.4, col=METAL):
    """Flame pipe with its widened mouth and the small ignition pipe below."""
    k.rod((x0, h0, z), (x1, h1, z), r, r * 1.15, col)
    k.rod((x0 - 1, h0, z), (x0 + r * 3, h0 + (h1 - h0) * .1, z), r * 1.55, r * 1.55, col, ink=.8)
    k.rod((x0 + r * 2.5, h0 - r * 2, z - 1), (x1, h1 - r * 2, z - 1), r * .5, r * .5, col, ink=.6)


def sdkfz251_16():
    """Sd.Kfz. 251/16 on the Ausf. C hull (plate h251-1), a flame pipe with its shield on each side wall."""
    f = plate(8, 563, .737)
    wide, tw = 210, 28
    k = rig(-6, 586, 236, 500, camo(500, 42))
    ws = f((338, 505), (392, 507), (443, 505), (494, 507), (545, 505), (597, 507), (650, 503))
    sx, sh = f((243, 499))[0]
    c = [(sx, sh, 31), *[(x, h, 4) for x, h in f((330, 466), (640, 462))], (*ws[-1], 34), (*ws[-2], 34), (*ws[0], 34)]
    near = running(k, c, wide, tw, f((60, 500), (40, 452), (60, 420), (740, 430), (730, 478), (600, 520)), 5.5, 10)
    wx, wh = f((84, 502))[0]
    wheel(k, wx, wh, 44, wide - 24, 16, tyre=.36, hub=.3)
    # bonnet, front wheel under its mudguard
    k.prism(f((20, 452), (16, 412), (28, 398), (64, 392), (240, 371), (320, 356), (320, 440), (200, 440)), 36, wide - 36)
    k.groove(36, *f((66, 396), (66, 440)))
    k.groove(36, *f((104, 392), (104, 432), (232, 424), (232, 376)))
    k.poly(k.on(35, *f((112, 424), (112, 402), (146, 398), (146, 421))), k.paint, .8, .7, ink=.6)
    for i in range(4):
        k.line(k.on(34, *f((114, 419 - i * 5), (144, 416 - i * 5))), 1.3, INK, 190)
    sprocket(k, sx, sh, 30, 12, 4, wide=18, holes=8)
    for i in (1, 3, 5):
        wheel(k, *ws[i], 31, 15, 10, tyre=.16, hub=.24, dish=.86)
    for i in (0, 2, 4, 6):
        wheel(k, *ws[i], 31, 3, 10, tyre=.16, hub=.24, dish=.86)
        for j in range(8):
            a = j * pi / 4 + .2
            k.disc(*at(ws[i][0] + 16.5 * cos(a), ws[i][1] + 16.5 * sin(a), 3), 2.9, (36, 35, 33), rim=.2, ink=.4)
    near()
    # body: lower wall falls away, upper wall leans inwards from the crease
    k.poly(k.on(4, *f((205, 446), (296, 382), (792, 371), (736, 476), (700, 470), (690, 442), (220, 440))), k.paint, .82, .62)
    fender(k, f((196, 462), (214, 436), (390, 440), (398, 436), (694, 436), (724, 458)), 0, 20)
    k.prism(f((416, 434), (416, 390), (694, 386), (694, 434)), 0, 12)
    for x in (520, 604):
        k.groove(0, *f((x, 390), (x, 432)))
    for x in (452, 486, 548, 576, 634, 664):
        k.poly(k.on(-.5, *f((x, 398), (x, 394), (x + 8, 394), (x + 8, 398))), k.paint, 1.3, .9, ink=.5)
    k.poly([at(x, h, 3) for x, h in f((88, 438), (240, 371), (296, 380), (205, 446), (150, 452))][:0] or k.on(36, *f((232, 440), (232, 374), (296, 362), (296, 440))), k.paint, .95, .75, ink=.5)
    k.flank(f((294, 382), (334, 321), (390, 317), (748, 315), (793, 370)), 2, .30, wide - 4)
    a, b = f((392, 318), (744, 316))
    k.plate([(a[0], a[1], 24), (b[0], b[1], 24), (b[0], b[1], wide - 24), (a[0], a[1], wide - 24)], (52, 48, 40), ink=.7)
    k.groove(10, *f((390, 380), (390, 322)))
    k.groove(10, *f((690, 378), (690, 320)))
    port(k, *f((336, 346))[0], *f((380, 330))[0], 12)
    cross(k, *f((640, 351))[0], 9, 9)
    # front mudguard and wheel
    wheel(k, wx, wh, 44, 8, 18, tyre=.36, hub=.3, bolts=8, dish=.8)
    fender(k, f((26, 462), (36, 440), (54, 428), (112, 424), (142, 436), (164, 462)), 4, 36)
    k.rod((*f((60, 428))[0], 12), (*f((60, 372))[0], 12), 1, col=METAL, ink=.6)
    lamp(k, *f((38, 420))[0], 20)
    # machine gun behind its shield
    m = wide / 2
    k.rod((*f((292, 294))[0], m), (*f((372, 296))[0], m), 1.4, 1.6, METAL)
    k.rod((*f((326, 295))[0], m), (*f((430, 297))[0], m), 2.6, 2.6, METAL)
    k.prism(f((352, 318), (374, 280), (384, 280), (372, 318)), m - 26, m + 26, ink=.9)
    # flame pipes in their shields, one on each wall
    for z, x in ((wide - 26, 470), (22, 540)):
        k.rod((*f((x + 20, 318))[0], z), (*f((x + 20, 296))[0], z), 2.4, col=METAL, ink=.7)
        nozzle(k, *f((x - 70, 289))[0], *f((x + 46, 295))[0], z, 2.3)
        k.prism(f((x - 14, 317), (x - 2, 273), (x + 8, 273), (x + 4, 317)), z - 15, z + 15, ink=.9)
        k.line([at(*f((x + 46, 295))[0], z), at(*f((x + 64, 306))[0], z), at(*f((x + 70, 318))[0], z)], 2.2, (40, 40, 38))
    # flame oil tanks inside, rear plate
    k.rod((*f((600, 312))[0], 60), (*f((600, 312))[0], 150), 8, col=METAL, ink=.7)
    k.rod((*f((650, 312))[0], 60), (*f((650, 312))[0], 150), 8, col=METAL, ink=.7)
    k.poly([at(*q) for q in ((*f((392, 319))[0], 22), (*f((744, 317))[0], 22), (*f((744, 312))[0], 22), (*f((392, 314))[0], 22))], k.paint, 1.25, 1, ink=.5)
    return k.out()


def flamingo():
    """Flammpanzer II on the Pz II Ausf. D / E (plate ii-7): two small spray heads on the front mudguards."""
    f = plate(2, 262, .8235)
    wide, tw = 230, 30
    m = wide / 2
    k = rig(-8, 498, 262, 501, GREY)
    ws = f((158, 202), (253, 202), (348, 202), (444, 202))
    ws = [(x, 43) for x, _ in ws]
    christie2(k, wide, tw, f((66, 176))[0], (*f((541, 184))[0], 31), ws, f((190, 146), (470, 146)),
              f((60, 220), (20, 190), (24, 124), (586, 122), (580, 190), (530, 226)), f((40, 168), (24, 130), (52, 108), (128, 96), (128, 168)))
    line = f((4, 142), (18, 118), (52, 106), (110, 111), (562, 111), (596, 164))
    fender(k, line, -1, tw + 2)
    k.shade(4, *f((120, 110), (560, 110), (560, 117), (120, 117)), k=.4, blur=3)
    # spray heads, the far one first
    for z in (wide - 24, 20):
        x, h = f((98, 0))[0][0], f((0, 108))[0][1]
        k.drum(x, z, 15, h - 2, h + 6, ink=.9)
        k.cast([(h + 5, x - 15, x + 16, 13), (h + 14, x - 16, x + 17, 14), (h + 25, x - 13, x + 15, 12), (h + 28, x - 8, x + 11, 8)], z, p=3)
        nozzle(k, x - 42, h + 16, x - 14, h + 16, z, 2.8)
    # engine deck, body, smoke dischargers and flame oil tank
    k.prism(f((350, 111), (352, 76), (470, 80), (560, 92), (566, 111)), 8, wide - 8)
    for x in (480, 498, 516, 534):
        (u, v), = f((x, 80 + (x - 470) * .13))
        k.line([at(u, v, 34), at(u, v, wide - 34)], 1.8, INK, 190)
    k.prism(f((126, 111), (146, 62), (352, 62), (368, 111)), 6, wide - 6)
    k.studs(*f((142, 105), (358, 105)), 18, 6)
    k.studs(*f((156, 68), (346, 68)), 16, 6)
    k.groove(6, *f((236, 63), (236, 110)))
    port(k, *f((166, 92))[0], *f((196, 80))[0], 6)
    cross(k, *f((330, 90))[0], 5, 9)
    k.prism(f((380, 111), (380, 90), (470, 90), (470, 111)), 0, 9)
    k.groove(0, *f((424, 91), (424, 110)))
    for x in (392, 414, 436):
        k.rod((*f((x, 66))[0], 20), (*f((x + 22, 84))[0], 20), 4.6, ink=.8)
        k.ring(*f((x, 66))[0], 20, 4.4, (40, 40, 40), ink=.5)
    # small turret with the machine gun, flat hatch
    h0, h1 = f((0, 62))[0][1], f((0, 14))[0][1]
    x0, x1 = f((184, 0))[0][0], f((352, 0))[0][0]
    k.shade(6, *f((180, 65), (354, 65), (354, 71), (180, 71)), k=.5, blur=4)
    k.rod((*f((126, 36))[0], m), (*f((196, 38))[0], m), 1.7, 2.1, METAL)
    k.rod((*f((152, 37))[0], m), (*f((200, 38))[0], m), 3, 3.2, METAL)
    k.loft(octagon(x0, x1, m, 56, .55, .55, .24), h0, octagon(x0 + 30, x1 - 7, m, 42, .6, .6, .22), h1)
    k.cast([(h0 + 8, x0 + 1, x0 + 22, 10), (h0 + 19, x0, x0 + 26, 13), (h0 + 30, x0 + 9, x0 + 30, 10)], m, p=2.4)
    port(k, x0 + 66, h0 + 14, x0 + 90, h0 + 24, m - 53)
    k.drum((x0 + x1) / 2 + 20, m, 19, h1, h1 + 4)
    k.studs((x0 + 44, h0 + 4), (x1 - 34, h0 + 4), 8, m - 57)
    lamp(k, *f((56, 108))[0], tw + 14)
    return k.out()


def pz3_flame():
    """Pz III (Fl) on the Ausf. M (plate iii-14): thick flame tube in place of the gun, skirts on the hull."""
    f = plate(90, 548, 1.057)
    wide, tw = 292, 40
    m = wide / 2
    k = rig(-6, 590, 306, 502, camo(502, 46, green=.24, brown=.10))
    pz3_gear(k, f, wide, tw, (138, 477), (553, 474), (215, 271, 327, 383, 439, 494), 521, ((228, 444), (346, 442), (446, 443)),
             f((130, 520), (94, 482), (100, 424), (604, 426), (600, 486), (556, 524)), f((108, 478), (96, 446), (116, 418), (230, 404), (230, 478)))
    line = f((90, 456), (112, 428), (150, 424), (560, 424), (606, 440), (612, 456))
    fender(k, line, -1, tw + 2)
    k.shade(6, *f((160, 423), (570, 423), (570, 430), (160, 430)), k=.4, blur=3)
    # wading silencer at the tail
    k.rod((*f((622, 424))[0], 90), (*f((622, 424))[0], 210), 11, col=RUST)
    k.ring(*f((622, 424))[0], 90, 11, RUST)
    k.line([at(*q, 88) for q in f((604, 462), (622, 466), (630, 448), (622, 428))], 6, INK)
    k.line([at(*q, 88) for q in f((604, 462), (622, 466), (630, 448), (622, 428))], 4, RUST)
    # hull
    k.prism(f((520, 424), (524, 392), (572, 398), (606, 420), (606, 428)), 12, wide - 12)
    k.prism(f((206, 424), (228, 389), (528, 389), (540, 424)), 6, wide - 6)
    for x in (452, 480, 508):
        k.prism(f((x, 390), (x + 2, 382), (x + 20, 382), (x + 22, 390)), 60, wide - 60, ink=.8)
    port(k, *f((240, 412))[0], *f((262, 400))[0], 6)
    # turret with its flame tube
    h0, h1 = f((0, 386))[0][1], f((0, 336))[0][1]
    x0, x1 = f((252, 0))[0][0], f((432, 0))[0][0]
    k.shade(6, *f((250, 389), (500, 389), (500, 396), (250, 396)), k=.5, blur=5)
    k.prism(f((424, 382), (426, 342), (490, 346), (490, 380)), m - 46, m + 46)
    k.rod((*f((132, 366))[0], m), (*f((206, 366))[0], m), 6.2, 6.6)
    k.rod((*f((130, 366))[0], m), (*f((142, 366))[0], m), 7.6, 7.6)
    k.rod((*f((184, 366))[0], m), (*f((236, 366))[0], m), 9.6, 9.8)
    k.rod((*f((206, 372))[0], m + 24), (*f((246, 372))[0], m + 24), 2, 2.2, METAL)
    k.loft(octagon(x0, x1, m, 74, .64, .72, .24), h0, octagon(x0 + 12, x1 - 4, m, 60, .66, .72, .24), h1)
    k.cast([(h0 + 3, x0 - 9, x0 + 18, 40), (h0 + 16, x0 - 17, x0 + 20, 44), (h0 + 34, x0 - 15, x0 + 22, 44), (h0 + 46, x0 - 2, x0 + 24, 38)], m, p=3.6)
    xc = f((384, 0))[0][0]
    k.drum(xc, m + 6, 33, h1 - 2, h1 + 20)
    for i in range(3):
        k.line([at(xc - 26 + i * 22, h1 + 9, m - 27 + abs(i - 1) * 6), at(xc - 14 + i * 22, h1 + 9, m - 27 + abs(i - 1) * 6)], 2.6, INK)
    k.drum(xc, m + 6, 30, h1 + 20, h1 + 25)
    port(k, *f((300, 366))[0], *f((322, 354))[0], m - 70)
    # skirts: four hull plates on their rail
    edge = f((160, 420), (248, 400), (346, 398), (440, 398), (536, 398))
    foot = f((160, 494), (250, 496), (346, 497), (440, 497), (536, 496))
    for i in range(4):
        a, b, c, d = edge[i], edge[i + 1], foot[i + 1], foot[i]
        if i == 0:
            q = [a, (a[0] + 34, b[1]), b, c, (d[0] + 6, d[1]), (a[0], d[1] + 14)]
        else:
            q = [(a[0] + 1.5, a[1]), b, c, (d[0] + 1.5, d[1])]
        k.poly(k.on(-9, *q), k.paint, 1.1, .86)
        x = (a[0] + b[0]) / 2
        k.poly(k.on(-10, (x - 6, a[1] - 36 + (12 if i == 0 else 0)), (x - 6, a[1] - 30 + (12 if i == 0 else 0)), (x + 6, a[1] - 30 + (12 if i == 0 else 0)), (x + 6, a[1] - 36 + (12 if i == 0 else 0))), k.paint, .8, .6, ink=.6)
    for x, h in edge[1:]:
        k.prism([(x - 4, h - 10), (x - 4, h + 3), (x + 4, h + 3), (x + 4, h - 10)], -12, -8, ink=.6)
    cross(k, *f((394, 444))[0], -10, 13)
    return k.out()


def hetzer_flame():
    """Flammpanzer 38(t): Hetzer (plate hetzer-1) with a short flame tube instead of the 7.5 cm gun."""
    f = plate(187, 255, .85)
    wide, tw = 263, 35
    k = rig(-62, 494, 258, 503, camo(503, 42))
    ws = [(x, 44.5) for x, _ in f((306, 0), (415, 0), (527, 0), (636, 0))]
    sx, sh = f((236, 172))[0]
    ix, ih = f((713, 186))[0]
    c = [(sx, sh, 35), (*f((300, 143))[0], 4), (*f((620, 141))[0], 4), (ix, ih, 31), (*ws[-1], 43.5), (*ws[0], 43.5)]
    near = running(k, c, wide, tw, f((236, 206), (196, 176), (196, 128), (756, 124), (752, 186), (700, 220)), 6, 10.5,
                   f((214, 176), (192, 134), (206, 122), (280, 116), (280, 176)))
    sprocket(k, sx, sh, 35, 19, 3, wide=24, holes=8)
    sprocket(k, ix, ih, 27, 19, 4, wide=22, holes=12)
    for i in range(10):
        a = i * pi / 5
        k.disc(*at(ix + 17 * cos(a), ih + 17 * sin(a), 4), 2.8, (36, 35, 33), rim=.2, ink=.4)
    roller(k, *f((468, 154))[0], 10, 8)
    for x, h in ws:
        wheel(k, x, h, 40.5, 4, 18, tyre=.15, hub=.26, bolts=10, dish=.82)
        for i in range(16):
            a = i * pi / 8
            k.disc(*at(x + 30 * cos(a), h + 30 * sin(a), 4), 1.1, INK, rim=0, ink=0)
    near()
    fender(k, f((188, 136), (196, 124), (262, 119), (690, 118), (752, 118), (758, 130)), -1, tw + 2)
    k.shade(4, *f((250, 118), (740, 118), (740, 124), (250, 124)), k=.4, blur=3)
    # sloped body
    k.flank(f((236, 118), (386, 39), (546, 38), (722, 98), (740, 118)), 4, .62, wide - 8)
    k.seam([at(*f((546, 40))[0], 46), at(*f((590, 118))[0], 4)])
    a, b = f((580, 50), (706, 93))
    for t in (.2, .4, .6, .8):
        x, h = mix(a, b, t)
        k.line([at(x, h, 60), at(x, h, wide - 60)], 1.8, INK, 190)
    # silencer on the engine deck, stowage box at the rear
    k.rod((*f((640, 66))[0], 70), (*f((716, 92))[0], 70), 8, col=RUST)
    k.prism(f((672, 118), (672, 99), (728, 99), (728, 118)), 2, 30, ink=.9)
    # mounting with the flame tube, right of the middle
    z = 158
    k.cast([(f((0, 112))[0][1], f((214, 0))[0][0], f((300, 0))[0][0], 26), (f((0, 98))[0][1], f((205, 0))[0][0], f((320, 0))[0][0], 31),
            (f((0, 80))[0][1], f((212, 0))[0][0], f((330, 0))[0][0], 30), (f((0, 66))[0][1], f((244, 0))[0][0], f((334, 0))[0][0], 22)], z, p=2.8, taper=.35)
    y = f((0, 91))[0][1]
    k.rod((f((158, 0))[0][0], y, z), (f((222, 0))[0][0], y, z), 5.4, 6.2)
    k.rod((f((186, 0))[0][0], y, z), (f((222, 0))[0][0], y, z), 7.6, 8.6)
    nozzle(k, f((132, 0))[0][0], y, f((160, 0))[0][0], y, z, 2.8)
    # remote machine gun, periscopes, hatch
    x, h = f((476, 38))[0]
    k.prism([(x - 14, h), (x - 4, h + 20), (x + 6, h + 20), (x + 2, h)], 82, 110, ink=.9)
    k.rod((x - 54, h + 12, 96), (x + 8, h + 12, 96), 1.5, 1.8, METAL)
    k.rod((x - 22, h + 12, 96), (x + 12, h + 12, 96), 2.6, 2.6, METAL)
    k.prism([(x - 62, h), (x - 62, h + 5), (x - 34, h + 5), (x - 34, h)], 70, 100, ink=.8)
    k.prism([(x + 26, h), (x + 26, h + 4), (x + 62, h + 3), (x + 62, h)], 84, 130, ink=.8)
    port(k, *f((336, 82))[0], *f((354, 74))[0], 30)
    # skirts
    for a, b in ((268, 386), (389, 520), (523, 656)):
        q = f((a, 117), (b, 117), (b, 153), (a, 153)) if a > 300 else f((a, 117), (b, 117), (b, 153), (a + 14, 153), (a - 4, 130))
        k.poly(k.on(-7, *q), k.paint, 1.12, .84)
        k.studs((q[0][0] + 6, q[0][1] - 4), (q[1][0] - 6, q[1][1] - 4), 6, -8)
    cross(k, *f((440, 88))[0], 21, 10)
    lamp(k, *f((246, 119))[0], 12)
    return k.out()


def ot133():
    """OT-133: T-26 of 1939 with the conical turret (plate t26-1), short flame tube instead of the gun."""
    f = plate(160, 296, .80)
    wide, tw = 244, 26
    m = wide / 2 + 14
    k = rig(-6, 470, 268, 505, RUSSIAN)
    sx, sh = f((208, 198))[0]
    ix, ih = f((679, 229))[0]
    rs = f((291, 186), (393, 192), (487, 197), (588, 202))
    xs = [270, 320, 372, 422, 466, 516, 566, 614]
    ws = [(x, 19) for x, _ in f(*[(x, 0) for x in xs])]
    c = [(sx, sh, 34), (rs[0][0], rs[0][1], 14), (rs[-1][0], rs[-1][1], 14), (ix, ih, 32), (*ws[-1], 17), (*ws[0], 17)]
    near = running(k, c, wide, tw, f((230, 250), (180, 220), (178, 158), (724, 176), (716, 230), (640, 256)), 5, 9,
                   f((190, 214), (176, 172), (192, 148), (336, 150), (336, 214)))
    sprocket(k, sx, sh, 34, 20, 3, wide=18, holes=8)
    wheel(k, ix, ih, 29, 5, 14, tyre=.1, spokes=8, hub=.24)
    for x, h in rs:
        roller(k, x, h, 11.5, 6)
    for x, h in ws:
        wheel(k, x, h, 14.5, 5, 14, tyre=.24, hub=.34, bolts=5, dish=.8)
    for a in (0, 4):                                # two bogies of four wheels with quarter springs
        w = ws[a:a + 4]
        c0 = (w[1][0] + w[2][0]) / 2
        for u, v in ((w[0], w[1]), (w[2], w[3])):
            q = (u[0] + v[0]) / 2
            k.poly(k.on(3, (u[0], 14), (u[0] - 2, 22), (q - 6, 30), (q + 6, 30), (v[0] + 2, 22), (v[0], 14), (q, 21)), k.paint, 1.15, .8, ink=.8)
            k.ring(q, 26, 2, 3.4, top=1.3, bot=.8, ink=.6)
        k.poly(k.on(1, (c0 - 46, 24), (c0 - 40, 34), (c0 - 10, 52), (c0 + 10, 52), (c0 + 40, 34), (c0 + 46, 24), (c0 + 34, 24), (c0, 34), (c0 - 34, 24)), k.paint, 1.2, .8)
        for s in (-1, 1):
            for j in range(3):
                k.line(k.on(0, (c0 + s * 6, 46 - j * 4), (c0 + s * (38 - j * 4), 30 - j * 2)), 1.1, INK, 170)
        k.ring(c0, 46, 0, 8, top=1.3, bot=.75)
        k.ring(c0, 46, -.5, 3.4, ink=.6)
    near()
    fender(k, f((166, 164), (180, 150), (216, 145), (330, 158), (530, 160), (704, 172), (740, 194)), -1, tw + 2)
    k.shade(6, *f((320, 159), (690, 170), (690, 177), (320, 166)), k=.4, blur=3)
    # hull, engine deck, flame oil tank beside the turret
    k.prism(f((520, 162), (520, 134), (612, 148), (700, 168)), 10, wide - 10)
    k.prism(f((612, 160), (612, 146), (656, 150), (656, 166)), 40, wide - 40, ink=.9)
    for x in (538, 554, 570, 586):
        (u, v), = f((x, 134 + (x - 520) * .152))
        k.line([at(u, v, 40), at(u, v, wide - 40)], 1.8, INK, 190)
    k.prism(f((326, 160), (350, 113), (524, 113), (524, 162)), 8, wide - 8)
    k.studs(*f((342, 154), (516, 156)), 14, 8)
    port(k, *f((364, 138))[0], *f((386, 128))[0], 8)
    k.prism(f((392, 113), (392, 100), (520, 100), (520, 113)), 16, 74, ink=.9)
    k.drum(*[f((430, 0))[0][0], 46], 8, f((0, 100))[0][1], f((0, 96))[0][1], ink=.7)
    k.drum(*[f((486, 0))[0][0], 46], 8, f((0, 100))[0][1], f((0, 96))[0][1], ink=.7)
    # conical turret
    h0, h1 = f((0, 107))[0][1], f((0, 38))[0][1]
    x0, x1 = f((352, 0))[0][0], f((580, 0))[0][0]
    y = h0 + 25
    k.rod((x0 - 40, y, m), (x0 + 8, y, m), 5.6, 6.4)
    k.rod((x0 - 18, y, m), (x0 + 10, y, m), 8.4, 9)
    nozzle(k, x0 - 58, y, x0 - 38, y, m, 2.8)
    k.loft(octagon(x0 + 4, x1, m, 70, .5, .42, .26), h0, octagon(x0 + 30, x1 - 10, m, 54, .5, .46, .26), h1)
    k.cast([(h0 + 6, x0 - 2, x0 + 26, 25), (h0 + 24, x0 - 8, x0 + 30, 29), (h0 + 42, x0 + 4, x0 + 36, 25)], m, p=3)
    k.drum(x0 + 78, m - 20, 14, h1, h1 + 4, ink=.9)
    k.drum(x0 + 78, m + 24, 14, h1, h1 + 4, ink=.9)
    k.drum(x0 + 52, m - 6, 5, h1, h1 + 12, r1=4, ink=.8)
    k.line(k.on(m - 63, (x0 + 78, h0 + 32), (x0 + 96, h0 + 32)), 2, INK)
    k.ring(x0 + 88, h0 + 20, m - 66, 3, ink=.7)
    k.rod((x0 + 60, h0 + 12, m - 70), (x0 + 120, h0 + 12, m - 70), 1.3, ink=.6)
    # tools
    tools(k, 6, (*(p[0] for p in f((226, 0), (312, 0))), f((0, 150))[0][1], 1.8, WOOD), (*(p[0] for p in f((548, 0), (640, 0))), f((0, 160))[0][1], 1.8, STEEL))
    lamp(k, *f((318, 150))[0], 40)
    return k.out()


def ot34():
    """OT-34: T-34 of 1942 with the angular turret (plate t34-1), ATO-41 flame thrower in place of the bow gun."""
    f = plate(125, 626, .911)
    wide, tw = 300, 50
    m = wide / 2
    k = rig(-48, 600, 292, 506, RUSSIAN)
    ws = [(x, 46) for x, _ in f((251, 0), (351, 0), (462, 0), (557, 0), (652, 0))]
    ix, ih = f((175, 561))[0]
    sx, sh = f((732, 564))[0]
    c = [(ix, ih, 29), (*ws[0], 45), (*ws[-1], 45), (sx, sh, 35), (*ws[-1], 45), (*ws[0], 45)]
    c = [(ix, ih, 29), (*f((250, 536))[0], 5), (*f((655, 536))[0], 5), (sx, sh, 35), (*ws[-1], 45), (*ws[0], 45)]
    near = running(k, c, wide, tw, f((190, 590), (150, 556), (160, 512), (764, 512), (756, 560), (700, 600)), 6, 15,
                   f((176, 560), (142, 540), (170, 512), (222, 506), (222, 560)))
    wheel(k, ix, ih, 25.5, 6, 30, tyre=.12, hub=.3, dish=.84)
    wheel(k, sx, sh, 32, 6, 30, tyre=.1, hub=.28, dish=.86)
    for (x, h), r, n, q, s in [((ix, ih), 15, 8, 0, 2.6), ((sx, sh), 19, 7, .3, 4)]:
        for i in range(n):
            a = i * 2 * pi / n + q
            k.disc(*at(x + r * cos(a), h + r * sin(a), 6), s, (34, 34, 33), rim=.2, ink=.4)
    for x, h in ws:
        wheel(k, x, h, 41, 5, 36, tyre=.12, hub=.24, bolts=8, dish=.88)
        for i in range(12):
            a = i * pi / 6
            k.line([at(x + 12 * cos(a), h + 12 * sin(a), 5), at(x + 30 * cos(a), h + 30 * sin(a), 5)], 1.6, INK, 120)
            b = a + pi / 12
            k.disc(*at(x + 27 * cos(b), h + 27 * sin(b), 5), 3.1, (34, 34, 33), rim=.2, ink=.4)
    near()
    # sloped upper hull over the mudguards
    fender(k, f((128, 552), (140, 526), (170, 513), (222, 510), (724, 508), (772, 514)), -1, tw + 6)
    k.shade(8, *f((216, 509), (740, 508), (740, 514), (216, 515)), k=.4, blur=3)
    k.flank(f((206, 510), (300, 471), (560, 462), (700, 470), (764, 510)), 6, .78, wide - 12)
    # flame thrower in the bow, driver's hatch
    z = 194
    x, h = f((262, 482))[0]
    k.cast([(h - 13, x - 8, x + 22, 14), (h - 2, x - 13, x + 26, 17), (h + 11, x - 6, x + 28, 15)], z, p=2.5)
    k.rod((x - 34, h - 2, z), (x - 8, h - 2, z), 4.6, 5.4)
    nozzle(k, x - 48, h - 2, x - 32, h - 2, z, 2.6)
    k.prism([(x - 6, h - 10), (x + 20, h + 14), (x + 40, h + 16), (x + 40, h - 2)], 84, 138, ink=.9)
    # drums, grilles, tools
    a, b = f((602, 482), (694, 482))
    k.rod((a[0], a[1], 22), (b[0], b[1], 22), 15.5, 15.5)
    k.ring(b[0], b[1], 22, 15.2, ink=.7)
    for t in (.14, .5, .86):
        x = a[0] + (b[0] - a[0]) * t
        k.rod((x - 1.4, a[1], 22), (x + 1.4, a[1], 22), 16.6, 16.6, ink=.7)
    k.prism(f((520, 464), (524, 454), (590, 454), (596, 466)), 78, wide - 78, ink=.9)
    tools(k, 14, (*(p[0] for p in f((254, 0), (380, 0))), f((0, 500))[0][1], 2.2, WOOD))
    k.prism(f((400, 508), (400, 494), (470, 494), (470, 508)), 4, 24, ink=.8)
    # turret with the 76 mm gun
    h0, h1 = f((0, 467))[0][1], f((0, 389))[0][1]
    x0, x1 = f((292, 0))[0][0], f((512, 0))[0][0]
    k.shade(60, *f((292, 470), (514, 466), (514, 474), (292, 478)), k=.5, blur=5)
    k.loft(octagon(x0, x1, m, 84, .46, .52, .27), h0, octagon(x0 + 34, x1 - 18, m, 60, .5, .56, .27), h1)
    y = f((0, 422))[0][1]
    k.rod((f((82, 0))[0][0], y, m), (f((240, 0))[0][0], y, m), 5.8, 6.8)
    k.cast([(y - 26, x0 - 6, x0 + 34, 32), (y - 8, x0 - 15, x0 + 36, 36), (y + 14, x0 - 12, x0 + 40, 36), (y + 28, x0 + 6, x0 + 44, 30)], m, p=2.6)
    k.prism(f((234, 440), (232, 408), (276, 404), (284, 440)), m - 17, m + 17)
    k.studs(*f((244, 432), (274, 432)), 3, m - 17)
    k.drum(f((372, 0))[0][0], m - 24, 9, h1, h1 + 14, r1=7, ink=.8)
    k.drum(f((372, 0))[0][0], m + 26, 9, h1, h1 + 14, r1=7, ink=.8)
    k.drum(f((446, 0))[0][0], m - 24, 21, h1, h1 + 4)
    k.drum(f((446, 0))[0][0], m + 28, 21, h1, h1 + 4)
    k.line(k.on(m - 74, *f((362, 420), (382, 420))), 2.2, INK)
    k.rod((*f((400, 408))[0], m - 72), (*f((474, 408))[0], m - 72), 1.3, ink=.6)
    k.ring(*f((372, 436))[0], m - 78, 3.4, ink=.7)
    lamp(k, *f((250, 500))[0], 44)
    return k.out()


def kv8():
    """KV-8 (plate kv-1): 45 mm gun in a jacket that makes it look like the 76 mm one, ATO-41 beside it."""
    f = plate(145, 260, 1.178)
    wide, tw = 332, 70
    m = wide / 2
    k = rig(-14, 684, 330, 507, RUSSIAN)
    ws = [(x, 36) for x, _ in f((245, 0), (322, 0), (401, 0), (479, 0), (550, 0), (615, 0))]
    rs = f((297, 174), (452, 171), (600, 169))
    ix, ih = f((190, 190))[0]
    sx, sh = f((683, 188))[0]
    c = [(ix, ih, 36), (rs[0][0], rs[0][1], 19), (rs[-1][0], rs[-1][1], 19), (sx, sh, 41), (*ws[-1], 34), (*ws[0], 34)]
    near = running(k, c, wide, tw, f((190, 226), (152, 200), (160, 148), (716, 146), (712, 196), (650, 232)), 6.5, 14.5,
                   f((188, 196), (158, 176), (172, 146), (236, 138), (236, 196)))
    wheel(k, ix, ih, 32, 8, 40, tyre=.08, spokes=8, hub=.28)
    sprocket(k, sx, sh, 38, 16, 5, wide=44, holes=10)
    for x, h in rs:
        roller(k, x, h, 16, 10)
    for x, h in f((276, 210), (356, 210), (436, 210), (508, 208), (574, 208)):
        k.prism([(x - 12, h - 6), (x - 9, h + 12), (x + 9, h + 12), (x + 12, h - 6)], 30, 52, ink=.8)
        k.ring(x, h, 29, 10, top=1.2, bot=.7)
        k.ring(x, h, 28, 4.5, ink=.6)
    for x, h in ws:
        wheel(k, x, h, 30, 6, 48, tyre=.10, hub=.26, bolts=8, dish=.9)
        for i in range(16):
            a = i * pi / 8
            k.line([at(x + 10 * cos(a), h + 10 * sin(a), 6), at(x + 24 * cos(a), h + 24 * sin(a), 6)], 1.5, INK, 130)
    near()
    fender(k, f((164, 156), (178, 142), (716, 142), (718, 148)), -1, tw + 2, t=5)
    for x in (246, 330, 420, 512, 604, 680):
        k.poly(k.on(-1.5, *f((x - 4, 146), (x, 142), (x + 4, 146), (x, 152))), k.paint, 1.1, .8, ink=.6)
    k.shade(40, *f((230, 141), (712, 141), (712, 148), (230, 148)), k=.4, blur=3)
    # hull between the tracks, stowage on the mudguards
    a = tw - 6
    k.prism(f((456, 142), (456, 113), (690, 113), (716, 142)), a, wide - a)
    k.prism(f((216, 142), (238, 134), (258, 113), (470, 113), (470, 142)), a, wide - a)
    k.studs(*f((262, 136), (700, 136)), 24, a)
    k.drum(f((560, 0))[0][0], m, 34, f((0, 113))[0][1], f((0, 107))[0][1])
    for x in (620, 640, 660, 680):
        k.line([at(*f((x, 113))[0], a + 24), at(*f((x, 113))[0], wide - a - 24)], 2, INK, 180)
    k.prism(f((470, 142), (470, 119), (562, 119), (562, 142)), 6, 44)
    k.groove(6, *f((514, 121), (514, 140)))
    k.prism(f((590, 142), (590, 125), (660, 125), (660, 142)), 8, 40)
    tools(k, 10, (*(p[0] for p in f((262, 0), (416, 0))), f((0, 126))[0][1], 2.2, WOOD), (*(p[0] for p in f((280, 0), (430, 0))), f((0, 134))[0][1], 2.2, STEEL))
    lamp(k, *f((216, 142))[0], a + 14)
    k.ring(*f((250, 124))[0], wide - 110, 8, top=1.3, bot=.8)
    # turret with rounded front and bustle
    h0, h1 = f((0, 109))[0][1], f((0, 39))[0][1]
    x0, x1 = f((304, 0))[0][0], f((474, 0))[0][0]
    k.shade(a, *f((300, 113), (480, 113), (480, 121), (300, 121)), k=.5, blur=5)
    e = f((526, 0))[0][0]
    k.loft([(x1 - 30, m - 62), (e - 12, m - 60), (e - 12, m + 60), (x1 - 30, m + 62)], h0 + 16, [(x1 - 30, m - 62), (e - 14, m - 54), (e - 14, m + 54), (x1 - 30, m + 62)], h1)
    k.loft(octagon(x0 + 6, x1 + 20, m, 88, .5, .6, .2), h0, octagon(x0 + 28, x1 + 24, m, 72, .56, .68, .2), h1)
    y = f((0, 68))[0][1]
    zf = m + 22
    nozzle(k, f((226, 0))[0][0], y - 12, f((300, 0))[0][0], y - 12, zf, 3.4)
    k.rod((f((166, 0))[0][0], y, m), (f((196, 0))[0][0], y, m), 4.2, 4.6)
    k.rod((f((194, 0))[0][0], y, m), (f((292, 0))[0][0], y, m), 7.4, 8.6)
    k.rod((f((192, 0))[0][0], y, m), (f((200, 0))[0][0], y, m), 8.6, 8.6)
    k.cast([(y - 34, x0 - 14, x0 + 34, 40), (y - 12, x0 - 29, x0 + 36, 46), (y + 12, x0 - 28, x0 + 40, 46), (y + 30, x0 - 8, x0 + 44, 40)], m, p=3)
    k.drum(f((372, 0))[0][0], m - 18, 9, h1, h1 + 17, r1=7, ink=.8)
    k.drum(f((410, 0))[0][0], m + 36, 8, h1, h1 + 12, r1=6, ink=.8)
    k.drum(f((446, 0))[0][0], m, 27, h1, h1 + 5)
    k.line(k.on(m - 82, *f((386, 62), (404, 62))), 2.4, INK)
    k.ring(*f((394, 80))[0], m - 88, 4, ink=.7)
    k.rod((*f((412, 92))[0], m - 90), (*f((462, 92))[0], m - 90), 1.6, ink=.6)
    k.rod((e - 14, h1 - 34, m), (e + 24, h1 - 34, m), 2, 1.7, METAL)
    k.ring(e - 12, h1 - 34, m - 20, 8, top=1.3, bot=.8)
    return k.out()


UNITS = [((298,), pz1_new(192, 29, .89, GREY, 298)),
         ((299,), pz1_new(264, 54, .945, camo(299, 42), 299, heavy=True)),
         ((311,), aufkl38),
         ((481,), marder2d),
         ((486,), sfl4a),
         ((513,), sig33b),
         ((500,), sdkfz251_16),
         ((501,), flamingo),
         ((502,), pz3_flame),
         ((503,), hetzer_flame),
         ((505,), ot133),
         ((506,), ot34),
         ((507,), kv8)]


def draw():
    """Yields (unit numbers, picture, length in metres); the length is that of the picture, guns included."""
    for numbers, unit in UNITS:
        yield (numbers, *unit())


def preview(cols=4, w=640, h=360):
    things = list(draw())
    sheet = Image.new("RGBA", (cols * w, (len(things) + cols - 1) // cols * h))
    for i, (_, im, _) in enumerate(things):
        im = im.copy()
        im.thumbnail((w - 30, h - 30), Image.Resampling.LANCZOS)
        sheet.alpha_composite(im, (i % cols * w + (w - im.width) // 2, i // cols * h + (h - im.height) // 2))
    sheet.save(PREVIEW)


if __name__ == "__main__":
    preview()
