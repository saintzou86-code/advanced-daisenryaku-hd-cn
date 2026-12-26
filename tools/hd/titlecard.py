"""The card on the title menu: our own label in the manner of a cartridge of about 1990 (docs/notes/menu.md, "Title card").

    python tools/hd/titlecard.py --sheet FILE.png     the designs that were compared, on a picture of the menu's size

`tables` gives the pictures of the art file: `titlecard`, and `tc_0` .. `tc_9`, `tc_.` for the version, which the program
sets behind VER itself, so that it is always that of the build. Everything is drawn here from art/hd (a Tiger I, the forest) and
Noto Sans SC; nothing is taken from a cartridge, box or mark of others.
"""
import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

import units

ART = units.UNITS.parent
LANCZOS = Image.Resampling.LANCZOS
K = 2                                          # drawn twice as large
INK, NIGHT, OLIVE, MOSS = (11, 13, 9), (24, 27, 18), (58, 62, 40), (84, 88, 58)
BRASS, PAPER, RED = (176, 146, 82), (232, 226, 192), (184, 46, 28)
TITLE, SUB = "大战略", "非官方高清重制版"
LATIN = "ADVANCED DAISENRYAKU  UNOFFICIAL HD REMASTER"
NOTICE = "免费发布 · 禁止商用", "转载请保留作者署名", "如果你是花钱买的，请退款"
CREDITS = "制作 saintzou86-code · 基于 hexporter 的移植与 segagenesisrecomp", "不含游戏 ROM · 与 SEGA、SystemSoft 无关"
MARKS = "4× HD", "16:9", "PC"
CALM = .80                                     # the whole card: below the white of the menu
DIGITS, DIGIT_PX = "0123456789.", 18.5
VERSION_X = 1048                               # the version begins here, its middle at row 25 (title_card in ad_hd.c)


def font(size, black=False):
    return ImageFont.truetype(str(ART / f"NotoSansSC-{'Black' if black else 'Medium'}.otf"), round(size * K))


