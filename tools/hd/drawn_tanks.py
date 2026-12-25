"""Italian, British and American tanks drawn in code: side view from the left, guns left, light from the upper left.

draw() yields ((unit numbers), RGBA picture cropped to its box, length in metres of the whole picture, gun
included). Everything is built in centimetres from points (x, height, z): x runs from the front of the vehicle
to the right, height up from the ground, z away from the viewer (0 = outer face of the near track). The camera
stands 10 degrees above the horizon, so roofs and decks show as thin bands. Most types were compared with side
plates (wwii.site), which are not part of the output; the Locust, T30, Bishop, Sexton, Tetrarch, M4A3E2, the turret
of the M8 and the Semoventi 75/34, 105/25 and 47/32 had no side plate and are less certain.
Run this file to write art/hd/units/drawn-tanks-preview.png.
"""
from math import atan2, cos, degrees, hypot, pi, radians, sin
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from drawn import CHAIN_L, INK, SS, Kit, laid, mix, oval, patches
from vehicles import Pen

PREVIEW = Path(__file__).resolve().parents[2] / "art" / "hd" / "units" / "drawn-tanks-preview.png"
WIDTH = 1000                                    # of a finished picture
UP, BACK = cos(radians(10)), sin(radians(10))
LIGHT = (-.45, .72, -.53)

OD, GREEN, SAND = (99, 97, 66), (84, 96, 62), (184, 158, 108)
RUBBER, DARK, STEEL, WOOD, CANVAS = (52, 52, 54), (30, 30, 29), (104, 106, 106), (126, 98, 64), (128, 118, 88)


def at(x, h, z=0):
    """To the flat measure of Kit (y down)."""
    return x, -h * UP - z * BACK


def normal(face):
    """Unit normal on the side that is turned to the viewer."""
    a, b, c, d = face if len(face) == 4 else (*face[:3], face[0])
    p, q = ((c, a), (d, b)) if len(face) == 4 else ((b, a), (c, a))
    (ux, uy, uz), (vx, vy, vz) = ([float(m[i] - n[i]) for i in (0, 1, 2)] for m, n in (p, q))
    n = (uy * vz - uz * vy, uz * vx - ux * vz, ux * vy - uy * vx)
    s = (n[0] ** 2 + n[1] ** 2 + n[2] ** 2) ** .5 or 1
    if n[1] * BACK - n[2] * UP < 0:
        s = -s
    return n[0] / s, n[1] / s, n[2] / s


def light(n):
    return .30 + 1.1 * max(0, n[0] * LIGHT[0] + n[1] * LIGHT[1] + n[2] * LIGHT[2])


class Rig(Kit, Pen):
    """Kit's volume, texture and ink line for solids given in centimetres; rivets and lamps come from Pen."""

    def __init__(self, x0, x1, top, seed, paint, low=8):
        super().__init__((x0, -top, x1, low), WIDTH / (x1 - x0), seed)
        self.paint = paint

    # Kit's soft lines, rivets and shadows on a layer of their own size instead of the whole canvas
    def _layer(self, pts, pad):
        xs, ys = [p[0] for p in pts], [p[1] for p in pts]
        x0, y0 = max(0, int(min(xs) - pad)), max(0, int(min(ys) - pad))
        size = max(1, min(self.w, int(max(xs) + pad)) - x0), max(1, min(self.h, int(max(ys) + pad)) - y0)
        return x0, y0, size

    def line(self, pts, w, col=INK, alpha=255):
        pts, w = [self.px(p) for p in pts], max(1, round(w * self.k))
        col = tuple(map(int, col))
        if alpha == 255:
            ImageDraw.Draw(self.im).line(pts, fill=col + (255,), width=w, joint="curve")
            return
        x0, y0, size = self._layer(pts, w + 2)
        im = Image.new("RGBA", size, col + (0,))
        ImageDraw.Draw(im).line([(x - x0, y - y0) for x, y in pts], fill=col + (alpha,), width=w, joint="curve")
        self.im.alpha_composite(im, (x0, y0))

    def bolts(self, a, b, n, r=None):
        q = (r or 1.7 * SS / self.k) * self.k
        (x, y), (u, v) = self.px(a), self.px(b)
        x0, y0, size = self._layer([(x, y), (u, v)], q + 4)
        im = Image.new("RGBA", size)
        d = ImageDraw.Draw(im)
        for i in range(n):
            t = i / max(1, n - 1)
            g, h = x + (u - x) * t - x0, y + (v - y) * t - y0
            d.ellipse((g - q, h - q + 1, g + q + 1, h + q + 2), fill=(15, 16, 20, 170))
            d.ellipse((g - q, h - q, g + q - 1, h + q - 1), fill=(255, 255, 255, 75))
        self.im.alpha_composite(im, (x0, y0))

    def dark(self, pts, strength=.45, blur=4):
        pts = [self.px(p) for p in pts]
        x0, y0, size = self._layer(pts, blur * SS * 3)
        m = Image.new("L", size)
        ImageDraw.Draw(m).polygon([(x - x0, y - y0) for x, y in pts], fill=int(255 * strength))
        box = (x0, y0, x0 + size[0], y0 + size[1])
        m = ImageChops.multiply(m.filter(ImageFilter.GaussianBlur(blur * SS)), self.im.getchannel("A").crop(box))
        s = Image.new("RGBA", size, (10, 11, 16, 0))
        s.putalpha(m)
        self.im.alpha_composite(s, (x0, y0))

    def on(self, z, *pts):
        return [at(x, h, z) for x, h in pts]

    def mesh(self, faces, col=None, blur=1.6, **kw):
        """Smooth surface out of many small faces, the far ones first."""
        faces = sorted(faces, key=lambda f: -sum(p[2] for p in f) / len(f))
        flat = [[self.px(at(*p)) for p in f] for f in faces]
        xs, ys, pad = [p[0] for f in flat for p in f], [p[1] for f in flat for p in f], int(self.ink) + 4
        x0, y0 = max(0, int(min(xs)) - pad), max(0, int(min(ys)) - pad)
        x1, y1 = min(self.w, int(max(xs)) + pad + 1), min(self.h, int(max(ys)) + pad + 1)
        m, s = Image.new("L", (x1 - x0, y1 - y0)), Image.new("L", (x1 - x0, y1 - y0), 100)
        dm, ds = ImageDraw.Draw(m), ImageDraw.Draw(s)
        for f, g in zip(faces, flat):
            g = [(x - x0, y - y0) for x, y in g]
            v = int(120 * light(normal(f)))
            dm.polygon(g, fill=255)
            ds.polygon(g, fill=v, outline=v)
        self.put(m, x0, y0, col or self.paint, np.asarray(s.filter(ImageFilter.GaussianBlur(blur * SS)), float) / 120, **kw)

    def plate(self, face, col=None, k=1.0, **kw):
        v = light(normal(face)) * k
        self.poly([at(*p) for p in face], col or self.paint, v * 1.07, v * .92, **kw)

    def prism(self, side, z0, z1, col=None, top=None, k=1.0, **kw):
        """Side view (clockwise from the lower front end) drawn out from z0 to z1."""
        for (x, h), (u, g) in zip(side, side[1:] + side[:1]):
            if u > x + .01:
                self.plate([(x, h, z0), (u, g, z0), (u, g, z1), (x, h, z1)], top or col, k, **kw)
        self.poly(self.on(z0, *side), col or self.paint, .97 * k, .74 * k, **kw)

    def flank(self, side, z0, lean, z1, col=None, k=1.0, **kw):
        """Like prism, but the side walls lean inwards by `lean` for every centimetre above the lowest point."""
        base = min(h for _, h in side)
        near = lambda h: z0 + (h - base) * lean
        for (x, h), (u, g) in zip(side, side[1:] + side[:1]):
            if u > x + .01:
                self.plate([(x, h, near(h)), (u, g, near(g)), (u, g, z0 + z1 - near(g)), (x, h, z0 + z1 - near(h))], col, k, **kw)
        v = light((0, lean / hypot(1, lean), -1 / hypot(1, lean))) * k
        self.poly([at(x, h, near(h)) for x, h in side], col or self.paint, v * 1.15, v * .9, **kw)

    def loft(self, low, h0, high, h1, col=None, top=None, lid=True, **kw):
        """Flat-sided turret: plan (x, z) at the foot and at the roof."""
        c = np.array((sum(p[0] for p in low) / len(low), (h0 + h1) / 2, sum(p[1] for p in low) / len(low)))
        faces = []
        for i in range(len(low)):
            j = (i + 1) % len(low)
            f = [(low[i][0], h0, low[i][1]), (low[j][0], h0, low[j][1]), (high[j][0], h1, high[j][1]), (high[i][0], h1, high[i][1])]
            a, b, d = [np.array(p, float) for p in (f[0], f[1], f[3])]
            n = np.cross(b - a, d - a)
            if n @ (a - c) < 0:
                n = -n
            if n[1] * BACK - n[2] * UP > 0:
                faces.append(f)
        for f in sorted(faces, key=lambda f: -sum(p[2] for p in f)):
            self.plate(f, col, **kw)
        if lid:
            self.plate([(x, h1, z) for x, z in high], top or col, **kw)

    def cast(self, rows, z, col=None, p=2.6, taper=0.0, n=56, steps=4, **kw):
        """Rounded casting from rows (height, front x, rear x, half width) round the middle plane z."""
        rows = [np.array(r, float) for r in rows]
        fine = []
        for a, b, c, d in zip([rows[0]] + rows, rows, rows[1:], rows[2:] + [rows[-1]]):
            for t in np.arange(steps) / steps:
                fine.append(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
        fine.append(rows[-1])

        def ring(r):
            h, f, e, w = r
            out = []
            for i in range(n):
                a = 2 * pi * i / n
                u, v = (abs(g) ** (2 / p) * (1 if g >= 0 else -1) for g in (cos(a), sin(a)))
                out.append(((f + e) / 2 + (e - f) / 2 * u, h, z + w * v * (1 - taper * max(0, -u))))
            return out
        rings = [ring(r) for r in fine]
        faces = [[a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]] for a, b in zip(rings, rings[1:]) for i in range(n)]
        c = np.mean([q for r in rings for q in r], 0)
        seen = []
        for f in faces:
            m = normal(f)
            q = [sum(v[i] for v in f) / 4 - c[i] for i in (0, 1, 2)]
            if m[0] * q[0] + m[1] * q[1] + m[2] * q[2] > -1e-6 or abs(m[1]) > .75:
                seen.append(f)
        lid = [tuple(q) for q in rings[-1]]
        mid = tuple(np.mean(lid, 0))
        seen += [[lid[i], lid[(i + 1) % n], mid, mid] for i in range(n)]
        self.mesh(seen, col, **kw)

    def drum(self, x, z, r, h0, h1, col=None, r1=None, **kw):
        r1 = r if r1 is None else r1
        self.cast([(h0, x - r, x + r, r), (h1, x - r1, x + r1, r1)], z, col, p=2, steps=1, n=40, **kw)

    def rod(self, a, b, r, r2=None, col=None, **kw):
        self.tube(at(*a), at(*b), r, r2, col or self.paint, **{"lo": .45, "hi": 1.35, **kw})

    def ring(self, x, h, z, r, col=None, **kw):
        self.disc(*at(x, h, z), r, col or self.paint, **kw)

    def studs(self, a, b, n, z=0, r=1.3):
        """Rivets with Pen's dark socket and lit head."""
        self.bolts(at(*a, z), at(*b, z), n, r)

    def groove(self, z, *pts):
        self.seam(self.on(z, *pts))

    def shade(self, z, *pts, k=.5, blur=5):
        self.dark(self.on(z, *pts), k, blur)

    def out(self, dust=(150, 130, 96), strength=.34, high=75):
        """Dust on the lower parts, then the reduced picture with its length in metres."""
        a = np.asarray(self.im).astype(float)
        h = -(np.arange(self.h) / self.k + self.y0) / UP
        t = np.clip(1 - h / high, 0, 1)[:, None] * strength * np.clip(1 + 3.2 * self.grain, .3, 1.8)
        a[..., :3] = a[..., :3] * (1 - t[..., None]) + np.array(dust) * t[..., None] * np.clip(a[..., :3].mean(-1, keepdims=True) / 90, .25, 1)
        self.im = Image.fromarray(a.clip(0, 255).astype("uint8"))
        im = self.done()
        return im, round(im.width * SS / self.k / 100, 2)


# ---------------------------------------------------------------- running gear

def belt(circles):
    """Line of a track round circles (x, height, r) given clockwise: front, top, rear, then the wheels forwards."""
    c = [(x, -h * UP, r) for x, h, r in circles]
    ways = []
    for (x, y, r), (u, v, s) in zip(c, c[1:] + c[:1]):
        d = hypot(u - x, v - y)
        e = ((u - x) / d, (v - y) / d)
        k = (r - s) / d
        w = max(0, 1 - k * k) ** .5
        ways.append((e[0] * k + e[1] * w, e[1] * k - e[0] * w))
    path = []
    for i, (x, y, r) in enumerate(c):
        a, b = (degrees(atan2(n[1], n[0])) for n in (ways[i - 1], ways[i]))
        turn = (b - a + 180) % 360 - 180
        n = max(1, int(abs(turn) / 12))
        path += [(x + r * cos(radians(a + turn * j / n)), y + r * sin(radians(a + turn * j / n))) for j in range(n + 1)]
    return path


def tread(k, path, wide, thick, pitch):
    """Upper surfaces of the near track, as far as they show, then its outer edge of links."""
    lift = wide * BACK
    n = len(path)
    for i in range(n):
        a, b = path[i], path[(i + 1) % n]
        top = b[0] > a[0]
        col = (74, 70, 65) if top else (47, 44, 42)
        ImageDraw.Draw(k.im).polygon([k.px(q) for q in (a, b, (b[0], b[1] - lift), (a[0], a[1] - lift))], fill=col + (255,))
        length = hypot(b[0] - a[0], b[1] - a[1])
        for j in range(int(length / pitch)):
            t = (j + .5) * pitch / length
            x, y = a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t
            k.line([(x, y), (x, y - lift)], pitch * .18, INK)
    links(k, path, thick, pitch)


def links(k, path, w, pitch):
    """Outer edge of the belt, link by link, brighter where it faces the light."""
    p = np.array(path + path[:1], float)
    k.line([tuple(q) for q in p] + [tuple(p[1])], w + 2.4 * SS / k.k, INK)
    k.line([tuple(q) for q in p] + [tuple(p[1])], w * .6, (46, 43, 41))
    seg = np.hypot(*(p[1:] - p[:-1]).T)
    at_ = np.concatenate([[0], seg.cumsum()])
    n = max(8, round(at_[-1] / pitch))
    d = ImageDraw.Draw(k.im)
    for i in range(n):
        a, b = [np.array([np.interp((i + o) * at_[-1] / n % at_[-1], at_, p[:, j]) for j in (0, 1)]) for o in (.1, .84)]
        u = (b - a) / max(1e-6, np.hypot(*(b - a)))
        o = np.array((u[1], -u[0])) * w / 2     # outwards
        up = .58 + .5 * max(0, -o[1] / (w / 2)) + .2 * max(0, -o[0] / (w / 2)) + .05 * np.sin(i * 2.7)
        for lo, col in ((-.05, mix(INK, CHAIN_L, up)), (.55, mix(INK, CHAIN_L, min(1, up * 1.35)))):
            d.polygon([k.px(q) for q in (a + o, b + o, b + o * lo, a + o * lo)], fill=tuple(map(int, col)) + (255,))
        m = (a + b) / 2
        k.line([m - o * .95, m + o * .1], pitch * .24, (60, 56, 52))


def far_side(k, path, z, belly):
    """The other track and the shadow under the hull: dark shapes only."""
    up = [(x, y - z * BACK) for x, y in path]
    ImageDraw.Draw(k.im).polygon([k.px(p) for p in up], fill=(25, 25, 24, 255))
    k.line(up + up[:2], 7, (38, 36, 34))
    k.prism(belly, 44, 180, DARK, k=.9, rim=.3)


def wheel(k, x, h, r, z=6, wide=16, col=None, tyre=.2, spokes=0, hub=.26, bolts=6, dish=.75):
    """Road wheel; spokes = 0 draws a pressed disc."""
    col = col or k.paint
    k.ring(x, h, z + wide, r, (34, 34, 35), rim=.3)
    k.disc(*at(x, h, z), r, RUBBER, top=1.35, bot=.75, ink=.9)
    k.disc(*at(x, h, z), r * (1 - tyre), col, top=1.15, bot=.8, ink=.6)
    c = at(x, h, z)
    if spokes:
        R = r * (1 - tyre) * .84
        k.disc(*c, R, (36, 36, 34), rim=0, ink=.4)
        for i in range(spokes):
            a = i * 2 * pi / spokes + .35 + x * .013
            k.tube(c, (c[0] + R * 1.06 * cos(a), c[1] + R * 1.06 * sin(a)), r * .13, r * .10, col, lo=.6, hi=1.2, ink=.5)
    else:
        k.disc(*c, r * (1 - tyre) * dish, mix(col, INK, .2) if isinstance(col, tuple) else col, top=.75, bot=1.0, ink=.35, rim=.5)
    k.disc(*c, r * hub, col, top=1.25, bot=.8, ink=.6)
    for i in range(bolts):
        a = i * 2 * pi / bolts
        k.disc(c[0] + r * hub * .64 * cos(a), c[1] + r * hub * .64 * sin(a), r * .04, INK, rim=0, ink=0)


