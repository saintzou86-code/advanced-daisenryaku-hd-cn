#!/usr/bin/env python3
"""Full-colour HD art of the map and the battles -> build/hd/art.bin (docs/notes/hd-art.md).

    python tools/hd/build_art.py [--preview PNG]      needs Pillow and NumPy; about 8 minutes
    python tools/hd/build_art.py --text               only the lettering in an art file that exists: seconds
    python tools/hd/build_art.py --sea                only the ships and the sea in one: a minute or three

Sources: art/hd/*.png (made for this project, no ROM data) and tools/hd/vehicles.py. Sprites are
written at the sizes the game shows them, so the program only copies them. Format: pack.py.
"""
import argparse
import json
import re
import struct
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageEnhance, ImageFilter, ImageFont

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import figures
import grounds
import hantext
import helmets
import pack
import places
import raised
import seas
import ships
import smoke
import style
import style_icons
import titlecard
import turrets
import units
import vehicles
from vehicles import ART

ROOT = Path(__file__).resolve().parents[2]
LANCZOS = Image.Resampling.LANCZOS
RNG = np.random.default_rng(7)
# Per rank, near to far: vehicle width, and height of a rider or a standing man, in HD pixels.
WIDTH = {305: (138, 113, 86, 69)}
RIDER, SOLDIER = (76, 62, 46, 38), (68, 55, 41, 34)

images = {}


def load(name):
    return Image.open(ART / f"{name}.png")


def put(name, im):
    assert len(name) < 24 and name not in images, name
    images[name] = im.convert("RGBA")


def scaled(im, w=None, h=None, sharp=1.25):
    w = w or round(im.width * h / im.height)
    h = h or round(im.height * w / im.width)
    # premultiplied resize: no light fringe from transparent pixels
    a = np.asarray(im.convert("RGBA")).astype(float)
    a[..., :3] *= a[..., 3:] / 255
    chans = [Image.fromarray(a[..., k].astype("float32")).resize((w, h), LANCZOS) for k in range(4)]
    a = np.stack([np.asarray(c) for c in chans], -1).clip(0, 255)
    a[..., :3] = (a[..., :3] * 255 / np.maximum(a[..., 3:], 1)).clip(0, 255)
    im = Image.fromarray(a.astype("uint8"))
    alpha = im.getchannel("A")
    im = ImageEnhance.Sharpness(im).enhance(sharp)
    im.putalpha(alpha)
    return im


def scaled_pose(im, rest, w):
    """A raised gun, scaled so that all that stands still falls on the same pixels as in the resting picture."""
    h = round(rest.height * w / rest.width)
    k = rest.height / h
    more = int((im.height - rest.height) / k)
    a = np.asarray(im.convert("RGBA")).astype(float)
    a[..., :3] *= a[..., 3:] / 255
    box = (0, im.height - (h + more) * k, im.width, im.height)
    a = np.stack([np.asarray(Image.fromarray(a[..., i].astype("float32")).resize((w, h + more), LANCZOS, box=box)) for i in range(4)], -1).clip(0, 255)
    a[..., :3] = (a[..., :3] * 255 / np.maximum(a[..., 3:], 1)).clip(0, 255)
    im = Image.fromarray(a.astype("uint8"))
    alpha = im.getchannel("A")
    im = ImageEnhance.Sharpness(im).enhance(1.25)
    im.putalpha(alpha)
    return im


def cells(im, cols, rows):
    w, h = im.width // cols, im.height // rows
    return [im.crop((x * w, y * h, (x + 1) * w, (y + 1) * h)) for y in range(rows) for x in range(cols)]


