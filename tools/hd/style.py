"""The painted style of the HD art: one light, one set of tones and one contrast for everything (docs/notes/hd-art.md, "Style").

build_art.py builds the pictures as before and hands them to the four modules named in PARTS; each replaces the
pictures it is responsible for. `build_art.py --legacy` leaves them out: the first style, army colour over the whole unit.

The rules:
- Light comes from the upper left. Hue turns with it: warm where it falls, cold in the shade, green from the meadow below.
- No light is near white, no shade black. Contrast comes from form, not from ink lines.
- Map: units wear their real paint, calmed; the program multiplies it with the army's scheme (s_army_tint in ad_hd.c).
- Battle: the vehicles keep every detail of their pictures, only the broad light and its hue change.
"""
import importlib

import numpy as np
from PIL import Image, ImageFilter

PARTS = ("style_icons", "style_battle", "style_map", "style_fields")
LANCZOS = Image.Resampling.LANCZOS

# Contrast against the pictures as built, measured on the approved samples.
MAP_GROUND, MAP_PLACE, MAP_ICON = .8, .88, .92
FIELD_SKY, FIELD_FAR = (.82, .84), (.8, .84)    # contrast, colour
MEADOW = 128                                    # brightness of the map's grass

# The program's tint of the map icons, 256 = unchanged: blue-grey, red-brown primer, dark green, sand. Same table in ad_hd.c.
SCHEME = ((230, 250, 288), (304, 234, 216), (214, 288, 222), (294, 276, 208))

# Vehicles and guns every nation may own. Their icons are panzer grey, and these tints bring that to the mean colour of
# the army's own vehicles. Same list and table in ad_hd.c.
COMMON = (318, 330, *range(334, 340), 350, 351, 421, 422, *range(570, 575), 590, 605, 606, 607, 626, 683, 684, 685)
COMMON_SCHEME = (SCHEME[0], (306, 222, 160), (226, 283, 168), (292, 262, 156))

RED_AIR = (280, 245, 236)                       # aircraft of the red army, same in ad_hd.c

# Six tones, dark to light, before the scheme comes on top.
PANZER_GREY = ((26, 28, 30), (50, 53, 54), (78, 82, 82), (104, 108, 106), (130, 134, 130), (154, 157, 150))
BROWN_OLIVE = ((30, 30, 27), (56, 57, 47), (84, 83, 68), (108, 107, 89), (130, 129, 111), (150, 149, 134))
OCHRE = ((32, 29, 24), (60, 55, 43), (90, 83, 65), (116, 108, 86), (140, 131, 107), (160, 152, 130))
DRAB = ((30, 28, 24), (58, 54, 44), (88, 82, 67), (114, 107, 88), (138, 130, 109), (158, 150, 130))
OLIVE_DRAB = ((27, 26, 22), (54, 52, 41), (83, 79, 61), (109, 102, 79), (135, 125, 98), (160, 147, 116))
FOREST = ((6, 24, 12), (24, 52, 16), (58, 90, 20), (116, 138, 26), (176, 186, 42))
WALL = ((46, 38, 52), (88, 72, 72), (138, 112, 88), (180, 150, 106), (208, 182, 126), (224, 202, 144))
ROOF = ((44, 16, 30), (92, 32, 34), (144, 54, 36), (184, 84, 44), (208, 120, 58), (222, 154, 80))
SLATE = ((16, 22, 44), (34, 48, 78), (56, 80, 112), (84, 114, 138), (118, 148, 152), (150, 174, 156))
EARTH = ((48, 54, 22), (74, 78, 32), (102, 98, 44), (126, 114, 58))

# Nation of a unit type as in the ROM ($0280EC + 12 n + 6), the first type of every run. Infantry of Canada (648), the
# Rangers (660) and the men of the smaller nations (667-669), who have entries of their own there, are put to the nearest.
_NATIONS = (
    ("ger", "0-10 84-93 118-121 125 132-138 180 184-188 201-202 204-209 218-232 277-284 296-312 352-375 458-471 480-488 500-503 508-515 "
            "520-523 531-532 535-544 554-556 560-562 575-578 594-596 608-611 624-625 628 630-641 680-681 689"),
    ("gbr", "11-23 94-100 122 126-131 139-147 181-183 191-200 210-212 233-248 285-290 313-317 376-383 434-457 472 489-491 504 524-525 "
            "545-548 563-565 579-581 597-599 612-614 642-650 686-688"),
    ("ussr", "24-39 101-102 148-157 189 249-250 291-292 319-326 384-405 473-475 492 505-507 516-519 526 533 549-550 557 566 582-585 "
             "600-601 615-616 623 627 629 651-656"),
    ("usa", "40-55 103-111 158-168 190 203 213-216 251-265 293 327-329 331 406-420 493-497 527-530 534 551-553 567-569 586-588 602-604 "
            "617-618 657-660"),
    ("fra", "61-64 113-114 172-174 266-269 294 340-347 423-428 591-592 622 661-663"),
    ("ita", "65-71 115-116 123-124 175-176 217 270-276 295 348-349 429-433 476-479 498-499 558-559 593 664-666"),
    ("pol", "56 169-170 332-333 589 667-669"),
)