def sprocket(k, x, h, r, teeth, z=4, col=None, holes=6, wide=30):
    col = col or k.paint
    k.ring(x, h, z + wide, r * .95, (36, 36, 35), rim=.3)
    c = at(x, h, z)
    for i in range(teeth):
        a = i * 2 * pi / teeth
        e, f = a - pi / teeth * .75, a + pi / teeth * .75
        k.poly([(c[0] + r * q * cos(b), c[1] + r * q * sin(b)) for q, b in ((.8, e), (1.02, a - .06), (1.02, a + .06), (.8, f))], col, 1.1, .7, ink=.6)
    k.disc(*c, r * .84, col, top=1.12, bot=.72, ink=.7)
    k.disc(*c, r * .62, col, top=.8, bot=1.0, ink=.4, rim=.5)
    for i in range(holes):
        a = i * 2 * pi / holes + .3
        k.disc(c[0] + r * .46 * cos(a), c[1] + r * .46 * sin(a), r * .07, INK, rim=0, ink=0)
    k.disc(*c, r * .3, col, top=1.25, bot=.75, ink=.6)
    for i in range(8):
        a = i * pi / 4
        k.disc(c[0] + r * .21 * cos(a), c[1] + r * .21 * sin(a), r * .03, INK, rim=0, ink=0)


def roller(k, x, h, r, z=6, col=None):
    k.ring(x, h, z + 14, r, (36, 36, 36), rim=.3)
    k.ring(x, h, z, r, RUBBER, top=1.2, bot=.75, ink=.8)
    k.ring(x, h, z, r * .68, col, top=1.15, bot=.8, ink=.4)
    k.ring(x, h, z, r * .24, col, ink=.4)


def vvss(k, x, a, b, h, top=97, ret=True, over=False, spokes=6, r=25.5):
    """Vertical volute bogie of the M3 / M4: bracket, two arms, two wheels; the return roller sits behind the
    bracket on its own arm, on the early type on top of it."""
    for w in (a, b):
        wheel(k, w, h, r, 9, 20, spokes=spokes)
    z = 4
    if over:
        k.poly(k.on(z, (x - 8, top - 8), (x - 4, top + 6), (x + 4, top + 6), (x + 8, top - 8)), k.paint, 1.1, .8, ink=.7)
        roller(k, x, top + 1, 7.5, 2)
    for w in (a, b):
        s = 1 if w > x else -1
        k.poly(k.on(z, (x + s * 4, 60), (x + s * 14, 58), (w - s * 7, h + 9), (w + s * 5, h + 7), (w + s * 7, h - 4), (w - s * 4, h - 8), (x + s * 15, 44), (x + s * 3, 41)),
               k.paint, 1.1, .74, ink=.8)
        k.ring(w, h, z, 5.4, top=1.3, bot=.8, ink=.6)
        k.ring(w, h, z, 2, DARK, ink=0, rim=0)
    t = top if not over else top - 8
    side = [(x - 14, 44), (x - 18, 62), (x - 21, t - 9), (x - 21, t), (x + 21, t), (x + 21, t - 9), (x + 18, 62), (x + 14, 44), (x + 8, 38), (x - 8, 38)]
    k.poly(k.on(z - 2, *side), k.paint, 1.14, .74)
    for o in (-10, 0, 10):
        k.poly(k.on(z - 3, (x + o - 1.8, 56), (x + o - 2.4, t - 10), (x + o + 2.4, t - 10), (x + o + 1.8, 56)), k.paint, 1.25, .95, ink=.5)
    k.groove(z - 2, (x - 20, t - 9), (x + 20, t - 9))
    k.studs((x - 17, t - 4), (x + 17, t - 4), 5, z - 2)
    for o in (-6, 6):
        k.ring(x + o, 48, z - 3, 3.6, top=1.3, bot=.8, ink=.6)
    if ret and not over:
        k.poly(k.on(z, (x + 12, t - 2), (x + 14, t - 11), (x + 32, t + 1), (x + 30, t + 7)), k.paint, 1.1, .8, ink=.7)
        roller(k, x + 32, t + 3, 8, 2)
        k.poly(k.on(z, (x - 16, t), (x - 12, t + 5), (x + 12, t + 5), (x + 16, t)), k.paint, 1.1, .8, ink=.6)


# ---------------------------------------------------------------- small parts

def gun(k, z, *parts, col=None):
    """Barrel in steps: (x0, h0, r0, x1, h1, r1) from the muzzle backwards; the bore is not seen from the side."""
    for x0, h0, r0, x1, h1, r1 in parts:
        k.rod((x0, h0, z), (x1, h1, z), r0, r1, col)


def m2(k, x, h, z, s=1):
    """0.5 inch machine gun on its pintle, muzzle left (s = 1) or right."""
    g = (62, 64, 64)
    k.rod((x, h, z), (x, h + 17, z), 2.2, 1.8, g)
    k.rod((x - s * 84, h + 24, z), (x - s * 8, h + 23, z), 1.4, 1.5, g, ink=.7)
    k.rod((x - s * 48, h + 23.6, z), (x - s * 14, h + 23, z), 2.5, 2.5, g, ink=.7)
    k.poly(k.on(z, (x - 16, h + 18), (x - 16, h + 28), (x + 27, h + 28), (x + 27, h + 18)), g, 1.2, .75, ink=.8)
    k.poly(k.on(z - 6, (x - 9, h + 12), (x - 9, h + 24), (x + 9, h + 24), (x + 9, h + 12)), OD, 1.1, .8, ink=.7)
    k.rod((x + s * 27, h + 25, z), (x + s * 34, h + 25, z), 1.3, 1.3, g, ink=.6)


def star(k, x, h, z, r, up=1.0):
    pts = [(x + r * (1 if i % 2 == 0 else .40) * sin(pi * i / 5), h + up * r * (1 if i % 2 == 0 else .40) * cos(pi * i / 5)) for i in range(10)]
    k.poly(k.on(z, *pts), (206, 204, 192), 1.02, .9, ink=0, rim=0, tex=1.6)


def lamp(k, x, h, z):
    """Headlight in its guard."""
    k.poly(k.on(z, (x - 4, h), (x - 4, h + 9), (x + 3, h + 10), (x + 5, h)), k.paint, 1.2, .8, ink=.7)
    k.line(k.on(z, (x - 9, h - 2), (x - 9, h + 9), (x - 3, h + 15), (x + 6, h + 14), (x + 11, h + 4)), 1.6, INK)
    k.line(k.on(z, (x - 9, h - 2), (x - 9, h + 9), (x - 3, h + 15), (x + 6, h + 14), (x + 11, h + 4)), .8, mix(OD, (255, 255, 255), .15))


def eye(k, x, h, z, r=4.5):
    k.line([at(x + r * cos(a), h + r * .3 + r * sin(a), z) for a in np.linspace(-.3, pi + .3, 12)], 2.6, INK)
    k.line([at(x + r * cos(a), h + r * .3 + r * sin(a), z) for a in np.linspace(-.3, pi + .3, 12)], 1.4, mix(OD, (255, 255, 255), .2))


# ---------------------------------------------------------------- M4 family

def m4_gear(k, z_far=220, rear=0):
    """Chassis of the M4: front drive, three bogies, 589 long. `rear` moves the hind parts back (M4A4)."""
    wheels = [(88, 177), (237, 325), (383, 470)]
    path = belt([(38, 82, 35), (180, 101, 3), (420, 101, 3), (541, 75, 32), (470, 34, 31), (88, 34, 31)])
    far_side(k, path, z_far, [(40, 60), (30, 100), (60, 118), (560, 118), (560, 60), (520, 46), (90, 44)])
    k.cast([(56, 26, 90, 86), (74, 8, 90, 88), (92, 4, 90, 88), (108, 14, 90, 88), (118, 36, 90, 86)], 131, p=5, ink=.9)
    k.prism([(60, 48), (60, 118), (560, 118), (560, 72), (520, 48)], 46, 60, mix(OD, INK, .45) if isinstance(k.paint, tuple) else k.paint, k=.62, rim=.4)
    k.shade(46, (40, 122), (570, 122), (570, 96), (40, 96), k=.75, blur=6)
    sprocket(k, 38, 82, 33, 13)
    wheel(k, 541, 75, 27, 8, 22, tyre=.1, spokes=6, hub=.3)
    for (a, b), x in zip(wheels, (133, 281, 427)):
        vvss(k, x, a, b, 34)
    tread(k, path, 42, 6.5, 15.2)


def m4_hull(k, cast=False, glacis=(46, 118, 168, 186), star_at=None):
    """Upper hull over the tracks: welded with a sharp glacis, or the rounded casting of the M4A1."""
    z1 = 262
    if cast:
        prof = [(40, 118), (48, 128), (72, 146), (106, 166), (140, 180), (180, 186), (240, 188), (392, 188), (452, 181), (520, 167), (566, 156), (576, 146), (578, 118)]
        faces, rows = [], []
        for i in range(9):
            a = i / 8 * pi / 2
            drop = 20 * (1 - sin(a))
            rows.append([(x + drop * .25 * (1 if x < 200 else -.4), 118 + (h - 118) * (1 - drop / 70), 26 * (1 - cos(a))) for x, h in prof])
        rows.append([(x, h, z1 - 26) for x, h in prof])
        for a, b in zip(rows, rows[1:]):
            faces += [[a[i], a[i + 1], b[i + 1], b[i]] for i in range(len(prof) - 1)]
        faces += [[(p[0], 118, 0), p, q, (q[0], 118, 0)] for p, q in zip(rows[0], rows[0][1:])]
        k.mesh(faces, blur=2.5)
    else:
        x0, h0, x1, h1 = glacis
        k.prism([(x0, h0), (x1, h1), (330, h1), (574, 157), (584, 118)], 0, z1)
        k.groove(0, (x1 + 4, h1 - 6), (330, h1 - 6), (570, 149))
        for z in (62, 200):                         # drivers' hoods on the glacis
            k.prism([(x1 - 40, h1 - 22), (x1 - 34, h1 - 2), (x1 - 4, h1 + 3), (x1 + 16, h1)], z - 26, z + 26, ink=.8)
    # engine deck
    for z in (60, 131, 200):
        k.line([at(418, 173, z), (at(556, 159, z))], 1.1, INK, 150)
    k.prism([(408, 176), (412, 184), (452, 180), (454, 171)], 96, 166, ink=.8)
    for x in (470, 484, 498, 512, 526, 540):
        k.line([at(x, 168 - (x - 470) * .1, 86), at(x, 168 - (x - 470) * .1, 176)], 1.6, INK, 170)
    for x, h in ((486, 163), (530, 158)):
        k.drum(x, 30, 6, h, h + 3, ink=.7)
    eye(k, 556, 156, 16)
    # fender lip and front mudguard
    k.poly(k.on(-1, (6, 108), (14, 117), (44, 121), (584, 121), (596, 114), (592, 111), (560, 116), (44, 116), (18, 111), (8, 104)), k.paint, 1.25, .85, ink=.8)
    k.shade(0, (40, 116), (590, 116), (590, 108), (40, 108), k=.4, blur=3)
    lamp(k, 66 if not cast else 60, 131, 34)
    lamp(k, 66 if not cast else 60, 131, 214)


def turret75(k, x=0, gun_kind="75", box=False):
    """Low cast turret of the 75 mm M4; the Firefly adds its radio box and the long gun."""
    z = 131
    k.shade(60, (206 + x, 192), (402 + x, 192), (410 + x, 180), (206 + x, 180), k=.55)
    if box:
        k.prism([(402 + x, 200), (402 + x, 238), (452 + x, 238), (452 + x, 200)], 76, 186)
        k.groove(76, (406 + x, 232), (448 + x, 232))
    k.cast([(187, 214 + x, 386 + x, 88), (193, 209 + x, 401 + x, 95), (206, 213 + x, 406 + x, 97), (222, 221 + x, 405 + x, 95),
            (237, 230 + x, 401 + x, 89), (246, 238 + x, 392 + x, 80), (251.5, 249 + x, 374 + x, 66), (253, 268 + x, 350 + x, 46)], z, p=2.9, taper=.25)
    # gun with rotor shield
    if gun_kind == "75":
        gun(k, z, (10 + x, 219, 5.2, 150 + x, 219, 6.4), (150 + x, 219, 7.8, 196 + x, 219, 9))
        k.cast([(200, 198 + x, 226 + x, 34), (207, 191 + x, 226 + x, 39), (219, 189 + x, 230 + x, 41), (230, 194 + x, 234 + x, 39), (238, 205 + x, 236 + x, 32)], z, p=5)
    elif gun_kind == "17":
        gun(k, z, (-188, 222, 5.0, 60, 221, 6.6), (60, 221, 8.0, 192, 220, 9.4))
        k.rod((-199, 222, z), (-181, 222, z), 8.6, 8.0)
        k.ring(-190, 222, z - 8, 2.6, DARK, ink=0, rim=0)
        k.cast([(199, 197, 226, 38), (207, 189, 226, 43), (220, 187, 230, 45), (232, 192, 234, 43), (240, 204, 236, 34)], z, p=5)
    else:                                           # 105 mm howitzer
        gun(k, z, (54 + x, 219, 7.6, 150 + x, 219, 8.6), (150 + x, 219, 11, 190 + x, 219, 13))
        k.cast([(194, 190 + x, 226 + x, 40), (203, 180 + x, 226 + x, 47), (219, 177 + x, 230 + x, 49), (235, 184 + x, 234 + x, 46), (243, 198 + x, 236 + x, 36)], z, p=4)
    # roof: cupola ring with split hatch, ventilator, sight vane, loader's hatch
    k.drum(332 + x, 166, 29, 253, 258)
    k.drum(332 + x, 166, 21, 258, 262)
    k.drum(300 + x, 92, 17, 252, 255, ink=.8)
    k.drum(276 + x, 131, 8, 253, 258, r1=5, ink=.8)
    k.prism([(262 + x, 252), (262 + x, 262), (270 + x, 262), (270 + x, 252)], 160, 170, ink=.8)
    # pistol port, lifting eyes
    k.poly(k.on(36, (310 + x, 202), (308 + x, 226), (331 + x, 226), (333 + x, 202)), k.paint, 1.15, .82, ink=.8)
    k.poly(k.on(36, (315 + x, 207), (314 + x, 221), (326 + x, 221), (327 + x, 207)), k.paint, .95, .78, ink=.5)
    eye(k, 250 + x, 240, 60)
    eye(k, 384 + x, 238, 62)


def turret76(k, x=0, gun_kind="76"):
    """Long T23 turret with the square bustle, 76 mm gun with or without its brake."""
    z = 131
    k.shade(60, (214 + x, 192), (396 + x, 192), (404 + x, 180), (214 + x, 180), k=.55)
    k.cast([(187, 222 + x, 388 + x, 88), (193, 215 + x, 400 + x, 95), (205, 215 + x, 420 + x, 97), (216, 218 + x, 440 + x, 97), (232, 224 + x, 448 + x, 94),
            (244, 232 + x, 447 + x, 88), (251, 243 + x, 438 + x, 76), (253.5, 268 + x, 416 + x, 56)], z, p=3.8, taper=.28)
    gun(k, z, (-124 + x, 221, 5.0, 60 + x, 220, 6.6), (60 + x, 220, 7.2, 172 + x, 220, 8.2), (160 + x, 220, 11, 200 + x, 220, 12))
    k.rod((-148 + x, 221, z), (-120 + x, 221, z), 7.6, 7.2)
    for o in (-141, -130):
        k.poly([at(o + x + 3 * cos(a), 221 + 3.4 * sin(a), z - 7) for a in np.linspace(0, 6.28, 16)], DARK, ink=0, rim=0)
    k.cast([(197, 201 + x, 228 + x, 46), (205, 194 + x, 230 + x, 52), (220, 191 + x, 232 + x, 54), (235, 195 + x, 236 + x, 51), (243, 205 + x, 240 + x, 42)], z, p=6)
    k.drum(336 + x, 168, 33, 253, 265, r1=29)
    k.drum(336 + x, 168, 22, 265, 270)
    k.drum(298 + x, 90, 19, 253, 257, ink=.8)
    k.drum(410 + x, 131, 9, 254, 259, r1=6, ink=.8)
    k.poly(k.on(36, (300 + x, 206), (298 + x, 229), (320 + x, 229), (322 + x, 206)), k.paint, 1.15, .82, ink=.8)
    eye(k, 246 + x, 243, 62)
    eye(k, 426 + x, 243, 62)


def sherman(paint, seed, cast=False, gun_kind="75", stars=False, x0=-6):
    def unit():
        k = Rig(x0, 606, 312, seed, paint)
        m4_gear(k)
        m4_hull(k, cast)
        if stars:
            star(k, 236, 152, 0, 19)
        if gun_kind == "76":
            turret76(k)
            if stars:
                star(k, 366, 222, 36, 15)
        else:
            turret75(k, 0, gun_kind, gun_kind == "17")
            if stars:
                star(k, 362, 219, 36, 14)
        if stars:
            m2(k, 372 if gun_kind != "76" else 392, 255, 150)
        return k.out()
    return unit


