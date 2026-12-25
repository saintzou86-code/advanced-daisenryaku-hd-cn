"""Map symbols of the infantry: head-dress in neutral grey, facing left, level.

draw(objects) returns {unit number: RGBA picture}. In every picture the head-dress alone is HELMET pixels
wide; where the original puts a weapon beside it, the picture is wider. width() gives the size to scale to,
so that all helmets come out equally large on the map.

Every unit follows the game's own icon (graphics 504-541): which head-dress it shows, what stands beside it,
and which units share either. The badges of the original are left out; where it marks a helmet with white
signs (640, 641), ours has a camouflage cover. The German helmets come from the approved one in
art/hd/objects.png, those of the other nations are cut from the painted soldiers along the rim and turned to
the left like the original; caps, berets and weapons are drawn. The mounted units (656, 669) have the horse's
head of objects.png in its own colours, made so wide that width() gives it 47 pixels where a helmet has 60.
Run this file to write art/hd/units/helmets-preview.png.
"""
from math import cos, pi, sin

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import figures
from vehicles import ART

HELMET = 366                                    # width of every head-dress in the pictures
WIDE = 465                                      # width of a picture with a weapon: 76 px when the helmet has 60
HIGH = 300
TILT = 10                                       # turns the approved helmet until its rim is level
INK = 17
PREVIEW = ART / "units" / "helmets-preview.png"

# Lower edge of the head-dress of the standing figure, from the back to the front, and the turn that levels it.
RIMS = {
    "inf-fra": (2, [(67, 40), (70, 43.5), (81, 45), (104, 45), (108, 43), (113, 40), (118, 39.5), (131, 39), (139, 38), (143, 36)]),
    "inf-gbr": (0, [(60, 29), (66, 33), (75, 36.5), (86, 39), (106, 38.5), (116, 36.5), (128, 34.5), (138, 31.5), (143, 28)]),
    "inf-ita": (5, [(71, 43), (76, 46), (90, 47), (102, 45.5), (116, 41.5), (130, 40), (138, 39), (141, 36)]),
    "inf-minor": (3, [(68, 37), (71, 39), (80, 43), (92, 43.5), (102, 42), (114, 38.5), (128, 37), (139, 35.5), (143, 32)]),
    "inf-partisan": (7, [(75, 36), (82, 41), (95, 40.5), (106, 39.5), (113, 36), (124, 34), (139, 33), (146, 30), (149, 26)]),
    "inf-usa": (4.5, [(77, 43), (81, 46), (90, 47), (106, 46.5), (114, 43.5), (121, 40.5), (132, 39), (146, 38.5), (152, 36)]),
    "inf-ussr": (4, [(72, 40), (76, 43.5), (86, 46), (99, 46), (108, 43), (116, 39.5), (130, 38), (139, 37), (143, 35)]),
}
def width(im, helmet):
    """Width to scale a picture to when its head-dress is to be `helmet` pixels wide."""
    return round(im.width * helmet / HELMET)


def neutral(im):
    """Grey with full contrast, as build_art.neutral()."""
    a = np.asarray(im.convert("RGBA")).astype(float)
    lum = a[..., :3] @ np.array((.3, .59, .11))
    lo, hi = np.percentile(lum[a[..., 3] > 200], (4, 97))
    a[..., :3] = (((lum - lo) / (hi - lo)).clip(0, 1) ** .72 * 232 + 23)[..., None]
    return Image.fromarray(a.clip(0, 255).astype("uint8"))


def cropped(im, at=100):
    return im.crop(im.getchannel("A").point(lambda v: 255 if v > at else 0).getbbox())


def fitted(im):
    im = cropped(im)
    return im.resize((HELMET, round(im.height * HELMET / im.width)), Image.Resampling.LANCZOS)


def mask(size, pts):
    m = Image.new("L", size)
    ImageDraw.Draw(m).polygon([tuple(p) for p in pts], fill=255)
    return m


