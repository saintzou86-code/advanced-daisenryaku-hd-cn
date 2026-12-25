"""Vehicle masters for the HD art (docs/notes/hd-art.md): side view, guns left, camera ~12 degrees up.

Geometry comes from the plates listed in skill/battle-art/SKILL.md; the plates themselves are not
part of the output. `panzer1a()` is drawn from scratch, `panzer35t()` adds the visible top surfaces
to the painted side view in art/hd/pz35t.png. Both return (RGBA image, wheels, track) where wheels is
a list of (x, y, radius) and track the y range of the lower track run, for the moving frames.
"""
from math import cos, pi, sin
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter

ART = Path(__file__).resolve().parents[2] / "art" / "hd"

ROOF, LIT, STEEL, SHADE, DEEP = (132, 141, 156), (104, 114, 131), (78, 87, 104), (50, 57, 71), (22, 25, 33)
RUBBER, TRACK, TRACK_LIT = (26, 27, 31), (58, 54, 52), (104, 98, 92)

# Set by raised.py while it draws a gun that raises its barrel: degrees added, and canvas above as a share of the width.
LAY = {"deg": 0, "room": 0}


def extra_rows(w):
    """Canvas rows above for the raised barrel of a drawing w pixels wide; even, because drawings are halved at the end."""
    return int(w * LAY["room"] / 2) * 2


def mirrored(a, rows):
    """Wear and camouflage made for the plain canvas, continued upwards: what stands still keeps its paint."""
    return np.pad(a, [(rows, 0)] + [(0, 0)] * (a.ndim - 1), mode="reflect") if rows else a


def halved(im, rows):
    """Half size. The picture falls on the same pixels whatever number of `rows` was added above."""
    w, h = im.width // 2, (im.height - rows) // 2
    if not rows:
        return im.resize((w, h), Image.Resampling.LANCZOS)
    s, high = (im.height - rows) / h, h + rows // 2 - 1
    return im.resize((w, high), Image.Resampling.LANCZOS, box=(0, im.height - high * s, im.width, im.height))


def trimmed(im):
    """Cut to its content; the poses of a gun keep their common canvas."""
    return im if LAY["room"] else im.crop(im.getbbox())


class Pen:
    def __init__(self, w, h, seed):
        self.im = Image.new("RGBA", (w, h))
        self.rng = np.random.default_rng(seed)

    def face(self, pts, top, bottom=None, edge=True, blur=0):
        """Shaded plate: vertical gradient, fine wear, lit upper and dark lower edge."""
        bottom = bottom or tuple(int(c * .78) for c in top)
        w, h = self.im.size
        mask = Image.new("L", (w, h))
        ImageDraw.Draw(mask).polygon(pts, fill=255)
        ys = [p[1] for p in pts]
        y0, y1 = min(ys), max(ys)
        t = np.clip((np.arange(h) - y0) / max(1, y1 - y0), 0, 1)[:, None, None]
        rgb = np.array(top)[None, None] * (1 - t) + np.array(bottom)[None, None] * t
        rgb = np.repeat(rgb, w, 1) + self.rng.normal(0, 3.5, (h, w, 1))
        layer = Image.fromarray(np.clip(rgb, 0, 255).astype("uint8")).convert("RGBA")
        layer.putalpha(mask)
        self.im.alpha_composite(layer)
        if edge:
            d = ImageDraw.Draw(self.im)
            for a, b in zip(pts, pts[1:] + pts[:1]):
                up = b[0] > a[0]            # clockwise polygons: upper edges run to the right
                d.line((a, b), fill=tuple(min(255, c + 30) for c in top) if up else DEEP, width=3 if up else 4)

    def ellipse(self, box, fill, outline=None, width=3):
        ImageDraw.Draw(self.im).ellipse(box, fill=fill, outline=outline, width=width)

    def line(self, pts, fill, width):
        ImageDraw.Draw(self.im).line(pts, fill=fill, width=width, joint="curve")

    def rivets(self, a, b, n, r=3):
        for i in range(n):
            x = a[0] + (b[0] - a[0]) * i / (n - 1)
            y = a[1] + (b[1] - a[1]) * i / (n - 1)
            self.ellipse((x - r, y - r + 1, x + r, y + r + 1), DEEP)
            self.ellipse((x - r, y - r, x + r - 1, y + r - 1), ROOF)