def jumbo(gun_kind, x0):
    """M4A3E2: welded hull with thicker sides, tall heavy turret with a thick square shield."""
    def unit():
        k = Rig(x0, 606, 312, 416, OD)
        m4_gear(k)
        m4_hull(k, glacis=(36, 118, 160, 188))
        k.groove(0, (196, 128), (560, 128))
        star(k, 250, 156, 0, 18)
        z = 131
        k.shade(60, (206, 192), (402, 192), (410, 180), (206, 180), k=.55)
        k.cast([(187, 212, 392, 92), (193, 204, 410, 100), (206, 206, 432, 103), (222, 210, 444, 103), (238, 215, 446, 100), (249, 223, 440, 93),
                (256, 236, 428, 80), (258.5, 262, 404, 58)], z, p=3.8, taper=.2)
        if gun_kind == "75":
            gun(k, z, (14, 220, 5.2, 150, 220, 6.4), (142, 220, 8.5, 186, 220, 10))
        else:
            gun(k, z, (-122, 221, 5.2, 60, 220, 6.6), (60, 220, 7.2, 168, 220, 8.2), (150, 220, 10.5, 186, 220, 12))
        k.prism([(180, 192), (180, 247), (212, 249), (212, 192)], 66, 196)
        k.studs((186, 240), (206, 241), 3, 66)
        k.drum(336, 168, 33, 258, 270, r1=29)
        k.drum(336, 168, 22, 270, 274)
        k.drum(292, 90, 19, 258, 262, ink=.8)
        eye(k, 240, 249, 58)
        eye(k, 428, 248, 60)
        star(k, 362, 222, 28, 16)
        m2(k, 396, 259, 150)
        return k.out()
    return unit


def m10_hull(k):
    """Hull of the M10 / M36 with sloped side plates over the M4 chassis."""
    k.prism([(22, 104), (38, 124), (580, 124), (590, 104)], 0, 262, k=.9)
    k.flank([(56, 124), (150, 180), (548, 174), (584, 124)], 2, .42, 258)
    for x in (178, 262, 330, 408, 470, 540):        # bosses for extra armour
        for h in (134, 164):
            k.ring(x, h, 2 + (h - 124) * .42, 4, top=1.35, bot=.7, ink=.7)
    k.groove(0, (24, 122), (584, 122))
    k.studs((60, 112), (570, 112), 20)
    for x in (440, 458, 476, 494, 512):
        k.line([at(x, 177, 70), at(x, 176, 190)], 1.7, INK, 180)
    for z in (76, 186):
        k.prism([(118, 160), (128, 178), (164, 181), (190, 180)], z - 30, z + 30, ink=.8)
    lamp(k, 70, 134, 42)
    lamp(k, 70, 134, 214)


def m10(paint, seed, achilles=False):
    """M10 with the 3 inch gun, or the 17-pounder with its brake; open five-sided turret with counterweights."""
    def unit():
        k = Rig(-160 if achilles else -106, 600, 306, seed, paint)
        m4_gear(k)
        m10_hull(k)
        if paint == OD:
            star(k, 232, 149, 12, 18)
        k.shade(20, (160, 190), (420, 190), (424, 178), (160, 178), k=.55)
        # far inner wall of the open turret, then the near one
        k.loft([(158, 90), (206, 34), (372, 34), (402, 70), (402, 192), (372, 228), (206, 228), (158, 172)], 184,
               [(190, 100), (222, 60), (372, 60), (392, 82), (392, 180), (372, 202), (222, 202), (190, 162)], 250, lid=False)
        k.plate([(224, 250, 66), (370, 250, 66), (370, 250, 196), (224, 250, 196)], DARK, ink=.4)
        k.plate([(190, 250, 100), (222, 250, 60), (222, 250, 202), (190, 250, 162)], ink=.7)
        k.poly([at(370, 250, 60), at(388, 250, 80), at(388, 250, 182), at(370, 250, 202)], k.paint, 1.1, .9, ink=.7)
        for x, h in ((234, 200), (234, 238), (340, 200), (340, 238)):
            k.ring(x, h, 34 + (h - 184) * .4, 3.6, top=1.35, bot=.7, ink=.7)
        k.rod((250, 218, 44), (274, 218, 44), 1.4, ink=.7)
        k.rod((296, 218, 44), (320, 218, 44), 1.4, ink=.7)
        if achilles:                                # long counterweight at the back of the roof
            k.prism([(384, 200), (384, 249), (468, 249), (468, 236), (424, 228), (400, 206)], 72, 190)
            gun(k, 131, (-136, 216, 5.2, 40, 215, 6.8), (40, 215, 8.2, 142, 215, 9.6))
            k.rod((-150, 216, 131), (-130, 216, 131), 8.8, 8.2)
            k.rod((-98, 216, 131), (-80, 216, 131), 9.2, 9.2)
            k.ring(-141, 216, 123, 2.8, DARK, ink=0, rim=0)
        else:
            k.prism([(388, 196), (386, 236), (404, 250), (424, 240), (430, 222), (412, 196)], 72, 190)
            gun(k, 131, (-100, 219, 5.6, 30, 219, 6.8), (30, 219, 7.4, 136, 219, 9.4))
        k.loft([(150, 100), (182, 82), (182, 180), (150, 162)], 192, [(150, 112), (192, 96), (192, 166), (150, 150)], 242)
        k.rod((132, 218, 131), (152, 218, 131), 12.5, 14)
        if paint == OD:
            star(k, 292, 218, 47, 14)
        m2(k, 402, 250, 131, -1)
        return k.out()
    return unit


def m36():
    """M36: M10 hull, round cast turret with a long bustle, 90 mm gun without brake."""
    k = Rig(-160, 600, 312, 496, OD)
    m4_gear(k)
    m10_hull(k)
    star(k, 232, 149, 12, 18)
    z = 131
    k.shade(20, (190, 190), (410, 190), (414, 178), (190, 178), k=.55)
    k.cast([(204, 330, 486, 84), (212, 320, 496, 88), (240, 320, 498, 88), (258, 322, 492, 84), (263, 330, 486, 80)], z, p=5)
    k.cast([(184, 208, 404, 90), (192, 204, 408, 96), (215, 210, 412, 97), (240, 220, 410, 92), (256, 228, 402, 86), (262, 234, 396, 82)], z, p=3.2, taper=.22)
    k.poly([at(*q) for q in ((246, 262, 84), (384, 262, 66), (384, 262, 196), (246, 262, 178))], DARK, 1, .9, ink=.6)
    k.poly([at(*q) for q in ((384, 262, 60), (486, 262, 62), (486, 262, 200), (384, 262, 202))], k.paint, 1.35, 1.2, ink=.7)
    gun(k, z, (-148, 229, 7.0, 40, 228, 8.6), (40, 228, 9.4, 160, 228, 11), (142, 228, 13.5, 184, 228, 15))
    k.cast([(197, 186, 224, 46), (206, 174, 228, 54), (226, 168, 232, 57), (244, 174, 236, 54), (253, 188, 238, 44)], z, p=3)
    k.ring(204, 226, 76, 11, top=1.3, bot=.8)
    k.ring(204, 226, 75, 5, ink=.6)
    star(k, 312, 224, 35, 16)
    eye(k, 262, 250, 50)
    m2(k, 440, 263, 131)
    return k.out()


def priest():
    """M7: open compartment on the M3 / M4 chassis, 105 mm howitzer low in front, pulpit with the machine gun."""
    k = Rig(-8, 600, 300, 529, OD)
    m4_gear(k)
    z1 = 262
    k.prism([(140, 118), (140, 196), (392, 196), (392, 118)], 236, z1, k=.75)                # far wall
    k.plate([(388, 118, 6), (392, 190, 6), (392, 190, 250), (388, 118, 250)], mix(OD, INK, .5))
    # howitzer in its recess right of the middle, recuperator above
    b = laid(k, *at(168, 176, 168))
    gun(b, 168, (12, 160, 7.6, 70, 166, 8.4), (60, 165, 9.4, 150, 173, 9.8))
    gun(b, 168, (66, 183, 6.2, 150, 191, 6.4))
    b.rod((20, 145, 168), (62, 149, 168), 4.4)
    k.prism([(66, 118), (128, 186), (158, 196), (158, 118)], 0, 140)
    k.prism([(66, 118), (128, 186), (158, 196), (158, 118)], 196, 200, k=.8)
    k.prism([(40, 118), (66, 128), (566, 128), (584, 118)], 0, z1, k=.95)
    # near side: high in front, folded plates in the middle, engine deck behind
    k.prism([(428, 128), (428, 166), (556, 150), (580, 122)], 0, z1)
    k.poly(k.on(0, (68, 120), (134, 198), (258, 198), (266, 176), (394, 174), (430, 166), (560, 149), (582, 120)), k.paint, 1.06, .78)
    k.plate([(134, 198, 0), (258, 198, 0), (258, 198, 5), (134, 198, 5)], ink=.6)
    k.prism([(268, 174), (268, 198), (392, 198), (398, 174)], -3, 2)
    for x in (286, 330, 374):
        k.ring(x, 177, -4, 3.2, top=1.3, bot=.7, ink=.6)
    k.poly(k.on(0, (156, 132), (156, 152), (180, 158), (370, 158), (392, 150), (392, 132)), k.paint, 1.12, .82, ink=.6)
    k.studs((80, 124), (570, 124), 24)
    for x in (470, 486, 502, 518, 534):
        k.line([at(x, 162 - (x - 470) * .13, 60), at(x, 162 - (x - 470) * .13, 200)], 1.6, INK, 170)
    k.prism([(426, 164), (426, 186), (524, 186), (524, 154)], 8, 60)                          # stowage basket with rolled canvas
    for x in (440, 466, 492, 514):
        k.rod((x, 190, 14), (x, 190, 56), 9, col=CANVAS)
        k.ring(x, 190, 13, 9, CANVAS, ink=.7)
    k.poly(k.on(6, (426, 172), (426, 187), (524, 187), (524, 172)), k.paint, 1.1, .8, ink=.7)
    # pulpit
    k.shade(0, (150, 198), (270, 198), (270, 184), (150, 184), k=.35)
    k.cast([(184, 168, 252, 42), (190, 166, 254, 44), (226, 166, 254, 44), (230, 166, 254, 44)], 214, p=2.4, steps=2)
    k.drum(210, 214, 37, 230, 231, DARK, ink=.4)
    star(k, 226, 140, -1, 17)
    lamp(k, 74, 130, 26)
    m2(k, 212, 230, 214)
    k.poly(k.on(-1, (4, 104), (14, 118), (44, 124), (584, 124), (596, 106), (560, 108), (200, 110), (60, 112)), k.paint, 1.2, .85, ink=.8)
    return k.out()


def sexton():
    """Sexton: open compartment with straight sides on the M4 chassis, 25-pounder left of the middle."""
    k = Rig(-22, 606, 262, 525, GREEN)
    m4_gear(k)
    z1 = 262
    k.prism([(150, 118), (150, 214), (400, 208), (400, 118)], 240, z1, k=.75)
    k.plate([(396, 118, 6), (400, 204, 6), (400, 204, 250), (396, 118, 250)], mix(GREEN, INK, .5))
    k.prism([(40, 118), (56, 140), (110, 164), (170, 170), (170, 118)], 0, z1)
    # gun: brake, barrel, recuperator below, its shield
    b = laid(k, *at(196, 186, 104))
    gun(b, 104, (4, 196, 5.4, 120, 190, 6.4), (110, 190.5, 7.8, 176, 187, 8.4))
    b.rod((-16, 197, 104), (14, 195.5, 104), 8.6, 8.2)
    for x in (-8, 3):
        b.ring(x, 196.6 - x * .05, 95, 2.4, DARK, ink=0, rim=0)
    b.rod((66, 176, 104), (176, 171, 104), 7.2)
    k.prism([(128, 160), (140, 206), (156, 208), (156, 160)], 62, 146)
    k.prism([(108, 160), (118, 174), (150, 178), (160, 160)], 176, 240, ink=.8)
    k.prism([(150, 160), (166, 214), (184, 216), (184, 160)], 150, 262)
    # near wall and engine deck
    k.prism([(400, 118), (400, 172), (556, 158), (580, 118)], 0, z1)
    k.poly(k.on(0, (118, 118), (126, 160), (160, 166), (178, 214), (398, 208), (404, 171), (562, 156), (582, 118)), k.paint, 1.06, .78)
    k.plate([(178, 214, 0), (398, 208, 0), (398, 208, 5), (178, 214, 5)], ink=.6)
    k.groove(0, (404, 170), (400, 122))
    k.groove(0, (250, 210), (250, 122))
    k.studs((186, 206), (390, 201), 13)
    k.studs((130, 124), (570, 124), 26)
    for x in (430, 448, 466, 484, 502, 520):
        k.line([at(x, 170 - (x - 430) * .1, 70), at(x, 170 - (x - 430) * .1, 200)], 1.6, INK, 170)
    k.prism([(412, 168), (412, 184), (470, 180), (470, 164)], 10, 50, ink=.8)
    k.rod((270, 150, -2), (380, 146, -2), 1.7, col=WOOD, ink=.7)
    k.rod((492, 176, 30), (552, 172, 30), 6.5, col=CANVAS)
    k.poly(k.on(-1, (6, 108), (14, 117), (44, 121), (584, 121), (596, 114), (592, 111), (560, 116), (44, 116), (18, 111), (8, 104)), k.paint, 1.25, .85, ink=.8)
    lamp(k, 58, 138, 30)
    lamp(k, 58, 138, 226)
    return k.out()


def m3_gear(k, seed=0):
    """Chassis of the M3 medium: like the M4's, but return rollers on top of the bogies."""
    wheels = [(88, 174), (238, 322), (385, 470)]
    path = belt([(38, 84, 35), (131, 104, 3), (430, 104, 3), (538, 78, 32), (470, 34, 31), (88, 34, 31)])
    far_side(k, path, 220, [(40, 60), (30, 100), (60, 120), (556, 120), (556, 60), (520, 46), (90, 44)])
    k.cast([(56, 28, 90, 86), (74, 10, 90, 88), (92, 6, 90, 88), (108, 16, 90, 88), (120, 38, 90, 86)], 131, p=5, ink=.9)
    k.prism([(60, 48), (60, 120), (556, 120), (556, 72), (520, 48)], 46, 60, k=.6, rim=.4)
    k.shade(46, (40, 124), (560, 124), (560, 98), (40, 98), k=.75, blur=6)
    k.studs((70, 64), (540, 64), 26, 46)
    sprocket(k, 38, 84, 33, 13)
    wheel(k, 538, 78, 27, 8, 22, tyre=.1, spokes=6, hub=.3)
    for (a, b), x in zip(wheels, (131, 280, 428)):
        vvss(k, x, a, b, 34, over=True, spokes=5)
    tread(k, path, 40, 6.5, 15.2)