def cloud(w, h, cell, seed):
    rng = np.random.default_rng(seed)
    g = Image.fromarray(rng.random((h // cell + 3, w // cell + 3)).astype("float32"))
    return np.asarray(g.resize(((w // cell + 3) * cell, (h // cell + 3) * cell), Image.Resampling.BICUBIC))[:h, :w]


def scene(w, h, tank, middle, foot, horizon=.52):
    """The picture field, w x h: evening over the forest, a Tiger `tank` wide, its middle and foot line as given."""
    w, h, tank, middle, foot = (round(v * K) for v in (w, h, tank, middle, foot))
    land = Image.open(ART / "bg-forest.png").convert("RGB")
    k = max(w / land.width, h / 520)            # the source's horizon lies at .37 of its height
    top = land.height * .40 - horizon * h / k
    top = min(max(top, 0), land.height - h / k)
    left = (land.width - w / k) / 2
    a = np.asarray(land.resize((w, h), LANCZOS, box=(left, top, left + w / k, top + h / k))).astype(float) / 255
    grey = a @ (.3, .59, .11)
    tone = [np.interp(grey, (0, .22, .45, .72, 1), c) for c in ((.03, .17, .44, .82, .98), (.04, .17, .36, .56, .84), (.03, .11, .19, .25, .55))]
    a = np.dstack(tone) * .74 + a * (.30, .27, .16)
    v = np.linspace(0, 1, h)[:, None, None]
    a *= 1 - .50 * (1 - v / horizon).clip(0, 1) ** 1.5 - .42 * ((v - .72) / .28).clip(0, 1)      # dark above and below: the light lies on the horizon
    ground = a.copy()

    sheet = Image.open(units.UNITS / "ger-tanks3.png").convert("RGBA")
    tiger = units.cut_out(sheet, units.things_on(sheet), 2)
    tiger = tiger.crop(tiger.getbbox())
    tall = round(tiger.height * tank / tiger.width)
    tiger = tiger.convert("RGBa").resize((tank, tall), LANCZOS).convert("RGBA")
    x, y = middle - tank // 2, foot - tall
    shade = Image.new("L", (w, h))
    ImageDraw.Draw(shade).ellipse((x + tank * .24, foot - tall * .10, x + tank * 1.10, foot + tall * .07), fill=215)
    shade = np.asarray(shade.filter(ImageFilter.GaussianBlur(5 * K))).astype(float)[..., None] / 255
    a *= 1 - .80 * shade
    layer = Image.new("RGBA", (w, h))
    layer.paste(tiger, (x, y))
    t = np.asarray(layer).astype(float) / 255
    rng = np.random.default_rng(5)
    blades = np.repeat(rng.random(w // K + 1) ** 2 * 7 * K, K)[:w]           # grass before the tracks
    cover = t[..., 3:] * (np.arange(h)[:, None] < foot - blades)[..., None]
    a = a * (1 - cover) + t[..., :3] * (1.02, .93, .74) * .94 * cover
    return Image.fromarray((a * 255).clip(0, 255).astype("uint8")), ground


class Card:
    def __init__(self, w, h):
        self.im = Image.new("RGB", (w * K, h * K), NIGHT)
        self.d = ImageDraw.Draw(self.im)
        self.w, self.h = w, h

    def box(self, x0, y0, x1, y1, col, line=None, width=1):
        self.d.rectangle([round(v * K) for v in (x0, y0, x1, y1)][:2] + [round(x1 * K) - 1, round(y1 * K) - 1], fill=col, outline=line, width=width * K)

    def text(self, x, y, s, size, col, black=False, width=None, anchor="l", shadow=None):
        """y = the middle of the letters. width: spread to it."""
        f = font(size, black)
        box = f.getbbox("国" if any(ord(c) > 0x2E00 for c in s) else "H")
        ty = y * K - (box[1] + box[3]) / 2
        if width:
            ink = [f.getbbox(c) for c in s]
            free = (width * K - sum(b[2] - b[0] for b in ink)) / (len(s) - 1)
            at = []
            px = x * K
            for b in ink:
                at.append(px - b[0])
                px += b[2] - b[0] + free
            parts = list(zip(at, s))
        else:
            n = f.getlength(s)
            parts = [(x * K - (n if anchor == "r" else n / 2 if anchor == "m" else 0), s)]
        for px, part in parts:
            if shadow:
                self.d.text((px + 3 * K, ty + 3 * K), part, font=f, fill=shadow)
            self.d.text((px, ty), part, font=f, fill=col)

    def column(self, x, y0, y1, s, size, col):
        for i, c in enumerate(s):
            self.text(x, y0 + (y1 - y0) * (i + .5) / len(s), c, size, col, True, anchor="m")

    def marks(self, right, y, words=MARKS, size=17):
        for word in reversed(words):
            n = font(size, True).getlength(word) / K + 18
            self.box(right - n, y - 14, right, y + 14, None, BRASS, 2)
            self.text(right - n / 2, y, word, size, BRASS, True, anchor="m")
            right -= n + 8

    def done(self, calm=CALM, corner=16, frame=BRASS):
        """Frame, print, wear, rounded corners -> RGBA at the size of the HD picture."""
        w, h = self.im.size
        for inset, col, width in ((0, INK, 3), (3, frame, 5), (8, INK, 2)):
            self.d.rounded_rectangle((inset * K, inset * K, w - 1 - inset * K, h - 1 - inset * K), (corner - inset) * K, outline=col, width=width * K)
        im = self.im.resize((self.w, self.h), LANCZOS)
        a = np.asarray(im).astype(float)
        w, h = self.w, self.h
        rng = np.random.default_rng(11)
        a *= 1 + (rng.random((h, w, 1)) - .5) * .07 + (cloud(w, h, 60, 12)[..., None] - .5) * .10     # paper and ink
        a *= 1 - .025 * (np.arange(h)[:, None, None] % 3 == 0)
        x, y = np.meshgrid(np.arange(w), np.arange(h))
        edge = np.minimum(np.minimum(x, w - 1 - x), np.minimum(y, h - 1 - y))
        corner_near = np.hypot(np.minimum(x, w - 1 - x), np.minimum(y, h - 1 - y))
        chips = cloud(w, h, 7, 13) * .6 + cloud(w, h, 3, 14) * .4
        worn = (chips > .68 + .03 * edge - .20 * np.exp(-corner_near / 22)) & (edge > 2) & (edge < 8)
        a[worn] = a[worn] * .45 + np.array((52, 48, 36)) * .55
        lines = Image.new("L", (w * 2, h * 2))
        d = ImageDraw.Draw(lines)
        for _ in range(9):                      # faint scratches
            px, py, n = rng.random() * w * 2, rng.random() * h * 2, 40 + rng.random() * 130
            d.line((px, py, px + n, py - n * (.2 + rng.random() * .3)), fill=60, width=1)
        a += np.asarray(lines.resize((w, h), LANCZOS)).astype(float)[..., None] * .35
        shape = Image.new("L", (w * 4, h * 4))
        ImageDraw.Draw(shape).rounded_rectangle((0, 0, w * 4 - 1, h * 4 - 1), corner * 4, fill=255)
        out = Image.fromarray((a * calm).clip(0, 255).astype("uint8")).convert("RGBA")
        out.putalpha(shape.resize((w, h), LANCZOS))
        return out


def label():
    """A: a label, title left, picture in the middle, notice right."""
    c = Card(1120, 284)
    c.box(0, 0, 1120, 42, OLIVE)
    c.text(76, 25, LATIN, 18.5, PAPER, True)
    c.text(VERSION_X - 6, 25, "VER", 18.5, BRASS, True, anchor="r")
    c.box(0, 42, 1120, 45, INK)
    c.box(0, 45, 60, 284, RED)
    c.column(35, 66, 252, "非卖品", 32, PAPER)
    c.text(76, 104, TITLE, 112, PAPER, True, width=380, shadow=INK)
    c.text(76, 190, SUB, 47, BRASS, True, width=380)
    im, _ = scene(336, 164, 290, 168, 144)
    c.im.paste(im, (474 * K, 53 * K))
    c.box(474, 53, 810, 217, None, INK, 3)
    for i, line in enumerate(NOTICE):
        c.text(826, 80 + i * 55, line, 23 if i < 2 else 22.5, PAPER)
        if i < 2:
            c.box(826, 107 + i * 55, 1100, 109 + i * 55, OLIVE)
    c.box(60, 222, 1120, 284, INK)
    c.text(76, 237, CREDITS[0], 19, (196, 192, 162))
    c.text(76, 261, CREDITS[1], 19, (196, 192, 162))
    c.marks(1100, 249)
    return c.done()


def panorama():
    """B: the picture over the whole width, the title on its dark left side."""
    c = Card(1120, 284)
    im, _ = scene(1120, 186, 330, 640, 164, .5)
    a = np.asarray(im).astype(float)
    x = np.linspace(0, 1120, a.shape[1])
    dark = np.interp(x, (0, 380, 560, 760, 850, 1120), (.93, .84, 0, 0, .80, .88))[None, :, None]
    c.im.paste(Image.fromarray((a * (1 - dark) + np.array(INK) * dark).astype("uint8")), (0, 40 * K))
    c.box(0, 0, 1120, 40, RED)
    c.text(30, 24, LATIN, 18, PAPER, True)
    c.box(0, 40, 1120, 43, INK)
    c.text(30, 102, TITLE, 114, PAPER, True, width=400, shadow=INK)
    c.text(30, 190, SUB, 49, BRASS, True, width=400, shadow=INK)
    for i, line in enumerate(NOTICE):
        c.text(1096, 78 + i * 52, line, 23, PAPER, anchor="r")
        if i < 2:
            c.box(820, 103 + i * 52, 1096, 105 + i * 52, MOSS)
    c.box(0, 224, 1120, 227, BRASS)
    c.box(0, 227, 1120, 284, INK)
    c.text(30, 242, CREDITS[0], 18.5, (190, 186, 156))
    c.text(30, 265, CREDITS[1], 18.5, (190, 186, 156))
    c.marks(1096, 252, ("非卖品", *MARKS))
    return c.done()


def cover():
    """C: a box front beside the menu."""
    c = Card(440, 640)
    c.box(0, 0, 440, 44, RED)
    c.text(220, 27, "UNOFFICIAL HD REMASTER", 19, PAPER, True, anchor="m")
    c.text(28, 112, TITLE, 118, PAPER, True, width=384, shadow=INK)
    c.text(28, 202, SUB, 47, BRASS, True, width=384)
    im, _ = scene(424, 228, 350, 212, 198)
    c.im.paste(im, (8 * K, 236 * K))
    c.box(0, 233, 440, 237, BRASS)
    c.box(0, 464, 440, 468, BRASS)
    for i, line in enumerate(NOTICE):
        c.text(220, 490 + i * 32, line, 24, PAPER, anchor="m")
    c.box(0, 574, 440, 640, INK)
    c.text(220, 590, "制作 saintzou86-code · 基于 hexporter 的移植", 17, (190, 186, 156), anchor="m")
    c.text(220, 614, CREDITS[1], 17, (190, 186, 156), anchor="m")
    return c.done()


DESIGNS = (("A", label, (80, 12)), ("B", panorama, (80, 12)), ("C", cover, (36, 128)))


def digits():
    f = font(DIGIT_PX, True)
    box = f.getbbox("0")
    for char in DIGITS:
        im = Image.new("L", (round(f.getlength(char)), box[3] - box[1] + 4 * K))
        ImageDraw.Draw(im).text((0, 2 * K - box[1]), char, font=f, fill=255)
        im = im.resize((round(im.width / K), im.height // K), LANCZOS)
        out = Image.new("RGBA", im.size, tuple(round(v * CALM) for v in PAPER))
        out.putalpha(im)
        yield f"tc_{char}", out


def tables():
    return {"titlecard": label(), **dict(digits())}


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sheet", type=Path, required=True)
    ap.add_argument("--menu", type=Path, help="HD screenshot of the menu to lay them on")
    args = ap.parse_args()
    under = Image.open(args.menu).convert("RGB") if args.menu else Image.new("RGB", (1592, 896), INK)
    sheet = Image.new("RGB", (under.width, 0))
    shots = []
    for name, draw, (x, y) in DESIGNS:
        im = under.copy()
        card = draw()
        im.paste(card, (x + (under.width - 1280) // 2, y), card)
        shots.append(im)
    sheet = Image.new("RGB", (under.width, sum(s.height + 8 for s in shots) - 8), (90, 90, 90))
    for i, im in enumerate(shots):
        sheet.paste(im, (0, i * (under.height + 8)))
    sheet.save(args.sheet)