def _table():
    out = {}
    for nation, runs in _NATIONS:
        for run in runs.split():
            a, _, b = run.partition("-")
            out.update(dict.fromkeys(range(int(a), int(b or a) + 1), nation))
    return out


_NATION = _table()


def nation(uid):
    """ger, gbr, ussr, usa, fra, ita, pol, or "other" (smaller nations and what everybody has)."""
    return _NATION.get(uid, "other")


def apply(images, load):
    """images: {name: RGBA picture} as build_art.py made them, changed in place. load(name) opens art/hd/name.png."""
    for part in PARTS:
        importlib.import_module(part).apply(images, load)


# ---- tools ----

def lum(a):
    return a[..., :3] @ np.array((.3, .59, .11))


def box(a, r):
    for axis in (0, 1):
        pad = [(r + 1, r) if k == axis else (0, 0) for k in (0, 1)]
        c = np.cumsum(np.pad(a, pad, mode="edge"), axis=axis, dtype="float64")
        n = 2 * r + 1
        a = (np.take(c, range(n, c.shape[axis]), axis) - np.take(c, range(0, c.shape[axis] - n), axis)) / n
    return a


def blur(a, r):
    """Soft blur of a two-dimensional field with values of any range."""
    a = np.asarray(a, float)
    for _ in range(3):
        a = box(a, max(1, round(r * .6)))
    return a


def cloud(h, w, cell, seed):
    """Smooth noise 0-1."""
    r = np.random.default_rng(seed)
    g = Image.fromarray(r.random((h // cell + 3, w // cell + 3)).astype("float32"))
    return np.asarray(g.resize((g.width * cell, g.height * cell), Image.Resampling.BICUBIC))[:h, :w].astype(float)


def ramp(t, tones):
    x = np.linspace(0, 1, len(tones))
    return np.stack([np.interp(t, x, [c[k] for c in tones]) for k in range(3)], -1)


def step(v, lo, hi):
    v = ((v - lo) / (hi - lo)).clip(0, 1)
    return v * v * (3 - 2 * v)


def picture(col, alpha):
    return Image.fromarray(np.dstack([col, alpha]).clip(0, 255).astype("uint8"))


def sized(im, w, h=None):
    """Resized with premultiplied alpha: no fringe."""
    h = h or max(1, round(im.height * w / im.width))
    a = np.asarray(im.convert("RGBA")).astype("float32")
    a[..., :3] *= a[..., 3:] / 255
    a = np.stack([np.asarray(Image.fromarray(a[..., k]).resize((w, h), LANCZOS)) for k in range(4)], -1)
    a[..., :3] *= 255 / np.maximum(a[..., 3:], 1)
    return Image.fromarray(a.clip(0, 255).astype("uint8"))


def facing(solid):
    """How far each place looks towards the light, -1 to 1, from the outline (alpha 0-1)."""
    gy, gx = np.gradient(blur(solid, max(2, min(solid.shape) * .12)))
    sun = gx * .62 + gy * .78
    return sun / (np.abs(sun).max() + 1e-6)


def calm(col, k, middle):
    """Brightness drawn towards `middle` by k, colour kept."""
    l = lum(col)
    want = middle + (l - middle) * k
    out = col * ((want + 3) / (l + 3))[..., None]
    grey = lum(out)[..., None]
    return (grey + (out - grey) * (1 - (1 - k) * .25)).clip(0, 255)


def calmer(im, k):
    """A picture of the map with less contrast, a little nearer to the meadow."""
    a = np.asarray(im.convert("RGBA")).astype(float)
    solid = a[..., 3] > 140
    own = lum(a)[solid].mean() if solid.any() else MEADOW
    return picture(calm(a[..., :3], k, own * .65 + MEADOW * .35), a[..., 3])


def rimmed(im, r=3, strength=.5):
    """A faint dark edge outside the shape; the picture grows by r on every side. Its alpha stays below 141: the
    program takes neither shadow nor foot from it. None round aerials and other rods: it would clog them."""
    size = (im.width + 2 * r, im.height + 2 * r)
    solid = Image.new("L", size)
    solid.paste(im.getchannel("A"), (r, r))
    solid = solid.filter(ImageFilter.MinFilter(3)).filter(ImageFilter.MaxFilter(3))
    edge = solid.filter(ImageFilter.MaxFilter(3)).filter(ImageFilter.GaussianBlur(r * .55)).point(lambda v: min(134, int(v * strength * 1.25)))
    out = Image.merge("RGBA", (*Image.new("RGB", size, (16, 22, 12)).split(), edge))
    out.alpha_composite(im.convert("RGBA"), (r, r))
    return out