def cross(pen, x, y, s):
    d = ImageDraw.Draw(pen.im)
    for grow, col in ((s * .28, (214, 216, 214)), (0, (18, 18, 20))):
        t = s * .34 + grow
        d.rectangle((x - s - grow * .1, y - t, x + s + grow * .1, y + t), fill=col)
        d.rectangle((x - t, y - s - grow * .1, x + t, y + s + grow * .1), fill=col)


def track_belt(pen, path, width, step=15):
    pen.line(path + path[:2], DEEP, width + 8)
    pen.line(path + path[:2], TRACK, width)
    # link gaps at a constant distance along the belt
    dist = 0
    for (x0, y0), (x1, y1) in zip(path, path[1:] + path[:1]):
        length = max(1e-6, ((x1 - x0) ** 2 + (y1 - y0) ** 2) ** .5)
        nx, ny = -(y1 - y0) / length * width / 2, (x1 - x0) / length * width / 2
        pos = (-dist) % step
        while pos < length:
            x, y = x0 + (x1 - x0) * pos / length, y0 + (y1 - y0) * pos / length
            pen.line([(x - nx, y - ny), (x + nx, y + ny)], TRACK_LIT, 4)
            pos += step
        dist += length


def arc(cx, cy, r, a0, a1, n=14):
    return [(cx + r * cos(pi * (a0 + (a1 - a0) * i / n) / 180), cy + r * sin(pi * (a0 + (a1 - a0) * i / n) / 180))
            for i in range(n + 1)]