def m3_medium(paint, seed, grant=False, long75=False):
    """M3 Lee with the cupola on its small turret, or Grant with the long flat British one. The 75 mm gun stands
    in the far side of the hull, L/31 (M2) or L/40 (M3)."""
    def unit():
        muzzle = -36 if long75 else 20
        k = Rig(min(muzzle, 0) - 8, 590, 338, seed, paint)
        m3_gear(k)
        # sponson with the 75 mm gun, far side
        k.prism([(148, 120), (148, 200), (176, 218), (300, 220), (300, 120)], 176, 262, k=.92)
        gun(k, 212, (muzzle, 172, 5.2, 130, 172, 6.6), (118, 172, 9, 150, 172, 10))
        if not long75:
            k.rod((muzzle - 2, 172, 212), (muzzle + 15, 172, 212), 8.6)
        k.cast([(142, 134, 176, 28), (156, 122, 180, 33), (174, 118, 184, 34), (192, 126, 184, 32), (202, 140, 182, 26)], 214, p=2.4)
        # hull: driver's front, high riveted walls, engine deck
        k.prism([(330, 120), (330, 184), (552, 156), (566, 120)], 0, 262)
        k.prism([(62, 122), (93, 149), (136, 173), (156, 217), (334, 220), (334, 120)], 0, 178)
        k.groove(0, (140, 170), (150, 124))
        k.groove(0, (240, 124), (240, 216))
        k.groove(0, (336, 180), (336, 122))
        for a, b, n in (((82, 126), (556, 126), 34), ((156, 212), (330, 214), 14), ((246, 130), (246, 210), 7), ((330, 130), (330, 210), 7), ((342, 176), (548, 151), 16)):
            k.studs(a, b, n)
        # driver's port, side door with its pistol port
        for box, port in (((172, 176, 200, 206), None), ((262, 136, 316, 204), (276, 176, 304, 198))):
            x0, h0, x1, h1 = box
            k.prism([(x0, h0), (x0, h1), (x1, h1), (x1, h0)], -2, 0, ink=.8)
            if port:
                a, b, d, e = port
                k.prism([(a, b), (a, e), (d, e), (d, b)], -4, -2, ink=.7)
                k.line(k.on(-4, (a + 5, b + 12), (d - 5, b + 12)), 2, INK)
                for h in (146, 170, 194):
                    k.rod((x0 - 7, h, -3), (x0 + 6, h, -3), 2.4, ink=.7)
            else:
                k.line(k.on(-2, (x0 + 5, h0 + 16), (x1 - 5, h0 + 16)), 2, INK)
        for x in (400, 420, 440, 460, 480, 500):
            k.line([at(x, 177 - (x - 336) * .126, 60), at(x, 177 - (x - 336) * .126, 210)], 1.6, INK, 170)
        k.prism([(436, 164), (436, 184), (520, 178), (520, 156)], 6, 58, ink=.9)
        z = 104
        k.shade(20, (240, 224), (410, 224), (420, 212), (240, 212), k=.5)
        if grant:
            k.cast([(219, 232, 388, 66), (226, 228, 410, 73), (242, 234, 432, 76), (260, 244, 436, 73), (274, 256, 430, 66), (281, 276, 412, 54), (283, 292, 396, 42)], z, p=2.6, taper=.2)
            gun(k, z, (110, 254, 3.0, 206, 254, 3.8), (190, 254, 7, 226, 254, 8))
            k.cast([(234, 222, 252, 26), (242, 212, 256, 31), (256, 212, 262, 32), (268, 220, 266, 28)], z, p=2.6)
            k.drum(318, z, 28, 282, 287)
            k.drum(318, z, 20, 287, 290)
            k.poly(k.on(34, (330, 238), (330, 258), (350, 258), (350, 238)), k.paint, 1.15, .82, ink=.8)
            k.rod((404, 262, 30), (426, 262, 30), 3)
        else:
            k.cast([(219, 240, 388, 64), (226, 248, 400, 70), (242, 266, 403, 71), (260, 287, 398, 66), (274, 303, 390, 58), (280, 314, 382, 50)], z, p=2.5, taper=.25)
            gun(k, z, (131, 254, 3.0, 222, 254, 3.8), (204, 254, 6.5, 250, 254, 8))
            k.cast([(236, 240, 270, 24), (244, 230, 274, 29), (256, 230, 280, 30), (268, 240, 284, 26)], z, p=2.6)
            k.drum(344, z + 10, 35, 279, 303, r1=32)
            k.drum(344, z + 10, 24, 303, 307)
            k.rod((276, 292, z), (310, 292, z), 1.9, col=(62, 64, 64), ink=.7)
            k.poly(k.on(80, (330, 286), (330, 298), (354, 298), (354, 286)), k.paint, 1.15, .85, ink=.7)
            k.poly(k.on(38, (336, 236), (336, 256), (356, 256), (356, 236)), k.paint, 1.15, .82, ink=.8)
            if paint == OD:
                star(k, 388, 150, 0, 16)
        k.poly(k.on(-1, (4, 112), (16, 122), (50, 125), (558, 125), (574, 118), (566, 116), (540, 120), (46, 119), (16, 114)), k.paint, 1.25, .85, ink=.8)
        lamp(k, 70, 131, 40)
        lamp(k, 70, 131, 160)
        return k.out()
    return unit


def m12():
    """M12: 155 mm gun at the rear of the lengthened M3 chassis, spade at the back."""
    k = Rig(-8, 704, 312, 530, OD)
    wheels = [(88, 174), (238, 322), (385, 470)]
    path = belt([(38, 84, 35), (131, 106, 3), (430, 106, 3), (558, 88, 30), (470, 34, 31), (88, 34, 31)])
    far_side(k, path, 220, [(40, 60), (30, 100), (60, 120), (580, 120), (580, 70), (520, 46), (90, 44)])
    k.cast([(56, 28, 90, 86), (74, 10, 90, 88), (92, 6, 90, 88), (108, 16, 90, 88), (120, 38, 90, 86)], 131, p=5, ink=.9)
    k.prism([(60, 48), (60, 120), (580, 120), (600, 72), (520, 48)], 46, 60, k=.6, rim=.4)
    k.shade(46, (40, 124), (590, 124), (590, 98), (40, 98), k=.75, blur=6)
    sprocket(k, 38, 84, 33, 13)
    wheel(k, 558, 88, 27, 8, 22, tyre=.1, spokes=6, hub=.3)
    for (a, b), x in zip(wheels, (131, 280, 428)):
        vvss(k, x, a, b, 34, over=True, spokes=0)
    tread(k, path, 42, 6.5, 15.2)
    # spade, folded up behind
    k.prism([(584, 96), (584, 116), (636, 110), (636, 92)], 60, 74)
    k.prism([(584, 96), (584, 116), (636, 110), (636, 92)], 186, 200)
    k.prism([(634, 104), (636, 172), (644, 172), (694, 116), (676, 88), (650, 86)], 34, 228)
    # hull: low nose, driver's cab, engine amidships, gun platform behind
    k.prism([(28, 118), (34, 130), (62, 142), (586, 142), (592, 118)], 0, 262)
    k.prism([(86, 142), (92, 152), (140, 176), (156, 142)], 160, 236)
    k.prism([(98, 142), (152, 200), (404, 204), (410, 142)], 0, 262)
    k.poly(k.on(-1, (150, 150), (164, 192), (206, 192), (206, 150)), k.paint, 1.14, .84, ink=.8)
    k.line(k.on(-1, (170, 178), (196, 178)), 2.2, INK)
    for h in (158, 184):
        k.rod((204, h, -3), (216, h, -3), 2.6, ink=.7)
    k.groove(0, (224, 146), (224, 200))
    k.groove(0, (320, 146), (320, 201))
    k.studs((232, 196), (400, 199), 14)
    k.studs((40, 124), (580, 124), 30)
    star(k, 272, 172, 0, 18)
    for x in (240, 262, 284, 340, 362, 384):
        k.line([at(x, 202, 60), at(x, 202, 200)], 1.6, INK, 170)
    z = 131
    k.prism([(410, 142), (404, 200), (546, 200), (586, 142)], 250, 262, k=.8)
    k.prism([(424, 142), (430, 214), (520, 214), (540, 142)], 96, 166, k=.9)
    b = laid(k, *at(478, 236, z))
    gun(b, z, (440, 214, 12, 560, 214, 12), (262, 219, 9.5, 460, 219, 10), (3, 246, 11.5, 130, 246, 13.6), (126, 246, 15, 220, 246, 16.4), (216, 246, 18.5, 330, 246, 19.5),
        (326, 246, 20.5, 548, 246, 21))
    k.prism([(160, 200), (163, 232), (174, 232), (177, 202)], 114, 148, ink=.9)
    b.prism([(546, 218), (546, 274), (600, 274), (604, 218)], 98, 164)
    k.drum(608 if b is k else 596, z, 4, 236, 262, ink=.7)
    k.prism([(404, 142), (412, 226), (538, 226), (550, 186), (586, 142)], 0, 10)
    k.groove(0, (416, 220), (536, 220))
    k.studs((420, 150), (570, 150), 12)
    lamp(k, 60, 142, 34)
    lamp(k, 60, 142, 214)
    k.poly(k.on(-1, (4, 112), (16, 122), (50, 125), (590, 125), (598, 112), (570, 120), (46, 119), (16, 114)), k.paint, 1.25, .85, ink=.8)
    return k.out()


# ---------------------------------------------------------------- Italian vehicles

def italian(k, seed, size=70):
    """Sand with green and brown patches in soft outlines."""
    a = patches(k, seed, .40, size, (176, 146, 94), (92, 100, 62))
    b = patches(k, seed + 50, .22, size, (0, 0, 0), (255, 255, 255)).convert("L").point(lambda v: 255 if v > 120 else 0)
    a.paste((124, 84, 54), mask=b.filter(ImageFilter.GaussianBlur(2)))
    return a


def leaf_bogie(k, x, h=20, r=16.5, wide=112):
    """Bogie of the M13 family: four wheels in two pairs under one leaf spring."""
    s = wide / 112
    pairs = [(x - 28 * s, 13.5 * s), (x + 28 * s, 13.5 * s)]
    for c, o in pairs:
        for q in (c - o * 1.2, c + o * 1.2):
            wheel(k, q, h, r, 8, 20, tyre=.24, hub=.3, bolts=5)
    z = 4
    for i in range(5):                              # leaves, the longest below
        w = (44 - i * 7) * s
        k.poly(k.on(z, (x - w, h + 30 + i * 3), (x - w * .5, h + 34 + i * 3.4), (x + w * .5, h + 34 + i * 3.4), (x + w, h + 30 + i * 3), (x + w * .5, h + 31 + i * 3.4), (x - w * .5, h + 31 + i * 3.4)),
               mix(STEEL, (80, 70, 50), .5), 1.2, .8, ink=.5)
    k.poly(k.on(z - 1, (x - 34 * s, h + 14), (x - 26 * s, h + 25), (x - 9 * s, h + 31), (x + 9 * s, h + 31), (x + 26 * s, h + 25), (x + 34 * s, h + 14), (x + 22 * s, h + 15), (x, h + 20), (x - 22 * s, h + 15)),
           k.paint, 1.15, .78, ink=.8)
    k.poly(k.on(z - 1, (x - 7, h + 28), (x - 7, h + 50), (x + 7, h + 50), (x + 7, h + 28)), k.paint, 1.2, .8, ink=.8)
    k.ring(x, h + 25, z - 2, 4.4, top=1.3, bot=.8, ink=.6)
    for c, o in pairs:
        a, b = c - o * 1.2, c + o * 1.2
        k.poly(k.on(z - 1, (a - 5, h - 3), (a - 4, h + 4), (c - 4, h + 17), (c + 4, h + 17), (b + 4, h + 4), (b + 5, h - 3)), k.paint, 1.2, .8, ink=.8)
        for q, g in ((a, h), (b, h), (c, h + 13)):
            k.ring(q, g, z - 2, 2.8, top=1.35, bot=.8, ink=.5)


def m13_gear(k, long=492, z_far=218):
    """M13/40 chassis: large front sprocket, eight small wheels in two bogies, three return rollers."""
    s = long / 492
    X = lambda v: v * s
    path = belt([(X(41), 66, 40), (X(118), 101, 3), (X(385), 98, 3), (X(458), 60, 31), (X(396), 21, 18), (X(103), 21, 18)])
    far_side(k, path, z_far, [(40, 52), (24, 86), (44, 104), (X(462), 104), (X(474), 70), (X(410), 38), (100, 36)])
    k.cast([(48, 22, 90, 82), (62, 6, 92, 84), (80, 2, 92, 84), (96, 12, 92, 84), (106, 32, 92, 82)], 109, p=5, ink=.9)
    k.prism([(70, 42), (60, 106), (X(456), 106), (X(456), 58), (X(420), 42)], 38, 60, k=.72, rim=.4)
    k.shade(38, (30, 112), (X(470), 112), (X(470), 88), (30, 88), k=.7, blur=5)
    sprocket(k, X(41), 66, 39, 19)
    wheel(k, X(458), 60, 28, 8, 22, tyre=.06, spokes=5, hub=.3)
    k.rod((X(410), 60, 10), (X(436), 60, 10), 6)
    k.ring(X(408), 60, 8, 9)
    for x in (122, 262, 378):
        roller(k, X(x), 87, 10.5, 6)
    leaf_bogie(k, X(170), wide=X(126))
    leaf_bogie(k, X(327), wide=X(126))
    tread(k, path, 26, 5.5, 10.5)


def m13_deck(k, front=130, long=492, z1=218):
    """Low nose, track guards and the engine deck with its silencer and spare wheel."""
    s = long / 492
    k.prism([(26, 100), (34, 112), (front + 10, 124), (front + 10, 100)], 26, z1 - 26)
    k.prism([(300, 100), (300, 140), (432 * s, 136), (466 * s, 118), (470 * s, 100)], 18, z1 - 18)
    k.prism([(318, 138), (322, 155), (408 * s, 153), (414 * s, 134)], 42, z1 - 42)
    for x in range(332, int(400 * s), 14):
        k.line([at(x, 154, 56), at(x, 154, z1 - 56)], 1.5, INK, 170)
    k.poly(k.on(-1, (2, 99), (14, 107), (40, 110), (452 * s, 104), (482 * s, 97), (490 * s, 92), (478 * s, 91), (450 * s, 99), (40, 105), (14, 101)), k.paint, 1.3, .9, ink=.8)
    k.plate([(14, 107, 0), (40, 110, 0), (40, 110, 26), (14, 107, 26)], ink=.6)
    k.plate([(40, 110, 0), (452 * s, 104, 0), (452 * s, 104, 22), (40, 110, 22)], ink=.6)
    k.rod((352, 121, 6), (424 * s, 119, 6), 8.5, col=(120, 82, 58))
    k.rod((336, 121, 6), (352, 121, 6), 4, col=(104, 70, 52), ink=.8)
    k.disc(*at(438 * s, 132, 14), 17, RUBBER, top=1.3, bot=.8)
    k.disc(*at(438 * s, 132, 14), 11, k.paint, top=1.1, bot=.8, ink=.6)
    k.disc(*at(438 * s, 132, 14), 4, k.paint, top=1.3, bot=.8, ink=.5)


def m13():
    """M13/40: riveted hull with the side door, twin machine guns in front, 47 mm gun in the turret."""
    k = Rig(-8, 498, 256, 430, SAND)
    k.paint = italian(k, 430)
    m13_gear(k)
    m13_deck(k, 146)
    z1 = 200
    # twin machine guns, then the superstructure
    for dh in (0, 7):
        k.rod((118, 131 + dh, 150), (158, 131 + dh, 150), 1.8, col=(62, 64, 64), ink=.7)
    k.cast([(118, 146, 176, 20), (126, 138, 178, 24), (136, 136, 180, 25), (146, 142, 180, 22), (152, 152, 180, 16)], 150, p=2.3)
    k.prism([(148, 108), (164, 168), (302, 168), (312, 106)], 18, z1)
    k.studs((168, 163), (298, 163), 14, 18)
    k.studs((156, 113), (306, 111), 15, 18)
    k.studs((302, 120), (299, 158), 5, 18)
    k.prism([(212, 116), (212, 160), (278, 160), (278, 116)], 15, 18, ink=.9)      # side door
    k.studs((216, 156), (274, 156), 7, 15)
    k.studs((216, 120), (274, 120), 7, 15)
    k.poly(k.on(14, (240, 134), (240, 145), (256, 145), (256, 134)), DARK, 1, 1, ink=.6)
    for h in (126, 148):
        k.rod((206, h, 13), (220, h, 13), 2.6, ink=.7)
    k.line(k.on(12, (222, 108), (222, 80), (262, 80), (262, 108)), 2.4, INK)
    k.line(k.on(12, (222, 108), (222, 80), (262, 80), (262, 108)), 1.2, (150, 128, 88))
    k.ring(180, 156, 14, 7, (120, 110, 84))
    k.ring(180, 156, 13, 4.5, (196, 190, 164), ink=.5)
    # turret
    z = 108
    k.shade(30, (188, 172), (318, 172), (322, 160), (188, 160), k=.5)
    k.loft([(192, 84), (204, 54), (300, 54), (318, 80), (318, 136), (300, 162), (204, 162), (192, 132)], 168,
           [(204, 88), (212, 66), (290, 66), (304, 88), (304, 128), (290, 150), (212, 150), (204, 128)], 219)
    k.studs((207, 172), (298, 172), 10, 54)
    k.studs((214, 214), (288, 214), 8, 65)
    k.studs((236, 174), (238, 214), 5, 60)
    gun(k, z, (66, 196, 2.9, 160, 195, 3.7), (148, 195, 6.2, 196, 194, 7.4))
    k.cast([(180, 176, 208, 19), (188, 168, 210, 23), (197, 168, 210, 23), (206, 176, 210, 18)], z, p=2.4)
    k.prism([(226, 219), (228, 223), (282, 223), (284, 219)], 78, 138, ink=.8)
    k.drum(258, 92, 5, 223, 236, r1=3.5, ink=.8)
    k.line(k.on(56, (262, 196), (276, 196)), 2.6, INK)
    return k.out(high=60)


