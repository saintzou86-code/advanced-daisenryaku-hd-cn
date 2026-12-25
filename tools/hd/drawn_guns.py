"""Guns drawn in code: emplaced, seen from the left, firing left.

draw() yields ((unit numbers), RGBA picture cropped to its box, length in metres); the length is that of the
whole picture, muzzle to trail. Every gun is built in centimetres from points (x, height, z): x runs from the
muzzle to the right, height up from the ground, z away from the viewer (0 = middle of the gun). The camera
stands 10 degrees above the horizon. Run this file to write art/hd/units/drawn-guns-preview.png.
"""
from math import cos, hypot, pi, radians, sin
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from vehicles import LAY, Pen, extra_rows, halved, mirrored, trimmed

PREVIEW = Path(__file__).resolve().parents[2] / "art" / "hd" / "units" / "drawn-guns-preview.png"
SS = 2                                          # drawn at twice the size, then reduced
WIDTH = 1100                                    # of a finished picture
UP, BACK = cos(radians(10)), sin(radians(10))

INK = (18, 19, 18)
KHAKI, BELGIAN, FRENCH, ITALIAN, NEUTRAL = (95, 95, 68), (108, 98, 71), (88, 97, 82), (102, 107, 92), (103, 103, 88)
GREY, SAND, RUSSIAN, AMERICAN = (76, 87, 106), (150, 128, 80), (84, 94, 66), (92, 91, 62)
STEEL, RUBBER, WOOD, BRASS = (98, 101, 104), (47, 47, 49), (126, 99, 66), (150, 126, 70)