def panzer1a():
    p = Pen(1160, 640, 1)
    wheels = [(300, 508, 63), (458, 508, 63), (631, 508, 63), (790, 508, 63), (962, 508, 66)]
    # far track: only a dark sliver behind the hull
    p.face([(150, 330), (1010, 318), (1040, 470), (930, 556), (300, 556), (120, 470)], DEEP, (12, 13, 17), edge=False)
    # lower hull side
    p.face([(150, 318), (1100, 318), (1040, 470), (880, 520), (260, 520), (170, 440)], (38, 43, 54), (20, 22, 29), edge=False)
    # suspension: outer girder joins the last axles
    belt = (arc(148, 432, 82, 100, 270) + [(400, 354), (560, 358), (760, 366), (900, 398)]
            + arc(962, 508, 72, 300, 450) + [(800, 580), (600, 580), (420, 580), (300, 580), (230, 560)])
    track_belt(p, belt, 17)
    p.ellipse((78, 362, 218, 502), DEEP)                                  # drive sprocket
    p.ellipse((86, 368, 212, 494), SHADE, STEEL, 5)
    p.ellipse((112, 394, 186, 468), STEEL, DEEP, 4)
    p.ellipse((134, 416, 164, 446), LIT)
    for i in range(8):
        a = i * pi / 4
        p.ellipse((149 + 49 * cos(a) - 5, 431 + 49 * sin(a) - 5, 149 + 49 * cos(a) + 5, 431 + 49 * sin(a) + 5), DEEP)
    for x in (372, 552, 730):                                              # return rollers
        p.ellipse((x - 27, 368, x + 27, 422), DEEP)
        p.ellipse((x - 20, 375, x + 20, 415), STEEL, SHADE, 5)
        p.ellipse((x - 7, 388, x + 7, 402), LIT)
    for i, (x, y, r) in enumerate(wheels):
        p.ellipse((x - r, y - r, x + r, y + r), RUBBER)
        p.ellipse((x - r + 10, y - r + 10, x + r - 10, y + r - 10), (30, 33, 41), LIT, 6)
        for k in range(6 if i < 4 else 7):
            a = k * 2 * pi / (6 if i < 4 else 7) + .3
            p.line([(x, y), (x + (r - 15) * cos(a), y + (r - 15) * sin(a))], STEEL, 11)
        p.ellipse((x - 16, y - 16, x + 16, y + 16), LIT, DEEP, 4)
    p.face([(470, 476), (970, 486), (972, 520), (470, 512)], LIT, SHADE)
    for x, y in ((478, 494), (631, 498), (790, 500), (962, 503)):
        p.ellipse((x - 13, y - 13, x + 13, y + 13), STEEL, DEEP, 4)
    # hull top: front deck, engine deck (top surfaces)
    p.face([(170, 262), (420, 250), (420, 298), (120, 306)], ROOF, LIT)
    p.face([(800, 214), (1010, 226), (1072, 296), (800, 300)], ROOF, LIT)
    for i in range(6):
        p.line([(880 + i * 22, 230 + i), (896 + i * 24, 266 + i)], SHADE, 6)
    p.face([(1010, 226), (1034, 236), (1088, 306), (1072, 300)], SHADE)
    # fender: visible top band, then its edge
    p.face([(86, 322), (150, 296), (1084, 296), (1100, 316), (96, 332)], ROOF, LIT)
    p.face([(96, 330), (1100, 314), (1104, 328), (150, 344), (96, 350)], SHADE, DEEP, edge=False)
    p.face([(52, 420), (56, 372), (96, 326), (150, 316), (150, 334), (104, 350), (80, 384), (80, 424)], STEEL, SHADE)
    p.face([(1084, 314), (1104, 316), (1150, 404), (1122, 408), (1060, 340)], STEEL, SHADE)
    # tools and exhaust on the fender
    p.line([(190, 300), (470, 288)], (30, 30, 32), 11)
    p.line([(200, 296), (460, 285)], (122, 106, 84), 5)
    p.ellipse((128, 262, 156, 296), LIT, DEEP, 4)
    p.face([(850, 246), (1030, 252), (1034, 300), (850, 296)], (112, 86, 68), (58, 42, 36))
    for i in range(12):
        p.line([(860 + i * 15, 250), (860 + i * 15, 294)], (74, 56, 46), 4)
    # superstructure side with vision ports
    p.face([(470, 172), (812, 172), (878, 304), (392, 304), (440, 250)], STEEL, SHADE)
    p.face([(470, 172), (440, 250), (392, 304), (430, 304), (478, 252), (504, 172)], LIT, STEEL, edge=False)
    p.rivets((440, 290), (850, 290), 16)
    for x in (500, 760):
        p.face([(x, 206), (x + 58, 206), (x + 62, 234), (x - 4, 234)], LIT, SHADE)
        p.line([(x + 6, 222), (x + 52, 222)], DEEP, 6)
    p.face([(588, 188), (728, 188), (734, 284), (584, 284)], (84, 93, 110), (58, 65, 80))
    cross(p, 658, 238, 27)
    # superstructure roof around the turret
    p.face([(500, 132), (786, 132), (812, 174), (470, 174)], ROOF, LIT)
    # turret: shadow, side, roof with hatch
    p.ellipse((486, 138, 806, 186), (40, 45, 56))
    for dy in (-24, 0):                                                    # twin MG 13, far one higher
        p.line([(326, 118 + dy), (500, 120 + dy)], DEEP, 17)
        p.line([(330, 115 + dy), (500, 117 + dy)], LIT, 7)
        p.line([(404, 118 + dy), (470, 119 + dy)], STEEL, 15)
        for i in range(4):
            p.ellipse((410 + i * 15, 114 + dy, 417 + i * 15, 121 + dy), DEEP)
    p.face([(520, 76), (738, 72), (800, 164), (506, 166)], STEEL, SHADE)
    p.face([(520, 76), (506, 166), (584, 166), (584, 74)], LIT, STEEL, edge=False)
    p.ellipse((458, 68, 540, 158), STEEL, DEEP, 5)
    p.ellipse((468, 74, 516, 134), LIT)
    p.face([(640, 100), (700, 100), (706, 130), (640, 130)], LIT, SHADE)
    p.line([(648, 118), (696, 118)], DEEP, 5)
    p.face([(548, 34), (706, 32), (742, 74), (518, 78)], (150, 158, 172), ROOF)
    p.ellipse((588, 38, 694, 70), LIT, SHADE, 4)
    p.line([(594, 53), (688, 53)], SHADE, 4)
    p.ellipse((560, 40, 582, 54), STEEL, DEEP, 3)
    return p.im.crop(p.im.getbbox()), *offset(p.im.getbbox(), wheels, (570, 596))


