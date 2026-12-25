"""Units drawn in code: side view from the left, facing left, light from the upper left.

draw() yields ((unit numbers), RGBA picture cropped to its box, length in metres). Every function works
in the units of its own measurements (written at its head) and says where they come from; the reference
drawings themselves are not part of the output. Run this file to write art/hd/units/drawn-preview.png.
"""
import copy
from math import atan2, cos, hypot, pi, sin
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

from vehicles import LAY, extra_rows, halved, mirrored, trimmed

PREVIEW = Path(__file__).resolve().parents[2] / "art" / "hd" / "units" / "drawn-preview.png"
SS = 2                                          # drawn at twice the size, then reduced

INK = (17, 19, 24)
GREY, GREY_D, GREY_L = (84, 98, 122), (57, 66, 84), (113, 128, 152)
OLIVE, OLIVE_D, OLIVE_L = (92, 94, 61), (62, 64, 42), (121, 123, 84)
STEEL, RUBBER, WOOD = (120, 124, 130), (44, 44, 48), (122, 96, 66)


def curve(pts, n=10, closed=False):
    """Smooth line through the points (Catmull-Rom)."""
    p = [np.array(q[:2], float) for q in pts]
    p = [p[-1]] + p + p[:2] if closed else [2 * p[0] - p[1]] + p + [2 * p[-1] - p[-2]]
    out = []
    for a, b, c, d in zip(p, p[1:], p[2:], p[3:]):
        for t in np.arange(n) / n:
            out.append(tuple(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t
                                   + (3 * b - a - 3 * c + d) * t ** 3)))
    return out if closed else out + [tuple(p[-2])]


def oval(cx, cy, rx, ry=None, a0=0, a1=360, n=72):
    ry = rx if ry is None else ry
    return [(cx + rx * cos(pi * (a0 + (a1 - a0) * i / n) / 180), cy + ry * sin(pi * (a0 + (a1 - a0) * i / n) / 180))
            for i in range(n + (a1 - a0 != 360))]


def mix(a, b, t):
    return tuple(x + (y - x) * t for x, y in zip(a, b))