def noise(w, h, cell, seed=0):
    rng = np.random.default_rng(seed)
    out = np.zeros((h, w))
    for k, amp in ((1, .6), (2, .28), (4, .12)):
        c = max(2, cell // k)
        g = Image.fromarray(rng.random((h // c + 3, w // c + 3)).astype("float32"))
        out += amp * np.asarray(g.resize(((w // c + 3) * c, (h // c + 3) * c), Image.Resampling.BICUBIC))[:h, :w]
    return out


def blur(a, r):
    lo, hi = a.min(), max(a.max(), a.min() + 1e-6)
    im = Image.fromarray(((a - lo) * 255 / (hi - lo)).round().astype("uint8"))
    return np.asarray(im.filter(ImageFilter.GaussianBlur(r))).astype(float) * (hi - lo) / 255 + lo


def tileable(im, size, band=64):
    a = np.asarray(im.convert("RGB").resize((size + band,) * 2, LANCZOS)).astype(float)
    t = np.linspace(0, 1, band)
    a[:band] = a[:band] * t[:, None, None] + a[size:size + band] * (1 - t[:, None, None])
    a[:, :band] = a[:, :band] * t[None, :, None] + a[:, size:size + band] * (1 - t[None, :, None])
    return a[:size, :size]


def match(a, mean, std):
    return ((a - a.mean((0, 1))) / a.std((0, 1)) * np.array(std) + np.array(mean)).clip(0, 255)


def rgb(a):
    return Image.fromarray(a.clip(0, 255).astype("uint8"))


def neutral(im, gear=1.0):
    """Grey with full contrast; the program multiplies it with the army's colour."""
    a = np.asarray(im.convert("RGBA")).astype(float)
    lum = a[..., :3] @ np.array((.3, .59, .11))
    lo, hi = np.percentile(lum[a[..., 3] > 200], (4, 97))
    lum = ((lum - lo) / (hi - lo)).clip(0, 1) ** .72 * 232 + 23
    # `gear` darkens the running gear below the fender, so the hull stands on it
    v = np.arange(a.shape[0]) / a.shape[0]
    dark = 1 - (1 - gear) * ((v - .50) / .08).clip(0, 1)[:, None]
    lum = 255 * (lum / 255) ** (1 + (1 - dark) * 1.6) * dark
    a[..., :3] = lum[..., None]
    return Image.fromarray(a.clip(0, 255).astype("uint8"))


# ---- vehicles, riders, soldiers ----

def lift(im, k):
    alpha = im.getchannel("A")
    out = ImageEnhance.Brightness(im).enhance(k)
    out.putalpha(alpha)
    return out


def fighting_units():
    for uid, (im, wheels, track) in ((305, vehicles.panzer35t()),):
        im = lift(im, 1.12)
        for rank, w in enumerate(WIDTH[uid]):
            for f in range(4):
                put(f"u{uid}_r{rank}_{f}", scaled(vehicles.moving(im, wheels, track, f), w=w))
        # Map icon: the same vehicle; the program lights it in the army's colour.
        icon, w = units.for_map(im, WIDTH[uid][0] / PER_METRE)
        icon = neutral(icon, .8)
        put(f"icon{uid}_4", scaled(icon, w=w, sharp=1.6))
        put(f"icon{uid}_2", scaled(icon, w=w // 2 + 2, sharp=2))
    for name in [n for n in images if n.startswith("u305_") or n.startswith("icon305_")]:    # captured ones
        put(name.replace("305", "350", 1), images[name])
    # Frames 8.. are the march, from the paintings as they are (figures.py); 6 / 7 a rider standing and
    # aiming, 4 / 5 the men firing.
    for uid, name, *sleeve in ((669, "cavalry"), (656, "units/cav-cossack", (52, 50, 32), (112, 106, 68))):
        sheet = load(name).convert("RGBA")
        march, _ = figures.march(sheet, figures.GALLOP, 170, 560, 350)
        riders = dict(zip((6, 7), standing_rider(cells(sheet, 3, 2)[1], *sleeve)))
        riders = {i: im.crop(im.getbbox()) for i, im in riders.items()}
        riders.update({8 + i: im for i, im in enumerate(march)})
        poses(uid, riders, RIDER, 340)
    sheet = load("infantry").convert("RGBA")
    march, _ = figures.march(sheet, figures.RUN, 150, 420, 330)
    found = figures.figures(sheet)
    men = {4: found[4], 5: found[5]}
    men.update({8 + i: im for i, im in enumerate(march)})
    poses(634, men, SOLDIER, 330)


PER_METRE = 28                                 # battle size of the nearest rank
RANKS = (1, .82, .62, .5)


AIR = 192                                      # nearest rank, a fighter of 8.7 m; bigger ones grow with the root
WHOLE = {629: 640, 630: 600, 631: 610, 632: 380, 625: 420, 626: 600, 628: 640, 671: 470, 672: 520, 673: 560, 674: 600, 675: 600, 676: 610, 677: 480, 678: 520, 679: 400}
FORTS = {619: 190, 620: 190, 621: 120, 622: 200, 624: 210, 623: 230, 681: 48}
AIRCRAFT, SHIPS, GUNS = (*range(0, 277), 680), range(671, 680), range(575, 619)


def above_water(im):
    """The red of the bottom paint goes: the hull ends at the water line."""
    a = np.asarray(im).astype(int)
    red = (a[..., 3] > 100) & (a[..., 0] > a[..., 1] * 1.45) & (a[..., 0] > a[..., 2] * 1.35)
    rows = np.nonzero(red.sum(1) > im.width * .3)[0]
    return im.crop((0, 0, im.width, rows[0])) if len(rows) else im


def painted_units():
    for numbers, im, metres in units.cut():
        uid = numbers[0]
        if uid in GUNS and metres < 4.5:        # the men are drawn larger than life, small guns go with them
            metres += (4.5 - metres) * .55
        air, ship = uid in AIRCRAFT, uid in SHIPS
        lifted = raised.poses(uid, im)
        if lifted:
            im = lifted[0]
        if ship:
            im = above_water(im)
        w = WHOLE.get(uid) or FORTS.get(uid) or (AIR * (metres / 8.7) ** .5 if air else metres * PER_METRE)
        still = air or ship or uid in WHOLE or uid in FORTS or uid in GUNS
        frames = [im] if still else [vehicles.moving(im, [], (im.height - 14, im.height), f) for f in range(4)]
        seen = lifted[2] if uid in raised.ICON else im
        icon = neutral(seen)
        wide = min(94, 88 if ship else round(66 + metres * 4.5))
        if seen.height * wide / seen.width > 60:
            wide = round(seen.width * 60 / seen.height)
        if uid in units.VEHICLES:
            right = turrets.fixed(seen, uid)       # the battles have pictures of their own for these (view.py)
            icon, wide = units.for_map(right, metres * right.width / seen.width)
            icon = neutral(icon)
            if right is not seen:
                for n in numbers:
                    style_icons.PAINT[n] = scaled(right, w=round(w * right.width / seen.width))
        for uid in numbers:
            if air or uid == 682:               # the Buffalo stands outside AIRCRAFT
                wide = units.air_icon(im, units.LENGTH.get(uid, metres))
            for rank, k in enumerate(RANKS[:1] if uid in WHOLE else RANKS):
                for f in range(len(frames)):
                    put(f"u{uid}_r{rank}_{f}", scaled(frames[f], w=round(w * k)))
                for f in (1, 2) if lifted else ():
                    put(f"u{uid}_r{rank}_{raised.POSE + f}", scaled_pose(lifted[f], im, round(w * k)))
            put(f"icon{uid}_4", scaled(icon, w=wide, sharp=1.6))
            put(f"icon{uid}_2", scaled(icon, w=wide // 2 + 2, sharp=2))


def infantry():
    """One soldier per sheet in the six poses of the approved painting; 636, 638 and 640 share that one."""
    for uid in (636, 638, 640):
        for name in [n for n in images if n.startswith("u634_")]:
            put(name.replace("634", str(uid), 1), images[name])
    for path in sorted(units.UNITS.glob("inf-*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        sheet = Image.open(path.with_suffix(".png")).convert("RGBA")
        march, _ = figures.march(sheet, (0, 1, 2, 3), 150, 420, 360)
        found = figures.figures(sheet)
        men = {4: found[4], 5: found[5]}
        men.update({8 + i: im for i, im in enumerate(march)})
        for uid in data["units"]:
            poses(uid, men, SOLDIER, 330)


def poses(uid, frames, heights, ref):
    """One scale for all frames; the middle of a frame is the figure's place, its lower edge the ground."""
    for rank, h in enumerate(heights):
        for i, im in frames.items():
            put(f"u{uid}_r{rank}_{i}", scaled(im, w=max(1, round(im.width * h / ref)), h=max(1, round(im.height * h / ref))))


def standing_rider(source, dark=(74, 58, 30), cloth=(134, 104, 54)):
    """Standing and aiming: the galloping frame's body on four resting legs."""
    base = source.copy()
    ImageDraw.Draw(base).rectangle((0, 318, base.width, base.height), fill=(0, 0, 0, 0))
    boot = source.crop((168, 300, 232, 330))
    legs = Image.new("RGBA", base.size)
    d = ImageDraw.Draw(legs)
    for near in (False, True):
        for hind in (True, False):
            x = (128 if hind else 296) + (0 if near else 24)
            hoof = 442 if near else 436
            path = ([(x + 14, 262), (x + 8, 322), (x - 12, 362), (x + 2, 408), (x, hoof - 8)] if hind else
                    [(x, 270), (x + 2, 330), (x + 1, 368), (x, 408), (x + 2, hoof - 8)])
            tones = ((142, 70, 34), (112, 52, 26), (44, 32, 30), (34, 28, 30)) if near else ((92, 44, 24), (72, 34, 20), (30, 24, 24), (26, 22, 24))
            for (p, q, w), c in zip(zip(path, path[1:], (30, 17, 12, 10)), tones):
                d.line((p, q), fill=(18, 12, 12), width=w + 5)
                d.ellipse((q[0] - w / 2, q[1] - w / 2, q[0] + w / 2, q[1] + w / 2), fill=c)
                d.line((p, q), fill=c, width=w)
            d.polygon([(x - 9, hoof - 14), (x + 10, hoof - 14), (x + 16, hoof), (x - 10, hoof)], fill=(20, 17, 18))
    legs.alpha_composite(base)
    legs.alpha_composite(boot, (168, 300))
    tail = Image.new("RGBA", base.size)                        # resting tail hangs down
    t = ImageDraw.Draw(tail)
    ImageDraw.Draw(legs).rectangle((0, 200, 104, 317), fill=(0, 0, 0, 0))
    for i in range(16):
        t.line([(112, 246), (98 - i % 5, 262 + i % 3), (90 - i, 300), (94 - i, 340 + i % 7 * 4)], fill=(24 + i, 19 + i, 20 + i), width=6)
    tail.alpha_composite(legs)
    aim = tail.copy()
    a = ImageDraw.Draw(aim)
    a.line([(246, 196), (286, 186), (318, 178)], fill=dark, width=17)
    a.line([(246, 196), (286, 186), (318, 178)], fill=cloth, width=10)
    a.line([(240, 178), (330, 174)], fill=(78, 42, 22), width=12)
    a.line([(300, 172), (400, 168)], fill=(30, 31, 36), width=7)
    return [tail, aim]


# ---- map ----

def map_art():
    grass = tileable(load("grass"), 512)
    mirror = tileable(load("grass").transpose(Image.Transpose.FLIP_LEFT_RIGHT), 512)
    m = noise(512, 512, 32, 3)[..., None]
    m = ((m - m.min()) / np.ptp(m) * 3 - 1).clip(0, 1)
    # Mean and spread measured on the grass of the approved map picture.
    put("tex_grass", rgb(match(grass * m + mirror * (1 - m), (107, 143, 42), (27, 23, 17))))
    rock = tileable(load("mountain"), 512)
    put("tex_rock", rgb(match(rock, (131, 106, 72), (34, 30, 25))))
    grain = np.stack([noise(512, 512, c, 11 + c) for c in (6, 14, 40)], -1).mean(-1)
    grain = (grain - grain.mean()) / grain.std()
    speck = np.random.default_rng(5).normal(0, 1, (512, 512))
    speck = blur(speck, .8)
    for name, col, g, s in (("tex_rough", (193, 158, 106), 13, 40), ("tex_road", (205, 188, 156), 6, 16),
                            ("tex_soil", (84, 88, 38), 9, 26)):
        a = np.array(col, float)[None, None] + (grain * g + speck * s)[..., None] * np.array((1, .95, .8))
        put(name, rgb(a))
    for i, c in enumerate(cells(load("features"), 4, 4)):
        c = c.crop(c.getbbox())
        kind, n = (("tree", i) if i < 8 else ("peak", i - 8) if i < 12 else ("stone", i - 12))
        w = {"tree": 42, "peak": 62, "stone": 34}[kind]
        w = round(w * (c.width / 230) ** .5) if kind != "stone" else w
        im = scaled(c, w=w, h=round(w * .74) if kind == "peak" else None, sharp=1.4)
        if kind == "peak":
            im = lift(im, 1.12)
        put(f"{kind}{n}", im)
        put(f"{kind}{n}_s", places.snowy(im, {"tree": .72, "peak": .95, "stone": .8}[kind], 60 + i, .1))
    town, capital, _, _ = [c.crop(c.getbbox()) for c in cells(load("objects"), 2, 2)]
    put("town", lift(scaled(town, w=88, sharp=1.3), 1.12))
    put("capital", lift(scaled(capital, w=98, sharp=1.3), 1.25))
    put("ruin", scaled(places.wreck(town, 31), w=88, sharp=1.3))
    for name, im, w in (("hangar", places.hangar(), 60), ("hangar_ruin", places.hangar(True), 60),
                        ("port", places.port(), 92), ("port_ruin", places.port(True), 92), ("fort", places.fort(), 86)):
        put(name, scaled(im, w=w, sharp=1.3))
    for name in ("town", "capital", "ruin", "hangar", "hangar_ruin", "port", "port_ruin", "fort"):
        put(f"{name}_s", places.snowy(images[name], .85, 71, .05))
    for i in range(3):
        put(f"crater{i}", scaled(places.crater(41 + i), w=(24, 19, 15)[i]))
    for i in range(4):
        im = scaled(places.bush(51 + i), w=(17, 15, 18, 14)[i], sharp=1.4)
        put(f"bush{i}", im)
        put(f"bush{i}_s", places.snowy(im, .75, 55 + i))
    for i in range(2):
        put(f"reed{i}", scaled(places.reed(58 + i), w=(16, 13)[i]))
    for name, im in places.textures().items():
        put(name, im)
    # Helmets and other head-dress, for every unit as the original distinguishes them; all equally wide.
    for uid, im in helmets.draw(load("objects")).items():
        for k, w in ((4, 60), (2, 30)):         # as high as a Panzer IV
            put(f"icon{uid}_{k}", scaled(im, w=helmets.width(im, w), sharp=1.5 if k == 4 else 1.8))


# ---- battle backdrops ----

def battle_art():
    for name, im in grounds.build(load, scaled, images).items():
        put(name, im)


def sea_art():
    """Ships, seas and their smoke and water (ships.py, seas.py, smoke.py), over the finished pictures: these are not styled again."""
    images.update(seas.build(images["bg_sea"], images["bg_port"]))
    for name, data, small in ships.every():
        images[name] = ships.as_image(data)
        if name[4:7].isdigit() and name.endswith("_0") and "t" not in name:
            images[f"u{name[4:7]}_r0_0"] = small              # tells the program that there is one
    images.update(smoke.pictures())


# ---- title and credits of the intro ----

# Boxes of the original characters on the 320x224 screen: x, y, width, height, slant.
TITLE = (("大", 53, 74, 74, 93, -.05), ("战", 119, 72, 77, 95, 0), ("略", 188, 72, 80, 95, .10))


def stone(char, w, h, slant):
    """A character cut from cracked grey stone with brown sides, as the original title."""
    font = ImageFont.truetype(str(ART / "NotoSansSC-Black.otf"), 400)
    box = font.getbbox(char)
    face = Image.new("L", (box[2] - box[0], box[3] - box[1]))
    ImageDraw.Draw(face).text((-box[0], -box[1]), char, font=font, fill=255)
    pad, depth = 40, 22
    fw, fh = w * 4 - depth, h * 4 - depth
    lean = abs(slant) * fh
    face = face.resize((round(fw - lean), fh), LANCZOS)
    wide = Image.new("L", (fw + 2 * pad, fh + 2 * pad))
    wide.paste(face, (pad, pad))
    k = -slant                                   # the foot leans out to the right for slant > 0
    wide = wide.transform(wide.size, Image.Transform.AFFINE, (1, k, -k * pad if k < 0 else -lean - k * pad, 0, 1, 0), Image.Resampling.BICUBIC)
    wide = wide.filter(ImageFilter.MaxFilter(5))
    W, H = wide.width + depth, wide.height + depth
    side = np.zeros((H, W))
    m = np.asarray(wide).astype(float) / 255
    for i in range(depth, 0, -1):
        side[i:i + m.shape[0], i // 2:i // 2 + m.shape[1]] = np.maximum(side[i:i + m.shape[0], i // 2:i // 2 + m.shape[1]], m)
    top = np.zeros((H, W))
    top[:m.shape[0], :m.shape[1]] = m
    grain = (noise(W, H, 5, 91) - .5) * 60 + (noise(W, H, 26, 92) - .5) * 46
    n = noise(W, H, 70, 93)
    crack = np.exp(-((n - .5) / .007) ** 2) * 78 + np.exp(-((noise(W, H, 44, 94) - .47) / .006) ** 2) * 56
    lit = blur(top, 2)
    edge = np.roll(lit, (3, 3), (0, 1)) - np.roll(lit, (-3, -3), (0, 1))
    grey = 158 + grain - crack - edge * 90
    rock = 86 + grain * .8
    col = np.where(top[..., None] > .5, grey[..., None] * np.array((1, 1, .98)), rock[..., None] * np.array((1.18, .82, .52)))
    alpha = np.maximum(blur(side, .7), top) * 255
    im = Image.fromarray(np.dstack([col, alpha]).clip(0, 255).astype("uint8"))
    return im.crop((pad, pad, pad + w * 4, pad + h * 4))


def intro_art():
    for i, (char, _, _, w, h, slant) in enumerate(TITLE):
        put(f"title{i}", stone(char, w, h, slant))
    for name, text, size, col, slant in (("credit0", "战车杂志", 132, (255, 92, 0), .16), ("credit1", "航空情报", 124, (206, 50, 88), 0)):
        font = ImageFont.truetype(str(ART / "NotoSansSC-Black.otf"), size)
        box = font.getbbox(text)
        im = Image.new("RGBA", (box[2] - box[0] + 60, box[3] - box[1] + 24), (*col, 0))
        d = ImageDraw.Draw(im)
        if name == "credit1":
            d.text((30 - box[0], 12 - box[1]), text, font=font, fill=(*col, 255), stroke_width=5, stroke_fill=(124, 124, 120, 255))
        else:
            d.text((30 - box[0], 12 - box[1]), text, font=font, fill=(*col, 255))
            im = im.transform(im.size, Image.Transform.AFFINE, (1, slant, -slant * im.height / 2, 0, 1, 0), Image.Resampling.BICUBIC)
        put(name, im)


def menu_letters():
    """One image per character of the texts in ad_menu.c and ad_music.c, plus ASCII (names of keys, dates)."""
    source = "".join((ROOT / "recomp" / "game" / f).read_text(encoding="utf-8") for f in ("ad_menu.c", "ad_music.c"))
    chars = {chr(c) for c in range(32, 127)} | {c for c in source if ord(c) > 0x2000}
    font = ImageFont.truetype(str(ART / "NotoSansSC-Medium.otf"), 28)
    for char in sorted(chars):
        w = max(1, round(font.getlength(char)))
        im = Image.new("L", (w, 38))
        ImageDraw.Draw(im).text((0, -2), char, font=font, fill=255)
        out = Image.new("RGBA", im.size, (255, 255, 255, 0))
        out.putalpha(im)
        put(f"g{ord(char):04X}", out)


def lettering():
    """Everything set from a font: the port's menu, the names of translation/zh, the card of the title menu."""
    menu_letters()
    for name, im in (*hantext.tables().items(), *titlecard.tables().items()):
        put(name, im)


def replace_lettering(path):
    import try_style
    images.update({name: im for name, im in try_style.read(path).items()
                   if not re.fullmatch(r"g[0-9A-F]{4}|zh_\w+|titlecard|tc_.", name)})
    lettering()
    write(path)


def write(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    size = pack.write(path, images)
    print(f"{path}: {len(images)} images, {size / 1e6:.1f} MB")


def preview(path):
    sheet = Image.new("RGB", (1660, 1700), (96, 122, 50))
    x = y = row = 0
    for name, im in images.items():
        if (name[0] == "g" and len(name) == 5) or name.startswith(("zh_", "tc_", "ship", "sea_")):
            continue
        if name.startswith(("bg_", "tex_")):
            im = im.resize((im.width // 4, im.height // 4))
        if x + im.width > sheet.width:
            x, y, row = 0, y + row + 6, 0
        sheet.paste(im, (x, y), im)
        x += im.width + 8
        row = max(row, im.height)
    sheet.crop((0, 0, sheet.width, min(sheet.height, y + row))).save(path)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=ROOT / "build" / "hd" / "art.bin")
    ap.add_argument("--preview", type=Path)
    ap.add_argument("--legacy", action="store_true", help="the first style: army colour over the whole unit (for build/legacy)")
    ap.add_argument("--text", action="store_true", help="replace only the lettering of --out")
    ap.add_argument("--plain", action="store_true", help="without the last touch (worn.py), for tools that put more pictures in first")
    ap.add_argument("--sea", action="store_true", help="replace only the ships and the sea of --out")
    args = ap.parse_args()
    if args.sea:
        import try_style
        images.update(try_style.read(args.out))
        sea_art()
        import worn
        images.update({n: worn.packed_sea(images[n]) for n in ("sea_rough", "sea_ice", "sea_harbour")})      # data, not pictures
        write(args.out)
        sys.exit()
    if args.text:
        replace_lettering(args.out)
        sys.exit()
    fighting_units()
    painted_units()
    map_art()
    infantry()
    battle_art()
    if not args.legacy:
        style.apply(images, load)
        sea_art()
    import blasts
    import crew
    import ordnance
    images.update(crew.pictures())
    images.update(blasts.pictures())
    images.update(ordnance.pictures())
    intro_art()
    lettering()
    if not args.legacy and not args.plain:
        import worn
        worn.apply(images)
    write(args.out)
    if args.preview:
        preview(args.preview)