def soft(shape, cell, seed):
    h, w = shape
    r = np.random.default_rng(seed).normal(0, 1, (h // cell + 3, w // cell + 3)).astype("float32")
    return np.asarray(Image.fromarray(r).resize(((w // cell + 3) * cell, (h // cell + 3) * cell), Image.Resampling.BICUBIC))[:h, :w]


def curve(pts, n=8):
    p = [np.array(q, float) for q in pts]
    p = [2 * p[0] - p[1]] + p + [2 * p[-1] - p[-2]]
    return [tuple(.5 * (2 * b + (c - a) * t + (2 * a - 5 * b + 4 * c - d) * t * t + (3 * b - a - 3 * c + d) * t ** 3))
            for a, b, c, d in zip(p, p[1:], p[2:], p[3:]) for t in np.arange(n) / n] + [tuple(p[-2])]


# ---- the German helmet and what is made of it

def approved(objects):
    """The approved helmet of art/hd/objects.png without the faint specks round it, level."""
    w, h = objects.width // 2, objects.height // 2
    im = objects.convert("RGBA").crop((0, h, w, 2 * h))
    a = np.asarray(im.getchannel("A"))
    body = Image.fromarray(((a > 100) * 255).astype("uint8")).filter(ImageFilter.MaxFilter(5))
    im.putalpha(Image.fromarray(np.where(np.asarray(body) > 0, a, 0).astype("uint8")))
    im = neutral(cropped(im)).rotate(TILT, Image.Resampling.BICUBIC, expand=True)
    return fitted(im)


def smooth(im, spots, seed=3):
    """The painted surface without the fittings at `spots` (x, y, radius)."""
    a = np.asarray(im).astype(float).copy()
    h, w = a.shape[:2]
    y, x = np.mgrid[:h, :w]
    grain = np.random.default_rng(seed).normal(0, 9, (h // 2 + 1, w // 2 + 1)).repeat(2, 0).repeat(2, 1)[:h, :w]
    for cx, cy, r in spots:
        q = np.hypot(x - cx, y - cy)
        ring = (q > r) & (q < r + 7)
        t = np.arctan2(y - cy, x - cx)
        value, total = np.zeros((h, w)), np.zeros((h, w))
        for k in range(24):                     # colour from all sides, the nearer the stronger
            b = 2 * pi * k / 24 - pi
            part = ring & (np.abs((t - b + pi) % (2 * pi) - pi) < pi / 24)
            px, py = cx + r * cos(b), cy + r * sin(b)
            f = 1 / (np.hypot(x - px, y - py) + 3) ** 2
            value += f * np.median(a[part, 0])
            total += f
        inside = q <= r
        a[inside, :3] = ((value / total + grain)[inside][:, None]).clip(0, 255)
    return Image.fromarray(a.astype("uint8"))


FITTINGS = ((202, 104, 23), (168, 166, 21))


def rimless(helmet):
    """Paratroop helmet: the dome alone, closed by a short straight edge, with the bolts of its harness."""
    bolt = helmet.crop((151, 149, 186, 184))
    bolt.putalpha(mask((140, 140), [(70 + 64 * cos(i / 20 * pi), 70 + 64 * sin(i / 20 * pi)) for i in range(40)]).resize((35, 35), Image.Resampling.BOX))
    im = smooth(helmet, FITTINGS)
    row = np.nonzero(np.asarray(im.getchannel("A"))[112] > 128)[0]          # the dome's sides go straight on
    a, b = int(row[0]) + 2, int(row[-1]) - 2
    left, right = curve([(a, 112), (a, 150), (a - 2, 172), (a - 9, 188)]), curve([(b + 9, 189), (b + 3, 172), (b + 1, 150), (b, 112)])
    low = curve([(a - 9, 190), (90, 195), (180, 197), (265, 196), (b + 9, 191)])
    keep = mask(im.size, [(0, 0), (0, 112)] + left + low + right + [(im.width, 112), (im.width, 0)])
    alpha = np.minimum(np.asarray(im.getchannel("A")), np.asarray(keep))
    im.putalpha(Image.fromarray(alpha))
    d = ImageDraw.Draw(im)
    d.line([(x, y - 8) for x, y in low][3:-3], fill=(232,) * 3 + (255,), width=5)
    d.line([(x, y - 16) for x, y in low][3:-3], fill=(96,) * 3 + (255,), width=3)
    for x in (88, 262):
        im.alpha_composite(bolt, (x - 17, 142))
    d.line(left + low + right, fill=(INK,) * 3 + (255,), width=6, joint="curve")
    return fitted(im)


def cover(helmet):
    """Camouflage cover: round blotches in two tones, drawn in under the rim."""
    im = smooth(helmet, FITTINGS)
    a = np.asarray(im).astype(float).copy()
    h, w = a.shape[:2]
    n, m = soft((h, w), 34, 21), soft((h, w), 30, 8)
    lum = a[..., 0]
    inner = im.getchannel("A").point(lambda v: 255 if v > 128 else 0).filter(ImageFilter.MinFilter(13))
    paint = (np.asarray(inner) > 0) | (lum > 90)
    lum = np.where(np.asarray(inner) > 0, lum.clip(70, 255), lum)
    tone = np.where(n > .42, .50, np.where(m > .5, 1.0, .80))
    lum = np.where(paint, (lum * .72 + 52) * tone + (m > .5) * (n <= .42) * 34, lum)
    a[..., :3] = lum.clip(0, 250)[..., None]
    out = Image.fromarray(a.astype("uint8"))
    # hem: a seam that runs along the rim
    edge = np.asarray(out.getchannel("A")) > 128
    low = [(x, int(np.nonzero(edge[:, x])[0][-1]) - 21) for x in range(26, w - 20, 6)]
    layer = Image.new("RGBA", out.size)
    d = ImageDraw.Draw(layer)
    d.line(low, fill=(30, 30, 30, 150), width=4)
    for x, y in low[::4]:
        d.line([(x, y + 2), (x + 3, y + 15)], fill=(30, 30, 30, 120), width=4)
    layer.putalpha(Image.fromarray(np.minimum(np.asarray(layer.getchannel("A")), np.asarray(out.getchannel("A")))))
    out.alpha_composite(layer)
    return out


class Part:
    """Small drawing in the manner of the approved helmet: grain, light from the upper left, dark outline."""

    def __init__(self, w, h, seed=5):
        self.im = Image.new("RGBA", (w, h))
        self.grain = np.random.default_rng(seed).normal(0, 8, (h // 2 + 1, w // 2 + 1)).repeat(2, 0).repeat(2, 1)[:h, :w]
        self.y, self.x = np.mgrid[:h, :w]

    def shape(self, pts, light, ink=6):
        """light: brightness, a number or an array over the canvas."""
        m = mask(self.im.size, pts)
        if ink:
            self.im.paste((INK,) * 3 + (255,), (0, 0), m.filter(ImageFilter.MaxFilter(2 * ink + 1)))
        v = (light + self.grain).clip(0, 255) * np.ones(self.grain.shape)
        self.im.paste(Image.fromarray(v.astype("uint8")).convert("RGB"), (0, 0), m)

    def tube(self, x0, x1, y0, y1, k=1.0, ink=6):
        """Upright cylinder."""
        t = ((self.x - x0) / (x1 - x0)).clip(0, 1)
        self.shape([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], (70 + 175 * np.exp(-((t - .3) / .27) ** 2)) * k, ink)

    def bar(self, x0, x1, y0, y1, k=1.0, ink=6):
        """Level cylinder."""
        t = ((self.y - y0) / (y1 - y0)).clip(0, 1)
        self.shape([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], (70 + 175 * np.exp(-((t - .3) / .27) ** 2)) * k, ink)

    def line(self, pts, w, light):
        d = ImageDraw.Draw(self.im)
        d.line(pts, fill=(INK,) * 3 + (255,), width=w + 12, joint="curve")
        d.line(pts, fill=(light,) * 3 + (255,), width=w, joint="curve")


def field_cap():
    """Field cap with its flap turned up: high in front, falling to the back; a plain button."""
    p = Part(400, 280)
    x, y = p.x, p.y
    light = 118 + 95 * np.exp(-(((x - 105) / 85) ** 2 + ((y - 75) / 60) ** 2)) - 55 * ((x - 220) / 160).clip(0, 1)
    crown = curve([(42, 170), (44, 110), (52, 52), (76, 30), (120, 26), (170, 40), (240, 58), (310, 76), (346, 104), (360, 150), (362, 178)])
    p.shape(crown, light)
    p.line(curve([(80, 42), (150, 62), (240, 82), (338, 104)]), 3, 92)
    flap = curve([(26, 226), (24, 180), (34, 132), (66, 116), (98, 138), (120, 160), (200, 152), (300, 150), (374, 164), (382, 196), (374, 226)]) + \
        curve([(374, 226), (280, 238), (160, 240), (26, 226)])
    p.shape(flap, 150 + 80 * np.exp(-(((x - 80) / 70) ** 2 + ((y - 165) / 34) ** 2)) - 60 * ((x - 230) / 150).clip(0, 1) - .35 * (y - 150))
    p.line(curve([(34, 214), (160, 226), (280, 224), (370, 212)]), 3, 215)
    d = ImageDraw.Draw(p.im)
    for r, v in ((17, INK), (12, 236), (5, 150)):
        d.ellipse((66 - r, 80 - r, 66 + r, 80 + r), fill=(v,) * 3 + (255,))
    return fitted(p.im)


# ---- weapons beside the helmet, upright as in the original

def panzerfaust():
    p = Part(80, HIGH)
    p.tube(32, 48, 80, 290)
    p.bar(26, 54, 108, 122, .8)
    t = ((p.x - 14) / 52).clip(0, 1)
    head = curve([(33, 92), (26, 78), (14, 62), (14, 34), (26, 14), (40, 7), (54, 14), (66, 34), (66, 62), (54, 78), (47, 92)])
    p.shape(head, 80 + 175 * np.exp(-((t - .3) / .26) ** 2))
    p.line([(18, 64), (62, 64)], 2, 60)
    return cropped(p.im)


def machine_gun():
    """Barrel up, the legs of its stand spread, magazine at the side."""
    p = Part(110, HIGH)
    p.line([(56, 62), (14, 84)], 9, 190)
    p.line([(56, 62), (98, 84)], 9, 130)
    p.tube(50, 62, 8, 60)
    p.tube(47, 65, 46, 170)
    for y in range(92, 160, 17):
        p.bar(52, 60, y, y + 6, .35, 0)
    p.shape([(20, 178), (42, 172), (42, 212), (24, 216)], 165)
    p.tube(43, 70, 166, 232)
    p.shape([(48, 236), (66, 236), (76, 291), (42, 291)], 150)
    return cropped(p.im)


def panzerschreck():
    """Tube open at both ends, its shield seen from the edge."""
    p = Part(110, HIGH)
    p.shape([(20, 128), (38, 128), (38, 168), (24, 168)], 140)
    p.tube(39, 71, 8, 291)
    for y in (10, 276):
        p.bar(35, 75, y, y + 13, 1)
    p.bar(8, 102, 96, 116)
    return cropped(p.im)


def flamethrower():
    p = Part(112, HIGH)
    p.line(curve([(80, 136), (94, 118), (98, 84), (96, 52), (86, 36)]), 10, 150)
    p.bar(8, 74, 22, 40)
    p.shape([(70, 18), (92, 18), (96, 44), (70, 44)], 190)
    for x0 in (14, 62):
        t = ((p.x - x0) / 38).clip(0, 1)
        p.shape(curve([(x0, 164), (x0 + 5, 146), (x0 + 19, 139), (x0 + 33, 146), (x0 + 38, 164)]) +
                curve([(x0 + 38, 270), (x0 + 32, 286), (x0 + 19, 291), (x0 + 6, 286), (x0, 270)]), 70 + 175 * np.exp(-((t - .3) / .27) ** 2))
    p.bar(12, 104, 204, 214, .6, 3)
    return cropped(p.im)


def piat():
    """Thick tube on its broad shoulder piece; support and trigger guard at the side."""
    p = Part(112, HIGH)
    p.bar(10, 66, 74, 92)
    p.line([(62, 146), (34, 146), (34, 186), (62, 186)], 5, 150)
    p.tube(56, 88, 8, 262)
    p.bar(52, 92, 10, 24)
    p.bar(8, 106, 262, 286)
    return cropped(p.im)


def rifle():
    p = Part(80, HIGH)
    p.tube(46, 55, 8, 60)
    p.tube(43, 58, 46, 172)
    for y in (70, 118):
        p.bar(41, 60, y, y + 8, .9, 3)
    p.line([(42, 178), (26, 184)], 6, 190)
    p.shape([(43, 166), (58, 166), (58, 206), (54, 226), (56, 291), (22, 291), (30, 226), (38, 200)], 178 - 1.6 * (p.x - 30))
    return cropped(p.im)


def sten():
    """Slim gun with a thin stock bent to the side."""
    p = Part(100, HIGH)
    p.line([(66, 196), (62, 226), (24, 286)], 9, 160)
    p.line([(12, 278), (36, 292)], 7, 190)
    p.tube(62, 72, 8, 80)
    p.tube(57, 77, 72, 206)
    for y in range(86, 130, 15):
        p.bar(63, 70, y, y + 6, .35, 0)
    p.shape([(40, 146), (58, 142), (58, 184), (44, 184)], 150)
    return cropped(p.im)


def tommy_gun():
    """Submachine gun with a wooden stock, its magazine at the side."""
    p = Part(100, HIGH)
    p.shape(curve([(58, 92), (36, 90), (12, 80), (8, 98), (30, 114), (58, 118)]), 165 - .5 * (p.y - 90))
    p.tube(58, 78, 8, 134)
    for y in range(24, 80, 14):
        p.bar(64, 72, y, y + 6, .35, 0)
    p.tube(54, 82, 126, 190)
    p.line([(82, 146), (94, 152)], 6, 200)
    p.shape([(54, 184), (82, 184), (78, 224), (74, 291), (38, 291), (44, 226)], 185 - 1.6 * (p.x - 46))
    return cropped(p.im)


def carbine():
    """Paratrooper's carbine: magazine and grip at the side, stock of bent wire."""
    p = Part(96, HIGH)
    p.line([(74, 206), (74, 286), (34, 286), (36, 262), (54, 250), (56, 206)], 7, 175)
    p.tube(62, 71, 8, 74)
    p.tube(56, 78, 66, 208)
    p.shape([(26, 126), (58, 120), (58, 146), (28, 152)], 150)
    p.shape([(56, 184), (56, 214), (26, 226), (22, 206)], 165)
    p.bar(53, 81, 92, 100, .9, 3)
    return cropped(p.im)


def kukri():
    """Bent blade, guard, grip."""
    p = Part(100, HIGH)
    t = ((p.x - 22 - .16 * p.y) / 34).clip(0, 1)
    p.shape(curve([(52, 206), (50, 168), (40, 124), (26, 84), (14, 44), (8, 12)]) + curve([(8, 12), (40, 30), (62, 70), (72, 116), (74, 164), (72, 206)]),
            215 - 95 * (t < .55) + 25 * (t > .85))
    p.bar(26, 98, 204, 218)
    p.tube(49, 75, 222, 278, .8)
    for y in (236, 254):
        p.bar(49, 75, y, y + 4, .4, 0)
    p.bar(44, 80, 276, 291)
    return cropped(p.im)


def skis():
    p = Part(110, HIGH)
    for x in (18, 66):
        t = ((p.x - x) / 26).clip(0, 1)
        p.shape(curve([(x, 291), (x, 60), (x + 3, 26), (x + 13, 8)]) + curve([(x + 13, 8), (x + 23, 26), (x + 26, 60), (x + 26, 291)]),
                215 - 90 * np.abs(t - .3) - 45 * (np.abs(t - .5) < .09))
        p.bar(x - 2, x + 28, 162, 178, .75, 3)
    return cropped(p.im)


def armed(helmet, weapon):
    im = Image.new("RGBA", (WIDE, HIGH))
    im.alpha_composite(helmet, (0, (HIGH - helmet.height) // 2 + 4))
    im.alpha_composite(weapon, (WIDE - weapon.width - max(0, (90 - weapon.width) // 2), (HIGH - weapon.height) // 2))
    return im


# ---- the other nations

def beret():
    """Soft and flat: low over the front, full at the back, on its narrow band."""
    p = Part(400, 230)
    x, y = p.x, p.y
    glow = lambda cx, cy, rx, ry: np.exp(-(((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2))
    body = curve([(20, 150), (16, 118), (40, 88), (92, 62), (160, 38), (240, 24), (320, 34), (372, 70), (384, 112), (366, 146), (340, 162)])
    p.shape(body + [(330, 178), (60, 178)], 128 + 95 * glow(150, 78, 95, 34) + 30 * glow(270, 60, 70, 30) - 60 * ((x - 230) / 150).clip(0, 1) - 40 * ((y - 110) / 60).clip(0, 1))
    for a, b, v in (([(60, 132), (130, 104), (214, 92), (300, 100)], 3, 88), ([(230, 60), (296, 72), (342, 104)], 3, 92), ([(120, 136), (190, 126), (262, 132)], 3, 92)):
        ImageDraw.Draw(p.im).line(curve(a), fill=(v,) * 3 + (255,), width=b + 2, joint="curve")
    p.shape(curve([(46, 158), (130, 166), (240, 168), (344, 160)]) + curve([(346, 184), (240, 194), (130, 192), (46, 182)]), 96 + 50 * glow(110, 172, 90, 20))
    return fitted(p.im)


def knitted_cap():
    """Cap comforter: a knitted tube pulled over the head, its top falling into two ends, the edge turned up."""
    p = Part(400, 300)
    x, y = p.x, p.y
    light = 135 + 85 * np.exp(-(((x - 130) / 80) ** 2 + ((y - 90) / 60) ** 2)) - 60 * ((x - 230) / 130).clip(0, 1)
    ribs = 16 * np.sin(x * .42 + np.sin(y * .05) * .8)
    p.shape(curve([(40, 196), (54, 120), (82, 56), (124, 22), (172, 26), (202, 50), (232, 26), (284, 20), (322, 58), (346, 122), (360, 196)]), light + ribs)
    d = ImageDraw.Draw(p.im)
    d.line(curve([(202, 52), (194, 84), (206, 118)]), fill=(48, 48, 48, 255), width=7, joint="curve")
    d.line(curve([(110, 60), (138, 84), (150, 116)]), fill=(92, 92, 92, 255), width=4, joint="curve")
    p.shape(curve([(18, 260), (16, 200), (30, 170), (110, 162), (200, 160), (290, 162), (370, 170), (384, 200), (382, 260)]) + curve([(382, 260), (290, 272), (110, 272), (18, 260)]),
            light * .5 + 88 + 26 * np.sin(x * .36) - .35 * (y - 170))
    return fitted(p.im)


def tall_helmet():
    """Tropical helmet: high steep crown with the knob of its air hole, narrow brim."""
    p = Part(400, 330)
    x, y = p.x, p.y
    glow = 95 * np.exp(-(((x - 145) / 62) ** 2 + ((y - 110) / 80) ** 2)) - 65 * ((x - 220) / 90).clip(0, 1)
    p.shape(curve([(176, 40), (174, 22), (186, 11), (214, 11), (226, 22), (224, 40)]), 175)
    p.shape(curve([(82, 254), (88, 190), (98, 120), (118, 66), (156, 40), (200, 34), (244, 40), (282, 66), (302, 120), (312, 190), (318, 254)]), 138 + glow)
    ImageDraw.Draw(p.im).line(curve([(200, 38), (190, 110), (186, 226)]), fill=(104, 104, 104, 255), width=4)
    p.shape(curve([(82, 214), (200, 226), (318, 214)]) + curve([(320, 246), (200, 260), (80, 246)]), 100 + .5 * glow)
    p.shape(curve([(82, 240), (200, 256), (318, 240), (360, 262), (384, 286)]) + curve([(384, 286), (300, 300), (200, 304), (100, 300), (16, 286)]) + curve([(16, 286), (40, 262), (82, 240)]),
            165 + .7 * glow - .8 * (y - 262))
    return fitted(p.im).resize((HELMET, 262), Image.Resampling.LANCZOS)


def netted(helmet):
    """Helmet under a coarse net."""
    a = np.asarray(helmet).astype(float).copy()
    h, w = a.shape[:2]
    y, x = np.mgrid[:h, :w]
    bow = (x - w / 2) * (1 + .00042 * (h - y))      # the meshes follow the dome a little
    step = 46
    near = lambda v: np.abs((v + step / 2) % step - step / 2)
    u, v = bow + y * .95, bow - y * .95
    cord, lit = (near(u) < 5) | (near(v) < 5), (near(u + 8) < 3) | (near(v + 8) < 3)
    inner = np.asarray(helmet.getchannel("A").point(lambda q: 255 if q > 128 else 0).filter(ImageFilter.MinFilter(9))) > 0
    a[inner & lit, :3] = (a[inner & lit, :3] + 38).clip(0, 250)
    a[inner & cord, :3] = 34
    return Image.fromarray(a.astype("uint8"))


def horse(objects):
    """The approved horse's head in its own colours without the faint specks round it. A helmet of 74 pixels
    goes with a horse of 58."""
    w, h = objects.width // 2, objects.height // 2
    im = objects.convert("RGBA").crop((w, h, 2 * w, 2 * h))
    a = np.asarray(im.getchannel("A"))
    body = Image.fromarray(((a > 100) * 255).astype("uint8")).filter(ImageFilter.MaxFilter(5))
    im.putalpha(Image.fromarray(np.where(np.asarray(body) > 0, a, 0).astype("uint8")))
    im = cropped(im)
    wide = round(HELMET * 58 / 74)
    return im.resize((wide, round(im.height * wide / im.width)), Image.Resampling.LANCZOS)


def of_figure(sheet, turn, rim):
    man = figures.figures(sheet)[4]
    k = 6
    m = Image.new("L", (man.width * k, man.height * k))
    ImageDraw.Draw(m).polygon([(x * k, y * k) for x, y in [(rim[0][0], 0)] + rim + [(rim[-1][0], 0)]], fill=255)
    im = man.resize(m.size, Image.Resampling.NEAREST)
    im.putalpha(Image.fromarray(np.minimum(np.asarray(im.getchannel("A")), np.asarray(m))))
    im = neutral(cropped(im)).transpose(Image.Transpose.FLIP_LEFT_RIGHT)
    return fitted(im.rotate(turn, Image.Resampling.BICUBIC, expand=True))


def draw(objects):
    """{unit number: picture} of all infantry units, 633-670."""
    helmet = approved(objects)
    covered = cover(helmet)
    flames, gun, tube = flamethrower(), machine_gun(), panzerschreck()
    out = {633: smooth(helmet, FITTINGS), 634: helmet, 635: armed(helmet, panzerfaust()), 636: armed(helmet, gun),
           637: armed(helmet, tube), 638: armed(helmet, flames), 639: rimless(helmet), 640: covered,
           641: armed(covered, tube), 642: field_cap()}
    head = {name[4:]: of_figure(Image.open(ART / "units" / f"{name}.png").convert("RGBA"), *rim) for name, rim in RIMS.items()}
    long, bomb, soft_cap = rifle(), piat(), beret()
    out.update({
        643: head["gbr"], 644: armed(head["gbr"], bomb), 645: armed(soft_cap, gun), 646: armed(soft_cap, bomb),
        647: armed(head["gbr"], flames), 648: armed(soft_cap, sten()), 649: knitted_cap(), 650: armed(head["gbr"], kukri()),
        651: head["ussr"], 652: armed(head["ussr"], long), 653: armed(head["ussr"], flames), 654: armed(head["ussr"], tommy_gun()),
        655: armed(head["ussr"], skis()),
        657: head["usa"], 658: armed(head["usa"], flames), 659: netted(head["usa"]), 660: armed(head["usa"], carbine()),
        661: head["fra"], 662: armed(head["fra"], long), 663: armed(head["fra"], flames),
        664: head["ita"], 665: tall_helmet(), 666: armed(head["ita"], flames),
        667: head["minor"], 668: armed(head["minor"], long), 670: head["partisan"]})
    out[656] = out[669] = horse(objects)
    return out


def preview():
    """Original (from the ROM) and HD icon of every infantry unit, both four times the original's size, doubled."""
    import sys
    sys.path.insert(0, str(ART.parents[1] / "tools"))
    import battle
    import build_art
    rom = battle.ROM.read_bytes()
    word = lambda a: rom[a] << 8 | rom[a + 1]
    colours = {10: (68, 102, 204), 11: (102, 136, 238), 12: (238, 238, 238), 13: (0, 0, 0)}
    ground, tint = (104, 134, 62), np.array((150, 186, 268)) / 256

    def original(unit):
        im, graphic = Image.new("RGB", (24, 16), ground), word(0x2B1F2 + unit * 34 + 0x14)
        for k in range(6):
            tile = 0x4852A + 32 * word(0x5B42A + graphic * 12 + 2 * k)
            for i in range(64):
                v = rom[tile + i // 2] >> (0 if i & 1 else 4) & 15
                if v:
                    im.putpixel((k // 2 * 8 + i % 8, k % 2 * 8 + i // 8), colours[v])
        return im.resize((192, 128), Image.Resampling.NEAREST)

    objects = Image.open(ART / "objects.png")
    ours = draw(objects)
    names = {u.number: u.label.split(" · ")[0].encode("ascii", "ignore").decode().strip() for u in battle.catalog()[633:671]}
    cols, w, h = 5, 408, 158
    sheet = Image.new("RGB", (cols * w, (len(names) + cols - 1) // cols * h), (34, 36, 34))
    d = ImageDraw.Draw(sheet)
    for i, (unit, name) in enumerate(names.items()):
        x, y = i % cols * w + 4, i // cols * h + 22
        d.text((x, y - 18), name, fill=(255, 255, 255))
        sheet.paste(original(unit), (x, y))
        icon = build_art.scaled(ours[unit], w=width(ours[unit], 74), sharp=1.5)
        a = np.asarray(icon).astype(float)
        a[..., :3] = (a[..., :3] * tint).clip(0, 255)
        icon = Image.fromarray(a.astype("uint8"))
        cell = Image.new("RGBA", (100, 64), ground + (255,))
        cell.alpha_composite(icon, ((100 - icon.width) // 2, (64 - icon.height) // 2))
        sheet.paste(cell.convert("RGB").resize((200, 128), Image.Resampling.NEAREST), (x + 200, y))
    sheet.save(PREVIEW)


if __name__ == "__main__":
    preview()