def p26():
    """P26/40, measured on the factory side view: larger M13 running gear, sloped plates, wide low turret."""
    k = Rig(-20, 588, 280, 433, SAND)
    k.paint = italian(k, 433, 84)
    path = belt([(47, 80, 42), (140, 108, 3), (470, 104, 3), (530, 66, 38), (458, 24, 21), (120, 24, 21)])
    far_side(k, path, 270, [(46, 60), (30, 100), (50, 118), (550, 118), (556, 80), (480, 44), (110, 42)])
    k.cast([(56, 28, 100, 96), (74, 10, 100, 100), (94, 6, 100, 100), (112, 18, 100, 98), (120, 40, 100, 92)], 135, p=5, ink=.9)
    k.prism([(74, 48), (64, 112), (536, 112), (536, 66), (494, 48)], 44, 66, k=.72, rim=.4)
    k.shade(44, (36, 114), (550, 114), (550, 92), (36, 92), k=.7, blur=5)
    sprocket(k, 47, 80, 41, 19)
    wheel(k, 530, 66, 34, 8, 24, tyre=.06, hub=.26)
    for x in (188, 384):
        leaf_bogie(k, x, 24, 22, 168)
    tread(k, path, 32, 6, 12)
    z1 = 270
    k.prism([(40, 116), (56, 134), (150, 140), (150, 112)], 30, z1 - 30)
    k.flank([(120, 112), (176, 170), (330, 170), (340, 112)], 12, .30, z1 - 24)
    k.prism([(338, 112), (342, 158), (500, 142), (540, 112)], 20, z1 - 20)
    for x in range(380, 500, 16):
        k.line([at(x, 154 - (x - 342) * .1, 60), at(x, 154 - (x - 342) * .1, 210)], 1.6, INK, 170)
    # long guard plates over the tracks
    k.poly(k.on(-2, (20, 128), (52, 138), (520, 130), (560, 118), (548, 90), (520, 84), (70, 98), (38, 110)), k.paint, 1.2, .82)
    k.plate([(52, 138, -2), (520, 130, -2), (520, 130, 20), (52, 138, 20)], ink=.7)
    for x in (150, 260, 370, 460):
        k.groove(-2, (x, 134 - x * .015), (x + 2, 98 - x * .02))
    k.studs((62, 132), (520, 125), 24, -2)
    k.rod((404, 148, 8), (486, 146, 8), 11, col=(120, 82, 58))
    k.prism([(344, 134), (344, 162), (390, 162), (390, 134)], 6, 34, ink=.8)
    # turret
    z = 135
    k.shade(40, (150, 174), (350, 174), (356, 160), (150, 160), k=.5)
    k.loft([(150, 96), (172, 52), (306, 48), (372, 74), (372, 196), (306, 222), (172, 218), (150, 174)], 170,
           [(170, 104), (186, 84), (296, 78), (322, 92), (322, 178), (296, 192), (186, 186), (170, 166)], 226)
    k.studs((180, 174), (300, 174), 12, 51)
    k.studs((192, 220), (292, 220), 9, 81)
    k.studs((308, 175), (298, 220), 5, 60)
    gun(k, z, (-16, 189, 6.4, 122, 189, 7.4), (110, 189, 9.5, 142, 189, 11))
    k.cast([(171, 146, 182, 30), (180, 132, 186, 36), (191, 129, 188, 37), (203, 136, 190, 34), (212, 150, 190, 27)], z, p=2.6)
    k.drum(268, 126, 29, 226, 243)
    k.drum(268, 126, 20, 243, 246)
    k.prism([(196, 226), (198, 230), (232, 230), (234, 226)], 110, 164, ink=.8)
    return k.out(high=70)


def l6_gear(k, z_far=192):
    """L6/40: raised front sprocket, four wheels in two pairs on long swing arms, large rear idler."""
    path = belt([(27, 62, 25), (70, 86, 2.5), (290, 82, 2.5), (349, 38, 27), (330, 13, 10), (90, 13, 10)])
    far_side(k, path, z_far, [(24, 54), (16, 80), (34, 92), (346, 92), (356, 58), (320, 30), (80, 30)])
    k.cast([(44, 14, 70, 66), (56, 4, 72, 70), (72, 0, 72, 70), (86, 8, 72, 68), (94, 24, 72, 66)], 96, p=5, ink=.9)
    k.prism([(56, 32), (44, 92), (342, 92), (342, 50), (318, 32)], 30, 50, k=.72, rim=.4)
    k.shade(30, (20, 94), (350, 94), (350, 74), (20, 74), k=.7, blur=4)
    sprocket(k, 27, 62, 25, 17)
    for x in (82, 180, 268):
        roller(k, x, 77, 8, 6)
    for c, s in ((116, -1), (228, 1)):
        for w in (c - 25, c + 25):
            wheel(k, w, 21, 20, 8, 18, tyre=.2, hub=.24)
        arm = [(c + s * 56, 38), (c + s * 58, 50), (c + s * 44, 62), (c + s * 22, 66), (c + s * 4, 58), (c - s * 6, 40), (c + s * 6, 32), (c + s * 12, 46), (c + s * 24, 52), (c + s * 38, 48), (c + s * 46, 38)]
        k.poly(k.on(5, *arm), k.paint, 1.2, .8, ink=.9)
        k.ring(c + s * 52, 43, 4, 8.5, top=1.25, bot=.8)
        k.ring(c + s * 52, 43, 3, 3.5, ink=.5)
        k.poly(k.on(4, (c - 30, 18), (c - 28, 24), (c - 5, 34), (c + 5, 34), (c + 28, 24), (c + 30, 18)), k.paint, 1.2, .8, ink=.8)
        for q, g in ((c - 25, 21), (c + 25, 21), (c, 29)):
            k.ring(q, g, 3, 3, top=1.35, bot=.8, ink=.5)
    wheel(k, 349, 38, 25, 8, 20, tyre=.12, hub=.24)
    k.poly(k.on(4, (296, 44), (300, 52), (346, 43), (346, 34)), k.paint, 1.2, .8, ink=.8)
    k.ring(300, 48, 3, 8, top=1.25, bot=.8)
    tread(k, path, 24, 5, 9.5)


def l6_hull(k, z1=192):
    k.prism([(14, 88), (24, 99), (108, 108), (112, 88)], 22, z1 - 22)
    k.prism([(226, 88), (226, 124), (300, 122), (338, 104), (344, 84)], 22, z1 - 22)
    for x in (244, 256, 268, 280, 292):
        k.line([at(x, 123, 50), at(x, 123, 142)], 1.4, INK, 170)
    k.poly(k.on(-1, (0, 92), (4, 98), (30, 98), (330, 84), (348, 80), (346, 76), (326, 79), (30, 93)), k.paint, 1.3, .9, ink=.8)
    k.plate([(4, 98, -1), (30, 98, -1), (330, 84, -1), (330, 84, 22), (4, 98, 22)], ink=.6)
    k.disc(*at(309, 104, 16), 17, RUBBER, top=1.3, bot=.8)
    k.disc(*at(309, 104, 16), 11, k.paint, top=1.15, bot=.8, ink=.6)
    k.disc(*at(309, 104, 16), 3.6, k.paint, top=1.3, bot=.8, ink=.5)
    k.rod((234, 118, 12), (282, 117, 12), 6, col=(120, 82, 58))
    k.drum(76, 40, 4, 100, 114, ink=.8)


def l6():
    """L6/40: tall riveted superstructure, eight-sided turret with the 20 mm Breda."""
    k = Rig(-14, 384, 206, 349, SAND)
    k.paint = italian(k, 349, 52)
    l6_gear(k)
    l6_hull(k)
    k.prism([(102, 92), (112, 132), (226, 132), (228, 88)], 16, 172)
    k.studs((116, 128), (222, 128), 12, 16)
    k.studs((108, 96), (224, 92), 12, 16)
    k.studs((132, 98), (133, 126), 4, 16)
    k.ring(118, 120, 13, 6.5, (120, 110, 84))
    k.ring(118, 120, 12, 4, (196, 190, 164), ink=.5)
    k.shade(24, (112, 136), (232, 136), (234, 126), (112, 126), k=.5)
    k.loft([(118, 74), (134, 44), (210, 44), (228, 68), (228, 112), (210, 136), (134, 136), (118, 106)], 132,
           [(130, 78), (142, 58), (206, 58), (218, 76), (218, 106), (206, 122), (142, 122), (130, 104)], 176)
    k.studs((138, 136), (208, 136), 8, 44)
    k.studs((146, 172), (204, 172), 7, 57)
    k.studs((172, 138), (174, 170), 4, 52)
    k.line(k.on(50, (184, 158), (196, 158)), 2.4, INK)
    gun(k, 92, (-8, 158, 1.9, 62, 157, 2.2), (56, 157, 4.8, 112, 156, 5.2))
    k.cast([(142, 116, 142, 16), (150, 106, 144, 20), (159, 104, 144, 21), (168, 110, 144, 17)], 92, p=2.3)
    k.prism([(160, 176), (162, 180), (204, 180), (206, 176)], 70, 114, ink=.8)
    k.drum(188, 84, 4, 180, 190, r1=3, ink=.8)
    return k.out(high=48)


def l6_47():
    """Semovente L6 47/32: open-topped box on the L6 chassis, short 47 mm gun in its front plate."""
    k = Rig(-8, 384, 178, 498, SAND)
    k.paint = italian(k, 498, 52)
    l6_gear(k)
    l6_hull(k)
    k.prism([(98, 92), (118, 146), (232, 146), (232, 88)], 160, 176, k=.8)
    k.plate([(118, 142, 20), (228, 142, 20), (228, 142, 160), (118, 142, 160)], DARK, ink=.4)
    k.plate([(98, 92, 14), (118, 146, 14), (118, 146, 176), (98, 92, 176)])
    gun(k, 112, (36, 122, 2.9, 96, 121, 3.7), (88, 121, 5.6, 116, 120.5, 6.4))
    k.cast([(108, 104, 130, 17), (115, 98, 130, 20), (124, 98, 132, 20), (132, 106, 134, 16)], 112, p=3)
    k.poly(k.on(14, (98, 90), (118, 146), (232, 146), (232, 87)), k.paint, 1.06, .8)
    k.plate([(118, 146, 14), (232, 146, 14), (232, 146, 18), (118, 146, 18)], ink=.6)
    k.studs((121, 141), (228, 141), 13, 14)
    k.studs((106, 96), (228, 92), 13, 14)
    k.studs((176, 97), (176, 137), 5, 14)
    k.line(k.on(13, (134, 126), (150, 126)), 2.4, INK)
    return k.out(high=48)


def semovente(seed, kind, x0):
    """Low casemate on the M13 / M15 chassis: 75/18 with its pepper-pot brake, long 75/34, or 105/25 on the
    longer and wider M43 with guard plates."""
    def unit():
        m43 = kind == "105"
        long = 510 if m43 else 492
        z1 = 240 if m43 else 218
        k = Rig(x0, long + 8, 210, seed, SAND)
        k.paint = italian(k, seed)
        m13_gear(k, long, z1)
        m13_deck(k, 140, long, z1)
        f = 124 if m43 else 134
        b = 306 if m43 else 292
        z = z1 / 2 + 8
        lo, hi, w0 = 104, 166, 10 if m43 else 20
        k.flank([(f, lo), (f + 3, hi - 14), (b, hi - 16), (b + 4, lo)], w0, .10, z1 - 2 * w0, k=1.0)
        k.flank([(f + 3, hi - 14), (f + 10, hi + 6), (b - 26, hi + 2), (b, hi - 16)], w0 + 6, 1.0, z1 - 2 * w0 - 12)
        k.studs((f + 8, hi - 18), (b - 4, hi - 20), 16, w0 + 5)
        k.studs((f + 8, lo + 6), (b, lo + 6), 16, w0)
        k.studs((f + 7, lo + 14), (f + 9, hi - 24), 4, w0 + 2)
        k.studs((b - 6, lo + 14), (b - 8, hi - 26), 4, w0 + 2)
        k.cast([(136, f + 18, f + 46, 5), (142, f + 14, f + 50, 7), (149, f + 18, f + 46, 5)], w0 + 1, p=2.2, ink=.7)
        k.poly(k.on(w0 + 3, (f + 92, 124), (f + 92, 138), (f + 118, 138), (f + 118, 124)), k.paint, 1.2, .85, ink=.8)
        if kind == "75/18":
            gun(k, z, (62, 141, 7.2, 124, 142, 8.6), (100, 142, 9.4, f, 142, 10.4))
            k.rod((52, 141, z), (80, 141, z), 9.2, 9.2)
            for x in (57, 63, 69, 75):
                for h in (137, 142, 147):
                    k.ring(x, h, z - 9, 1.2, DARK, ink=0, rim=0)
        elif kind == "75/34":
            gun(k, z, (-46, 142, 5.4, 70, 142, 6.6), (70, 142, 8.0, f, 142, 9.4))
        else:
            gun(k, z, (-2, 144, 9.4, f - 20, 144, 11), (f - 34, 144, 13, f, 144, 14))
        k.cast([(124, f - 8, f + 12, 24), (134, f - 16, f + 12, 29), (144, f - 18, f + 12, 30), (154, f - 12, f + 12, 26), (160, f - 4, f + 12, 20)], z, p=2.4)
        k.prism([(f + 66, hi + 4), (f + 68, hi + 9), (f + 124, hi + 7), (f + 126, hi + 2)], z1 * .4, z1 * .72, ink=.8)
        k.drum(f + 96, z1 * .42, 5, hi + 6, hi + 18, r1=3.6, ink=.8)
        if m43:                                     # guard plates along the tracks
            k.poly(k.on(-3, (18, 106), (52, 112), (470, 108), (500, 98), (484, 74), (460, 70), (66, 72), (36, 84)), k.paint, 1.2, .82)
            k.studs((60, 107), (464, 103), 22, -3)
            for x in (150, 256, 362):
                k.groove(-3, (x, 110), (x, 72))
        return k.out(high=60)
    return unit


def m41m():
    """Semovente 90/53: lengthened M14 chassis, long 90 mm gun behind a tall open shield at the rear."""
    k = Rig(-8, 532, 254, 499, SAND)
    k.paint = italian(k, 499, 84)
    s = 520 / 492
    m13_gear(k, 520)
    k.prism([(26, 100), (34, 112), (110, 122), (110, 100)], 26, 192)
    k.prism([(100, 104), (140, 143), (256, 143), (262, 104)], 14, 204)
    k.prism([(256, 104), (256, 134), (400, 134), (410, 104)], 18, 200)
    k.studs((146, 138), (250, 138), 10, 14)
    k.studs((112, 109), (252, 109), 13, 14)
    k.groove(14, (168, 142), (168, 106))
    k.line(k.on(12, (116, 122), (134, 122)), 2.4, INK)
    for x in range(276, 350, 14):
        k.line([at(x, 135, 50), at(x, 135, 170)], 1.5, INK, 170)
    k.rod((278, 117, 6), (352, 116, 6), 8, col=(120, 82, 58))
    k.poly(k.on(-1, (2, 99), (14, 107), (40, 110), (470, 104), (504, 96), (516, 88), (500, 88), (468, 99), (40, 105), (14, 101)), k.paint, 1.3, .9, ink=.8)
    k.plate([(40, 110, 0), (470, 104, 0), (470, 104, 20), (40, 110, 20)], ink=.6)
    z = 109
    k.prism([(356, 104), (372, 168), (430, 168), (446, 104)], 74, 144)
    k.prism([(358, 108), (420, 214), (482, 214), (482, 112)], 176, 184, k=.75)
    k.plate([(372, 126, 32), (420, 210, 48), (420, 210, 170), (372, 126, 186)], ink=.8)
    gun(k, z, (20, 194, 6.0, 226, 190, 7.8), (226, 190, 10.2, 360, 187, 12))
    k.rod((342, 187, z), (402, 185.5, z), 16, 17)
    k.rod((346, 203, z), (412, 201, z), 7)
    k.poly([at(*q) for q in ((362, 122, 30), (410, 214, 44), (444, 214, 40), (420, 120, 26))], k.paint, 1.25, .92)
    k.poly([at(*q) for q in ((420, 120, 26), (444, 214, 40), (484, 214, 40), (484, 116, 26))], k.paint, 1.05, .8)
    k.bolts(at(366, 126, 29), at(410, 208, 43), 10, 1.3)
    k.bolts(at(424, 126, 26), at(446, 208, 39), 9, 1.3)
    k.bolts(at(480, 122, 26), at(480, 208, 39), 9, 1.3)
    k.bolts(at(414, 211, 43), at(480, 211, 40), 7, 1.3)
    return k.out(high=60)


# ---------------------------------------------------------------- British cruisers, Tetrarch, Bishop

def christie(k, path, z_far, wheels, h, r, idler, drive, belly, wide=24):
    """Large road wheels without return rollers, idler in front, sprocket at the rear."""
    far_side(k, path, z_far, belly)
    x0, x1 = idler[0], drive[0]
    k.prism([(x0 + 20, 40), (x0 + 6, 96), (x1 + 8, 96), (x1 - 4, 40)], 34, 60, k=.62, rim=.4)
    k.shade(34, (x0, 104), (x1 + 20, 104), (x1 + 20, 74), (x0, 74), k=.7, blur=6)
    wheel(k, *idler, 8, 16, tyre=.1, spokes=8, hub=.26)
    sprocket(k, *drive, 18)
    for x in wheels:
        wheel(k, x, h, r, 5, wide - 6, tyre=.2, hub=.3, bolts=8, dish=.7)
        c = at(x, h, 5)
        for i in range(8):
            a = i * pi / 4 + .2
            k.disc(c[0] + r * .56 * cos(a), c[1] + r * .56 * sin(a), r * .035, INK, rim=0, ink=0)
    tread(k, path, wide, 6, 10.5)