class Kit:
    """Canvas in the unit's own measure; every part gets volume, paint texture, a rim light and an ink line."""

    def __init__(self, box, k, seed=1, ink=2.0):
        self.k, self.ink = k * SS, ink * SS
        self.w, h = int((box[2] - box[0]) * self.k), int((box[3] - box[1]) * self.k)
        self.room = extra_rows(self.w)
        self.x0, self.y0, self.h = box[0], box[1] - self.room / self.k, h + self.room
        self.im = Image.new("RGBA", (self.w, self.h))
        self.rng = rng = np.random.default_rng(seed)
        cloud = lambda step: mirrored(np.asarray(Image.fromarray(rng.normal(0, 1, (h // step + 3, self.w // step + 3))
                                                                 .astype("float32")).resize((self.w, h), Image.Resampling.BICUBIC)), self.room)
        self.grain = cloud(2) * .045 + cloud(7) * .035 + cloud(34) * .045 + cloud(110) * .04
        speck = cloud(5)
        self.grain = self.grain - .22 * (speck > 1.9) + .14 * (speck < -2.0)

    def px(self, p):
        return (p[0] - self.x0) * self.k, (p[1] - self.y0) * self.k

    def _mask(self, polys, holes=()):
        pts = [self.px(p) for poly in polys for p in poly]
        pad = int(self.ink) + 4
        x0 = max(0, int(min(p[0] for p in pts)) - pad)
        y0 = max(0, int(min(p[1] for p in pts)) - pad)
        x1 = min(self.w, int(max(p[0] for p in pts)) + pad + 1)
        y1 = min(self.h, int(max(p[1] for p in pts)) + pad + 1)
        m = Image.new("L", (max(1, x1 - x0), max(1, y1 - y0)))
        d = ImageDraw.Draw(m)
        for poly, fill in [(q, 255) for q in polys] + [(q, 0) for q in holes]:
            d.polygon([(x - x0, y - y0) for x, y in map(self.px, poly)], fill=fill)
        return m, x0, y0

    def put(self, m, x0, y0, col, shade, rim=1.0, tex=1.0, ink=1.0):
        """Paints a mask; col is a colour or a function of (x, y) in the unit's measure or a coat."""
        h, w = m.height, m.width
        a = np.asarray(m, float) / 255
        if isinstance(col, Image.Image):        # a coat of paint over the whole canvas
            rgb = np.asarray(col.crop((x0, y0, x0 + w, y0 + h)), float)
        elif callable(col):
            yy, xx = np.mgrid[y0:y0 + h, x0:x0 + w]
            rgb = col(xx / self.k + self.x0, yy / self.k + self.y0).astype(float)
        else:
            rgb = np.ones((h, w, 1)) * np.array(col, float)
        shade = shade * (1 + tex * self.grain[y0:y0 + h, x0:x0 + w])
        rgb = rgb * shade[..., None]
        if rim:
            s = max(2, int(self.ink * .8))
            soft = m.filter(ImageFilter.GaussianBlur(s * .5))
            up = np.asarray(ImageChops.offset(soft, s, s), float) / 255
            low = np.asarray(ImageChops.offset(soft, -s, -s), float) / 255
            rgb = rgb + (np.clip(1 - up, 0, 1) * 62 * rim)[..., None]
            rgb = rgb * (1 - np.clip(1 - low, 0, 1) * .5 * rim)[..., None]
        out = Image.fromarray(np.clip(rgb, 0, 255).astype("uint8")).convert("RGBA")
        out.putalpha(m)
        if ink:
            line = Image.new("RGBA", m.size, INK + (255,))
            line.putalpha(m.filter(ImageFilter.MaxFilter(2 * max(1, int(self.ink * ink * .5)) + 1)))
            self.im.alpha_composite(line, (x0, y0))
        self.im.alpha_composite(out, (x0, y0))

    def poly(self, pts, col, top=1.12, bot=.78, holes=(), **kw):
        """Flat plate, a little lighter above than below."""
        m, x0, y0 = self._mask([pts], holes)
        ys = [self.px(p)[1] - y0 for p in pts]
        t = np.clip((np.arange(m.height) - min(ys)) / max(1, max(ys) - min(ys)), 0, 1)
        self.put(m, x0, y0, col, np.repeat((top + (bot - top) * t)[:, None], m.width, 1), **kw)

    def body(self, pts, col, lo=.42, hi=1.22, holes=(), **kw):
        """Rounded body lying along x: shaded across its height in every column."""
        m, x0, y0 = self._mask([pts], holes)
        a = np.asarray(self._mask([pts])[0]) > 100
        n = np.arange(a.shape[0])[:, None]
        some = a.any(0)
        top, end = np.where(some, a.argmax(0), 0), np.where(some, a.shape[0] - a[::-1].argmax(0), 1)
        self.put(m, x0, y0, col, roll((n - top) / np.maximum(1, end - top), lo, hi), **kw)

    def tube(self, p, q, r, r2=None, col=GREY, lo=.4, hi=1.5, **kw):
        """Cylinder or cone from p to q."""
        r2 = r if r2 is None else r2
        dx, dy = q[0] - p[0], q[1] - p[1]
        n = max(1e-6, hypot(dx, dy))
        nx, ny = -dy / n, dx / n
        if ny < 0 or (ny == 0 and nx < 0):
            nx, ny = -nx, -ny                   # the normal points down, away from the light
        m, x0, y0 = self._mask([[(p[0] - nx * r, p[1] - ny * r), (q[0] - nx * r2, q[1] - ny * r2),
                                 (q[0] + nx * r2, q[1] + ny * r2), (p[0] + nx * r, p[1] + ny * r)]])
        yy, xx = np.mgrid[y0:y0 + m.height, x0:x0 + m.width]
        xx, yy = xx / self.k + self.x0 - p[0], yy / self.k + self.y0 - p[1]
        t = np.clip((xx * dx + yy * dy) / n ** 2, 0, 1)
        v = (xx * nx + yy * ny) / (r + (r2 - r) * t) / 2 + .5
        self.put(m, x0, y0, col, roll(v, lo, hi), **kw)

    def disc(self, cx, cy, r, col, ry=None, top=1.2, bot=.7, **kw):
        self.poly(oval(cx, cy, r, ry), col, top, bot, **kw)

    def line(self, pts, w, col=INK, alpha=255):
        """w in the unit's measure."""
        d = self.im if alpha == 255 else Image.new("RGBA", self.im.size)
        ImageDraw.Draw(d).line([self.px(p) for p in pts], fill=tuple(map(int, col)) + (alpha,),
                               width=max(1, round(w * self.k)), joint="curve")
        if alpha != 255:
            self.im.alpha_composite(d)

    def seam(self, pts, w=None):
        """Joint of two plates: dark line with a lit lower lip."""
        o = 1.1 * SS / self.k
        self.line([(x + o, y + o) for x, y in pts], 1.1 * SS / self.k, (255, 255, 255), 60)
        self.line(pts, w or 1.3 * SS / self.k, INK, 190)

    def bolts(self, a, b, n, r=None):
        r = r or 1.7 * SS / self.k
        layer = Image.new("RGBA", self.im.size)
        d = ImageDraw.Draw(layer)
        for i in range(n):
            t = i / max(1, n - 1)
            x, y = self.px((a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t))
            q = r * self.k
            d.ellipse((x - q, y - q + 1, x + q + 1, y + q + 2), fill=(15, 16, 20, 170))
            d.ellipse((x - q, y - q, x + q - 1, y + q - 1), fill=(255, 255, 255, 75))
        self.im.alpha_composite(layer)

    def dark(self, pts, strength=.45, blur=4):
        """Shadow that one part throws on what is already drawn."""
        m = Image.new("L", self.im.size)
        ImageDraw.Draw(m).polygon([self.px(p) for p in pts], fill=int(255 * strength))
        m = ImageChops.multiply(m.filter(ImageFilter.GaussianBlur(blur * SS)), self.im.getchannel("A"))
        s = Image.new("RGBA", self.im.size, (10, 11, 16, 0))
        s.putalpha(m)
        self.im.alpha_composite(s)

    def done(self):
        im = halved(self.im, self.room)
        a = im.getchannel("A").point(lambda v: 0 if v < 10 else v)
        im.putalpha(a)
        return trimmed(im)


class Laid:
    """Mixed into a kit by laid()."""

    def tube(self, p, q, *a, **kw):
        super().tube(self.turn(*p), self.turn(*q), *a, **kw)

    def poly(self, pts, *a, **kw):
        super().poly([self.turn(*p) for p in pts], *a, **kw)

    def line(self, pts, *a, **kw):
        super().line([self.turn(*p) for p in pts], *a, **kw)

    def bolts(self, a, b, *n, **kw):
        super().bolts(self.turn(*a), self.turn(*b), *n, **kw)


def laid(k, x, y):
    """The kit for the parts that rise with the barrel; they turn about the trunnion (x, y) in the flat measure."""
    if not LAY["deg"]:
        return k
    t = copy.copy(k)                            # paints on the same picture
    t.__class__ = type("Laid", (Laid, type(k)), {})
    t.turn = about(x, y, 0)
    return t


def roll(v, lo, hi):
    """Brightness round a cylinder, v = 0 at the upper and 1 at the lower edge; a little light from below."""
    s = np.clip(2 * np.asarray(v, float) - 1, -1, 1)
    light = np.clip(.52 * np.sqrt(1 - s * s) - .85 * s, 0, 1)
    return lo + (hi - lo) * light ** .8 + .10 * np.clip(s - .75, 0, 1) * 4 * lo


# ---------------------------------------------------------------- parts of guns

def handwheel(k, cx, cy, r, col=GREY_L):
    w = r * .2
    k.poly(oval(cx, cy, r), col, holes=[oval(cx, cy, r - w)], ink=.8)
    for i in range(5):
        a = i * 2 * pi / 5 + .4
        k.tube((cx, cy), (cx + (r - w) * cos(a), cy + (r - w) * sin(a)), r * .07, col=col, rim=0, ink=.5)
    k.disc(cx, cy, r * .24, col)


def flak36():
    """8.8 cm FlaK 36 on its cross mount, wheels off. 200 units = 1 m: tube L/56 = 4.93 m, muzzle at x 40."""
    k = Kit((20, 170, 1405, 745), 1200 / 1345, 610)
    # far outrigger, only its raised end shows
    k.poly([(770, 545), (838, 545), (850, 590), (760, 590)], GREY_D, .7, .5)
    # front and rear beams of the cross
    k.poly([(238, 588), (470, 584), (700, 572), (700, 622), (470, 618), (238, 612)], GREY, 1.2, .62)
    k.poly([(238, 584), (470, 578), (700, 566), (700, 575), (470, 588), (238, 592)], GREY_L, 1.15, 1)
    k.poly([(890, 572), (1240, 580), (1240, 606), (890, 622)], GREY, 1.2, .62)
    k.poly([(890, 566), (1240, 574), (1240, 582), (890, 576)], GREY_L, 1.15, 1)
    k.bolts((500, 592), (690, 584), 9)
    k.bolts((915, 590), (1190, 592), 12)
    # front end: tow frame, jack and foot
    k.tube((195, 583), (480, 578), 8, col=GREY)
    k.tube((198, 583), (236, 583), 12, col=GREY_D)
    for x in (262, 296, 330):
        k.tube((x, 596), (x, 626), 9, col=GREY_D)
    k.tube((358, 626), (358, 556), 13, col=GREY)
    k.tube((328, 560), (392, 560), 6, col=STEEL)
    k.tube((342, 548), (374, 548), 8, col=GREY_L)
    k.tube((450, 600), (610, 592), 10, col=GREY_D)
    k.tube((462, 588), (462, 620), 14, col=GREY_D)
    k.tube((604, 586), (612, 622), 6, col=GREY_D)
    k.poly([(300, 636), (326, 622), (396, 622), (424, 636), (400, 642), (320, 642)], GREY, 1.1, .6)
    # rear end: spindle with its hand grips, tow hook, foot
    k.tube((1200, 554), (1200, 634), 11, col=GREY_D)
    k.tube((1240, 592), (1322, 592), 13, col=GREY)
    k.poly([(1316, 578), (1350, 574), (1384, 564), (1376, 580), (1344, 600), (1316, 606)], GREY, 1.15, .6)
    k.tube((1293, 640), (1293, 536), 12, col=GREY)
    k.tube((1258, 541), (1328, 541), 6, col=STEEL)
    k.tube((1276, 529), (1310, 529), 7, col=GREY_L)
    k.poly([(1240, 640), (1262, 628), (1326, 628), (1348, 638), (1326, 646), (1262, 646)], GREY, 1.1, .6)
    # pedestal: cone on the round base
    k.poly([(745, 566), (880, 566), (900, 588), (894, 628), (720, 628), (716, 588)], GREY_D, 1.1, .6)
    k.tube((812, 440), (812, 575), 50, 78, col=GREY)
    k.bolts((742, 568), (884, 568), 11, 4)
    # near outrigger comes towards us and ends in its round foot
    k.poly([(772, 590), (856, 590), (868, 700), (764, 700)], GREY, 1.18, .74)
    k.poly([(764, 700), (868, 700), (866, 716), (766, 716)], GREY_D, .9, .7)
    k.seam([(790, 598), (785, 694)])
    k.seam([(838, 598), (846, 694)])
    k.tube((815, 716), (815, 650), 15, col=GREY)
    k.disc(815, 650, 24, GREY_L, 9)
    k.disc(815, 716, 62, GREY, 15)
    k.disc(815, 710, 26, GREY_L, 8)
    # far wall of the cradle carriage and everything behind the shield
    k.poly([(750, 330), (940, 280), (965, 420), (890, 500), (760, 520)], GREY_D, .8, .5)
    # recuperator above, recoil cylinder below the tube
    b = laid(k, 938, 312)
    for x in (612, 632):
        b.tube((x, 246), (x + 24, 246), 11 if x == 612 else 17, col=GREY)
    b.tube((632, 243), (915, 243), 18, col=GREY)
    b.tube((915, 243), (948, 247), 17, 7, col=GREY)
    for x in (668, 706, 812, 842):
        b.tube((x - 6, 243), (x + 6, 243), 21, col=GREY_L)
    b.tube((800, 217), (822, 217), 6, col=GREY_D)
    b.tube((538, 354), (720, 354), 13, col=GREY)
    b.tube((545, 354), (602, 354), 15, col=GREY_L)
    b.tube((558, 384), (890, 384), 18, col=GREY)
    b.tube((566, 384), (574, 384), 20, col=GREY_L)
    # cradle under the tube, elevating arc
    b.poly([(620, 330), (1000, 330), (1000, 346), (620, 346)], GREY_D, 1, .7)
    b.poly(oval(925, 345, 105, 82, 20, 150) + oval(925, 345, 85, 62, 150, 20), GREY_L, 1.1, .7)
    # tube in its three steps, breech
    b.tube((40, 297), (330, 297), 14, 16, col=GREY)
    b.tube((330, 299), (590, 299), 20, 23, col=GREY)
    b.tube((590, 299), (960, 299), 24, col=GREY)
    b.tube((478, 298), (490, 298), 26, col=GREY_L)
    b.tube((330, 299), (342, 299), 22, col=GREY_L)
    b.tube((40, 297), (52, 297), 16, col=GREY_L)
    b.tube((668, 300), (678, 300), 28, col=GREY_L)
    b.poly([(955, 268), (1026, 268), (1028, 336), (955, 338)], GREY_D, 1.2, .7)
    b.seam([(990, 270), (990, 336)])
    # rammer and loading tray behind the breech
    b.tube((605, 274), (1040, 274), 6, col=GREY)
    b.tube((900, 277), (1188, 277), 9, col=GREY)
    b.tube((1174, 277), (1188, 277), 11, col=GREY_L)
    b.tube((1040, 306), (1170, 312), 7, col=GREY)
    b.tube((1010, 344), (1150, 344), 6, col=STEEL)
    b.tube((1010, 362), (1138, 362), 9, col=GREY)
    b.poly([(1130, 340), (1152, 340), (1134, 372), (1112, 372)], GREY, 1.1, .7)
    for x in (1052, 1072, 1124):
        b.tube((x, 304), (x, 370), 5, col=GREY_D)
    b.tube((1107, 372), (1107, 416), 3, col=STEEL, ink=.6)
    # near side wall of the carriage with the trunnion, sighting gear box
    k.poly(curve([(750, 368), (800, 336), (860, 312), (930, 290)]) + curve([(930, 290), (958, 296), (960, 322), (938, 342)])
           + curve([(938, 342), (902, 372), (884, 420), (872, 470)]) + [(850, 520), (800, 500), (752, 470)], GREY, 1.25, .72)
    k.line(curve([(758, 378), (806, 348), (864, 324), (930, 303)]), 2, GREY_L)
    k.disc(938, 312, 17, GREY_L)
    k.disc(938, 312, 7, GREY_D)
    k.disc(824, 296, 14, GREY_L)
    k.disc(824, 296, 6, GREY_D)
    k.tube((962, 334), (974, 384), 8, col=GREY)
    k.disc(972, 384, 11, GREY_L)
    k.poly([(778, 406), (842, 406), (842, 520), (822, 522), (778, 468)], GREY_L, 1.12, .8)
    k.poly([(786, 414), (806, 414), (806, 456), (786, 456)], GREY, 1, .85)
    k.seam([(778, 462), (842, 462)])
    k.poly([(842, 492), (892, 492), (890, 534), (842, 534)], GREY, 1.1, .7)
    k.tube((850, 372), (850, 500), 9, col=GREY_D)
    k.disc(850, 376, 14, GREY)
    k.bolts((764, 398), (836, 398), 6, 4)
    handwheel(k, 905, 446, 29)
    handwheel(k, 868, 560, 22)
    handwheel(k, 722, 594, 25)
    # shield seen from the side: swept wing plate and the edge of the front plate
    k.dark([(742, 225), (770, 250), (775, 560), (742, 566)], .5, 5)
    k.poly([(733, 210), (742, 212), (743, 565), (632, 565)], GREY, 1.22, .92)
    k.poly([(728, 208), (736, 208), (640, 565), (630, 565)], GREY_L, 1.15, 1)
    k.bolts((736, 250), (736, 545), 12, 3)
    k.bolts((655, 552), (735, 552), 6, 3)
    k.seam([(676, 440), (742, 440)])
    return k.done(), 6.72


def tyred(k, x, y, r, col, rim=.62, lugs=34, hub=.2, holes=0, far=False):
    """Rubber tyred disc wheel; the far one is only seen as a dark shape."""
    if far:
        k.disc(x, y, r, (34, 34, 38), top=1.1, bot=.7)
        k.disc(x, y, r * rim, mix(col, INK, .45), top=1, bot=.7)
        return
    k.disc(x, y, r, RUBBER, top=1.35, bot=.75)
    for i in range(lugs):
        a = i * 2 * pi / lugs
        k.line([(x + r * .9 * cos(a), y + r * .9 * sin(a)), (x + r * .99 * cos(a + .06), y + r * .99 * sin(a + .06))],
               r * .035, (18, 18, 21))
    k.poly(oval(x, y, r * .86), (52, 52, 57), 1.3, .8, holes=[oval(x, y, r * rim)], ink=.3, rim=.4)
    k.disc(x, y, r * rim, col, top=1.0, bot=1.05)
    k.disc(x, y, r * rim * .86, mix(col, INK, .22), top=.8, bot=1.2, ink=.5)
    for i in range(holes):
        a = (i + .5) * 2 * pi / holes
        k.disc(x + r * rim * .62 * cos(a), y + r * rim * .62 * sin(a), r * .065, INK, rim=0, ink=0)
    k.disc(x, y, r * hub * 1.5, col, top=1.15, bot=.85, ink=.6)
    k.disc(x, y, r * hub, mix(col, (255, 255, 255), .12), ink=.6)
    for i in range(6):
        a = i * pi / 3
        k.disc(x + r * hub * 1.22 * cos(a), y + r * hub * 1.22 * sin(a), r * .022, INK, rim=0, ink=0)


def spade(k, x, y, s, col, lift=1.0):
    """Trail end: plate that digs in, hand grip above. s about the height of the plate."""
    k.poly([(x - s * .1, y - s * .55), (x + s * .35, y - s * .5), (x + s * .62, y + s * .35), (x + s * .5, y + s * .6),
            (x + s * .12, y + s * .5)], col, 1.15, .62)
    k.tube((x + s * .3, y - s * .3), (x + s * .46, y + s * .45), s * .07, col=mix(col, INK, .25), ink=.5)
    k.line(curve([(x - s * .5, y - s * .18), (x - s * .35, y - s * .95 * lift), (x + s * .1, y - s * .98 * lift),
                  (x + s * .22, y - s * .45)]), s * .15, INK)
    k.line(curve([(x - s * .5, y - s * .18), (x - s * .35, y - s * .95 * lift), (x + s * .1, y - s * .98 * lift),
                  (x + s * .22, y - s * .45)]), s * .08, mix(col, (255, 255, 255), .2))


def pak36():
    """3.7 cm PaK 36. Units are cm, ground 0, up negative: tube L/45 = 166, whole gun 340, shield 117 high,
    track 165, tyres 6.00-20 (86 across). Muzzle at x 0."""
    k = Kit((-6, -126, 366, 40), 1200 / 362, 575, 2.2)
    g, gd, gl = GREY, GREY_D, GREY_L
    # far leg, far wheel
    k.tube((120, -48), (318, -32), 5, 4.5, col=gd)
    spade(k, 318, -28, 24, gd)
    tyred(k, 106, -57, 43, g, far=True)
    # axle and lower carriage
    k.tube((92, -46), (120, -44), 12, col=gd)
    k.poly([(88, -74), (142, -72), (150, -46), (132, -34), (96, -36)], gd, 1.05, .6)
    # cradle and tube
    k.tube((66, -75), (158, -75), 5.4, col=gd)
    k.poly([(62, -80), (74, -80), (74, -68), (62, -70)], g)
    k.tube((0, -84), (58, -84), 2.6, 3.3, col=g)
    k.tube((58, -84), (150, -84), 4.7, col=g)
    k.tube((0, -84), (5, -84), 3.3, col=gl)
    k.tube((56, -84), (61, -84), 5.4, col=gl)
    # breech, sight and shoulder rest behind the shield
    k.poly([(146, -92), (167, -92), (168, -76), (146, -75)], g, 1.25, .75)
    k.poly([(160, -92), (164, -99), (168, -99), (167, -90)], STEEL)
    k.tube((130, -96), (152, -96), 2.6, col=gd)
    k.tube((134, -90), (134, -108), 2.4, col=gd)
    k.poly(curve([(150, -78), (166, -72), (172, -60), (164, -50), (152, -56)]), mix(WOOD, INK, .35), 1.1, .7)
    # near leg: tube with its bands and the lever strapped to it
    k.tube((118, -38), (206, -19), 6, col=g)
    k.tube((200, -21), (314, 6), 5, col=g)
    k.tube((150, -39), (262, -14), 1.6, col=STEEL, ink=.7)
    for x in (152, 203, 258):
        y = -38 + (x - 118) * .222
        k.tube((x - 2.5, y - .4), (x + 2.5, y + .5), 7.2, col=gl)
    spade(k, 318, 13, 28, g)
    k.poly([(300, -4), (318, 0), (322, 14), (306, 12)], gl, 1.1, .8)
    # traverse and elevation wheels, crew seat plate
    k.poly(curve([(146, -58), (166, -60), (182, -42), (176, -26), (158, -28)], closed=True), g, 1.15, .85)
    k.line([(158, -50), (170, -34)], 1.6, gd)
    k.line([(170, -50), (158, -34)], 1.6, gd)
    handwheel(k, 141, -66, 9)
    handwheel(k, 148, -48, 9)
    # shield: raked plate seen on edge, its wing bent back towards us
    k.dark([(84, -36), (136, -112), (146, -108), (110, -34)], .5, 5)
    k.poly([(76, -34), (81, -34), (133, -117), (127, -117)], gl, 1.2, 1)
    k.poly([(80, -34), (132, -117), (146, -112), (148, -99), (134, -76), (124, -72), (103, -34)], g, 1.28, .88)
    k.seam([(100, -66), (125, -72)])
    k.bolts((86, -38), (133, -112), 11)
    k.bolts((108, -40), (142, -96), 7)
    k.poly([(119, -98), (128, -100), (133, -108), (125, -108)], gd, .8, .7, ink=.5)
    tyred(k, 106, -30, 43, g)
    k.tube((98, -30), (106, -30), 4, col=gl, ink=.6)
    return k.done(), 3.4


def spoked(k, x, y, r, col, tyre=.09, spokes=12, wide=.1, hub=.15, far=False, rim=.10, taper=.7, tcol=STEEL):
    """Wheel with separate spokes; one sees through between them."""
    if far:
        col = mix(col, INK, .4)
    for i in range(spokes):
        a = (i + .5) * 2 * pi / spokes
        k.tube((x + r * hub * cos(a), y + r * hub * sin(a)), (x + r * (1 - tyre - rim / 2) * cos(a), y + r * (1 - tyre - rim / 2) * sin(a)),
               r * wide / 2, r * wide / 2 * taper, col=col, rim=.6, ink=.7)
    k.poly(oval(x, y, r * (1 - tyre)), col, 1.2, .75, holes=[oval(x, y, r * (1 - tyre - rim))], ink=.8)
    k.poly(oval(x, y, r), mix(tcol, INK, .4 if far else 0), 1.2, .7, holes=[oval(x, y, r * (1 - tyre))], ink=.8)
    k.disc(x, y, r * hub * 1.45, col, top=1.1, bot=.8)
    k.disc(x, y, r * hub, mix(col, (255, 255, 255), .1))
    k.disc(x, y, r * hub * .5, mix(col, INK, .2), ink=.6)


def lefh18():
    """10.5 cm leFH 18. cm, ground 0: tube L/28 = 294, length 610, height 188, track 198, light alloy wheels
    of 130 with six broad spokes. Cylinders and shield placed by eye, compared with photographs. Muzzle at x 0."""
    k = Kit((-8, -198, 640, 52), 1200 / 640, 594, 2.2)
    g, gd, gl = GREY, GREY_D, GREY_L
    ax = 238
    # far leg and wheel
    k.poly([(ax + 30, -88), (590, -48), (592, -30), (ax + 30, -58)], gd, 1.05, .6)
    spade(k, 592, -40, 40, gd)
    k.disc(ax, -82, 65, (30, 33, 41), top=1, bot=.8)
    spoked(k, ax, -82, 65, g, far=True, spokes=6, wide=.34, taper=.45)
    # lower carriage
    k.poly([(ax - 32, -112), (ax + 62, -108), (ax + 74, -74), (ax + 40, -44), (ax - 30, -48)], gd, 1.05, .55)
    # recoil cylinder in the cradle, tube, recuperator above
    b = laid(k, ax + 14, -118)
    b.tube((78, -106), (ax + 80, -106), 9.5, col=gd)
    b.tube((78, -106), (92, -106), 11, col=g)
    b.poly([(98, -117), (ax + 84, -117), (ax + 84, -110), (98, -110)], g, 1.1, .8)
    b.tube((0, -125), (108, -125), 6.4, 7, col=g)
    b.tube((106, -125), (300, -125), 9, col=g)
    b.tube((0, -125), (9, -125), 8, col=gl)
    b.tube((104, -125), (110, -125), 9.6, col=gl)
    b.tube((114, -145), (ax + 34, -145), 6.2, col=g)
    b.tube((114, -145), (124, -145), 7.2, col=gl)
    for x in (140, 190):
        b.poly([(x, -152), (x + 6, -152), (x + 6, -98), (x, -98)], gl, 1.15, .75)
    # breech ring, sight and gear behind the shield
    b.poly([(280, -140), (318, -140), (320, -110), (280, -108)], g, 1.25, .7)
    b.seam([(300, -139), (300, -110)])
    k.poly([(ax + 8, -160), (ax + 40, -152), (ax + 52, -128), (ax + 48, -100), (ax + 10, -100)], gd, 1, .7)
    k.tube((ax + 44, -148), (ax + 44, -176), 3, col=STEEL)
    k.poly([(ax + 38, -178), (ax + 52, -178), (ax + 52, -170), (ax + 38, -170)], gl)
    handwheel(k, ax + 66, -104, 13)
    # near leg: riveted box girder with its tools
    k.poly([(ax + 26, -72), (ax + 90, -58), (588, 6), (586, 28), (ax + 80, -20), (ax + 26, -34)], g, 1.15, .7)
    k.poly([(ax + 26, -78), (ax + 90, -64), (588, -1), (588, 7), (ax + 90, -56), (ax + 26, -70)], gl, 1.15, 1)
    k.bolts((ax + 96, -48), (574, 12), 22)
    k.bolts((ax + 96, -24), (574, 22), 22)
    k.tube((ax + 118, -46), (520, -7), 2.6, col=WOOD, ink=.8)
    for x in (ax + 140, 500):
        y = -68 + (x - ax - 90) * .127 + 12
        k.poly([(x, y - 6), (x + 8, y - 5), (x + 8, y + 14), (x, y + 13)], gl, 1.1, .8, ink=.7)
    k.poly([(556, -26), (590, -22), (604, 6), (600, 30), (572, 24)], g, 1.15, .75)
    spade(k, 590, 20, 48, g, .9)
    handwheel(k, ax + 58, -78, 14)
    # shield: narrow front plate raked back, upper wing turned further back
    k.dark([(ax - 40, -60), (ax - 4, -186), (ax + 14, -180), (ax - 6, -60)], .5, 6)
    k.poly([(ax - 66, -62), (ax - 58, -62), (ax - 20, -150), (ax + 6, -190), (ax, -192), (ax - 30, -152)], gl, 1.2, 1)
    k.poly([(ax - 58, -60), (ax - 21, -150), (ax + 5, -190), (ax + 30, -180), (ax + 34, -158), (ax + 14, -140), (ax + 2, -112),
            (ax - 14, -60)], g, 1.3, .85)
    k.seam([(ax - 21, -150), (ax + 24, -149)])
    k.bolts((ax - 52, -70), (ax - 20, -146), 9)
    k.bolts((ax - 14, -156), (ax + 6, -184), 5)
    # near wheel
    k.disc(ax, -49, 61, (33, 37, 46), top=.8, bot=1.1, tex=.6)
    spoked(k, ax, -49, 65, gl, spokes=6, wide=.36, taper=.42, tyre=.075, rim=.09)
    for i in range(6):
        a = i * pi / 3
        k.disc(ax + 33 * cos(a), -49 + 33 * sin(a), 3.4, INK, rim=0, ink=0)
    k.bolts((ax - 5, -49), (ax + 5, -49), 2)
    return k.done(), 6.2


def about(cx, cy, deg):
    """Turns points about the trunnion, positive raises the muzzle."""
    deg += LAY["deg"]
    c, s = cos(pi * deg / 180), sin(pi * deg / 180)
    return lambda x, y: (cx + (x - cx) * c - (y - cy) * s, cy + (x - cx) * s + (y - cy) * c)


def gun75():
    """75 mm field gun, drawn as the mle 1897. Units: 316 = 1 m, from the US right side elevation of the M1897
    carriage with its scale; wheels 133 cm, whole gun 4.43 m. Muzzle at x 30, ground 530; the near wheel stands
    half a track nearer to us and so 40 lower, the far one 40 higher."""
    k = Kit((20, 78, 1445, 590), 1200 / 1420, 605)
    g, gd, gl = OLIVE, OLIVE_D, OLIVE_L
    wood = mix(OLIVE, WOOD, .3)
    spoked(k, 603, 283, 207, wood, far=True, wide=.085, tyre=.05, rim=.085)
    # axle, trail root and box trail down to the spade
    k.tube((560, 322), (650, 322), 26, col=gd)
    k.poly([(574, 268), (660, 262), (700, 322), (1000, 396), (1260, 500), (1296, 512), (1284, 560), (1236, 556), (1040, 500),
            (800, 432), (700, 394), (590, 372)], g, 1.15, .68)
    k.poly([(690, 312), (1000, 388), (1262, 492), (1258, 504), (1000, 402), (690, 328)], gl, 1.15, 1)
    k.bolts((720, 340), (985, 408), 16)
    k.bolts((1000, 412), (1240, 508), 14)
    k.bolts((810, 420), (1030, 484), 12)
    k.poly([(664, 334), (742, 352), (742, 392), (664, 372)], gd, 1.1, .8)
    k.disc(703, 362, 13, gl)
    k.tube((830, 412), (1080, 486), 6, col=gd, ink=.7)
    k.poly([(1258, 502), (1312, 494), (1330, 516), (1318, 588), (1290, 588), (1276, 560)], g, 1.15, .6)
    k.tube((1310, 508), (1352, 506), 14, col=g)
    k.tube((1350, 507), (1428, 516), 8, 6, col=gd)
    k.line([(1218, 478), (1222, 462), (1290, 484), (1286, 500)], 7, INK)
    k.line([(1218, 478), (1222, 462), (1290, 484), (1286, 500)], 4, gl)
    # cradle, tube with its muzzle rollers, breech
    b = laid(k, 650, 248)
    b.poly([(302, 234), (816, 230), (816, 288), (308, 288)], g, 1.2, .62)
    b.poly([(302, 228), (816, 224), (816, 242), (302, 244)], gl, 1.15, .95)
    b.seam([(306, 262), (816, 260)])
    b.poly([(36, 230), (84, 230), (72, 252), (48, 252)], gd)
    b.disc(60, 246, 9, gl)
    b.tube((30, 213), (300, 213), 17, 21, col=g)
    b.tube((30, 213), (88, 213), 20, col=g)
    b.tube((298, 210), (560, 208), 24, 27, col=g)
    b.tube((558, 206), (880, 206), 27, 28, col=g)
    b.tube((30, 213), (38, 213), 21, col=gl)
    b.tube((296, 210), (304, 210), 26, col=gl)
    b.tube((874, 208), (890, 208), 26, col=STEEL)
    b.tube((888, 212), (906, 212), 10, col=STEEL)
    b.line([(898, 212), (900, 262)], 5, gd)
    b.disc(900, 272, 8, WOOD, 11)
    # rocker, sight, range gear
    k.poly([(706, 252), (744, 244), (752, 330), (716, 340)], g, 1.1, .75)
    k.disc(737, 243, 17, gl)
    k.disc(737, 243, 7, gd)
    k.disc(737, 274, 19, g)
    k.line([(737, 274), (722, 300), (706, 296)], 6, STEEL)
    k.tube((566, 186), (566, 150), 9, col=gd)
    k.poly([(552, 144), (584, 144), (584, 162), (552, 162)], gl)
    k.disc(577, 244, 17, gl)
    k.disc(577, 244, 7, gd)
    # shield, raked back, with its stay and hinged apron
    k.tube((634, 140), (644, 300), 5, col=gd, ink=.7)
    k.dark([(560, 400), (640, 96), (665, 100), (592, 400)], .45, 5)
    k.poly([(538, 404), (548, 404), (644, 86), (634, 84)], gl, 1.25, 1)
    k.poly([(548, 404), (644, 86), (664, 94), (572, 404)], g, 1.25, .85)
    k.bolts((556, 392), (650, 102), 14)
    k.poly([(532, 404), (542, 404), (542, 500), (532, 500)], g, 1.1, .7)
    spoked(k, 603, 363, 207, mix(wood, (255, 255, 255), .08), wide=.085, tyre=.05, rim=.085)
    return k.done(), 4.43


def howitzer155():
    """155 mm howitzer, drawn as the Schneider M1917/18. cm from the axle, ground 0: official left elevation with
    dimensions (wheel 135, tube 233), howitzer run out to its firing position and raised by 4 degrees."""
    k = Kit((-240, -232, 366, 40), 1200 / 606, 607)
    g, gd, gl = OLIVE, OLIVE_D, OLIVE_L
    wood = mix(OLIVE, WOOD, .3)
    R = about(-14, -147, 4)
    turn = lambda *p: [R(x, y) for x, y in p]
    spoked(k, 0, -81, 67, wood, far=True, wide=.11, tyre=.07, rim=.11, spokes=14)
    # cheeks and box trail
    k.poly([(-44, -152), (0, -158), (22, -112), (70, -88), (200, -50), (318, -24), (324, 4), (280, 6), (150, -28), (40, -50),
            (-30, -56)], g, 1.2, .62)
    k.poly([(56, -94), (200, -56), (316, -31), (316, -23), (200, -46), (52, -84)], gl, 1.15, 1)
    k.bolts((80, -76), (300, -18), 22)
    k.bolts((60, -50), (290, 0), 22)
    k.poly([(150, -72), (212, -56), (212, -46), (150, -61)], wood, 1.2, .8)
    k.tube((92, -58), (230, -18), 3, col=WOOD, ink=.8)
    k.tube((96, -46), (200, -16), 4.5, col=gd, ink=.8)
    k.disc(42, -64, 17, g)
    k.disc(42, -64, 10, gd)
    # spade, float and handles
    k.poly([(292, -34), (322, -40), (340, -20), (350, 22), (330, 34), (318, 6), (292, 4)], g, 1.2, .62)
    k.tube((316, -24), (358, -30), 5, col=gd)
    k.line([(282, -30), (284, -46), (318, -46), (318, -36)], 5, INK)
    k.line([(282, -30), (284, -46), (318, -46), (318, -36)], 2.8, gl)
    # sleigh with recoil cylinders, howitzer above it
    k.poly(turn((-168, -134), (118, -128), (112, -110), (60, -104), (-150, -104), (-156, -116)), g, 1.2, .6)
    k.poly(turn((-170, -139), (118, -134), (118, -128), (-168, -131)), gl, 1.15, 1)
    k.bolts(R(-146, -112), R(60, -110), 20)
    k.seam(turn((-160, -124), (110, -119)))
    k.poly(turn((-174, -138), (-164, -138), (-162, -122), (-172, -122)), gd)
    k.poly(turn((-120, -124), (-108, -124), (-108, -110), (-120, -110)), gl)
    k.tube(R(-203, -157), R(-74, -157), 12, 13.5, col=g)
    k.tube(R(-76, -157), R(20, -157), 17, 18, col=g)
    k.tube(R(-203, -157), R(-196, -157), 14, col=gl)
    k.tube(R(-80, -157), R(-73, -157), 18.4, col=gl)
    k.poly(turn((8, -180), (36, -180), (38, -132), (8, -132)), g, 1.25, .7)
    k.seam(turn((20, -180), (20, -132)))
    k.tube(R(36, -157), R(46, -157), 9, col=STEEL)
    k.line(turn((44, -157), (50, -142)), 3, STEEL)
    # shield raked back, sight hood
    k.dark([(-92, -46), (-34, -186), (-18, -186), (-60, -46)], .5, 5)
    k.poly([(-100, -44), (-94, -44), (-34, -190), (-40, -192)], gl, 1.25, 1)
    k.poly([(-94, -44), (-34, -190), (-20, -183), (-26, -160), (-68, -44)], g, 1.3, .85)
    k.bolts((-88, -52), (-36, -180), 13)
    k.poly([(-36, -190), (-10, -182), (-14, -164), (-32, -166)], gd, 1.1, .8)
    # trunnion and hand wheels
    k.poly(curve([(-30, -158), (-14, -164), (2, -156), (8, -112), (-34, -108)], closed=True), g, 1.2, .8)
    k.disc(-14, -147, 8, gl)
    k.disc(-14, -147, 3.5, gd)
    handwheel(k, 18, -118, 15, gl)
    k.line([(18, -118), (30, -112)], 3, STEEL)
    spoked(k, 0, -53, 67, mix(wood, (255, 255, 255), .08), wide=.11, tyre=.07, rim=.11, spokes=14)
    return k.done(), 5.6


def k18():
    """15 cm K 18. cm from the axle, ground 0: tube L/55 = 825 with the breech 80 behind the axle, box trail ends
    440 behind it (estimated, compared by eye with a side photograph), wheels about 162
    (scaled from the photograph) with ten broad spokes, every second one set back."""
    k = Kit((-770, -330, 470, 40), 1200 / 1240, 595)
    g, gd, gl = GREY, GREY_D, GREY_L
    R = about(-20, -178, 5)
    turn = lambda *p: [R(x, y) for x, y in p]
    spoked(k, 0, -115, 81, g, far=True, tyre=.2, wide=.2, tcol=RUBBER, rim=.1, spokes=10)
    k.poly(oval(0, -115, 93, None, 195, 345) + oval(0, -115, 85, None, 345, 195), gd)
    # box trail with platform steps, loading gear and spade
    k.poly([(-60, -150), (60, -146), (110, -112), (260, -78), (420, -44), (424, -10), (380, -4), (230, -22), (60, -48),
            (-56, -60)], g, 1.15, .6)
    k.poly([(70, -138), (110, -121), (260, -88), (420, -54), (420, -43), (260, -74), (100, -108)], gl, 1.15, 1)
    k.bolts((90, -98), (400, -34), 26)
    k.bolts((90, -52), (380, -14), 24)
    k.poly([(196, -118), (330, -88), (330, -78), (196, -106)], gd, 1.2, .9)
    for x in range(204, 330, 18):
        k.line([(x, -116 + (x - 196) * .224), (x, -106 + (x - 196) * .224)], 3, INK)
    k.poly([(130, -146), (186, -134), (186, -96), (130, -108)], g, 1.2, .75)
    k.seam([(158, -139), (158, -103)])
    k.poly([(252, -66), (300, -56), (300, -34), (252, -42)], gd, 1.1, .8)
    k.poly([(386, -66), (430, -58), (446, 0), (438, 26), (412, 22), (404, -10)], g, 1.15, .6)
    k.tube((420, -52), (456, -58), 7, col=gd)
    handwheel(k, 372, -74, 17)
    # cradle and brake cylinder below the tube
    k.tube(R(-260, -158), R(150, -158), 14, col=gd)
    k.tube(R(-268, -158), R(-240, -158), 17, col=g)
    k.poly(turn((-210, -176), (170, -176), (170, -160), (-210, -160)), g, 1.15, .75)
    # recuperator above
    k.tube(R(-192, -240), R(16, -240), 14.5, col=g)
    k.tube(R(-206, -240), R(-190, -240), 7, 13, col=gl)
    for x in (-184, -96, 4):
        k.tube(R(x - 5, -240), R(x + 5, -240), 17, col=gl)
    # tube in two steps, breech
    k.tube(R(-745, -197), R(-335, -197), 13, 16, col=g)
    k.tube(R(-335, -197), R(36, -197), 21, 24, col=g)
    k.tube(R(-745, -197), R(-732, -197), 15, col=gl)
    k.tube(R(-340, -197), R(-328, -197), 23, col=gl)
    k.poly(turn((28, -228), (78, -228), (84, -168), (28, -166)), g, 1.25, .65)
    k.seam(turn((54, -227), (54, -167)))
    k.tube(R(80, -197), R(96, -197), 14, col=STEEL)
    k.poly(turn((84, -182), (170, -182), (170, -174), (84, -174)), gl, 1.1, .8)
    # upper carriage cheek, balancing cylinder, sight and wheels
    k.poly(curve([(-52, -204), (-20, -214), (18, -206), (44, -150), (52, -104), (-54, -104), (-64, -150)], closed=True), g, 1.2, .72)
    k.bolts((-50, -118), (44, -118), 9)
    k.disc(-20, -178, 15, gl)
    k.disc(-20, -178, 7, gd)
    k.tube((-134, -104), (-66, -214), 15, col=g)
    k.tube((-140, -94), (-131, -109), 17, col=gl)
    k.tube((-72, -204), (-60, -224), 9, col=gd)
    k.poly([(30, -266), (52, -266), (52, -226), (30, -226)], gl, 1.2, .8)
    k.tube((41, -264), (41, -292), 4, col=STEEL)
    k.poly([(32, -296), (52, -296), (52, -284), (32, -284)], gl)
    handwheel(k, 62, -158, 22)
    handwheel(k, 90, -122, 16)
    # near wheel under its mudguard
    k.disc(0, -77, 68, (31, 35, 44), top=.8, bot=1.1)
    for i in range(5):
        a = i * 2 * pi / 5
        k.tube((8 * cos(a), -77 + 8 * sin(a)), (60 * cos(a), -77 + 60 * sin(a)), 9, 8, col=gd)
    spoked(k, 0, -77, 81, mix(g, (255, 255, 255), .1), tyre=.2, wide=.25, tcol=RUBBER, rim=.1, spokes=5, taper=.85)
    k.poly(oval(0, -77, 96, None, 196, 330) + oval(0, -77, 84, None, 330, 196), g, 1.3, .75)
    k.bolts((-75, -130), (-43, -158), 3)
    return k.done(), 12.0


# ---------------------------------------------------------------- parts of aircraft
# x runs from the nose; the coat is painted flat first (splinter, belly, cross) and then shaded with the body

G70, G71, B65 = (62, 76, 62), (98, 112, 78), (150, 176, 192)


def splinter(k, xs, ym, belly, a=G70, b=G71, under=B65, lean=.75, seed=3):
    """Two greens in straight-edged zones that change at xs (measured at height ym); below the line belly the
    pale blue. belly: points (x, y)."""
    yy, xx = np.mgrid[0:k.h, 0:k.w]
    xx, yy = xx / k.k + k.x0, yy / k.k + k.y0
    rng = np.random.default_rng(seed)
    n = np.zeros(xx.shape, int)
    for i, x in enumerate(xs):
        s = lean * (1 if i % 2 else -1) * rng.uniform(.6, 1.2)
        kink = rng.uniform(-.35, .5)
        n += xx > x + np.where(yy < ym, s, s * kink) * (yy - ym)
    rgb = np.where((n % 2 == 0)[..., None], a, b).astype(float)
    bx, by = zip(*belly)
    t = np.clip((yy - np.interp(xx, bx, by)) * k.k / (3 * SS) + .5, 0, 1)[..., None]
    return Image.fromarray((rgb * (1 - t) + np.array(under) * t).astype("uint8"))


def balkenkreuz(k, coat, x, y, s, flat=1.0, slant=0.0):
    """Black cross with white edges along its arms, half size s."""
    d = ImageDraw.Draw(coat)
    p = lambda u, v: k.px((x + u + slant * v, y + v * flat))
    for w, col in ((.52, (20, 20, 22)), (.47, (226, 228, 224)), (.25, (20, 20, 22))):
        for bar in (((-s, -s * w), (s, -s * w), (s, s * w), (-s, s * w)), ((-s * w, -s), (s * w, -s), (s * w, s), (-s * w, s))):
            d.polygon([p(*q) for q in bar], fill=col)


def propeller(k, x, y, r, w=None, strength=.75):
    """Turning blades seen edge on: a soft dark streak, thinning out to the tips."""
    w = w or r * .05
    X, Y = k.px((x, y))
    R, W = r * k.k, w * k.k
    y0, y1, x0, x1 = int(Y - R * 1.02), int(Y + R * 1.02), int(X - 3 * W), int(X + 3 * W)
    yy, xx = np.mgrid[max(0, y0):min(k.h, y1), max(0, x0):min(k.w, x1)]
    v = np.abs(yy - Y) / R
    a = np.exp(-((xx - X) / (W * (.55 + .45 * np.sin(np.clip(v, 0, 1) * pi)))) ** 2) * np.clip((1.02 - v) * 5, 0, 1) * (1 - .45 * v)
    im = np.zeros((*a.shape, 4), "uint8")
    im[..., :3] = (52, 54, 58)
    im[..., 3] = a * 255 * strength
    k.im.alpha_composite(Image.fromarray(im), (max(0, x0), max(0, y0)))


def glazing(k, pts, frame=G70, bars=(), heads=(), bar=None):
    """Glass over a dark cockpit: crew as dark shapes, reflections, then the frame bars."""
    bar = bar or 2.4 * SS / k.k
    m, x0, y0 = k._mask([pts])
    h, w = m.height, m.width
    yy, xx = np.mgrid[0:h, 0:w]
    t = yy / max(1, h - 1)
    sky = np.array((176, 200, 214))[None, None] * (1 - t[..., None]) + np.array((66, 84, 98))[None, None] * t[..., None]
    glint = (((xx + yy * .8) / (h * .62)) % 1.9 < .33)[..., None]
    layer = Image.fromarray(np.clip(sky + glint * 34, 0, 255).astype("uint8")).convert("RGBA")
    d = ImageDraw.Draw(layer, "RGBA")
    for x, y, r in heads:
        X, Y = k.px((x, y))
        X, Y, r = X - x0, Y - y0, r * k.k
        d.rounded_rectangle((X - r * 1.4, Y + r * .7, X + r * 1.5, Y + r * 5), r, fill=(40, 46, 50, 215))
        d.ellipse((X - r * .9, Y - r, X + r * .9, Y + r), fill=(40, 46, 50, 215))
    layer.putalpha(m)
    line = Image.new("RGBA", m.size, INK + (255,))
    line.putalpha(m.filter(ImageFilter.MaxFilter(2 * max(1, int(k.ink * .5)) + 1)))
    k.im.alpha_composite(line, (x0, y0))
    k.im.alpha_composite(layer, (x0, y0))
    lit = mix(frame, (255, 255, 255), .22)
    for b in list(bars) + [list(pts) + [pts[0]]]:
        k.line(b, bar * 1.5, mix(frame, INK, .6))
        k.line(b, bar, frame)
        k.line([(x - bar * .2, y - bar * .25) for x, y in b], bar * .35, lit)


def tailplane(k, x0, x1, y, t, coat=G70, under=B65):
    """Near half of the tailplane end on: leading edge at x0, green above, blue below."""
    k.dark([(x0, y), (x1, y), (x1 - (x1 - x0) * .1, y + t * 3.5), (x0 + (x1 - x0) * .2, y + t * 3)], .4, 4)
    top = curve([(x0, y), (x0 + (x1 - x0) * .12, y - t * .62), (x0 + (x1 - x0) * .45, y - t * .6), (x1, y)])
    low = curve([(x1, y), (x0 + (x1 - x0) * .5, y + t * .5), (x0 + (x1 - x0) * .1, y + t * .5), (x0, y)])
    k.poly(top + low, under, 1.05, .8)
    k.poly(top + [(x1, y + t * .05), (x0 + (x1 - x0) * .06, y)], coat, 1.35, 1.1, ink=0, rim=.7)


def bf109e():
    """Bf 109 E. Units of a side drawing (airwar.ru, bf109e-1), 1010 = 8.76 m; x is turned round (1200 - x)."""
    f = lambda *p: [(1200 - x, y) for x, y in p]
    k = Kit((135, 40, 1165, 410), 1200 / 1030, 109)
    g = G70
    coat = splinter(k, (235, 330, 440, 560, 700, 830, 930, 1040, 1110), 200,
                    f((1100, 214), (950, 236), (800, 262), (600, 240), (400, 214), (240, 196), (0, 188))[::1], seed=9)
    balkenkreuz(k, coat, 795, 196, 36)
    # tail wheel and antenna mast behind the body
    k.tube((1016, 212), (1038, 240), 5, col=GREY)
    k.disc(1042, 244, 16, RUBBER)
    k.disc(1042, 244, 7, GREY_L)
    k.tube((632, 134), (633, 76), 5, 2, col=g)
    k.line([(633, 78), (1043, 60)], .9, (60, 62, 64), 170)
    # fin and rudder
    rud = f((153, 63), (135, 58), (112, 59), (90, 66), (70, 85), (55, 115), (48, 150), (45, 180), (50, 187), (90, 198), (116, 206), (116, 95))
    k.poly(rud, coat, 1.15, .9)
    for y in (88, 113, 134, 155, 175):
        k.seam(f((114, y), (72 if y < 100 else 58, y)))
    k.poly(f((116, 206), (116, 95), (154, 64), (175, 92), (198, 130), (214, 151), (236, 160), (236, 214), (180, 214)), coat, 1.2, .8)
    # fuselage
    top = curve(f((1014, 193), (985, 180), (940, 173), (880, 165), (800, 157), (728, 152))) + \
        curve(f((556, 132), (450, 138), (350, 145), (232, 157), (180, 176), (118, 196)))
    low = curve(f((118, 204), (175, 219), (260, 236), (400, 261), (555, 285), (620, 294), (740, 297), (830, 296), (900, 294), (950, 287),
                  (990, 278), (1014, 264)))
    k.body(top + low, coat, lo=.58)
    k.seam(curve(f((116, 95), (116, 204))))
    for x, a, b in ((232, 158, 230), (296, 151, 243), (344, 146, 251), (398, 142, 260), (447, 138, 268), (503, 135, 277), (552, 134, 284),
                    (720, 153, 220), (785, 157, 218), (830, 161, 292), (920, 171, 226)):
        k.seam(f((x, a), (x, b)))
    k.seam(f((1012, 236), (832, 254)))
    k.seam(f((720, 180), (552, 180)))
    k.bolts(*f((790, 176), (1000, 196)), 14)
    # chin radiator, cowling guns, exhaust stubs, supercharger intake
    k.poly(curve(f((928, 284), (916, 299), (870, 301), (838, 295))) + f((845, 286), (920, 280)), B65, 1, .7)
    k.poly(f((926, 286), (931, 284), (920, 299), (914, 299)), INK, rim=0)
    k.poly(curve(f((952, 176), (930, 170), (880, 166))) + f((880, 172), (948, 181)), g, .8, .6, ink=.6)
    k.poly(f((958, 234), (850, 234), (850, 256), (958, 256)), mix(g, INK, .5), 1, .7, ink=.7)
    for x in range(856, 954, 17):
        k.tube(*f((x + 13, 243), (x - 1, 249)), 5.5, col=(104, 78, 62), ink=.7)
    k.poly(f((822, 200), (797, 200), (786, 206), (786, 224), (822, 226)), coat, 1.3, .8)
    k.poly(f((823, 201), (818, 201), (818, 225), (823, 225)), INK, rim=0, ink=.4)
    # canopy
    glazing(k, f((728, 153), (711, 137), (697, 131), (557, 131), (601, 180), (722, 180)), g,
            bars=[f((688, 131), (688, 180)), f((607, 131), (607, 180)), f((647, 132), (647, 180)), f((688, 146), (722, 165)), f((688, 142), (607, 142))],
            heads=[(1200 - 655, 150, 10)])
    # near wing with its dihedral: blue below, a lit rim of the upper side
    k.dark(f((840, 292), (800, 215), (700, 212), (600, 285)), .35, 5)
    wing = curve(f((616, 282), (648, 250), (672, 229), (710, 219), (752, 215), (782, 218), (799, 231), (814, 254), (828, 277), (832, 296)))
    k.poly(wing + f((770, 303), (690, 304)), B65, 1.12, .72)
    k.poly(wing + curve(f((832, 296), (822, 280), (806, 256), (792, 236), (776, 225), (745, 222), (708, 226), (676, 236), (650, 256), (622, 284))),
           G70, 1.5, 1.2, ink=0, rim=.5)
    k.seam(f((690, 300), (648, 254)))
    k.seam(f((792, 240), (686, 240)))
    k.seam(f((806, 262), (668, 264)))
    k.poly(f((632, 291), (705, 294), (698, 310), (658, 310)), B65, .95, .62)
    k.tube(*f((832, 268), (858, 266)), 3, col=STEEL)
    # tailplane with its strut
    k.tube(*f((184, 208), (158, 146)), 4, col=g)
    tailplane(k, 1200 - 199, 1200 - 96, 140, 13)
    # propeller and spinner
    propeller(k, 1200 - 1031, 228, 172)
    k.body(curve(f((1012, 265), (1040, 250), (1056, 238), (1057, 219), (1040, 203), (1012, 192))), g, lo=.5, hi=1.7)
    k.seam(f((1026, 197), (1026, 259)))
    return k.done(), 8.76


def ju87b(naval=False):
    """Ju 87 B/R; naval=True: Ju 87 C with arrester hook and catapult fittings. Units of a side drawing
    (airwar.ru, ju87b-1), 938 = 11.1 m; x turned round (1200 - x), y less 1700."""
    f = lambda *p: [(1200 - x, y - 1700) for x, y in p]
    k = Kit((120, 22, 1075, 425), 1200 / 955, 187 + naval)
    g = G70
    coat = splinter(k, (215, 330, 445, 580, 690, 790, 905, 985) if not naval else (190, 285, 400, 520, 640, 770, 860, 960), 190,
                    f((1100, 1930), (900, 1948), (800, 1940), (560, 1942), (300, 1930), (240, 1928), (0, 1922))[::1], seed=4 + naval)
    balkenkreuz(k, coat, 795, 208, 33)
    # antenna mast, tail wheel, rear gun, bomb with its swing cradle
    k.tube(*f((662, 1814), (662, 1732)), 3.4, 2, col=g)
    k.line(f((660, 1734), (243, 1756)), .9, (60, 62, 64), 170)
    k.tube(*f((222, 1945), (209, 1978)), 5, col=GREY)
    k.disc(*f((208, 1982))[0], 14, RUBBER)
    k.disc(*f((208, 1982))[0], 6, GREY_L)
    k.tube(*f((570, 1857), (502, 1857)), 2.4, col=(46, 48, 54))
    k.tube(*f((535, 1857), (515, 1857)), 3.6, col=(46, 48, 54))
    k.tube(*f((672, 1960), (684, 1996)), 3, col=B65)
    k.body(curve(f((842, 1994), (828, 1981), (795, 1977), (745, 1980), (700, 1990), (700, 2000), (745, 2010), (795, 2012), (828, 2008)),
                 closed=True), (76, 82, 76), lo=.45, hi=1.35)
    k.poly(f((722, 1986), (690, 1978), (690, 2012), (722, 2004)), (76, 82, 76), 1.1, .6)
    # fin with the square rudder
    k.poly(curve(f((192, 1752), (165, 1752), (147, 1760), (139, 1778), (136, 1850), (132, 1918))) + f((133, 1928), (187, 1946), (187, 1752)),
           coat, 1.18, .85)
    k.poly(f((187, 1948), (187, 1752), (234, 1750), (243, 1757), (265, 1795), (283, 1828), (298, 1858), (330, 1880), (330, 1948)), coat, 1.2, .82)
    for y in (1807, 1877):
        k.seam(f((180, y), (142, y)))
    # fuselage
    top = curve(f((1019, 1869), (1000, 1863), (950, 1857), (900, 1851), (850, 1844), (805, 1838))) + \
        curve(f((526, 1864), (470, 1871), (420, 1876), (370, 1880), (340, 1878), (312, 1868), (285, 1874), (187, 1890)))
    low = curve(f((187, 1945), (240, 1946), (300, 1950), (460, 1958), (570, 1961), (700, 1968), (840, 1966), (880, 1963), (912, 1968),
                  (988, 1949), (1019, 1934)))
    k.body(top + low, coat, lo=.55)
    for a, b, x in ((1916, 1950, 310), (1912, 1954, 380), (1876, 1910, 422), (1908, 1957, 460), (1872, 1906, 502), (1903, 1960, 540),
                    (1866, 1900, 586), (1838, 1864, 806), (1857, 1890, 938)):
        k.seam(f((x, a), (x, b)))
    k.seam(f((848, 1845), (875, 1962)))
    k.seam(f((860, 1897), (190, 1920)))
    k.seam(f((1018, 1889), (862, 1895)))
    k.bolts(*f((1010, 1892), (870, 1898)), 14)
    # cowling intake, exhausts, chin radiator with its flaps
    k.poly(curve(f((1000, 1868), (980, 1871), (955, 1870), (946, 1859))) + f((960, 1859), (1000, 1864)), g, .75, .55, ink=.6)
    k.poly(curve(f((1012, 1913), (1000, 1908), (905, 1910))) + f((905, 1921), (1000, 1920)), mix(g, INK, .5), 1, .7, ink=.7)
    for x in range(912, 1004, 17):
        k.tube(*f((x + 13, 1914), (x, 1917)), 4.6, col=(110, 84, 66), ink=.6)
    k.poly(f((912, 1927), (976, 1926), (988, 1931), (989, 1976)) + curve(f((989, 1976), (980, 1990), (945, 1994), (912, 1991))), B65, 1.15, .68)
    k.poly(f((991, 1934), (984, 1932), (982, 1988), (989, 1978)), INK, rim=0, ink=.5)
    for x in (938, 925):
        k.seam(f((x, 1946), (x, 1992)))
    k.seam(f((912, 1946), (938, 1946)))
    # long glasshouse
    glazing(k, f((805, 1838), (797, 1825), (784, 1814), (768, 1810), (655, 1812), (600, 1815)) + curve(f((600, 1815), (572, 1820), (556, 1836), (544, 1861)))
            + f((526, 1864), (770, 1868), (770, 1856)), g,
            bars=[f((768, 1810), (768, 1868)), f((726, 1811), (726, 1868)), f((688, 1811), (688, 1867)), f((655, 1812), (655, 1866)),
                  f((610, 1815), (610, 1865)), f((586, 1817), (586, 1865)), f((768, 1826), (655, 1828)), f((610, 1830), (560, 1832)),
                  f((726, 1868), (690, 1826))],
            heads=[(1200 - 742, 134, 9), (1200 - 630, 136, 9)])
    k.seam(f((770, 1869), (526, 1866)))
    # undercarriage: trousered leg and spatted wheel
    k.disc(*f((837, 2084))[0], 31, RUBBER)
    k.disc(*f((837, 2086))[0], 14, GREY)
    k.poly(f((767, 1968), (768, 1995), (773, 2038)) + curve(f((773, 2038), (750, 2047), (733, 2058), (750, 2067), (800, 2080), (850, 2085), (874, 2081),
           (880, 2058), (870, 2040), (850, 2028), (832, 2023))) + f((831, 1995), (832, 1968)), g, 1.12, .78)
    k.poly(f((767, 1968), (769, 2006), (831, 2000), (832, 1968)), g, .9, .75, ink=.4, rim=.4)
    k.seam(f((770, 2028), (832, 2023)))
    k.seam(f((806, 1975), (822, 2082)))
    k.dark(f((765, 1968), (834, 1968), (832, 1990), (767, 1996)), .5, 4)
    # near wing, cranked: the outer part rises again, with the separate flap behind its trailing edge
    k.dark(f((845, 1965), (812, 1880), (740, 1880), (600, 1975)), .35, 5)
    k.poly(f((565, 1955), (575, 1951), (592, 1953), (608, 1968), (596, 1977)), B65, 1, .7)
    k.poly(f((620, 1962), (650, 1930), (732, 1887), (750, 1890), (640, 1960)), g, 1.35, 1)
    wing = curve(f((616, 1984), (645, 1966), (700, 1922), (738, 1893), (765, 1884), (792, 1881), (808, 1887), (822, 1916), (834, 1942), (842, 1962)))
    k.poly(wing + f((800, 1974), (700, 1978)), B65, 1.14, .74)
    k.poly(wing + curve(f((842, 1962), (828, 1940), (815, 1914), (803, 1893), (788, 1888), (764, 1891), (742, 1900), (706, 1928), (652, 1970), (620, 1985))),
           g, 1.5, 1.2, ink=0, rim=.5)
    for a, b in (((816, 1914), (730, 1914)), ((826, 1936), (700, 1938)), ((834, 1956), (672, 1958)), ((764, 1892), (742, 1976))):
        k.seam(f(a, b))
    k.tube(*f((826, 1946), (846, 1945)), 3, col=STEEL)
    # small bombs under the outer wing
    k.body(curve(f((816, 1951), (806, 1945), (775, 1943), (752, 1948), (752, 1953), (775, 1959), (806, 1957)), closed=True), (90, 96, 88), hi=1.4)
    k.poly(f((762, 1946), (744, 1942), (744, 1960), (762, 1955)), (90, 96, 88), 1.1, .7)
    # tailplane carried by two struts
    for a, b in (((262, 1885), (258, 1939)), ((264, 1885), (277, 1937))):
        k.tube(*f(a, b), 2.6, col=g)
    tailplane(k, *(p[0] for p in f((281, 0), (188, 0))), 173, 17)
    if naval:
        k.tube(*f((392, 1954), (290, 1968)), 3.6, col=(58, 60, 64))
        k.line(curve(f((292, 1967), (280, 1969), (274, 1978), (281, 1986), (290, 1983))), 6, INK)
        k.line(curve(f((292, 1967), (280, 1969), (274, 1978), (281, 1986), (290, 1983))), 3.2, STEEL)
        k.poly(f((404, 1950), (380, 1950), (380, 1962), (404, 1962)), B65, 1, .7)
        k.poly(f((720, 1964), (700, 1964), (704, 1984), (716, 1984)), GREY, 1.1, .7)
    propeller(k, 1200 - 1031, 201, 141)
    k.body(curve(f((1019, 1935), (1045, 1926), (1063, 1914), (1070, 1901), (1063, 1888), (1045, 1877), (1019, 1868))), g, lo=.5, hi=1.7)
    k.seam(f((1047, 1878), (1047, 1925)))
    return k.done(), 11.0 if naval else 11.1


def bf110c():
    """Bf 110 C/D. Units of a side drawing (airwar.ru, bf110c-1), 1073 = 12.1 m; wheels drawn in."""
    k = Kit((92, 76, 1180, 384), 1200 / 1088, 110)
    g = G70
    coat = splinter(k, (165, 250, 330, 440, 560, 670, 780, 900, 985, 1075, 1120), 210,
                    ((0, 250), (110, 250), (220, 258), (600, 252), (840, 246), (1040, 238), (1061, 236), (1062, 400), (1200, 400)), seed=12)
    balkenkreuz(k, coat, 762, 228, 34)
    k.tube((419, 160), (418, 86), 4.5, 1.8, col=g)
    k.line([(419, 87), (1086, 142)], .9, (60, 62, 64), 170)
    k.tube((1068, 262), (1090, 290), 5, col=GREY)
    k.disc(1094, 294, 18, RUBBER)
    k.disc(1094, 294, 8, GREY_L)
    fin = [(1051, 228), (1056, 200), (1068, 170), (1085, 146), (1104, 136), (1122, 137), (1140, 151), (1153, 180), (1160, 232), (1150, 254), (1130, 262),
           (1090, 260), (1062, 255)]
    k.poly([(x - 3, y - 9) for x, y in curve(fin, closed=True)], G71, .7, .5)
    # rear gun, nose guns
    k.tube((540, 173), (592, 166), 2.2, col=(46, 48, 54))
    for y in (209, 214):
        k.tube((102, y), (150, y), 2.2, col=(46, 48, 54))
    k.tube((112, 252), (150, 254), 3, col=(46, 48, 54))
    top = curve([(102, 238), (110, 224), (130, 210), (160, 199), (200, 191), (251, 184)]) + curve([(548, 175), (700, 182), (840, 191), (960, 199), (1056, 206)])
    low = curve([(1090, 236), (1090, 262), (1000, 268), (840, 277), (700, 283), (600, 287), (400, 290), (220, 285), (170, 278), (130, 267), (110, 254), (102, 242)])
    k.body(top + low, coat, lo=.55)
    for x, a, b in ((599, 177, 286), (635, 179, 285), (681, 181, 283), (716, 184, 282), (759, 186, 280), (796, 188, 278), (838, 191, 276), (876, 194, 274),
                    (918, 197, 272), (956, 200, 270), (1001, 202, 267), (1035, 204, 265), (150, 204, 272)):
        k.seam([(x, a), (x, b)])
    k.seam([(106, 230), (222, 230)])
    # greenhouse canopy
    glazing(k, [(250, 185), (270, 164), (285, 160), (355, 157), (420, 156), (490, 158)] + curve([(490, 158), (520, 161), (538, 168), (551, 176)])
            + [(527, 197), (500, 199), (252, 196)], g,
            bars=[[(285, 160), (285, 197)], [(320, 158), (320, 197)], [(355, 157), (355, 198)], [(390, 157), (390, 198)], [(424, 157), (424, 199)],
                  [(451, 157), (451, 199)], [(478, 158), (478, 199)], [(285, 168), (490, 169)], [(482, 160), (500, 197)], [(508, 160), (527, 196)]],
            heads=[(338, 176, 8), (458, 177, 8)])
    k.seam([(240, 199), (520, 201)])
    # wing root fairing, nacelle
    k.poly(curve([(520, 232), (570, 244), (620, 258), (643, 272), (630, 281), (560, 288)]), B65, 1.1, .8)
    nac = curve([(219, 233), (250, 215), (290, 204), (330, 203), (380, 208), (440, 222), (500, 240)]) + \
        [(520, 300), (365, 318)] + curve([(330, 314), (300, 316), (275, 308), (268, 297), (250, 293), (219, 280)])
    k.dark([(x + 4, y + 8) for x, y in nac], .35, 6)
    ncoat = splinter(k, (300, 420), 250, ((0, 262), (240, 258), (360, 256), (600, 250)), seed=8)
    k.body(nac, ncoat, lo=.55)
    k.seam([(246, 217), (246, 292)])
    k.seam([(324, 203), (324, 262)])
    k.seam([(246, 254), (338, 254)])
    k.seam([(276, 298), (362, 300)])
    k.bolts((252, 249), (332, 249), 9)
    k.poly([(243, 262), (338, 260), (338, 274), (243, 276)], mix(g, INK, .5), 1, .7, ink=.6)
    for x in range(250, 330, 15):
        k.tube((x, 270), (x + 13, 262), 4.8, col=(112, 84, 64), ink=.6)
    k.poly([(228, 246), (238, 246), (238, 256), (228, 256)], INK, rim=0, ink=0)
    # radiator under the wing, wing with dihedral
    k.poly([(363, 300), (506, 302)] + curve([(506, 302), (520, 316), (524, 335)]) + [(365, 336)], B65, .98, .62)
    k.poly([(360, 302), (368, 302), (370, 336), (362, 336)], INK, rim=0, ink=.5)
    wing = curve([(363, 303), (374, 272), (388, 238), (402, 215), (440, 209), (500, 217), (548, 235), (587, 258)])
    k.dark([(x, y - 3) for x, y in wing], .4, 5)
    k.poly(wing + curve([(587, 258), (578, 274), (550, 298), (525, 311)]) + [(500, 304)], B65, 1.14, .76)
    k.poly(wing + curve([(587, 258), (546, 242), (498, 225), (442, 217), (410, 221), (396, 242), (382, 272), (370, 302)]), g, 1.5, 1.15, ink=0, rim=.5)
    for a, b in (((402, 231), (490, 231)), ((392, 248), (500, 250)), ((382, 268), (520, 270)), ((372, 288), (540, 290)), ((480, 224), (520, 300))):
        k.seam([a, b])
    k.poly([(442, 270), (452, 260), (530, 256), (534, 274), (456, 279)], B65, 1.1, .7, ink=.7)
    # tailplane root, near fin with rudder
    k.tube((1034, 208), (1062, 210), 5, col=g)
    k.dark([(x - 7, y + 3) for x, y in fin], .4, 4)
    k.poly(curve(fin, closed=True), coat, 1.2, .85)
    k.seam([(1096, 140), (1126, 162), (1123, 258)])
    for y in (178, 196, 212, 232):
        k.seam([(1126, y), (1154, y)])
    k.poly([(1154, 194), (1163, 197), (1165, 230), (1157, 232)], coat, 1.2, .9, ink=.7)
    propeller(k, 208, 252, 121)
    k.body(curve([(221, 279), (204, 275), (192, 265), (189, 255), (192, 245), (204, 236), (221, 232)]), g, lo=.5, hi=1.8)
    return k.done(), 12.1


def he111h(late=False):
    """He 111 H. Units of a side drawing (airwar.ru, he111h-1), 947 = 16.4 m; x turned round (1250 - x), wheels up."""
    f = lambda *p: [(1250 - x, y) for x, y in p]
    k = Kit((16 if late else 36, 10, 1018, 316), 1200 / 982, 111)
    g = G70
    coat = splinter(k, (215, 300, 390, 480, 570, 680, 770, 850, 925, 985), 170,
                    f((1250, 215), (1000, 215), (700, 212), (400, 192), (330, 186), (0, 184))[::1], seed=21)
    if late:                                    # H-10: later paint, 20 mm cannon in the nose
        coat = mottled(k, ((0, 176), (600, 174), (840, 160), (880, 90), (1200, 80)), G70, G71, B65, 22, 20, .5, xs=(215, 330, 450, 570, 690, 810, 920))
        k.tube((22, 189), (70, 184), 2.4, col=GUN)
    balkenkreuz(k, coat, 648, 177, 31)
    k.tube(*f((789, 122), (789, 74)), 3, 1.8, col=g)
    k.line(f((789, 75), (322, 18)), .9, (60, 62, 64), 170)
    k.tube(*f((365, 200), (348, 216)), 4, col=GREY)
    k.disc(*f((345, 220))[0], 13, RUBBER)
    k.disc(*f((345, 220))[0], 5.5, GREY_L)
    gun = (46, 48, 54)
    k.tube(*f((1190, 198), (1210, 212)), 2, col=gun)
    k.tube(*f((850, 114), (810, 113)), 2, col=gun)
    k.tube(*f((712, 243), (684, 255)), 2, col=gun)
    k.tube(*f((845, 246), (868, 259)), 2, col=gun)
    # ventral gondola
    k.poly(f((850, 232), (846, 246), (828, 257), (726, 258), (714, 246), (702, 232)), B65, 1.1, .7)
    glazing(k, f((848, 236), (842, 248), (826, 256), (816, 256), (816, 236)), B65, bar=1.4)
    k.seam(f((790, 236), (790, 257)))
    # tail cone, fin and rudder
    fin = curve(f((255, 146), (258, 110), (266, 78), (282, 48), (302, 28), (324, 22), (348, 33), (372, 62), (390, 98), (399, 130), (404, 152)))
    k.poly(fin + f((404, 175), (314, 175), (290, 163)), coat, 1.2, .82)
    k.seam(f((315, 24), (315, 164)))
    for y in (65, 90, 115, 138):
        k.seam(f((312, y), (268, y)))
    top = curve(f((1187, 182), (1184, 172), (1170, 158), (1145, 144), (1110, 131), (1070, 124), (1010, 121), (920, 120))) + \
        curve(f((800, 121), (700, 126), (600, 134), (500, 142), (405, 152))) + curve(f((370, 158), (310, 165), (262, 173), (240, 180)))
    low = curve(f((240, 181), (280, 193), (330, 199), (400, 208), (500, 219), (600, 228), (700, 235), (850, 239), (1000, 238), (1100, 232), (1160, 212), (1184, 194)))
    k.body(top + low, coat, lo=.55)
    for x, a, b in ((420, 152, 208), (518, 142, 219), (626, 132, 229), (690, 128, 233), (792, 123, 160), (1028, 124, 175)):
        k.seam(f((x, a), (x, b)))
    k.seam(f((1025, 140), (626, 140)))
    k.seam(f((626, 172), (420, 180)))
    # side windows, dorsal position
    for x0, x1, a, b in ((776, 750, 149, 166), (1004, 978, 149, 166)):
        glazing(k, f((x1, a), (x0, a), (x0, b), (x1, b)), g, bar=1.5)
    glazing(k, f((922, 127), (905, 112), (880, 102), (852, 101), (835, 106), (826, 118), (832, 128)), g,
            bars=[f((852, 101), (848, 128)), f((884, 103), (890, 128))], heads=[(1250 - 866, 113, 6)], bar=1.7)
    # glazed nose, no step
    glazing(k, curve(f((1187, 182), (1184, 172), (1170, 158), (1145, 144), (1110, 131), (1070, 125), (1034, 124))) + f((1034, 162), (1082, 168), (1130, 175)) +
            curve(f((1130, 205), (1165, 208), (1184, 194))), g,
            bars=[f((1062, 124), (1062, 165)), f((1090, 127), (1090, 169)), f((1120, 134), (1120, 172)), f((1148, 145), (1148, 207)),
                  f((1168, 157), (1170, 206)), f((1034, 140), (1120, 146), (1184, 172)), f((1130, 176), (1187, 184))],
            heads=[(1250 - 1050, 148, 7), (1250 - 1106, 156, 7)], bar=1.8)
    k.poly(f((1030, 163), (1082, 169), (1134, 176), (1134, 212), (1030, 212)), g, 1.05, .8, ink=.6)
    # nacelle with radiator
    nac = curve(f((1152, 180), (1130, 176), (1080, 173), (1030, 176), (960, 190))) + f((930, 222), (1000, 236)) + \
        curve(f((1000, 236), (1068, 236), (1120, 236), (1145, 230), (1152, 222)))
    ncoat = splinter(k, (165,), 200, f((1250, 208), (900, 214))[::1], seed=2)
    k.dark([(x + 3, y + 6) for x, y in nac], .35, 5)
    k.body(nac, ncoat, lo=.55)
    k.poly(f((1072, 233), (1070, 252), (1055, 259), (1030, 257), (1026, 233)), B65, 1, .66)
    k.poly(f((1074, 233), (1069, 233), (1067, 253), (1071, 253)), INK, rim=0, ink=.5)
    k.poly(f((1146, 200), (1060, 203), (1060, 214), (1146, 211)), mix(g, INK, .5), 1, .7, ink=.6)
    for x in range(1068, 1140, 13):
        k.tube(*f((x + 10, 205), (x, 208)), 3.7, col=(112, 84, 64), ink=.5)
    k.seam(f((1076, 174), (1076, 234)))
    k.seam(f((1108, 176), (1108, 234)))
    # wing root fillet and the big elliptical wing with its dihedral
    k.poly(curve(f((800, 178), (740, 190), (700, 201), (740, 211), (800, 220))), B65, 1.1, .8)
    wing = curve(f((1052, 202), (1030, 185), (1000, 166), (960, 149), (920, 141), (880, 140), (840, 145), (812, 154), (799, 168), (790, 188), (782, 212)))
    under = curve(f((782, 212), (850, 224), (940, 226), (1010, 221), (1052, 208)))
    k.dark([(x + 2, y - 3) for x, y in wing] + under, .42, 6)
    k.poly(wing + under, B65, 1.14, .74)
    k.poly(wing + curve(f((782, 212), (796, 190), (806, 170), (818, 158), (844, 151), (880, 147), (918, 148), (956, 157), (994, 173), (1024, 191), (1046, 206))),
           g, 1.5, 1.15, ink=0, rim=.5)
    k.seam(curve(f((800, 176), (880, 168), (960, 172), (1008, 184))))
    k.seam(curve(f((792, 196), (880, 194), (960, 196), (1034, 202))))
    k.seam(f((880, 142), (910, 224)))
    k.seam(f((818, 156), (800, 214)))
    k.poly(f((1024, 225), (1024, 252), (1000, 264), (950, 260), (910, 246), (912, 226)), B65, .98, .64)
    k.seam(f((1022, 244), (924, 244)))
    # tailplane, propeller
    tailplane(k, *(p[0] for p in f((422, 0), (258, 0))), 183, 14, coat=G71)
    propeller(k, 1250 - 1163, 201, 100)
    k.body(curve(f((1152, 222), (1166, 218), (1178, 209), (1182, 201), (1178, 193), (1166, 184), (1152, 180))), g, lo=.5, hi=1.8)
    return k.done(), 17.1 if late else 16.9


def ju52(late=False):
    """Ju 52/3m. Units of a side drawing (airwar.ru, ju52-3), 763 = 18.9 m; x turned round (1200 - x), y less 1100.
    Corrugated skin, three radials, fixed wheels."""
    f = lambda *p: [(1200 - x, y - 1100) for x, y in p]
    k = Kit((206, 76, 988, 356), 1200 / 782, 52)
    g = G70
    coat = splinter(k, (300, 380, 470, 555, 640, 725, 800, 865, 935), 200,
                    f((1200, 1342), (900, 1342), (640, 1345), (500, 1330), (300, 1303), (0, 1303))[::1], seed=31, lean=.6)
    if late:                                    # g9e: later paint, gun position over the cockpit
        coat = mottled(k, ((0, 214), (640, 214), (860, 200), (900, 130), (1200, 120)), G70, G71, B65, 32, 17, .5, xs=(300, 400, 500, 600, 700, 800, 900))
        k.tube((350, 160), (322, 154), 1.5, col=GUN, ink=.7)
        k.poly(curve([(334, 172), (338, 161), (350, 157), (364, 161), (370, 168)]), G70, 1.3, .9, ink=.7)
    balkenkreuz(k, coat, 712, 207, 24)
    # corrugation: fine lines along the skin
    d = ImageDraw.Draw(coat, "RGBA")
    for y in np.arange(82, 285, 2.6):
        X0, Y = k.px((0, y))
        d.line((0, Y, k.w, Y), fill=(0, 0, 0, 38), width=2)
        d.line((0, Y + 2, k.w, Y + 2), fill=(255, 255, 255, 22), width=2)
    k.tube(*f((837, 1268), (837, 1220)), 2.8, 1.8, col=g)
    k.line(f((837, 1221), (300, 1192)), .8, (60, 62, 64), 170)
    ring = f((818, 1251))[0]
    k.line(oval(*ring, 11), 2.6, INK)
    k.line(oval(*ring, 11), 1.3, GREY_L)
    k.tube(*f((818, 1264), (818, 1270)), 1.6, col=GREY)
    # far wheel, tail wheel, dorsal gun
    k.disc(*f((800, 1408))[0], 24, (32, 32, 36), top=1.1, bot=.8)
    k.tube(*f((285, 1312), (272, 1322)), 3.4, col=GREY)
    k.disc(*f((268, 1326))[0], 9, RUBBER)
    k.disc(*f((268, 1326))[0], 4, GREY_L)
    k.tube(*f((512, 1271), (484, 1261)), 1.5, col=(46, 48, 54), ink=.7)
    k.poly(f((526, 1272), (520, 1264), (506, 1264), (500, 1274)), g, 1.2, .9, ink=.7)
    # fin, square rudder
    k.poly(curve(f((250, 1188), (236, 1194), (226, 1210), (223, 1250), (222, 1292))) + curve(f((222, 1292), (228, 1302), (240, 1305))) +
           f((276, 1305), (276, 1188)), coat, 1.2, .85)
    k.poly(f((273, 1308), (273, 1188), (300, 1190), (346, 1274), (380, 1290), (300, 1312)), coat, 1.2, .85)
    for y in (1219, 1256):
        k.line(f((282, y), (268, y)), 1.6, INK)
    # nose engine: cowling ring behind which the fuselage starts
    top = f((944, 1300), (902, 1291)) + f((898, 1290), (888, 1275), (846, 1267)) + curve(f((800, 1263), (740, 1262), (640, 1265), (500, 1270), (346, 1274), (270, 1278)))
    low = f((270, 1306), (290, 1322), (450, 1346), (600, 1370), (700, 1378), (800, 1378), (850, 1372), (900, 1362), (944, 1342))
    k.body(top + low, coat, lo=.55)
    k.seam(f((842, 1292), (276, 1292)))
    for x, a, b in ((842, 1268, 1372), (900, 1292, 1360), (368, 1275, 1332)):
        k.seam(f((x, a), (x, b)))
    # cockpit, cabin windows, door
    glazing(k, f((897, 1290), (888, 1275), (868, 1271), (853, 1270), (856, 1284), (874, 1295)), g,
            bars=[f((880, 1274), (888, 1293)), f((866, 1271), (874, 1294)), f((856, 1282), (892, 1284))], heads=[(1200 - 868, 180, 4)], bar=1.4)
    for x in (832, 796, 760, 724, 688, 651):
        glazing(k, f((x, 1295), (x - 23, 1295), (x - 23, 1309), (x, 1309)), g, bar=1.3)
    k.poly(f((622, 1294), (586, 1294), (586, 1346), (622, 1346)), coat, 1.15, .85, ink=.5)
    glazing(k, f((616, 1297), (592, 1297), (592, 1311), (616, 1311)), g, bar=1.2)
    k.disc(*f((567, 1304))[0], 3.6, INK, rim=0)
    # exhaust pipe of the nose engine, tailplane with strut
    k.tube(*f((945, 1340), (912, 1350)), 3, col=(104, 80, 62))
    k.tube(*f((348, 1290), (348, 1322)), 1.6, col=g)
    tailplane(k, *(p[0] for p in f((368, 0), (262, 0))), 185, 10)
    # nose engine
    k.poly(f((952, 1302), (944, 1306), (944, 1340), (952, 1344)), INK, rim=0)
    k.body(curve(f((968, 1298), (964, 1296), (950, 1298), (945, 1304))) + curve(f((945, 1340), (950, 1348), (964, 1350), (969, 1348))), (72, 78, 76), lo=.5, hi=1.7)
    k.seam(f((962, 1297), (962, 1349)))
    k.tube(*f((984, 1322), (968, 1322)), 3.4, 6, col=STEEL)
    propeller(k, 1200 - 976, 222, 65)
    # undercarriage
    for a, b, r in (((772, 1376), (788, 1420), 3), ((740, 1376), (788, 1420), 2.4), ((795, 1372), (790, 1412), 5)):
        k.tube(*f(a, b), r, col=B65)
    c = f((788, 1420))[0]
    k.disc(*c, 26, RUBBER)
    k.disc(*c, 13, GREY_L, bot=.8)
    k.disc(*c, 5, GREY)
    # wing: thick root, near half rising towards us; double-wing flap along the trailing edge
    k.dark(f((830, 1360), (756, 1298), (690, 1298), (610, 1370), (700, 1382)), .4, 5)
    k.poly(f((618, 1370), (648, 1374), (716, 1312), (694, 1308)), B65, 1, .8)
    wing = f((650, 1373), (704, 1310), (712, 1305)) + curve(f((735, 1303), (756, 1305), (790, 1328), (815, 1340), (826, 1352), (818, 1364), (770, 1370)))
    k.poly(wing + f((740, 1376)), B65, 1.14, .74)
    k.poly(wing[:-6] + curve(f((820, 1352), (790, 1336), (752, 1312), (735, 1309))) + f((714, 1311), (660, 1373)), g, 1.5, 1.15, ink=0, rim=.5)
    for t in np.linspace(.12, .9, 9):
        a = mix((1200 - 712, 208), (1200 - 655, 272), t)
        b = mix((1200 - 752, 210), (1200 - 812, 262), t)
        k.line([a, b], .8, INK, 60)
    k.seam(f((744, 1308), (714, 1374)))
    # wing engine in its ring
    k.poly(f((845, 1328), (826, 1326), (796, 1330), (806, 1366), (845, 1372)), coat, 1.1, .75)
    k.body(curve(f((880, 1322), (874, 1320), (848, 1322), (843, 1328))) + curve(f((843, 1370), (850, 1377), (874, 1378), (881, 1376))), coat, lo=.5, hi=1.5)
    k.poly(f((882, 1322), (878, 1322), (878, 1376), (882, 1376)), INK, rim=0, ink=.5)
    for y in (1352, 1368):
        k.disc(*f((853, y))[0], 3, INK, rim=0, ink=0)
    k.tube(*f((896, 1349), (881, 1349)), 3.2, 6, col=STEEL)
    propeller(k, 1200 - 889, 249, 65)
    return k.done(), 18.9


def do17z():
    """Do 17 Z. Units of a side drawing (airwar.ru, do17z-1, y less 1500), 1025 = 15.8 m; wheels up."""
    f = lambda *p: [(x, y - 1500) for x, y in p]
    k = Kit((70, 48, 1126, 298), 1200 / 1056, 17)
    g = G70
    coat = splinter(k, (190, 300, 400, 500, 610, 730, 840, 940, 1035), 165,
                    f((0, 1690), (130, 1692), (300, 1690), (600, 1692), (900, 1686), (1000, 1682), (1001, 1900), (1200, 1900)), seed=41)
    balkenkreuz(k, coat, 762, 178, 25)
    gun = (46, 48, 54)
    k.tube(*f((219, 1613), (219, 1558)), 3.6, 2.4, col=g)
    k.line(f((219, 1559), (1034, 1586)), .9, (60, 62, 64), 170)
    for a, b in (((158, 1638), (114, 1638)), ((135, 1708), (76, 1708)), ((352, 1630), (388, 1629)), ((330, 1735), (362, 1746))):
        k.tube(*f(a, b), 2, col=gun, ink=.8)
    # half retracted tail wheel
    k.disc(966, 212, 12, RUBBER)
    fin = f((998, 1655), (1003, 1636), (1018, 1600), (1026, 1588), (1034, 1580), (1036, 1573), (1050, 1570), (1072, 1570), (1086, 1577), (1092, 1592),
            (1097, 1630), (1101, 1655), (1096, 1674), (1078, 1682), (1050, 1684), (1015, 1681))
    k.poly([(x + 6, y - 9) for x, y in curve(fin, 6, closed=True)], G71, .7, .5)
    # slim fuselage: deep glazed bow, thin tail boom
    top = curve(f((97, 1684), (107, 1660), (128, 1649), (147, 1642))) + curve(f((160, 1620), (200, 1610), (260, 1609), (330, 1613), (356, 1630), (380, 1634))) + \
        curve(f((500, 1636), (700, 1640), (900, 1645), (1000, 1647), (1080, 1652), (1116, 1661)))
    low = curve(f((1116, 1661), (1104, 1678), (1070, 1690), (1000, 1698), (850, 1708), (650, 1720), (500, 1724), (380, 1728), (330, 1735), (300, 1745),
                  (230, 1744), (170, 1738), (128, 1731), (107, 1712), (97, 1690)))
    k.body(top + low, coat, lo=.55)
    for x, a, b in ((500, 1637, 1723), (610, 1680, 1720), (642, 1639, 1680), (716, 1650, 1680), (863, 1645, 1680), (744, 1680, 1713), (938, 1680, 1702),
                    (197, 1652, 1742), (220, 1712, 1743)):
        k.seam(f((x, a), (x, b)))
    k.seam(f((130, 1679), (300, 1679)))
    k.seam(f((520, 1681), (1000, 1681)))
    k.seam(f((640, 1650), (960, 1650)))
    k.poly(f((553, 1682), (594, 1682), (594, 1716), (553, 1716)), coat, 1.15, .9, ink=.5)
    # facetted bow, cockpit, rear lower gunner's window
    glazing(k, f((96, 1688), (106, 1660), (129, 1648), (130, 1731), (108, 1716)), g,
            bars=[f((96, 1688), (130, 1688)), f((106, 1662), (130, 1676)), f((116, 1655), (110, 1688), (118, 1722)), f((108, 1712), (130, 1700)), f((112, 1658), (130, 1662))], bar=1.7)
    glazing(k, f((144, 1642), (162, 1620), (200, 1611), (260, 1609), (330, 1613), (346, 1622), (357, 1631), (326, 1631), (250, 1631), (220, 1652), (163, 1652)), g,
            bars=[f((178, 1617), (163, 1652)), f((197, 1612), (197, 1652)), f((220, 1610), (220, 1652)), f((258, 1610), (258, 1631)), f((290, 1611), (290, 1631)),
                  f((322, 1613), (334, 1631)), f((162, 1620), (346, 1622))],
            heads=[(184, 128, 6), (238, 127, 6), (308, 124, 5)], bar=1.7)
    k.poly(curve(f((258, 1609), (264, 1601), (282, 1600), (310, 1610))), g, 1.3, 1, ink=.6)
    glazing(k, f((297, 1725), (330, 1724), (322, 1738), (300, 1744)), g, bars=[f((312, 1725), (312, 1741))], bar=1.5)
    # wing: roots high, near half with little dihedral
    wing = curve(f((355, 1654), (372, 1643), (400, 1638), (440, 1637), (490, 1640), (540, 1652), (582, 1666)))
    under = curve(f((582, 1666), (560, 1674), (480, 1676), (400, 1674), (366, 1668), (355, 1656)))
    # nacelle with BMW-Bramo radial and its long tail
    nac = f((372, 1660), (326, 1650), (326, 1719), (360, 1720), (362, 1737), (430, 1736), (498, 1728)) + \
        curve(f((498, 1712), (540, 1712), (560, 1704), (578, 1684), (582, 1666)))
    k.dark([(x + 2, y + 6) for x, y in nac], .35, 5)
    k.poly(nac, B65, 1.12, .7)
    k.poly(f((326, 1650), (372, 1662), (372, 1690), (326, 1690)), coat, 1.2, .95, ink=.4)
    k.seam(f((362, 1709), (498, 1707)))
    k.seam(f((438, 1672), (438, 1735)))
    k.seam(f((498, 1676), (498, 1728)))
    ccoat = splinter(k, (285,), 180, f((0, 1700), (400, 1700)), seed=5)
    k.body(curve(f((248, 1640), (252, 1632), (264, 1630), (326, 1632))) + curve(f((326, 1720), (264, 1722), (253, 1720), (248, 1712))), ccoat, lo=.5, hi=1.4)
    k.poly(f((249, 1638), (253, 1634), (253, 1718), (249, 1714)), INK, rim=0, ink=.5)
    k.seam(f((310, 1632), (310, 1720)))
    k.seam(f((268, 1631), (268, 1721)))
    k.seam(f((268, 1698), (310, 1698)))
    k.tube(*f((306, 1663), (376, 1650)), 4, col=(104, 80, 62), ink=.8)
    k.dark([(x, y - 3) for x, y in wing] + under, .4, 5)
    k.poly(wing + under, B65, 1.14, .78)
    k.poly(wing + curve(f((582, 1666), (536, 1658), (488, 1648), (440, 1644), (400, 1645), (376, 1651), (360, 1658))), g, 1.5, 1.15, ink=0, rim=.5)
    k.seam(f((398, 1645), (384, 1671)))
    k.seam(f((484, 1647), (494, 1675)))
    k.seam(f((400, 1660), (560, 1664)))
    k.disc(400, 145, 4.5, STEEL, ink=.7)
    # tail: near fin
    k.poly(curve(f((968, 1658), (975, 1651), (1000, 1650), (1000, 1668), (976, 1666))), coat, 1.2, .8)
    k.dark([(x - 5, y + 3) for x, y in fin], .4, 4)
    k.poly(curve(fin, 6, closed=True), coat, 1.2, .85)
    k.seam(f((1071, 1572), (1071, 1590), (1064, 1594), (1064, 1683)))
    k.seam(f((1034, 1588), (1062, 1586)))
    for y in (1602, 1615, 1628, 1642, 1658):
        k.seam(f((1070, y), (1090, y)))
    k.poly(f((948, 1702), (984, 1700), (984, 1716), (976, 1716), (974, 1706), (956, 1708), (954, 1720)), B65, 1, .8, ink=.7)
    propeller(k, 239, 176, 90)
    k.body(curve(f((250, 1693), (232, 1692), (221, 1685), (217, 1675), (221, 1666), (232, 1659), (250, 1657))), g, lo=.5, hi=1.8)
    return k.done(), 16.1


def ju88a():
    """Ju 88 A. Units of a side drawing (airwar.ru, ju88a1-1, y less 1200), 942 = 14.4 m; wheels up."""
    f = lambda *p: [(x, y - 1200) for x, y in p]
    k = Kit((108, 124, 1078, 384), 1200 / 970, 88)
    g = G70
    coat = splinter(k, (190, 290, 420, 520, 620, 730, 830, 920, 985, 1040), 285,
                    f((0, 1510), (300, 1512), (600, 1512), (850, 1498), (1000, 1488), (1100, 1484)), seed=51)
    balkenkreuz(k, coat, 690, 294, 32)
    gun = (46, 48, 54)
    k.tube(*f((233, 1428), (233, 1361)), 3.4, 1.8, col=g)
    k.line(f((233, 1361), (962, 1359)), .9, (60, 62, 64), 170)
    for a, b in (((180, 1452), (142, 1452)), ((316, 1440), (354, 1437)), ((566, 1535), (569, 1575))):
        k.tube(*f(a, b), 2, col=gun, ink=.8)
    # bola under the bow
    k.poly(f((160, 1520), (160, 1545), (184, 1562)) + curve(f((184, 1562), (230, 1570), (280, 1572), (312, 1568), (322, 1558))) + f((322, 1530)), B65, 1.05, .65)
    glazing(k, f((292, 1550), (320, 1550), (316, 1566), (292, 1570)), g, bar=1.5)
    # fin with the round rudder
    k.poly(curve(f((900, 1452), (930, 1405), (958, 1360), (968, 1344), (985, 1334), (1002, 1334), (1012, 1337))) + f((1016, 1360), (1016, 1500), (900, 1500)), coat, 1.2, .85)
    rud = curve(f((1012, 1336), (1032, 1347), (1050, 1372), (1061, 1410), (1065, 1450), (1062, 1476), (1048, 1494), (1012, 1506))) + f((1012, 1354))
    k.poly(rud, coat, 1.2, .85)
    for y in (1378, 1400, 1422, 1444, 1466):
        k.seam(f((1018, y), (1044, y)))
    k.seam(f((1044, 1378), (1055, 1468)))
    # fuselage
    top = curve(f((123, 1506), (135, 1482), (150, 1468), (176, 1457), (186, 1450))) + curve(f((200, 1433), (240, 1426), (270, 1424), (302, 1428), (324, 1448))) + \
        curve(f((345, 1448), (600, 1449), (760, 1451), (900, 1456), (1014, 1462)))
    low = f((1014, 1505)) + curve(f((980, 1508), (900, 1522), (750, 1536), (600, 1542), (460, 1543), (300, 1542), (160, 1537), (140, 1528), (123, 1508)))
    k.body(top + low, coat, lo=.58)
    for x, a, b in ((553, 1451, 1496), (671, 1452, 1496), (727, 1453, 1496), (838, 1454, 1496), (587, 1496, 1541), (643, 1496, 1540), (698, 1496, 1538),
                    (752, 1496, 1534), (811, 1496, 1530), (955, 1460, 1512)):
        k.seam(f((x, a), (x, b)))
    k.seam(f((553, 1497), (1012, 1496)))
    k.seam(f((345, 1452), (698, 1452)))
    k.poly(f((960, 1511), (975, 1505), (1010, 1503), (1014, 1510), (1000, 1516), (970, 1516)), B65, 1, .7, ink=.7)
    # beetle eye bow of flat panes, high cockpit
    glazing(k, f((122, 1508), (134, 1482), (152, 1467), (178, 1458), (188, 1470), (188, 1534), (157, 1535), (137, 1528)), g,
            bars=[f((134, 1482), (188, 1484)), f((122, 1508), (188, 1508)), f((152, 1467), (156, 1535)), f((134, 1482), (137, 1528)), f((172, 1459), (174, 1535))], bar=1.8)
    glazing(k, f((184, 1452), (190, 1440), (202, 1432), (240, 1426), (270, 1424), (302, 1427), (314, 1436), (324, 1450), (324, 1476), (204, 1476), (196, 1462)), g,
            bars=[f((212, 1430), (208, 1476)), f((245, 1426), (245, 1476)), f((273, 1424), (273, 1476)), f((298, 1427), (298, 1476)), f((190, 1440), (314, 1436)),
                  f((200, 1454), (324, 1454))], heads=[(229, 246, 7), (286, 244, 7)], bar=1.8)
    # nacelle: annular radiator makes it look like a radial engine
    nac = f((216, 1476), (330, 1477), (420, 1500), (520, 1514)) + curve(f((558, 1516), (520, 1528), (470, 1546), (420, 1560), (375, 1565))) + f((312, 1564), (216, 1562))
    ncoat = splinter(k, (285, 400), 310, f((0, 1532), (300, 1532), (420, 1512), (600, 1512)), seed=6)
    k.dark([(x + 2, y + 6) for x, y in nac], .35, 5)
    k.body(nac, ncoat, lo=.55, hi=1.3)
    for x, a, b in ((302, 1477, 1564), (373, 1512, 1564), (464, 1512, 1546)):
        k.seam(f((x, a), (x, b)))
    k.seam(f((302, 1512), (500, 1510)))
    k.seam(f((312, 1556), (373, 1556)))
    k.bolts(*f((306, 1508), (470, 1506)), 14)
    k.poly(f((218, 1520), (299, 1520), (299, 1532), (218, 1532)), mix(g, INK, .5), 1, .7, ink=.6)
    for x in range(224, 294, 12):
        k.tube(*f((x, 1528), (x + 9, 1524)), 3.7, col=(112, 84, 64), ink=.5)
    k.body(curve(f((178, 1484), (184, 1476), (200, 1475), (216, 1476))) + curve(f((216, 1561), (200, 1561), (186, 1558), (178, 1550))), ncoat, lo=.55, hi=1.45)
    k.poly(f((178, 1484), (182, 1480), (182, 1555), (178, 1551)), INK, rim=0, ink=.5)
    k.seam(f((198, 1476), (198, 1560)))
    # wing
    wing = curve(f((312, 1497), (320, 1484), (344, 1466), (372, 1454), (410, 1451), (450, 1453), (482, 1462), (512, 1482), (530, 1500)))
    under = curve(f((530, 1500), (480, 1501), (420, 1505), (360, 1508), (322, 1506), (312, 1499)))
    k.poly(curve(f((470, 1524), (520, 1512), (548, 1514), (559, 1518), (540, 1526), (480, 1530))), B65, 1.1, .8, ink=.8)
    k.dark([(x, y - 3) for x, y in wing] + under, .42, 5)
    k.poly(wing + under, B65, 1.14, .76)
    k.poly(wing + curve(f((530, 1500), (506, 1486), (478, 1469), (448, 1460), (410, 1458), (374, 1462), (348, 1473), (326, 1489), (318, 1500))), g, 1.5, 1.15, ink=0, rim=.5)
    k.seam(f((374, 1462), (350, 1507)))
    k.seam(f((444, 1460), (468, 1502)))
    k.seam(f((350, 1480), (492, 1480)))
    k.seam(f((334, 1493), (512, 1493)))
    tailplane(k, 853, 980, 272, 13)
    propeller(k, 172, 318, 100)
    k.body(curve(f((179, 1538), (162, 1534), (149, 1526), (144, 1516), (149, 1506), (162, 1498), (179, 1494))), g, lo=.5, hi=1.8)
    return k.done(), 14.4


def ju87c():
    return ju87b(naval=True)


def hs123a():
    """Hs 123 A. Units of a side drawing (airwar.ru, hs123-1, reduced to 900 wide, y less 1200), 672 = 8.33 m."""
    f = lambda *p: [(x, y - 1200) for x, y in p]
    k = Kit((116, 28, 808, 340), 1200 / 692, 123)
    g = G70
    coat = splinter(k, (290, 365, 450, 530, 610, 690, 755), 160, f((0, 1392), (230, 1392), (400, 1398), (650, 1386), (738, 1378), (900, 1378)), seed=61)
    balkenkreuz(k, coat, 566, 172, 27)
    k.tube(*f((279, 1262), (279, 1238)), 2, 1.3, col=g)
    k.line(f((279, 1239), (716, 1262)), .7, (60, 62, 64), 170)
    k.tube(*f((700, 1408), (704, 1418)), 3, col=GREY)
    k.disc(705, 221, 11, RUBBER)
    k.disc(705, 221, 4.5, GREY_L)
    # far wing halves show as thin edges, cabane struts, far leg
    k.disc(262, 312, 22, (32, 32, 36), top=1.1, bot=.8)
    k.poly(curve(f((250, 1430), (244, 1460), (228, 1478), (232, 1492), (290, 1498), (322, 1486), (300, 1466), (290, 1430))), B65, .75, .5)
    k.tube(*f((267, 1286), (265, 1336)), 3, col=g)
    k.tube(*f((322, 1284), (316, 1322)), 2.4, col=g)
    # fin, big round rudder
    k.poly(f((652, 1345), (712, 1260), (742, 1282), (742, 1400), (652, 1400)), coat, 1.2, .85)
    k.poly(curve(f((712, 1259), (722, 1252), (742, 1249), (762, 1252), (780, 1266), (791, 1290), (796, 1320), (794, 1350), (784, 1376), (768, 1392), (738, 1398))) +
           f((738, 1285)), coat, 1.2, .85)
    for y in (1275, 1296, 1316, 1336, 1366):
        k.seam(f((744, y), (784, y)))
    k.seam(f((784, 1294), (788, 1364)))
    # fuselage
    top = curve(f((226, 1336), (262, 1326), (300, 1318), (340, 1317), (394, 1318))) + f((408, 1322), (424, 1341), (466, 1340)) + curve(f((526, 1329), (590, 1334), (652, 1341), (738, 1347)))
    low = curve(f((738, 1398), (690, 1410), (600, 1416), (500, 1424), (420, 1428), (330, 1430), (262, 1426), (226, 1416)))
    k.body(top + low, coat, lo=.55)
    for x, a, b in ((264, 1328, 1424), (467, 1345, 1426), (578, 1335, 1416), (626, 1340, 1414), (666, 1343, 1410), (345, 1320, 1410)):
        k.seam(f((x, a), (x, b)))
    k.seam(curve(f((384, 1320), (394, 1360), (402, 1400), (430, 1418))))
    for x in (240, 247, 254):
        for y in (1354, 1380):
            k.line(f((x, y), (x, y + 14)), 2.4, INK)
    for x in range(322, 344, 5):
        k.line(f((x, 1326), (x - 2, 1333)), 1.6, INK)
    k.disc(332, 160, 6.5, coat, ink=.5)
    k.poly(f((351, 1353), (364, 1353), (364, 1393), (351, 1393)), coat, 1.15, .85, ink=.4)
    k.tube(*f((231, 1386), (222, 1392)), 5, col=(104, 80, 62))
    # open cockpit: pilot, windscreen, head rest fairing
    k.disc(446, 130, 8.5, (48, 46, 44))
    k.poly(curve(f((437, 1330), (438, 1321), (447, 1318), (456, 1323), (457, 1334))), (48, 46, 44), 1.1, .9, ink=.6)
    k.poly(f((422, 1341), (468, 1339), (468, 1352), (422, 1356)), (52, 48, 44), 1, .8, ink=.6)
    glazing(k, f((400, 1319), (412, 1305), (420, 1308), (424, 1334)), g, bar=1.4)
    k.body(curve(f((468, 1343), (467, 1320), (468, 1307), (480, 1307), (505, 1314), (522, 1323), (527, 1331))) + f((520, 1341)), coat, lo=.6)
    # cowling with its eighteen rocker bulges
    k.body(curve(f((155, 1348), (156, 1332), (164, 1326), (226, 1328))) + curve(f((226, 1423), (164, 1425), (156, 1418), (155, 1402))), coat, lo=.5, hi=1.4)
    for y, h in ((1322, 5), (1338, 6), (1355, 8), (1374, 9), (1392, 8), (1408, 6), (1424, 5)):
        k.poly(oval(180, y - 1200, 16, h * .62), coat, 1.45, .75, ink=.6)
        k.poly(oval(211, y - 1200, 11, h * .55), coat, 1.4, .75, ink=.5)
    k.poly(f((155, 1346), (159, 1332), (159, 1418), (155, 1404)), INK, rim=0, ink=.5)
    k.seam(f((195, 1327), (195, 1424)))
    k.tube(*f((156, 1373), (140, 1373)), 10, 6, col=STEEL)
    k.tube(*f((142, 1373), (127, 1373)), 4.5, 3.5, col=g)
    propeller(k, 142, 171, 122)
    # near leg in its spat, bomb, step
    k.tube(*f((416, 1424), (412, 1446)), 2.4, col=B65)
    k.tube(*f((406, 1448), (420, 1448)), 2, col=GREY)
    k.tube(*f((326, 1424), (306, 1454)), 3.6, col=B65)
    k.disc(248, 304, 24, RUBBER)
    k.disc(248, 308, 11, GREY)
    leg = curve(f((272, 1416), (258, 1434), (240, 1462), (220, 1480), (213, 1494), (222, 1506), (250, 1510), (284, 1504), (318, 1490), (308, 1480), (300, 1462), (308, 1444), (320, 1424)))
    k.poly(leg, coat, 1.15, .82)
    k.poly(f((272, 1414), (256, 1438), (312, 1440), (322, 1420)), B65, .95, .8, ink=.3, rim=.3)
    k.seam(f((246, 1456), (302, 1456)))
    k.seam(f((290, 1444), (262, 1508)))
    # lower wing
    k.poly(curve(f((274, 1414), (280, 1407), (304, 1406), (340, 1412), (384, 1420), (430, 1418), (400, 1426), (330, 1428), (290, 1424))), B65, 1.1, .7)
    k.poly(curve(f((274, 1414), (280, 1406), (304, 1405), (340, 1410), (384, 1418))) + f((384, 1420), (300, 1411)), g, 1.5, 1.2, ink=0)
    # broad interplane strut, upper wing seen against its lower side
    k.dark(f((288, 1290), (330, 1290), (312, 1412), (296, 1412)), .3, 4)
    k.poly(f((282, 1282), (328, 1282), (318, 1325), (305, 1380), (322, 1407), (290, 1410), (293, 1376), (290, 1330)), g, 1.25, .8)
    k.seam(f((308, 1284), (299, 1376)))
    k.poly(curve(f((247, 1278), (252, 1268), (268, 1263), (300, 1262), (340, 1267), (377, 1277))) + curve(f((377, 1284), (320, 1285), (270, 1284), (249, 1281))), B65, 1.1, .72)
    k.poly(curve(f((247, 1277), (252, 1267), (268, 1262), (300, 1261), (340, 1266), (377, 1276))) + f((330, 1274), (270, 1271)), g, 1.5, 1.2, ink=0, rim=.6)
    k.seam(f((330, 1275), (330, 1284)))
    # tailplane with strut
    k.tube(*f((714, 1354), (717, 1400)), 2.4, col=g)
    tailplane(k, 648, 766, 153, 10)
    return k.done(), 8.33


# ---------------------------------------------------------------- parts of tanks

FOL, FOL_L, FBR = (86, 94, 58), (118, 126, 84), (104, 80, 56)
CHAIN, CHAIN_L = (70, 66, 62), (128, 122, 114)


def patches(k, seed, share=.42, size=150, a=FOL, b=FBR):
    """Olive with brown patches in soft outlines; size in the unit's measure."""
    rng, high = np.random.default_rng(seed), k.h - k.room
    n = np.zeros((high, k.w))
    for s, amp in ((size, 1.0), (size * .45, .35)):
        step = max(2, int(s * k.k))
        n += amp * np.asarray(Image.fromarray(rng.normal(0, 1, (high // step + 4, k.w // step + 4)).astype("float32"))
                              .resize((k.w, high), Image.Resampling.BICUBIC, box=(.5, .5, .5 + k.w / step, .5 + high / step)))
    lim = np.quantile(n, 1 - share)
    t = np.clip((n - lim) * 14 + .5, 0, 1)[..., None]
    edge = np.exp(-((n - lim) / .05) ** 2)[..., None]
    return Image.fromarray(mirrored(((np.array(a) * (1 - t) + np.array(b) * t) * (1 - .35 * edge)).astype("uint8"), k.room))


def track(k, path, w, pitch, far=False):
    """Belt of links along a closed path that runs clockwise (above to the right); w its thickness."""
    p = np.array(path + path[:1], float)
    if far:
        k.line([tuple(q) for q in p] + [tuple(p[1])], w, (30, 29, 29))
        return
    k.line([tuple(q) for q in p] + [tuple(p[1])], w + 2.4 * SS / k.k, INK)
    k.line([tuple(q) for q in p] + [tuple(p[1])], w * .62, (48, 45, 43))
    seg = np.hypot(*(p[1:] - p[:-1]).T)
    at = np.concatenate([[0], seg.cumsum()])
    n = max(8, round(at[-1] / pitch))
    for i in range(n):
        s = [(i + o) * at[-1] / n for o in (.08, .82)]
        a, b = [np.array([np.interp(v % at[-1], at, p[:, j]) for j in (0, 1)]) for v in s]
        u = (b - a) / max(1e-6, np.hypot(*(b - a)))
        o = np.array((u[1], -u[0])) * w / 2     # outwards
        up = .62 + .5 * max(0, -o[1] / (w / 2)) + .18 * max(0, -o[0] / (w / 2))
        k.poly([tuple(a + o), tuple(b + o), tuple(b + o * .1), tuple(a + o * .1)], mix(INK, CHAIN_L, up), 1.05, .9, ink=.45, rim=.5, tex=.6)
        k.line([tuple(a + (b - a) * .5 - o * .9), tuple(a + (b - a) * .5 + o * .1)], pitch * .3, CHAIN)


def roadwheel(k, x, y, r, col, tyre=.24, hub=.3, bolts=6):
    k.disc(x, y, r, RUBBER, top=1.3, bot=.7, ink=.8)
    k.disc(x, y, r * (1 - tyre), col, top=1.15, bot=.8, ink=.6)
    k.disc(x, y, r * (1 - tyre) * .72, mix(col, INK, .22), top=.85, bot=1.15, ink=.3, rim=.4)
    k.disc(x, y, r * hub, col, top=1.2, bot=.8, ink=.6)
    for i in range(bolts):
        a = i * 2 * pi / bolts
        k.disc(x + r * hub * .62 * cos(a), y + r * hub * .62 * sin(a), r * .04, INK, rim=0, ink=0)


def drum_spring(k, x0, x1, y, r):
    """Horizontal rubber or coil spring between two bell cranks."""
    k.tube((x0 - r * .9, y), (x1 + r * .9, y), r * .3, col=FOL_L)
    k.tube((x0, y), (x1, y), r, col=(74, 74, 76))
    n = max(4, round((x1 - x0) / (r * .75)))
    for i in range(n + 1):
        x = x0 + (x1 - x0) * i / n
        k.line([(x, y - r), (x, y + r)], r * .16, INK)


def roof(k, a, b, d, inset=0, col=None):
    """Top surface seen at a shallow angle: strip of depth d above the near upper edge a - b."""
    k.poly([(a[0] + inset, a[1] - d), (b[0] - inset, b[1] - d), b, a], col or FOL_L, 1.2, 1.0)


def turret_apx(k, coat, dx, dy, long_gun=False):
    """Cast APX-R turret with the domed cupola; x 565-1010, base at y 255, shifted by dx, dy."""
    f = lambda *p: [(x + dx, y + dy) for x, y in p]
    if long_gun:                                # 37 mm SA 38
        k.tube(*f((345, 184), (462, 184)), 8, 9, col=GREY_D)
        k.tube(*f((345, 184), (356, 184)), 10, col=GREY)
        k.tube(*f((455, 184), (575, 184)), 17, 21, col=FOL)
        k.tube(*f((452, 184), (466, 184)), 21, col=FOL_L)
        k.tube(*f((490, 212), (575, 212)), 11, col=FOL)
    else:                                       # short 37 mm SA 18 with the thick recoil sleeve, MG beside it
        k.tube(*f((452, 178), (575, 178)), 14, col=(56, 60, 56))
        k.tube(*f((446, 208), (575, 208)), 24, col=FOL)
        k.disc(*f((448, 208))[0], 7, INK, 22, rim=0)
    k.poly(curve(f((982, 160), (1002, 188), (1010, 210), (1006, 232), (985, 246), (950, 246))), coat, 1.1, .75)
    k.disc(*f((986, 218))[0], 9, FOL_L)
    side = f((575, 253), (571, 200), (574, 134)) + curve(f((574, 134), (600, 116), (650, 100), (700, 91), (770, 87), (845, 88), (902, 90))) + \
        curve(f((902, 90), (930, 112), (950, 152), (964, 200), (968, 246)))
    k.poly(side, coat, 1.28, .74)
    k.poly(f((575, 253), (571, 200), (574, 134), (598, 118), (604, 150), (600, 252)), coat, 1.4, 1.0, ink=.4)
    k.seam(curve(f((648, 101), (636, 150), (622, 200), (604, 250))))
    k.seam(curve(f((880, 92), (900, 150), (906, 200), (906, 246))))
    k.poly(f((566, 142), (580, 138), (582, 250), (568, 250)), FOL_L, 1.2, .8)
    k.poly(f((625, 146), (654, 140), (650, 200), (622, 204)), coat, 1.2, .9, ink=.6)
    k.poly(f((784, 136), (862, 136), (866, 206), (782, 206)), coat, 1.3, .95, ink=.8)
    k.poly(f((798, 148), (852, 148), (854, 194), (796, 194)), coat, 1.0, .85, ink=.5)
    k.line(f((806, 170), (844, 170)), 6, INK)
    k.line(f((668, 158), (690, 158)), 5, INK)
    k.poly(curve(f((610, 118), (690, 97), (780, 90), (900, 92))) + curve(f((896, 84), (800, 74), (700, 80), (625, 104))), FOL_L, 1.25, 1.0, ink=.7)
    dome = curve(f((702, 86), (708, 60), (726, 40), (756, 26), (790, 22), (824, 28), (848, 44), (862, 66), (866, 86)))
    k.poly(dome + curve(f((866, 86), (830, 94), (784, 96), (736, 94), (702, 86))), coat, 1.42, .8)
    k.seam(curve(f((708, 60), (750, 68), (800, 69), (862, 62))))
    k.line(f((740, 80), (770, 82)), 5, INK)
    k.line(f((800, 82), (830, 80)), 5, INK)


def renault_r35():
    """Renault R35. Units of a side plate (wwii.site, level ground put in), 1385 = 4.02 m, height 2.13 m: five
    road wheels, the first alone, then two pairs on bell cranks with horizontal rubber springs."""
    k = Kit((14, -6, 1412, 772), 1200 / 1386, 343)
    coat = patches(k, 35)
    low = patches(k, 36, .6)
    path = curve([(252, 420), (520, 424), (825, 418), (1127, 420), (1240, 442)], 8) + oval(1284, 552, 103, None, -100, 70, 16) + \
        [(1165, 724)] + [(362, 724)] + oval(152, 548, 114, None, 118, 262, 16)
    track(k, [(x + 6, y - 24) for x, y in path], 26, 30, far=True)
    k.poly([(240, 400), (1330, 390), (1300, 600), (1180, 640), (360, 640), (250, 600)], low, .95, .6)
    k.poly([(200, 392), (1240, 366), (1346, 398), (1330, 455), (250, 462)], INK, rim=0, ink=0)
    # drive sprocket, idler
    k.disc(152, 548, 96, low, top=1.05, bot=.75)
    for i in range(20):
        a = i * pi / 10
        k.disc(152 + 97 * cos(a), 548 + 97 * sin(a), 7, CHAIN, ink=.5)
    k.disc(152, 548, 74, FOL, top=1.15, bot=.85, ink=.6)
    for i in range(8):
        a = i * pi / 4 + .2
        k.line([(152 + 34 * cos(a), 548 + 34 * sin(a)), (152 + 90 * cos(a), 548 + 90 * sin(a))], 5, INK)
    k.disc(152, 548, 33, FOL_L, top=1.2, bot=.7)
    k.disc(1284, 552, 88, FOL, top=1.15, bot=.8)
    for i in range(6):
        a = i * pi / 3 + .5
        k.disc(1284 + 51 * cos(a), 552 + 51 * sin(a), 21, (30, 30, 30), rim=.3)
    k.disc(1284, 552, 19, FOL_L)
    for x in (517, 825, 1127):
        k.disc(x, 458, 33, FOL, top=1.2, bot=.75)
        k.disc(x, 458, 12, FOL_L)
    # suspension
    for x in (362, 537, 745, 915, 1115):
        roadwheel(k, x, 654, 57, FOL)
    drum_spring(k, 332, 438, 520, 24)
    drum_spring(k, 582, 698, 512, 26)
    drum_spring(k, 958, 1064, 506, 25)
    k.poly([(300, 512), (318, 512), (330, 575), (400, 602), (424, 640), (410, 682), (370, 688), (276, 648), (262, 620), (292, 580)], low, 1.35, .9)
    k.disc(282, 624, 10, FOL_L)
    for c, h in ((641, 0), (1015, 0)):
        for sx in (-1, 1):
            arm = curve([(c + sx * 96, 512), (c + sx * 84, 560), (c + sx * 60, 600), (c + sx * 8, 606)], 6) + \
                curve([(c + sx * 8, 668), (c + sx * 60, 682), (c + sx * 118, 690), (c + sx * 150, 664), (c + sx * 158, 630), (c + sx * 132, 570), (c + sx * 118, 512)], 6)
            k.poly(arm, low, 1.35, .9)
            k.disc(c + sx * 107, 520, 7, INK, rim=0, ink=0)
        k.poly([(c - 32, 604), (c + 32, 604), (c + 32, 632), (c - 32, 632)], FOL_L, 1.1, .8)
        k.disc(c - 20, 618, 8, FOL)
        k.disc(c + 20, 618, 8, FOL)
    for x in (362, 537, 745, 915, 1115):
        k.disc(x, 648, 27, FOL_L, top=1.1, bot=.8, ink=.7)
        k.disc(x, 648, 9, FOL)
    track(k, path, 27, 30)
    # hull: deck, cast superstructure, engine deck
    k.poly([(150, 362), (470, 352), (470, 392), (110, 396)], FOL_L, 1.15, .95)
    k.poly(curve([(440, 384), (446, 340), (456, 304), (480, 278), (520, 264)]) + [(640, 256), (1000, 250), (1190, 254), (1240, 272), (1310, 318), (1318, 372)],
           coat, 1.2, .78)
    k.poly([(500, 270), (580, 238), (990, 226), (1180, 230), (1230, 262), (1190, 257), (1000, 253), (640, 259)], FOL_L, 1.2, 1.0)
    k.poly(curve([(440, 384), (446, 340), (456, 304), (480, 278), (520, 264)]) + [(560, 262), (512, 300), (488, 382)], coat, 1.45, 1.1, ink=.4)
    k.poly([(452, 322), (488, 316), (482, 348), (450, 354)], coat, 1.3, .9, ink=.6)
    k.line([(456, 336), (480, 332)], 5, INK)
    k.seam([(1000, 254), (1004, 376)])
    for i in range(7):
        k.line([(1040 + i * 22, 236), (1050 + i * 22, 250)], 5, INK)
    # tools, exhaust silencer
    k.tube((560, 322), (900, 314), 4, col=WOOD)
    k.tube((640, 350), (870, 344), 4.5, col=WOOD)
    k.poly([(612, 328), (632, 328), (632, 370), (612, 370)], (150, 146, 128), 1, .8)
    k.poly(curve([(880, 274), (930, 276), (958, 300), (958, 330), (930, 346), (884, 346)]), (112, 124, 128), 1.2, .8)
    for x in (718, 862):
        k.poly([(x - 5, 304), (x + 5, 304), (x + 5, 368), (x - 5, 366)], FOL_L, 1.1, .8, ink=.7)
    k.tube((965, 322), (1185, 320), 25, col=(132, 82, 58))
    k.tube((1185, 320), (1250, 318), 14, col=(104, 68, 52))
    k.tube((1236, 318), (1290, 292), 12, col=(104, 68, 52))
    # fender: lit top, dark lip
    k.poly([(52, 424), (90, 398), (140, 386), (620, 380), (1248, 358), (1355, 392), (1348, 404), (1240, 376), (620, 396), (150, 404), (62, 438)], FOL_L, 1.2, .85)
    k.tube((222, 384), (222, 344), 7, col=INK)
    k.disc(222, 340, 9, FOL, 14)
    k.dark([(560, 236), (1000, 230), (1010, 262), (560, 268)], .5, 5)
    turret_apx(k, coat, 0, -12)
    return k.done(), 4.02


def renault_ft():
    """Renault FT with the 37 mm gun and the round turret. Units of a side plate (wwii.site), hull 1130 = 4.10 m,
    with the tail skid 4.95 m: big front idler, tail sprocket, bogies half hidden by the long girder."""
    k = Kit((12, 4, 1392, 688), 1200 / 1380, 340)
    coat = patches(k, 17, .45, 170)
    low = patches(k, 18, .3, 170)
    path = oval(172, 478, 138, None, 150, 278, 18) + curve([(196, 341), (300, 338), (420, 352), (640, 375), (860, 402), (985, 420)], 6) + \
        oval(962, 520, 92, None, -72, 66, 16) + [(880, 632), (820, 640), (280, 640), (190, 622), (100, 590)]
    track(k, [(x + 8, y - 26) for x, y in path], 24, 34, far=True)
    k.poly([(250, 372), (900, 410), (900, 610), (250, 610)], INK, rim=0, ink=0)
    k.poly([(396, 246), (446, 246), (446, 360), (396, 330)], INK, rim=0, ink=0)
    # hull: tail plate, long side, driver's front
    k.poly([(992, 272), (1148, 302), (1150, 500), (1108, 522), (992, 510)], coat, .85, .55)
    k.poly([(436, 242), (930, 244), (996, 274), (996, 520), (436, 520)], coat, 1.12, .7)
    k.poly([(340, 240), (442, 242), (404, 324), (440, 345), (440, 420), (300, 420), (326, 318)], coat, 1.3, .8)
    k.poly([(346, 256), (420, 256), (396, 306), (334, 306)], coat, 1.35, 1.05, ink=.7)
    k.line([(356, 292), (384, 292)], 6, INK)
    k.seam([(444, 246), (444, 410)])
    k.seam([(662, 246), (662, 400)])
    k.bolts((456, 256), (456, 350), 7, 4)
    k.bolts((652, 256), (652, 370), 8, 4)
    k.bolts((674, 256), (674, 370), 8, 4)
    k.bolts((984, 284), (984, 400), 8, 4)
    k.bolts((690, 256), (920, 256), 12, 4)
    for x in (742, 842):
        k.poly([(x - 9, 290), (x + 9, 290), (x + 9, 364), (x - 9, 364)], INK, rim=.3)
    k.poly([(915, 270), (930, 270), (930, 298), (915, 298)], INK, rim=.3)
    # engine deck with louvred hood
    k.poly([(344, 238), (360, 222), (900, 222), (1000, 256), (1146, 298), (1000, 276), (930, 246), (442, 244)], FOL_L, 1.2, 1.0)
    k.poly([(682, 200), (900, 196), (1100, 262), (1144, 296), (1000, 270), (922, 238), (682, 240)], coat, 1.25, .95)
    k.poly([(808, 192), (826, 180), (904, 178), (906, 214), (808, 220)], FOL_L, 1.2, .8)
    k.tube((910, 184), (1100, 262), 6, col=GREY_D)
    k.bolts((698, 206), (800, 204), 5, 4)
    # tail skid
    for a, b, w in (((1150, 312), (1350, 352), 7), ((1150, 498), (1330, 392), 8), ((1172, 320), (1262, 420), 6), ((1212, 326), (1196, 366), 5),
                    ((1318, 346), (1316, 390), 5)):
        k.tube(a, b, w, col=FOL)
    k.poly(curve([(1316, 398), (1340, 372), (1354, 340), (1364, 308)]) + curve([(1378, 312), (1366, 350), (1348, 384), (1324, 410)]), FOL, 1.2, .8)
    k.tube((1150, 416), (1188, 416), 7, 4, col=GREY)
    # running gear: wheels peep out below the girder
    k.disc(172, 478, 118, low, top=1.25, bot=.8)
    k.disc(172, 478, 104, low, top=1.05, bot=1.0, ink=.5)
    k.disc(172, 478, 50, FOL, top=1.2, bot=.8)
    for i in range(8):
        a = i * pi / 4
        k.disc(172 + 35 * cos(a), 478 + 35 * sin(a), 7, INK, rim=0, ink=0)
    k.disc(172, 478, 17, FOL_L)
    k.disc(962, 520, 82, low, top=1.15, bot=.75)
    for i in range(5):
        a = i * 2 * pi / 5 + .6
        k.disc(962 + 50 * cos(a), 520 + 50 * sin(a), 20, (34, 33, 32), rim=.3)
    k.disc(962, 520, 26, FOL_L)
    k.disc(962, 520, 11, FOL)
    for x in range(290, 900, 72):
        k.disc(x, 602, 27, (56, 54, 48), top=1.2, bot=.7)
        k.disc(x, 602, 8, FOL)
    k.poly([(396, 352), (424, 352), (424, 500), (396, 500)], FOL, 1.1, .8)
    k.tube((330, 372), (330, 470), 13, col=(74, 74, 76))
    for y in range(384, 466, 12):
        k.line([(317, y), (343, y + 4)], 3, INK)
    k.poly([(404, 378), (890, 420), (888, 446), (404, 402)], FOL_L, 1.1, .8)
    for x in (420, 522, 634, 742):
        k.disc(x, 394 + (x - 420) * .088, 7, FOL)
    k.poly([(840, 440), (874, 442), (900, 500), (880, 520), (836, 500)], low, 1.2, .85)
    k.tube((198, 482), (300, 482), 9, col=GREY_D)
    k.poly([(100, 506), (430, 502), (890, 500), (930, 540), (900, 586), (270, 596), (240, 582), (120, 532)], low, 1.22, .78)
    k.poly([(100, 502), (430, 498), (790, 498), (790, 512), (430, 518), (102, 524)], FOL_L, 1.2, .9)
    k.bolts((446, 508), (780, 505), 14, 4)
    k.bolts((280, 584), (890, 575), 16, 4)
    k.seam([(790, 512), (790, 576)])
    track(k, path, 25, 35)
    # round riveted turret with its mushroom cupola
    k.dark([(370, 228), (668, 228), (680, 254), (360, 254)], .55, 5)
    k.tube((278, 178), (380, 178), 13, col=FOL)
    k.tube((272, 158), (330, 158), 8, col=GREY_D)
    k.disc(276, 178, 5, INK, 12, rim=0)
    k.poly([(330, 146), (386, 142), (386, 206), (336, 204)], FOL_L, 1.15, .75)
    k.body([(364, 234), (372, 190), (392, 118), (400, 112), (640, 112), (650, 120), (664, 236)], coat, lo=.95, hi=1.05)
    m, x0, y0 = k._mask([[(364, 234), (372, 190), (392, 118), (400, 112), (640, 112), (650, 120), (664, 236)]])
    v = np.clip(np.linspace(-1, 1, m.width), -1, 1)
    dim = np.clip((v - .15) * .85, 0, .62) + np.clip(-v - .82, 0, 1) * .6
    layer = Image.fromarray(np.dstack([np.full((m.height, m.width, 3), 12, "uint8"), (np.asarray(m) * dim[None]).astype("uint8")]))
    k.im.alpha_composite(layer, (x0, y0))
    k.poly(curve([(394, 116), (440, 100), (510, 86), (630, 84), (650, 118)]) + curve([(650, 118), (590, 126), (500, 128), (394, 118)]), FOL_L, 1.2, .95)
    for y in (138, 220):
        k.bolts((398 if y < 200 else 378, y), (640 if y < 200 else 652, y), 9, 4)
    k.poly([(510, 92), (512, 70), (634, 70), (638, 92), (600, 98), (550, 98)], (52, 54, 44), 1, .7)
    k.poly([(500, 66), (502, 44)] + curve([(502, 44), (530, 30), (575, 24), (616, 30), (642, 48)]) + [(646, 66), (610, 74), (540, 74)], coat, 1.4, .85)
    k.line([(546, 84), (590, 84)], 6, INK)
    k.poly([(476, 140), (520, 140), (522, 156), (476, 156)], coat, 1.35, 1, ink=.6)
    k.line([(482, 148), (516, 148)], 5, INK)
    return k.done(), 4.95


def amr35():
    """AMR 35 ZT 1, 13.2 mm machine gun. Units of a side drawing (Wikimedia, AMR 35 ZT1 and ZT 2), 1030 = 3.84 m,
    height 1.88 m; checked with a side photograph of 1936: four large wheels, the middle two on one pair of cranks."""
    k = Kit((96, 22, 1150, 566), 1200 / 1054, 341)
    coat = patches(k, 71, .42, 120)
    low = patches(k, 72, .4, 120)
    path = curve([(212, 314), (330, 311), (520, 310), (700, 310), (890, 311), (960, 322)], 6) + oval(1022, 411, 84, None, -72, 66, 14) + \
        [(880, 538), (366, 538)] + oval(196, 386, 80, None, 112, 272, 14)
    track(k, [(x + 5, y - 18) for x, y in path], 18, 22, far=True)
    k.poly([(230, 296), (1130, 290), (1112, 360), (1000, 450), (260, 450)], low, .85, .6)
    k.poly([(140, 270), (1130, 270), (1112, 330), (230, 334)], INK, rim=0, ink=0)
    # sprocket with six spokes, idler
    k.disc(196, 386, 70, (36, 36, 34))
    k.poly(oval(196, 386, 70), low, 1.2, .8, holes=[oval(196, 386, 55)])
    for i in range(6):
        a = i * pi / 3 + pi / 6
        k.tube((196, 386), (196 + 58 * cos(a), 386 + 58 * sin(a)), 6, col=FOL_L, ink=.6)
    k.disc(196, 386, 14, FOL_L)
    k.disc(1022, 411, 74, (36, 36, 34))
    k.poly(oval(1022, 411, 74), low, 1.2, .8, holes=[oval(1022, 411, 57)])
    for i in range(6):
        a = i * pi / 3 + pi / 6
        k.tube((1022, 411), (1022 + 60 * cos(a), 411 + 60 * sin(a)), 6, col=FOL_L, ink=.6)
    k.disc(1022, 411, 20, FOL_L)
    k.disc(1022, 411, 9, FOL)
    for x in (322, 518, 700, 893):
        k.disc(x, 330, 20, FOL, top=1.2, bot=.75)
        k.disc(x, 330, 8, FOL_L)
    # road wheels, springs, cranks
    for x in (374, 518, 700, 852):
        roadwheel(k, x, 470, 62, FOL, tyre=.2, hub=.22)
    for a, b in ((358, 434), (554, 658), (782, 860)):
        drum_spring(k, a, b, 363, 16)
    k.tube((436, 363), (490, 363), 5, col=FOL_L)
    k.tube((722, 363), (776, 363), 5, col=FOL_L)
    for sx, x0, w in ((1, 318, 374), (-1, 893, 852)):
        k.poly([(x0 - sx * 12, 352), (x0 + sx * 10, 352), (x0 + sx * 8, 414), (w + sx * 8, 462), (w + sx * 2, 480), (x0 - sx * 38, 452), (x0 - sx * 46, 420)], FOL, 1.3, .85)
        k.disc(x0 - sx * 26, 430, 19, FOL_L, bot=.8)
        k.disc(x0 - sx * 26, 430, 8, FOL)
    for sx in (-1, 1):
        k.poly(curve([(610 + sx * 98, 352), (610 + sx * 80, 356), (610 + sx * 62, 396), (610 + sx * 34, 420), (610 + sx * 4, 426)], 6) +
               [(610 + sx * 4, 464), (610 + sx * 96, 478), (610 + sx * 104, 440), (610 + sx * 104, 356)], FOL, 1.3, .85)
        k.disc(610 + sx * 62, 436, 21, FOL_L)
        k.disc(610 + sx * 62, 436, 15, (32, 32, 30), rim=.3)
        k.disc(610 + sx * 91, 362, 5, INK, rim=0, ink=0)
    k.poly([(588, 434), (632, 434), (632, 448), (588, 448)], FOL_L, 1.1, .8)
    track(k, path, 19, 21)
    # hull: low bow, riveted superstructure, rear plate with silencer
    k.poly([(190, 248), (430, 244), (430, 262), (160, 266)], FOL_L, 1.2, 1)
    k.poly([(436, 262), (464, 184), (598, 184), (1014, 184), (1036, 228), (1050, 266)], coat, 1.22, .8)
    k.poly([(436, 258), (464, 184), (518, 184), (540, 212), (536, 236)], coat, 1.4, 1.05, ink=.5)
    k.poly([(480, 212), (494, 204), (508, 206), (506, 224), (494, 226)], coat, 1.2, .9, ink=.6)
    k.line([(486, 214), (502, 214)], 4, INK)
    k.seam([(595, 186), (595, 262)])
    k.seam([(870, 186), (870, 262)])
    k.bolts((606, 193), (1004, 193), 14, 3)
    k.bolts((606, 257), (1030, 257), 14, 3)
    k.poly([(540, 190), (576, 190), (576, 258), (540, 258)], FOL_L, 1.1, .8, ink=.7)
    k.poly([(534, 217), (584, 217), (584, 228), (534, 228)], FOL_L, 1.2, .8, ink=.6)
    k.tube((640, 240), (850, 240), 3, col=WOOD, ink=.7)
    k.poly([(726, 200), (764, 200), (764, 216), (726, 216)], FOL_L, 1, .7, ink=.6)
    roof(k, (464, 184), (1014, 184), 17, 12)
    k.poly([(880, 172), (972, 172), (978, 182), (876, 182)], FOL_L, 1.3, .9, ink=.7)
    for i in range(6):
        k.line([(888 + i * 15, 174), (892 + i * 15, 180)], 4, INK)
    k.poly([(1036, 228), (1076, 230), (1074, 246), (1062, 260), (1048, 260)], coat, 1.1, .8)
    k.tube((1010, 200), (1104, 196), 6, col=(104, 68, 52))
    k.disc(1056, 201, 24, (132, 82, 58), top=1.3, bot=.6)
    k.disc(1056, 201, 13, (112, 70, 50))
    k.poly([(1066, 246), (1124, 242), (1130, 266), (1066, 266)], coat, 1.2, .8)
    # fender
    k.poly(curve([(106, 306), (124, 284), (150, 268), (184, 260)], 5) + [(600, 262), (1050, 262), (1132, 264), (1132, 276), (1050, 274), (600, 276), (188, 274), (150, 284), (120, 312)],
           FOL_L, 1.2, .8)
    k.poly([(1036, 274), (1132, 274), (1128, 312), (1086, 286), (1036, 280)], coat, 1.1, .7)
    # tall turret with its flat plates
    k.dark([(540, 176), (870, 176), (880, 196), (540, 196)], .5, 4)
    k.tube((434, 124), (460, 124), 5, col=GREY_D)
    k.tube((458, 126), (490, 126), 13, 12, col=GREY)
    k.tube((488, 130), (534, 130), 9, col=GREY_D)
    k.poly([(526, 88), (544, 82), (542, 164), (528, 160)], FOL_L, 1.1, .8)
    k.poly([(546, 178), (546, 76), (680, 57), (836, 63), (872, 178)], coat, 1.18, .82)
    k.poly([(546, 178), (546, 76), (680, 57), (654, 178)], coat, 1.35, 1.0, ink=.4)
    k.poly([(760, 60), (836, 63), (872, 178), (773, 178)], coat, .95, .68, ink=.4)
    k.poly([(546, 76), (680, 57), (836, 63), (814, 47), (690, 42), (572, 62)], FOL_L, 1.25, 1.05, ink=.8)
    k.poly([(690, 49), (706, 38), (752, 38), (770, 50)], FOL_L, 1.2, .8, ink=.8)
    k.poly([(682, 97), (752, 97), (752, 110), (712, 112), (700, 118), (690, 112)], FOL_L, 1.1, .8, ink=.7)
    k.line([(692, 104), (742, 104)], 4, INK)
    k.bolts((556, 170), (648, 170), 7, 3)
    k.bolts((666, 170), (764, 170), 6, 3)
    k.bolts((786, 170), (860, 170), 5, 3)
    k.bolts((556, 84), (672, 66), 7, 3)
    k.bolts((690, 66), (752, 68), 5, 3)
    return k.done(), 3.84


def fcm36():
    """FCM 36. Units of a side plate (wwii.site, level ground put in), 1385 = 4.46 m, height 2.20 m: welded hull of
    sloped plates, skirt over the springs, sprocket at the rear, angular turret with the fixed upper cupola."""
    k = Kit((-6, 0, 1412, 730), 1200 / 1412, 345)
    coat = patches(k, 45, .42, 150)
    low = patches(k, 46, .35, 170)
    path = curve([(96, 424), (300, 438), (700, 440), (1100, 438), (1240, 432), (1320, 428)], 6) + oval(1302, 502, 82, None, -60, 62, 14) + \
        [(1210, 676), (1120, 690)] + [(330, 690), (200, 650)] + oval(94, 490, 74, None, 124, 268, 14)
    track(k, [(x + 6, y - 14) for x, y in path], 24, 28, far=True)
    k.poly([(90, 400), (1380, 400), (1300, 560), (1190, 620), (220, 620), (120, 520)], INK, rim=0, ink=0)
    k.disc(94, 490, 62, low, top=1.2, bot=.75)
    k.disc(94, 490, 44, low, top=.95, bot=1.05, ink=.5)
    k.disc(94, 490, 20, FOL_L)
    k.disc(94, 490, 8, FOL)
    k.disc(1290, 500, 70, low, top=1.15, bot=.75)
    for i in range(18):
        a = i * pi / 9
        k.disc(1290 + 71 * cos(a), 500 + 71 * sin(a), 6, CHAIN, ink=.5)
    k.disc(1290, 500, 46, low, top=1.1, bot=.9, ink=.6)
    k.disc(1290, 500, 26, FOL_L)
    # nine wheels, eight of them in four bogies
    k.disc(196, 612, 34, RUBBER)
    k.disc(196, 612, 22, FOL)
    for c in (380, 628, 865, 1100):
        for sx in (-1, 1):
            roadwheel(k, c + sx * 62, 646, 34, FOL, tyre=.3)
        k.poly([(c - 78, 636), (c - 40, 616), (c + 40, 616), (c + 78, 636), (c + 70, 652), (c + 34, 634), (c - 34, 634), (c - 70, 652)], low, 1.3, .85)
        k.disc(c - 62, 644, 7, FOL_L)
        k.disc(c + 62, 644, 7, FOL_L)
    track(k, path, 24, 28)
    # skirt: strut plate in front, vertical plate and the inward lower edge
    k.poly([(70, 402), (1184, 402), (1184, 436), (300, 436), (76, 420)], coat, .8, .6)
    for x in (358, 508, 672, 830, 984, 1128):
        k.poly([(x - 16, 430), (x + 16, 430), (x + 10, 456), (x - 10, 456)], coat, .8, .6, ink=.6)
    k.poly([(238, 462), (270, 448), (296, 452), (292, 572), (238, 566), (206, 592), (190, 588)], low, 1.25, .85)
    k.poly([(334, 494), (1182, 486), (1186, 566), (300, 580)], low, 1.25, .95)
    k.poly([(300, 580), (1186, 566), (1190, 600), (1100, 618), (380, 630), (190, 600), (240, 566), (292, 574)], low, .88, .62)
    k.seam([(318, 546), (1184, 536)])
    for x in (328, 512, 752, 984):
        k.poly([(x - 22, 546), (x + 22, 545), (x + 22, 570), (x - 22, 571)], low, 1.1, .9, ink=.5)
        k.tube((x - 8, 541), (x + 8, 541), 4, col=INK)
    # hull: long sloped plates
    k.poly([(74, 384), (200, 368), (300, 360), (1182, 352), (1378, 392), (1380, 408), (1184, 410), (300, 416), (140, 416), (72, 400)], coat, 1.2, .72)
    k.poly([(84, 372), (200, 350), (300, 344), (302, 360), (200, 368), (74, 384)], FOL_L, 1.2, 1.0)
    k.poly(curve([(90, 372), (120, 356), (160, 350), (190, 356)]) + [(196, 364), (92, 378)], coat, 1.2, .8)
    k.poly([(252, 356), (330, 276), (344, 280), (300, 354)], coat, .75, .5)
    k.poly([(300, 362), (352, 256), (1060, 256), (1190, 318), (1378, 390), (1182, 392), (700, 398)], coat, 1.2, .84)
    k.poly([(300, 360), (352, 256), (470, 256), (410, 350)], coat, 1.4, 1.08, ink=.5)
    k.poly([(334, 308), (388, 308), (384, 322), (332, 324)], INK, rim=.4, ink=.6)
    k.seam([(470, 258), (384, 354)])
    k.seam([(1184, 318), (1186, 392)])
    roof(k, (352, 256), (1060, 256), 20, 16)
    k.poly([(1040, 238), (1066, 240), (1240, 314), (1190, 318), (1060, 258)], FOL_L, 1.1, .95)
    # tools, louvres of the engine room, hatch, exhaust
    k.poly([(500, 300), (724, 300), (724, 352), (500, 352)], coat, .7, .62, ink=.6)
    k.tube((504, 312), (690, 312), 8, col=GREY_D)
    k.tube((504, 334), (690, 334), 5, col=WOOD)
    k.poly([(686, 304), (722, 306), (722, 346), (686, 342)], (112, 116, 112), 1.1, .7)
    for x in (532, 672):
        k.poly([(x - 5, 298), (x + 5, 298), (x + 5, 354), (x - 5, 354)], FOL_L, 1.1, .8, ink=.6)
    k.tube((480, 376), (654, 376), 4, col=STEEL)
    k.line(oval(668, 376, 11, None, 40, 320, 14), 6, STEEL)
    k.poly([(746, 254), (1006, 254), (1018, 362), (732, 362)], FOL_L, 1.1, .75)
    for i in range(8):
        k.line([(752 - i * 2, 268 + i * 11), (1004 + i * 1.3, 268 + i * 11)], 5, INK)
    for x in (838, 924):
        k.line([(x, 256), (x, 360)], 5, FOL)
    k.poly(curve([(1052, 362), (1056, 330), (1078, 314), (1102, 326), (1108, 362)]), coat, 1.25, .8, ink=.7)
    k.tube((996, 262), (1000, 232), 9, col=(104, 68, 52))
    k.tube((994, 228), (1060, 230), 10, col=(104, 68, 52))
    k.tube((1054, 229), (1112, 252), 10, col=(104, 68, 52))
    k.tube((1104, 246), (1250, 306), 26, col=(132, 82, 58))
    k.tube((1244, 304), (1290, 322), 9, col=(104, 68, 52))
    # turret
    k.dark([(370, 230), (830, 232), (850, 262), (370, 262)], .55, 5)
    k.tube((820, 226), (820, 254), 6, col=GREY_D)
    k.tube((800, 224), (846, 224), 5, col=GREY_D)
    k.tube((272, 200), (352, 200), 15, col=FOL)
    k.tube((258, 174), (310, 174), 5, col=GREY_D)
    k.tube((300, 176), (352, 176), 13, col=FOL_L)
    k.disc(274, 200, 5, INK, 14, rim=0)
    k.poly(curve([(396, 132), (366, 156), (346, 190), (352, 222), (376, 242)]) + [(420, 242), (420, 132)], coat, 1.1, .7)
    k.poly([(400, 138), (478, 110), (482, 88), (494, 34), (684, 34), (822, 244), (376, 244), (360, 206)], coat, 1.2, .84)
    k.poly([(360, 206), (402, 138), (466, 236), (440, 244), (376, 244)], coat, 1.45, 1.1, ink=.5)
    k.poly([(686, 36), (822, 244), (684, 244)], coat, .82, .62, ink=.5)
    k.seam([(480, 110), (686, 108)])
    k.poly([(494, 34), (684, 34), (668, 20), (510, 20)], FOL_L, 1.25, 1.05, ink=.8)
    k.poly([(402, 138), (478, 110), (482, 96), (420, 120)], FOL_L, 1.2, 1, ink=.5)
    for y in (50, 130):
        k.poly([(590, y), (674, y), (674, y + 60), (584, y + 60)], coat, 1.35, .9, ink=.8)
        k.poly([(612, y + 20), (654, y + 20), (654, y + 34), (610, y + 34)], INK, rim=.4, ink=.5)
        for a, b in (((590, y), (612, y + 20)), ((674, y), (654, y + 20)), ((584, y + 60), (610, y + 34)), ((674, y + 60), (654, y + 34))):
            k.line([a, b], 2.4, INK, 150)
    k.disc(806, 204, 8, FOL_L)
    return k.done(), 4.46


def renault_r40():
    """Renault R40: R35 hull and turret with the long 37 mm SA 38 on the AMX suspension - twelve small wheels a side
    on vertical springs behind a skirt, four return rollers. Units of a side plate (wwii.site),
    1147 = 4.20 m; the plate has the upper hull too low, so its height and the turret follow the R35 (2.13 m)."""
    k = Kit((26, -50, 1186, 582), 1200 / 1160, 344)
    coat = patches(k, 91, .42, 130)
    low = patches(k, 92, .5, 130)
    path = curve([(150, 312), (300, 308), (480, 301), (740, 302), (900, 314), (1030, 334)], 6) + oval(1098, 408, 74, None, -76, 58, 14) + \
        [(1014, 548), (222, 548)] + oval(130, 392, 80, None, 128, 276, 14)
    track(k, [(x + 5, y - 20) for x, y in path], 18, 20, far=True)
    k.poly([(150, 292), (1160, 288), (1140, 420), (1010, 520), (220, 520), (180, 420)], INK, rim=0, ink=0)
    # sprocket, idler, rollers, the row of wheels
    k.disc(130, 392, 68, low, top=1.1, bot=.75)
    for i in range(18):
        a = i * pi / 9
        k.disc(130 + 69 * cos(a), 392 + 69 * sin(a), 5, CHAIN, ink=.5)
    k.disc(130, 392, 50, low, top=1.1, bot=.9, ink=.5)
    for i in range(8):
        a = i * pi / 4 + .2
        k.line([(130 + 24 * cos(a), 392 + 24 * sin(a)), (130 + 62 * cos(a), 392 + 62 * sin(a))], 4, INK)
    k.disc(130, 392, 23, FOL_L)
    roadwheel(k, 1098, 410, 64, FOL, tyre=.16, hub=.28, bolts=8)
    for i in range(12):
        x = 230 + i * 69.3
        k.disc(x, 514, 26, RUBBER)
        k.disc(x, 514, 18, FOL, top=1.1, bot=.8, ink=.6)
        k.disc(x, 514, 6, FOL_L)
    track(k, path, 18, 20)
    for x, y in ((235, 344), (480, 335), (740, 335), (1000, 360)):
        k.disc(x, y, 23, FOL, top=1.2, bot=.7)
        k.disc(x, y, 10, FOL_L)
    # skirt with the cut-outs under the middle rollers
    cut = lambda c: curve([(c - 34, 361), (c - 31, 392), (c - 20, 416), (c, 424), (c + 20, 416), (c + 31, 392), (c + 34, 361)], 5)
    k.poly([(276, 362)] + cut(480) + cut(740) + [(962, 361), (984, 388), (1022, 470), (1014, 494), (990, 500), (206, 500), (180, 484), (212, 420), (236, 388)],
           low, 1.22, .72)
    k.seam([(236, 392), (446, 390)])
    k.seam([(514, 390), (706, 390)])
    k.seam([(774, 390), (982, 390)])
    k.bolts((222, 484), (1000, 484), 18, 3)
    for x in (256, 424, 540, 640, 830, 940):
        k.poly([(x - 14, 404), (x + 14, 404), (x + 14, 412), (x - 14, 412)], FOL_L, 1, .7, ink=.6)
    # hull: the R35 upper works
    k.poly([(150, 258), (372, 252), (372, 280), (110, 284)], FOL_L, 1.15, .95)
    k.poly(curve([(346, 276), (352, 234), (364, 206), (380, 182), (412, 175)]) + [(500, 169), (745, 167), (900, 169), (950, 180), (1004, 229), (1012, 273)],
           coat, 1.2, .8)
    k.poly([(396, 180), (450, 151), (740, 143), (905, 149), (950, 177), (900, 173), (745, 171), (500, 173)], FOL_L, 1.2, 1.0)
    k.poly(curve([(346, 276), (352, 234), (364, 206), (380, 182), (412, 175)]) + [(442, 173), (404, 211), (386, 273)], coat, 1.45, 1.1, ink=.4)
    k.poly([(356, 224), (382, 219), (378, 245), (354, 250)], coat, 1.3, .9, ink=.6)
    k.line([(360, 237), (376, 233)], 4, INK)
    k.seam([(752, 172), (756, 271)])
    for i in range(6):
        k.line([(790 + i * 19, 154), (798 + i * 19, 168)], 4, INK)
    k.tube((500, 232), (700, 227), 3.5, col=WOOD, ink=.8)
    k.tube((548, 253), (690, 249), 3.5, col=WOOD, ink=.8)
    for x in (490, 566, 690):
        k.poly([(x - 5, 216), (x + 5, 216), (x + 5, 268), (x - 5, 268)], FOL_L, 1.1, .8, ink=.6)
    k.tube((770, 229), (930, 227), 18, col=(132, 82, 58))
    k.tube((930, 227), (984, 216), 9, col=(104, 68, 52))
    k.tube((976, 219), (1016, 193), 8, col=(104, 68, 52))
    k.poly([(64, 304), (92, 286), (130, 278), (480, 276), (1120, 272), (1170, 302), (1164, 312), (1112, 286), (480, 290), (136, 292), (74, 314)], FOL_L, 1.2, .85)
    # turret: same casting as the R35, in this drawing's scale
    o = k.k
    sub = Kit((300, -6, 1060, 270), o * .79 / SS, 345)
    turret_apx(sub, patches(sub, 93, .45, 170), 0, 0, True)
    k.dark([(470, 152), (760, 150), (770, 178), (470, 180)], .5, 5)
    x, y = k.px((476 + (300 - 571) * .79, 167 + (-6 - 253) * .79))
    k.im.alpha_composite(sub.im, (int(x), int(y)))
    return k.done(), 4.2


# ---------------------------------------------------------------- parts shared by the later aircraft

DGREEN, DEARTH, SKYG = (70, 82, 56), (120, 98, 68), (170, 182, 176)
SEAG, SLATE = (88, 98, 108), (96, 108, 84)
GUN = (46, 48, 54)
RAF = ((1, (206, 170, 60)), (.78, (38, 54, 98)), (.5, (222, 224, 218)), (.28, (166, 48, 40)))
FRANCE = ((1, (172, 46, 42)), (.68, (222, 224, 220)), (.36, (48, 74, 128)))


def camo(k, belly, cols, under, seed, size=95, soft=2.5, squash=1.0):
    """Patches of any number of colours with curved edges over the under side; belly: points (x, y)."""
    rng, high = np.random.default_rng(seed), k.h - k.room
    n = np.zeros((high, k.w))
    for s, amp in ((size, 1.0), (size * .5, .3)):
        sx, sy = max(2, s * k.k), max(2, s * k.k * squash)
        g = Image.fromarray(rng.normal(0, 1, (int(high / sy) + 4, int(k.w / sx) + 4)).astype("float32"))
        n += amp * np.asarray(g.resize((k.w, high), Image.Resampling.BICUBIC, box=(.5, .5, .5 + k.w / sx, .5 + high / sy)))
    rgb = np.ones((high, k.w, 1)) * np.array(cols[0], float)
    for i, c in enumerate(cols[1:], 1):
        t = np.clip((n - np.quantile(n, i / len(cols))) * size * k.k / (soft * SS * 1.6) + .5, 0, 1)[..., None]
        rgb = rgb * (1 - t) + np.array(c) * t
    yy, xx = np.mgrid[k.room:k.h, 0:k.w]
    bx, by = zip(*belly)
    t = np.clip((yy / k.k + k.y0 - np.interp(xx / k.k + k.x0, bx, by)) * k.k / (soft * SS) + .5, 0, 1)[..., None]
    return Image.fromarray(mirrored((rgb * (1 - t) + np.array(under) * t).astype("uint8"), k.room))


def roundel(k, coat, x, y, r, rings=RAF):
    d = ImageDraw.Draw(coat)
    X, Y = k.px((x, y))
    for f, col in rings:
        q = r * f * k.k
        d.ellipse((X - q, Y - q, X + q, Y + q), fill=col)


def stripes(k, coat, xs, y0, y1, cols, slant=0.0):
    """Upright bands between the given xs, painted on the coat."""
    d = ImageDraw.Draw(coat)
    for a, b, c in zip(xs, xs[1:], cols):
        d.polygon([k.px(p) for p in ((a, y0), (b, y0), (b + slant * (y1 - y0), y1), (a + slant * (y1 - y0), y1))], fill=c)


def wing(k, up, low, top, under, rim=7, seams=()):
    """Near wing seen almost edge on, rising towards us: under side, and a lit strip of the upper side."""
    u, w = curve(up), curve(low)
    k.dark([(x, y - rim * .4) for x, y in u] + w, .4, 5)
    k.poly(u + w, under, 1.14, .76)
    cx = (up[0][0] + up[-1][0]) / 2
    k.poly(u + [(x + (cx - x) * rim / 90, y + rim * min(1, 4 * min(i + 1, len(u) - i) / len(u))) for i, (x, y) in reversed(list(enumerate(u)))],
           top, 1.5, 1.15, ink=0, rim=.5)
    for s in seams:
        k.seam(s)


def finned(k, pts, coat, hinge=(), ribs=(), smooth=True):
    """Fin with rudder: outline, hinge line, ribs as (y, x0, x1)."""
    k.poly(curve(pts) if smooth else pts, coat, 1.2, .84)
    if hinge:
        k.seam(hinge)
    for y, a, b in ribs:
        k.seam([(a, y), (b, y)])


def tailwheel(k, x, y, r, top):
    k.tube(top, (x, y), r * .32, col=(108, 114, 116))
    k.disc(x, y, r, RUBBER)
    k.disc(x, y, r * .42, (138, 142, 142))


def mast(k, x, y0, y1, w, col, end=None):
    k.tube((x, y0), (x, y1), w, w * .5, col=col)
    if end:
        k.line([(x, y1), end], .9 * SS / k.k, (60, 62, 64), 170)


def cowling(k, x0, x1, top, bot, coat, bulge=.06, front=True):
    """Ring round a radial engine: x0, x1 along the aircraft, (y at front, y at back) above and below."""
    h, w = bot[1] - top[1], x1 - x0
    k.body(curve([(x0, top[0] + h * .1), (x0 + w * .06, top[0] + h * .02), (x0 + w * .3, top[0] - h * .01), (x1, top[1])]) +
           curve([(x1, bot[1]), (x0 + w * .3, bot[0] + h * .01), (x0 + w * .06, bot[0] - h * .02), (x0, bot[0] - h * .1)]), coat, lo=.5, hi=1.4)
    if front:
        k.poly([(x0, top[0] + h * .1), (x0 + w * .07, top[0] + h * .05), (x0 + w * .07, bot[0] - h * .05), (x0, bot[0] - h * .1)], INK, rim=0, ink=.5)
    k.seam([(x0 + w * .82, top[1]), (x0 + w * .82, bot[1])])


def spinner(k, tip, y, back, r, col, prop=None, pr=None, blunt=.55):
    """Propeller disc at x = prop with radius pr, then the spinner."""
    if pr:
        propeller(k, prop, y, pr)
    w = back - tip
    k.body(curve([(back, y + r), (back - w * .4, y + r * .9), (tip + w * .14, y + r * blunt), (tip, y), (tip + w * .14, y - r * blunt),
                  (back - w * .4, y - r * .9), (back, y - r)]), col, lo=.5, hi=1.7)


def stacks(k, x0, x1, y, n, r, dy=0.0, plate=True, col=(112, 84, 64)):
    """Row of exhaust stubs."""
    if plate:
        k.poly([(x0 - r, y - r * 1.5), (x1 + r, y - r * 1.5 + dy), (x1 + r, y + r * 1.7 + dy), (x0 - r, y + r * 1.7)], (44, 48, 46), 1, .7, ink=.6)
    for i in range(n):
        x = x0 + (x1 - x0) * (i + .5) / n
        s = (x1 - x0) / n * .42
        k.tube((x - s, y - r * .3 + dy * i / n), (x + s, y + r * .4 + dy * i / n), r, col=col, ink=.6)


def torpedo(k, x0, x1, y, r):
    w = x1 - x0
    k.body(curve([(x1 - r, y + r * .25), (x0 + w * .68, y + r), (x0 + r, y + r), (x0 + r * .3, y + r * .75), (x0, y), (x0 + r * .3, y - r * .75),
                  (x0 + r, y - r), (x0 + w * .68, y - r), (x1 - r, y - r * .25)]), (104, 110, 112), lo=.42, hi=1.5)
    k.poly([(x1 - r * 2.4, y - r * .5), (x1 - r * 1.7, y - r * 1.1), (x1 - r * .4, y - r * 1.1), (x1 - r * .4, y + r * 1.1), (x1 - r * 1.7, y + r * 1.1),
            (x1 - r * 2.4, y + r * .5)], (84, 90, 92), 1.1, .7)
    k.seam([(x0 + w * .2, y - r), (x0 + w * .2, y + r)])


# the units of each function are the pixels of the side view named in it (airwar.ru, 1200 px wide), nose left


def swordfish():
    """Fairey Swordfish Mk I with torpedo: swordf-1, 793 = 10.87 m."""
    k = Kit((190, 0, 1002, 312), 1200 / 812, 195)
    coat = camo(k, ((0, 128), (300, 130), (600, 132), (830, 128), (935, 118), (936, 400), (1200, 400)), (SEAG, SLATE), SKYG, 5)
    roundel(k, coat, 690, 138, 27)
    stripes(k, coat, (846, 862, 878, 894), 62, 104, ((166, 48, 40), (222, 224, 218), (38, 54, 98)))
    k.disc(384, 262, 27, (32, 32, 36), top=1.1, bot=.8)
    torpedo(k, 254, 614, 216, 16)
    for a, b, w in (((380, 54), (356, 88), 3), ((372, 54), (398, 172), 3.4), ((455, 56), (450, 172), 3.4), ((494, 48), (494, 100), 4), ((440, 60), (415, 90), 2.5)):
        k.tube(a, b, w, col=mix(SEAG, INK, .25))
    finned(k, [(828, 110), (833, 84), (850, 50), (880, 21), (905, 11), (935, 12), (964, 27), (978, 50), (984, 92), (993, 135), (992, 149), (940, 169), (900, 168)],
           coat, [(882, 22), (928, 56), (933, 168)], [(y, 934, 978 + (y - 40) * .1) for y in (36, 58, 80, 102, 124, 146)])
    for y in (45, 70, 90):
        k.seam([(866 - y * .3, y), (922, y)])
    top = curve([(277, 104), (300, 93), (340, 84), (420, 76), (495, 68), (504, 74), (510, 91)]) + [(610, 92), (630, 94)] + curve([(720, 101), (828, 110), (930, 122)])
    k.body(top + curve([(933, 169), (800, 178), (700, 183), (620, 188), (520, 192), (400, 192), (310, 190), (277, 186)]), coat, lo=.55)
    for x, a, b in ((341, 86, 191), (490, 78, 192), (630, 96, 187), (664, 124, 184), (728, 122, 181), (800, 124, 178), (872, 124, 173)):
        k.seam([(x, a), (x, b)])
    k.seam([(480, 119), (630, 121), (930, 124)])
    k.seam([(300, 120), (480, 118)])
    # crew in the open cockpits, gun
    for x in (524, 556, 588):
        k.disc(x, 87, 6.5, (48, 46, 44), ink=.7)
    k.poly([(508, 91), (608, 92), (608, 98), (508, 97)], (40, 42, 40), 1, .8, ink=.5)
    glazing(k, [(496, 68), (508, 70), (512, 90), (503, 88)], SEAG, bar=1.2)
    k.tube((598, 80), (668, 65), 1.8, col=GUN, ink=.7)
    cowling(k, 231, 278, (94, 92), (196, 197), (112, 84, 62))
    spinner(k, 200, 144, 231, 13, GUN, 220, 122)
    # undercarriage, struts, wires, wings
    k.tube((318, 186), (366, 246), 5, col=SKYG)
    k.tube((398, 192), (378, 246), 5, col=SKYG)
    k.disc(372, 276, 29, RUBBER)
    k.disc(372, 276, 14, (138, 142, 142))
    k.disc(372, 276, 5, GREY)
    for a, b in (((394, 58), (464, 170)), ((468, 58), (404, 170))):
        k.line([a, b], 1.3, (50, 54, 58))
    wing(k, [(387, 184), (400, 173), (430, 170), (480, 177), (527, 190)], [(527, 191), (460, 194), (400, 193), (387, 186)], SLATE, SKYG, 5)
    k.tube((389, 52), (404, 172), 4.6, col=SKYG)
    k.tube((469, 54), (468, 176), 4.6, col=SKYG)
    wing(k, [(348, 47), (365, 33), (385, 20), (410, 18), (470, 25), (520, 36), (541, 45)], [(541, 46), (524, 58), (460, 60), (400, 60), (362, 57), (348, 48)], SEAG, SKYG, 9)
    k.seam([(500, 36), (504, 58)])
    k.tube((872, 122), (886, 166), 3, col=SKYG)
    tailplane(k, 860, 974, 120, 10, SEAG, SKYG)
    tailwheel(k, 900, 188, 11, (893, 170))
    return k.done(), 10.87


def skua():
    """Blackburn Skua Mk II: skua-1, 882 = 10.85 m, wheels up."""
    k = Kit((164, 2, 1066, 312), 1200 / 902, 181)
    coat = camo(k, ((0, 172), (300, 174), (860, 178), (1056, 172)), (SEAG, SLATE), SKYG, 11)
    roundel(k, coat, 756, 178, 33)
    stripes(k, coat, (880, 895, 910, 925), 90, 142, ((166, 48, 40), (222, 224, 218), (38, 54, 98)))
    mast(k, 582, 82, 33, 3, SEAG, (916, 14))
    for a, b in (((765, 222), (838, 256)), ((826, 214), (840, 256))):
        k.tube(a, b, 2.2, col=(96, 102, 104))
    k.line(curve([(838, 256), (846, 262), (842, 272), (832, 272)]), 4, INK)
    finned(k, [(866, 154), (872, 110), (886, 66), (906, 30), (922, 14), (937, 11), (955, 18), (969, 40), (974, 72), (977, 120), (978, 154)], coat,
           [(918, 16), (918, 152)], [(y, 920, 966 if y < 50 else 972) for y in (42, 64, 86, 108, 130)])
    top = curve([(290, 126), (370, 120), (410, 116), (490, 116), (560, 122), (640, 131), (690, 133), (770, 139), (860, 151), (930, 151), (1000, 152), (1045, 161), (1055, 172)])
    k.body(top + curve([(1055, 173), (1046, 190), (985, 207), (940, 210), (905, 216), (862, 211), (755, 224), (640, 240), (550, 246), (420, 243), (370, 240), (290, 235)]), coat, lo=.55)
    for x, a, b in ((368, 120, 240), (495, 118, 178), (580, 124, 180), (648, 132, 238), (693, 134, 230), (766, 138, 222), (860, 151, 211), (934, 152, 210)):
        k.seam([(x, a), (x, b)])
    k.seam([(300, 144), (640, 148), (860, 156)])
    for x in (453, 535, 621):
        k.poly([(x - 7, 158), (x + 7, 158), (x + 7, 165), (x - 7, 165)], INK, rim=.3, ink=.4)
    k.tube((672, 128), (742, 126), 2, col=GUN, ink=.7)
    glazing(k, [(417, 113), (435, 76), (490, 77), (560, 79), (636, 83), (648, 90), (643, 131), (560, 122), (492, 116), (440, 116)], SEAG,
            bars=[[(438, 76), (440, 116)], [(490, 77), (492, 116)], [(548, 79), (549, 121)], [(580, 80), (581, 124)], [(628, 83), (627, 129)], [(436, 88), (643, 96)]],
            heads=[(464, 95, 9), (604, 103, 9)], bar=2.6)
    cowling(k, 218, 300, (127, 124), (226, 236), (112, 84, 62))
    k.poly([(278, 125), (300, 124), (300, 237), (278, 234)], coat, 1.15, .8)
    for y in range(134, 232, 16):
        k.seam([(280, y), (298, y)])
    k.poly(curve([(276, 238), (300, 241), (324, 237)]) + [(318, 230), (280, 230)], SKYG, 1, .7)
    spinner(k, 173, 174, 218, 17, GUN, 207, 128)
    wing(k, [(398, 229), (424, 196), (446, 180), (480, 176), (526, 184), (584, 210), (644, 242)], [(644, 243), (560, 247), (480, 247), (420, 242), (398, 231)], SLATE, SKYG, 9,
         ([(436, 190), (424, 240)], [(500, 184), (556, 244)], [(420, 212), (582, 214)]))
    k.poly([(480, 247), (616, 243), (616, 257), (520, 262)], SKYG, .95, .65)
    tailplane(k, 944, 1026, 158, 10, SLATE, SKYG)
    tailwheel(k, 970, 226, 12, (958, 208))
    return k.done(), 10.85


def beaufort():
    """Bristol Beaufort Mk I: beaufort-1, 877 = 13.49 m, wheels up."""
    k = Kit((132, 2, 1050, 290), 1200 / 918, 191)
    coat = camo(k, ((0, 160), (300, 165), (600, 160), (880, 158), (1040, 150)), (DGREEN, DEARTH), SKYG, 23)
    roundel(k, coat, 742, 160, 29)
    stripes(k, coat, (908, 924, 940, 956), 62, 108, ((166, 48, 40), (222, 224, 218), (38, 54, 98)))
    mast(k, 396, 76, 17, 3.6, DGREEN, (944, 44))
    mast(k, 580, 80, 30, 2.2, DGREEN)
    k.tube((140, 156), (178, 158), 2, col=GUN, ink=.7)
    k.tube((640, 99), (680, 98), 2, col=GUN, ink=.7)
    # turret behind the high fuselage
    glazing(k, curve([(610, 110), (612, 84), (624, 73), (638, 78), (649, 92), (652, 112)]) + [(640, 124), (612, 122)], DGREEN,
            bars=[[(624, 74), (626, 122)], [(638, 78), (640, 122)], [(611, 96), (650, 96)]], bar=2)
    finned(k, [(880, 122), (908, 86), (930, 58), (954, 34), (974, 15), (993, 10), (1012, 20), (1030, 50), (1037, 86), (1040, 116), (1036, 146), (1000, 160)], coat,
           [(954, 36), (970, 90), (983, 94), (981, 170)], [(y, 970 + (y > 90) * 16, 1026 if y < 50 else 1036) for y in (34, 52, 70, 88, 110, 130)])
    top = curve([(163, 160), (176, 142), (200, 123), (240, 112), (272, 109)]) + curve([(276, 108), (290, 91), (306, 80), (340, 75), (390, 72), (480, 73), (600, 78), (610, 84)]) + \
        [(612, 118), (652, 120), (656, 106)] + curve([(720, 111), (790, 115), (880, 120), (980, 122), (1036, 124)])
    k.body(top + curve([(1040, 122), (1036, 146), (1016, 167), (980, 172), (900, 186), (800, 196), (700, 206), (600, 213), (450, 215), (300, 213), (216, 207), (196, 196), (178, 178), (163, 162)]), coat, lo=.55)
    for x, a, b in ((416, 74, 120), (600, 80, 212), (786, 116, 198), (896, 122, 186), (668, 140, 208)):
        k.seam([(x, a), (x, b)])
    k.seam([(420, 124), (610, 125), (656, 138), (980, 141)])
    k.seam([(530, 80), (530, 124), (566, 124), (566, 80)])
    for x, y in ((432, 105), (549, 108)):
        k.disc(x, y, 11, (84, 104, 116), top=1.3, bot=.7)
    glazing(k, curve([(163, 159), (176, 142), (200, 123), (240, 112), (272, 109)]) + [(268, 132), (252, 158), (204, 160)], DGREEN,
            bars=[[(204, 121), (204, 160)], [(228, 114), (230, 159)], [(252, 111), (252, 158)], [(174, 146), (270, 126)]], heads=[(214, 143, 6)], bar=2)
    glazing(k, [(166, 164), (204, 164), (204, 198), (196, 196), (180, 180)], DGREEN, bars=[[(180, 164), (204, 188)]], bar=1.8)
    glazing(k, [(277, 109), (291, 91), (306, 80), (340, 75), (372, 73), (372, 114), (300, 116)], DGREEN,
            bars=[[(306, 80), (300, 116)], [(322, 77), (322, 115)], [(350, 74), (350, 115)], [(290, 92), (372, 88)]], heads=[(337, 95, 7)], bar=2.2)
    # nacelle, engine, wing
    nac = [(340, 132), (420, 130), (540, 160)] + curve([(528, 172), (512, 190), (488, 204), (442, 214)]) + [(428, 222), (420, 231), (357, 229), (348, 214)]
    k.dark([(x + 3, y + 5) for x, y in nac], .35, 5)
    k.body(nac, camo(k, ((0, 164), (600, 160)), (DEARTH, DGREEN), SKYG, 4), lo=.55)
    k.seam([(357, 205), (486, 204)])
    cowling(k, 280, 350, (134, 132), (214, 216), camo(k, ((0, 176), (600, 176)), (DGREEN, DEARTH), SKYG, 8))
    k.poly(curve([(272, 146), (279, 136), (292, 133)]) + curve([(292, 216), (279, 213), (272, 204)]), (124, 92, 66), 1.1, .7)
    k.tube((284, 174), (350, 176), 5.5, col=(112, 84, 64))
    spinner(k, 243, 174, 273, 16, GUN, 270, 108)
    wing(k, [(355, 158), (366, 146), (396, 121), (422, 114), (468, 115), (500, 125), (530, 144), (558, 165)], [(558, 167), (500, 169), (440, 163), (400, 163), (356, 160)], DGREEN, SKYG, 8,
         ([(398, 124), (390, 162)], [(462, 117), (512, 166)], [(376, 144), (524, 144)]))
    k.poly(curve([(540, 152), (580, 158), (622, 167)]) + curve([(622, 168), (580, 168), (556, 166)]), coat, 1.1, .85, ink=.6)
    tailplane(k, 886, 1000, 121, 11, DGREEN, SKYG)
    tailwheel(k, 910, 210, 15, (900, 186))
    return k.done(), 13.9


def blenheim1():
    """Bristol Blenheim Mk I, short glazed nose: blenh-1, 840 = 12.1 m, wheels up."""
    k = Kit((172, 2, 1030, 300), 1200 / 858, 140)
    coat = camo(k, ((0, 205), (300, 210), (600, 200), (880, 176), (1022, 160)), (DGREEN, DEARTH), SKYG, 37)
    roundel(k, coat, 734, 170, 30)
    stripes(k, coat, (886, 901, 916, 931), 72, 118, ((166, 48, 40), (222, 224, 218), (38, 54, 98)))
    mast(k, 447, 128, 48, 2.6, DGREEN, (922, 38))
    k.tube((640, 119), (680, 104), 2, col=GUN, ink=.7)
    finned(k, [(852, 130), (874, 106), (900, 66), (925, 35), (945, 15), (965, 10), (985, 22), (1003, 55), (1012, 95), (1020, 145), (1000, 160)], coat,
           [(925, 36), (933, 88), (953, 90), (952, 188)], [(y, 956, 992 + (y - 34) * .3) for y in (34, 52, 70, 90, 108, 126)])
    glazing(k, curve([(590, 128), (591, 108), (604, 98), (628, 99), (639, 110), (640, 130)]), DGREEN, bars=[[(604, 98), (605, 130)], [(626, 99), (627, 130)]], bar=2, heads=[(616, 113, 6)])
    top = curve([(180, 205), (204, 180), (230, 154), (250, 138), (274, 129), (298, 125)]) + curve([(340, 125), (590, 126), (720, 127), (860, 127), (950, 130), (1018, 136)])
    k.body(top + curve([(1020, 146), (1016, 164), (1000, 180), (960, 189), (900, 198), (800, 210), (700, 222), (600, 232), (500, 240), (400, 244), (290, 244), (230, 240), (202, 232), (180, 207)]), coat, lo=.55)
    for x, a, b in ((342, 126, 146), (588, 128, 232), (648, 144, 226), (678, 126, 222), (772, 128, 212), (866, 130, 200)):
        k.seam([(x, a), (x, b)])
    k.seam([(480, 144), (680, 144), (950, 146)])
    k.seam([(560, 182), (860, 184)])
    glazing(k, curve([(180, 205), (204, 180), (230, 154), (250, 138), (274, 129), (298, 125)]) + [(298, 134), (262, 150), (252, 176), (206, 207)], DGREEN,
            bars=[[(204, 180), (228, 190)], [(218, 167), (244, 178)], [(231, 154), (256, 164)], [(250, 138), (262, 150)], [(274, 129), (280, 142)], [(206, 207), (298, 128)]],
            heads=[(266, 143, 5)], bar=2)
    glazing(k, [(181, 209), (206, 209), (220, 212), (218, 236), (202, 231)], DGREEN, bars=[[(204, 209), (218, 226)]], bar=1.8)
    nac = [(318, 142), (420, 150), (560, 188)] + curve([(498, 200), (480, 212), (458, 230), (430, 240), (380, 239)]) + [(318, 236)]
    k.dark([(x + 3, y + 5) for x, y in nac], .35, 5)
    k.body(nac, camo(k, ((0, 194), (600, 188)), (DEARTH, DGREEN), SKYG, 4), lo=.55)
    k.seam([(330, 204), (490, 202)])
    cowling(k, 256, 326, (145, 141), (234, 236), camo(k, ((0, 190), (600, 190)), (DGREEN, DEARTH), SKYG, 9))
    k.poly(curve([(249, 158), (255, 148), (268, 144)]) + curve([(268, 235), (255, 231), (249, 220)]), (124, 92, 66), 1.1, .7)
    for y in (152, 178, 204):
        k.disc(279, y, 4.5, coat, 3, top=1.3, ink=.5)
    k.tube((276, 224), (326, 226), 4.6, col=(112, 84, 64))
    spinner(k, 230, 188, 251, 9, GUN, 241, 108)
    wing(k, [(328, 188), (345, 161), (370, 144), (400, 138), (440, 141), (466, 151), (502, 172), (556, 194)], [(556, 196), (500, 199), (400, 201), (340, 198), (328, 190)], DGREEN, SKYG, 9,
         ([(372, 146), (356, 199)], [(446, 145), (492, 198)], [(350, 170), (490, 170)]))
    k.poly(curve([(530, 176), (580, 180), (620, 186)]) + curve([(618, 188), (590, 194), (552, 196)]), coat, 1.1, .85, ink=.6)
    tailplane(k, 852, 966, 144, 11, DGREEN, SKYG)
    tailwheel(k, 910, 214, 13, (900, 196))
    return k.done(), 12.12


def fulmar():
    """Fairey Fulmar Mk I: fulmar-1, 994 = 12.24 m, wheels up."""
    k = Kit((104, 0, 1118, 334), 1200 / 1014, 182)
    coat = camo(k, ((0, 180), (300, 190), (600, 185), (880, 170), (1110, 146)), (SEAG, SLATE), SKYG, 44, 110)
    roundel(k, coat, 800, 164, 33)
    stripes(k, coat, (962, 978, 994, 1010), 60, 112, ((166, 48, 40), (222, 224, 218), (38, 54, 98)))
    mast(k, 483, 112, 56, 4, SEAG, (986, 40))
    finned(k, [(914, 124), (948, 78), (984, 26), (1010, 14), (1040, 10), (1066, 13), (1084, 26), (1092, 50), (1098, 85), (1107, 134), (1080, 146)], coat,
           [(1030, 12), (1034, 126)], [(y, 1036, 1090 + (y - 30) * .1) for y in (30, 46, 62, 80, 100)])
    top = curve([(155, 157), (200, 146), (260, 140), (330, 137)]) + [(364, 108), (560, 111), (690, 113)] + curve([(740, 117), (805, 122), (900, 122), (1000, 124), (1104, 130)])
    k.body(top + curve([(1107, 148), (1050, 163), (1000, 178), (960, 186), (850, 207), (680, 234), (600, 246), (500, 254), (420, 256), (330, 268), (262, 260), (240, 248), (230, 237), (180, 221), (155, 209)]), coat, lo=.55)
    for x, a, b in ((266, 141, 258), (414, 152, 182), (488, 152, 182), (1030, 126, 168)):
        k.seam([(x, a), (x, b)])
    for a, b in (((560, 166), (1000, 170)), ((600, 180), (900, 184)), ((640, 196), (840, 200)), ((276, 164), (330, 164))):
        k.seam([a, b])
    k.bolts((164, 166), (258, 164), 7)
    k.poly([(231, 236), (240, 240), (242, 256), (236, 250)], INK, rim=0, ink=.6)
    stacks(k, 178, 256, 176, 3, 5)
    glazing(k, [(331, 138), (364, 107), (412, 108), (413, 168), (364, 168), (350, 146)], SEAG, bars=[[(364, 107), (364, 168)], [(364, 118), (413, 118)]], heads=[(388, 134, 10)], bar=2.6)
    glazing(k, [(489, 116), (690, 118), (690, 151), (489, 148)], SEAG, bars=[[(x, 116), (x, 150)] for x in (516, 544, 572, 600, 628, 658)], heads=[(586, 132, 8)], bar=2.6)
    k.seam([(690, 152), (805, 124)])
    k.disc(696, 135, 6, INK, rim=.3, ink=.4)
    wing(k, [(318, 228), (345, 206), (390, 186), (440, 179), (490, 182), (524, 194), (560, 218), (598, 246)], [(598, 247), (520, 248), (420, 250), (340, 246), (318, 230)], SLATE, SKYG, 9,
         ([(396, 190), (384, 248)], [(486, 184), (560, 246)], [(362, 206), (540, 208)]))
    k.poly(curve([(560, 212), (620, 222), (684, 231)]) + curve([(684, 233), (640, 240), (598, 246)]), coat, 1.1, .85, ink=.6)
    k.tube((720, 228), (830, 210), 2.4, col=(96, 102, 104))
    tailplane(k, 876, 1018, 153, 13, SEAG, SKYG)
    tailwheel(k, 1008, 203, 13, (996, 178))
    spinner(k, 113, 183, 156, 24, GUN, 142, 142, .62)
    return k.done(), 12.24


def albacore():
    """Fairey Albacore with torpedo: albacore-1, 932 = 12.14 m."""
    k = Kit((134, 2, 1088, 346), 1200 / 954, 198)
    coat = camo(k, ((0, 150), (300, 152), (600, 154), (880, 150), (990, 146), (991, 400), (1200, 400)), (SLATE, SEAG), SKYG, 52, 105)
    roundel(k, coat, 752, 164, 32)
    stripes(k, coat, (930, 946, 962, 978), 66, 118, ((166, 48, 40), (222, 224, 218), (38, 54, 98)))
    k.disc(396, 296, 28, (32, 32, 36), top=1.1, bot=.8)
    torpedo(k, 262, 636, 260, 15.5)
    k.line([(600, 60), (926, 52)], 1, (60, 62, 64), 170)
    for a, b in (((436, 70), (440, 100)), ((500, 74), (490, 100))):
        k.tube(a, b, 3.4, col=mix(SEAG, INK, .25))
    finned(k, [(872, 130), (900, 96), (926, 58), (944, 34), (962, 21), (990, 12), (1020, 12), (1048, 24), (1060, 50), (1064, 100), (1072, 160), (1060, 180)], coat,
           [(986, 14), (986, 60), (994, 64), (994, 200)], [(y, 996, 1058 + (y - 42) * .08) for y in (42, 60, 82, 104, 124, 150)])
    top = curve([(255, 117), (300, 112), (347, 99)]) + [(372, 69)] + curve([(400, 67), (555, 81), (600, 87), (636, 103), (662, 117)]) + curve([(740, 120), (870, 126), (960, 130), (1066, 150)])
    k.body(top + curve([(1077, 168), (1072, 182), (1058, 193), (992, 207), (900, 205), (800, 213), (700, 221), (560, 230), (420, 233), (330, 229), (255, 222)]), coat, lo=.55)
    for x, a, b in ((300, 114, 228), (371, 134, 200), (520, 140, 190), (720, 122, 219), (780, 124, 214), (898, 154, 205)):
        k.seam([(x, a), (x, b)])
    for a, b in (((300, 137), (660, 139)), ((300, 186), (780, 186)), ((730, 140), (900, 142))):
        k.seam([a, b])
    k.poly([(566, 152), (599, 152), (599, 170), (586, 183), (566, 183)], (70, 88, 98), 1.3, .7, ink=.7)
    glazing(k, [(347, 99), (372, 69)] + curve([(400, 67), (555, 81), (600, 87), (636, 103), (662, 117)]) + [(656, 137), (372, 130), (366, 116)], SEAG,
            bars=[[(372, 69), (372, 130)], [(412, 68), (413, 131)], [(440, 71), (440, 132)], [(478, 74), (478, 133)], [(518, 78), (518, 134)], [(560, 82), (562, 135)], [(600, 87), (606, 136)],
                  [(372, 100), (560, 104), (650, 110)]], heads=[(392, 92, 8), (498, 98, 8), (582, 108, 8)], bar=2.4)
    cowling(k, 188, 256, (119, 115), (207, 220), (112, 84, 62))
    k.poly([(247, 224), (300, 212), (352, 226), (300, 236), (248, 236)], SKYG, 1, .7)
    spinner(k, 145, 165, 189, 15, GUN, 176, 130)
    # undercarriage with its trousers
    k.disc(384, 310, 30, RUBBER)
    k.disc(384, 310, 12, (138, 142, 142))
    k.poly(curve([(344, 202), (358, 214), (365, 240), (368, 278)]) + [(400, 278)] + curve([(402, 262), (414, 246), (436, 232)]) + [(420, 200)], SKYG, 1.1, .75)
    k.seam([(364, 262), (402, 262)])
    wing(k, [(400, 206), (420, 191), (460, 189), (510, 195), (552, 211)], [(559, 226), (530, 232), (460, 234), (410, 230), (400, 216)], SLATE, SKYG, 6)
    k.seam([(526, 208), (558, 214)])
    for a, b in (((438, 84), (500, 184)), ((498, 84), (440, 184))):
        k.line([a, b], 1.3, (50, 54, 58))
    k.tube((424, 66), (427, 190), 5.4, col=SKYG)
    k.tube((506, 68), (509, 194), 5.4, col=SKYG)
    wing(k, [(395, 44), (404, 31), (440, 24), (490, 27), (530, 37), (554, 52)], [(554, 76), (540, 83), (500, 84), (430, 80), (398, 71)], SEAG, SKYG, 10, ([(400, 52), (552, 62)], [(518, 38), (518, 82)]))
    tailplane(k, 884, 1010, 140, 11, SEAG, SKYG)
    tailwheel(k, 958, 230, 14, (944, 206))
    return k.done(), 12.14


def dab(k, coat, pts, col, edge=None, w=0):
    """Flat area of paint on the coat, with a border of width w."""
    d = ImageDraw.Draw(coat)
    q = [k.px(p) for p in pts]
    d.polygon(q, fill=col)
    if edge:
        d.line(q + q[:2], fill=edge, width=max(2, round(w * k.k)), joint="curve")


def oranje(k, coat, x, y, s):
    """Dutch mark of 1939-40: orange triangle standing on its point, black edge."""
    dab(k, coat, [(x - s, y - s * .75), (x + s, y - s * .75), (x, y + s)], (222, 110, 34), (20, 20, 22), s * .2)


SAND, NGREEN, NBROWN, ORANGE = (164, 146, 104), (58, 74, 54), (98, 64, 50), (222, 110, 34)
FBLUE, FGREEN, FBROWN, FUNDER = (104, 120, 138), (84, 96, 60), (110, 84, 60), (158, 176, 190)


def fokker_g1():
    """Fokker G.1A: fokg1-1, 737 = 10.87 m, wheels up. The near boom covers the lower half of the gondola."""
    k = Kit((232, 0, 992, 232), 1200 / 760, 112)
    low = ((0, 400), (1200, 400))
    coat = camo(k, low, (NGREEN, SAND, NBROWN), NBROWN, 7, 70)
    boom = camo(k, low, (NBROWN, NGREEN, SAND), NBROWN, 15, 70)
    oranje(k, boom, 720, 118, 16)
    fin = [(866, 104), (880, 95), (894, 57), (904, 24), (920, 12), (940, 10), (955, 20), (965, 54), (975, 90), (979, 106), (974, 118), (940, 123), (880, 127)]
    dab(k, boom, [(930, 10), (956, 18), (967, 54), (981, 106), (975, 119), (930, 124)], ORANGE, (20, 20, 22), 4)
    mast(k, 424, 54, 11, 2.4, NGREEN, (908, 17))
    k.poly([(x - 5, y - 6) for x, y in curve(fin)], NGREEN, .7, .5)
    # gondola with its glazed tail cone
    k.body(curve([(243, 120), (250, 105), (270, 92), (300, 82), (345, 75)]) + [(365, 54)] + curve([(385, 50), (420, 50), (450, 53), (520, 62), (560, 70), (605, 81), (642, 96), (686, 115)]) +
           curve([(686, 116), (640, 136), (560, 160), (520, 168), (440, 175), (350, 173), (300, 166), (264, 151), (248, 137), (243, 122)]), coat, lo=.55)
    k.seam([(300, 82), (300, 166)])
    for a in ((250, 114), (249, 126)):
        k.tube((a[0] - 6, a[1]), (a[0] + 8, a[1]), 1.6, col=GUN, ink=.5)
    glazing(k, [(343, 80), (365, 54), (385, 50), (420, 50), (450, 54), (452, 84), (362, 85)], NGREEN,
            bars=[[(365, 54), (364, 85)], [(388, 50), (388, 85)], [(414, 50), (414, 85)], [(430, 51), (452, 74)]], heads=[(376, 66, 6)], bar=2)
    for x0, x1, y in ((492, 520, 74), (530, 558, 77)):
        glazing(k, [(x0, y - 4), (x1, y - 3), (x1, y + 4), (x0, y + 3)], NGREEN, bar=1.2)
    glazing(k, curve([(606, 82), (642, 97), (684, 115)]) + [(650, 116), (610, 100)], NGREEN, bars=[[(630, 91), (632, 108)], [(654, 102), (656, 116)]], bar=1.4)
    # boom with nacelle, engine
    b = curve([(345, 88), (440, 88), (560, 96), (720, 100), (866, 104), (930, 108)]) + curve([(940, 122), (860, 131), (700, 149), (530, 166), (440, 169), (350, 168)])
    k.dark([(x + 2, y + 4) for x, y in b], .3, 5)
    finned(k, fin, boom, [(930, 12), (930, 122)], [(y, 934, 962 + (y - 30) * .15) for y in (28, 44, 60, 76, 92)])
    k.body(b, boom, lo=.55)
    for x, a, c in ((386, 88, 168), (484, 128, 168), (578, 97, 162), (862, 104, 130)):
        k.seam([(x, a), (x, c)])
    k.seam([(386, 136), (484, 136)])
    k.seam([(386, 160), (484, 160)])
    cowling(k, 294, 352, (89, 87), (170, 171), camo(k, low, (NBROWN, NGREEN), NBROWN, 3, 50))
    k.tube((352, 160), (374, 164), 4.5, col=(112, 84, 64))
    spinner(k, 266, 129, 292, 8, GUN, 284, 92)
    wing(k, [(382, 122), (392, 102), (412, 91), (440, 86), (480, 90), (522, 102), (577, 122)], [(577, 124), (536, 128), (470, 137), (430, 138), (398, 132), (382, 124)], NGREEN, NBROWN, 6,
         ([(410, 93), (398, 131)], [(500, 97), (536, 127)], [(404, 110), (528, 110)]))
    tailwheel(k, 913, 139, 10, (900, 126))
    return k.done(), 10.87


def fokker_d21():
    """Fokker D.XXI: fokd21-1, 830 = 8.20 m, fixed spatted wheels."""
    k = Kit((196, 0, 1046, 350), 1200 / 850, 57)
    low = ((0, 400), (1200, 400))
    coat = camo(k, low, (NGREEN, SAND, NBROWN), NBROWN, 21, 90)
    oranje(k, coat, 758, 130, 21)
    dab(k, coat, [(953, 8), (986, 12), (1008, 28), (1020, 55), (1028, 90), (1037, 140), (1034, 157), (1010, 165), (953, 171)], ORANGE, (20, 20, 22), 5)
    k.disc(396, 306, 22, (32, 32, 36), top=1.1, bot=.8)
    for y in (69, 74):
        k.tube((434, y), (508, y), 1.7, col=GUN, ink=.6)
    finned(k, [(874, 94), (898, 66), (917, 38), (935, 18), (958, 11), (985, 14), (1005, 28), (1018, 55), (1026, 90), (1034, 140), (1032, 156), (1008, 164), (950, 170)], coat,
           [(953, 12), (953, 170)], [(y, 957, 1014 + (y - 56) * .15) for y in (36, 56, 76, 98, 118, 138)])
    top = curve([(341, 85), (360, 81), (420, 79), (490, 77)]) + [(520, 51)] + curve([(560, 45), (600, 44), (645, 50), (700, 65), (760, 79), (820, 89), (880, 91), (950, 96)])
    k.body(top + curve([(953, 170), (900, 176), (800, 186), (700, 196), (600, 205), (500, 210), (400, 212), (341, 211)]), coat, lo=.55)
    for x, a, b in ((386, 80, 160), (486, 78, 160), (643, 92, 200), (704, 68, 108), (753, 78, 108), (822, 90, 108), (676, 158, 197)):
        k.seam([(x, a), (x, b)])
    for a, b in (((341, 108), (950, 108)), ((386, 158), (860, 158)), ((643, 124), (870, 124)), ((643, 140), (880, 140))):
        k.seam([a, b])
    glazing(k, [(492, 78), (520, 51), (560, 45), (600, 44), (646, 51), (646, 90), (518, 93)], NGREEN,
            bars=[[(520, 51), (522, 92)], [(552, 46), (552, 92)], [(584, 45), (584, 91)], [(520, 56), (646, 56)]], heads=[(560, 68, 9)], bar=2.4)
    cowling(k, 245, 341, (83, 82), (210, 211), camo(k, low, (NBROWN, NGREEN), NBROWN, 2, 70))
    for y in (94, 130, 177):
        k.disc(284, y, 7, coat, 3, top=1.3, ink=.5)
    k.seam([(268, 84), (268, 210)])
    for x in (326, 360):
        k.tube((x + 6, 210), (x - 6, 222), 5, col=(112, 84, 64))
    spinner(k, 206, 147, 243, 9, GUN, 235, 146)
    # leg and spat
    k.disc(377, 320, 23, RUBBER)
    k.poly([(373, 200), (373, 250), (376, 284), (408, 284), (405, 240)] + curve([(405, 240), (412, 222), (428, 212), (442, 207)]), camo(k, low, (NBROWN, NGREEN), NBROWN, 6, 80), 1.15, .85)
    k.poly(curve([(337, 303), (346, 285), (370, 275), (400, 276), (430, 289), (458, 303), (430, 318), (396, 328), (360, 326), (342, 315)], closed=True), camo(k, low, (NGREEN, NBROWN), NBROWN, 9, 60), 1.2, .8)
    k.seam([(380, 276), (380, 327)])
    wing(k, [(372, 200), (394, 181), (420, 173), (460, 173), (512, 189), (576, 205)], [(576, 207), (520, 210), (440, 209), (390, 207), (372, 202)], NGREEN, NBROWN, 7,
         ([(412, 176), (412, 208)], [(466, 175), (534, 208)]))
    k.tube((862, 114), (888, 172), 2.4, col=NGREEN)
    k.tube((889, 114), (889, 172), 2.4, col=NGREEN)
    tailplane(k, 827, 942, 109, 10, NGREEN, NBROWN)
    tailwheel(k, 895, 202, 15, (886, 176))
    return k.done(), 8.2


def fokker_d23():
    """Fokker D.XXIII, propellers fore and aft between twin booms: fokd23-1, 985 = 10.20 m, wheels up."""
    k = Kit((106, 0, 1114, 226), 1200 / 1008, 58)
    low = ((0, 400), (1200, 400))
    coat = camo(k, low, (SAND, NGREEN, NBROWN), NBROWN, 33, 85)
    oranje(k, coat, 826, 135, 15)
    dab(k, coat, [(1037, 6), (1058, 14), (1073, 35), (1088, 70), (1104, 110), (1103, 126), (1090, 140), (1037, 146)], ORANGE, (20, 20, 22), 5)
    k.tube((264, 48), (376, 47), 2, col=GUN, ink=.7)
    fin = [(938, 118), (964, 98), (985, 60), (1005, 28), (1016, 15), (1035, 11), (1055, 16), (1070, 36), (1085, 70), (1100, 110), (1100, 125), (1088, 138), (1040, 143)]
    k.poly([(x - 7, y - 7) for x, y in curve(fin)], NGREEN, .7, .5)
    propeller(k, 723, 67, 118)
    # body between the booms
    k.body(curve([(150, 75), (180, 71), (300, 60), (374, 52)]) + [(402, 29)] + curve([(420, 23), (480, 21), (560, 27), (640, 38), (722, 50)]) +
           curve([(724, 82), (718, 90), (716, 130), (706, 150), (680, 167), (600, 176), (520, 181), (450, 183), (400, 181), (300, 172), (180, 163), (164, 152), (154, 132), (150, 107)]), coat, lo=.55)
    for x, a, b in ((180, 72, 162), (420, 76, 182), (326, 58, 78), (556, 28, 78), (588, 78, 136), (694, 46, 156)):
        k.seam([(x, a), (x, b)])
    for a, b in (((180, 81), (330, 78)), ((330, 78), (694, 78)), ((180, 148), (420, 156))):
        k.seam([a, b])
    k.poly([(292, 138), (316, 90), (354, 90), (330, 138)], (52, 50, 46), 1, .8, ink=.7)
    stacks(k, 188, 268, 137, 6, 4.6)
    stacks(k, 602, 690, 109, 6, 4.6)
    glazing(k, [(374, 53), (402, 29), (455, 22), (513, 24), (513, 67), (452, 74), (396, 71)], NGREEN,
            bars=[[(402, 29), (398, 71)], [(428, 25), (426, 72)], [(456, 23), (454, 73)], [(484, 23), (484, 70)]], heads=[(441, 48, 9)], bar=2.4)
    k.disc(570, 65, 7, (84, 104, 116), top=1.3)
    # near boom, fin
    k.poly([(935, 146), (1010, 168), (1036, 142)], NBROWN, 1, .7)
    finned(k, fin, coat, [(1037, 12), (1037, 143)], [(y, 1041, 1070 + (y - 40) * .4) for y in (30, 50, 90, 112)])
    b = curve([(600, 128), (716, 113), (860, 113), (945, 114), (1000, 116)]) + curve([(1030, 144), (940, 148), (800, 158), (680, 168), (600, 172)])
    k.dark([(x, y - 2) for x, y in b], .25, 5)
    k.body(b, coat, lo=.55)
    for x in (776, 828, 882, 934):
        k.seam([(x, 113), (x, 155 - (x - 776) * .05)])
    k.poly([(552, 178), (554, 213), (600, 199), (668, 168)], NBROWN, 1, .7)
    k.poly([(551, 180), (557, 180), (558, 212), (553, 212)], INK, rim=0, ink=.5)
    wing(k, [(410, 158), (426, 145), (450, 136), (490, 131), (540, 134), (590, 144), (638, 156)], [(638, 158), (580, 168), (490, 176), (436, 173), (410, 160)], NGREEN, NBROWN, 7,
         ([(450, 138), (446, 173)], [(560, 139), (600, 164)], [(436, 152), (596, 152)]))
    tailplane(k, 978, 1084, 71, 10, NGREEN, NBROWN)
    spinner(k, 117, 91, 150, 16, NGREEN, 145, 132)
    k.body(curve([(724, 51), (738, 53), (754, 59), (766, 67)]) + curve([(766, 68), (754, 75), (738, 80), (724, 82)]), NGREEN, lo=.5, hi=1.7)
    return k.done(), 10.2


def hawk75():
    """Curtiss Hawk 75A in French service: hawk75-1, 859 = 8.77 m, wheels up."""
    k = Kit((156, 0, 1036, 360), 1200 / 880, 83)
    coat = camo(k, ((0, 210), (300, 222), (600, 215), (850, 190), (1030, 176)), (FBLUE, FGREEN, FBROWN), FUNDER, 13, 95)
    roundel(k, coat, 756, 178, 31, FRANCE)
    stripes(k, coat, (941, 970, 999, 1030), 20, 230, ((48, 74, 128), (222, 224, 220), (172, 46, 42)))
    mast(k, 649, 112, 12, 4, FGREEN, (930, 36))
    finned(k, [(842, 142), (860, 129), (880, 98), (900, 65), (916, 42), (940, 33), (970, 38), (1000, 62), (1018, 100), (1026, 145), (1020, 180), (1000, 200), (948, 214)], coat,
           [(940, 34), (940, 172), (950, 214)])
    top = curve([(320, 135), (370, 132), (440, 127)]) + [(478, 99)] + curve([(562, 100), (650, 110), (750, 123), (845, 139), (945, 152)])
    k.body(top + curve([(950, 214), (920, 221), (845, 229), (720, 247), (620, 262), (530, 274), (450, 277), (390, 278), (320, 277)]), coat, lo=.55)
    for x, a, b in ((376, 132, 196), (430, 128, 156), (604, 144, 206), (774, 130, 238), (842, 176, 228), (603, 104, 140)):
        k.seam([(x, a), (x, b)])
    for a, b in (((480, 202), (850, 204)), ((700, 212), (950, 212)), ((376, 158), (430, 158))):
        k.seam([a, b])
    for x in range(386, 422, 7):
        k.line([(x, 142), (x, 149)], 3, INK)
    k.poly([(687, 156), (730, 156), (730, 196), (690, 198)], coat, 1.12, .9, ink=.5)
    glazing(k, [(566, 105), (650, 114), (690, 126), (650, 138), (556, 144)], FGREEN, bars=[[(604, 108), (603, 142)]], bar=2)
    glazing(k, [(440, 128), (478, 99), (520, 98), (562, 100), (550, 153), (480, 156), (462, 146)], FGREEN,
            bars=[[(480, 99), (484, 155)], [(522, 98), (522, 154)], [(482, 109), (560, 110)]], heads=[(516, 124, 10)], bar=2.6)
    cowling(k, 230, 326, (144, 135), (262, 276), camo(k, ((0, 212), (600, 218)), (FGREEN, FBROWN), FUNDER, 2, 80))
    k.poly(curve([(232, 142), (250, 137), (280, 140)]) + [(236, 154)], FGREEN, 1.2, .9, ink=.7)
    k.seam([(309, 137), (309, 275)])
    k.poly(curve([(296, 268), (330, 264), (366, 272), (340, 284), (312, 285)], closed=True), FUNDER, 1, .7)
    k.tube((330, 234), (362, 235), 5, col=(112, 84, 64))
    k.tube((166, 204), (188, 204), 4.5, col=STEEL)
    spinner(k, 180, 204, 229, 14, GUN, 212, 150)
    wing(k, [(356, 250), (362, 222), (376, 201), (420, 195), (476, 199), (520, 213), (572, 240), (622, 263)], [(622, 264), (560, 271), (480, 268), (400, 266), (366, 263), (356, 252)], FBLUE, FUNDER, 9,
         ([(384, 200), (374, 262)], [(456, 198), (528, 268)], [(372, 226), (540, 226)]))
    k.poly(curve([(440, 262), (450, 255), (478, 254), (488, 264), (478, 276), (446, 277)], closed=True), FUNDER, 1.05, .75)
    k.poly(curve([(572, 226), (660, 222), (736, 234)]) + curve([(734, 238), (690, 250), (624, 262)]), coat, 1.1, .85, ink=.6)
    tailplane(k, 846, 1000, 155, 13, FGREEN, FUNDER)
    return k.done(), 8.77


def bloch155():
    """Bloch MB.155: mb155-1, 965 = 9.05 m, wheels up."""
    k = Kit((118, 0, 1102, 386), 1200 / 984, 63)
    coat = camo(k, ((0, 236), (300, 240), (600, 236), (900, 222), (1100, 210)), (FBLUE, FBROWN, FGREEN), FUNDER, 28, 105)
    roundel(k, coat, 790, 206, 34, FRANCE)
    stripes(k, coat, (1042, 1058, 1074, 1096), 10, 260, ((48, 74, 128), (222, 224, 220), (172, 46, 42)))
    mast(k, 617, 128, 48, 4, FGREEN)
    finned(k, [(922, 167), (950, 145), (990, 80), (1014, 41), (1030, 27), (1050, 25), (1070, 32), (1082, 50), (1086, 76), (1088, 140), (1091, 214), (1088, 235), (1040, 247)], coat,
           [(1042, 26), (1042, 246)], [(72, 1000, 1084)])
    k.poly([(1080, 72), (1092, 72), (1093, 146), (1086, 146)], (172, 46, 42), 1.1, .8, ink=.7)
    top = curve([(306, 151), (380, 151), (412, 152)]) + [(464, 118)] + curve([(530, 116), (585, 118), (640, 129), (760, 142), (910, 162), (1040, 172)])
    k.body(top + curve([(1042, 246), (1000, 252), (850, 271), (700, 289), (600, 301), (530, 306), (420, 308), (350, 307), (306, 302)]), coat, lo=.55)
    for x, a, b in ((342, 152, 220), (410, 176, 214), (551, 176, 246), (690, 134, 168), (756, 142, 168), (824, 151, 168), (856, 170, 270), (921, 200, 262)):
        k.seam([(x, a), (x, b)])
    for a, b in (((342, 177), (580, 177)), ((610, 169), (900, 166)), ((554, 230), (856, 230))):
        k.seam([a, b])
    k.poly([(592, 212), (632, 212), (632, 248), (592, 248)], coat, 1.12, .9, ink=.5)
    glazing(k, [(412, 152), (464, 118), (530, 116), (585, 118), (606, 146), (600, 168), (472, 169), (440, 164)], FGREEN,
            bars=[[(466, 118), (468, 168)], [(522, 117), (522, 169)], [(588, 120), (588, 168)], [(440, 134), (466, 150)], [(466, 124), (588, 124)]], heads=[(546, 144, 11)], bar=2.8)
    ccoat = camo(k, ((0, 236), (600, 240)), (FGREEN, FBLUE), FUNDER, 5, 90)
    k.body(curve([(190, 192), (198, 172), (214, 159), (236, 152), (310, 150)]) + curve([(310, 303), (240, 297), (212, 292), (198, 280), (190, 262)]), ccoat, lo=.5, hi=1.4)
    k.poly([(287, 151), (310, 150), (310, 303), (287, 301)], ccoat, 1.2, .8)
    for y in range(168, 300, 22):
        k.seam([(288, y), (309, y)])
    k.seam([(230, 153), (230, 296)])
    k.poly(curve([(282, 298), (300, 298), (306, 314), (294, 314)], closed=True), FUNDER, 1, .7)
    for y in (164, 194, 216):
        k.disc(241, y, 5, ccoat, 2.6, top=1.3, ink=.5)
    wing(k, [(366, 274), (380, 242), (396, 221), (420, 211), (460, 213), (500, 228), (542, 260), (590, 299)], [(588, 302), (530, 303), (450, 298), (390, 290), (366, 277)], FBLUE, FUNDER, 9,
         ([(404, 218), (384, 286)], [(474, 217), (542, 300)], [(384, 246), (520, 246)]))
    k.tube((244, 259), (272, 260), 3.2, col=GUN)
    k.tube((270, 260), (374, 264), 1.8, col=GUN)
    k.poly(curve([(520, 236), (590, 252), (640, 278)]) + curve([(640, 280), (620, 296), (592, 300)]), coat, 1.1, .85, ink=.6)
    k.tube((993, 252), (1014, 268), 4, col=(96, 102, 104))
    k.poly([(1004, 266), (1030, 268), (1028, 276), (1006, 276)], GUN)
    tailplane(k, 906, 1078, 178, 14, FGREEN, FUNDER)
    spinner(k, 127, 222, 190, 28, FBLUE, 180, 158, .66)
    return k.done(), 9.05


G74, G75, B76 = (76, 86, 86), (104, 112, 116), (150, 166, 176)
G81, G82 = (72, 74, 58), (84, 98, 68)


def mottled(k, spine, a, b, under, seed, blot=20, much=.36, xs=()):
    """German paint of 1941-45: two upper colours down to the line spine, pale sides with soft blotches."""
    rng = np.random.default_rng(seed)

    def cloud(s):
        q = max(2, s * k.k)
        return np.asarray(Image.fromarray(rng.normal(0, 1, (int(k.h / q) + 4, int(k.w / q) + 4)).astype("float32"))
                          .resize((k.w, k.h), Image.Resampling.BICUBIC, box=(.5, .5, .5 + k.w / q, .5 + k.h / q)))
    yy, xx = np.mgrid[0:k.h, 0:k.w]
    xx, yy = xx / k.k + k.x0, yy / k.k + k.y0
    sx, sy = zip(*spine)
    d = yy - np.interp(xx, sx, sy)
    n = np.zeros(xx.shape, int)
    for i, x in enumerate(xs):
        n += xx > x + (.8 if i % 2 else -.7) * d
    up = np.where((n % 2 == 0)[..., None], a, b).astype(float)
    m = cloud(blot)
    edge = np.clip(.5 - (d + 5 * cloud(blot * 1.6)) / 12, 0, 1)[..., None]
    spots = (np.clip((m - np.quantile(m, 1 - much)) * 1.7, 0, 1) * .62 * np.clip(1.25 - d / 95, .1, 1))[..., None]
    side = np.array(under) * (1 - spots) + np.where((cloud(blot * 3) > 0)[..., None], a, b) * spots
    return Image.fromarray((up * edge + side * (1 - edge)).astype("uint8"))


def fw190a():
    """Fw 190 A/F/G: fw190a8-1 (shown y from 1500), 1128 = 8.95 m, wheels up."""
    k = Kit((30, 40, 1180, 462), 1200 / 1150, 190)
    coat = mottled(k, ((0, 215), (280, 215), (430, 215), (780, 226), (960, 236), (1100, 190), (1200, 180)), G74, G75, B76, 3, 24, xs=(200, 330, 470, 640, 800, 930, 1050))
    balkenkreuz(k, coat, 800, 272, 38)
    k.poly([(1076, 92), (1083, 57), (1092, 90)], G74)
    k.line([(560, 142), (1082, 58)], .9, (60, 62, 64), 170)
    k.tube((868, 322), (871, 356), 1.6, col=GREY)
    finned(k, [(940, 220), (978, 206), (1006, 176), (1042, 112), (1060, 95), (1080, 87), (1105, 86), (1130, 96), (1146, 118), (1156, 165), (1165, 210), (1168, 248), (1158, 272),
               (1135, 290), (1104, 298)], coat, [(1106, 88), (1108, 296)], [(y, 1114, 1140 + (y - 130) * .14) for y in (130, 158, 186, 212, 238, 264)])
    top = curve([(118, 206), (128, 188), (150, 178), (210, 172), (275, 169), (340, 160), (425, 162)]) + [(484, 137)] + \
        curve([(520, 135), (560, 142), (650, 164), (780, 195), (850, 210), (920, 218), (990, 214), (1106, 222)])
    k.body(top + curve([(1106, 296), (1082, 294), (1050, 304), (950, 314), (800, 326), (650, 335), (500, 339), (300, 341), (200, 338), (156, 333), (130, 318), (118, 302)]), coat, lo=.55)
    for x, a, b in ((162, 178, 334), (275, 170, 260), (360, 164, 240), (402, 206, 246), (628, 202, 322), (785, 232, 326), (840, 210, 236), (944, 220, 314)):
        k.seam([(x, a), (x, b)])
    for a, b in (((360, 206), (780, 196)), ((628, 224), (940, 242)), ((500, 272), (628, 276))):
        k.seam([a, b])
    k.poly(curve([(276, 172), (330, 180), (400, 178), (426, 166)]) + curve([(420, 160), (340, 159), (276, 169)]), coat, 1.35, .9, ink=.6)
    k.poly([(684, 245), (756, 245), (756, 292), (684, 294)], coat, 1.1, .92, ink=.5)
    k.poly(curve([(168, 272), (182, 264), (276, 262)]) + curve([(276, 268), (230, 286), (184, 290), (170, 284)]), coat, 1.35, .85, ink=.6)
    stacks(k, 230, 300, 296, 5, 5.5)
    glazing(k, [(425, 163), (484, 137), (520, 135), (560, 142), (632, 163), (606, 190), (496, 194)], G74,
            bars=[[(484, 137), (498, 194)], [(548, 139), (556, 192)], [(440, 164), (488, 172)]], heads=[(530, 164, 11)], bar=3)
    k.poly(curve([(118, 205), (126, 190), (140, 181), (152, 178)]) + curve([(152, 332), (138, 327), (126, 316), (118, 302)]), coat, 1.25, .75)
    k.poly([(118, 206), (124, 200), (124, 308), (118, 302)], INK, rim=0, ink=.5)
    wing(k, [(320, 306), (333, 270), (350, 248), (385, 240), (430, 241), (472, 250), (508, 286), (552, 330)], [(552, 333), (480, 336), (400, 333), (340, 330), (320, 309)], G75, B76, 11,
         ([(352, 252), (340, 326)], [(446, 246), (510, 332)], [(338, 280), (498, 280)]))
    k.tube((296, 288), (344, 288), 3.2, col=GUN)
    k.poly(curve([(500, 284), (580, 300), (656, 318)]) + curve([(656, 322), (610, 330), (552, 333)]), coat, 1.1, .85, ink=.6)
    tailplane(k, 976, 1090, 241, 14, G74, B76)
    tailwheel(k, 1083, 336, 22, (1072, 304))
    spinner(k, 41, 251, 119, 38, G70, 104, 206, .62)
    return k.done(), 8.95


def fw190d():
    """Fw 190 D-9, long in-line engine behind an annular radiator: fw190d0-1, 1073 = 10.19 m, wheels up."""
    k = Kit((38, 0, 1130, 384), 1200 / 1092, 191)
    coat = mottled(k, ((0, 168), (430, 160), (860, 162), (960, 160), (1060, 120), (1200, 110)), G81, G82, B76, 8, 23, xs=(180, 300, 430, 590, 740, 880, 1000))
    balkenkreuz(k, coat, 772, 194, 34)
    k.poly([(1020, 34), (1029, 10), (1036, 32)], G81)
    k.line([(540, 94), (1028, 12)], .9, (60, 62, 64), 170)
    k.tube((808, 234), (811, 268), 1.5, col=GREY)
    finned(k, [(915, 146), (946, 132), (965, 108), (992, 60), (1004, 42), (1022, 32), (1048, 26), (1068, 29), (1086, 39), (1099, 60), (1110, 105), (1119, 148), (1118, 168),
               (1104, 188), (1080, 200), (1046, 205)], coat, [(1048, 27), (1051, 204)])
    k.seam([(1066, 58), (1066, 190)])
    top = curve([(114, 146), (122, 139), (150, 137), (300, 133), (322, 124), (380, 119), (432, 121)]) + [(479, 95)] + \
        curve([(508, 89), (540, 94), (620, 112), (712, 134), (800, 147), (870, 147), (930, 147), (1048, 150)])
    k.body(top + curve([(1048, 204), (1010, 211), (900, 224), (800, 234), (700, 243), (600, 252), (500, 259), (400, 263), (300, 259), (170, 251), (125, 250), (114, 241)]), coat, lo=.55)
    for x, a, b in ((380, 156, 210), (416, 158, 206), (600, 142, 250), (712, 134, 160), (732, 164, 240), (862, 148, 228), (916, 146, 222)):
        k.seam([(x, a), (x, b)])
    for a, b in (((380, 158), (712, 136)), ((600, 160), (860, 165)), ((390, 205), (600, 204)), ((172, 144), (324, 141))):
        k.seam([a, b])
    k.poly([(646, 176), (712, 176), (712, 217), (646, 217)], coat, 1.1, .92, ink=.5)
    k.poly([(318, 126), (430, 121), (430, 150), (338, 156)], coat, 1.3, .95, ink=.5)
    stacks(k, 192, 304, 205, 6, 5.5)
    glazing(k, [(432, 122), (479, 95), (508, 89), (540, 94), (590, 111), (577, 141), (490, 147)], G81,
            bars=[[(479, 95), (490, 147)], [(528, 91), (538, 144)], [(444, 124), (484, 132)]], heads=[(512, 117, 10)], bar=2.8)
    k.poly(curve([(114, 146), (122, 139), (150, 137), (173, 137)]) + curve([(173, 251), (150, 251), (124, 250), (114, 241)]), coat, 1.3, .72)
    for y in range(152, 246, 18):
        k.seam([(152, y), (172, y)])
    k.seam([(151, 138), (151, 251)])
    k.poly([(114, 147), (119, 144), (119, 246), (114, 241)], INK, rim=0, ink=.5)
    wing(k, [(298, 245), (312, 222), (334, 207), (372, 202), (416, 206), (460, 222), (510, 250)], [(510, 253), (440, 259), (360, 259), (312, 255), (298, 247)], G82, B76, 9,
         ([(330, 210), (322, 254)], [(420, 208), (470, 254)], [(314, 232), (474, 232)]))
    k.poly(curve([(476, 224), (550, 228), (620, 238)]) + curve([(620, 241), (570, 248), (510, 253)]), coat, 1.1, .85, ink=.6)
    tailplane(k, 942, 1040, 161, 12, G81, B76)
    tailwheel(k, 1032, 240, 18, (1018, 211))
    spinner(k, 47, 193, 115, 32, G70, 100, 184, .66)
    return k.done(), 10.19


def me262():
    """Me 262 A: me262a1-2, 986 = 10.6 m, wheels up."""
    k = Kit((94, 0, 1098, 300), 1200 / 1004, 262)
    coat = mottled(k, ((0, 158), (430, 158), (860, 172), (940, 170), (1040, 90), (1200, 80)), G81, G82, B76, 14, 24, .42, xs=(210, 330, 460, 600, 740, 880, 980))
    balkenkreuz(k, coat, 742, 180, 29)
    k.line([(560, 98), (1024, 12)], .9, (60, 62, 64), 170)
    finned(k, [(850, 152), (875, 148), (895, 134), (940, 93), (985, 47), (1010, 22), (1030, 12), (1048, 11), (1063, 19), (1071, 34), (1075, 65), (1082, 118), (1089, 168), (1085, 183),
               (1060, 196), (1036, 198)], coat, [(1042, 14), (1040, 197)])
    k.seam([(1042, 116), (1080, 116)])
    top = curve([(103, 180), (115, 168), (145, 157), (200, 145), (260, 136), (330, 129), (428, 122)]) + [(472, 98)] + \
        curve([(500, 92), (530, 93), (560, 98), (610, 114), (665, 133), (780, 142), (860, 149), (950, 152), (1038, 154)])
    k.body(top + curve([(1038, 198), (1000, 200), (900, 209), (800, 219), (700, 229), (600, 236), (400, 237), (300, 231), (230, 222), (180, 212), (140, 204), (115, 194), (103, 182)]), coat, lo=.55)
    for x, a, b in ((145, 158, 204), (242, 138, 222), (326, 130, 210), (408, 124, 202), (560, 138, 176), (638, 134, 210), (682, 136, 230), (724, 138, 226), (774, 142, 220),
                    (860, 150, 212), (974, 152, 202)):
        k.seam([(x, a), (x, b)])
    k.seam([(145, 182), (326, 184)])
    k.seam([(408, 139), (660, 134)])
    for x, y in ((188, 151), (186, 166)):
        k.disc(x, y, 17, (40, 42, 44), 3.4, rim=.4, ink=.5)
    glazing(k, [(430, 122), (472, 98), (500, 92), (530, 93), (560, 98), (616, 117), (580, 132), (548, 138), (480, 138)], G81,
            bars=[[(470, 99), (480, 138)], [(558, 98), (547, 138)]], heads=[(510, 118, 10)], bar=2.8)
    k.poly([(976, 118), (1038, 118), (1036, 134), (980, 134)], coat, 1.1, .9, ink=.4)
    # jet pod hangs under the wing
    pod = curve([(291, 226), (330, 214), (390, 206), (440, 202), (540, 204), (605, 210), (653, 233)]) + curve([(653, 274), (605, 286), (560, 289), (440, 287), (350, 285), (308, 279), (291, 266)])
    k.tube((640, 253), (664, 254), 11, 3, col=GUN)
    k.dark([(x + 3, y + 3) for x, y in pod], .4, 6)
    k.body(pod, mottled(k, ((0, 238), (1200, 238)), G82, G81, B76, 5, 22, xs=(420, 540)), lo=.55, hi=1.35)
    k.poly(curve([(291, 226), (300, 222), (308, 220)]) + curve([(308, 279), (300, 274), (291, 266)]), (120, 128, 128), 1.2, .6)
    k.poly([(291, 227), (295, 226), (295, 268), (291, 265)], INK, rim=0, ink=.4)
    for x in (334, 388, 569, 606):
        k.seam([(x, 215), (x, 285)])
    k.seam([(334, 246), (569, 249)])
    for x in (586, 604):
        k.bolts((x, 252), (x, 282), 4, 2.4)
    wing(k, [(432, 206), (475, 191), (520, 178), (550, 173), (590, 175), (624, 180)], [(624, 183), (606, 203), (570, 217), (500, 219), (440, 217), (432, 208)], G81, B76, 8,
         ([(470, 194), (590, 206)], [(556, 176), (584, 212)]))
    tailplane(k, 922, 1058, 123, 11, G82, B76)
    return k.done(), 10.6


def bf109g():
    """Bf 109 F/G/K: bf109g-1, 971 = 8.95 m, wheels up."""
    k = Kit((88, 4, 1078, 342), 1200 / 990, 1090)
    coat = mottled(k, ((0, 142), (430, 146), (900, 140), (960, 90), (1200, 70)), G74, G75, B76, 19, 22, .42, xs=(210, 330, 450, 600, 740, 850, 980))
    balkenkreuz(k, coat, 740, 147, 32)
    mast(k, 584, 86, 52, 2.8, G74, (964, 13))
    k.tube((646, 219), (657, 245), 1.4, col=GREY)
    finned(k, [(895, 110), (914, 101), (934, 66), (953, 28), (966, 13), (990, 11), (1010, 13), (1032, 26), (1050, 54), (1062, 94), (1068, 122), (1060, 135), (1002, 152)], coat,
           [(968, 14), (1004, 44), (1004, 151)], [(y, 1008, 1046 + (y - 60) * .22) for y in (60, 80, 102, 122)])
    top = curve([(155, 134), (185, 126), (250, 119), (310, 112), (370, 104), (434, 103)]) + [(455, 82), (545, 82)] + curve([(590, 86), (700, 91), (800, 98), (905, 107), (1004, 116)])
    k.body(top + curve([(1004, 151), (950, 164), (900, 174), (800, 194), (700, 211), (560, 231), (440, 237), (330, 234), (240, 226), (155, 214)]), coat, lo=.55)
    for x, a, b in ((185, 127, 218), (278, 116, 178), (440, 128, 164), (598, 130, 226), (642, 89, 218), (694, 92, 210), (738, 94, 202), (792, 98, 194), (836, 102, 186), (888, 106, 176), (934, 112, 166)):
        k.seam([(x, a), (x, b)])
    for a, b in (((166, 178), (340, 182)), ((440, 128), (598, 130)), ((185, 137), (300, 132))):
        k.seam([a, b])
    k.poly(curve([(254, 119), (290, 111), (320, 109)]) + [(310, 117)], INK, rim=.4, ink=.5)
    k.disc(362, 128, 27, coat, 24, top=1.4, bot=.7, ink=.7)
    k.poly([(300, 150), (322, 148), (362, 160), (322, 172), (300, 170)], coat, 1.3, .7)
    k.poly([(299, 151), (304, 151), (304, 169), (299, 169)], INK, rim=0, ink=.4)
    stacks(k, 200, 324, 188, 6, 5.6)
    k.poly(curve([(240, 224), (246, 238), (280, 243), (310, 240), (328, 232)]), B76, .95, .65)
    k.poly([(240, 226), (245, 226), (250, 238), (244, 236)], INK, rim=0, ink=.4)
    glazing(k, [(434, 104), (455, 82), (548, 82), (584, 88), (548, 126), (466, 125)], G74, bars=[[(466, 82), (468, 125)], [(504, 82), (504, 125)], [(546, 82), (546, 126)]], heads=[(524, 103, 9)], bar=3)
    wing(k, [(332, 216), (343, 190), (358, 168), (385, 160), (425, 163), (470, 172), (504, 190), (568, 228)], [(568, 231), (500, 238), (420, 236), (350, 231), (332, 219)], G75, B76, 9,
         ([(364, 168), (352, 228)], [(462, 172), (520, 232)], [(352, 192), (500, 192)]))
    k.poly([(450, 221), (508, 219), (512, 240), (456, 242)], B76, .95, .62)
    k.poly([(449, 222), (454, 222), (459, 242), (453, 240)], INK, rim=0, ink=.4)
    tailplane(k, 918, 1032, 91, 12, G74, B76)
    tailwheel(k, 962, 186, 17, (946, 166))
    spinner(k, 97, 174, 157, 40, G70, 141, 163, .66)
    return k.done(), 8.95


def bf110g():
    """Bf 110 E/G: bf110g-1, 843 = 12.07 m, wheels up."""
    k = Kit((184, -26, 1048, 234), 1200 / 864, 1100)
    coat = mottled(k, ((0, 90), (550, 82), (940, 92), (941, 60), (1200, 60)), G74, G75, B76, 27, 20, .42, xs=(270, 370, 480, 600, 700, 800, 900, 1000))
    balkenkreuz(k, coat, 745, 100, 25)
    mast(k, 443, 34, -20, 2.6, G74, (984, 16))
    k.tube((540, 50), (572, 24), 1.8, col=GUN, ink=.7)
    fin = [(945, 110), (944, 80), (950, 50), (964, 28), (980, 18), (998, 15), (1015, 19), (1030, 33), (1037, 52), (1038, 90), (1034, 108), (1022, 119), (1000, 122), (966, 121)]
    k.poly([(x - 3, y - 7) for x, y in curve(fin, 8, closed=True)], G75, .7, .5)
    for y in (77, 90):
        k.tube((194, y), (222, y), 1.8, col=GUN, ink=.7)
    top = curve([(194, 100), (202, 84), (220, 72), (260, 65), (303, 58)]) + [(326, 36)] + curve([(345, 33), (440, 32), (520, 37)]) + [(548, 51)] + curve([(600, 53), (700, 58), (850, 67), (950, 74)])
    k.body(top + curve([(955, 121), (850, 128), (700, 136), (600, 142), (500, 146), (360, 146), (285, 139), (240, 130), (206, 116), (194, 102)]), coat, lo=.55)
    for x in (582, 642, 682, 734, 768, 804, 838, 868):
        k.seam([(x, 53 + (x - 582) * .055), (x, 141 - (x - 582) * .05)])
    k.seam([(204, 91), (290, 91)])
    glazing(k, [(303, 58), (326, 36), (345, 33), (440, 32), (520, 37), (548, 51), (534, 66), (304, 69)], G74,
            bars=[[(x, 33), (x, 68)] for x in (342, 368, 394, 424, 450, 474, 500)] + [[(336, 43), (530, 45)]], heads=[(376, 54, 6), (482, 54, 6)], bar=2)
    nac = curve([(286, 90), (310, 78), (350, 71), (400, 71), (450, 79), (520, 104)]) + curve([(560, 130), (548, 144), (520, 159), (480, 167), (430, 169), (380, 164), (330, 150), (286, 137)])
    k.dark([(x + 2, y + 5) for x, y in nac], .35, 5)
    k.body(nac, mottled(k, ((0, 98), (1200, 104)), G75, G74, B76, 6, 20, xs=(350, 420)), lo=.55)
    for x in (308, 370):
        k.seam([(x, 80), (x, 146)])
    stacks(k, 312, 388, 120, 6, 4.2)
    k.poly(curve([(327, 144), (345, 142), (368, 150), (370, 166), (345, 162), (330, 156)], closed=True), B76, 1, .7)
    k.poly([(400, 166), (526, 162), (529, 178), (402, 181)], B76, .95, .62)
    k.poly([(399, 167), (404, 167), (406, 181), (401, 181)], INK, rim=0, ink=.4)
    wing(k, [(390, 122), (408, 100), (430, 81), (460, 77), (505, 84), (548, 102), (590, 122), (622, 130)], [(622, 133), (580, 139), (500, 142), (430, 138), (402, 131), (390, 124)], G74, B76, 7,
         ([(434, 82), (418, 135)], [(504, 88), (560, 138)], [(414, 102), (536, 102)]))
    k.dark([(x - 6, y + 3) for x, y in fin], .4, 4)
    k.poly(curve(fin, 8, closed=True), coat, 1.2, .85)
    k.seam([(980, 20), (1001, 38), (1001, 121)])
    for y in (42, 58, 76, 94, 110):
        k.seam([(1004, y), (1034, y)])
    k.tube((926, 78), (946, 78), 4, col=G74)
    tailwheel(k, 973, 143, 12, (956, 122))
    spinner(k, 257, 113, 288, 25, G70, 272, 119, .62)
    return k.done(), 12.07


def me410():
    """Me 210/410 with its side turrets: me410-2, spinner to tail 904 = 12.48 m, wheels up, without the long 5 cm gun."""
    k = Kit((160, 2, 1084, 364), 1200 / 924, 410)
    coat = mottled(k, ((0, 186), (500, 184), (900, 184), (950, 120), (1200, 90)), G74, G75, B76, 41, 22, .4, xs=(290, 400, 520, 660, 780, 890, 1000))
    balkenkreuz(k, coat, 740, 196, 28)
    mast(k, 384, 134, 82, 2.6, G74, (936, 46))
    k.disc(204, 236, 4, GUN)
    finned(k, [(896, 164), (912, 146), (930, 100), (946, 54), (960, 28), (980, 14), (1000, 11), (1020, 18), (1036, 36), (1045, 62), (1058, 118), (1069, 155), (1074, 180), (1030, 196)], coat,
           [(1008, 12), (1008, 156), (1064, 156)], [(y, 1012, 1040 + (y - 50) * .22) for y in (50, 74, 96, 116, 136)])
    for y in (206, 214):
        k.tube((224, y), (250, y), 1.8, col=GUN, ink=.7)
    top = curve([(222, 204), (240, 186), (262, 168), (285, 151), (305, 140), (340, 133), (390, 132), (440, 139), (500, 149), (540, 152), (700, 154), (900, 159), (1000, 162), (1070, 168)])
    k.body(top + curve([(1074, 182), (1050, 200), (1010, 210), (950, 213), (850, 223), (700, 240), (600, 252), (500, 262), (400, 262), (300, 258), (240, 242), (222, 224)]), coat, lo=.55)
    for x, a, b in ((562, 154, 254), (628, 154, 248), (674, 155, 242), (730, 156, 236), (776, 157, 232), (825, 158, 226), (870, 159, 220), (924, 162, 214)):
        k.seam([(x, a), (x, b)])
    glazing(k, [(262, 168), (285, 151), (305, 140), (340, 133), (390, 132), (440, 139), (512, 151), (486, 168), (312, 169)], G74,
            bars=[[(308, 139), (318, 169)], [(362, 132), (362, 169)], [(392, 133), (392, 169)], [(440, 139), (430, 168)], [(306, 144), (440, 145)]], heads=[(340, 153, 8), (416, 156, 8)], bar=2.4)
    k.disc(595, 208, 28, coat, top=1.25, bot=.75)
    k.poly(curve([(572, 209), (590, 199), (620, 200), (644, 209), (620, 218), (590, 218)], closed=True), coat, 1.35, .8, ink=.7)
    k.tube((612, 209), (662, 209), 2.4, col=GUN)
    nac = curve([(204, 208), (240, 195), (300, 190), (360, 192), (430, 200), (520, 222), (600, 240)]) + curve([(596, 244), (540, 256), (480, 262), (420, 268), (360, 275), (300, 276), (240, 270), (204, 262)])
    k.dark([(x + 2, y + 5) for x, y in nac], .35, 5)
    k.body(nac, mottled(k, ((0, 220), (1200, 226)), G75, G74, B76, 7, 22, xs=(290, 390)), lo=.55)
    k.seam([(260, 193), (260, 272)])
    k.seam([(322, 191), (322, 276)])
    k.poly([(234, 229), (322, 229), (322, 252), (234, 252)], coat, 1.0, .85, ink=.5)
    k.tube((240, 241), (320, 241), 4.5, col=(104, 80, 62))
    k.poly(curve([(268, 271), (280, 283), (300, 284), (322, 275)]), B76, .9, .6)
    wing(k, [(352, 232), (370, 209), (394, 196), (424, 192), (465, 200), (520, 222), (572, 244)], [(572, 247), (520, 255), (450, 253), (380, 245), (352, 234)], G74, B76, 8,
         ([(400, 196), (384, 244)], [(470, 204), (530, 252)], [(372, 216), (508, 218)]))
    k.poly([(430, 243), (480, 243), (482, 254), (436, 254)], B76, .95, .65, ink=.7)
    tailplane(k, 952, 1068, 175, 11, G74, B76)
    tailwheel(k, 951, 240, 16, (934, 214))
    spinner(k, 170, 236, 206, 29, G70, 190, 122, .66)
    return k.done(), 12.48


def me163():
    """Me 163 B: me163-2 (shown y from 1316), 714 = 5.85 m. No tailplane, swept wing, landing skid."""
    k = Kit((222, 14, 954, 340), 1200 / 732, 163)
    coat = mottled(k, ((0, 205), (480, 172), (750, 184), (800, 120), (1200, 80)), G81, G82, B76, 51, 24, .4, xs=(320, 430, 560, 680, 790, 880))
    balkenkreuz(k, coat, 838, 214, 25)
    k.tube((492, 118), (508, 62), 1.6, .8, col=GREY)
    k.line([(230, 182), (230, 232)], 5, (60, 62, 64), 150)
    finned(k, [(756, 154), (766, 144), (784, 102), (811, 37), (824, 27), (850, 23), (897, 23), (912, 30), (920, 52), (927, 105), (934, 180), (890, 190)], coat, [(880, 24), (880, 178)],
           [(y, 886, 915 + (y - 40) * .1) for y in (40, 58, 76, 95, 114, 132, 150)])
    top = curve([(240, 200), (252, 186), (275, 173), (315, 156)]) + curve([(320, 154), (345, 134), (380, 121), (430, 116), (475, 115)]) + \
        curve([(540, 118), (620, 126), (700, 138), (758, 152), (820, 163), (900, 178), (930, 184)])
    k.body(top + [(944, 204), (944, 231), (938, 234), (933, 290)] + curve([(900, 288), (855, 291), (810, 284), (700, 294), (560, 310), (470, 318), (380, 300), (340, 268), (310, 262), (270, 241), (250, 224), (240, 212)]), coat, lo=.55)
    k.poly(curve([(340, 266), (360, 280), (376, 302), (404, 320)]) + [(476, 320), (476, 317), (545, 316), (558, 308), (557, 272), (440, 270)], coat, 1.05, .7, ink=.8)
    for x, a, b in ((248, 190, 222), (314, 158, 260), (372, 158, 268), (586, 124, 156), (638, 130, 160), (696, 138, 160), (848, 182, 288)):
        k.seam([(x, a), (x, b)])
    for a, b in (((314, 156), (692, 162)), ((372, 262), (690, 262)), ((690, 262), (850, 246))):
        k.seam([a, b])
    k.poly([(937, 206), (945, 206), (945, 230), (937, 230)], GUN)
    glazing(k, curve([(320, 155), (345, 134), (380, 121), (430, 116), (475, 115)]) + [(466, 142), (456, 156)], G81, bars=[[(328, 149), (460, 149)]], heads=[(420, 137, 10)], bar=2.4)
    glazing(k, [(482, 116), (504, 124), (530, 156), (484, 158)], G81, bar=2.4)
    k.seam(curve([(384, 200), (392, 180), (430, 165), (500, 162), (600, 172), (720, 194), (806, 219), (700, 238), (560, 252), (470, 246), (410, 230), (386, 210), (384, 200)]))
    k.tube((322, 202), (430, 203), 2.8, 1.8, col=GUN)
    wing(k, [(410, 204), (436, 190), (490, 184), (560, 184), (660, 192), (778, 202)], [(778, 205), (700, 220), (600, 230), (500, 228), (440, 218), (410, 207)], G82, B76, 7, ([(500, 188), (640, 226)], [(600, 190), (720, 215)]))
    k.disc(240, 206, 8, G70, ink=.7)
    tailwheel(k, 915, 308, 16, (902, 286))
    return k.done(), 5.85


def hs129():
    """Hs 129 B: hs129-3, 806 = 9.75 m, wheels up, gun pack under the belly."""
    k = Kit((202, 4, 1026, 304), 1200 / 824, 129)
    coat = splinter(k, (300, 390, 490, 590, 690, 790, 880, 960), 160, ((0, 186), (300, 190), (600, 186), (880, 172), (1026, 168)), seed=71)
    balkenkreuz(k, coat, 716, 158, 27)
    k.line([(612, 110), (926, 17)], .9, (60, 62, 64), 170)
    finned(k, [(862, 132), (884, 92), (908, 44), (924, 18), (945, 11), (965, 15), (984, 32), (990, 60), (995, 112), (998, 146), (960, 160)], coat, [(926, 18), (936, 38), (951, 38), (951, 150)],
           [(y, 955, 986) for y in (44, 68, 94, 118)])
    k.poly([(272, 142), (288, 122), (294, 126), (286, 142)], GUN, ink=.7)
    top = curve([(211, 186), (222, 172), (246, 160), (290, 142)]) + [(310, 110), (405, 109)] + curve([(500, 110), (600, 111), (750, 118), (880, 128), (960, 138), (1000, 152), (1017, 165)])
    k.body(top + curve([(1017, 166), (990, 180), (940, 190), (850, 198), (700, 209), (600, 213), (480, 215), (300, 216), (250, 206), (220, 197), (211, 188)]), coat, lo=.55)
    for x, a, b in ((482, 111, 150), (565, 111, 142), (614, 112, 212), (690, 115, 209), (761, 119, 204), (842, 125, 198)):
        k.seam([(x, a), (x, b)])
    k.seam([(620, 174), (840, 176)])
    k.seam([(410, 119), (565, 119)])
    k.poly([(622, 163), (661, 163), (661, 196), (622, 196)], coat, 1.12, .9, ink=.5)
    glazing(k, [(292, 142), (312, 110), (405, 109), (398, 136), (388, 148), (346, 148), (306, 140)], G70, bars=[[(316, 110), (306, 140)], [(354, 110), (354, 147)]], heads=[(376, 126, 7)], bar=2.4)
    k.poly([(366, 236), (506, 232), (506, 247), (380, 254)], B65, .95, .62)
    k.tube((330, 246), (372, 246), 2.6, col=GUN)
    nac = [(340, 150), (420, 152), (520, 190)] + curve([(544, 214), (538, 227), (510, 236), (460, 240), (400, 243), (346, 245)])
    k.dark([(x + 2, y + 5) for x, y in nac], .35, 5)
    k.body(nac, splinter(k, (420,), 190, ((0, 198), (600, 200)), seed=3), lo=.55)
    ccoat = splinter(k, (305,), 190, ((0, 200), (600, 200)), seed=5)
    k.body(curve([(264, 160), (270, 151), (300, 148), (348, 148)]) + curve([(348, 244), (310, 246), (290, 245), (270, 236), (264, 226)]), ccoat, lo=.5, hi=1.4)
    k.poly([(264, 162), (268, 158), (268, 230), (264, 226)], INK, rim=0, ink=.5)
    k.seam([(334, 148), (334, 245)])
    k.poly([(311, 150), (320, 150), (320, 182), (311, 182)], INK, rim=.3, ink=.5)
    k.poly([(312, 206), (318, 206), (318, 230), (312, 230)], INK, rim=.3, ink=.5)
    k.poly(curve([(476, 158), (530, 146), (578, 141)]) + curve([(600, 148), (620, 164), (612, 186), (600, 206)]) + [(540, 200)], coat, 1.2, .85, ink=.8)
    wing(k, [(350, 186), (358, 162), (380, 151), (416, 149), (456, 158), (504, 182), (548, 206)], [(548, 209), (500, 207), (420, 199), (370, 194), (350, 188)], G70, B65, 7,
         ([(384, 153), (378, 194)], [(452, 160), (500, 206)], [(364, 172), (476, 176)]))
    tailplane(k, 900, 984, 166, 10)
    tailwheel(k, 943, 220, 14, (924, 194))
    spinner(k, 232, 190, 265, 19, G70, 254, 107)
    return k.done(), 9.75


def ar234():
    """Ar 234, two jets under a shoulder wing: ar234-1, 998 = 12.64 m, without its take-off trolley."""
    k = Kit((106, 0, 1126, 300), 1200 / 1020, 234)
    coat = splinter(k, (190, 310, 430, 560, 700, 820, 930, 1030), 200, ((0, 232), (300, 236), (600, 232), (900, 212), (1060, 192), (1200, 190)), G81, G82, B76, seed=81)
    balkenkreuz(k, coat, 806, 200, 29)
    finned(k, [(920, 170), (944, 162), (962, 138), (990, 80), (1012, 36), (1030, 16), (1048, 10), (1068, 14), (1082, 28), (1092, 60), (1106, 130), (1115, 182), (1112, 198), (1098, 204),
               (1060, 212)], coat, [(1062, 12), (1062, 210)], [(40, 1012, 1062)])
    k.seam([(1078, 38), (1094, 206)])
    k.poly(curve([(196, 276), (206, 284), (226, 281), (236, 277)]), GUN, ink=.7)
    top = curve([(117, 240), (124, 222), (142, 204), (165, 193), (200, 184), (250, 176), (290, 172)]) + curve([(420, 171), (600, 169), (800, 168), (920, 168), (1062, 170)])
    k.body(top + curve([(1062, 212), (1040, 224), (1000, 228), (960, 234), (860, 248), (750, 266), (640, 276), (500, 277), (300, 279), (220, 277), (170, 272), (136, 262), (120, 250), (117, 242)]), coat, lo=.55)
    for x, a, b in ((294, 174, 278), (430, 172, 190), (731, 170, 266), (854, 170, 250), (985, 172, 230)):
        k.seam([(x, a), (x, b)])
    for a, b in (((294, 184), (460, 184)), ((640, 182), (985, 182)), ((294, 258), (380, 260))):
        k.seam([a, b])
    k.poly([(272, 214), (290, 214), (290, 254), (272, 254)], coat, 1.12, .9, ink=.5)
    glazing(k, curve([(117, 240), (124, 222), (142, 204), (165, 193), (200, 184), (250, 176), (280, 174)]) + [(268, 190), (268, 214), (226, 216), (226, 236), (190, 236), (166, 232), (166, 272), (136, 262), (120, 250)], G81,
            bars=[[(117, 240), (186, 222), (268, 208)], [(180, 189), (190, 236)], [(180, 200), (270, 188)], [(226, 180), (226, 216)], [(144, 204), (150, 230)], [(166, 232), (166, 272)]],
            heads=[(210, 206, 8)], bar=2.2)
    k.tube((666, 240), (684, 241), 9, 2, col=GUN)
    pod = curve([(367, 206), (384, 197), (412, 190), (480, 192), (570, 198), (640, 202), (674, 206)]) + curve([(674, 256), (640, 264), (570, 269), (480, 267), (412, 259), (384, 253), (367, 243)])
    k.dark([(x + 3, y + 4) for x, y in pod], .4, 6)
    k.body(pod, splinter(k, (500,), 220, ((0, 232), (1200, 232)), G82, G81, B76, seed=4), lo=.55, hi=1.35)
    k.poly([(367, 207), (372, 204), (372, 246), (367, 243)], INK, rim=0, ink=.4)
    for x in (409, 571, 640):
        k.seam([(x, 193 + (x - 409) * .03), (x, 260 + (x - 409) * .03)])
    wing(k, [(450, 184), (480, 176), (530, 172), (590, 174), (640, 188), (672, 202)], [(672, 204), (600, 198), (520, 196), (470, 190), (450, 186)], G81, B76, 6, ([(530, 174), (520, 195)],))
    tailplane(k, 972, 1064, 151, 12, G82, B76)
    return k.done(), 12.64


def ju87d():
    """Ju 87 D: ju87d-1, 859 = 11.50 m. Slimmer nose and lower glasshouse than the B; bellows on the legs."""
    k = Kit((164, 0, 1046, 334), 1200 / 882, 186)
    coat = splinter(k, (260, 370, 490, 610, 720, 830, 930), 140, ((0, 172), (300, 176), (600, 178), (900, 154), (1040, 142)), seed=91)
    balkenkreuz(k, coat, 756, 146, 28)
    mast(k, 577, 76, 10, 2.8, G70, (934, 11))
    k.tube((640, 100), (674, 91), 2, col=GUN, ink=.7)
    finned(k, [(885, 102), (900, 84), (920, 40), (932, 18), (944, 10), (1000, 10), (1014, 16), (1021, 30), (1028, 90), (1034, 146), (1020, 154), (985, 163)], coat,
           [(989, 12), (987, 162)], [(48, 992, 1020), (111, 992, 1026)], smooth=False)
    # large bomb under the belly
    k.body(curve([(560, 214), (520, 222), (440, 224), (400, 216), (384, 208), (400, 200), (440, 194), (520, 196), (560, 204)]), (76, 82, 76), lo=.45, hi=1.35)
    k.poly([(536, 200), (570, 194), (570, 224), (536, 218)], (76, 82, 76), 1.1, .6)
    top = curve([(232, 122), (244, 116), (300, 111), (380, 101), (445, 96)]) + [(640, 108)] + curve([(700, 111), (780, 115), (830, 116), (870, 108), (900, 98), (988, 98)])
    k.body(top + curve([(988, 164), (940, 168), (860, 175), (740, 186), (640, 194), (560, 201), (460, 204), (370, 202), (330, 196), (290, 190), (250, 184), (232, 176)]), coat, lo=.55)
    for x, a, b in ((305, 112, 142), (412, 100, 122), (675, 112, 188), (706, 113, 142), (742, 142, 186), (774, 116, 142), (840, 118, 176)):
        k.seam([(x, a), (x, b)])
    k.seam([(412, 100), (388, 200)])
    for a, b in (((236, 142), (396, 142)), ((600, 142), (980, 144)), ((520, 116), (706, 120))):
        k.seam([a, b])
    k.poly([(304, 190), (374, 190), (380, 206), (374, 212), (330, 216), (305, 210)], B65, 1.1, .66)
    k.poly([(303, 191), (308, 191), (310, 211), (304, 208)], INK, rim=0, ink=.5)
    stacks(k, 252, 346, 158, 6, 4.6)
    glazing(k, [(445, 98), (462, 76), (476, 66), (540, 66), (580, 74), (620, 84), (636, 108), (560, 114), (480, 114)], G70,
            bars=[[(478, 66), (480, 114)], [(500, 66), (501, 114)], [(520, 66), (521, 114)], [(548, 68), (532, 114)], [(582, 75), (582, 112)], [(608, 81), (610, 110)], [(466, 80), (545, 80)], [(582, 90), (626, 92)]],
            heads=[(508, 92, 8), (596, 98, 7)], bar=2)
    k.disc(418, 296, 27, RUBBER)
    k.disc(418, 298, 12, (138, 142, 142))
    k.poly([(424, 194), (464, 194), (458, 250), (424, 250)], G70, 1.0, .8)
    for y in range(224, 248, 6):
        k.line([(424, y), (459, y)], 1.8, INK)
    k.poly(curve([(424, 246), (400, 256), (386, 274), (385, 300), (404, 303), (440, 300), (470, 290), (502, 272), (480, 258), (458, 246)]), G70, 1.2, .8)
    k.seam([(442, 250), (434, 300)])
    k.poly([(570, 200), (600, 196), (612, 204), (604, 210)], B65, 1, .7)
    k.poly([(496, 134), (520, 134), (570, 158), (668, 184), (640, 200), (620, 202)], G70, 1.3, 1)
    wing(k, [(410, 184), (424, 160), (440, 140), (462, 132), (490, 134), (520, 148), (566, 176), (616, 204)], [(614, 206), (540, 200), (460, 200), (424, 196), (410, 186)], G70, B65, 7,
         ([(434, 150), (520, 154)], [(424, 168), (550, 174)], [(480, 134), (500, 198)]))
    k.tube((372, 182), (420, 182), 2.2, col=GUN)
    k.tube((922, 116), (916, 162), 4.5, col=G70)
    tailplane(k, 904, 992, 109, 11)
    tailwheel(k, 970, 194, 12, (952, 168))
    spinner(k, 175, 148, 231, 23, G70, 215, 110, .64)
    return k.done(), 11.5


def ju188():
    """Ju 188 E, drawn for the late Ju 88 / Ju 188 numbers: ju188e-1, nose to tail 799 = 14.95 m, wheels up."""
    k = Kit((148, 0, 1018, 274), 1200 / 870, 188)
    coat = mottled(k, ((0, 148), (500, 146), (880, 150), (940, 80), (1200, 70)), G74, G75, B76, 61, 20, .42, xs=(280, 400, 520, 640, 760, 860, 960))
    balkenkreuz(k, coat, 740, 156, 28)
    k.line([(560, 104), (896, 34)], .9, (60, 62, 64), 170)
    k.tube((155, 150), (212, 152), 2, col=GUN, ink=.7)
    k.tube((390, 107), (418, 108), 2, col=GUN, ink=.7)
    k.tube((344, 90), (368, 90), 2, col=GUN, ink=.7)
    k.poly(curve([(300, 94), (305, 82), (320, 76), (336, 77), (348, 86), (350, 94)]), G74, 1.35, .85)
    finned(k, [(862, 134), (878, 96), (892, 54), (902, 28), (916, 14), (945, 10), (970, 11), (984, 20), (992, 50), (1000, 110), (1004, 150), (1000, 162), (984, 169), (960, 171)], coat,
           [(947, 12), (947, 34), (957, 36), (954, 170)])
    k.seam([(984, 24), (990, 164)])
    top = curve([(206, 158), (216, 143), (236, 126), (262, 106), (290, 95), (330, 92), (360, 96), (394, 112)]) + curve([(440, 116), (560, 119), (700, 124), (840, 131), (960, 137)])
    k.body(top + curve([(960, 176), (900, 182), (800, 190), (700, 195), (560, 195), (430, 200), (340, 218), (290, 214), (240, 202), (212, 180), (206, 164)]), coat, lo=.55)
    for x, a, b in ((400, 114, 138), (586, 120, 194), (644, 122, 194), (706, 125, 194), (766, 128, 192), (838, 131, 186), (898, 134, 180)):
        k.seam([(x, a), (x, b)])
    k.seam([(586, 158), (840, 156)])
    k.poly([(798, 162), (814, 162), (814, 182), (798, 182)], coat, 1.1, .9, ink=.5)
    glazing(k, curve([(206, 158), (216, 143), (236, 126), (262, 106), (290, 95), (330, 92), (360, 96), (394, 112)]) + [(376, 128), (290, 130), (262, 148), (246, 170), (246, 204), (220, 190), (208, 172)], G74,
            bars=[[(236, 126), (266, 144)], [(262, 106), (290, 130)], [(216, 143), (246, 172)], [(206, 166), (246, 170)], [(226, 168), (224, 192)], [(300, 94), (302, 130)], [(324, 92), (325, 129)], [(350, 94), (351, 128)],
                  [(270, 108), (384, 110)]], heads=[(312, 114, 7), (366, 116, 6)], bar=2.2)
    nac = [(352, 142), (440, 148), (586, 176)] + curve([(560, 186), (520, 200), (480, 212), (430, 216), (380, 214), (352, 210)])
    k.dark([(x + 2, y + 5) for x, y in nac], .35, 5)
    k.body(nac, mottled(k, ((0, 168), (1200, 172)), G75, G74, B76, 6, 20, xs=(430,)), lo=.55)
    k.seam([(436, 178), (512, 180)])
    k.seam([(436, 178), (436, 214)])
    ccoat = mottled(k, ((0, 176), (1200, 176)), G74, G75, B76, 9, 20, xs=(330,))
    k.body(curve([(281, 154), (286, 144), (296, 141), (362, 140)]) + curve([(362, 209), (300, 208), (288, 204), (281, 196)]), ccoat, lo=.5, hi=1.4)
    k.poly([(281, 155), (285, 150), (285, 200), (281, 196)], INK, rim=0, ink=.5)
    k.poly([(302, 170), (344, 170), (344, 196), (302, 196)], ccoat, 1.1, .92, ink=.5)
    k.poly([(306, 150), (344, 149), (344, 155), (306, 156)], INK, rim=.4, ink=.4)
    k.poly([(360, 142), (370, 142), (370, 209), (360, 209)], INK, rim=.3, ink=.5)
    for y in range(150, 204, 10):
        k.line([(362, y), (370, y)], 2.4, (112, 84, 64))
    wing(k, [(388, 158), (408, 140), (440, 122), (476, 116), (512, 119), (540, 132), (566, 160), (580, 176)], [(580, 178), (520, 178), (450, 171), (404, 166), (388, 160)], G74, B76, 8,
         ([(440, 124), (424, 168)], [(516, 122), (548, 178)], [(412, 146), (548, 148)]))
    tailplane(k, 830, 948, 148, 11, G75, B76)
    k.body(curve([(850, 184), (870, 180), (900, 182), (880, 188), (860, 189)]), B76, lo=.6, ink=.6)
    spinner(k, 244, 172, 282, 22, G70, 272, 104)
    return k.done(), 15.85


def do217():
    """Do 217 E with dorsal turret and radials: do217e-1, with nose gun 1096 = 18.2 m, wheels up."""
    k = Kit((44, 0, 1160, 254), 1200 / 1116, 217)
    coat = splinter(k, (180, 300, 420, 540, 660, 780, 900, 1010, 1080), 130, ((0, 164), (300, 170), (600, 164), (900, 140), (980, 134), (981, 400), (1200, 400)), seed=101)
    balkenkreuz(k, coat, 800, 130, 25)
    mast(k, 443, 102, 42, 3, G70, (1012, 24))
    for a, b in (((53, 164), (98, 164)), ((346, 86), (372, 86)), ((322, 220), (352, 220))):
        k.tube(a, b, 2, col=GUN, ink=.8)
    fin = [(990, 116), (996, 90), (1004, 50), (1012, 24), (1024, 16), (1055, 12), (1074, 16), (1086, 32), (1094, 70), (1099, 110), (1095, 126), (1082, 134), (1050, 135), (1012, 132), (996, 126)]
    k.poly([(x + 5, y - 6) for x, y in curve(fin, 8, closed=True)], G71, .7, .5)
    k.poly(curve([(290, 94), (292, 78), (304, 71), (340, 71), (348, 78), (349, 94)]), G70, 1.35, .85)
    k.seam([(320, 72), (320, 94)])
    top = curve([(85, 152), (92, 138), (106, 122), (130, 110)]) + [(150, 84)] + curve([(170, 80), (230, 78), (280, 82), (330, 92), (390, 101)]) + curve([(600, 101), (800, 98), (1000, 95), (1100, 96), (1148, 101)])
    k.body(top + [(1148, 114)] + curve([(1146, 118), (1090, 136), (1050, 150), (960, 162), (860, 178), (760, 194), (660, 206), (560, 212), (440, 214), (330, 212)]) + curve([(308, 234), (260, 235), (200, 226), (140, 210), (106, 188), (88, 164)]), coat, lo=.55)
    for x, a, b in ((765, 100, 194), (897, 98, 174), (508, 176, 212), (670, 176, 206), (128, 112, 200), (214, 116, 226)):
        k.seam([(x, a), (x, b)])
    for a, b in (((620, 152), (765, 152)), ((128, 142), (220, 142)), ((360, 200), (765, 186))):
        k.seam([a, b])
    k.disc(1130, 107, 6, INK, rim=.3, ink=.4)
    glazing(k, curve([(85, 152), (92, 138), (106, 122), (126, 113)]) + [(126, 194), (104, 178), (90, 164)], G70,
            bars=[[(92, 138), (126, 134)], [(85, 152), (126, 152)], [(90, 164), (126, 168)], [(108, 121), (108, 180)]], bar=2)
    glazing(k, [(130, 110), (150, 84), (170, 80), (230, 78), (278, 82), (278, 106), (214, 108), (212, 120), (160, 120)], G70,
            bars=[[(156, 82), (150, 116)], [(176, 80), (168, 120)], [(196, 79), (195, 120)], [(218, 79), (216, 108)], [(248, 79), (248, 107)], [(146, 88), (278, 88)]], heads=[(184, 102, 7), (240, 96, 6)], bar=2.2)
    glazing(k, [(266, 200), (326, 208), (306, 234), (266, 234)], G70, bars=[[(290, 203), (290, 234)]], bar=2)
    # nacelle reaching behind the wing
    nac = [(340, 104), (400, 104), (520, 120), (620, 146), (620, 168)] + curve([(600, 172), (520, 186), (450, 192), (380, 188), (340, 180)])
    k.dark([(x + 2, y + 5) for x, y in nac], .35, 5)
    k.body(nac, splinter(k, (420, 540), 140, ((0, 152), (640, 152)), seed=6), lo=.55)
    k.seam([(384, 170), (508, 170)])
    k.seam([(508, 142), (508, 186)])
    ccoat = splinter(k, (300,), 140, ((0, 150), (640, 150)), seed=8)
    k.body(curve([(250, 114), (255, 104), (266, 101), (342, 100)]) + curve([(342, 184), (266, 182), (256, 178), (250, 168)]), ccoat, lo=.5, hi=1.4)
    k.poly([(250, 116), (254, 110), (254, 174), (250, 168)], INK, rim=0, ink=.5)
    k.poly([(274, 136), (316, 136), (316, 164), (274, 164)], ccoat, 1.1, .92, ink=.5)
    for x in (320, 330):
        k.seam([(x, 101), (x, 184)])
    k.tube((306, 122), (404, 119), 4, col=(112, 84, 64))
    wing(k, [(378, 118), (396, 107), (430, 104), (470, 107), (530, 120), (590, 134)], [(588, 137), (520, 142), (450, 141), (404, 132), (378, 120)], G70, B65, 7, ([(420, 106), (412, 134)], [(482, 110), (498, 141)]))
    k.dark([(x - 5, y + 3) for x, y in fin], .4, 4)
    k.poly(curve([(970, 114), (974, 102), (996, 100)]) + [(996, 114)], coat, 1.2, .8)
    k.poly(curve(fin, 8, closed=True), coat, 1.2, .85)
    k.seam([(1064, 14), (1064, 134)])
    k.seam([(1082, 28), (1088, 130)])
    k.seam([(1018, 28), (1000, 118)])
    spinner(k, 213, 140, 252, 17, G70, 240, 112)
    return k.done(), 18.2


def he177():
    """He 177 A-5: he177a5-1, body 833 = 22.0 m, with guns 868 = 22.9 m, wheels up; two coupled engines a side."""
    k = Kit((142, 0, 1030, 236), 1200 / 888, 177)
    coat = mottled(k, ((0, 146), (500, 146), (830, 140), (880, 70), (1000, 60), (1200, 60)), G70, G71, B65, 73, 18, .45, xs=(250, 350, 470, 590, 700, 800, 890))
    balkenkreuz(k, coat, 698, 151, 22)
    mast(k, 536, 116, 75, 2.6, G70, (886, 27))
    for a, b in (((150, 128), (180, 128)), ((180, 183), (212, 183)), ((394, 111), (426, 110)), ((630, 112), (654, 112)), ((986, 149), (1020, 149)), ((292, 192), (308, 200))):
        k.tube(a, b, 1.8, col=GUN, ink=.7)
    for x0, x1, y, h in ((374, 404, 114, 8), (602, 634, 116, 9), (248, 274, 112, 14)):
        k.poly(curve([(x0, y), (x0 + 3, y - h * .7), ((x0 + x1) / 2, y - h), (x1 - 3, y - h * .7), (x1, y)]), G70, 1.35, .85)
    finned(k, [(836, 122), (852, 88), (868, 48), (882, 24), (898, 13), (918, 10), (940, 14), (958, 30), (964, 58), (970, 108), (964, 122), (940, 128)], coat, [(914, 12), (914, 126)],
           [(y, 918, 958 + y * .08) for y in (46, 78, 112)])
    top = curve([(167, 144), (170, 128), (180, 116), (200, 110), (260, 110), (360, 112), (450, 113)]) + curve([(560, 115), (700, 117), (840, 121), (930, 126), (976, 130), (992, 138)])
    k.body(top + curve([(994, 158), (960, 167), (880, 175), (780, 183), (680, 187), (560, 186), (400, 184), (300, 183)]) + curve([(290, 190), (250, 193), (218, 190), (208, 178), (186, 170), (172, 160), (167, 148)]), coat, lo=.55)
    for x, a, b in ((300, 112, 182), (590, 117, 186), (842, 122, 178), (222, 112, 174), (660, 118, 130)):
        k.seam([(x, a), (x, b)])
    for a, b in (((300, 170), (590, 172)), ((280, 124), (360, 124))):
        k.seam([a, b])
    k.seam([(480, 176), (586, 176), (586, 186)])
    glazing(k, curve([(167, 144), (170, 128), (180, 116), (198, 110)]) + [(198, 150), (196, 170), (184, 169), (172, 160)], G70,
            bars=[[(169, 130), (198, 128)], [(167, 144), (198, 144)], [(171, 158), (197, 158)], [(182, 115), (183, 168)]], bar=1.8)
    for x0, x1, y0, y1 in ((203, 214, 112, 120), (218, 230, 112, 120), (203, 214, 123, 132), (248, 263, 122, 134)):
        glazing(k, [(x0, y0), (x1, y0), (x1, y1), (x0, y1)], G70, bar=1.4)
    glazing(k, [(938, 130), (952, 127), (974, 131), (984, 146), (940, 146)], G70, bars=[[(960, 128), (962, 146)], [(938, 138), (980, 138)]], bar=1.6)
    nac = [(372, 118), (430, 124), (560, 152)] + curve([(520, 158), (470, 164), (430, 168), (372, 166)])
    k.dark([(x + 2, y + 5) for x, y in nac], .35, 5)
    k.body(nac, mottled(k, ((0, 144), (1200, 148)), G71, G70, B65, 6, 18), lo=.55)
    k.tube((380, 162), (436, 162), 6, col=B65)
    ccoat = mottled(k, ((0, 146), (1200, 146)), G70, G71, B65, 9, 18)
    k.body(curve([(345, 126), (350, 119), (360, 117), (382, 118)]) + curve([(382, 166), (360, 166), (350, 163), (345, 156)]), ccoat, lo=.5, hi=1.4)
    k.poly([(345, 127), (349, 123), (349, 160), (345, 156)], INK, rim=0, ink=.5)
    k.seam([(374, 118), (374, 166)])
    for x in (394, 404):
        k.disc(x, 143, 5, (112, 84, 64), 4, ink=.6)
    wing(k, [(412, 142), (426, 126), (444, 108), (462, 102), (492, 106), (520, 118), (552, 138), (586, 152)], [(586, 154), (520, 156), (460, 153), (426, 148), (412, 144)], G70, B65, 7,
         ([(444, 110), (436, 150)], [(498, 109), (530, 155)], [(432, 126), (530, 128)]))
    tailplane(k, 850, 984, 149, 9, G71, B65)
    k.disc(886, 184, 10, RUBBER)
    k.poly([(872, 172), (900, 170), (902, 182), (874, 184)], B65, 1, .75, ink=.7)
    spinner(k, 315, 139, 345, 11, G70, 335, 78)
    return k.done(), 22.9


def ju52_late():
    return ju52(late=True)


def he111_late():
    return he111h(late=True)


UNITS = [((610,), flak36),
         ((575,), pak36),
         ((594,), lefh18),
         ((605,), gun75),
         ((607,), howitzer155),
         ((0,), bf109e),
         ((184, 185), ju87b),
         ((84, 85), bf110c),
         ((219,), he111h),
         ((204, 205), ju52),
         ((218, 689), do17z),
         ((221, 222), ju88a),
         ((180,), ju87c),
         ((132,), hs123a),
         ((343,), renault_r35),
         ((340,), renault_ft),
         ((345,), fcm36),
         ((341,), amr35),
         ((344,), renault_r40),
         ((195,), swordfish),
         ((181,), skua),
         ((191,), beaufort),
         ((140,), blenheim1),
         ((182,), fulmar),
         ((198,), albacore),
         ((112,), fokker_g1),
         ((57,), fokker_d21),
         ((58,), fokker_d23),
         ((83,), hawk75),
         ((63,), bloch155),
         ((4, 91, 92), fw190a),
         ((5, 6), fw190d),
         ((7, 93), me262),
         ((1, 2, 3, 125), bf109g),
         ((86, 87), bf110g),
         ((88, 89, 90), me410),
         ((118, 119, 120), me163),
         ((133, 134), hs129),
         ((135, 136, 137, 138), ar234),
         ((186, 187), ju87d),
         ((223, 224, 225, 226), ju188),
         ((227, 228, 229), do217),
         ((230,), he177),
         ((206,), ju52_late),
         ((220,), he111_late)]


def draw():
    """Yields (unit numbers, picture, length in metres); the length is that of the picture, guns included."""
    for numbers, unit in UNITS:
        yield (numbers, *unit())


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