def offset(box, wheels, track):
    return [(x - box[0], y - box[1], r) for x, y, r in wheels], (track[0] - box[1], track[1] - box[1])


def panzer35t():
    side = Image.open(ART / "pz35t.png").convert("RGBA")
    lift = 40                                   # room for the raised far edges
    im = Image.new("RGBA", (side.width, side.height + lift))
    p = Pen(*im.size, 2)
    y = lambda v: v + lift
    # far running gear and fender: slivers behind the near side
    p.face([(60, y(476)), (150, y(434)), (1400, y(492)), (1490, y(540)), (1470, y(640)), (60, y(600))], DEEP, edge=False)
    p.face([(70, y(458)), (300, y(424)), (1380, y(476)), (1480, y(520)), (1500, y(552)), (40, y(520))], LIT, STEEL)
    # tops of front deck, fighting compartment and engine deck
    p.face([(300, y(372)), (520, y(346)), (560, y(396)), (268, y(420))], ROOF, LIT)
    p.face([(900, y(338)), (1240, y(398)), (1352, y(452)), (1262, y(470)), (916, y(402))], ROOF, LIT)
    for i in range(5):
        p.line([(980 + i * 52, y(362 + i * 9)), (1002 + i * 52, y(398 + i * 9))], SHADE, 7)
    im.alpha_composite(p.im)
    body = side.copy()
    cupola = side.crop((570, 186, 800, 254))    # moved up to stand in the middle of the roof
    ImageDraw.Draw(body).rectangle((560, 180, 800, 253), fill=(0, 0, 0, 0))
    im.alpha_composite(body, (0, lift))
    p.im = im
    p.face([(548, y(214)), (872, y(224)), (926, y(268)), (508, y(258))], (148, 156, 170), ROOF)
    p.rivets((524, y(256)), (926, y(266)), 22, 2)
    p.ellipse((588, y(206), 790, y(250)), SHADE)
    im.alpha_composite(cupola, (570, y(164)))
    p.ellipse((602, y(174), 772, y(206)), ROOF, SHADE, 4)
    p.ellipse((668, y(180), 704, y(194)), LIT, SHADE, 3)
    # near fender top as a thin lit band along its line
    p.line([(40, y(514)), (90, y(476)), (180, y(466)), (620, y(476)), (1290, y(516)), (1450, y(530)), (1494, y(566))], ROOF, 9)
    im = tone(im, (.80, .82, .86))
    wheels = [(338, y(752), 52), (464, y(752), 52), (612, y(752), 52), (738, y(752), 52),
              (886, y(752), 52), (1012, y(752), 52), (1130, y(752), 52), (1256, y(752), 52)]
    box = im.getbbox()
    im = im.crop(box)
    return im, *offset(box, wheels, (y(796), y(824)))


def tone(im, k):
    r, g, b, a = im.split()
    return Image.merge("RGBA", [c.point(lambda v, m=m: min(255, int(v * m))) for c, m in zip((r, g, b), k)] + [a])


def moving(im, wheels, track, phase, count=4):
    """Frame of the running gear: spokes turn, the lower run's links advance."""
    if not phase:
        return im
    out = im.copy()
    for x, y, r in wheels:
        r = int(r * .86)
        disc = im.crop((x - r, y - r, x + r, y + r)).rotate(60 * phase / count, Image.Resampling.BICUBIC)
        mask = Image.new("L", disc.size)
        ImageDraw.Draw(mask).ellipse((1, 1, 2 * r - 2, 2 * r - 2), fill=255)
        out.paste(disc, (x - r, y - r), ImageChops.multiply(mask, disc.getchannel("A")))
    y0, y1 = track
    y1 = min(y1, im.height)
    strip = im.crop((0, y0, im.width, y1))
    shifted = ImageChops.offset(strip, round(15 * phase / count) + 1, 0)
    shifted.putalpha(strip.getchannel("A"))
    out.paste(shifted, (0, y0))
    return out