def crusader(seed, six):
    """Crusader: five wheels, skirts, flat many-sided turret. Mk I / II with the 2-pounder and the small machine
    gun turret beside the driver, Mk III with the 6-pounder in a flat front."""
    def unit():
        k = Rig(-8, 606, 262, seed, SAND)
        path = belt([(41, 72, 31), (131, 92, 3), (476, 92, 3), (551, 57, 33), (476, 46, 46), (131, 46, 46)])
        christie(k, path, 238, (131, 217, 304, 391, 476), 46, 42, (41, 72, 27), (551, 57, 31), [(50, 50), (20, 80), (60, 112), (570, 112), (580, 70), (540, 40), (90, 40)])
        z1 = 264
        # nose, driver's hood, fighting compartment, engine deck
        k.prism([(20, 88), (62, 116), (164, 130), (164, 88)], 26, z1 - 26)
        k.prism([(114, 122), (124, 150), (164, 151), (166, 122)], 112, 178)
        k.line(k.on(111, (130, 139), (150, 139)), 2.6, INK)
        if not six:
            k.drum(132, 66, 25, 122, 146, r1=22)
            k.rod((82, 137, 66), (110, 137, 66), 2.2, col=(62, 64, 64), ink=.8)
            k.rod((106, 137, 66), (114, 137, 66), 4.5, ink=.8)
        k.prism([(280, 108), (280, 144), (300, 144), (300, 108)], 30, z1 - 30, k=.7)
        k.prism([(164, 108), (178, 150), (286, 150), (286, 108)], 24, z1 - 24)
        k.prism([(296, 108), (296, 148), (456, 148), (512, 134), (586, 132), (592, 108)], 24, z1 - 24)
        for x in range(330, 450, 17):
            k.line([at(x, 149, 70), at(x, 149, 194)], 1.6, INK, 170)
        # stowage boxes on the guards
        k.prism([(182, 108), (182, 128), (284, 128), (284, 108)], 2, 22, ink=.8)
        k.prism([(300, 108), (300, 134), (452, 134), (452, 108)], 2, 22, ink=.8)
        for x in (196, 232, 270, 318, 376, 434):
            k.prism([(x, 116), (x, 131), (x + 4, 131), (x + 4, 116)], 0, 2, ink=.6)
        k.rod((470, 122, 10), (560, 120, 10), 8, col=(120, 82, 58))
        # skirt in five pressed panels
        k.plate([(60, 118, -2), (300, 109, -2), (300, 109, 20), (60, 118, 20)], ink=.6)
        k.plate([(300, 109, -2), (580, 108, -2), (580, 108, 20), (300, 109, 20)], ink=.6)
        k.poly(k.on(-2, (2, 78), (12, 106), (62, 117), (150, 109), (560, 108), (584, 108), (597, 86), (588, 67), (62, 67)), k.paint, 1.14, .8)
        for a, b in ((74, 154), (170, 292), (308, 446), (462, 556)):
            for h in (78, 90, 101):
                k.line(k.on(-3, (a, h), (b, h)), 2.2, INK, 150)
                k.line(k.on(-3, (a, h - 1.7), (b, h - 1.7)), 1.0, (255, 255, 235), 90)
        for x in (62, 162, 300, 454, 566):
            k.groove(-3, (x, 108), (x, 68))
            k.studs((x + 4, 105), (x + 4, 72), 4, -3)
        # turret: undercut lower walls, then the walls that lean inwards
        z = z1 / 2
        k.shade(40, (178, 156), (392, 156), (398, 142), (178, 142), k=.55)
        mid = [(178, 68), (268, 25), (344, 25), (388, 66), (388, 198), (344, 239), (268, 239), (178, 196)]
        k.loft([(178, 76), (262, 66), (344, 66), (369, 84), (369, 180), (344, 198), (262, 198), (178, 188)], 152, mid, 171, lid=False)
        k.prism([(372, 166), (366, 202), (394, 210), (415, 180), (396, 164)], 82, 182)
        k.loft(mid, 171, [(182, 94), (268, 84), (350, 84), (366, 100), (366, 164), (350, 180), (268, 180), (182, 170)], 208, lid=False)
        k.plate([(182, 208, 94), (268, 208, 84), (268, 222, 104), (182, 208, 104)], ink=.7)
        k.prism([(182, 207), (268, 222), (356, 222), (366, 207)], 100, 164)
        k.studs((276, 175), (342, 175), 6, 28)
        k.studs((280, 204), (342, 204), 6, 80)
        k.studs((190, 174), (262, 174), 6, 44)
        k.studs((196, 205), (262, 206), 6, 86)
        k.prism([(290, 222), (292, 227), (346, 227), (348, 222)], 108, 156, ink=.8)
        k.drum(276, 116, 4, 222, 236, r1=3, ink=.8)
        if six:
            k.prism([(170, 158), (170, 202), (180, 204), (180, 158)], 92, 172)
            gun(k, z, (30, 178, 4.8, 172, 178, 6.2), (138, 178, 7.2, 172, 178, 7.6))
            k.rod((22, 178, z), (40, 178, z), 6.8, 6.2)
            k.rod((148, 188, z), (172, 188, z), 2.6, ink=.7)
        else:
            gun(k, z, (36, 182, 2.7, 136, 182, 3.6), (130, 182, 6, 158, 182, 7.4))
            k.cast([(160, 158, 188, 32), (170, 148, 190, 38), (182, 145, 190, 40), (195, 150, 190, 37), (203, 162, 190, 30)], z, p=3)
            k.rod((138, 173, z - 22), (152, 173, z - 22), 1.8, col=(62, 64, 64), ink=.7)
        return k.out(strength=.28)
    return unit


def cromwell(seed, howitzer):
    """Cromwell with the 75 mm gun and its brake, or Centaur with the short 95 mm howitzer and counterweight."""
    def unit():
        k = Rig(-10, 646, 268, seed, GREEN)
        path = belt([(41, 74, 30), (128, 88, 3), (515, 88, 3), (593, 60, 33), (515, 44, 44), (128, 44, 44)])
        christie(k, path, 254, (128, 222, 322, 420, 515), 44, 40, (41, 74, 26), (593, 60, 31), [(50, 50), (24, 80), (60, 110), (610, 110), (620, 70), (580, 40), (90, 40)], 36)
        z1 = 290
        k.prism([(16, 88), (30, 108), (105, 118), (105, 88)], 40, z1 - 40)
        k.prism([(105, 100), (105, 147), (392, 147), (392, 100)], 36, z1 - 36)
        k.prism([(392, 100), (392, 142), (626, 140), (636, 128), (634, 96)], 36, z1 - 36)
        k.cast([(112, 92, 112, 15), (121, 86, 114, 19), (131, 88, 114, 18), (138, 94, 114, 13)], 104, p=2.3, ink=.9)
        k.rod((62, 124, 104), (90, 125, 104), 2.2, col=(62, 64, 64), ink=.8)
        k.prism([(110, 147), (112, 156), (142, 157), (146, 147)], 176, 226, ink=.8)
        k.poly(k.on(34, (116, 128), (116, 140), (156, 140), (156, 128)), k.paint, 1.18, .88, ink=.8)
        for x in range(476, 600, 18):
            k.line([at(x, 141, 76), at(x, 141, 214)], 1.8, INK, 170)
        k.prism([(410, 142), (412, 151), (462, 151), (464, 142)], 90, 200, ink=.8)
        # stowage bins and tools over the guards
        k.prism([(230, 116), (230, 141), (362, 141), (362, 116)], 4, 34, ink=.9)
        for x in (246, 294, 342):
            k.prism([(x, 126), (x, 137), (x + 5, 137), (x + 5, 126)], 2, 4, ink=.6)
        k.groove(4, (296, 140), (296, 117))
        k.rod((372, 126, 12), (536, 125, 12), 3.2, col=WOOD, ink=.8)
        k.rod((376, 134, 20), (560, 133, 20), 2.6, col=STEEL, ink=.7)
        k.prism([(548, 116), (548, 136), (606, 134), (606, 114)], 6, 32, ink=.8)
        # track guards
        k.plate([(12, 105, -1), (108, 120, -1), (108, 120, 36), (12, 105, 36)], ink=.7)
        k.plate([(108, 120, -1), (560, 118, -1), (560, 118, 36), (108, 120, 36)], ink=.7)
        k.plate([(560, 118, -1), (634, 84, -1), (634, 84, 36), (560, 118, 36)], ink=.7)
        k.poly(k.on(-2, (0, 76), (12, 105), (108, 120), (560, 118), (612, 112), (640, 78), (600, 86), (520, 94), (128, 95), (74, 86), (52, 78)), k.paint, 1.14, .82)
        k.line(k.on(-3, (62, 96), (118, 110)), 1.8, INK, 170)
        for x in (226, 326, 426):
            k.groove(-3, (x, 118), (x, 96))
            k.studs((x + 5, 114), (x + 5, 99), 3, -3)
        # turret: upright bolted plates
        z = z1 / 2
        k.shade(40, (172, 156), (392, 156), (398, 140), (172, 140), k=.55)
        plan = [(176, 66), (300, 58), (388, 84), (388, 206), (300, 232), (176, 224)]
        k.prism([(388, 174), (388, 213), (428, 213), (428, 176)], 88, 202)
        k.loft(plan, 149, plan, 211)
        k.prism([(178, 210), (262, 220), (388, 216), (388, 210)], 96, 194)
        for h in (166, 200):
            for x, q in ((194, 63), (244, 60), (290, 57), (326, 64), (370, 77)):
                k.ring(x, h, q, 5.2, top=1.4, bot=.7, ink=.8)
                k.ring(x, h, q - 1, 2.4, top=1.3, bot=.9, ink=.4)
        k.ring(344, 183, 69, 12.5, top=1.25, bot=.8, ink=.9)
        k.ring(344, 183, 68, 8, top=.95, bot=1.05, ink=.6)
        k.ring(344, 183, 67, 3, ink=.6)
        k.prism([(218, 151), (218, 158), (284, 158), (284, 151)], 54, 59, ink=.7)
        k.drum(306, 116, 33, 217, 226, r1=30)
        k.drum(306, 116, 21, 226, 230)
        k.drum(222, 176, 17, 215, 220, ink=.8)
        k.drum(200, 104, 4, 212, 224, r1=3, ink=.8)
        # gun in the recessed front
        k.prism([(168, 162), (168, 202), (177, 202), (177, 162)], z - 42, z + 42, k=.8)
        if howitzer:
            gun(k, z, (26, 178, 7.0, 170, 178, 7.8), (140, 178, 9.2, 170, 178, 9.6))
            k.rod((18, 178, z), (38, 178, z), 9.6, 9.6)
        else:
            gun(k, z, (8, 178, 4.8, 170, 178, 6.6), (138, 178, 8, 170, 178, 8.6))
            k.rod((-4, 178, z), (14, 178, z), 7.6, 6.6)
            for x in (1, 8):
                k.poly([at(x + 1.5 * cos(a), 178 + 4 * sin(a), z - 7) for a in np.linspace(0, 6.28, 14)], DARK, ink=0, rim=0)
        k.rod((156, 189, z), (170, 189, z), 2, col=(62, 64, 64), ink=.7)
        return k.out(strength=.3)
    return unit


def tetrarch():
    """Tetrarch: four large wheels carry the track without idler or sprocket of their own, long curved guards."""
    k = Rig(-10, 422, 250, 318, GREEN)
    xs = (58, 156, 254, 352)
    path = belt([(58, 42, 41), (156, 80, 3), (254, 80, 3), (352, 44, 41), (254, 41, 41), (156, 41, 41)])
    far_side(k, path, 206, [(40, 40), (16, 70), (30, 98), (380, 98), (394, 70), (370, 34), (50, 34)])
    k.prism([(24, 48), (8, 92), (392, 100), (386, 48)], 30, 50, k=.62, rim=.4)
    k.shade(30, (8, 112), (400, 112), (400, 86), (8, 86), k=.65, blur=5)
    k.rod((290, 98, 26), (346, 96, 26), 5.5, col=(120, 82, 58))
    for x, h in zip(xs, (42, 41, 41, 44)):
        wheel(k, x, h, 36, 5, 16, tyre=.17, hub=.3, bolts=0, dish=.92)
        c = at(x, h, 5)
        for i in range(8):
            a = i * pi / 4 + .3
            k.disc(c[0] + 17 * cos(a), c[1] + 17 * sin(a), 1.9, k.paint, top=1.4, bot=.7, ink=.5)
    tread(k, path, 24, 5.5, 8.5)
    z1 = 231
    # hull: front plate, driver's hood in the middle, fighting compartment, sloping engine deck
    k.prism([(6, 86), (10, 98), (106, 122), (106, 106)], 24, z1 - 24)
    k.prism([(82, 112), (92, 146), (130, 148), (130, 112)], 84, 148)
    k.line(k.on(83, (98, 134), (112, 134)), 2.4, INK)
    k.prism([(112, 104), (124, 150), (276, 150), (284, 104)], 34, z1 - 34)
    k.prism([(276, 104), (280, 146), (386, 122), (392, 98)], 34, z1 - 34)
    for x in range(296, 366, 14):
        k.line([at(x, 143 - (x - 280) * .226, 64), at(x, 143 - (x - 280) * .226, 166)], 1.6, INK, 170)
    k.prism([(186, 112), (186, 142), (268, 142), (268, 112)], 8, 34, ink=.9)
    for x in (200, 250):
        k.prism([(x, 126), (x, 137), (x + 4, 137), (x + 4, 126)], 6, 8, ink=.6)
    k.rod((148, 138, 26), (182, 138, 26), 5.5, ink=.8)
    # guards: one long curve from bow to stern
    top = [(0, 84), (22, 100), (52, 112), (92, 118), (150, 119), (320, 119), (356, 114), (384, 104), (406, 88)]
    for a, b in zip(top, top[1:]):
        k.plate([(*a, -2), (*b, -2), (*b, 28), (*a, 28)], ink=.4)
    k.poly(k.on(-2, *top, (400, 86), (380, 98), (352, 107), (318, 111), (150, 111), (94, 110), (56, 103), (26, 91), (4, 78)), k.paint, 1.25, .85, ink=.9)
    # turret: angular walls leaning inwards, cast front with the gun
    z = z1 / 2
    k.shade(40, (142, 154), (292, 154), (298, 142), (142, 142), k=.5)
    k.loft([(150, 62), (172, 46), (262, 46), (290, 70), (290, 161), (262, 185), (172, 185), (150, 169)], 151,
           [(158, 74), (178, 62), (246, 62), (264, 80), (264, 151), (246, 169), (178, 169), (158, 157)], 196, lid=False)
    k.prism([(158, 195), (204, 207), (238, 208), (264, 195)], 66, 165)
    k.studs((176, 155), (258, 155), 8, 47)
    k.studs((180, 192), (244, 192), 7, 60)
    k.studs((168, 157), (174, 190), 4, 54)
    k.prism([(212, 178), (212, 185), (230, 185), (230, 178)], 52, 56, ink=.7)
    gun(k, z, (6, 177, 2.8, 104, 176, 3.8), (92, 176, 5.4, 132, 175, 7.6))
    k.rod((4, 177, z), (14, 177, z), 4.4, 4.0, ink=.8)
    k.cast([(157, 130, 170, 34), (165, 121, 172, 39), (176, 119, 174, 41), (186, 126, 176, 38), (192, 138, 176, 31)], z, p=3.4)
    k.drum(196, 132, 9, 206, 214, r1=7, ink=.8)
    k.rod((262, 186, 62), (280, 180, 62), 4, ink=.8)
    return k.out(strength=.3, high=60)


