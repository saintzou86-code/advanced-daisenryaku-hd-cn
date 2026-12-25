"""Wheeled vehicles, self-propelled guns and trains drawn in code: seen from the left, facing left.

draw() yields ((unit numbers), RGBA picture cropped to its box, length in metres); the length is that of the
whole picture, guns included. Everything is built in centimetres: x from the nose to the right, y up from the
ground. The camera stands 10 degrees above the horizon, so a surface that lies `deep` away from the viewer is
raised by deep * BACK. Dimensions stand at the head of every function; what no source gives was placed by eye
from photographs. Run this file to write art/hd/units/drawn-cars-preview.png.
"""
from math import cos, hypot, pi, radians, sin
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from vehicles import LAY, Pen, arc, extra_rows, halved, mirrored, track_belt, trimmed

PREVIEW = Path(__file__).resolve().parents[2] / "art" / "hd" / "units" / "drawn-cars-preview.png"
SS = 2                                          # drawn at twice the size, then reduced
WIDTH = 1200                                    # of a finished picture
BACK = sin(radians(10))

INK = (17, 19, 16)
GREEN, OLIVE, BRONZE, SAND = (72, 81, 55), (95, 91, 62), (88, 91, 67), (112, 113, 92)
STEEL, RUBBER, WOOD, CANVAS, DARK = (104, 107, 108), (50, 50, 52), (124, 98, 66), (112, 107, 78), (30, 32, 28)
RED = (126, 52, 42)
UNITS = []


def unit(*numbers):
    def keep(f):
        UNITS.append((numbers, f))
        return f
    return keep