def mix(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def dim(col, t=.4):
    return mix(col, INK, t)


def lit(col, t=.16):
    return mix(col, (255, 255, 240), t)


def circle(cx, cy, r, ry=None, n=72):
    ry = r if ry is None else ry
    return [(cx + r * cos(2 * pi * i / n), cy + ry * sin(2 * pi * i / n)) for i in range(n)]


class Gun(Pen):
    """A Pen that draws in centimetres and gives every part volume, wear, a lit edge and an ink line."""

    def __init__(self, x0, x1, top, low, seed):
        self.k = WIDTH / (x1 - x0) * SS
        w, h = int((x1 - x0) * self.k), int((top + low) * self.k)
        self.room = room = extra_rows(w)
        self.x0, self.top = x0, top + room / self.k
        super().__init__(w, h + room, seed)
        cloud = lambda step: mirrored(np.asarray(Image.fromarray(
            self.rng.normal(0, 1, (h // step + 3, w // step + 3)).astype("float32")).resize((w, h), Image.Resampling.BICUBIC)), room)
        self.wear = cloud(3) * .04 + cloud(9) * .035 + cloud(40) * .045 + cloud(130) * .04
        spots = cloud(6)
        self.wear += .13 * (spots > 2) - .2 * (spots < -1.95)
        self.cloud, self.blots = cloud, None

    def camouflage(self):
        """Green and red-brown patches over everything that is painted dark yellow."""
        self.blots = np.ones((*self.wear.shape, 3))
        for col in ((84, 92, 56), (112, 70, 48)):
            m = np.clip((self.cloud(105) - .42) * 7, 0, 1)[..., None]
            self.blots = self.blots * (1 - m) + m * np.array(col) / np.array(SAND)

    def px(self, p):
        """(x, height[, z]) to pixels."""
        z = p[2] if len(p) > 2 else 0
        return (p[0] - self.x0) * self.k, (self.top - p[1] * UP - z * BACK) * self.k

    def paint(self, pts, shade, col, holes=(), rim=1.0, ink=1.0):
        """pts in pixels; shade gives the brightness for the pixel grids (x, y)."""
        pad = 8
        w, h = self.im.size
        x0, y0 = max(0, int(min(p[0] for p in pts)) - pad), max(0, int(min(p[1] for p in pts)) - pad)
        x1, y1 = min(w, int(max(p[0] for p in pts)) + pad), min(h, int(max(p[1] for p in pts)) + pad)
        if x1 <= x0 or y1 <= y0:
            return
        mask = Image.new("L", (x1 - x0, y1 - y0))
        d = ImageDraw.Draw(mask)
        d.polygon([(x - x0, y - y0) for x, y in pts], fill=255)
        for hole in holes:
            d.polygon([(x - x0, y - y0) for x, y in hole], fill=0)
        yy, xx = np.mgrid[y0:y1, x0:x1]
        light = shade(xx, yy) * (1 + self.wear[y0:y1, x0:x1])
        rgb = light[..., None] * np.array(col, float)
        if self.blots is not None and col[0] - col[2] > 24 and tuple(col) not in (WOOD, BRASS):
            rgb = rgb * self.blots[y0:y1, x0:x1]
        if rim:
            soft = mask.filter(ImageFilter.GaussianBlur(1.5))
            edge = lambda o: np.clip(1 - np.asarray(ImageChops.offset(soft, o, o), float) / 255, 0, 1)[..., None]
            rgb = (rgb + edge(3) * 58 * rim) * (1 - edge(-3) * .5 * rim)
        part = Image.fromarray(np.clip(rgb, 0, 255).astype("uint8")).convert("RGBA")
        part.putalpha(mask)
        if ink:
            line = Image.new("RGBA", mask.size, INK + (255,))
            line.putalpha(mask.filter(ImageFilter.MaxFilter(2 * max(1, round(2.2 * ink)) + 1)))
            self.im.alpha_composite(line, (x0, y0))
        self.im.alpha_composite(part, (x0, y0))

    def plate(self, pts, col, high=1.12, low=.8, holes=(), **kw):
        """Flat plate, lighter above than below."""
        p = [self.px(q) for q in pts]
        a, b = min(q[1] for q in p), max(q[1] for q in p)
        self.paint(p, lambda x, y: high + (low - high) * np.clip((y - a) / max(1, b - a), 0, 1), col,
                   [[self.px(q) for q in hole] for hole in holes], **kw)

    def tube(self, p, q, r, r2=None, col=STEEL, lo=.42, hi=1.5, **kw):
        """Cylinder or cone from p to q, radii in centimetres."""
        (ax, ay), (bx, by) = self.px(p), self.px(q)
        r, r2 = r * self.k, (r if r2 is None else r2) * self.k
        dx, dy = bx - ax, by - ay
        n = max(1e-6, hypot(dx, dy))
        nx, ny = -dy / n, dx / n
        if ny < 0 or (ny == 0 and nx < 0):
            nx, ny = -nx, -ny                   # the normal points down, away from the light

        def shade(x, y):
            t = np.clip(((x - ax) * dx + (y - ay) * dy) / n ** 2, 0, 1)
            s = np.clip(((x - ax) * nx + (y - ay) * ny) / np.maximum(1, r + (r2 - r) * t), -1, 1)
            return lo + (hi - lo) * np.clip(.5 * np.sqrt(1 - s * s) - .86 * s, 0, 1) ** .8 + .3 * lo * np.clip(s - .7, 0, 1)
        self.paint([(ax - nx * r, ay - ny * r), (bx - nx * r2, by - ny * r2),
                    (bx + nx * r2, by + ny * r2), (ax + nx * r, ay + ny * r)], shade, col, **kw)

    def disc(self, c, r, col, high=1.2, low=.72, hole=0, **kw):
        """Circle that faces the viewer, with a hole of the given radius."""
        x, y = self.px(c)
        inner = [circle(x, y, hole * self.k)] if hole else ()
        self.paint(circle(x, y, r * self.k), lambda _, v: high + (low - high) * np.clip((v - y) / (2 * r * self.k) + .5, 0, 1),
                   col, inner, **kw)

    def flat(self, c, r, thick, col):
        """Round plate lying on the ground or on a base."""
        x, y = self.px(c)
        rx, ry, t = r * self.k, r * BACK * self.k, thick * UP * self.k
        self.paint([(x - rx, y - t)] + [p for p in circle(x, y, rx, ry) if p[1] >= y][::1] and
                   [(x + rx, y - t)] + circle(x, y, rx, ry)[:37] + [(x - rx, y - t)],
                   lambda u, v: 1.05 - .5 * np.clip((u - x) / rx, -.4, 1), dim(col, .2))
        self.paint(circle(x, y - t, rx, ry), lambda u, v: np.full(u.shape, 1.2), col, rim=.5)

    def beam(self, p, q, deep, deep2=None, wide=9, col=KHAKI, rivets=0):
        """Box girder: p and q lie on its upper near edge."""
        deep2 = deep if deep2 is None else deep2
        z = lambda a: a[2] if len(a) > 2 else 0
        far = lambda a: (a[0], a[1], z(a) + wide)
        self.plate([p, q, (q[0], q[1] - deep2, z(q)), (p[0], p[1] - deep, z(p))], col, 1.05, .68)
        self.plate([p, far(p), far(q), q], lit(col), 1.2, 1.1, rim=.5, ink=.7)
        if rivets:
            for a, b in ((.16, .16), (.84, .84)):
                self.studs((p[0] + 3, p[1] - deep * a, z(p)), (q[0] - 3, q[1] - deep2 * b, z(q)), rivets)

    def studs(self, a, b, n, r=.55):
        self.rivets(self.px(a), self.px(b), n, max(1.6, r * self.k))

    def wire(self, pts, w, col):
        self.line([self.px(p) for p in pts], tuple(map(int, col)), max(2, round(w * self.k)))

    def pipe(self, pts, r, col):
        """Bent tube along smooth points."""
        p = [np.array((*q, 0)[:3], float) for q in pts]
        p = [2 * p[0] - p[1]] + p + [2 * p[-1] - p[-2]]
        line = [.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3)
                for a, b, c, d in zip(p, p[1:], p[2:], p[3:]) for t in np.arange(12) / 12] + [p[-2]]
        self.wire(line, 2 * r + 2, INK)
        for a, b in zip(line, line[1:]):
            self.tube(a, b + (b - a) * .3, r, col=col, rim=0, ink=0)

    def shield(self, front, wing, half, col):
        """Plate across the gun, its ends bent back; draws the far half and returns what draws the near one."""
        self.plate([(*p, half) for p in wing], dim(col, .22), 1.15, .8)
        self.wall(front, 0, half, dim(col, .1))

        def near():
            self.wall(front, -half, 0, lit(col, .03))
            self.plate([(*p, -half) for p in wing], col, 1.28, .84)
        return near

    def arm(self, x, h, z0, z1, broad, deep, col):
        """Girder that points at the viewer (z1 is its near end)."""
        self.plate([(x - broad, h, z0), (x + broad, h, z0), (x + broad, h, z1), (x - broad, h, z1)], lit(col), 1.2, 1.1)
        self.plate([(x - broad, h, z1), (x + broad, h, z1), (x + broad, h - deep, z1), (x - broad, h - deep, z1)], col, 1.05, .7)

    def rod(self, pts, w, col):
        self.wire(pts, w + 1.4, INK)
        self.wire(pts, w, col)

    def shadow(self, pts, strength=.45, blur=5):
        """Darkens what is already drawn."""
        m = Image.new("L", self.im.size)
        ImageDraw.Draw(m).polygon([self.px(p) for p in pts], fill=int(255 * strength))
        m = ImageChops.multiply(m.filter(ImageFilter.GaussianBlur(blur * SS)), self.im.getchannel("A"))
        layer = Image.new("RGBA", self.im.size, INK + (0,))
        layer.putalpha(m)
        self.im.alpha_composite(layer)

    # ------------------------------------------------------------ parts

    def wall(self, line, z0, z1, col, **kw):
        """Shield plate: its outline from the side, drawn across the gun from z0 to z1."""
        for a, b in zip(line, line[1:]):
            self.plate([(*a, z0), (*b, z0), (*b, z1), (*a, z1)], col, 1.3, 1.05, **kw)

    def tyred(self, c, r, col, rim=.6, wide=17, holes=0, lugs=36, hub=.17):
        """Disc wheel with a rubber tyre; c is the near face of the hub."""
        x, h, z = c
        for i in range(5, 0, -1):
            self.disc((x, h, z + wide * i / 5), r, dim(RUBBER, .25), 1.3, .5, rim=.3, ink=1 if i == 5 else 0)
        self.disc(c, r, RUBBER, 1.45, .75)
        for i in range(lugs):
            a = 2 * pi * i / lugs
            self.wire([(x + r * .90 * cos(a), h + r * .90 * sin(a) / UP, z), (x + r * .985 * cos(a + .05), h + r * .985 * sin(a + .05) / UP, z)],
                      r * .03, (20, 20, 21))
        self.disc(c, r * .84, (60, 60, 62), 1.25, .8, hole=r * rim, rim=.4, ink=.4)
        self.disc(c, r * rim, col, 1.1, .95)
        self.disc(c, r * rim * .84, dim(col, .25), .8, 1.25, rim=.4, ink=.5)
        self.ports(c, r * rim * .6, r * .07, holes)
        self.disc(c, r * hub * 1.5, col, 1.15, .8, ink=.6)
        self.disc(c, r * hub * .8, lit(col), 1.25, .8, ink=.6)
        self.ports(c, r * hub * 1.15, r * .02, 6)

    def ports(self, c, ring, r, n):
        for i in range(n):
            a = 2 * pi * (i + .5) / n
            self.disc((c[0] + ring * cos(a), c[1] + ring * sin(a) / UP, c[2]), r, INK, 1, 1, rim=0, ink=0)

    def spoked(self, c, r, col, n=12, broad=.05, taper=.75, felloe=.11, tyre=.05, tyre_col=STEEL, hub=.13, wide=7, far=False):
        """Wheel with separate spokes; one sees through between them."""
        x, h, z = c
        if far:
            col, tyre_col = dim(col, .45), dim(tyre_col, .45)
        t, f = r * (1 - tyre), r * (1 - tyre - felloe)
        self.disc((x, h, z + wide), r, dim(tyre_col, .3), hole=t * .97, rim=.3)
        self.disc((x, h, z + wide), t, dim(col, .45), hole=f, rim=.3, ink=.5)
        for i in range(n):
            a = 2 * pi * (i + .5) / n
            at = lambda q: (x + q * cos(a), h + q * sin(a) / UP, z)
            self.tube(at(r * hub), at(f * 1.03), r * broad, r * broad * taper, col, rim=.6, ink=.7)
        self.disc(c, t, col, hole=f, ink=.8)
        self.disc(c, r, tyre_col, 1.25, .7, hole=t, ink=.8)
        self.disc(c, r * hub * 1.4, col, 1.15, .8)
        self.disc(c, r * hub * .8, lit(col), 1.25, .8, ink=.7)
        self.disc(c, r * hub * .35, dim(col), ink=.4)

    def handwheel(self, c, r, col=STEEL):
        x, h, z = c[0], c[1], c[2] if len(c) > 2 else 0
        self.disc((x, h, z), r, col, hole=r * .76, ink=.8)
        for i in range(4):
            a = pi * i / 2 + .5
            self.wire([(x, h, z), (x + r * .8 * cos(a), h + r * .8 * sin(a), z)], r * .16, col)
        self.disc((x, h, z), r * .26, lit(col), ink=.6)

    def spade(self, c, s, col):
        """Trail end that digs in; c is the end of the trail, s the height of the plate."""
        x, h, z = c
        self.plate([(x - s * .25, h + s * .25, z), (x + s * .3, h + s * .3, z), (x + s * .62, h - s * .55, z),
                    (x + s * .36, h - s * .62, z), (x, h - s * .3, z)], col, 1.15, .65)
        self.plate([(x + s * .3, h + s * .3, z), (x + s * .3, h + s * .3, z + s * .7), (x + s * .62, h - s * .55, z + s * .7),
                    (x + s * .62, h - s * .55, z)], lit(col, .08), 1.1, .8, ink=.7)

    def grip(self, a, b, high, col=STEEL):
        """Lifting handle between two points of a trail."""
        z = a[2] if len(a) > 2 else 0
        self.rod([a, (a[0] + 2, a[1] + high, z), (b[0] - 2, b[1] + high, z), b], 1.6, col)

    def jack(self, c, high, col, pad=13):
        """Levelling screw with its foot plate and cross handle."""
        x, h, z = c
        self.plate([(x - pad, h, z - 4), (x + pad, h, z - 4), (x + pad * .7, h + 5, z), (x - pad * .7, h + 5, z)], col, 1.1, .7)
        self.tube((x, h + 4, z), (x, h + high, z), 3.4, col=STEEL)
        self.tube((x, h + high * .35, z), (x, h + high * .85, z), 5.6, col=col)
        self.tube((x - 9, h + high + 1, z), (x + 9, h + high + 1, z), 1.6, col=STEEL)

    def picture(self):
        im = halved(self.im, self.room)
        a = im.getchannel("A").point(lambda v: 0 if v < 12 else v)
        im.putalpha(a)
        im = trimmed(im)
        return im, round(im.width * SS / self.k / 100, 2)


def along(p, angle):
    """Points on an elevated barrel: at(d, off) is d forward (left) of the trunnion and off above the bore."""
    c, s = cos(radians(angle + LAY["deg"])), sin(radians(angle + LAY["deg"]))
    return lambda d, off=0, z=0: (p[0] - d * c + off * s, p[1] + d * s + off * c, z)


# ---------------------------------------------------------------- anti-tank guns

def two_pounder():
    """2 pdr on its three-legged platform, wheels off: tube L/50 = 208, shield top 118, long leg to the rear."""
    g, c = Gun(-6, 375, 142, 34, 579), KHAKI
    g.beam((150, 26, 6), (58, 13, 74), 9, 7, 8, dim(c, .25))                     # far front leg
    g.jack((62, 0, 74), 20, dim(c, .2))
    g.beam((150, 30, -4), (352, 14, -4), 13, 9, 10, c, 14)                       # long leg
    g.plate([(334, 0, -10), (366, 0, -10), (360, 7, 0), (338, 7, 0)], c)
    g.rod([(338, 14, -4), (372, 18, -4)], 3, STEEL)
    g.grip((286, 18, -4), (316, 16, -4), 9)
    g.flat((150, 14, 0), 37, 12, c)                                              # turntable
    g.flat((150, 27, 0), 28, 8, lit(c, .05))
    near = g.shield([(108, 34), (113, 88), (121, 118)], [(107, 30), (112, 88), (120, 118), (147, 112), (146, 84), (137, 30)], 46, c)
    g.plate([(134, 34), (172, 34), (166, 72), (138, 72)], dim(c, .15), 1.05, .7)  # saddle
    g.tube((74, 68), (178, 68), 5.2, col=dim(c, .1))                             # recoil gear under the tube
    g.tube((74, 68), (82, 68), 6.4, col=c)
    g.tube((0, 80), (104, 80), 3.7, 5.2, col=c)
    g.tube((0, 80), (5, 80), 4.7, col=lit(c))
    g.tube((100, 80), (178, 80), 6.6, col=c)
    g.plate([(172, 89), (205, 89), (205, 70), (172, 70)], c, 1.25, .75)          # breech
    g.plate([(203, 86), (232, 84), (232, 74), (203, 73)], dim(c, .2), 1.1, .7)   # deflector
    g.tube((150, 98), (178, 98), 2.2, col=STEEL)                                   # telescope
    g.rod([(156, 88), (156, 98)], 2, STEEL)
    g.rod([(168, 34, -14), (192, 44, -14)], 3, dim(c))                           # seat
    g.plate([(182, 44, -20), (212, 44, -20), (212, 48, -8), (182, 48, -8)], WOOD, 1.2, .8)
    g.plate([(208, 46, -16), (213, 46, -16), (219, 68, -16), (214, 68, -16)], WOOD)
    g.handwheel((152, 58, -16), 9)
    g.handwheel((172, 56, -16), 7)
    g.shadow([(112, 30), (142, 30), (150, 116), (120, 116)], .5)
    near()
    g.studs((112, 40, -46), (118, 104, -46), 7)
    g.studs((134, 40, -46), (141, 100, -46), 6)
    g.plate([(120, 97, -46), (136, 95, -46), (135, 86, -46), (119, 88, -46)], dim(c, .35), 1, .8, ink=.6)
    g.beam((160, 24, -14), (62, 12, -80), 10, 8, 9, c, 7)                         # near front leg
    g.jack((66, 0, -84), 22, c)
    g.rod([(150, 16, -20), (92, 7, -58)], 2, STEEL)
    return g.picture()


def frc47():
    """47 mm FRC: tube L/33 = 160, wheel 62, shield top 116, riveted split trails; from the side drawing."""
    g, c = Gun(-6, 402, 142, 34, 590), BELGIAN
    ax = 97
    g.beam((122, 56, 12), (312, 26, 62), 12, 11, 7, dim(c, .25), 0)
    g.spade((318, 20, 62), 34, dim(c, .25))
    g.tyred((ax, 31, 40), 31, dim(c, .35), .74, 10)
    near = g.shield([(82, 54), (96, 84), (112, 116)], [(81, 52), (95, 84), (103, 104), (112, 118), (126, 113), (126, 96), (117, 80), (106, 52)], 46, c)
    g.plate([(84, 46), (150, 50), (146, 72), (94, 74)], dim(c, .2), 1, .62)       # carriage
    g.tube((58, 76), (134, 77), 5, col=dim(c, .1))
    g.plate([(56, 82), (66, 82), (68, 70), (58, 72)], c)
    g.tube((0, 87), (66, 87), 5.2, 5.8, col=c)
    g.tube((0, 87), (4, 87), 6.2, col=lit(c))
    g.tube((64, 87), (74, 87), 7.8, col=lit(c, .08))
    g.tube((72, 87), (146, 87), 6.6, col=c)
    g.plate([(142, 96), (167, 96), (170, 86), (164, 76), (142, 76)], c, 1.25, .75)
    g.tube((164, 90), (184, 90), 1.5, col=STEEL)
    g.rod([(140, 94), (140, 108)], 2.2, STEEL)
    g.tube((132, 108), (148, 108), 3, col=STEEL)
    g.handwheel((132, 66, -10), 9)
    g.handwheel((148, 70, -10), 8)
    g.beam((120, 58, -14), (312, 20, -74), 13, 12, 9, c, 17)                      # near trail
    g.rod([(178, 53, -34), (292, 30, -70)], 2.4, WOOD)
    for x, h, z in ((176, 47, -32), (290, 25, -68)):
        g.plate([(x, h + 4, z), (x + 6, h + 3, z), (x + 6, h - 11, z), (x, h - 10, z)], lit(c, .08), ink=.6)
    g.spade((316, 16, -76), 40, c)
    g.rod([(330, 14, -76), (352, 6, -80), (374, 2, -82), (396, 1, -82)], 3.4, c)   # tow bar
    g.shadow([(86, 50), (120, 50), (138, 112), (112, 114)], .5)
    near()
    g.studs((87, 58, -46), (108, 108, -46), 8)
    g.tyred((ax, 31, -46), 31, c, .76, 10, holes=0)
    g.ports((ax, 31, -46), 9.5, 1.5, 8)
    g.ports((ax, 31, -46), 15, 1.5, 12)
    return g.picture()


def sa34():
    """25 mm SA 34: tube L/72 = 180 with a funnel at the muzzle, wheel 66, low V-shaped shield, thin trails."""
    g, c = Gun(-14, 350, 130, 44, 591), FRENCH
    ax = 112
    g.beam((146, 44, 8), (318, 14, 80), 9, 7, 6, dim(c, .25))
    g.spade((322, 9, 80), 20, dim(c, .25))
    g.tyred((ax, 33, 36), 33, dim(c, .35), .66, 12)
    near = g.shield([(104, 46), (112, 74), (124, 102)], [(103, 42), (111, 74), (124, 104), (148, 98), (143, 78), (130, 60), (126, 42)], 44, c)
    g.plate([(100, 42), (164, 42), (158, 64), (108, 64)], dim(c, .2), 1, .62)
    g.tube((84, 65), (170, 65), 3.6, col=dim(c, .15))
    g.tube((0, 74), (102, 74), 2.1, 3.1, col=dim(STEEL, .35))
    g.tube((-10, 74), (2, 74), 4.8, 2.4, col=dim(STEEL, .3))
    g.tube((98, 74), (166, 74), 4.6, col=c)
    g.plate([(160, 83), (190, 83), (192, 66), (160, 65)], c, 1.25, .75)          # breech in its guard
    g.rod([(188, 82), (208, 82), (210, 62), (188, 60)], 1.8, STEEL)
    g.rod([(190, 72), (209, 72)], 1.6, STEEL)
    g.rod([(150, 80), (150, 96)], 2, STEEL)
    g.tube((140, 97), (164, 97), 3.2, col=STEEL)
    g.handwheel((142, 58, -10), 9)
    g.beam((144, 46, -10), (322, 6, -88), 10, 8, 7, c)
    g.grip((292, 14, -76), (314, 9, -84), 9)
    g.spade((326, 4, -90), 24, c)
    g.shadow([(108, 44), (136, 44), (150, 98), (126, 100)], .5)
    near()
    g.studs((108, 50, -44), (121, 94, -44), 7)
    g.tyred((ax, 33, -46), 33, c, .68, 12, holes=0)
    g.disc((ax, 33, -46), 14, c, .85, 1.2, hole=11, ink=.4)
    return g.picture()


def breda():
    """47/32 M35: tube 150, no shield, long recoil trough below, small alloy wheels, trails arched to the ground."""
    g, c = Gun(-6, 318, 120, 34, 593), ITALIAN
    ax = 134

    def leg(z0, z1, col):
        pts = [(150, 45, z0), (222, 47, (z0 * 2 + z1) / 3), (262, 41, (z0 + z1 * 2) / 3), (288, 26, z1), (300, 12, z1)]
        g.pipe(pts, 4.4, col)
        g.spade((300, 9, z1), 22, col)
    leg(10, 62, dim(c, .3))
    g.spoked((ax, 28, 38), 28, c, 6, .17, .5, .13, .1, RUBBER, .2, 9, far=True)
    g.tube((ax - 6, 30, 38), (ax - 6, 30, -20), 4, col=dim(c))
    g.plate([(108, 40), (166, 38), (160, 62), (116, 64)], dim(c, .12), 1.05, .65)
    g.flat((138, 36, 0), 24, 5, c)
    g.tube((40, 63), (172, 63), 5.4, col=dim(c, .12))                            # recoil trough
    g.tube((36, 63), (46, 63), 6.6, col=c)
    g.tube((0, 77), (92, 77), 3.6, 4.6, col=c)
    g.tube((0, 77), (5, 77), 4.6, col=lit(c))
    g.tube((88, 77), (162, 77), 6.4, col=c)
    for x in (64, 104, 148):
        g.plate([(x, 84), (x + 6, 84), (x + 6, 57), (x, 57)], lit(c, .06), 1.15, .75, ink=.7)
    g.plate([(156, 87), (184, 87), (190, 78), (184, 66), (156, 66)], c, 1.25, .75)
    g.rod([(150, 84), (150, 100)], 2, STEEL)
    g.tube((138, 101), (160, 101), 3, col=STEEL)
    g.rod([(180, 70), (204, 60)], 2.6, STEEL)
    g.handwheel((128, 56, -12), 10)
    g.handwheel((158, 54, -12), 8)
    leg(-12, -70, c)
    g.spoked((ax, 28, -44), 28, lit(c, .1), 6, .17, .5, .13, .1, RUBBER, .2, 9)
    return g.picture()


def six_pounder(seed=580, c=KHAKI, brake=True):
    """6 pdr: tube L/50 = 282 with a single-baffle brake (the American 57 mm M1 has none), low broad shield with side flaps, tubular split trails."""
    g = Gun(-10, 482, 160, 40, seed)
    ax = 196
    g.beam((222, 50, 14), (446, 22, 88), 12, 10, 9, dim(c, .25))
    g.spade((452, 16, 88), 30, dim(c, .25))
    g.tyred((ax, 38, 58), 38, dim(c, .35), .58, 16)
    near = g.shield([(168, 34), (178, 78), (192, 118)], [(167, 30), (177, 78), (184, 98), (194, 124), (222, 120), (218, 82), (206, 30)], 74, c)
    g.plate([(176, 40), (250, 42), (244, 70), (186, 72)], dim(c, .2), 1, .62)
    g.tube((122, 70), (252, 70), 7.4, col=dim(c, .12))
    g.tube((122, 70), (132, 70), 8.6, col=c)
    g.tube((14, 86), (166, 86), 4.4, 6.4, col=c)
    if brake:
        g.tube((-4, 86), (17, 86), 7.4, col=c)
        g.plate([(3, 90), (11, 90), (11, 82), (3, 82)], INK, 1, 1, rim=0, ink=0)
    else:
        g.tube((8, 86), (15, 86), 5.4, col=lit(c))
    g.tube((158, 86), (252, 86), 8, col=c)
    g.plate([(246, 97), (286, 97), (287, 74), (246, 74)], c, 1.25, .75)
    g.plate([(284, 94), (306, 92), (306, 80), (284, 78)], dim(c, .2), 1.1, .7)
    g.rod([(232, 96), (232, 112)], 2.2, STEEL)
    g.tube((218, 113), (246, 113), 2.5, col=STEEL)
    g.plate(circlet(262, 78, 9, 13, -10), WOOD, 1.1, .75)                        # shoulder piece
    g.handwheel((228, 62, -14), 10)
    g.beam((220, 52, -16), (448, 14, -98), 13, 11, 10, c, 0)
    g.rod([(262, 47, -31), (404, 24, -82)], 2.6, STEEL)
    g.grip((408, 22, -84), (436, 17, -94), 10)
    g.spade((452, 10, -100), 36, c)
    g.shadow([(176, 34), (212, 34), (226, 116), (196, 118)], .5)
    near()
    g.studs((173, 42, -74), (190, 112, -74), 9)
    g.wire([(178, 80, -74), (217, 82, -74)], 1, INK)
    g.studs((184, 85, -74), (213, 87, -74), 5)
    g.tyred((ax, 38, -78), 38, c, .58, 16, holes=5)
    return g.picture()


def circlet(x, h, rx, rh, z, n=30):
    return [(x + rx * cos(2 * pi * i / n), h + rh * sin(2 * pi * i / n), z) for i in range(n)]


def seventeen_pounder():
    """17 pdr: tube L/55 = 419 plus brake, two spaced large shields raked far back with an apron, heavy split trails."""
    g, c = Gun(-10, 742, 236, 54, 581), KHAKI
    ax = 306
    g.beam((348, 66, 18), (694, 26, 118), 20, 16, 13, dim(c, .25))
    g.spade((702, 18, 118), 48, dim(c, .25))
    g.tyred((ax, 50, 74), 50, dim(c, .35), .56, 22)
    near = g.shield([(240, 20), (250, 62), (318, 190)], [(240, 18), (250, 62), (318, 192), (374, 184), (352, 112), (330, 62), (316, 18)], 104, c)
    g.plate([(276, 54), (396, 58), (386, 98), (292, 100)], dim(c, .2), 1, .62)
    g.tube((176, 97), (404, 97), 9.5, col=dim(c, .12))                           # cradle
    g.tube((176, 97), (192, 97), 11, col=c)
    g.plate([(196, 108), (380, 108), (380, 101), (196, 101)], c, 1.1, .85)
    g.tube((26, 118), (250, 118), 6.4, 9.6, col=c)
    g.tube((-4, 118), (28, 118), 11, col=c)                                      # brake with two slots
    for x in (3, 15):
        g.plate([(x, 124), (x + 8, 124), (x + 8, 112), (x, 112)], INK, 1, 1, rim=0, ink=0)
    g.tube((236, 118), (384, 118), 11.5, col=c)
    g.plate([(376, 135), (438, 135), (440, 100), (376, 99)], c, 1.25, .75)
    g.plate([(412, 134), (416, 134), (416, 101), (412, 101)], dim(c), ink=.3)
    g.plate([(438, 128), (474, 124), (474, 108), (438, 104)], dim(c, .2), 1.1, .7)
    g.rod([(360, 132), (360, 158)], 3, STEEL)
    g.tube((340, 159), (380, 159), 3.3, col=STEEL)
    g.handwheel((356, 86, -20), 14)
    g.handwheel((388, 82, -20), 12)
    g.beam((344, 68, -20), (696, 16, -128), 21, 18, 15, c, 20)
    g.rod([(420, 58, -44), (610, 30, -102)], 3.4, WOOD)
    g.grip((636, 26, -110), (678, 20, -122), 14)
    g.spade((704, 10, -130), 56, c)
    # rear shield, then the front one a hand's width ahead of it
    g.shadow([(290, 40), (360, 40), (412, 172), (356, 184)], .5)
    g.plate([(312, 58, -98), (356, 182, -98), (392, 176, -98), (372, 108, -98), (352, 58, -98)], dim(c, .14), 1.15, .8)
    near()
    g.wire([(250, 62, -104), (330, 62, -104)], 1.6, INK)
    g.studs((259, 72, -104), (321, 184, -104), 11, .8)
    g.studs((330, 74, -104), (366, 178, -104), 9, .8)
    g.studs((246, 28, -104), (312, 28, -104), 6, .8)
    g.tyred((ax, 50, -98), 50, c, .56, 22, holes=6)
    return g.picture()


# ---------------------------------------------------------------- field guns

def mle1897():
    """75 mm Mle 1897: tube 272, wooden wheels of 134 with fourteen spokes, small shield, single pole trail."""
    g, c = Gun(-6, 478, 158, 26, 592), FRENCH
    ax = 142
    g.spoked((ax, 67, 72), 67, c, 14, .036, .8, .085, .035, STEEL, .11, 8, far=True)
    near = g.shield([(118, 52), (122, 100), (130, 140)], [(117, 50), (121, 100), (129, 142), (146, 140), (142, 98), (138, 50)], 50, c)
    g.beam((176, 86, -4), (430, 24, -4), 20, 13, 14, c, 0)                        # pole trail
    g.beam((160, 88, -4), (212, 78, -4), 26, 22, 14, c, 6)
    g.rod([(236, 74, -5), (346, 47, -5)], 2.6, WOOD)
    g.spade((436, 14, -4), 42, c)
    g.rod([(430, 22, -4), (456, 24, -4), (470, 20, -4)], 4, STEEL)
    g.tube((ax, 67, 60), (ax, 67, -50), 6, col=dim(c))
    g.plate([(48, 95), (270, 95), (272, 80), (262, 76), (60, 78), (48, 84)], c, 1.15, .68)  # recoil trough
    g.studs((56, 91), (262, 91), 15)
    g.tube((0, 104), (120, 104), 6, 7.6, col=c)
    g.tube((0, 104), (7, 104), 7.4, col=lit(c))
    g.plate([(3, 100), (14, 100), (13, 90), (5, 90)], c)                         # muzzle rollers
    g.disc((8, 92, -4), 4.2, STEEL)
    g.tube((112, 104), (236, 104), 9, col=c)
    g.tube((230, 104), (272, 104), 10.4, col=c)                                  # breech
    g.rod([(262, 104, -10), (272, 90, -10)], 2.6, STEEL)
    g.disc((272, 88, -10), 2.6, BRASS)
    g.rod([(176, 112), (176, 126)], 2.4, STEEL)
    g.plate([(170, 134), (184, 134), (184, 124), (170, 124)], BRASS, 1.1, .8)
    g.handwheel((194, 82, -20), 11)
    g.shadow([(124, 60), (146, 60), (152, 136), (130, 138)], .45)
    near()
    g.studs((122, 58, -50), (131, 134, -50), 9)
    g.spoked((ax, 67, -76), 67, lit(c, .08), 14, .036, .8, .085, .035, STEEL, .11, 8)
    return g.picture()


def twentyfive_pounder():
    """25 pdr: tube 246, plain muzzle, long cradle, box trail with its hump, round firing platform under the wheels."""
    g, c = Gun(-6, 478, 176, 40, 597), KHAKI
    ax = 172
    g.flat((ax + 6, -2, 0), 112, 6, c)                                          # platform: rim, spokes, hub
    for a in range(12):
        q = 2 * pi * a / 12 + .1
        g.wire([(ax + 6, 5, 0), (ax + 6 + 100 * cos(q), 5, 100 * sin(q))], 2.4, dim(c, .45))
    g.tyred((ax, 53, 62), 46, dim(c, .35), .56, 21)
    near = g.shield([(136, 44), (142, 84), (160, 134)], [(135, 40), (141, 84), (160, 137), (178, 134), (166, 84), (160, 40)], 70, c)
    g.plate([(146, 56), (232, 60), (226, 92), (156, 94)], dim(c, .2), 1, .62)
    # trail
    g.plate([(196, 78, -14), (244, 86, -14), (300, 78, -14), (446, 26, -14), (446, 10, -14), (424, 8, -14), (300, 44, -14), (244, 54, -14),
             (196, 48, -14)], c, 1.1, .7)
    g.plate([(196, 78, -14), (244, 86, -14), (300, 78, -14), (446, 26, -14), (446, 26, 14), (300, 78, 14), (244, 86, 14), (196, 78, 14)],
            lit(c), 1.2, 1.1, rim=.5, ink=.7)
    g.studs((250, 80, -14), (436, 22, -14), 16)
    g.studs((254, 58, -14), (424, 14, -14), 15)
    g.plate([(312, 64, -15), (352, 50, -15), (352, 40, -15), (312, 54, -15)], dim(c, .2), 1.1, .8, ink=.7)
    g.spade((448, 12, -14), 40, c)
    g.grip((384, 44, -14), (420, 32, -14), 13)
    g.rod([(446, 24, 0), (474, 20, 0)], 4, STEEL)
    # cradle and tube
    lay = along((188, 98), 0)
    p = lambda x, h: lay(188 - x, h - 98)
    g.plate([p(50, 101), p(238, 101), p(238, 84), p(62, 84), p(50, 92)], dim(c, .06), 1.15, .7)
    g.studs(p(60, 97), p(228, 97), 14)
    g.tube(p(44, 94), p(56, 94), 7, col=c)
    g.tube(p(0, 112), p(118, 112), 7.2, 8.6, col=c)
    g.tube(p(0, 112), p(9, 112), 9, col=lit(c, .1))
    g.tube(p(112, 112), p(216, 112), 10.6, col=c)
    g.plate([p(208, 127), p(246, 127), p(248, 98), p(208, 98)], c, 1.25, .75)
    g.plate([p(230, 126), p(233, 126), p(233, 99), p(230, 99)], dim(c), ink=.3)
    g.rod([(196, 124), (196, 146)], 2.6, STEEL)
    g.plate([(188, 154), (204, 154), (204, 143), (188, 143)], STEEL, 1.1, .8)
    g.handwheel((204, 80, -20), 13)
    g.handwheel((226, 74, -20), 10)
    g.shadow([(146, 46), (182, 46), (196, 130), (164, 134)], .5)
    near()
    g.studs((141, 50, -70), (161, 128, -70), 9, .7)
    g.tyred((ax, 53, -84), 46, c, .56, 21, holes=8)
    return g.picture()


def medium55():
    """5.5 inch: tube 419 raised 4 degrees, two upright balancing-spring horns, tyres of 120, heavy split trails."""
    g, c = Gun(-6, 640, 296, 84, 598), KHAKI
    ax = 226
    at = along((ax + 8, 142), 4)
    g.beam((ax + 20, 80, 20), (578, 26, 128), 24, 20, 16, dim(c, .25))
    g.spade((586, 18, 128), 54, dim(c, .25))
    g.tyred((ax, 60, 78), 60, dim(c, .35), .52, 30)
    horn = lambda z, col: (g.tube((ax - 6, 118, z), (ax + 6, 262, z), 9.6, 8.4, col=col), g.tube((ax + 5, 256, z), (ax + 6.4, 270, z), 6, col=lit(col)),
                           g.tube((ax - 3, 154, z), (ax - 2, 162, z), 11.5, col=lit(col, .06)), g.tube((ax + 2, 214, z), (ax + 2.8, 222, z), 11, col=lit(col, .06)))
    horn(34, dim(c, .25))
    g.plate([(ax - 34, 58), (ax + 76, 58), (ax + 70, 108), (ax + 30, 150), (ax - 14, 146), (ax - 32, 104)], dim(c, .16), 1.05, .62)
    g.tube(at(112, -26), at(-124, -26), 11, col=dim(c, .1))                      # recoil cylinder in the cradle
    g.tube(at(112, -26), at(98, -26), 13, col=c)
    g.plate([at(104, -12), at(-120, -12), at(-120, -18), at(104, -18)], c, 1.1, .85)
    g.tube(at(224), at(20), 10.5, 15, col=c)
    g.tube(at(224), at(214), 13, col=lit(c, .1))
    g.tube(at(34), at(-150), 17, col=c)
    g.tube(at(30), at(22), 18.6, col=lit(c, .06))
    g.tube(at(-148), at(-192), 20.5, col=c)                                      # breech ring
    g.tube(at(-190), at(-198), 13, col=STEEL)
    g.rod([at(-186, -4, -20), at(-178, -30, -20)], 4, STEEL)
    g.plate([(ax - 26, 66, -26), (ax + 66, 66, -26), (ax + 60, 100, -26), (ax + 26, 142, -26), (ax - 8, 138, -26), (ax - 24, 100, -26)], c, 1.18, .72)
    g.studs((ax - 18, 74, -26), (ax + 58, 74, -26), 9, .9)
    g.disc((ax + 8, 126, -26), 11, lit(c, .06))
    g.disc((ax + 8, 126, -26), 5, STEEL)
    g.handwheel((ax + 50, 104, -34), 15)
    g.handwheel((ax + 82, 90, -34), 13)
    g.rod([(ax + 40, 142, -30), (ax + 40, 172, -30)], 3, STEEL)
    g.plate([(ax + 30, 182, -30), (ax + 50, 182, -30), (ax + 50, 169, -30), (ax + 30, 169, -30)], STEEL)
    horn(-34, c)
    g.beam((ax + 16, 84, -24), (580, 14, -140), 27, 23, 18, c, 18)
    g.plate([(500, 36, -116), (556, 25, -132), (556, 38, -132), (500, 50, -116)], c, 1.15, .8)
    g.grip((460, 40, -102), (492, 33, -112), 14)
    g.spade((588, 6, -142), 62, c)
    g.tyred((ax, 60, -104), 60, c, .52, 30, holes=8, lugs=44)
    return g.picture()


def neutral105():
    """Light field howitzer of 1938: tube L/28 = 294 raised 8 degrees, recuperator above, disc wheels, split trails."""
    g, c = Gun(-6, 600, 206, 48, 606), NEUTRAL
    ax = 206
    at = along((ax + 14, 112), 8)
    g.beam((ax + 30, 66, 18), (548, 24, 104), 17, 14, 11, dim(c, .25))
    g.spade((556, 16, 104), 46, dim(c, .25))
    g.tyred((ax, 48, 66), 48, dim(c, .35), .66, 16)
    near = g.shield([(ax - 48, 48), (ax - 40, 92), (ax - 16, 142), (ax, 166)], [(ax - 49, 44), (ax - 41, 92), (ax - 16, 142), (ax, 168), (ax + 22, 164), (ax + 12, 138), (ax - 8, 92), (ax - 14, 44)], 72, c)
    g.plate([(ax - 28, 48), (ax + 66, 52), (ax + 58, 96), (ax - 18, 98)], dim(c, .2), 1, .62)
    g.tube(at(136, -16), at(-86, -16), 8.4, col=dim(c, .12))
    g.tube(at(136, -16), at(124, -16), 10, col=c)
    g.tube(at(218), at(104), 7.4, 8.4, col=c)
    g.tube(at(218), at(208), 9.4, col=lit(c, .1))
    g.tube(at(112), at(-70), 10.4, col=c)
    g.tube(at(108, 20), at(-46, 20), 7, col=c)                                    # recuperator
    g.tube(at(108, 20), at(98, 20), 8.2, col=lit(c, .08))
    for d in (84, 36, -28):
        g.plate([at(d, 28), at(d - 7, 28), at(d - 7, -25), at(d, -25)], lit(c, .05), 1.15, .75, ink=.7)
    g.plate([at(-62, 17), at(-104, 17), at(-104, -20), at(-62, -20)], c, 1.25, .75)
    g.plate([at(-84, 16), at(-88, 16), at(-88, -19), at(-84, -19)], dim(c), ink=.3)
    g.rod([(ax + 44, 122), (ax + 44, 150)], 2.6, STEEL)
    g.plate([(ax + 36, 158), (ax + 53, 158), (ax + 53, 147), (ax + 36, 147)], STEEL)
    g.handwheel((ax + 48, 84, -20), 13)
    g.handwheel((ax + 72, 76, -20), 11)
    g.beam((ax + 26, 68, -20), (548, 14, -112), 19, 16, 13, c, 18)
    g.rod([(300, 57, -40), (470, 28, -90)], 3, WOOD)
    g.grip((486, 25, -94), (524, 19, -106), 12)
    g.spade((558, 6, -114), 54, c)
    g.shadow([(ax - 36, 50), (ax + 2, 50), (ax + 28, 160), (ax + 2, 162)], .5)
    near()
    g.wire([(ax - 40, 94, -72), (ax - 8, 94, -72)], 1.2, INK)
    g.studs((ax - 43, 54, -72), (ax - 37, 88, -72), 5, .7)
    g.studs((ax - 34, 100, -72), (ax - 3, 158, -72), 8, .7)
    g.tyred((ax, 48, -80), 48, c, .68, 16, holes=8)
    return g.picture()


# ---------------------------------------------------------------- anti-aircraft guns

def bofors40():
    """40 mm L/60 on its four-wheeled carriage: tube 300 with a long flash funnel raised 4 degrees, tyres of 84."""
    g, c = Gun(-30, 500, 300, 34, 612), KHAKI
    px, hh = 272, 138
    at = along((px, hh), 4)
    for x in (118, 424):                                                         # far wheels
        g.tyred((x, 42, 56), 42, dim(c, .35), .56, 17)
        g.tube((x, 42, 50), (x, 42, -50), 5, col=dim(c))
    g.arm(px, 46, 96, 10, 9, 12, dim(c, .3))
    g.jack((px, 0, 100), 46, dim(c, .25))
    g.beam((86, 52, -9), (460, 52, -9), 17, 17, 18, c, 26)                       # main girder
    g.jack((82, 0, -4), 62, c)
    g.jack((468, 0, -4), 62, c)
    g.flat((px, 52, 0), 44, 8, c)
    g.plate([(px - 34, 60), (px + 38, 60), (px + 24, 100), (px + 18, 146), (px - 16, 146), (px - 22, 100)], dim(c, .14), 1.1, .7)
    g.flat((px + 4, 61, 0), 58, 4, lit(c, .04))
    g.tube(at(92, -11), at(-20, -11), 5.4, col=dim(c, .12))
    g.tube(at(252), at(74), 3.6, 5.4, col=dim(STEEL, .25))
    g.tube(at(288), at(250), 8, 4, col=dim(STEEL, .3))                           # flash funnel
    g.tube(at(78), at(30), 7.4, col=dim(STEEL, .1))
    for i in range(9):                                                          # recoil spring
        g.wire([at(76 - i * 5, 7), at(74 - i * 5, -7)], 1.3, INK)
    g.plate([at(34, 13), at(-74, 13), at(-78, -4), at(-66, -17), at(34, -17)], c, 1.25, .72)
    g.studs(at(26, 8), at(-66, 8), 8)
    g.plate([at(-22, 13), at(-52, 13), at(-56, 40), at(-28, 40)], c, 1.2, .8)    # loading guide with a clip
    for i in range(4):
        g.tube(at(-14, 22 + i * 7), at(-54, 22 + i * 7), 2.6, col=BRASS, ink=.6)
    g.rod([(px - 58, 178, -14), (px + 20, 182, -14)], 2.2, STEEL)                 # sight frame
    g.rod([(px - 20, 140, -14), (px - 26, 180, -14)], 2.2, STEEL)
    g.disc((px - 60, 178, -14), 13, STEEL, hole=11.4, ink=.7)
    g.disc((px - 60, 178, -14), 6, STEEL, hole=4.8, ink=.6)
    g.wire([(px - 73, 178, -14), (px - 47, 178, -14)], .7, STEEL)
    g.wire([(px - 60, 165, -14), (px - 60, 191, -14)], .7, STEEL)
    g.plate([(px - 26, 62, -20), (px + 32, 62, -20), (px + 16, 142, -20), (px - 12, 142, -20)], c, 1.2, .76, holes=[
        [(px - 8, 76, -20), (px + 14, 76, -20), (px + 9, 106, -20), (px - 5, 106, -20)]])
    g.disc((px + 1, 132, -20), 12, lit(c, .06))
    g.disc((px + 1, 132, -20), 5, STEEL)
    g.rod([(px + 26, 66, -26), (px + 56, 84, -26)], 4, c)                         # seats
    g.plate([(px + 44, 86, -34), (px + 76, 86, -34), (px + 76, 91, -20), (px + 44, 91, -20)], WOOD, 1.2, .8)
    g.rod([(px + 74, 88, -26), (px + 80, 114, -26)], 3, WOOD)
    g.rod([(px - 24, 66, -26), (px - 52, 82, -26)], 4, c)
    g.plate([(px - 72, 84, -34), (px - 40, 84, -34), (px - 40, 89, -20), (px - 72, 89, -20)], WOOD, 1.2, .8)
    g.rod([(px - 36, 112, -24), (px + 36, 114, -24)], 4, dim(c, .1))
    g.handwheel((px - 36, 112, -26), 11)
    g.handwheel((px + 36, 114, -26), 11)
    for x in (118, 424):
        g.tyred((x, 42, -60), 42, c, .56, 17, holes=6)
    g.arm(px, 48, -20, -92, 10, 13, c)
    g.jack((px, 0, -96), 54, c)
    return g.picture()


def cross_base(g, px, half, h, c, deep=14, reach=70):
    """Cross-shaped platform on screw jacks: far arm, the two long arms; near() draws the arm to the viewer."""
    g.arm(px, h, reach, 10, 12, deep, dim(c, .3))
    g.jack((px, 0, reach + 6), h + 10, dim(c, .25))
    g.beam((px - half, h, -11), (px + half, h, -11), deep, deep, 22, c, int(half / 9))
    for s in (-1, 1):
        g.jack((px + s * (half - 10), 0, -13), h + 14, c, 17)

    def near():
        g.arm(px, h, -24, -reach, 13, deep, c)
        g.jack((px, 0, -reach - 6), h + 12, c, 17)
    return near


def three_inch():
    """3 inch 20 cwt: tube 356 raised 5 degrees, recoil cylinder on top, riveted cone pedestal, cross platform."""
    g, c = Gun(-24, 460, 378, 34, 613), KHAKI
    px = 250
    at = along((px, 176), 5)
    near = cross_base(g, px, 186, 32, c, 15, 84)
    g.flat((px, 32, 0), 70, 9, c)
    g.flat((px, 41, 0), 58, 5, lit(c, .04))
    g.tube((px, 128), (px, 44), 33, 52, col=c)
    g.studs((px - 46, 50, -26), (px + 46, 50, -26), 11, 1.1)
    g.studs((px - 32, 122, -18), (px + 32, 122, -18), 8, 1)
    g.wire([(px - 6, 126, -18), (px - 11, 50, -26)], 1.2, INK)
    g.flat((px, 126, 0), 40, 9, c)
    g.plate([(px - 34, 134, 22), (px + 38, 134, 22), (px + 18, 194, 22), (px - 14, 194, 22)], dim(c, .3))
    g.tube(at(262), at(60), 5.8, 8.8, col=c)
    g.tube(at(262), at(254), 7.4, col=lit(c, .1))
    g.tube(at(70), at(-62), 11, col=c)
    g.tube(at(92, 20), at(-34, 20), 7.6, col=c)
    g.tube(at(92, 20), at(82, 20), 8.8, col=lit(c, .08))
    for d in (58, 0):
        g.plate([at(d, 29), at(d - 9, 29), at(d - 9, -13), at(d, -13)], lit(c, .05), 1.15, .75, ink=.7)
    g.plate([at(-54, 16), at(-94, 16), at(-94, -16), at(-54, -16)], c, 1.25, .75)
    g.rod([at(-90, -8, -14), at(-84, -30, -14)], 3, STEEL)
    g.plate([(px - 32, 134, -22), (px + 40, 134, -22), (px + 20, 196, -22), (px - 16, 196, -22)], c, 1.22, .76)
    g.studs((px - 24, 140, -22), (px + 32, 140, -22), 7, .9)
    g.disc((px + 1, 180, -22), 13, lit(c, .06))
    g.disc((px + 1, 180, -22), 5.5, STEEL)
    g.disc((px + 28, 150, -26), 16, c, hole=0)                                    # elevating arc and dials
    g.disc((px + 28, 150, -26), 11, (188, 184, 164), 1.05, .9, ink=.6)
    g.wire([(px + 28, 150, -26), (px + 34, 158, -26)], 1.2, INK)
    g.rod([(px - 30, 152, -28), (px + 58, 142, -28)], 5, dim(c, .1))
    g.handwheel((px - 30, 152, -30), 17)
    g.handwheel((px + 58, 142, -30), 14)
    g.rod([(px - 36, 188, -26), (px + 26, 204, -26)], 3, STEEL)
    g.tube((px - 44, 187, -26), (px - 20, 193, -26), 4.2, col=STEEL)
    near()
    return g.picture()


def three_seven():
    """3.7 inch: tube 470 raised 4 degrees, big recuperator above, counterweight at the breech, broad cross carriage."""
    g, c = Gun(-6, 672, 440, 42, 614), KHAKI
    px = 372
    at = along((px, 196), 4)
    near = cross_base(g, px, 252, 44, c, 22, 104)
    g.flat((px + 4, 44, 0), 98, 12, c)
    g.flat((px + 4, 56, 0), 84, 5, lit(c, .04))
    g.plate([(px - 62, 60, 40), (px + 78, 60, 40), (px + 44, 206, 40), (px - 20, 206, 40)], dim(c, .32))
    g.tube(at(346), at(140), 8, 11.5, col=c)
    g.tube(at(346), at(334), 10.4, col=lit(c, .1))
    g.tube(at(150), at(-86), 15, col=c)
    g.tube(at(148), at(138), 16.8, col=lit(c, .06))
    g.plate([at(150, -14), at(-70, -14), at(-70, -27), at(136, -27)], dim(c, .1), 1.1, .7)
    g.tube(at(146, 31), at(-60, 31), 12.4, col=c)                                # recuperator
    g.tube(at(146, 31), at(134, 31), 14, col=lit(c, .08))
    for d in (112, 52, -34):
        g.plate([at(d, 45), at(d - 12, 45), at(d - 12, -22), at(d, -22)], lit(c, .05), 1.15, .75, ink=.7)
    g.plate([at(-78, 24), at(-128, 24), at(-128, -24), at(-78, -24)], c, 1.25, .72)
    g.plate([at(-104, 23), at(-108, 23), at(-108, -23), at(-104, -23)], dim(c), ink=.3)
    g.plate([at(-82, 60), at(-132, 60), at(-132, 27), at(-82, 27)], dim(c, .08), 1.2, .75)   # counterweight
    g.studs(at(-88, 54), at(-126, 54), 4, 1.1)
    g.plate([(px - 64, 60, -40), (px + 82, 60, -40), (px + 74, 116, -40), (px + 40, 212, -40), (px - 18, 212, -40), (px - 54, 116, -40)], c, 1.2, .74)
    g.wire([(px - 53, 116, -40), (px + 73, 116, -40)], 1.6, INK)
    g.studs((px - 54, 68, -40), (px + 72, 68, -40), 12, 1.1)
    g.studs((px - 44, 124, -40), (px + 62, 124, -40), 9, 1.1)
    g.disc((px + 10, 188, -40), 19, lit(c, .06))
    g.disc((px + 10, 188, -40), 8, STEEL)
    for x, h in ((px - 22, 142), (px + 38, 142)):                                 # dials
        g.disc((x, h, -44), 15, c)
        g.disc((x, h, -44), 10.5, (188, 184, 164), 1.05, .9, ink=.6)
        g.wire([(x, h, -44), (x + 5, h + 6, -44)], 1.4, INK)
    g.rod([(px - 58, 96, -46), (px + 88, 100, -46)], 6, dim(c, .1))
    g.handwheel((px - 58, 96, -50), 20)
    g.handwheel((px + 88, 100, -50), 20)
    for x in (px - 96, px + 104):                                                 # layers' seats
        g.rod([(x, 58, -44), (x, 74, -44)], 5, c)
        g.plate([(x - 18, 74, -52), (x + 18, 74, -52), (x + 18, 80, -34), (x - 18, 80, -34)], WOOD, 1.2, .8)
    near()
    return g.picture()


# ---------------------------------------------------------------- guns from a list of measures

def muzzle(g, at, end, r, kind, c):
    """Muzzle brake (single, double, slots) or a plain swell; end is the distance of the muzzle, r the tube there."""
    def slot(a, b, high):
        g.plate([at(a, high), at(b, high), at(b, -high), at(a, -high)], INK, 1, 1, rim=0, ink=0)
    if kind == "double":
        g.tube(at(end - 11), at(end - 21), r * 1.25, col=dim(c, .1))
        for d in (0, 17):
            g.tube(at(end - d), at(end - d - 12), r * 1.75, col=c)
            slot(end - d - 4, end - d - 9, r * .95)
    elif kind == "single":
        g.tube(at(end), at(end - 20), r * 1.7, col=c)
        slot(end - 6, end - 14, r * .95)
    elif kind == "slots":
        g.tube(at(end), at(end - 58), r * 1.4, col=c)
        for i in range(7):
            slot(end - 6 - i * 7.2, end - 9.4 - i * 7.2, r * .85)
    else:
        g.tube(at(end), at(end - 7), r * 1.18, col=lit(c, .1))


def barrel(g, at, tube, breech, kind, c, below=None, above=None, clamps=()):
    """Tube, cylinders and breech. tube: (from, to, radius, radius), below/above: (from, to, offset, radius), all along
    the bore from the trunnion, forward positive; breech: (from, to, half height)."""
    if below:
        a, b, off, r = below
        g.tube(at(a, off), at(b, off), r, col=dim(c, .1))
        g.tube(at(a, off), at(a - 9, off), r * 1.17, col=c)
    for i, (a, b, r, r2) in enumerate(tube):
        g.tube(at(a), at(b), r, r2, col=c)
        if i:
            g.tube(at(a), at(a - 6), r * 1.1, col=lit(c, .07))
    muzzle(g, at, tube[0][0], tube[0][2], kind, c)
    if above:
        a, b, off, r = above
        g.tube(at(a, off), at(b, off), r, col=c)
        g.tube(at(a, off), at(a - 8, off), r * 1.17, col=lit(c, .08))
    hi, lo = above[2] + above[3] + 1 if above else tube[-1][2] + 1, below[2] - below[3] - 1 if below else -tube[-1][2] - 1
    for d in clamps:
        g.plate([at(d, hi), at(d - 7, hi), at(d - 7, lo), at(d, lo)], lit(c, .05), 1.15, .75, ink=.7)
    a, b, h = breech
    g.plate([at(a, h), at(b, h), at(b, -h), at(a, -h)], c, 1.25, .74)
    m = a + (b - a) * .55
    g.plate([at(m, h - 1), at(m - 3, h - 1), at(m - 3, 1 - h), at(m, 1 - h)], dim(c), ink=.3)


def wheel(g, x, r, z, c, kind, near):
    """One side's wheel; kind: rim, width, holes, and "double" for twin tyres or a number of broad spokes."""
    rim, wide, holes, more = kind
    col = c if near else dim(c, .35)
    z = -z if near else z - wide
    if isinstance(more, int) and more:
        g.spoked((x, r, z), r, lit(col, .06), more, .1, .7, .1, rim, RUBBER, .2, wide, far=not near)
        return
    for step in ((wide + 5, 0) if more else (0,)):
        g.tyred((x, r, z + step), r, col, rim, wide, holes=holes if near and not step else 0)


def field(seed, c, angle, bore, tube, breech, axle, kind, trail, shield=(), half=60, below=None, above=None, clamps=(),
          brake=None, sight=True, width=70, extra=None):
    """Gun on two wheels. Everything is measured from the trunnion (x to the rear), bore is its height; axle: (x, wheel
    radius); trail: (start, end, depth, depth, spread, style, spade) with start and end as (x, height), style tube, beam
    or box (one trail in the middle); shield: outline of its front and of its bent end, half: half its width."""
    x0 = tube[0][0] * cos(radians(angle))
    top = max(bore + tube[0][0] * sin(radians(angle)), max([h for line in shield for _, h in line], default=0), bore + 60) + 40
    (sx, sh), (ex, eh), deep, deep2, spread, style, blade = trail
    g = Gun(-12, x0 + ex + blade + 14, top, 56, seed)
    if c == SAND:
        g.camouflage()
    at, ax, r = along((x0, bore), angle), x0 + axle[0], axle[1]
    move = lambda pts: [(x0 + x, h) for x, h in pts]

    def leg(z0, z1, lift, col, studs):
        a, b = (x0 + sx, sh, z0), (x0 + ex, eh + lift, z1)
        if style == "tube":
            g.tube(a, b, deep / 2, deep2 / 2, col=col)
            for q in (.3, .62):
                p = [a[i] + (b[i] - a[i]) * q for i in range(3)]
                e = [a[i] + (b[i] - a[i]) * (q + .015) for i in range(3)]
                g.tube(p, e, deep * .6, col=lit(col, .07), ink=.7)
        else:
            g.beam(a, b, deep, deep2, deep * .7, col, studs)
        g.spade((b[0] + 4, b[1] - deep2 * .4, z1), blade, col)
    if style != "box":
        leg(14, spread, 7, dim(c, .25), 0)
    wheel(g, ax, r, width, c, kind, False)
    near = g.shield(move(shield[0]), move(shield[1]), half, c) if shield else None
    if style == "box":
        leg(-deep * .35, -deep * .35, 0, c, 18)
    low = r * .95
    g.plate([(x0 - 34, low), (x0 + 48, low), (x0 + 40, bore - 12), (x0 - 24, bore - 10)], dim(c, .16), 1.05, .62)
    g.tube((ax, r, width - 12), (ax, r, 12 - width), r * .1, col=dim(c))
    barrel(g, at, tube, breech, brake, c, below, above, clamps)
    k = max(.8, bore / 110)
    if sight:
        a = at(-34 * k, tube[-1][2])
        g.rod([a, (a[0], a[1] + 20 * k)], 2.2 * k, STEEL)
        g.plate([(a[0] - 7 * k, a[1] + 28 * k), (a[0] + 7 * k, a[1] + 28 * k), (a[0] + 7 * k, a[1] + 18 * k), (a[0] - 7 * k, a[1] + 18 * k)], STEEL)
    if not shield:
        g.plate([(x0 - 26, low, -16), (x0 + 44, low, -16), (x0 + 24, bore + 6, -16), (x0 - 12, bore + 6, -16)], c, 1.18, .74)
        g.disc((x0 + 3, bore - 6, -16), 9 * k, lit(c, .06))
        g.disc((x0 + 3, bore - 6, -16), 4 * k, STEEL)
    g.handwheel((x0 + 34, bore - 26 * k, -20), 11 * k)
    g.handwheel((x0 + 56, bore - 32 * k, -20), 9 * k)
    if style != "box":
        leg(-16, -spread, -4, c, 18 if style == "beam" else 0)
        q = lambda t, up: (x0 + sx + (ex - sx) * t, sh + (eh - 4 - sh) * t + up, -16 - (spread - 16) * t)
        g.grip(q(.84, 0), q(.93, 0), 12)
        g.rod([q(.3, 2), q(.66, 2)], 2.6, WOOD)
    if extra:
        extra(g, x0, at, c)
    if near:
        front = move(shield[0])
        g.shadow([(front[0][0] + 12, front[0][1]), (front[0][0] + 46, front[0][1]), (front[-1][0] + 40, front[-1][1] - 4), (front[-1][0] + 8, front[-1][1])], .5)
        near()
        for a, b in zip(front, front[1:]):
            g.studs((a[0] + 5, a[1] + 5, -half), (b[0] + 5, b[1] - 5, -half), 6, .7)
    wheel(g, ax, r, width + 8, c, kind, True)
    return g.picture()


def bend(line, deep, drop=5):
    """Shield whose ends are bent to the rear by `deep`."""
    return line, line + [(x + deep, h - drop * (i == 0)) for i, (x, h) in enumerate(reversed(line))]


def pak38():
    """5 cm PaK 38: tube with brake 317, solid tyres of 76, low double shield, tubular trails; length 475."""
    return field(576, GREY, 1, 76, [(212, 70, 4.4, 6), (76, -72, 8, 8)], (-68, -108, 12), (4, 38), (.8, 13, 8, 0),
                 ((22, 48), (246, 14), 11, 9, 88, "tube", 28), bend([(-34, 34), (-18, 78), (14, 108)], 26), 72, (92, -62, -13, 6.5),
                 brake="double", width=70)


def pak40():
    """7.5 cm PaK 40: tube with brake 370, solid tyres of 86, angular double shield 125 high; length 618."""
    return field(577, GREY, 1, 92, [(250, 84, 5.6, 7.6), (90, -86, 9.6, 9.6)], (-80, -124, 15), (8, 43), (.8, 16, 6, 0),
                 ((26, 58), (348, 16), 15, 12, 104, "beam", 36), bend([(-42, 36), (-26, 84), (20, 128)], 34), 82, (112, -78, -16, 8),
                 brake="double", width=78)


def m1937():
    """45 mm M1932/37: tube L/46 = 207, wheels of 76 with pneumatic tyres, upright shield 120, thin tubular trails; 405."""
    return field(582, RUSSIAN, 1, 71, [(134, 44, 3.4, 4.6), (48, -48, 6, 6)], (-44, -74, 10), (6, 38), (.62, 15, 0, 0),
                 ((20, 46), (250, 12), 9, 7, 74, "tube", 24), bend([(-20, 34), (-10, 82), (10, 120)], 24), 62, (70, -40, -11, 5), width=62)


def zis2():
    """57 mm ZiS-2: tube L/73 = 416 without brake, wheels of 88, flat-topped shield 137, tubular trails; length 700."""
    return field(583, RUSSIAN, 2, 90, [(278, 90, 4.2, 6), (96, -96, 8, 8)], (-90, -138, 14), (16, 44), (.6, 18, 6, 0),
                 ((28, 56), (384, 14), 12, 10, 104, "tube", 36), bend([(-34, 40), (-22, 84), (4, 137)], 30), 80, (130, -84, -15, 7.6),
                 (84, -60, 15, 6), (90, 20), width=76)


def f22():
    """76.2 mm F-22: tube L/51 = 390 without brake, large wheels of 106, shield 160, riveted trails; length 712."""
    return field(584, RUSSIAN, 6, 106, [(262, 96, 5.2, 7.4), (104, -80, 9.6, 9.6)], (-74, -128, 16), (14, 53), (.62, 19, 8, 0),
                 ((28, 68), (420, 18), 18, 14, 112, "beam", 42), bend([(-28, 58), (-14, 104), (16, 158)], 32), 80, (150, -90, -18, 8.6),
                 clamps=(120, 30), width=80)


def bs3():
    """100 mm BS-3: tube with brake L/60 = 596, twin tyres of 98, rounded shield 150, heavy trails; length 937."""
    return field(585, RUSSIAN, 5, 116, [(414, 120, 7.4, 10.4), (128, -132, 13, 13)], (-124, -182, 20), (34, 49), (.52, 21, 6, "double"),
                 ((44, 72), (508, 20), 24, 18, 124, "beam", 54), bend([(-50, 46), (-36, 94), (-4, 140), (14, 152)], 44), 98,
                 (170, -110, -22, 11), (130, -80, 22, 9), (150, 30), "double", width=94)


def m30():
    """122 mm M-30: tube L/22.7 = 280, cylinders above and below, wheels of 120, high raked shield, riveted trails; 590."""
    return field(600, RUSSIAN, 3, 116, [(186, 84, 8.6, 9.8), (92, -58, 12.4, 12.4)], (-52, -98, 19), (2, 60), (.68, 19, 0, 0),
                 ((32, 74), (394, 20), 21, 16, 110, "beam", 46), bend([(-48, 58), (-38, 108), (-2, 150), (34, 176)], 26, 8), 78,
                 (146, -66, -22, 10), (128, -48, 22, 8.6), (104, 34), width=80)


def ml20():
    """152 mm ML-20: tube with slotted brake 493, upright balancing cylinders, metal wheels of 122, box trails; 810."""
    def horns(g, x, at, c):
        g.tube((x - 22, 108, -30), (x - 12, 236, -30), 11, 10, col=c)
        g.tube((x - 12.6, 230, -30), (x - 11.6, 246, -30), 7, col=lit(c))
        g.tube((x - 18.6, 150, -30), (x - 17.8, 158, -30), 12.6, col=lit(c, .06))
    return field(601, RUSSIAN, 3, 140, [(348, 110, 10.4, 13), (118, -92, 16.5, 16.5)], (-86, -142, 25), (6, 61), (.1, 24, 0, 8),
                 ((44, 88), (482, 22), 28, 21, 128, "beam", 60), bend([(-60, 64), (-46, 112), (-24, 158)], 26), 60,
                 (236, -96, -29, 13), (150, -70, 28, 10), (120, 40), "slots", width=92, extra=horns)


def m3_37():
    """37 mm M3: tube L/53.5 = 210, low flat shield, large tyres of 74, light trails; length 392."""
    return field(586, AMERICAN, 1, 70, [(122, 36, 2.8, 4), (42, -52, 5.4, 5.4)], (-48, -80, 9.4), (6, 37), (.55, 15, 5, 0),
                 ((22, 44), (252, 12), 10, 8, 72, "beam", 26), bend([(-22, 36), (-8, 92)], 18), 54, (60, -40, -10, 5), width=62)


def m1_57():
    return six_pounder(587, AMERICAN, False)


def m5():
    """3 inch M5: tube L/50 = 400 without brake, cylinder above, tyres of 108, plain sloping shield, heavy trails; 710."""
    return field(588, AMERICAN, 6, 112, [(264, 92, 6, 8.6), (100, -96, 11, 11)], (-88, -140, 19), (18, 54), (.55, 22, 6, 0),
                 ((36, 70), (420, 18), 20, 15, 116, "beam", 46), bend([(-40, 62), (-20, 104), (14, 150)], 40), 88, (108, -76, -20, 9.4),
                 (112, -56, 21, 8), (96, 24), width=82)


def m2a1():
    """105 mm M2A1: tube L/22 = 236, long cradle, cylinder above, tyres of 106, two-part shield, box trails; length 599."""
    return field(602, AMERICAN, 3, 112, [(152, 66, 7.8, 8.8), (74, -52, 11, 11)], (-46, -88, 18), (4, 53), (.55, 21, 6, 0),
                 ((30, 70), (430, 18), 20, 15, 114, "beam", 44), bend([(-44, 48), (-34, 94), (-8, 150)], 28), 84, (136, -58, -20, 9),
                 (116, -50, 21, 8.4), (94, 26), width=82)


def bofors37():
    """37 mm Bofors: tube L/45 = 171, tyres of 74, broad shield raked back over its whole height, tubular trails; 304."""
    return field(685, BELGIAN, 1, 68, [(100, 40, 3, 4), (46, -40, 5.6, 5.6)], (-36, -68, 9.6), (10, 37), (.52, 15, 6, 0),
                 ((22, 46), (184, 12), 9, 7, 68, "tube", 24), bend([(-44, 28), (-22, 68), (12, 112)], 20), 58, (62, -34, -10.4, 5.2), width=60)


def k18_17():
    """17 cm K 18 on the Moerser carriage: tube L/50 = 853, tyred metal wheels of 132, one box trail on a round firing plate."""
    def plate(g, x, at, c):
        g.plate([(x - 60, 96, -40), (x + 150, 104, -40), (x + 190, 74, -40), (x + 120, 52, -40), (x - 50, 56, -40)], c, 1.15, .72)
        g.studs((x - 50, 88, -40), (x + 140, 96, -40), 15, 1.2)
        g.flat((x + 10, 1, 0), 98, 9, dim(c, .1))
    return field(596, GREY, 3, 176, [(545, 210, 12, 16), (222, -210, 20, 20)], (-200, -292, 30), (6, 66), (.1, 26, 0, 8),
                 ((-20, 116), (486, 46), 52, 34, 0, "box", 66), below=(280, -230, -34, 16), above=(236, -180, 33, 13),
                 clamps=(210, 90, -60), width=100, extra=plate)


def k18_15():
    """15 cm K 18: tube L/55 = 825, box trail to 440 behind the axle (estimated), wheels of 162 with ten spokes, no shield."""
    def carriage(g, x, at, c):
        near = -46
        g.tube(at(96, -8, near), (x + 14, 92, near), 13, 15, col=c)             # balancing cylinder
        g.tube(at(100, -7, near), at(88, -9, near), 15.5, col=lit(c, .08))
        g.plate([(x - 58, 92, near), (x + 78, 92, near), (x + 56, 150, near), (x + 26, 186, near), (x - 22, 186, near), (x - 46, 150, near)], c, 1.2, .72)
        g.studs((x - 48, 100, near), (x + 66, 100, near), 11, 1.2)
        g.disc((x, 172, near), 17, lit(c, .08))
        g.disc((x, 172, near), 8, STEEL)
        g.handwheel((x + 78, 150, near - 6), 20)
        g.handwheel((x + 104, 124, near - 6), 15)
        g.plate([(x + 150, 122, -26), (x + 206, 114, -26), (x + 206, 114, 22), (x + 150, 122, 22)], lit(c), 1.2, 1.1)      # chest on the trail
        g.plate([(x + 150, 122, -26), (x + 206, 114, -26), (x + 206, 84, -26), (x + 150, 92, -26)], c, 1.1, .75)
        for i in range(8):                      # tread plates
            a = x + 222 + i * 20
            h = 82.5 - (a - x - 222) * .155
            g.plate([(a, h, -17), (a + 15, h - 2.3, -17), (a + 15, h - 2.3, 14), (a, h, 14)], dim(c, .3), 1.3, 1.0, ink=.5)
        g.handwheel((x + 404, 70, -26), 15)
        g.shadow([at(262, -22), at(-20, -22), at(-20, -34), at(262, -30)], .5, 3)           # the tube's on the cylinder below it
        g.shadow([at(176, 24), at(-40, 24), at(-40, 12), at(176, 14)], .45, 3)
        g.shadow([(x + 40, 116), (x + 190, 100), (x + 150, 30), (x + 60, 44)], .55, 7)       # the wheel's and the carriage's on the trail
        g.shadow([(x + 200, 68), (x + 430, 34), (x + 430, 12), (x + 200, 30)], .4, 5)
        g.shadow([(x - 60, 112), (x + 80, 112), (x + 80, 88), (x - 60, 88)], .5, 5)
    return field(595, GREY, 5, 178, [(725, 315, 13, 16), (315, -56, 21, 24)], (-48, -106, 31), (20, 81), (.13, 28, 0, 10),
                 ((-34, 122), (430, 50), 56, 36, 0, "box", 62), below=(262, -160, -39, 15), above=(176, -40, 40, 14.5),
                 clamps=(150, 60), width=88, extra=carriage)


def howitzer72():
    """7.2 inch: tube 434 raised 4 degrees, one broad box trail, very large tyres of 156, no shield."""
    return field(599, KHAKI, 4, 150, [(306, 120, 14, 18), (128, -84, 21, 21)], (-78, -128, 28), (8, 78), (.42, 38, 8, 0),
                 ((-10, 104), (440, 36), 46, 32, 0, "box", 62), below=(176, -84, -34, 15), above=(150, -70, 32, 11), clamps=(120, 30),
                 width=96)


def heavy_american(seed, tube, breech):
    """155 mm and 8 inch on the M1 carriage: twin tyres of 104 on two axles, slanting balancing cylinders, split trails."""
    c, angle, bore = AMERICAN, 4, 164
    x = tube[0][0] * cos(radians(angle))
    g = Gun(-12, x + 590, bore + tube[0][0] * sin(radians(angle)) + 70, 66, seed)
    at, axles = along((x, bore), angle), (x - 122, x - 6)
    g.beam((x + 40, 88, 22), (x + 500, 34, 138), 32, 24, 22, dim(c, .25))
    g.spade((x + 506, 24, 138), 64, dim(c, .25))
    for ax in axles:
        wheel(g, ax, 52, 92, c, (.5, 25, 6, "double"), False)
    g.plate([(x - 168, 92), (x + 74, 96), (x + 66, 62), (x - 160, 60)], dim(c, .2), 1.05, .65)
    g.plate([(x - 52, 88), (x + 72, 88), (x + 52, 150), (x + 14, 178), (x - 26, 160)], dim(c, .16), 1.05, .62)
    barrel(g, at, tube, breech, None, c, (190, -120, -33, 15), (150, -84, 32, 11), (150, 40, -40))
    g.tube(at(128, -22, -30), (x + 34, 112, -30), 9, 11, col=c)                  # balancing cylinder
    g.plate([(x - 42, 86, -34), (x + 66, 86, -34), (x + 44, 150, -34), (x + 16, 176, -34), (x - 16, 164, -34)], c, 1.18, .74)
    g.studs((x - 32, 94, -34), (x + 58, 94, -34), 9, 1.2)
    g.disc((x + 8, 154, -34), 13, lit(c, .06))
    g.disc((x + 8, 154, -34), 6, STEEL)
    g.handwheel((x + 70, 122, -44), 17)
    g.handwheel((x + 104, 112, -44), 14)
    g.beam((x + 34, 92, -28), (x + 500, 22, -146), 36, 27, 24, c, 20)
    g.grip((x + 392, 38, -119), (x + 436, 32, -130), 16)
    g.spade((x + 508, 8, -148), 76, c)
    for ax in axles:
        wheel(g, ax, 52, 112, c, (.5, 25, 6, "double"), True)
    return g.picture()


def long_tom():
    """155 mm M1: tube L/45 = 711."""
    return heavy_american(603, [(530, 190, 11.4, 16), (200, -130, 20, 20)], (-122, -186, 29))


def howitzer8():
    """8 inch M1: tube L/25 = 533, thicker."""
    return heavy_american(604, [(346, 170, 16.5, 19), (180, -122, 23, 23)], (-114, -184, 32))


def rockets(seed, c, n, r, ring, length):
    """Nebelwerfer: n open tubes in a ring on the carriage of the PaK 36, raised 22 degrees, a stay under the front."""
    g = Gun(-10, 372, 176, 40, seed)
    if c == SAND:
        g.camouflage()
    at = along((98, 92), 22)
    g.tube((132, 48, 10), (306, 20, 70), 5, 4.4, col=dim(c, .3))
    g.spade((310, 14, 70), 26, dim(c, .3))
    g.tyred((118, 42, 46), 42, dim(c, .35), .56, 16)
    g.tube((74, 62, 20), (40, 4, 34), 3, col=dim(c, .3))
    g.plate([(88, 44), (150, 42), (142, 78), (98, 84)], dim(c, .16), 1.05, .65)
    spots = sorted(((ring * sin(2 * pi * i / n + pi / 2), ring * cos(2 * pi * i / n + pi / 2)) for i in range(n)), key=lambda p: -p[1])
    a, b = length * .62, -length * .38
    for off, z in spots:
        g.tube(at(a, off, z), at(b, off, z), r, col=c)
        g.tube(at(a, off, z), at(a - 4, off, z), r * 1.07, col=lit(c, .1))
        x, h = at(b, off, z)[:2]
        g.tube((x, h, z), at(b - 5, off, z), r * .5, col=dim(STEEL))
    e = ring + r + 1.5
    for d in (a - 22, 4, b + 16):
        g.plate([at(d, e, -ring), at(d - 5, e, -ring), at(d - 5, -e, -ring), at(d, -e, -ring)], lit(c, .06), 1.2, .7, ink=.7)
    g.plate([(96, 52, -20), (140, 50, -20), (124, 88, -20), (106, 90, -20)], c, 1.18, .74)
    g.disc((114, 80, -20), 6, STEEL)
    g.handwheel((144, 74, -24), 10)
    g.rod([(134, 90, -22), (134, 112, -22)], 2, STEEL)
    g.plate([(128, 120, -22), (140, 120, -22), (140, 110, -22), (128, 110, -22)], STEEL)
    g.tube((74, 60, -18), (36, 2, -36), 3.4, col=c)
    g.plate([(26, -1, -36), (46, -1, -36), (42, 4, -36), (30, 4, -36)], c)
    g.tube((130, 46, -14), (306, 12, -78), 5.6, 5, col=c)
    for q in (.35, .7):
        p = lambda t: (130 + 176 * t, 46 - 34 * t, -14 - 64 * t)
        g.tube(p(q), p(q + .02), 6.8, col=lit(c, .07), ink=.7)
    g.spade((310, 8, -80), 30, c)
    g.tyred((118, 42, -50), 42, c, .56, 16, holes=8)
    return g.picture()


def nebel41():
    """15 cm Nebelwerfer 41: six tubes of 130."""
    return rockets(608, GREY, 6, 9.2, 18.4, 132)


def nebel42():
    """21 cm Nebelwerfer 42: five wider tubes of 130."""
    return rockets(609, SAND, 5, 12.6, 21.6, 132)


def pak43():
    """8.8 cm PaK 43 on its cross mount, wheels off: tube with brake 661, long raked shield 170 high, very low."""
    c = SAND
    g = Gun(-12, 760, 214, 50, 578)
    g.camouflage()
    x = 432
    at = along((x, 106), 1)
    near = cross_base(g, x + 14, 262, 34, c, 17, 108)
    g.flat((x + 14, 34, 0), 74, 10, c)
    end = g.shield([(x - 66, 42), (x - 48, 84), (x + 22, 170)], [(x - 66, 40), (x - 48, 84), (x + 22, 172), (x + 66, 164), (x + 32, 100), (x + 14, 42)], 90, c)
    g.plate([(x - 40, 44), (x + 74, 44), (x + 60, 88), (x - 24, 92)], dim(c, .16), 1.05, .65)
    barrel(g, at, [(430, 190, 7.2, 9.4), (198, -148, 12, 12)], (-140, -204, 20), "double", c, (176, -120, -20, 10.5), (150, -96, 20, 8), (150, 60))
    g.rod([(x + 52, 124), (x + 52, 150)], 2.6, STEEL)
    g.plate([(x + 43, 158), (x + 61, 158), (x + 61, 147), (x + 43, 147)], STEEL)
    g.handwheel((x + 66, 76, -26), 14)
    g.handwheel((x + 94, 72, -26), 12)
    g.shadow([(x - 40, 46), (x + 34, 46), (x + 90, 150), (x + 40, 164)], .5)
    end()
    g.studs((x - 42, 92, -90), (x + 24, 164, -90), 10, .9)
    g.wire([(x - 48, 84, -90), (x + 26, 84, -90)], 1.6, INK)
    near()
    return g.picture()


# ---------------------------------------------------------------- more anti-aircraft guns

def flak(seed, c, angle, bore, tube, breech, brake, below, above, clamps, base, foot, plate=0, shield=()):
    """Heavy anti-aircraft gun. base: "cross" or a pair (axle distance, wheel radius) for a carriage that keeps its wheels;
    foot: (half length, height, depth, reach) of the cross; plate: radius of a crew platform; shield: outline of its side."""
    half, high, deep, reach = foot
    fore = tube[0][0] * cos(radians(angle))
    x = max(fore, half + 20)
    g = Gun(-14 + x - max(fore, half + 26), x + max(half + 40, -breech[1] + 40), bore + tube[0][0] * sin(radians(angle)) + 40, 56, seed)
    if c == SAND:
        g.camouflage()
    at = along((x, bore), angle)
    wheels = base != "cross"
    if wheels:
        for q in (-base[0], base[0]):
            g.tyred((x + q, base[1], 58), base[1], dim(c, .35), .56, 20)
            g.tube((x + q, base[1], 54), (x + q, base[1], -54), 5, col=dim(c))
    near = cross_base(g, x, half, high, c, deep, reach)
    if plate:
        g.flat((x, high - 2, 0), plate, 5, dim(c, .06))
        g.studs((x - plate * .8, high + 3, -plate * .55), (x + plate * .8, high + 3, -plate * .55), 24, .8)
    g.flat((x, high, 0), 74, 10, c)
    g.flat((x, high + 10, 0), 62, 5, lit(c, .04))
    b = high + 14
    g.plate([(x - 46, b, 30), (x + 58, b, 30), (x + 32, bore + 14, 30), (x - 16, bore + 14, 30)], dim(c, .32))
    barrel(g, at, tube, breech, brake, c, below, above, clamps)
    g.plate([(x - 48, b, -30), (x + 60, b, -30), (x + 54, (b + bore) / 2, -30), (x + 30, bore + 18, -30), (x - 14, bore + 18, -30), (x - 40, (b + bore) / 2, -30)],
            c, 1.2, .74)
    g.studs((x - 40, b + 7, -30), (x + 52, b + 7, -30), 10, 1)
    g.disc((x + 8, bore, -30), 15, lit(c, .06))
    g.disc((x + 8, bore, -30), 6.5, STEEL)
    m = (b + bore) / 2 - 2
    for q in (-18, 32):
        g.disc((x + q, m, -34), 11.5, c)
        g.disc((x + q, m, -34), 8, (188, 184, 164), 1.05, .9, ink=.6)
        g.wire([(x + q, m, -34), (x + q + 4, m + 5, -34)], 1.2, INK)
    g.rod([(x - 46, m - 8, -36), (x + 70, m - 6, -36)], 5, dim(c, .1))
    g.handwheel((x - 48, m - 8, -40), 15)
    g.handwheel((x + 72, m - 6, -40), 15)
    for q in (-76, 92):
        g.rod([(x + q, b, -34), (x + q, b + 14, -34)], 4, c)
        g.plate([(x + q - 14, b + 14, -42), (x + q + 14, b + 14, -42), (x + q + 14, b + 19, -28), (x + q - 14, b + 19, -28)], WOOD, 1.2, .8)
    if shield:
        pts = [(x + p, h, -56) for p, h in shield]
        g.plate(pts, c, 1.28, .84)
        g.studs((pts[0][0] + 6, pts[0][1] + 6, -56), (pts[1][0] + 6, pts[1][1] - 6, -56), 9, 1)
    if wheels:
        for q in (-base[0], base[0]):
            g.tyred((x + q, base[1], -64), base[1], c, .56, 20, holes=6)
    near()
    return g.picture()


def flak41():
    """8.8 cm FlaK 41: tube L/74 = 655 raised 2 degrees, trunnions low over the turntable, shield, cross mount."""
    return flak(611, SAND, 2, 126, [(478, 210, 7.4, 10), (218, -124, 13.5, 13.5)], (-116, -178, 24), "none", (220, -110, -24, 12), (170, -96, 24, 10),
                (180, 80), "cross", (236, 38, 20, 104), 0, [(-92, 58), (-70, 186), (-24, 190), (8, 150), (4, 58)])


def aa76():
    """76 mm M1938: tube L/55 = 419 raised 4 degrees, no brake, four-wheeled carriage."""
    return flak(615, RUSSIAN, 4, 138, [(286, 110, 5.6, 8), (118, -76, 11, 11)], (-70, -126, 19), None, (150, -70, -19, 9), (116, -60, 20, 8), (110, 30),
                (158, 46), (196, 56, 17, 84))


def aa85():
    """85 mm 52-K: tube with brake 469 raised 5 degrees, four-wheeled carriage."""
    return flak(616, RUSSIAN, 5, 142, [(330, 120, 6.4, 9), (128, -80, 12, 12)], (-74, -132, 20), "double", (160, -74, -21, 9.6), (124, -64, 22, 8.6),
                (116, 30), (164, 47), (202, 56, 17, 84))


def aa3():
    """3 inch M3: tube L/50 = 402 raised 5 degrees, round perforated crew platform on outriggers."""
    return flak(617, AMERICAN, 5, 150, [(270, 100, 5.6, 8.2), (108, -76, 11, 11)], (-70, -124, 19), None, (120, -66, -19, 9), (128, -60, 20, 8),
                (110, 30), "cross", (176, 30, 14, 92), 134)


def aa90():
    """90 mm M1: tube L/50 = 473 raised 4 degrees, low mount on a broad crew platform with long outriggers."""
    return flak(618, AMERICAN, 4, 144, [(328, 120, 7, 10), (130, -86, 13.4, 13.4)], (-78, -140, 23), None, (170, -80, -24, 11), (150, -70, 24, 10),
                (136, 40), "cross", (246, 38, 18, 108), 128)


UNITS = [((579,), two_pounder), ((580,), six_pounder), ((581,), seventeen_pounder), ((590,), frc47), ((591,), sa34),
         ((593,), breda), ((592,), mle1897), ((597,), twentyfive_pounder), ((598,), medium55), ((606,), neutral105),
         ((612,), bofors40), ((613,), three_inch), ((614,), three_seven),
         ((576,), pak38), ((577,), pak40), ((578,), pak43), ((595,), k18_15), ((596,), k18_17), ((608,), nebel41), ((609,), nebel42), ((611,), flak41),
         ((582,), m1937), ((583,), zis2), ((584,), f22), ((585,), bs3), ((600,), m30), ((601,), ml20), ((615,), aa76), ((616,), aa85),
         ((586,), m3_37), ((587,), m1_57), ((588,), m5), ((602,), m2a1), ((603,), long_tom), ((604,), howitzer8), ((617,), aa3), ((618,), aa90),
         ((599,), howitzer72), ((685,), bofors37)]


def draw():
    """Yields (unit numbers, picture, length in metres)."""
    for numbers, gun in UNITS:
        yield (numbers, *gun())


def preview(cols=3, w=620, h=400):
    """Every gun large, and beside it at the size of the nearest rank in battle."""
    things = list(draw())
    sheet = Image.new("RGBA", (cols * w, -(-len(things) // cols) * h))
    for i, (_, im, _) in enumerate(things):
        x, y = i % cols * w, i // cols * h
        big = im.copy()
        big.thumbnail((w - 170, h - 30), Image.Resampling.LANCZOS)
        sheet.alpha_composite(big, (x + 12, y + (h - big.height) // 2))
        small = im.resize((120, round(im.height * 120 / im.width)), Image.Resampling.LANCZOS)
        sheet.alpha_composite(small, (x + w - 138, y + h - 40 - small.height))
    sheet.save(PREVIEW)


if __name__ == "__main__":
    preview()