def bishop():
    """Bishop: Valentine chassis with the tall fixed box for the 25-pounder; no muzzle brake."""
    k = Rig(-8, 552, 334, 524, SAND)
    path = belt([(37, 72, 32), (184, 95, 3), (389, 95, 3), (510, 66, 33), (441, 34, 34), (125, 34, 34)])
    far_side(k, path, 224, [(40, 50), (20, 80), (50, 112), (520, 112), (536, 70), (490, 40), (80, 40)])
    k.prism([(56, 46), (44, 106), (512, 106), (512, 46)], 34, 60, k=.62, rim=.4)
    k.shade(34, (30, 110), (530, 110), (530, 86), (30, 86), k=.7, blur=5)
    wheel(k, 37, 72, 28, 8, 20, tyre=.12, hub=.28)
    sprocket(k, 510, 66, 31, 20)
    for x in (184, 287, 389):
        roller(k, x, 83, 9.5, 6)
    # two bogies of one large and two small wheels: 125 + 186, 237 and 328, 379 + 441
    for s, pin, big, mid, small in ((1, 176, 125, 186, 237), (-1, 390, 441, 379, 328)):
        for x, r in ((big, 29), (mid, 24.5), (small, 24.5)):
            wheel(k, x, r + 5, r, 7, 20, tyre=.2, hub=.24)
        k.poly(k.on(5, (pin - 9 * s, 92), (pin + 9 * s, 92), (pin + 6 * s, 56), (big + 7 * s, 32), (big - 5 * s, 38), (pin - 12 * s, 66)), k.paint, 1.15, .8, ink=.9)
        k.poly(k.on(4, (mid - 7 * s, 30), (mid - 5 * s, 38), (pin + 34 * s, 50), (small + 5 * s, 38), (small + 7 * s, 30), (pin + 36 * s, 38)), k.paint, 1.15, .8, ink=.9)
        k.rod((pin + 8 * s, 78, 4), (pin + 34 * s, 48, 4), 6.5, col=(78, 76, 72))
        for i in range(6):
            f = (i + .5) / 6
            x, h = pin + (8 + 26 * f) * s, 78 - 30 * f
            k.line([at(x - 5, h - 4, 2), at(x + 5, h + 4, 2)], 1.3, INK)
        for x, h, r in ((big, 34, 5), (mid, 32, 4), (small, 32, 4), (pin, 84, 5)):
            k.ring(x, h, 3, r, top=1.35, bot=.8, ink=.6)
    tread(k, path, 36, 6, 11)
    z1 = 262
    # hull: driver's front, middle under the box, engine deck
    k.prism([(28, 96), (62, 116), (108, 122), (118, 142), (156, 142), (156, 96)], 38, z1 - 38)
    k.line(k.on(37, (122, 133), (140, 133)), 2.6, INK)
    k.prism([(150, 100), (150, 144), (386, 144), (386, 100)], 38, z1 - 38)
    k.prism([(386, 100), (386, 140), (452, 138), (532, 112), (532, 96)], 38, z1 - 38)
    for x in range(400, 450, 14):
        k.line([at(x, 141, 80), at(x, 141, 190)], 1.7, INK, 170)
    # guards with bins, rolled canvas and tubes
    k.plate([(2, 92, -1), (40, 112, -1), (40, 112, 38), (2, 92, 38)], ink=.7)
    k.plate([(40, 112, -1), (506, 110, -1), (506, 110, 38), (40, 112, 38)], ink=.7)
    k.poly(k.on(-2, (0, 86), (4, 94), (40, 113), (506, 111), (536, 104), (541, 92), (528, 96), (500, 102), (44, 104), (16, 92)), k.paint, 1.22, .85, ink=.9)
    k.prism([(168, 111), (168, 138), (262, 138), (262, 111)], 4, 36, ink=.9)
    k.prism([(268, 111), (268, 134), (376, 134), (376, 111)], 4, 36, ink=.9)
    for x in (182, 244, 284, 356):
        k.prism([(x, 121), (x, 132), (x + 5, 132), (x + 5, 121)], 2, 4, ink=.6)
    k.rod((392, 121, 16), (494, 120, 16), 9, col=CANVAS)
    for x in (412, 442, 474):
        k.rod((x - 1.5, 121, 16), (x + 1.5, 121, 16), 9.8, col=(92, 76, 52), ink=.5)
    # the box: slab sides, slanted front corners, flat roof
    z = z1 / 2
    plan = [(152, 92), (190, 50), (368, 50), (368, 212), (190, 212), (152, 170)]
    k.shade(40, (150, 148), (374, 148), (382, 132), (150, 132), k=.55)
    k.loft(plan, 144, [(x + (3 if x < 200 else -2), q + (4 if q < z else -4)) for x, q in plan], 280)
    k.studs((196, 150), (362, 150), 13, 49)
    k.studs((196, 274), (360, 274), 13, 53)
    k.groove(50, (276, 278), (276, 146))
    for h in (166, 212, 258):
        k.rod((362, h, 47), (374, h, 47), 3, ink=.8)
    k.prism([(228, 226), (228, 236), (250, 236), (250, 226)], 48, 52, ink=.8)
    k.line(k.on(47, (232, 231), (246, 231)), 2.4, INK)
    k.prism([(300, 280), (302, 288), (346, 288), (348, 280)], 84, 160, ink=.8)
    k.drum(206, 90, 5, 280, 296, r1=3, ink=.8)
    # 25-pounder with its recuperator below the barrel
    k.prism([(140, 196), (140, 246), (154, 246), (154, 196)], z - 34, z + 34, k=.85)
    gun(k, z, (52, 226, 5.8, 142, 224, 7.4), (116, 224.6, 9, 144, 224, 9.6))
    k.rod((50, 226, z), (60, 225.8, z), 7.2, 7.0, ink=.8)
    k.rod((86, 208, z), (142, 207, z), 7.5)
    k.rod((80, 208, z), (88, 208, z), 5.5, ink=.8)
    return k.out(strength=.28)


# ---------------------------------------------------------------- American light vehicles, M18, M26

def light_gear(k, s=1.0, z_far=224):
    """Chassis of the M3 / M5 light tank: two bogies of two wheels and the large trailing idler on the ground."""
    X = lambda v: v * s
    path = belt([(X(37), 62 * s, 36 * s), (X(145), 100 * s, 3), (X(309), 99 * s, 3), (X(382), 49 * s, 46 * s), (X(294), 28 * s, 28 * s), (X(85), 28 * s, 28 * s)])
    far_side(k, path, z_far, [(X(40), 44 * s), (X(26), 80 * s), (X(50), 104 * s), (X(400), 104 * s), (X(400), 60 * s), (X(340), 38 * s), (X(80), 38 * s)])
    k.prism([(X(56), 44 * s), (X(48), 106 * s), (X(396), 106 * s), (X(396), 60 * s), (X(350), 44 * s)], 34, 56, k=.66, rim=.4)
    k.shade(34, (X(20), 110 * s), (X(410), 110 * s), (X(410), 86 * s), (X(20), 86 * s), k=.7, blur=5)
    k.studs((X(66), 56 * s), (X(340), 56 * s), 20, 34)
    sprocket(k, X(37), 62 * s, 34 * s, 14)
    wheel(k, X(382), 49 * s, 40 * s, 8, 20, tyre=.1, spokes=8, hub=.2)
    for x in (145, 237, 309):
        roller(k, X(x), 89 * s, 9 * s, 6)
    for x, a, b in ((122, 85, 160), (258, 223, 294)):
        vvss(k, X(x), X(a), X(b), 28 * s, top=92 * s, ret=False, spokes=5, r=25 * s)
    k.prism([(X(318), 58 * s), (X(322), 74 * s), (X(342), 70 * s), (X(342), 52 * s)], 4, 16, ink=.8)
    k.rod((X(338), 56 * s, 5), (X(382), 49 * s, 5), 4 * s)
    k.ring(X(382), 49 * s, 3, 6 * s, top=1.3, bot=.8, ink=.7)
    tread(k, path, 29, 6, 13 * s)


def gun37(k, z, muzzle, h, x):
    """37 mm gun with its recoil sleeve and round shield; x = turret front."""
    gun(k, z, (muzzle, h, 2.6, x - 50, h, 3.4), (x - 54, h, 4.6, x - 24, h, 5.4))
    k.cast([(h - 21, x - 24, x + 8, 22), (h - 12, x - 33, x + 9, 28), (h, x - 36, x + 10, 30), (h + 12, x - 30, x + 11, 27), (h + 20, x - 19, x + 12, 20)], z, p=2.8)


def stuart_m3():
    """M3 / M3A1: upright driver's front, straight riveted sponsons."""
    k = Rig(-12, 440, 282, 327, OD)
    light_gear(k)
    z1 = 224
    k.prism([(14, 92), (30, 108), (92, 124), (146, 126), (146, 92)], 30, z1 - 30)
    k.prism([(138, 116), (150, 157), (424, 155), (434, 146), (428, 116)], 0, z1)
    k.studs((154, 152), (420, 150), 24)
    k.studs((146, 121), (424, 120), 24)
    for x in (176, 339):
        k.groove(0, (x, 155), (x, 118))
        k.studs((x + 4, 148), (x + 4, 124), 4)
    k.prism([(140, 128), (145, 148), (152, 150), (148, 126)], 40, 90, ink=.8)
    for x in (360, 374, 388, 402):
        k.line([at(x, 156, 60), at(x, 156, 164)], 1.6, INK, 170)
    k.drum(352, 26, 10, 155, 168, ink=.8)
    fender = [(-5, 76), (4, 92), (20, 102), (58, 111), (164, 119), (430, 119)]
    for a, b in zip(fender, fender[1:]):
        k.plate([(*a, -1), (*b, -1), (*b, 30), (*a, 30)], ink=.4)
    k.poly(k.on(-1, *fender, (430, 114), (164, 114), (58, 106), (22, 97), (8, 88), (0, 76)), k.paint, 1.25, .85, ink=.8)
    lamp(k, 46, 114, 24)
    lamp(k, 46, 114, 200)
    star(k, 252, 137, 0, 13)
    z = 112
    k.shade(24, (146, 162), (296, 162), (304, 150), (146, 150), k=.5)
    lo = [(153, 82), (178, 54), (270, 54), (292, 82), (292, 142), (270, 170), (178, 170), (153, 142)]
    hi = [(163, 84), (184, 60), (268, 60), (288, 84), (288, 140), (268, 164), (184, 164), (163, 140)]
    k.loft(lo, 158, hi, 210)
    k.prism([(166, 210), (196, 217), (284, 217), (286, 210)], 68, 156)
    k.studs((184, 162), (264, 162), 9, 54)
    k.prism([(208, 178), (208, 202), (238, 202), (238, 178)], 53, 57, ink=.8)
    k.line(k.on(52, (214, 194), (232, 194)), 2.2, INK)
    gun37(k, z, -6, 184, 158)
    star(k, 256, 184, 57, 9)
    m2(k, 264, 217, 130)
    return k.out()


def stuart_m3a3():
    """M3A3: welded hull with sloped front and sides, skirts, long turret with the radio bustle."""
    k = Rig(-12, 526, 282, 329, OD)
    light_gear(k)
    z1 = 236
    k.prism([(462, 116), (462, 150), (512, 148), (512, 118)], 24, z1 - 24)
    k.prism([(16, 88), (34, 112), (76, 120), (76, 88)], 26, z1 - 26)
    k.flank([(72, 117), (114, 155), (424, 155), (467, 136), (467, 117)], 2, .30, z1 - 4)
    k.groove(8, (418, 152), (412, 119))
    for x in (356, 372, 388, 404):
        k.line([at(x, 155, 66), at(x, 155, 170)], 1.6, INK, 170)
    fender = [(8, 72), (14, 92), (30, 110), (56, 118), (467, 118)]
    for a, b in zip(fender, fender[1:]):
        k.plate([(*a, -1), (*b, -1), (*b, 26), (*a, 26)], ink=.4)
    k.poly(k.on(-1, *fender, (467, 64), (396, 64), (344, 90), (108, 90), (62, 73)), k.paint, 1.15, .82)
    for x in (108, 344):
        k.groove(-1, (x, 116), (x, 92))
    k.studs((66, 114), (460, 114), 22, -1)
    k.prism([(400, 72), (400, 108), (450, 108), (450, 72)], -3, -1, ink=.7)
    lamp(k, 58, 118, 30)
    lamp(k, 58, 118, 206)
    star(k, 262, 136, 7, 13)
    z = 118
    k.shade(24, (146, 160), (300, 160), (308, 148), (146, 148), k=.5)
    k.drum(218, z, 62, 154, 164)
    lo = [(155, 90), (180, 60), (288, 64), (316, 84), (316, 152), (288, 172), (180, 176), (155, 146)]
    hi = [(164, 94), (188, 68), (284, 70), (313, 86), (313, 150), (284, 166), (188, 168), (164, 142)]
    k.loft(lo, 164, hi, 208)
    k.prism([(168, 208), (226, 218), (262, 218), (311, 208)], 76, 160)
    k.prism([(206, 172), (206, 202), (218, 202), (218, 172)], 60, 65, ink=.7)
    gun37(k, z, 4, 184, 162)
    star(k, 262, 186, 65, 12)
    m2(k, 246, 218, 136)
    return k.out()


def locust():
    """M22 Locust. No side plate at hand: overall size from data (3.94 m, 1.84 m high), details from photographs."""
    k = Rig(-8, 404, 206, 330, OD)
    s = .87
    light_gear(k, s, 216)
    z1 = 216
    k.rod((108, 38, 1), (330, 42, 1), 3.4)          # outer beam that joins the bogies and the idler
    for x in (106, 224, 330):
        k.ring(x, 38 + (x - 106) * .018, 0, 5, top=1.35, bot=.8, ink=.7)
    k.prism([(10, 78), (22, 92), (120, 124), (120, 80)], 26, z1 - 26)
    k.flank([(92, 92), (126, 125), (330, 120), (384, 104), (388, 90)], 4, .5, z1 - 8)
    for x in (296, 310, 324):
        k.line([at(x, 121, 70), at(x, 120, 150)], 1.5, INK, 170)
    fender = [(-2, 60), (4, 78), (20, 90), (50, 97), (376, 95), (394, 86)]
    for a, b in zip(fender, fender[1:]):
        k.plate([(*a, -1), (*b, -1), (*b, 28), (*a, 28)], ink=.4)
    k.poly(k.on(-1, *fender, (390, 78), (372, 87), (60, 87), (32, 78), (14, 60)), k.paint, 1.2, .84)
    eye(k, 46, 98, 40, 8)
    eye(k, 46, 98, 176, 8)
    k.poly(k.on(18, (204, 101), (204, 113), (222, 113), (222, 101)), k.paint, 1.2, .85, ink=.7)
    star(k, 262, 107, 15, 9)
    z = 108
    k.shade(24, (126, 128), (276, 128), (284, 116), (126, 116), k=.5)
    k.cast([(122, 142, 262, 56), (128, 136, 272, 62), (144, 140, 276, 63), (158, 150, 272, 58), (166, 162, 262, 48), (169, 178, 250, 38)], z, p=2.8, taper=.2)
    gun37(k, z, -4, 146, 146)
    k.drum(222, 124, 19, 168, 176, r1=17)
    k.prism([(174, 168), (176, 174), (198, 174), (200, 168)], 76, 104, ink=.8)
    star(k, 236, 147, 46, 12)
    return k.out(high=55)


def torsion(k, path, z_far, wheels, h, r, front, rear, rollers, wide, belly, drive_front=True):
    """Large road wheels on torsion bars with return rollers."""
    far_side(k, path, z_far, belly)
    x0, x1 = front[0], rear[0]
    k.prism([(x0 + 26, h + 2), (x0 + 6, front[1] + 24), (x1 - 4, front[1] + 24), (x1 - 20, h + 2)], wide + 6, wide + 24, k=.62, rim=.4)
    k.shade(wide + 6, (x0, front[1] + 32), (x1 + 20, front[1] + 32), (x1 + 20, front[1]), (x0, front[1]), k=.7, blur=6)
    for (x, y, q), drive in ((front, drive_front), (rear, not drive_front)):
        if drive:
            sprocket(k, x, y, q, 13)
        else:
            wheel(k, x, y, q, 8, wide - 12, tyre=.16, hub=.28, bolts=8)
    for x, y, q in rollers:
        roller(k, x, y, q, 8)
    for x in wheels:
        k.poly(k.on(14, (x - 6, h + 4), (x + 16, h + 26), (x + 26, h + 22), (x + 6, h - 6)), k.paint, .8, .6, ink=.7)
        wheel(k, x, h, r, 6, wide - 10, tyre=.18, hub=.28, bolts=8, dish=.74)
        c = at(x, h, 6)
        for i in range(8):
            a = i * pi / 4 + .2
            k.disc(c[0] + r * .54 * cos(a), c[1] + r * .54 * sin(a), r * .05, INK, rim=0, ink=0)
    tread(k, path, wide, 6.5, 14)


def chaffee():
    """M24: five wheels, thin guard plates, sloped hull, wide turret with the 75 mm gun."""
    k = Rig(-66, 512, 292, 331, OD)
    path = belt([(33, 64, 31), (145, 86, 3), (380, 86, 3), (466, 64, 29), (394, 36, 36), (106, 36, 36)])
    torsion(k, path, 296, (106, 180, 251, 323, 394), 36, 33, (33, 64, 29), (466, 64, 26), ((143, 76, 9), (287, 76, 9), (360, 76, 9)), 40,
            [(50, 46), (20, 90), (70, 116), (470, 116), (490, 80), (450, 44), (90, 44)])
    z1 = 296
    k.prism([(20, 94), (30, 118), (80, 147), (420, 150), (490, 138), (494, 94)], 40, z1 - 40)
    k.prism([(62, 134), (70, 146), (98, 152), (112, 148)], 70, 126, ink=.8)
    for x in (366, 384, 402):
        k.line([at(x, 151, 90), at(x, 151, 206)], 1.6, INK, 170)
    k.plate([(16, 118, -1), (496, 118, -1), (496, 118, 40), (16, 118, 40)], ink=.7)
    k.poly(k.on(-2, (0, 94), (16, 118), (496, 118), (503, 96), (470, 84), (160, 84), (22, 76)), k.paint, 1.16, .82)
    for x in (92, 164, 316, 440):
        k.groove(-2, (x, 116), (x, 84))
    k.rod((298, 134, 22), (474, 132, 22), 11, col=CANVAS)
    for x in (322, 356, 392, 430, 458):
        k.rod((x - 1.5, 134 - (x - 298) * .011, 22), (x + 1.5, 134 - (x - 298) * .011, 22), 12, col=(92, 84, 60), ink=.5)
    lamp(k, 34, 121, 50)
    lamp(k, 34, 121, 246)
    z = 148
    k.shade(50, (160, 158), (330, 158), (340, 146), (160, 146), k=.55)
    k.drum(238, z, 78, 148, 160)
    lo = [(164, 104), (196, 64), (310, 66), (392, 104), (392, 192), (310, 230), (196, 232), (164, 192)]
    hi = [(172, 116), (206, 92), (304, 94), (386, 116), (386, 180), (304, 202), (206, 204), (172, 180)]
    k.loft([(x, q) for x, q in lo], 164, hi, 212)
    gun(k, z, (-57, 184, 5, 60, 184, 6), (60, 184, 7.4, 134, 184, 8.4))
    k.rod((-58, 184, z), (-46, 184, z), 6.4, 6.4)
    k.cast([(160, 142, 182, 38), (170, 131, 184, 44), (186, 127, 186, 46), (202, 133, 188, 43), (212, 146, 190, 34)], z, p=3)
    k.drum(268, 180, 30, 212, 228, r1=26)
    k.drum(268, 180, 19, 228, 233)
    k.drum(270, 108, 16, 212, 216, ink=.8)
    eye(k, 184, 206, 92)
    star(k, 262, 188, 76, 17)
    m2(k, 340, 212, 150)
    return k.out(high=62)