def mix(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


def dim(col, t=.35):
    return mix(col, INK, t)


def lit(col, t=.15):
    return mix(col, (255, 255, 235), t)


def curve(pts, n=8):
    """Smooth line through the points (Catmull-Rom)."""
    p = [np.array(q, float) for q in pts]
    p = [2 * p[0] - p[1]] + p + [2 * p[-1] - p[-2]]
    out = [tuple(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
           for a, b, c, d in zip(p, p[1:], p[2:], p[3:]) for t in np.arange(n) / n]
    return out + [tuple(p[-2])]


def ring(x, y, r, ry=None, n=64):
    ry = r if ry is None else ry
    return [(x + r * cos(2 * pi * i / n), y + ry * sin(2 * pi * i / n)) for i in range(n)]


def roll(v, lo, hi):
    """Brightness round a cylinder, v from 0 at its upper to 1 at its lower edge."""
    s = np.clip(2 * v - 1, -1, 1)
    return lo + (hi - lo) * np.clip(.5 * np.sqrt(1 - s * s) - .86 * s, 0, 1) ** .8


class Car(Pen):
    """A Pen that draws in centimetres and gives every part volume, wear, a lit edge and an ink line."""

    def __init__(self, x0, x1, top, seed, width=WIDTH):
        self.k = width / (x1 - x0) * SS
        w, h = int((x1 - x0 + 20) * self.k), int((top + 20) * self.k)
        self.room = room = extra_rows(w)
        self.x0, self.top = x0 - 10, top + 10 + room / self.k
        super().__init__(w, h + room, seed)
        cloud = lambda step: mirrored(np.asarray(Image.fromarray(self.rng.normal(0, 1, (h // step + 3, w // step + 3)).astype("float32"))
                                                 .resize((w, h), Image.Resampling.BICUBIC)), room)
        self.wear = cloud(3) * .04 + cloud(8) * .035 + cloud(36) * .045 + cloud(120) * .04
        spots = cloud(6)
        self.wear += .13 * (spots > 2) - .2 * (spots < -1.95)

    def px(self, p):
        return (p[0] - self.x0) * self.k, (self.top - p[1]) * self.k

    def paint(self, pts, col, shade, holes=(), rim=1.0, ink=1.0, wear=1.0):
        """pts in cm; shade gives the brightness for pixel grids (x, y) of the canvas."""
        q = [self.px(p) for p in pts]
        w, h = self.im.size
        x0, y0 = max(0, int(min(p[0] for p in q)) - 8), max(0, int(min(p[1] for p in q)) - 8)
        x1, y1 = min(w, int(max(p[0] for p in q)) + 9), min(h, int(max(p[1] for p in q)) + 9)
        if x1 <= x0 or y1 <= y0:
            return
        m = Image.new("L", (x1 - x0, y1 - y0))
        d = ImageDraw.Draw(m)
        d.polygon([(x - x0, y - y0) for x, y in q], fill=255)
        for hole in holes:
            d.polygon([(x - x0, y - y0) for x, y in map(self.px, hole)], fill=0)
        yy, xx = np.mgrid[y0:y1, x0:x1]
        rgb = np.array(col, float) * (shade(xx, yy) * (1 + wear * self.wear[y0:y1, x0:x1]))[..., None]
        if rim:
            soft = m.filter(ImageFilter.GaussianBlur(1.2))
            up = np.asarray(ImageChops.offset(soft, 3, 3), float) / 255
            low = np.asarray(ImageChops.offset(soft, -3, -3), float) / 255
            rgb = rgb + (np.clip(1 - up, 0, 1) * 55 * rim)[..., None]
            rgb = rgb * (1 - np.clip(1 - low, 0, 1) * .45 * rim)[..., None]
        out = Image.fromarray(np.clip(rgb, 0, 255).astype("uint8")).convert("RGBA")
        out.putalpha(m)
        if ink:
            line = Image.new("RGBA", m.size, INK + (255,))
            line.putalpha(m.filter(ImageFilter.MaxFilter(2 * max(1, round(1.7 * ink)) + 1)))
            self.im.alpha_composite(line, (x0, y0))
        self.im.alpha_composite(out, (x0, y0))

    def plate(self, pts, col, top=1.12, bot=.8, **kw):
        """Flat plate, a little lighter above than below."""
        ys = [self.px(p)[1] for p in pts]
        a, b = min(ys), max(ys)
        self.paint(pts, col, lambda x, y: top + (bot - top) * np.clip((y - a) / max(1, b - a), 0, 1), **kw)

    def round(self, pts, col, lo=.45, hi=1.3, **kw):
        """Body rounded across its height."""
        ys = [self.px(p)[1] for p in pts]
        a, b = min(ys), max(ys)
        self.paint(pts, col, lambda x, y: roll((y - a) / max(1, b - a), lo, hi), **kw)

    def tube(self, p, q, r, r2=None, col=GREEN, lo=.42, hi=1.5, **kw):
        """Cylinder or cone from p to q."""
        r2 = r if r2 is None else r2
        dx, dy = q[0] - p[0], q[1] - p[1]
        n = max(1e-6, hypot(dx, dy))
        nx, ny = -dy / n, dx / n
        if ny < 0 or (ny == 0 and nx > 0):
            nx, ny = -nx, -ny                   # points up, to the light

        def shade(x, y):
            x, y = x / self.k + self.x0 - p[0], self.top - y / self.k - p[1]
            t = np.clip((x * dx + y * dy) / n ** 2, 0, 1)
            return roll(.5 - (x * nx + y * ny) / (r + (r2 - r) * t) / 2, lo, hi)
        self.paint([(p[0] + nx * r, p[1] + ny * r), (q[0] + nx * r2, q[1] + ny * r2),
                    (q[0] - nx * r2, q[1] - ny * r2), (p[0] - nx * r, p[1] - ny * r)], col, shade, **kw)

    def disc(self, x, y, r, col, ry=None, top=1.2, bot=.72, **kw):
        self.plate(ring(x, y, r, ry), col, top, bot, **kw)

    def solid(self, pts, deep, col, top=1.12, bot=.78, roof=1.0, **kw):
        """Side face (clockwise from its lower left corner) and the surfaces behind its upper edges."""
        up, last = deep * BACK, None
        edges = [(a, b) for a, b in zip(pts, pts[1:] + pts[:1]) if b[0] > a[0] + .01]
        for a, b in edges:
            self.plate([a, (a[0], a[1] + up), (b[0], b[1] + up), b], INK, 1, 1, ink=.8, rim=0)
        for a, b in edges:
            slope = (b[1] - a[1]) / (b[0] - a[0])
            k = roof * (1.42 - .14 * min(1, slope / .3) if slope > 0 else 1.42 + .36 * max(-1, slope / .5))
            self.plate([a, (a[0], a[1] + up), (b[0], b[1] + up), b], col, k, k * .93, ink=0, rim=0)
            if last is not None and abs(slope - last) > .3:
                self.seam(a, (a[0], a[1] + up))
            last = slope
        self.plate(pts, col, top, bot, **kw)

    def drum(self, x0, x1, y0, y1, col, cone=0, hatch=True):
        """Upright cylinder, narrower above by `cone` on either side: turrets, domes, chimneys."""
        q = (x1 - x0) / 2
        cx, ry, ty = (x0 + x1) / 2, q * BACK, (q - cone) * BACK
        side = [(cx - q * cos(a), y0 - ry * sin(a)) for a in np.linspace(0, pi, 24)]
        top = [(cx + (q - cone) * cos(a), y1 - ty * sin(a)) for a in np.linspace(0, pi, 24)]
        a, b = self.px((x0, 0))[0], self.px((x1, 0))[0]
        self.paint(side + top, col, lambda x, y: roll(.12 + .88 * np.clip((x - a) / (b - a), 0, 1), .62, 1.22))
        self.disc(cx, y1, q - cone, col, ty, top=1.45, bot=1.3, ink=.8, rim=.5)
        if hatch:
            self.disc(cx + q * .1, y1, (q - cone) * .5, lit(col), ty * .5, top=1.25, bot=1.1, ink=.6)

    def stroke(self, pts, w, col=INK, alpha=255):
        """w in cm."""
        q, w = [self.px(p) for p in pts], max(1, round(w * self.k))
        d, x0, y0 = (self.im, 0, 0) if alpha == 255 else self.layer(q, w + 2)
        ImageDraw.Draw(d).line([(x - x0, y - y0) for x, y in q], fill=tuple(map(int, col)) + (alpha,), width=w, joint="curve")
        if alpha < 255:                         # only on what is already drawn
            under = self.im.getchannel("A").crop((x0, y0, x0 + d.width, y0 + d.height))
            d.putalpha(ImageChops.multiply(d.getchannel("A"), under))
            self.im.alpha_composite(d, (x0, y0))

    def layer(self, q, pad):
        """Empty picture for the surroundings of the pixels q, and its place."""
        x0, y0 = max(0, int(min(p[0] for p in q) - pad)), max(0, int(min(p[1] for p in q) - pad))
        x1, y1 = min(self.im.width, int(max(p[0] for p in q) + pad) + 1), min(self.im.height, int(max(p[1] for p in q) + pad) + 1)
        return Image.new("RGBA", (max(1, x1 - x0), max(1, y1 - y0))), x0, y0

    def seam(self, *pts):
        """Joint of two plates."""
        o = 2.2 / self.k
        self.stroke([(x + o, y - o) for x, y in pts], 2.4 / self.k, (255, 255, 240), 55)
        self.stroke(pts, 2.8 / self.k, INK, 200)

    def bolts(self, a, b, n, r=0):
        r = r * self.k or 2.6
        layer, x0, y0 = self.layer([self.px(a), self.px(b)], r + 4)
        d = ImageDraw.Draw(layer)
        for i in range(n):
            t = i / max(1, n - 1)
            x, y = self.px((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
            x, y = x - x0, y - y0
            d.ellipse((x - r, y - r + 1.5, x + r + 1, y + r + 2), fill=(12, 13, 12, 175))
            d.ellipse((x - r, y - r, x + r - 1, y + r - 1), fill=(255, 255, 240, 80))
        self.im.alpha_composite(layer, (x0, y0))

    def dark(self, pts, strength=.45, blur=4):
        """Shadow that one part throws on what is already drawn."""
        m = Image.new("L", self.im.size)
        ImageDraw.Draw(m).polygon([self.px(p) for p in pts], fill=int(255 * strength))
        m = ImageChops.multiply(m.filter(ImageFilter.GaussianBlur(blur * SS)), self.im.getchannel("A"))
        s = Image.new("RGBA", self.im.size, (10, 11, 9, 0))
        s.putalpha(m)
        self.im.alpha_composite(s)

    def glass(self, pts):
        self.plate(pts, (78, 92, 98), 1.35, .7, wear=.4)
        x0, x1 = min(p[0] for p in pts), max(p[0] for p in pts)
        y0, y1 = min(p[1] for p in pts), max(p[1] for p in pts)
        self.stroke([(x0 + (x1 - x0) * .25, y0 + (y1 - y0) * .2), (x0 + (x1 - x0) * .5, y1 - (y1 - y0) * .15)],
                    (x1 - x0) * .1, (220, 232, 236), 90)

    def slots(self, x0, x1, y0, y1, n, lean=0):
        """Louvres."""
        for i in range(n):
            x = x0 + (x1 - x0) * i / (n - 1)
            self.seam((x, y0), (x + lean, y1))

    def done(self):
        im = halved(self.im, self.room)
        a = im.getchannel("A").point(lambda v: 0 if v < 10 else v)
        im.putalpha(a)
        im = trimmed(im)
        return im, round(im.width * SS / self.k / 100, 2)

    # ---- running gear

    def wheel(self, x, r, col, y=None, rim=.6, hub=.2, holes=0, lugs=30, spokes=0, near=True, deep=150):
        """Rubber tyred wheel on the ground; the far one is only a dark shape."""
        y = r if y is None else y
        if not near:
            y += deep * BACK
            self.disc(x, y, r, (36, 36, 37), top=1.0, bot=.7)
            self.disc(x, y, r * rim, dim(col, .6), top=.9, bot=.7)
            return
        self.disc(x, y, r, RUBBER, top=1.4, bot=.8)
        for i in range(lugs):
            a = 2 * pi * i / lugs
            self.stroke([(x + r * .88 * cos(a), y + r * .88 * sin(a)), (x + r * .99 * cos(a + .07), y + r * .99 * sin(a + .07))],
                        r * .04, (17, 17, 18))
        self.plate(ring(x, y, r * .85), (60, 60, 62), 1.3, .8, holes=[ring(x, y, r * rim)], ink=.3, rim=.4)
        self.disc(x, y, r * rim, col, top=1.05, bot=1.0)
        self.disc(x, y, r * rim * .84, dim(col, .2), top=.75, bot=1.2, ink=.5)
        for i in range(spokes):
            a = 2 * pi * (i + .5) / spokes
            self.tube((x, y), (x + r * rim * .86 * cos(a), y + r * rim * .86 * sin(a)), r * .085, r * .06, col=col, rim=.4, ink=.6)
        for i in range(holes):
            a = 2 * pi * (i + .5) / holes
            self.disc(x + r * rim * .62 * cos(a), y + r * rim * .62 * sin(a), r * .07, DARK, rim=0, ink=0)
        self.disc(x, y, r * hub * 1.45, col, top=1.15, bot=.85, ink=.6)
        self.disc(x, y, r * hub * .8, lit(col), ink=.6)
        for i in range(6):
            a = pi * i / 3
            self.disc(x + r * hub * 1.12 * cos(a), y + r * hub * 1.12 * sin(a), r * .024, DARK, rim=0, ink=0)

    def fender(self, pts, th, col, deep=30):
        """Mudguard along the points: its top surface and its near lip."""
        up = deep * BACK
        self.plate(pts + [(x, y + up) for x, y in reversed(pts)], col, 1.4, 1.1, ink=.8, rim=.5)
        self.plate(pts + [(x, y - th) for x, y in reversed(pts)], col, 1.12, .8, ink=.8)

    def belt(self, path, th=5, step=13):
        """Closed track; path clockwise in cm."""
        track_belt(self, [self.px(p) for p in path], round(th * self.k), max(12, round(step * self.k)))

    def road(self, x, y, r, col, tyre=.2, holes=0, ribs=0):
        """Road wheel of a tank; tyre 0 is an all-steel wheel."""
        self.disc(x, y, r, RUBBER if tyre else dim(STEEL, .35), top=1.35, bot=.8)
        q = r * (1 - (tyre or .1))
        self.disc(x, y, q, col, top=1.15, bot=.9, ink=.6)
        self.disc(x, y, q * .82, dim(col, .22), top=.8, bot=1.2, ink=.5)
        for i in range(ribs):
            a = 2 * pi * (i + .5) / ribs
            self.tube((x + q * .25 * cos(a), y + q * .25 * sin(a)), (x + q * .84 * cos(a), y + q * .84 * sin(a)), r * .055, col=col, ink=.5, rim=.4)
        for i in range(holes):
            a = 2 * pi * i / holes
            self.disc(x + q * .56 * cos(a), y + q * .56 * sin(a), r * .1, DARK, rim=0, ink=0)
        self.disc(x, y, r * .3, col, ink=.6)
        self.disc(x, y, r * .17, lit(col), ink=.5)

    def sprocket(self, x, y, r, col, teeth=14, holes=6):
        for i in range(teeth):
            a = 2 * pi * i / teeth
            self.disc(x + r * cos(a), y + r * sin(a), r * .1, dim(STEEL, .2), rim=.4, ink=.6)
        self.disc(x, y, r * .97, dim(col, .1), top=1.15, bot=.85)
        self.disc(x, y, r * .74, dim(col, .3), top=.8, bot=1.15, ink=.5)
        for i in range(holes):
            a = 2 * pi * (i + .5) / holes
            self.disc(x + r * .53 * cos(a), y + r * .53 * sin(a), r * .13, DARK, rim=0, ink=0)
        self.disc(x, y, r * .3, col, ink=.6)
        self.disc(x, y, r * .15, lit(col), ink=.5)


def lamp(k, x, y, r=9, col=GREEN):
    """Headlamp from the side: bowl behind, glass in front."""
    k.plate([(x - r * .5, y - r)] + curve([(x - r * .5, y + r), (x + r * .6, y + r * .8), (x + r * 1.3, y), (x + r * .6, y - r * .8), (x - r * .5, y - r)]),
            col, 1.3, .7, ink=.8)
    k.disc(x - r * .5, y, r * .3, (196, 202, 196), r, 1.1, .8, ink=.8)


@unit(291)
def ba6():
    """BA-6: 4.90 x 2.07 x 2.36 m, tyres 6.50-20 (84 cm), GAZ-AAA axles; the side photograph of the maker gives
    the axles at 52, 345 and 440, turret and gun."""
    k, c = Car(0, 490, 262, 291), GREEN
    for x in (52, 345, 440):
        k.wheel(x, 42, c, near=False)
    k.plate([(20, 60), (20, 88), (470, 88), (478, 50), (300, 42), (90, 42)], DARK, .9, .6)
    k.tube((85, 46), (330, 46), 5, col=dim(c))
    # hull: bonnet, driver's front plate, roof, sloped tail
    k.solid([(14, 70), (12, 112), (22, 122), (150, 138), (166, 140), (196, 176), (440, 178), (486, 112), (484, 78), (300, 70)], 128, c)
    k.seam((150, 137), (152, 72))
    k.seam((196, 175), (196, 74))
    k.seam((290, 176), (290, 74))
    k.seam((152, 112), (484, 112))
    k.slots(72, 128, 92, 118, 8, 2)
    k.plate([(206, 86), (206, 158), (252, 158), (252, 86)], c, 1.14, .92)
    k.plate([(214, 136), (214, 150), (240, 150), (240, 136)], lit(c), 1.1, .9, ink=.7)
    k.stroke([(218, 143), (236, 143)], 2.5)
    k.disc(246, 118, 2.6, STEEL, ink=.6)
    for a, b, n in (((18, 116), (146, 132), 14), ((200, 170), (438, 172), 24), ((296, 82), (478, 86), 18), ((156, 78), (156, 132), 6),
                    ((201, 80), (201, 168), 8), ((296, 118), (296, 170), 5), ((300, 107), (480, 107), 16)):
        k.bolts(a, b, n)
    k.plate([(174, 146), (194, 170), (199, 170), (199, 146)], lit(c), 1.1, .85, ink=.7)
    # turret with its bustle; 45 mm gun over the bonnet
    k.dark([(300, 182), (470, 182), (462, 166), (310, 168)], .5)
    k.tube((228, 206), (318, 206), 3.4, 4.6, col=c)
    k.tube((226, 206), (233, 206), 4.4, col=c)
    k.round([(304, 194), (300, 200), (300, 214), (304, 220), (326, 224), (326, 190)], c)
    k.solid([(400, 184), (400, 224), (464, 224), (464, 190)], 70, c, 1.1, .72)
    k.drum(314, 428, 188, 230, c, 1)
    k.bolts((434, 218), (460, 218), 4)
    k.bolts((434, 194), (460, 195), 4)
    k.plate([(352, 204), (352, 214), (372, 214), (372, 204)], lit(c), ink=.7)
    k.stroke([(355, 209), (369, 209)], 2.4)
    k.disc(392, 206, 5, dim(c, .2), ink=.8)
    # front: bumper, lamp, wing; spare wheel turning free on the hull
    k.wheel(170, 41, c, y=62, holes=6)
    k.tube((2, 62), (24, 62), 4, col=dim(c, .1))
    lamp(k, 12, 104, 9, c)
    k.wheel(52, 42, c, holes=6)
    k.fender(curve([(2, 70), (14, 90), (44, 98), (84, 94), (108, 74), (122, 62)]), 5, c)
    for x in (345, 440):
        k.wheel(x, 42, c, holes=6)
    k.fender([(284, 66), (306, 98), (470, 98), (489, 74)], 6, c)
    k.bolts((310, 95), (468, 95), 14)
    k.plate([(118, 58), (118, 64), (136, 64), (136, 58)], dim(c, .1), ink=.7)
    return k.done()


def zis(k, c, deep=205):
    """Front of the ZiS-5 and ZiS-6: tyres 34 x 7 (90 cm), front axle 78 behind the bumper, cab to 2.16 m."""
    k.wheel(78, 45, c, near=False)
    k.plate([(40, 58), (40, 78), (310, 78), (310, 58)], DARK, .9, .6)
    k.solid([(50, 78), (49, 146), (54, 151), (186, 157), (186, 78)], 84, c)
    k.plate([(44, 80), (43, 146), (50, 150), (53, 80)], STEEL, 1.2, .7)
    k.seam((56, 126), (186, 130))
    k.slots(96, 158, 94, 122, 11)
    k.disc(48, 156, 4, STEEL, ink=.8)
    k.solid([(182, 74), (182, 157), (192, 210), (304, 212), (304, 74)], 150, c)
    k.solid([(176, 208), (178, 217), (308, 218), (308, 211)], 156, dim(c, .1), 1.1, .8)
    k.plate([(204, 80), (204, 202), (284, 202), (284, 80)], c, 1.14, .9)
    k.glass([(211, 160), (211, 196), (277, 196), (277, 160)])
    k.seam((204, 154), (284, 154))
    k.stroke([(264, 142), (278, 142)], 3, STEEL)
    k.bolts((290, 84), (290, 204), 9)
    k.tube((14, 62), (48, 62), 5, col=dim(c, .1))
    lamp(k, 36, 122, 11, c)
    k.wheel(78, 45, c, holes=6)
    k.fender(curve([(16, 72), (26, 96), (56, 110), (96, 108), (130, 86), (158, 60), (178, 54)]) + [(306, 54)], 5, c, 46)


def bed(k, x0, x1, y0, y1, col, boards=3, posts=6, deep=205):
    """Open cargo bed with plank sides."""
    k.solid([(x0, y0), (x0, y1), (x1, y1), (x1, y0)], deep, dim(col, .25), 1.1, .85, roof=.62)
    for i in range(boards):
        a, b = y0 + (y1 - y0) * i / boards, y0 + (y1 - y0) * (i + 1) / boards
        k.plate([(x0, a + .8), (x0, b - .8), (x1, b - .8), (x1, a + .8)], col, 1.14, .88, ink=.6)
    for i in range(posts):
        x = x0 + 5 + (x1 - x0 - 14) * i / (posts - 1)
        k.plate([(x, y0 - 6), (x, y1 + 1), (x + 5, y1 + 1), (x + 5, y0 - 6)], dim(col, .18), 1.25, .8, ink=.7)
        k.bolts((x + 2.5, y0 + 5), (x + 2.5, y1 - 5), 3)
    k.plate([(x0, y0 - 9), (x0, y0 - 1), (x1, y0 - 1), (x1, y0 - 9)], DARK, 1.2, .8, ink=.8)


@unit(566)
def zis5():
    """ZiS-5: 6.06 x 2.24 x 2.16 m, wheelbase 3.81 m, tyres 34 x 7."""
    k, c = Car(0, 606, 222, 566), GREEN
    k.wheel(459, 45, c, near=False)
    k.plate([(300, 62), (300, 86), (596, 86), (596, 62)], DARK, 1, .7)
    zis(k, c)
    k.tube((330, 66), (384, 66), 13, col=dim(c, .1))
    bed(k, 318, 604, 94, 156, c, 4, 7)
    k.wheel(459, 45, c, holes=6)
    k.plate([(398, 78), (398, 84), (404, 84), (404, 60), (398, 60)], dim(c), ink=.7)
    k.plate([(596, 70), (596, 80), (608, 80), (608, 70)], STEEL, ink=.8)
    return k.done()


@unit(292)
def ba64():
    """BA-64: 3.66 x 1.74 x 1.90 m, wheelbase 2.13 m, tyres 7.00-16 (77 cm); faces from the maker's side view."""
    k, c = Car(0, 366, 200, 292), GREEN
    for x in (70, 283):
        k.wheel(x, 38, c, near=False, deep=140)
    k.plate([(20, 54), (30, 74), (330, 74), (330, 46), (60, 40)], DARK, .9, .6)
    k.wheel(330, 36, c, y=126, holes=6)
    # lower facet leans inwards below, the upper one inwards above the ridge
    k.plate([(14, 76), (10, 90), (118, 104), (330, 108), (352, 98), (330, 58), (120, 54)], c, .86, .58)
    k.solid([(10, 90), (18, 98), (118, 118), (172, 158), (290, 158), (330, 110), (352, 98), (330, 106), (118, 102)], 92, c, 1.16, .95)
    k.seam((118, 118), (126, 103))
    k.seam((172, 157), (180, 104))
    k.seam((250, 157), (252, 105))
    k.seam((180, 104), (184, 57))
    k.seam((252, 105), (252, 57))
    k.stroke([(148, 131), (164, 143)], 3)
    k.plate([(192, 128), (194, 140), (222, 140), (222, 128)], lit(c), ink=.7)
    k.stroke([(198, 134), (217, 134)], 2.4)
    k.plate([(190, 64), (190, 98), (244, 99), (244, 64)], c, .95, .7)
    k.disc(236, 84, 2.4, STEEL, ink=.6)
    k.slots(36, 92, 78, 90, 9)
    for a, b, n in (((20, 94), (114, 112), 11), ((184, 150), (286, 150), 11), ((184, 110), (326, 111), 14), ((132, 60), (322, 62), 16)):
        k.bolts(a, b, n)
    # open turret with its machine gun
    k.dark([(184, 158), (286, 158), (280, 146), (192, 148)], .45)
    k.tube((150, 184), (206, 180), 1.7, col=STEEL)
    k.tube((174, 182), (206, 180), 3, col=dim(STEEL, .3))
    k.solid([(192, 160), (206, 186), (268, 186), (282, 160)], 62, c, 1.18, .82, roof=.42)
    k.seam((224, 185), (218, 161))
    k.seam((252, 185), (258, 161))
    k.bolts((204, 180), (270, 180), 8)
    lamp(k, 26, 112, 7, c)
    k.wheel(70, 38, c, holes=6)
    k.wheel(283, 38, c, holes=6)
    k.fender([(4, 74), (30, 96), (96, 96), (128, 66)], 6, c, 30)
    k.fender([(226, 66), (254, 96), (318, 96), (340, 72)], 6, c, 30)
    return k.done()


@unit(293)
def greyhound():
    """M8: 5.00 x 2.54 x 2.25 m, axles 2.03 and 1.22 m apart, tyres 9.00-20 (100 cm)."""
    k, c = Car(0, 500, 250, 293), OLIVE
    for x in (92, 295, 417):
        k.wheel(x, 50, c, near=False, deep=190)
    k.plate([(30, 60), (40, 92), (480, 92), (486, 62), (400, 46), (100, 46)], DARK, .9, .6)
    k.solid([(18, 74), (6, 92), (128, 146), (150, 150), (452, 150), (494, 134), (490, 88), (462, 70), (150, 66)], 168, c)
    k.seam((150, 149), (150, 68))
    k.seam((10, 94), (150, 118), (490, 118))
    # drivers' hood with its flaps
    k.solid([(92, 134), (110, 160), (166, 164), (186, 151)], 110, c, 1.16, .95)
    k.plate([(118, 143), (120, 156), (146, 157), (146, 143)], lit(c), ink=.7)
    k.stroke([(123, 150), (142, 150)], 2.6)
    # engine deck: grilles and exhaust
    k.slots(392, 446, 154, 176, 9, 4)
    k.tube((462, 160), (488, 150), 6, col=(98, 80, 62))
    # turret, 37 mm gun, .50 on its ring
    k.dark([(198, 152), (352, 152), (344, 138), (208, 138)], .5)
    k.tube((92, 190), (208, 190), 2.8, 4, col=c)
    k.tube((90, 190), (96, 190), 3.6, col=c)
    k.round([(190, 180), (186, 190), (190, 201), (222, 208), (222, 174)], c)
    k.drum(202, 340, 162, 202, c, 6, hatch=False)
    k.disc(271, 202, 54, DARK, 54 * BACK, 1.2, .8, ink=.8)
    k.tube((282, 204), (282, 232), 3.5, col=dim(c, .1))
    k.tube((196, 234), (266, 234), 1.8, col=STEEL)
    k.tube((236, 234), (282, 234), 3.4, col=dim(STEEL, .3))
    k.plate([(280, 227), (280, 241), (312, 241), (312, 227)], dim(STEEL, .4))
    k.bolts((214, 192), (328, 192), 12)
    # sand shields hang over the wheels
    k.fender([(20, 92), (44, 110), (134, 110), (156, 84)], 16, c, 44)
    k.solid([(236, 84), (252, 122), (474, 122), (494, 84), (462, 84), (448, 98), (266, 98), (254, 84)], 40, c)
    k.seam((358, 121), (358, 99))
    k.bolts((258, 115), (470, 115), 17)
    k.plate([(166, 72), (166, 102), (226, 102), (226, 72)], c, 1.1, .8)
    k.seam((196, 101), (196, 73))
    lamp(k, 30, 122, 8, c)
    for x in (92, 295, 417):
        k.wheel(x, 50, c, holes=8, rim=.56)
    k.dark([(240, 98), (490, 98), (490, 86), (240, 86)], .4, 3)
    return k.done()


def tilt(k, x0, x1, y0, y1, col=CANVAS, bows=5, deep=180):
    """Canvas cover over its bows."""
    pts = [(x0, y0)] + curve([(x0, y1 - 14), (x0 + 5, y1 - 3), (x0 + 16, y1)], 5)
    n = bows - 1
    for i in range(n):
        a, b = x0 + 16 + (x1 - x0 - 32) * i / n, x0 + 16 + (x1 - x0 - 32) * (i + 1) / n
        pts += curve([(a, y1), ((a + b) / 2, y1 - 4), (b, y1)], 4)[1:]
    pts += curve([(x1 - 16, y1), (x1 - 5, y1 - 3), (x1, y1 - 14)], 5)[1:] + [(x1, y0)]
    k.solid(pts, deep, col, 1.18, .82, roof=.86)
    for i in range(bows):
        x = x0 + 14 + (x1 - x0 - 28) * i / n
        k.stroke([(x, y0 + 4), (x, y1 - 6)], 5, (20, 20, 14), 60)
        k.stroke([(x - 2.5, y0 + 4), (x - 2.5, y1 - 5)], 2, (250, 246, 220), 70)
    for i in range(n):
        a, b = x0 + 20 + (x1 - x0 - 36) * i / n, x0 + 8 + (x1 - x0 - 28) * (i + 1) / n
        k.stroke(curve([(a, y1 - 16), ((a * 2 + b) / 3, y0 + (y1 - y0) * .5), (b, y0 + 14)]), 2.4, (20, 20, 12), 55)
        k.stroke(curve([(b, y1 - 20), ((a + b * 2) / 3, y0 + (y1 - y0) * .55), (a, y0 + 10)]), 2, (250, 246, 220), 38)


@unit(567)
def gmc():
    """GMC CCKW 353: 6.48 x 2.24 m, cab 2.20 m, cover 2.80 m, front axle to the bogie 4.17 m, tyres 7.50-20 (94 cm)."""
    k, c = Car(0, 648, 290, 567), OLIVE
    for x in (84, 445, 557):
        k.wheel(x, 47, c, near=False)
    k.plate([(30, 60), (30, 84), (640, 84), (640, 62)], DARK, .9, .6)
    k.solid([(44, 80), (44, 132), (52, 142), (100, 150), (184, 154), (184, 80)], 96, c)
    k.plate([(36, 78), (36, 136), (44, 140), (48, 78)], c, 1.2, .8)
    for y in range(84, 134, 8):
        k.stroke([(35, y), (48, y)], 2)
    k.slots(104, 168, 104, 134, 10)
    k.seam((56, 112), (184, 116))
    k.solid([(180, 72), (180, 154), (196, 206), (290, 210), (290, 72)], 170, c)
    k.solid(curve([(184, 204), (196, 215), (240, 220), (286, 218), (293, 208)]) + [(292, 204)], 172, c, 1.15, .95)
    k.plate([(200, 78), (200, 152), (208, 200), (278, 200), (278, 78)], c, 1.14, .9)
    k.glass([(209, 156), (214, 193), (270, 193), (270, 156)])
    k.seam((200, 150), (278, 150))
    k.stroke([(256, 140), (271, 140)], 3, STEEL)
    k.tube((302, 70), (376, 70), 15, col=c)
    k.stroke([(320, 56), (320, 84)], 3)
    k.stroke([(358, 56), (358, 84)], 3)
    bed(k, 304, 648, 100, 146, c, 2, 7)
    tilt(k, 304, 648, 143, 256)
    k.tube((12, 66), (44, 66), 7, col=c)
    k.stroke(curve([(16, 70), (14, 100), (24, 128), (40, 132)]), 3.5, dim(c, .1))
    lamp(k, 30, 118, 10, c)
    for x in (84, 445, 557):
        k.wheel(x, 47, c, spokes=0, holes=6)
    k.fender(curve([(18, 84), (30, 102), (58, 110), (106, 106), (142, 78), (164, 58)]) + [(290, 58)], 6, c, 44)
    k.plate([(186, 60), (186, 74), (288, 74), (288, 60)], dim(c, .1), 1.1, .8)
    return k.done()


def loop(circles, th=5):
    """Track round the given (x, y, r): their convex hull."""
    pts = sorted((x + (r + th / 2) * cos(pi * i / 24), y + (r + th / 2) * sin(pi * i / 24)) for x, y, r in circles for i in range(48))
    def half(ps):
        out = []
        for p in ps:
            while len(out) > 1 and (out[-1][0] - out[-2][0]) * (p[1] - out[-2][1]) - (out[-1][1] - out[-2][1]) * (p[0] - out[-2][0]) <= 0:
                out.pop()
            out.append(p)
        return out[:-1]
    return (half(pts) + half(pts[::-1]))[::-1]


def tracks(k, circles, col, th=5, deep=200, side=None, step=13):
    """Far track, inner side and the near belt; `side` is the lower edge of the hull side seen above the wheels."""
    path = loop(circles, th)
    k.plate([(x, y + deep * BACK * .8) for x, y in path], DARK, .7, .5)
    k.plate(path, DARK, 1.0, .6)
    if side:
        x0, x1 = min(c[0] for c in circles), max(c[0] for c in circles)
        k.plate([(x0, side), (x0, max(p[1] for p in path)), (x1, max(p[1] for p in path)), (x1, side)], dim(col, .3), .8, .7, ink=.5)
    k.belt(path, th, step)


@unit(533)
def katyusha():
    """BM-13-16 on ZiS-6: truck 6.06 m, rails 5 m in eight pairs, rockets 1.42 m x 13.2 cm; axles by eye from photographs."""
    k, c = Car(0, 640, 330, 533), GREEN
    for x in (410, 516):
        k.wheel(x, 45, c, near=False)
    k.plate([(300, 62), (300, 86), (600, 86), (600, 62)], DARK, 1, .7)
    zis(k, c)
    # low platform with lockers, turntable and lifting frame
    k.solid([(318, 84), (318, 108), (606, 108), (606, 84)], 205, c)
    k.solid([(326, 108), (326, 136), (400, 136), (400, 108)], 120, c)
    k.seam((363, 135), (363, 109))
    k.drum(420, 520, 112, 126, dim(c, .1), 0, hatch=False)
    k.tube((470, 124), (400, 208), 5, col=c)
    k.tube((540, 112), (540, 156), 5, col=c)
    k.tube((470, 122), (540, 152), 4, col=dim(c, .1))
    # rails, the far ones first; slope 15 degrees
    s = .268
    y = lambda x: 152 + (606 - x) * s
    for i in range(7, -1, -1):
        up = i * 26 * BACK
        col = mix(c, INK, .05 + i * .035)
        for x in (470, 324, 178):               # rockets on top of the rail
            a, b = (x, y(x) + 16 + up), (x + 104, y(x + 104) + 16 + up)
            k.tube(a, b, 6.2, col=mix((112, 116, 104), INK, i * .04), ink=.7)
            k.tube((x - 26, y(x - 26) + 16 + up), a, 1.2, 6.2, col=mix((112, 116, 104), INK, i * .04), ink=.7)
            k.plate([(x + 84, y(x + 84) + 11 + up), (x + 88, y(x + 88) + 25 + up), (x + 104, y(x + 104) + 27 + up), (x + 104, y(x + 104) + 9 + up)],
                    mix((96, 100, 90), INK, i * .04), ink=.6)
        k.plate([(114, y(114) - 9 + up), (114, y(114) + 7 + up), (606, y(606) + 7 + up), (606, y(606) - 9 + up)], col, 1.3, .8, ink=.8,
                holes=[ring(x, y(x) - 1 + up, 4.2, n=20) for x in range(136, 600, 24)] if i == 0 else ())
    for x in (240, 420, 560):
        k.plate([(x, y(x) - 15), (x, y(x) + 8), (x + 7, y(x + 7) + 8), (x + 7, y(x + 7) - 15)], lit(c), 1.2, .8, ink=.8)
    k.tube((232, y(232) - 15), (566, y(566) - 15), 3.5, col=c)
    k.tube((400, 206), (470, y(470) - 15), 3.5, col=c)
    # blast plates over the cab window, jack at the tail
    k.plate([(186, 162), (194, 206), (201, 206), (196, 162)], lit(c), ink=.8)
    k.tube((588, 84), (588, 34), 5, 4, col=c)
    k.disc(588, 32, 12, c, 4)
    for x in (410, 516):
        k.wheel(x, 45, c, holes=6)
    k.fender([(352, 64), (370, 96), (560, 96), (578, 66)], 5, c)
    return k.done()


def mount(k, x, y, col, s=1.0):
    """Pedestal of an anti-aircraft gun: foot, turning column, gear housing."""
    k.disc(x, y + 3 * s, 46 * s, dim(col, .15), 9 * s)
    k.tube((x, y), (x, y + 34 * s), 20 * s, 13 * s, col=col)
    k.plate([(x - 26 * s, y + 30 * s), (x - 22 * s, y + 66 * s), (x + 16 * s, y + 70 * s), (x + 30 * s, y + 34 * s)], col, 1.15, .75)
    k.disc(x - 2 * s, y + 52 * s, 9 * s, lit(col), ink=.8)
    k.bolts((x - 20 * s, y + 35 * s), (x + 24 * s, y + 37 * s), 5)


def aim(x, y, angle):
    """Points along a gun laid at `angle` with its trunnion at (x, y): (forward, up) to the picture."""
    c, s = cos(radians(angle + LAY["deg"])), sin(radians(angle + LAY["deg"]))
    return lambda f, u=0: (x - f * c + u * s, y + f * s + u * c)


@unit(549)
def zis_aa():
    """25 mm 72-K (barrel 2.29 m) on the ZiS-5; the game calls it Zis AA, 25 mm. Lay-out on the bed by eye."""
    k, c = Car(0, 606, 268, 549), GREEN
    k.wheel(459, 45, c, near=False)
    k.plate([(300, 62), (300, 86), (596, 86), (596, 62)], DARK, 1, .7)
    zis(k, c)
    k.tube((330, 66), (384, 66), 13, col=dim(c, .1))
    k.solid([(318, 94), (318, 116), (604, 116), (604, 94)], 205, c, roof=.85)
    for x in range(330, 600, 38):
        k.plate([(x, 90), (x, 117), (x + 5, 117), (x + 5, 90)], dim(c, .18), 1.25, .8, ink=.7)
    k.solid([(330, 122), (330, 146), (376, 146), (376, 122)], 60, WOOD)
    mount(k, 474, 128, c, .92)
    p = aim(472, 192, 14)
    k.tube(p(46), p(214), 3.2, 2.1, col=dim(STEEL, .25))
    k.tube(p(214), p(236), 3.2, 4.6, col=dim(STEEL, .25))
    k.tube(p(40), p(112), 5, 4, col=c)
    k.tube(p(-6, -11), p(78, -11), 4.5, col=dim(c, .1))
    k.plate([p(-64, -9), p(-64, 9), p(46, 9), p(46, -9)], c, 1.2, .8)
    k.plate([p(-16, 9), p(-12, 30), p(12, 30), p(12, 9)], dim(STEEL, .2), 1.2, .8)
    k.bolts(p(-58, 0), p(38, 0), 8)
    k.plate([p(52, -52), p(38, 34), p(44, 35), p(59, -50)], lit(c), 1.15, .9)
    k.plate([p(50, -52), p(38, 34), p(4, 32), p(14, -48)], c, 1.18, .85)
    k.seam(p(46, -10), p(9, -10))
    k.tube((520, 160), (548, 152), 4, col=c)
    k.plate([(538, 150), (538, 160), (572, 160), (572, 150)], dim(WOOD, .2), 1.2, .8)
    k.plate([(566, 158), (572, 188), (578, 188), (573, 156)], dim(WOOD, .2), 1.2, .8)
    k.disc(506, 168, 13, STEEL, ink=.8)
    k.disc(506, 168, 9, dim(c, .2), ink=.6)
    k.wheel(459, 45, c, holes=6)
    k.plate([(596, 70), (596, 80), (608, 80), (608, 70)], STEEL, ink=.8)
    return k.done()


@unit(557)
def yag10():
    """29-K: 76 mm gun 3-K (barrel 4.19 m) on the YaG-10, 6.97 x 2.47 x 2.55 m, tyres 40 x 8 (100 cm). The game
    calls it IAG-10AA, 76.2 mm. No photograph was at hand: axles, cab and platform by eye."""
    k, c = Car(0, 697, 350, 557), GREEN
    for x in (104, 478, 604):
        k.wheel(x, 50, c, near=False)
    k.plate([(40, 66), (40, 96), (690, 96), (690, 66)], DARK, 1, .6)
    k.solid([(54, 84), (52, 164), (60, 172), (226, 178), (226, 84)], 100, c)
    k.plate([(46, 88), (45, 166), (53, 172), (58, 88)], STEEL, 1.2, .7)
    k.seam((60, 144), (226, 148))
    k.slots(110, 194, 108, 138, 13)
    k.solid([(222, 80), (222, 176), (228, 240), (346, 242), (346, 80)], 170, c)
    k.solid([(212, 238), (214, 248), (352, 250), (352, 241)], 176, dim(c, .1), 1.1, .8)
    k.plate([(242, 88), (242, 232), (328, 232), (328, 88)], c, 1.14, .9)
    k.glass([(250, 184), (250, 224), (320, 224), (320, 184)])
    k.seam((242, 178), (328, 178))
    k.stroke([(306, 164), (322, 164)], 3, STEEL)
    k.tube((14, 72), (54, 72), 6, col=dim(c, .1))
    lamp(k, 40, 138, 12, c)
    # platform with its boards let down, outriggers folded up
    k.solid([(362, 96), (362, 116), (694, 116), (694, 96)], 240, dim(c, .1), 1.1, .8, roof=.9)
    k.plate([(366, 84), (366, 112), (690, 112), (690, 84)], c, 1.1, .8)
    for x in range(388, 690, 48):
        k.plate([(x, 82), (x, 114), (x + 6, 114), (x + 6, 82)], dim(c, .18), 1.25, .8, ink=.7)
    for x in (380, 664):
        k.tube((x, 112), (x, 62), 5, col=c)
        k.disc(x, 58, 14, c, 5)
    k.solid([(372, 126), (372, 160), (420, 160), (420, 126)], 70, WOOD)
    # gun: laid at 20 degrees over the cab
    mount(k, 536, 128, c, 1.3)
    p = aim(532, 214, 20)
    k.tube(p(20), p(372), 9, 6, col=c)
    k.tube(p(366), p(378), 7.4, col=c)
    k.tube(p(20), p(150), 11.5, 10.5, col=c)
    k.tube(p(-20, 20), p(116, 20), 7, col=c)
    k.tube(p(-10, -19), p(130, -19), 8, col=dim(c, .1))
    for f in (24, 74, 112):
        k.plate([p(f, -28), p(f, 28), p(f + 7, 28), p(f + 7, -28)], lit(c), 1.15, .8, ink=.8)
    k.plate([p(-56, -15), p(-56, 16), p(20, 16), p(20, -15)], c, 1.25, .75)
    k.seam(p(-30, 15), p(-30, -14))
    k.plate([p(-104, -22), p(-104, -16), p(-50, -10), p(-50, -17)], c, 1.1, .8)
    k.disc(566, 196, 16, STEEL, ink=.8)
    k.disc(566, 196, 11, dim(c, .25), ink=.6)
    k.disc(512, 182, 12, STEEL, ink=.8)
    k.disc(512, 182, 8, dim(c, .25), ink=.6)
    for x in (104, 478, 604):
        k.wheel(x, 50, c, holes=0, spokes=6, rim=.66)
    k.fender(curve([(26, 82), (40, 108), (74, 122), (120, 120), (158, 98), (192, 70), (214, 62)]) + [(346, 62)], 6, c, 46)
    return k.done()


@unit(569)
def dukw():
    """DUKW-353: 9.45 x 2.51 m, 2.17 m without its cover, tyres 11.00-18 (107 cm), front axle to the bogie 4.17 m."""
    k, c = Car(0, 945, 262, 569), OLIVE
    for x in (258, 619, 731):
        k.wheel(x, 53, c, near=False, deep=160)
    k.plate([(170, 60), (180, 90), (860, 90), (850, 66)], DARK, .9, .6)
    hull = curve([(150, 62), (96, 84), (46, 122), (10, 160), (4, 176)], 8)
    low = [(4, 176), (60, 170), (200, 162), (880, 158), (940, 160), (936, 120), (900, 88), (850, 66), (800, 58)]
    k.solid(hull[:-1] + low, 235, c, 1.1, .7)
    # wheel openings, rubbing strakes, ribs of the bow
    for x in (258, 619, 731):
        k.plate([(x - 66, 58), (x - 62, 92), (x - 40, 112), (x + 40, 112), (x + 62, 92), (x + 66, 58)], DARK, .8, .6, rim=0)
    k.plate([(8, 166), (6, 174), (60, 168), (200, 160), (880, 156), (940, 157), (940, 149), (880, 148), (200, 152), (60, 160)], lit(c, .06), 1.25, .8, ink=.7)
    k.seam((40, 132), (190, 128), (930, 126))
    for i in range(5):
        k.stroke([(52 + i * 22, 126 - i * 11), (74 + i * 22, 98 - i * 8)], 3, dim(c), 160)
    k.seam((330, 154), (330, 64))
    k.seam((540, 154), (540, 64))
    k.bolts((60, 146), (930, 138), 46)
    # splash board, bonnet hatch, windscreen and driver's place
    k.solid([(120, 178), (130, 196), (136, 196), (132, 178)], 210, c, 1.2, .9)
    k.solid([(180, 170), (188, 184), (292, 186), (300, 168)], 150, c, 1.15, .9)
    k.slots(206, 276, 190, 206, 7)
    k.solid([(300, 164), (304, 188), (440, 190), (440, 162)], 200, c, roof=.5)
    k.solid([(306, 186), (330, 238), (338, 238), (318, 186)], 190, (92, 106, 112), 1.3, .9)
    k.stroke([(306, 186), (330, 238), (338, 238)], 4, dim(c, .1))
    k.stroke([(318, 188), (400, 188)], 3, STEEL)
    k.stroke(curve([(362, 192), (366, 208), (380, 212)]), 3, INK)
    k.plate([(392, 188), (390, 220), (420, 220), (424, 188)], dim(CANVAS, .3), 1.1, .8)
    # cargo space: coaming and cover
    k.solid([(446, 162), (446, 192), (846, 192), (846, 160)], 200, c, roof=.5)
    tilt(k, 452, 842, 188, 236, CANVAS, 6, 170)
    k.bolts((456, 184), (838, 184), 22)
    # stern: coaming, winch, stowed anchor
    k.solid([(858, 162), (858, 180), (928, 178), (930, 162)], 170, c)
    k.tube((872, 190), (912, 190), 7, col=STEEL)
    lamp(k, 104, 190, 8, c)
    k.tube((470, 168), (600, 168), 3, col=WOOD)
    for x in (258, 619, 731):
        k.wheel(x, 53, c, holes=6, lugs=26)
    for x in (258, 619, 731):
        k.dark([(x - 60, 112), (x + 60, 112), (x + 56, 92), (x - 56, 92)], .55, 4)
    return k.done()


def half(k, c, deep=195):
    """American half-track up to the back of the cab: roller to bogie 4.42 m, wheelbase 3.44 m, tyres 8.25-20 (94 cm)."""
    k.wheel(98, 47, c, near=False, deep=170)
    k.plate([(60, 56), (60, 84), (590, 84), (590, 60)], DARK, .9, .6)
    ends = [(352, 62, 27), (534, 56, 25), (398, 17, 14), (426, 17, 14), (458, 17, 14), (486, 17, 14)]
    tracks(k, ends, c, 5, 160, 74, 11)
    k.sprocket(352, 62, 26, c, 16, 8)
    k.disc(534, 56, 24, c)
    k.disc(534, 56, 18, dim(c, .3), ink=.6)
    for i in range(8):
        k.tube((534, 56), (534 + 18 * cos(pi * i / 4), 56 + 18 * sin(pi * i / 4)), 2.2, col=c, ink=.5, rim=.4)
    k.disc(534, 56, 7, lit(c), ink=.7)
    # bogie: volute spring housing, two arms, four wheels, return roller
    k.disc(442, 78, 10, c)
    k.plate([(424, 40), (430, 68), (454, 68), (460, 40)], c, 1.2, .75)
    k.plate([(388, 14), (396, 26), (428, 38), (456, 38), (488, 26), (496, 14), (486, 12), (442, 26), (398, 12)], c, 1.15, .7)
    for x in (398, 426, 458, 486):
        k.road(x, 18, 14, c, .22)
    # bonnet with its armoured side, roller, bumper
    k.tube((28, 70), (60, 70), 6, col=dim(c, .1))
    k.disc(20, 66, 19, c)
    k.disc(20, 66, 8, dim(c, .3), ink=.7)
    k.solid([(58, 76), (54, 124), (66, 134), (196, 142), (196, 76)], 120, c)
    k.seam((62, 108), (196, 112))
    k.seam((130, 137), (130, 78))
    k.bolts((68, 128), (190, 135), 12)
    for y in range(84, 124, 8):
        k.stroke([(57, y), (64, y + 1)], 2)
    # cab: raked screen, door with its flap, step
    k.solid([(192, 66), (192, 142), (206, 186), (216, 190), (290, 190), (290, 66)], deep, c, roof=.62)
    k.plate([(212, 74), (212, 142), (222, 184), (280, 184), (280, 74)], c, 1.14, .88)
    k.seam((212, 146), (280, 146))
    k.plate([(228, 156), (231, 174), (266, 174), (266, 156)], lit(c), 1.1, .9, ink=.7)
    k.stroke([(234, 165), (261, 165)], 2.6)
    k.stroke([(262, 132), (274, 132)], 3, STEEL)
    k.bolts((284, 80), (284, 184), 9)
    lamp(k, 44, 138, 8, c)
    k.wheel(98, 47, c, holes=6, lugs=26)
    k.fender(curve([(38, 84), (52, 104), (80, 112), (122, 108), (154, 86), (176, 64), (196, 58)]) + [(292, 58)], 6, c, 40)


@unit(568, 564)
def halftrack():
    """M3 / M5: 6.16 x 2.22 x 2.26 m over the roller; body side to 1.88 m. The M5's rounded rear is not shown."""
    k, c = Car(0, 616, 268, 568), OLIVE
    half(k, c)
    k.solid([(290, 88), (290, 188), (606, 188), (608, 88)], 196, c, roof=.5)
    k.seam((292, 116), (606, 116))
    for x in (350, 420, 490, 560):
        k.seam((x, 187), (x, 117))
    k.bolts((298, 182), (600, 182), 26)
    k.bolts((298, 122), (600, 122), 26)
    k.plate([(320, 90), (320, 108), (392, 108), (392, 90)], c, 1.15, .85, ink=.8)
    k.plate([(470, 90), (470, 108), (540, 108), (540, 90)], c, 1.15, .85, ink=.8)
    k.dark([(290, 88), (608, 88), (608, 76), (290, 76)], .5, 3)
    # rack at the tail, bows for the cover, machine gun on its ring
    k.plate([(606, 96), (606, 146), (616, 146), (616, 96)], dim(c, .1), 1.2, .8)
    k.solid([(262, 206), (262, 214), (340, 214), (340, 206)], 80, dim(c, .15), roof=.5)
    k.tube((300, 190), (300, 236), 3.5, col=dim(c, .1))
    k.tube((196, 240), (276, 240), 1.8, col=STEEL)
    k.tube((236, 240), (292, 240), 3.4, col=dim(STEEL, .3))
    k.plate([(290, 233), (290, 247), (326, 247), (326, 233)], dim(STEEL, .4))
    return k.done()


@unit(551)
def m15():
    """M15A1: 6.01 m with roller, 2.64 m high; 37 mm M1A2 with two .50 above it in a turning box shield."""
    k, c = Car(0, 606, 300, 551), OLIVE
    half(k, c)
    k.solid([(290, 88), (290, 116), (600, 116), (602, 88)], 196, c)
    k.bolts((298, 110), (594, 110), 24)
    k.dark([(290, 88), (604, 88), (604, 76), (290, 76)], .5, 3)
    p = aim(404, 206, 16)
    for u, r in ((18, 1.8), (6, 1.8)):          # machine guns with their perforated jackets
        k.tube(p(60, u), p(148, u), r, col=STEEL)
        k.tube(p(20, u), p(92, u), 3.6, col=dim(STEEL, .3))
    k.tube(p(20, -10), p(170, -10), 4.4, 3, col=c)
    k.tube(p(166, -10), p(174, -10), 4, col=c)
    # shield: front cut open for the guns, side with a flap
    k.solid([(352, 120), (352, 176), (392, 214), (398, 240), (590, 240), (604, 176), (596, 120)], 196, c, roof=.45)
    k.plate([(392, 188), (392, 238), (412, 238), (412, 188)], DARK, .9, .7)
    k.seam((354, 176), (603, 176))
    k.seam((462, 239), (462, 122))
    k.bolts((404, 233), (584, 233), 15)
    k.bolts((360, 128), (592, 128), 19)
    k.bolts((360, 169), (598, 169), 19)
    k.plate([(486, 188), (486, 226), (566, 226), (570, 188)], c, 1.15, .9, ink=.8)
    k.dark([(352, 120), (596, 120), (596, 108), (352, 108)], .5, 3)
    return k.done()


@unit(552)
def m16():
    """M16: 6.50 m with winch in the data, drawn with the roller (6.16 m), 2.62 m high; four .50 in the M45 mount."""
    k, c = Car(0, 616, 300, 552), OLIVE
    half(k, c)
    k.solid([(290, 88), (290, 152), (606, 152), (608, 88)], 196, c, roof=.5)
    # upper flaps let down outside
    k.plate([(312, 122), (312, 153), (600, 153), (600, 122)], c, 1.18, .92)
    k.seam((456, 152), (456, 123))
    k.bolts((320, 147), (592, 147), 22)
    k.plate([(320, 90), (320, 110), (392, 110), (392, 90)], c, 1.15, .85, ink=.8)
    k.plate([(470, 90), (470, 110), (540, 110), (540, 90)], c, 1.15, .85, ink=.8)
    k.dark([(290, 88), (608, 88), (608, 76), (290, 76)], .5, 3)
    # mount: base, shield, guns in pairs with their drum chests
    k.drum(414, 520, 156, 172, dim(c, .1), 0, hatch=False)
    k.solid([(430, 172), (424, 214), (444, 240), (500, 240), (512, 172)], 60, c, 1.15, .8)
    k.seam((444, 238), (452, 174))
    p = aim(462, 208, 10)
    for u in (20, -14):
        for side, q in ((14, .3), (0, .1)):     # far pair first
            k.tube(p(60, u + side), p(186, u + side), 1.9, col=dim(STEEL, q))
            k.tube(p(30, u + side), p(112, u + side), 3.8, col=dim(STEEL, .2 + q))
            k.plate([p(-46, u + side - 7), p(-46, u + side + 7), p(32, u + side + 7), p(32, u + side - 7)], dim(STEEL, .3 + q), 1.2, .8)
        k.disc(*p(-14, u - 2), 19, c)
        k.disc(*p(-14, u - 2), 13, dim(c, .2), top=.8, bot=1.15, ink=.6)
        k.disc(*p(-14, u - 2), 4, lit(c), ink=.6)
    return k.done()


def torsion(k, wheels, r, ends, rollers, col, tyre=.2, holes=0, ribs=0, th=5, side=60, deep=230, rr=11, step=13, y=None):
    """Tank running gear; ends = ((x, y, r) of the driving sprocket, (x, y, r) of the idler)."""
    y = r + th if y is None else y
    tracks(k, list(ends) + [(x, y, r) for x in wheels] + [(x, ry + rr - q, q) for x, ry in rollers for q in (rr,)], col, th, deep, side, step)
    for x, ry in rollers:
        k.disc(x, ry, rr, RUBBER if tyre else dim(STEEL, .2))
        k.disc(x, ry, rr * .6, col, ink=.6)
    (sx, sy, sr), (ix, iy, ir) = ends
    k.sprocket(sx, sy, sr * .95, col, 15, 6)
    k.disc(ix, iy, ir, dim(col, .05))
    k.disc(ix, iy, ir * .74, dim(col, .28), top=.8, bot=1.15, ink=.6)
    for i in range(6):
        a = pi * (i + .5) / 3
        k.disc(ix + ir * .5 * cos(a), iy + ir * .5 * sin(a), ir * .13, DARK, rim=0, ink=0)
    k.disc(ix, iy, ir * .3, lit(col), ink=.6)
    n = len(wheels)
    for i, x in enumerate(wheels):              # swing arms behind the wheels
        k.tube((x, y), (x + (26 if i < n else -26), y + 14), 5, col=dim(col, .2), ink=.7)
    for x in wheels:
        k.road(x, y, r, col, tyre, holes, ribs)


@unit(553)
def m19():
    """M19: chassis of the M24, 5.81 x 2.93 x 2.96 m with rear stowage; five road wheels (64 cm), sprocket in front,
    twin 40 mm in an open turret at the tail; outlines from the maintenance manual's section."""
    k, c = Car(0, 586, 318, 553), OLIVE
    torsion(k, (112, 200, 292, 382, 470), 32, ((46, 64, 27), (536, 52, 27)), ((158, 86), (292, 88), (426, 86)), c, .2, side=70, y=37)
    k.solid([(28, 84), (10, 98), (70, 142), (140, 148), (360, 150), (560, 146), (566, 104), (560, 96)], 200, c)
    k.seam((140, 147), (140, 98))
    k.plate([(76, 128), (84, 140), (118, 143), (118, 130)], lit(c), ink=.7)
    k.disc(118, 156, 20, c, 6)
    k.slots(176, 250, 152, 184, 11, 4)
    k.slots(272, 346, 152, 184, 11, 4)
    k.tube((160, 124), (300, 126), 3, col=WOOD)
    k.plate([(300, 104), (300, 138), (352, 138), (352, 104)], c, 1.15, .85, ink=.8)
    # guns: far one behind; the shield stands up behind the breeches
    p = aim(420, 222, 6)
    for off, q in ((17, .22), (0, 0)):
        k.tube(p(60, off), p(236, off), 6, 4, col=dim(c, q))
        k.tube(p(236, off), p(258, off), 4.4, 7.5, col=dim(c, q))
        k.tube(p(40, off), p(110, off), 8, col=dim(c, q))
        k.plate([p(-20, off - 14), p(-20, off + 14), p(52, off + 12), p(52, off - 12)], dim(c, q), 1.2, .78)
        k.plate([p(-10, off + 13), p(-6, off + 38), p(20, off + 38), p(24, off + 13)], dim(STEEL, .2 + q), 1.2, .8, ink=.8)
    # turret tub with ammunition racks, seat, folded shield
    k.solid([(372, 154), (366, 176), (372, 198), (574, 198), (582, 176), (574, 152)], 220, c, roof=.45)
    k.plate([(424, 196), (404, 270), (412, 274), (466, 198)], c, 1.25, .8)
    k.seam((368, 177), (580, 177))
    for x in range(400, 570, 34):
        k.seam((x, 197), (x, 178))
    k.bolts((380, 191), (568, 191), 16)
    k.disc(452, 212, 13, STEEL, ink=.8)
    k.disc(452, 212, 9, dim(c, .25), ink=.6)
    k.dark([(368, 154), (576, 154), (570, 142), (374, 142)], .5, 4)
    # sand shield and stowage at the tail
    k.fender([(8, 88), (26, 104), (560, 104), (580, 88)], 9, c, 30)
    k.bolts((40, 100), (556, 100), 26)
    k.plate([(562, 104), (562, 140), (584, 140), (584, 104)], dim(c, .08), 1.15, .8)
    lamp(k, 50, 134, 8, c)
    return k.done()


def su76_hull(k, c, wheels, end):
    """Chassis of the T-70 family lengthened to six wheels (51.5 cm), sprocket in front."""
    torsion(k, wheels, 25.7, ((44, 62, 26), (end, 50, 24)), ((wheels[0] + 38, 80), (wheels[2] + 30, 81), (wheels[4] + 26, 80)), c, .2, 0, 6, th=4.5,
            side=64, deep=215, rr=9, step=11, y=30)


@unit(492)
def su76():
    """SU-76M: 5.00 x 2.72 x 2.10 m; ZiS-3 (barrel 3.10 m without brake) ends level with the nose; six wheels, open rear."""
    k, c = Car(0, 500, 226, 492), GREEN
    su76_hull(k, c, (98, 160, 222, 284, 346, 408), 458)
    k.solid([(14, 76), (6, 86), (96, 122), (130, 126), (250, 128), (490, 128), (494, 90), (480, 84)], 190, c)
    k.seam((100, 122), (112, 92))
    k.plate([(40, 98), (62, 108), (92, 119), (96, 108), (60, 94)], lit(c, .06), 1.1, .95, ink=.7)
    k.slots(150, 214, 104, 122, 9)
    k.tube((128, 112), (128, 124), 4, col=c)
    # fighting compartment: raked front plate, side in two parts, open above
    p = aim(238, 158, 0)
    k.tube(p(20), p(206), 6.5, 5, col=c)
    k.tube(p(206), p(212), 7.2, col=c)
    k.plate([p(212, -8), p(212, 8), p(222, 5), p(226, 9), p(238, 9), p(238, -9), p(226, -9), p(222, -5)], c, 1.25, .75)
    k.tube(p(24, 13), p(92, 13), 5, col=c)
    k.tube(p(24, -12), p(80, -12), 5, col=dim(c, .1))
    k.round([(196, 142), (190, 152), (190, 168), (198, 178), (222, 184), (222, 138)], c)
    k.solid([(206, 128), (232, 196), (330, 200), (478, 200), (492, 128)], 186, c, 1.15, .82, roof=.5)
    k.seam((330, 199), (338, 129))
    k.seam((408, 199), (412, 129))
    k.plate([(252, 150), (258, 166), (286, 166), (284, 150)], lit(c), ink=.7)
    k.disc(300, 176, 4, DARK, ink=.8)
    k.bolts((240, 190), (472, 194), 20)
    k.bolts((220, 134), (486, 134), 22)
    k.tube((360, 112), (450, 112), 3, col=WOOD)
    k.fender([(4, 84), (22, 96), (470, 96), (494, 84)], 6, c, 26)
    lamp(k, 58, 122, 8, c)
    k.dark([(206, 128), (492, 128), (490, 118), (208, 118)], .4, 3)
    return k.done()


@unit(550)
def zsu37():
    """ZSU-37: SU-76M chassis, 5.35 m, 2.18 m high; 37 mm 61-K (barrel 2.73 m) in a faceted open turret over the tail;
    outlines from the Kubinka photograph."""
    k, c = Car(0, 535, 262, 550), GREEN
    su76_hull(k, c, (106, 172, 238, 304, 370, 436), 488)
    k.solid([(14, 76), (6, 86), (104, 124), (140, 128), (520, 130), (526, 92), (512, 84)], 190, c)
    k.seam((108, 124), (120, 92))
    k.plate([(42, 98), (66, 109), (98, 121), (102, 110), (64, 95)], lit(c, .06), 1.1, .95, ink=.7)
    k.plate([(222, 100), (222, 126), (300, 126), (300, 100)], dim(c, .25), 1.1, .8, ink=.8)
    k.slots(228, 294, 102, 124, 12)
    k.tube((330, 112), (430, 112), 3, col=WOOD)
    p = aim(330, 182, 4)
    k.tube(p(30), p(206), 4.6, 3.2, col=c)
    k.tube(p(206), p(226), 3.6, 6.4, col=c)
    k.tube(p(20), p(92), 7, 6, col=c)
    k.tube(p(20, -11), p(70, -11), 4.5, col=dim(c, .1))
    k.solid([(296, 134), (274, 168), (296, 214), (482, 218), (512, 172), (500, 134)], 190, c, 1.18, .8, roof=.45)
    k.seam((275, 168), (511, 172))
    k.seam((330, 214), (322, 170), (334, 136))
    k.seam((456, 216), (470, 172), (462, 136))
    k.plate([(276, 166), (294, 208), (306, 208), (296, 166)], DARK, .9, .7, ink=.8)
    k.plate([(384, 180), (384, 192), (408, 192), (408, 180)], lit(c), ink=.7)
    k.stroke([(388, 186), (404, 186)], 2.2)
    k.bolts((304, 208), (476, 212), 17)
    k.bolts((304, 140), (494, 140), 18)
    k.fender([(4, 84), (22, 96), (504, 96), (528, 84)], 6, c, 26)
    lamp(k, 62, 126, 8, c)
    k.dark([(290, 134), (504, 134), (498, 122), (296, 122)], .5, 4)
    return k.done()


def fuel_drum(k, x0, x1, y, r, col):
    k.tube((x0, y), (x1, y), r, col=col)
    for x in (x0 + (x1 - x0) * .22, x0 + (x1 - x0) * .78):
        k.stroke([(x, y - r), (x, y + r)], 3, dim(col, .3))


@unit(517)
def su122():
    """SU-122: hull 5.92 m, 6.95 m with the gun, 2.32 m high; five T-34 wheels (83 cm) with the wider gap behind the
    second; M-30S howitzer in its box-shaped recoil housing; outlines from the works' side photograph."""
    k, c = Car(-103, 592, 250, 517), GREEN
    torsion(k, (112, 200, 298, 387, 474), 41, ((548, 64, 31), (42, 62, 27)), (), c, .16, 0, 10, th=5.5, side=70, y=46.5)
    k.solid([(18, 84), (8, 98), (62, 132), (112, 160), (400, 162), (560, 150), (592, 98), (578, 84)], 170, c)
    k.seam((300, 161), (300, 98))
    k.seam((108, 158), (112, 98))
    k.slots(410, 520, 164, 188, 14, 3)
    # casemate: sides lean inwards, front plate raked
    p = aim(120, 178, 4)
    k.tube(p(40), p(214), 9.5, 8.5, col=c)
    k.tube(p(206), p(216), 10, col=c)
    k.plate([p(20, -24), p(20, 22), p(96, 18), p(112, 8), p(112, -14), p(96, -24)], c, 1.25, .72)
    k.seam(p(84, 18), p(84, -23))
    k.bolts(p(28, -18), p(78, -18), 5)
    k.solid([(76, 132), (146, 204), (286, 206), (318, 160), (318, 132)], 150, c, 1.2, .85)
    k.seam((282, 205), (286, 134))
    k.bolts((94, 138), (310, 138), 16)
    k.plate([(156, 170), (160, 186), (186, 186), (184, 170)], lit(c), ink=.7)
    k.disc(171, 162, 4, DARK, ink=.8)
    k.drum(168, 226, 218, 232, c, 4)
    k.tube((238, 230), (238, 238), 7, col=c)
    # tools, handrail, fuel box, fender
    k.fender([(2, 86), (22, 100), (566, 100), (592, 84)], 7, c, 30)
    k.solid([(330, 106), (330, 130), (404, 130), (404, 106)], 26, c)
    k.seam((367, 129), (367, 107))
    fuel_drum(k, 430, 520, 126, 15, c)
    k.tube((140, 116), (280, 116), 3, col=WOOD)
    k.stroke([(196, 150), (196, 157), (270, 157), (270, 150)], 2.5, lit(c))
    k.plate([(540, 104), (566, 132), (580, 128), (584, 104)], dim(c, .1), 1.1, .8, ink=.7)
    lamp(k, 58, 146, 8, c)
    return k.done()


def brake152(k, p, f, col):
    """Slotted muzzle brake of the ML-20S from f forward."""
    k.tube(p(f), p(f + 62), 14.5, 15.5, col=col)
    for i in range(5):
        k.stroke([p(f + 9 + i * 11, -10), p(f + 9 + i * 11, 10)], 4, (14, 15, 13))
    k.tube(p(f - 5), p(f), 13, col=lit(col))


@unit(518)
def su152():
    """SU-152: KV chassis, hull 6.75 m, 8.95 m with the gun, 2.45 m high; six all-steel wheels (59 cm), three rollers."""
    k, c = Car(-220, 675, 268, 518), GREEN
    torsion(k, (124, 206, 288, 370, 452, 534), 29.5, ((616, 66, 35), (46, 74, 33)), ((168, 91), (330, 90), (492, 89)), c, 0, 0, 0, th=6,
            side=78, deep=250, rr=11, y=35.5)
    k.solid([(18, 88), (8, 112), (54, 132), (70, 150), (128, 160), (420, 164), (640, 158), (670, 128), (664, 96), (640, 86)], 200, c)
    k.seam((420, 163), (420, 116))
    k.seam((566, 160), (566, 116))
    k.slots(438, 552, 166, 192, 13, 3)
    p = aim(152, 188, 2)
    k.tube(p(40), p(312), 14, 11, col=c)
    brake152(k, p, 308, c)
    k.solid([(112, 152), (158, 226), (344, 228), (376, 164), (376, 152)], 160, c, 1.2, .85)
    k.round([(100, 164), (88, 174), (88, 200), (100, 212), (138, 220), (138, 156)], c)
    k.tube(p(28), p(96), 21, 18, col=c)
    k.bolts((108, 170), (108, 206), 4)
    k.seam((338, 227), (344, 154))
    k.bolts((126, 158), (368, 158), 18)
    k.plate([(190, 186), (194, 204), (222, 204), (220, 186)], lit(c), ink=.7)
    k.disc(206, 176, 4, DARK, ink=.8)
    k.disc(212, 244, 24, c, 7)
    k.disc(300, 244, 24, c, 7)
    k.tube((256, 238), (256, 250), 7, col=c)
    k.fender([(0, 100), (22, 116), (640, 116), (674, 96)], 7, c, 34)
    k.solid([(388, 122), (388, 146), (446, 146), (446, 122)], 24, c)
    fuel_drum(k, 470, 556, 140, 16, c)
    k.tube((190, 130), (340, 130), 3.2, col=WOOD)
    k.stroke([(236, 158), (236, 166), (316, 166), (316, 158)], 2.6, lit(c))
    lamp(k, 62, 148, 8, c)
    return k.done()


def isu(seed, long_gun):
    """ISU chassis: hull 6.77 m, 2.48 m high; six all-steel wheels (55 cm), three rollers; near vertical casemate."""
    x0 = -308 if long_gun else -241
    k, c = Car(x0, 677, 290, seed), GREEN
    torsion(k, (128, 208, 288, 368, 448, 528), 27.5, ((610, 62, 34), (50, 66, 30)), ((168, 83), (328, 83), (488, 82)), c, 0, 0, 0, th=6,
            side=72, deep=250, rr=10, y=33.5)
    k.solid([(20, 82), (10, 104), (76, 132), (120, 154), (420, 156), (632, 150), (668, 122), (664, 92), (640, 80)], 200, c)
    k.seam((420, 155), (420, 108))
    k.slots(438, 552, 158, 184, 13, 3)
    p = aim(148, 184, 2)
    if long_gun:                                # 122 mm A-19S: plain muzzle
        k.tube(p(40), p(452), 13, 8.5, col=c)
        k.tube(p(444), p(455), 9.6, col=c)
    else:
        k.tube(p(40), p(330), 14, 11, col=c)
        brake152(k, p, 326, c)
    k.solid([(96, 146), (132, 226), (362, 228), (378, 156), (378, 146)], 190, c, 1.2, .82)
    k.round([(96, 158), (80, 170), (80, 198), (94, 212), (136, 222), (136, 150)], c)
    k.tube(p(28), p(100), 22, 18, col=c)
    k.bolts((102, 166), (102, 206), 4)
    k.seam((352, 227), (362, 148))
    k.bolts((116, 152), (370, 152), 18)
    k.disc(236, 188, 5, DARK, ink=.8)
    k.disc(236, 188, 8, c, holes=[ring(236, 188, 4)], ink=.7)
    k.disc(196, 244, 25, c, 7)
    k.disc(312, 244, 25, c, 7)
    # 12.7 mm DShK on its ring
    k.tube((312, 246), (312, 264), 3.5, col=dim(c, .1))
    k.tube((206, 274), (292, 268), 2, col=STEEL)
    k.tube((270, 270), (348, 265), 4, col=dim(STEEL, .3))
    k.plate([(300, 252), (300, 266), (322, 266), (322, 252)], dim(STEEL, .3))
    k.fender([(2, 92), (22, 108), (640, 108), (674, 90)], 7, c, 34)
    k.solid([(390, 114), (390, 138), (446, 138), (446, 114)], 24, c)
    fuel_drum(k, 460, 540, 134, 16, c)
    fuel_drum(k, 556, 634, 132, 16, c)
    k.tube((170, 122), (330, 122), 3.2, col=WOOD)
    k.stroke([(196, 166), (196, 174), (300, 174), (300, 166)], 2.6, lit(c))
    lamp(k, 66, 140, 8, c)
    return k.done()


@unit(519)
def isu152():
    """ISU-152: 9.18 m with the 152 mm ML-20S and its slotted brake."""
    return isu(519, False)


@unit(475)
def isu122():
    """ISU-122: 9.85 m with the long 122 mm A-19S, no muzzle brake."""
    return isu(475, True)


def humber(seed, gun):
    """Humber: 4.57 x 2.19 x 2.39 m, tyres 10.50-16 (96 cm); axles, plates and turret from two side photographs."""
    k, c = Car(0, 460, 262, seed), BRONZE
    for x in (92, 352):
        k.wheel(x, 48, c, near=False, deep=170)
    k.plate([(24, 62), (36, 90), (440, 90), (444, 64), (340, 48), (80, 48)], DARK, .9, .6)
    # hull: nose, driver's plate, roof, long falling engine deck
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
    # turret: faceted, wider than the roof behind
    k.dark([(134, 176), (290, 176), (280, 158), (146, 160)], .5)
    if gun == 15:
        p = aim(150, 208, 0)
        k.tube(p(10, 3), p(112, 3), 2.6, 1.9, col=STEEL)
        k.tube(p(108, 3), p(120, 3), 2.8, 3.8, col=STEEL)
        k.tube(p(10, 3), p(44, 3), 4.6, col=c)
        k.tube(p(6, -7), p(52, -7), 2.4, col=dim(STEEL, .3))
    else:
        p = aim(150, 206, 0)
        k.tube(p(10), p(136), 4.4, 3, col=c)
        k.tube(p(131), p(139), 3.8, col=c)
        k.round([(132, 192), (124, 200), (124, 214), (132, 222), (156, 226), (156, 188)], c)
    k.solid([(146, 182), (140, 206), (150, 226), (264, 228), (298, 212), (290, 184)], 112, c, 1.2, .78)
    k.seam((186, 226), (180, 183))
    k.seam((262, 227), (252, 184))
    k.plate([(206, 200), (206, 212), (230, 212), (230, 200)], lit(c), ink=.7)
    k.stroke([(210, 206), (226, 206)], 2.4)
    k.bolts((156, 221), (258, 222), 12)
    k.bolts((152, 188), (284, 189), 14)
    k.disc(222, 238, 26, c, 5)
    k.tube((270, 228), (276, 258), .9, col=DARK, ink=.4)
    # boxes between the wheels, wings with straight edges
    k.solid([(164, 62), (164, 110), (274, 110), (274, 62)], 30, c)
    k.seam((219, 109), (219, 63))
    k.disc(212, 88, 2.4, STEEL, ink=.6)
    k.disc(226, 88, 2.4, STEEL, ink=.6)
    lamp(k, 24, 116, 8, c)
    for x in (92, 352):
        k.wheel(x, 48, c, holes=6, lugs=24)
    k.fender([(10, 86), (38, 112), (134, 112), (160, 74)], 8, c, 34)
    k.fender([(282, 74), (306, 112), (414, 112), (446, 84)], 8, c, 34)
    return k.done()


@unit(285)
def humber1():
    """The hull of the later marks with the 15 mm Besa; the first series still had a different nose."""
    return humber(285, 15)


@unit(286)
def humber4():
    """Mk IV: 37 mm gun."""
    return humber(286, 37)


@unit(287)
def daimler():
    """Daimler Mk I: 3.96 x 2.44 x 2.24 m, tyres 10.50-20 (107 cm); axles and outlines by eye from photographs."""
    k, c = Car(0, 400, 246, 287), BRONZE
    for x in (74, 326):
        k.wheel(x, 53, c, near=False, deep=180)
    k.plate([(24, 70), (36, 96), (380, 96), (384, 72), (300, 50), (90, 50)], DARK, .9, .6)
    k.solid([(22, 78), (14, 104), (84, 122), (112, 150), (236, 152), (268, 138), (376, 130), (386, 100), (372, 76), (270, 60), (120, 60)], 130, c)
    k.seam((16, 106), (112, 116), (384, 114))
    k.seam((112, 149), (118, 62))
    k.seam((238, 151), (242, 62))
    k.slots(284, 364, 138, 158, 9, 4)
    k.plate([(86, 122), (108, 144), (112, 144), (112, 122)], lit(c), ink=.7)
    k.plate([(142, 124), (142, 140), (172, 140), (172, 124)], lit(c), ink=.7)
    k.stroke([(147, 132), (167, 132)], 2.4)
    # hatch between the wheels
    k.plate([(148, 66), (148, 108), (218, 108), (218, 66)], c, 1.14, .84)
    k.disc(208, 88, 2.4, STEEL, ink=.6)
    k.bolts((154, 103), (212, 103), 6)
    # turret with the 2-pounder: plain muzzle, 2.0 m of tube
    k.dark([(116, 158), (254, 158), (246, 142), (126, 142)], .5)
    p = aim(134, 186, 0)
    k.tube(p(10), p(130), 4.4, 3, col=c)
    k.tube(p(10), p(48), 6.4, 5.4, col=c)
    k.tube(p(6, -10), p(44, -10), 2.2, col=dim(STEEL, .3))
    k.round([(116, 172), (110, 180), (110, 194), (118, 202), (140, 208), (140, 168)], c)
    k.solid([(128, 162), (126, 188), (140, 206), (226, 208), (256, 192), (250, 164)], 104, c, 1.2, .78)
    k.seam((168, 206), (164, 163))
    k.seam((226, 207), (222, 164))
    k.bolts((144, 201), (222, 202), 9)
    k.bolts((134, 168), (244, 168), 12)
    k.disc(200, 217, 24, c, 5)
    k.tube((168, 216), (168, 226), 4, col=c)
    k.tube((186, 178), (206, 192), 4.2, col=dim(c, .1))
    k.tube((194, 176), (214, 190), 4.2, col=dim(c, .1))
    lamp(k, 28, 122, 8, c)
    for x in (74, 326):
        k.wheel(x, 53, c, lugs=26, rim=.55)
        k.disc(x, 53, 12, c)
        k.disc(x, 53, 6, lit(c), ink=.6)
    k.fender(curve([(4, 74), (12, 102), (38, 120), (80, 124), (118, 108), (140, 76)]), 7, c, 38)
    k.fender(curve([(258, 76), (276, 108), (314, 124), (358, 120), (386, 100), (394, 78)]), 7, c, 38)
    return k.done()


def aec(seed, gun):
    """AEC: Mk I 5.18 x 2.70 x 2.55 m, tyres 13.50-20 (128 cm); wheelbase and plates by eye from three photographs.
    Mk II and III have the wedge nose and the larger three-man turret (5.18 m hull, 5.61 m with the gun)."""
    late = gun != 2
    k, c = Car(-44 if late else 0, 520, 300, seed), BRONZE
    front, rear = 104, 412
    for x in (front, rear):
        k.wheel(x, 63, c, near=False, deep=190)
    k.plate([(24, 74), (36, 104), (500, 104), (506, 78), (420, 60), (100, 60)], DARK, .9, .6)
    nose = [(10, 96), (0, 112), (120, 156), (146, 176)] if late else [(16, 90), (12, 134), (104, 150), (138, 176)]
    k.solid(nose + [(328, 178), (500, 146), (512, 116), (500, 86), (330, 72), (150, 72)], 170, c)
    k.seam((14, 114), (150, 124), (510, 118))
    k.seam((146, 175), (150, 74))
    k.seam((328, 177), (330, 74))
    k.slots(368, 474, 166, 188, 11, 5)
    k.plate([(188, 80), (188, 124), (314, 124), (314, 80)], c, 1.14, .84)
    k.seam((251, 123), (251, 81))
    k.disc(243, 102, 2.6, STEEL, ink=.6)
    k.disc(259, 102, 2.6, STEEL, ink=.6)
    k.bolts((194, 118), (308, 118), 11)
    k.bolts((156, 170), (322, 171), 15)
    k.plate([(112, 150), (136, 170), (142, 170), (142, 150)], lit(c), ink=.7)
    if late:
        k.dark([(154, 184), (332, 184), (320, 164), (166, 164)], .5)
        p = aim(172, 218, 0)
        length = {6: 206, 75: 214}[gun]
        k.tube(p(10), p(length), 6.5 if gun == 6 else 7.5, 4.6 if gun == 6 else 5.6, col=c)
        if gun == 75:                           # single baffle brake
            k.plate([p(length, -7), p(length, 7), p(length + 9, 11), p(length + 14, 9), p(length + 14, -9), p(length + 9, -11)], c, 1.25, .75)
        else:
            k.tube(p(length - 8), p(length + 1), 7, col=c)
        k.tube(p(10), p(70), 9.5, 8, col=c)
        k.round([(148, 198), (140, 208), (140, 228), (150, 238), (178, 244), (178, 192)], c)
        k.solid([(164, 188), (162, 240), (176, 246), (318, 248), (328, 232), (326, 190)], 134, c, 1.2, .78)
        k.seam((214, 246), (212, 190))
        k.bolts((172, 236), (316, 240), 15)
        k.bolts((172, 194), (318, 195), 15)
        k.plate([(236, 214), (236, 228), (266, 228), (266, 214)], lit(c), ink=.7)
        k.disc(286, 220, 6, dim(c, .2), ink=.8)
        k.disc(256, 260, 27, c, 6)
        k.tube((206, 256), (206, 268), 5, col=c)
    else:                                       # turret of the Valentine with the 2-pounder
        k.dark([(160, 184), (312, 184), (300, 164), (172, 164)], .5)
        p = aim(178, 212, 0)
        k.tube(p(10), p(126), 4.6, 3.1, col=c)
        k.tube(p(10), p(52), 6.6, 5.6, col=c)
        k.round([(158, 196), (152, 204), (152, 220), (160, 228), (184, 234), (184, 190)], c)
        k.drum(168, 304, 188, 232, c, 3)
        k.bolts((180, 226), (292, 226), 12)
        k.plate([(232, 200), (232, 212), (256, 212), (256, 200)], lit(c), ink=.7)
        k.tube((196, 238), (196, 250), 4.5, col=c)
    lamp(k, 34, 142 if not late else 150, 9, c)
    for x in (front, rear):
        k.wheel(x, 63, c, lugs=22, rim=.52, holes=8)
    k.fender([(-2 if late else 4, 100), (24, 134), (150, 134), (184, 86)], 9, c, 42)
    k.fender([(326, 88), (350, 134), (482, 134), (514, 104)], 9, c, 42)
    return k.done()


@unit(288)
def aec1():
    """Mk I: turret of the Valentine, 2-pounder."""
    return aec(288, 2)


@unit(289)
def aec2():
    """Mk II: 6-pounder."""
    return aec(289, 6)


@unit(290)
def aec3():
    """Mk III: 75 mm."""
    return aec(290, 75)


@unit(559)
def breda90():
    """Autocannone 90/53 on the Breda 52: chassis 6.75 m, barrel 5.04 m; cab, axles and mounting from one photograph
    of the vehicle in action. The game does not say whether it means the Breda 52 or the Lancia 3Ro."""
    k, c = Car(-60, 675, 440, 559), SAND
    for x in (112, 470, 590):
        k.wheel(x, 50, c, near=False)
    k.plate([(40, 66), (40, 98), (668, 98), (668, 66)], DARK, 1, .6)
    # cab: upright front with the radiator, open above the doors
    k.solid([(26, 82), (24, 160), (34, 176), (206, 176), (206, 82)], 190, c)
    k.solid([(34, 174), (44, 232), (54, 240), (196, 240), (204, 232), (204, 174)], 186, c, 1.12, .92)
    k.plate([(18, 84), (18, 168), (26, 170), (28, 84)], STEEL, 1.2, .7)
    k.glass([(48, 182), (54, 226), (76, 226), (76, 182)])
    k.plate([(86, 182), (86, 228), (184, 228), (184, 182)], DARK, 1.1, .8, ink=.8)
    k.plate([(86, 92), (86, 182), (184, 182), (184, 92)], c, 1.14, .88)
    k.stroke([(166, 160), (178, 160)], 3, STEEL)
    k.slots(36, 76, 112, 146, 7)
    k.bolts((192, 90), (192, 230), 10)
    k.tube((0, 78), (28, 78), 7, col=dim(c, .1))
    lamp(k, 14, 120, 11, c)
    # platform, lockers, outriggers folded down to their feet
    k.solid([(222, 98), (222, 116), (676, 116), (676, 98)], 220, c, roof=.92)
    k.solid([(226, 120), (226, 186), (268, 186), (268, 120)], 120, c)
    for y in (142, 164):
        k.seam((226, y), (268, y))
    k.solid([(612, 118), (612, 148), (664, 148), (664, 118)], 90, c)
    for x in (296, 398):
        k.plate([(x - 8, 48), (x - 12, 100), (x + 14, 100), (x + 8, 48)], c, 1.2, .8)
        k.tube((x, 50), (x, 26), 4.5, col=STEEL)
        k.disc(x, 23, 22, dim(c, .1), 6)
    # gun: pedestal, cradle, tube at 14 degrees, just over the cab, shield behind
    mount(k, 446, 126, c, 1.35)
    p = aim(446, 226, 14)
    k.tube(p(20), p(412), 9.5, 6.5, col=c)
    k.tube(p(20), p(200), 12.5, 11, col=c)
    k.tube(p(196), p(204), 13, col=lit(c))
    k.tube(p(-10, 22), p(150, 22), 8, col=c)
    k.tube(p(-10, -21), p(170, -21), 9, col=dim(c, .1))
    for f in (30, 90, 144):
        k.plate([p(f, -32), p(f, 32), p(f + 8, 32), p(f + 8, -32)], lit(c), 1.15, .8, ink=.8)
    k.plate([p(-70, -17), p(-70, 18), p(20, 18), p(20, -17)], c, 1.25, .75)
    k.seam(p(-40, 17), p(-40, -16))
    k.plate([(470, 176), (470, 288), (482, 296), (512, 290), (520, 176)], c, 1.2, .85)
    k.seam((482, 294), (482, 178))
    k.bolts((476, 184), (476, 284), 9)
    k.bolts((512, 184), (506, 282), 9)
    k.disc(430, 190, 15, STEEL, ink=.8)
    k.disc(430, 190, 10, dim(c, .25), ink=.6)
    k.tube((462, 164), (564, 158), 4.5, col=c)
    k.plate([(546, 160), (546, 171), (582, 171), (582, 160)], dim(WOOD, .2), 1.2, .8)
    k.wheel(112, 50, c, spokes=8, rim=.64)
    k.fender([(34, 84), (62, 112), (158, 112), (192, 76)], 7, c, 40)
    for x in (470, 590):
        k.wheel(x, 50, c, spokes=8, rim=.64)
    k.fender([(410, 80), (430, 106), (634, 106), (654, 80)], 6, c, 34)
    return k.done()


@unit(489)
def deacon():
    """AEC Mk I Gun Carrier Deacon on the Matador: 6.39 x 2.36 x 2.82 m, wheelbase 3.84 m, tyres 13.50-20 (128 cm);
    armoured cab, 6-pounder in a box shield open behind; outlines from the only photograph found."""
    k, c = Car(0, 645, 312, 489), (132, 119, 86)
    for x in (128, 512):
        k.wheel(x, 63, c, near=False)
    k.plate([(50, 72), (50, 112), (636, 112), (636, 76)], DARK, 1, .6)
    k.solid([(30, 86), (22, 150), (38, 206), (206, 206), (212, 150), (212, 100)], 190, c)
    k.solid([(52, 206), (66, 262), (196, 264), (204, 206)], 170, c, 1.18, .92)
    k.plate([(36, 160), (46, 196), (52, 196), (52, 160)], dim(c, .25), 1.1, .8, ink=.7)
    k.plate([(100, 118), (100, 206), (108, 252), (178, 252), (180, 118)], c, 1.14, .9, ink=.8)
    k.plate([(116, 222), (118, 242), (166, 242), (166, 222)], lit(c), ink=.7)
    k.stroke([(124, 232), (160, 232)], 3)
    k.stroke([(164, 176), (176, 176)], 3, STEEL)
    k.bolts((60, 212), (198, 212), 12)
    k.bolts((190, 112), (190, 198), 8)
    k.tube((12, 92), (40, 92), 7, col=dim(c, .1))
    lamp(k, 22, 128, 10, c)
    # flat bed with its lockers
    k.solid([(222, 108), (222, 158), (640, 158), (640, 108)], 200, c)
    for x in (322, 430, 540):
        k.seam((x, 157), (x, 109))
    k.bolts((230, 151), (632, 151), 26)
    k.bolts((230, 115), (632, 115), 26)
    k.tube((240, 92), (338, 92), 13, col=c)
    k.stroke([(262, 80), (262, 104)], 3)
    k.stroke([(316, 80), (316, 104)], 3)
    # gun over the cab's rear edge, shield
    k.dark([(368, 160), (590, 160), (584, 144), (376, 144)], .5)
    p = aim(402, 214, 7)
    k.tube(p(20), p(172), 6.5, 4.4, col=c)
    k.tube(p(164), p(174), 6.6, col=c)
    k.tube(p(20), p(74), 10, 8, col=c)
    k.tube(p(20, -15), p(84, -15), 6, col=dim(c, .1))
    k.solid([(372, 164), (384, 250), (396, 272), (540, 272), (580, 196), (580, 164)], 150, c, 1.18, .82, roof=1)
    k.seam((384, 249), (552, 249))
    k.seam((468, 271), (468, 165))
    k.plate([(410, 218), (410, 236), (438, 236), (438, 218)], DARK, .9, .8, ink=.8)
    k.bolts((380, 172), (572, 172), 16)
    k.bolts((400, 265), (536, 265), 12)
    k.plate([(596, 164), (596, 190), (634, 190), (634, 164)], dim(c, .12), 1.15, .8)
    for x in (128, 512):
        k.wheel(x, 63, c, lugs=22, rim=.52, holes=8)
    k.fender([(36, 104), (64, 138), (186, 138), (212, 98)], 8, c, 42)
    return k.done()


def axle(k, x, r, col, spokes=0, weight=0, tyre=STEEL):
    """Railway wheel on the rail, y = 0."""
    if spokes:
        k.plate(ring(x, r, r), DARK, .7, .5)
        for i in range(spokes):
            a = 2 * pi * i / spokes
            k.tube((x, r), (x + r * .84 * cos(a), r + r * .84 * sin(a)), r * .05, col=col, ink=.5, rim=.4)
        if weight:
            k.plate([(x + r * .84 * cos(a), r + r * .84 * sin(a)) for a in np.linspace(weight - .75, weight + .75, 14)], col, 1.1, .85, ink=.6)
        k.plate(ring(x, r, r), tyre, 1.25, .75, holes=[ring(x, r, r * .9)], ink=.7)
        k.plate(ring(x, r, r * .9), col, 1.15, .8, holes=[ring(x, r, r * .8)], ink=.5)
    else:
        k.disc(x, r, r, tyre, top=1.2, bot=.7)
        k.disc(x, r, r * .84, dim(col, .2), top=.85, bot=1.15, ink=.6)
    k.disc(x, r, r * .26, col, ink=.7)
    k.disc(x, r, r * .12, lit(col), ink=.5)


def bogie(k, x, col, base=180, r=52):
    """Two axles in a side frame with springs."""
    for q in (x - base / 2, x + base / 2):
        axle(k, q, r, col)
    k.plate([(x - base / 2 - 34, 62), (x - base / 2 - 26, 82), (x + base / 2 + 26, 82), (x + base / 2 + 34, 62), (x + 40, 40), (x - 40, 40)], dim(col, .1), 1.2, .75)
    for q in (x - 16, x, x + 16):
        k.tube((q, 44), (q, 78), 6, col=STEEL)
    for q in (x - base / 2, x + base / 2):
        k.plate([(q - 15, 38), (q - 15, 66), (q + 15, 66), (q + 15, 38)], col, 1.2, .8, ink=.8)


def buffer(k, x, side, col):
    k.tube((x, 106), (x + side * 38, 106), 9, col=col)
    k.plate([(x + side * 38 - 4, 84), (x + side * 38 - 4, 128), (x + side * 38 + 4, 128), (x + side * 38 + 4, 84)], STEEL, 1.2, .7)


@unit(627)
def train():
    """Goods locomotive of class E (Eu) with its tender: 0-10-0, 11.46 m, 5.21 m high, wheelbase 5.78 m, drivers
    1.32 m; tender of four axles by eye. Weathered black, wheels dull red as on the preserved engines."""
    k = Car(-20, 1990, 540, 627, 1800)
    c, red = (74, 78, 76), RED
    drive = [300 + i * 144.5 for i in range(5)]
    k.plate([(90, 40), (90, 126), (1110, 126), (1110, 40)], DARK, .8, .6)
    for x in drive:
        axle(k, x + 6, 66, dim(red, .5), 0, 0, dim(STEEL, .5))
    # frame, buffers, cylinder
    k.plate([(40, 92), (40, 128), (1130, 128), (1130, 92)], dim(red, .35), 1.1, .7)
    buffer(k, 40, -1, dim(c))
    for x, w in zip(drive, (1.9, 1.9, 1.9, 1.7, 1.9)):
        axle(k, x, 66, red, 13, w)
    k.tube((120, 78), (214, 78), 40, col=c)
    k.tube((112, 78), (122, 78), 43, col=lit(c))
    k.tube((212, 78), (222, 78), 43, col=lit(c))
    k.tube((126, 134), (208, 134), 20, col=c)
    # rods: main rod to the fourth axle, coupling rods in one line
    k.plate([(drive[0] - 14, 38), (drive[0] - 14, 54), (drive[4] + 14, 54), (drive[4] + 14, 38)], STEEL, 1.25, .8, ink=.8)
    k.tube((222, 78), (372, 78), 4, col=STEEL)
    k.plate([(300, 98), (300, 106), (392, 106), (392, 98)], STEEL, 1.2, .8, ink=.7)
    k.plate([(356, 66), (356, 98), (392, 98), (392, 66)], STEEL, 1.2, .75, ink=.8)
    k.tube((376, 80), (drive[3], 48), 7, 8, col=lit(STEEL))
    for x in drive:
        k.disc(x, 46, 10, lit(STEEL), ink=.7)
    k.tube((drive[3], 48), (drive[3] - 30, 92), 4, col=STEEL)
    k.tube((drive[3] - 30, 92), (560, 112), 3.5, col=STEEL)
    k.tube((560, 74), (560, 146), 4, col=STEEL)
    k.tube((560, 124), (214, 134), 3.5, col=STEEL)
    # boiler over the running board
    k.plate([(700, 150), (700, 250), (948, 250), (948, 150)], c, .95, .65)
    k.tube((74, 312), (930, 312), 92, col=c, lo=.4, hi=1.45)
    k.plate([(62, 236), (54, 262), (50, 312), (54, 362), (62, 388), (82, 400), (82, 224)], c, 1.25, .6)
    k.tube((56, 312), (40, 312), 12, 8, col=lit(c))
    k.stroke([(236, 222), (236, 402)], 5, dim(c, .4))
    for x in (400, 560, 720, 872):
        k.stroke([(x, 222), (x, 402)], 4, dim(c, .3))
        k.stroke([(x + 5, 224), (x + 5, 400)], 2, lit(c), 90)
    k.bolts((90, 236), (90, 390), 14, 2.2)
    k.plate([(108, 128), (90, 226), (214, 226), (196, 128)], c, 1.0, .7)
    # chimney, sand and steam domes, whistle
    k.drum(126, 186, 398, 494, c, -5, hatch=False)
    k.disc(156, 494, 35, dim(c, .3), 6)
    for a, b, h in ((330, 414, 452), (500, 588, 462), (668, 752, 452)):
        k.plate([(a - 6, 396)] + curve([(a, 404), (a, h - 22), (a + 10, h - 5), ((a + b) / 2, h), (b - 10, h - 5), (b, h - 22), (b, 404)]) + [(b + 6, 396)], c, 1.35, .7)
    k.tube((846, 400), (846, 432), 4, col=(142, 118, 66))
    k.tube((820, 398), (820, 420), 7, col=c)
    k.stroke([(200, 366), (940, 366)], 3.5, STEEL)
    k.tube((420, 200), (520, 200), 20, col=c)
    k.tube((610, 196), (690, 196), 17, col=c)
    k.tube((250, 180), (250, 250), 13, col=c)
    k.solid([(60, 142), (60, 152), (1136, 152), (1136, 142)], 40, c)
    for x in range(120, 930, 90):
        k.stroke([(x, 154), (x, 196)], 2, dim(STEEL, .2))
    k.stroke([(100, 196), (930, 196)], 2.6, dim(STEEL, .1))
    k.stroke([(100, 154), (84, 116), (74, 116)], 3, STEEL)
    # cab
    k.solid([(930, 152), (930, 400), (1126, 400), (1126, 152)], 250, c, roof=.8)
    k.solid([(914, 398)] + curve([(914, 408), (960, 424), (1030, 430), (1100, 426), (1148, 412)]) + [(1148, 400)], 260, dim(c, .1), 1.2, .9)
    for x in (950, 1022):
        k.glass([(x, 296), (x, 370), (x + 56, 370), (x + 56, 296)])
    k.plate([(1092, 156), (1092, 384), (1128, 384), (1128, 156)], DARK, .9, .7, ink=.8)
    k.seam((932, 272), (1090, 272))
    k.bolts((940, 262), (1084, 262), 15, 2.2)
    k.bolts((940, 166), (1084, 166), 15, 2.2)
    for y in (60, 100):
        k.stroke([(1086, y), (1126, y)], 4, STEEL)
    k.stroke([(1090, 144), (1090, 54)], 3, STEEL)
    k.stroke([(1122, 144), (1122, 54)], 3, STEEL)
    lamp(k, 76, 414, 13, c)
    lamp(k, 46, 166, 11, c)
    # tender with its coal
    k.plate([(1130, 96), (1130, 112), (1180, 112), (1180, 96)], DARK, 1.1, .8)
    bogie(k, 1326, red)
    bogie(k, 1760, red)
    k.plate([(1166, 88), (1166, 126), (1946, 126), (1946, 88)], dim(red, .35), 1.1, .7)
    buffer(k, 1944, 1, dim(c))
    k.solid([(1176, 126), (1176, 300), (1240, 320), (1560, 320), (1590, 268), (1934, 268), (1934, 126)], 250, c, roof=.7)
    coal = [(1236, 318)] + [(x, 336 + 26 * sin((x - 1236) / 320 * pi) + k.rng.normal(0, 5)) for x in range(1244, 1558, 12)] + [(1562, 318)]
    k.plate(coal, (46, 47, 49), 1.5, .7)
    for _ in range(70):
        x = k.rng.uniform(1250, 1548)
        y = 324 + k.rng.uniform(0, 1) * 30 * sin((x - 1236) / 320 * pi)
        k.disc(x, y, k.rng.uniform(4, 8), (58, 59, 62), top=1.5, bot=.6, ink=.5)
    k.seam((1178, 262), (1932, 262))
    for x in range(1290, 1920, 126):
        k.seam((x, 262), (x, 130))
    k.bolts((1186, 252), (1926, 252), 58, 2.2)
    k.bolts((1186, 136), (1926, 136), 58, 2.2)
    k.disc(1800, 296, 34, c, 8)
    return k.done()


def t34_turret(k, x, y, col):
    """Hexagonal turret of the T-34 with its 76 mm gun; ring centre at x, roof of the wagon at y."""
    p = aim(x - 60, y + 34, 3)
    k.tube(p(10), p(186), 6.5, 5, col=col)
    k.tube(p(10), p(66), 9.5, 8, col=col)
    k.round([(x - 90, y + 20), (x - 98, y + 30), (x - 96, y + 44), (x - 86, y + 52), (x - 60, y + 56), (x - 60, y + 16)], col)
    k.solid([(x - 76, y + 8), (x - 70, y + 38), (x - 48, y + 58), (x + 44, y + 58), (x + 76, y + 34), (x + 66, y + 8)], 110, col, 1.2, .78)
    k.seam((x - 44, y + 57), (x - 52, y + 9))
    k.disc(x + 6, y + 36, 3.6, DARK, ink=.8)
    k.disc(x - 14, y + 68, 22, col, 5)
    k.disc(x + 28, y + 68, 22, col, 5)
    k.stroke([(x - 30, y + 24), (x + 40, y + 24)], 2.4, lit(col))


@unit(629)
def armoured_train():
    """BP-43: artillery wagon 13.8 m, 3.22 m high, with a T-34 turret; armoured locomotive and tender 19.1 m, 4.85 m
    high. Shapes from one oblique photograph and a stamp; wheel arrangement as class O (0-8-0), tender turret and
    anti-aircraft gun (25 mm in the game) by eye."""
    k, c = Car(-20, 3390, 520, 629, 2000), GREEN
    # ---- wagon
    k.plate([(60, 60), (60, 120), (1320, 120), (1320, 60)], DARK, .8, .6)
    bogie(k, 270, dim(c))
    bogie(k, 1110, dim(c))
    buffer(k, 40, -1, dim(c))
    k.solid([(40, 62), (30, 84), (52, 190), (1330, 190), (1352, 84), (1342, 62)], 280, c)
    k.solid([(330, 192), (420, 296), (960, 296), (1050, 192)], 230, c, 1.18, .88)
    k.seam((420, 295), (424, 193))
    k.seam((960, 295), (956, 193))
    k.seam((690, 295), (690, 193))
    k.plate([(600, 200), (600, 282), (664, 282), (664, 200)], c, 1.14, .9, ink=.8)
    for x in (490, 780, 890):
        k.plate([(x, 236), (x, 254), (x + 34, 254), (x + 34, 236)], lit(c), ink=.7)
        k.stroke([(x + 6, 245), (x + 28, 245)], 3)
    for x in (270, 1110):                       # openings over the bogies
        k.plate([(x - 60, 62), (x - 50, 96), (x + 50, 96), (x + 60, 62)], DARK, .8, .6, ink=.8)
        k.disc(x - 90, 52, 30, dim(c, .3), ink=.7)
        k.disc(x + 90, 52, 30, dim(c, .3), ink=.7)
    for a, b, n in (((60, 180), (1322, 180), 62), ((48, 92), (1334, 92), 62), ((436, 286), (944, 286), 26), ((350, 202), (1030, 202), 34)):
        k.bolts(a, b, n, 2.2)
    for x in (360, 690, 1020):
        k.seam((x, 189), (x, 64))
    k.dark([(560, 312), (820, 312), (800, 296), (580, 296)], .4)
    t34_turret(k, 690, 310, c)
    buffer(k, 1346, 1, dim(c))
    # ---- armoured locomotive: funnel, cab, tender behind it
    o = 1402
    buffer(k, o + 30, -1, dim(c))
    k.plate([(o + 40, 40), (o + 40, 124), (o + 1900, 124), (o + 1900, 40)], DARK, .8, .6)
    for i in range(4):
        axle(k, o + 330 + i * 142, 61, dim(c), 11, 1.8)
    k.plate([(o + 316, 36), (o + 316, 50), (o + 770, 50), (o + 770, 36)], STEEL, 1.2, .8, ink=.8)
    bogie(k, o + 1300, dim(c), 170)
    bogie(k, o + 1700, dim(c), 170)
    k.solid([(o + 36, 90), (o + 24, 130), (o + 60, 216), (o + 170, 330), (o + 760, 330), (o + 800, 196), (o + 800, 90)], 230, c)
    k.seam((o + 60, 216), (o + 796, 216))
    k.seam((o + 170, 329), (o + 184, 92))
    for x in (330, 480, 630):
        k.seam((o + x, 329), (o + x, 92))
    for x in (230, 380, 530, 680):
        k.plate([(o + x, 244), (o + x, 292), (o + x + 56, 292), (o + x + 56, 244)], c, 1.14, .88, ink=.7)
    k.drum(o + 178, o + 240, 352, 452, c, 2, hatch=False)
    k.disc(o + 209, 452, 29, DARK, 5)
    k.drum(o + 400, o + 490, 352, 384, c, 6)
    k.solid([(o + 760, 90), (o + 756, 330), (o + 790, 404), (o + 1000, 404), (o + 1024, 330), (o + 1024, 90)], 240, c)
    k.plate([(o + 850, 130), (o + 850, 330), (o + 930, 330), (o + 930, 130)], c, 1.14, .9, ink=.8)
    for x in (790, 948):
        k.plate([(o + x, 340), (o + x, 364), (o + x + 44, 364), (o + x + 44, 340)], lit(c), ink=.7)
        k.stroke([(o + x + 8, 352), (o + x + 36, 352)], 3.4)
    k.drum(o + 850, o + 950, 424, 456, c, 4)
    k.plate([(o + 880, 434), (o + 880, 444), (o + 910, 444), (o + 910, 434)], DARK, ink=.6)
    k.tube((o + 976, 420), (o + 976, 500), 1.6, col=STEEL, ink=.6)
    k.solid([(o + 1050, 90), (o + 1050, 300), (o + 1090, 322), (o + 1850, 322), (o + 1886, 290), (o + 1892, 90)], 240, c)
    k.seam((o + 1052, 216), (o + 1890, 216))
    for x in (1190, 1330, 1470, 1610, 1750):
        k.seam((o + x, 321), (o + x, 92))
    for a, b, n in (((180, 318), (752, 318), 28), ((70, 206), (790, 206), 36), ((44, 100), (1016, 100), 48), ((1060, 310), (1846, 310), 40), ((1060, 206), (1884, 206), 42),
                    ((1060, 100), (1884, 100), 42), ((772, 320), (1014, 320), 12)):
        k.bolts((o + a[0], a[1]), (o + b[0], b[1]), n, 2.2)
    # anti-aircraft gun in an open tub on the tender
    q = aim(o + 1500, 398, 24)
    k.tube(q(10), q(190), 4.4, 3, col=dim(STEEL, .2))
    k.tube(q(186), q(204), 3.4, 6, col=dim(STEEL, .2))
    k.tube(q(10), q(84), 7, col=c)
    k.plate([q(-60, -12), q(-60, 12), q(40, 12), q(40, -12)], c, 1.2, .8)
    k.plate([q(34, -46), q(24, 42), q(32, 43), q(42, -44)], lit(c), 1.15, .9)
    k.drum(o + 1400, o + 1610, 338, 382, c, 2, hatch=False)
    k.bolts((o + 1420, 366), (o + 1590, 366), 13, 2.2)
    k.drum(o + 1690, o + 1780, 340, 374, c, 4)
    buffer(k, o + 1890, 1, dim(c))
    lamp(k, o + 100, 262, 14, c)
    return k.done()


# ---- output

def draw():
    """Yields (unit numbers, picture, length in metres); the length is that of the picture, guns included."""
    for numbers, f in UNITS:
        yield (numbers, *f())


def preview(cols=4, w=640, h=360):
    things = list(draw())
    sheet = Image.new("RGBA", (cols * w, (len(things) + cols - 1) // cols * h))
    for i, (_, im, _) in enumerate(things):
        im = im.copy()
        im.thumbnail((w - 40, h - 30), Image.Resampling.LANCZOS)
        sheet.alpha_composite(im, (i % cols * w + (w - im.width) // 2, i // cols * h + (h - im.height) // 2))
    sheet.save(PREVIEW)


if __name__ == "__main__":
    preview()