def pershing():
    """M26: six wheels, five return rollers, cast turret with bustle, 90 mm gun with its two-chamber brake."""
    k = Rig(-258, 648, 350, 418, OD)
    path = belt([(60, 88, 36), (168, 121, 3), (467, 121, 3), (578, 80, 36), (497, 42, 42), (122, 42, 42)])
    torsion(k, path, 350, (122, 199, 275, 350, 424, 497), 42, 34, (60, 88, 32), (578, 80, 34), [(x, 107, 13) for x in (168, 244, 318, 394, 467)], 58,
            [(70, 56), (40, 120), (90, 142), (590, 142), (610, 100), (560, 52), (110, 52)], drive_front=False)
    z1 = 350
    k.prism([(28, 112), (36, 138), (110, 172), (400, 174), (560, 160), (622, 146), (626, 112)], 58, z1 - 58)
    k.prism([(84, 156), (92, 170), (118, 177), (134, 173)], 96, 150, ink=.8)
    for x in range(440, 570, 18):
        k.line([at(x, 171 - (x - 400) * .0875, 110), at(x, 171 - (x - 400) * .0875, 240)], 1.7, INK, 170)
    fender = [(0, 100), (8, 122), (26, 138), (60, 144), (560, 144), (606, 130), (632, 104)]
    for a, b in zip(fender, fender[1:]):
        k.plate([(*a, -1), (*b, -1), (*b, 58), (*a, 58)], ink=.4)
    k.poly(k.on(-2, *fender, (622, 100), (590, 116), (550, 124), (80, 124), (40, 118), (14, 98)), k.paint, 1.2, .84)
    k.prism([(196, 143), (196, 166), (330, 166), (330, 143)], 12, 54, ink=.9)
    k.prism([(346, 143), (346, 162), (470, 162), (470, 143)], 12, 54, ink=.9)
    lamp(k, 40, 144, 66)
    lamp(k, 40, 144, 284)
    z = 175
    k.shade(70, (160, 178), (400, 178), (410, 164), (160, 164), k=.55)
    k.cast([(178, 176, 366, 88), (186, 168, 384, 98), (202, 170, 430, 104), (222, 178, 442, 104), (242, 188, 442, 97), (256, 200, 434, 84), (262, 222, 412, 64)], z, p=3, taper=.22)
    gun(k, z, (-206, 217, 7, 40, 217, 8.6), (40, 217, 9.4, 134, 217, 11))
    k.rod((-248, 217, z), (-216, 217, z), 13.5, 13.5)
    k.rod((-216, 217, z), (-202, 217, z), 10, 8.5)
    for x in (-240, -226):
        k.poly([at(x + 3.6 * cos(a), 217 + 7 * sin(a), z - 13) for a in np.linspace(0, 6.28, 16)], DARK, ink=0, rim=0)
    k.cast([(184, 142, 192, 50), (196, 131, 194, 57), (217, 127, 196, 60), (238, 133, 198, 56), (250, 147, 200, 46)], z, p=3)
    k.drum(312, 214, 32, 261, 279, r1=28)
    k.drum(312, 214, 20, 279, 285)
    k.drum(300, 128, 19, 260, 265, ink=.8)
    eye(k, 206, 252, 104)
    eye(k, 426, 252, 104)
    star(k, 350, 222, 71, 19)
    m2(k, 394, 262, 190)
    return k.out()


def hellcat():
    """M18: five wheels, low hull with rounded turret sides open above, 76 mm gun with its brake."""
    k = Rig(-160, 532, 292, 495, OD)
    path = belt([(41, 73, 33), (160, 98, 3), (365, 98, 3), (470, 71, 30), (401, 42, 42), (113, 42, 42)])
    torsion(k, path, 287, (113, 186, 257, 330, 401), 42, 34, (41, 73, 30), (470, 71, 27), ((160, 88, 10), (222, 88, 10), (293, 88, 10), (365, 88, 10)), 36,
            [(56, 52), (24, 92), (60, 112), (480, 112), (496, 80), (450, 50), (100, 50)])
    z1 = 287
    k.prism([(6, 94), (28, 113), (88, 150), (510, 150), (518, 108)], 8, z1 - 8)
    k.groove(8, (98, 145), (508, 145))
    k.prism([(80, 140), (88, 151), (116, 156), (128, 150)], 66, 122, ink=.8)
    for x in (418, 434, 450, 466):
        k.line([at(x, 151, 90), at(x, 151, 200)], 1.6, INK, 170)
    k.poly(k.on(-1, (2, 78), (26, 111), (168, 111), (168, 88), (150, 78), (100, 82)), k.paint, 1.18, .84)
    k.groove(-1, (78, 110), (78, 82))
    k.poly(k.on(-1, (436, 80), (436, 115), (500, 115), (522, 80)), k.paint, 1.18, .84)
    k.groove(-1, (466, 113), (466, 82))
    k.rod((196, 134, 4), (322, 132, 4), 2.4, col=WOOD, ink=.8)
    k.prism([(338, 122), (338, 140), (402, 140), (402, 122)], -2, 8, ink=.8)
    lamp(k, 42, 122, 40)
    lamp(k, 42, 122, 246)
    star(k, 146, 131, 7, 13)
    z = 143
    k.shade(24, (146, 156), (320, 156), (330, 144), (146, 144), k=.55)
    lo = [(152, 100), (190, 56), (296, 56), (330, 90), (330, 196), (296, 230), (190, 230), (152, 186)]
    mid = [(158, 98), (194, 52), (330, 52), (420, 84), (420, 202), (330, 234), (194, 234), (158, 188)]
    hi = [(176, 108), (206, 74), (330, 74), (410, 96), (410, 190), (330, 212), (206, 212), (176, 178)]
    k.loft(lo, 150, mid, 180, lid=False)
    k.loft(mid, 180, hi, 214)
    k.plate([(206, 214, 82), (330, 214, 82), (402, 214, 102), (402, 214, 184), (330, 214, 204), (206, 214, 204)][:4], DARK, ink=.4)
    k.poly([at(*q) for q in ((206, 214, 82), (330, 214, 82), (402, 214, 102), (402, 214, 184), (330, 214, 204), (206, 214, 204))], DARK, 1, .9, ink=.6)
    gun(k, z, (-108, 184, 5.2, 28, 184, 6.8), (28, 184, 7.6, 140, 184, 9.4))
    k.rod((-149, 184, z), (-116, 184, z), 8.6, 8.6)
    k.rod((-116, 184, z), (-106, 184, z), 6.6, 6.0)
    for x in (-140, -127):
        k.poly([at(x + 3 * cos(a), 184 + 4 * sin(a), z - 8) for a in np.linspace(0, 6.28, 16)], DARK, ink=0, rim=0)
    k.cast([(160, 148, 184, 32), (170, 137, 186, 38), (185, 133, 190, 40), (199, 140, 194, 36), (208, 154, 196, 28)], z, p=2.8)
    k.rod((292, 188, 50), (398, 188, 74), 5.5, col=CANVAS)
    star(k, 254, 186, 55, 15)
    m2(k, 352, 214, 176)
    return k.out(high=62)


def m8_hmc():
    """M8: hull of the M5 with its raised engine deck (side plate), open turret with the 75 mm howitzer (photograph)."""
    k = Rig(-12, 444, 278, 528, OD)
    light_gear(k)
    z1 = 224
    k.prism([(12, 92), (30, 122), (60, 126), (60, 92)], 28, z1 - 28)
    k.prism([(34, 120), (102, 166), (292, 166), (324, 182), (414, 180), (424, 120)], 0, z1)
    k.groove(0, (106, 162), (290, 162))
    k.groove(0, (324, 178), (324, 124))
    for z in (62, 160):
        k.plate([(50, 132, z - 24), (88, 158, z - 24), (88, 158, z + 24), (50, 132, z + 24)], ink=.8)
    for x in (344, 360, 376, 392):
        k.line([at(x, 183, 60), at(x, 183, 164)], 1.6, INK, 170)
    fender = [(-2, 96), (12, 112), (34, 121), (428, 121)]
    for a, b in zip(fender, fender[1:]):
        k.plate([(*a, -1), (*b, -1), (*b, 28), (*a, 28)], ink=.4)
    k.poly(k.on(-1, *fender, (428, 116), (38, 116), (16, 106), (4, 94)), k.paint, 1.25, .85, ink=.8)
    lamp(k, 28, 122, 22)
    lamp(k, 28, 122, 202)
    star(k, 232, 143, 0, 15)
    z = 112
    k.shade(16, (108, 172), (310, 172), (318, 158), (108, 158), k=.55)
    k.cast([(168, 130, 292, 82), (176, 124, 300, 88), (196, 130, 304, 88), (216, 142, 302, 82), (226, 152, 296, 76)], z, p=3, taper=.12)
    k.poly([at(x, 226, z + q) for x, q in ((184, -58), (284, -58), (290, -40), (290, 40), (284, 58), (184, 58))], DARK, 1, .9, ink=.7)
    b = laid(k, *at(150, 199, z))
    gun(b, z, (42, 198, 8.5, 78, 198, 9), (62, 198, 15, 126, 198, 20))
    k.cast([(172, 118, 160, 44), (182, 106, 162, 52), (200, 104, 166, 54), (218, 116, 170, 50), (228, 132, 172, 40)], z, p=3)
    k.ring(150, 200, 58, 7.5, top=1.3, bot=.8)
    k.prism([(236, 186), (236, 210), (282, 210), (282, 186)], 18, 28, ink=.8)
    star(k, 204, 198, 28, 13)
    m2(k, 284, 226, 150)
    return k.out()


def t30():
    """T30: M3 half-track with the 75 mm pack howitzer behind a shield. Sizes from data (wheelbase 3.44 m, about
    6.2 m with the front roller), details from the manual's photograph."""
    k = Rig(-8, 626, 282, 527, OD)
    z1 = 198
    path = belt([(378, 66, 30), (443, 97, 3), (516, 64, 28), (484, 21, 21), (404, 21, 21)])
    far_side(k, path, 200, [(200, 46), (200, 76), (600, 76), (600, 60), (560, 46)])
    k.ring(108, 47, 190, 46, (30, 30, 31), rim=.3)
    k.prism([(40, 52), (40, 68), (590, 68), (590, 52)], 40, 60, k=.6)
    # front roller, bumper, radiator, bonnet
    k.prism([(14, 58), (14, 72), (60, 72), (60, 58)], 60, 72)
    k.prism([(54, 70), (60, 136), (74, 142), (206, 156), (206, 70)], 46, z1 - 46)
    for h in (92, 104, 116, 128):
        k.line(k.on(45, (72, h), (116, h + 1)), 1.8, INK, 190)
    k.groove(46, (126, 144), (126, 78))
    k.cast([(50, 2, 34, 82), (60, 0, 36, 84), (72, 2, 34, 82)], 99, p=2, steps=6)
    # cab and body
    k.prism([(200, 76), (200, 158), (222, 190), (300, 190), (300, 76)], 2, z1)
    k.prism([(300, 76), (300, 190), (606, 184), (610, 76)], 2, z1, top=DARK)
    k.poly(k.on(1, (208, 82), (208, 158), (226, 186), (290, 186), (290, 82)), k.paint, 1.12, .84, ink=.8)
    k.prism([(232, 168), (234, 180), (280, 180), (280, 168)], -1, 1, ink=.7)
    k.line(k.on(-2, (240, 174), (272, 174)), 2.2, INK)
    k.rod((272, 132, 0), (284, 132, 0), 1.8, ink=.7)
    k.studs((308, 184), (600, 178), 20, 2)
    k.studs((308, 104), (602, 104), 20, 2)
    k.groove(2, (456, 184), (456, 106))
    k.prism([(214, 58), (214, 80), (318, 80), (318, 58)], 0, 24, ink=.9)
    # opening over the track
    k.poly(k.on(1, (336, 76), (352, 102), (540, 102), (556, 76)), DARK, .8, .7, ink=.8)
    star(k, 392, 144, 1, 18)
    # track: drive in front, idler behind, four small wheels in one bogie
    sprocket(k, 378, 66, 28, 16, 6)
    wheel(k, 516, 64, 24, 8, 16, tyre=.1, spokes=8, hub=.26)
    roller(k, 443, 87, 8, 6)
    for x in (404, 431, 457, 484):
        wheel(k, x, 21, 14.5, 8, 16, tyre=.24, hub=.3, bolts=0)
    k.poly(k.on(4, (398, 18), (400, 28), (430, 42), (436, 66), (452, 66), (458, 42), (488, 28), (490, 18), (460, 26), (428, 26)), k.paint, 1.18, .8, ink=.9)
    k.ring(444, 46, 3, 5, top=1.35, bot=.8, ink=.7)
    tread(k, path, 28, 5.5, 10)
    # front wheel under its mudguard
    guard = [(58, 84), (72, 100), (96, 108), (124, 107), (150, 96), (180, 74), (206, 70)]
    for a, b in zip(guard, guard[1:]):
        k.plate([(*a, 2), (*b, 2), (*b, 46), (*a, 46)], ink=.4)
    k.poly(k.on(2, *guard, (206, 64), (178, 67), (146, 88), (122, 99), (98, 100), (76, 93), (64, 80)), k.paint, 1.25, .85, ink=.8)
    k.ring(108, 47, 8, 46, RUBBER, top=1.35, bot=.72)
    c = at(108, 47, 8)
    for i in range(30):
        a = i * 2 * pi / 30
        k.line([(c[0] + 40 * cos(a), c[1] + 40 * sin(a)), (c[0] + 45.5 * cos(a + .05), c[1] + 45.5 * sin(a + .05))], 1.8, (16, 16, 18))
    k.ring(108, 47, 7, 27, top=1.12, bot=.82, ink=.7)
    k.ring(108, 47, 7, 20, top=.8, bot=1.0, ink=.5)
    for i in range(6):
        a = i * pi / 3
        k.disc(c[0] + 15 * cos(a), c[1] + 15 * sin(a), 2.2, INK, rim=0, ink=0)
    k.ring(108, 47, 6, 8, top=1.3, bot=.8, ink=.7)
    lamp(k, 84, 108, 26)
    # howitzer behind its shield
    z = 100
    k.prism([(318, 190), (340, 244), (346, 244), (346, 190)], 134, 184)
    b = laid(k, *at(332, 216, z))
    gun(b, z, (218, 224, 6.4, 330, 221, 8), (262, 211, 7.6, 340, 209, 8))
    k.prism([(318, 190), (340, 246), (347, 246), (347, 190)], 26, 134)
    k.poly([at(*q) for q in ((324, 190, 26), (345, 246, 26), (398, 236, 14), (398, 190, 8))], k.paint, 1.18, .86)
    k.bolts(at(334, 196, 25), at(392, 196, 11), 6, 1.3)
    return k.out(high=60)


UNITS = [((408, 412, 413), sherman(OD, 408, stars=True)),
         ((410,), sherman(OD, 410, cast=True, stars=True)),
         ((409, 415), sherman(OD, 409, gun_kind="105", stars=True)),
         ((411,), sherman(OD, 411, cast=True, gun_kind="76", stars=True, x0=-154)),
         ((414,), sherman(OD, 414, gun_kind="76", stars=True, x0=-154)),
         ((380, 381), sherman(GREEN, 380)),
         ((378,), sherman(GREEN, 378, cast=True)),
         ((379,), sherman(GREEN, 379, cast=True, gun_kind="76", x0=-154)),
         ((382, 383), sherman(GREEN, 382, gun_kind="17", x0=-205)),
         ((416,), jumbo("75", -6)),
         ((417,), jumbo("76", -130)),
         ((493, 494), m10(OD, 493)),
         ((490,), m10(GREEN, 490)),
         ((491,), m10(GREEN, 491, True)),
         ((496, 497), m36),
         ((529,), priest),
         ((525,), sexton),
         ((406,), m3_medium(OD, 406)),
         ((407,), m3_medium(OD, 407, long75=True)),
         ((377,), m3_medium(SAND, 377, long75=True)),
         ((376,), m3_medium(SAND, 376, grant=True)),
         ((530,), m12),
         ((430, 431, 432), m13),
         ((433,), p26),
         ((349,), l6),
         ((476, 477), semovente(476, "75/18", -8)),
         ((478,), semovente(478, "75/34", -54)),
         ((479,), semovente(479, "105", -12)),
         ((498,), l6_47),
         ((499,), m41m),
         ((438, 439), crusader(438, False)),
         ((440,), crusader(440, True)),
         ((441,), cromwell(441, True)),
         ((442, 443), cromwell(442, False)),
         ((318,), tetrarch),
         ((524,), bishop),
         ((327, 328, 686, 687), stuart_m3),
         ((329, 688), stuart_m3a3),
         ((330,), locust),
         ((331,), chaffee),
         ((418,), pershing),
         ((495,), hellcat),
         ((527,), t30),
         ((528,), m8_hmc)]


def draw():
    """Yields (unit numbers, picture, length in metres); the length is that of the picture, guns included."""
    for numbers, unit in UNITS:
        yield (numbers, *unit())


def preview(cols=5, w=560, h=340):
    things = list(draw())
    sheet = Image.new("RGBA", (cols * w, (len(things) + cols - 1) // cols * h))
    for i, (_, im, _) in enumerate(things):
        im = im.copy()
        im.thumbnail((w - 30, h - 30), Image.Resampling.LANCZOS)
        sheet.alpha_composite(im, (i % cols * w + (w - im.width) // 2, i // cols * h + (h - im.height) // 2))
    sheet.save(PREVIEW)


if __name__ == "__main__":
    preview()
