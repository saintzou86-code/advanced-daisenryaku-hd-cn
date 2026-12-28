"""Map icons in the painted style: real paint, lit from the upper left, calmed, with a faint dark rim.

Vehicles, guns, aircraft and ships take their colours from their own battle picture, men's head-dress from the tones of
their nation. The program lays the army's scheme (style.SCHEME) over them.
"""
import re

import numpy as np
from PIL import Image, ImageFilter

import helmets
import style
import units
from style import blur, calmer, cloud, lum, nation, picture, ramp, rimmed, sized

K = 4                                           # painting scale of head-dress
PER_METRE = 28                                  # of the battle pictures, as in build_art.py
SUN, SHADE, MEADOW = np.array((44, 27, -24.)), np.array((4, -9, 30.)), np.array((60, 84, 30.))
HUE = 1.4                                       # how far the hue turns with the light

GREY_GREEN = ((26, 30, 26), (52, 58, 48), (80, 88, 72), (106, 114, 94), (130, 138, 116), (152, 158, 138))
HORIZON = ((30, 29, 25), (57, 55, 44), (86, 82, 63), (111, 106, 83), (134, 128, 103), (154, 148, 126))
WOOL = ((26, 24, 20), (48, 44, 35), (72, 66, 52), (94, 87, 70), (114, 106, 88), (134, 126, 108))
HORSE = ((26, 20, 18), (54, 40, 31), (88, 64, 44), (118, 88, 60), (142, 112, 78), (162, 136, 102))
TONES = {"ger": style.PANZER_GREY, "ussr": style.BROWN_OLIVE, "gbr": style.DRAB, "usa": style.OLIVE_DRAB, "fra": HORIZON, "ita": GREY_GREEN,
         "pol": style.OCHRE, "other": WOOL}
OWN = {645: WOOL, 646: WOOL, 648: WOOL, 649: WOOL}                              # berets, knitted cap
MEN, RIDERS = range(633, 671), (656, 669)
GROUND = (*range(277, 619), 628, 630, 631, 632) # vehicles, guns and armoured trains
LOUD = .27                                      # more colour than this against the brightness shouts under an army's scheme
BRIGHT = 112                                    # desert paint and bare metal are brought down to this mean: they glow under it


def within(im, outline):
    """The colours of one picture in the outline of another; edge pixels take the paint next to them."""
    a = np.asarray(im.convert("RGBA")).astype(float)
    solid = a[..., 3] / 255
    near = np.dstack([blur(a[..., i] * solid, 2) for i in range(3)]) / np.maximum(blur(solid, 2), .02)[..., None]
    col = a[..., :3] * solid[..., None] + near * (1 - solid[..., None])
    return picture(col, np.asarray(outline.convert("RGBA")).astype(float)[..., 3])


def lit(im, tracks):
    """The paint as it is, its hue turned with the light; ink lines take the colour behind them."""
    a = np.asarray(im.convert("RGBA")).astype(float)
    solid, l = a[..., 3] / 255, lum(a)
    sun = style.facing(solid)
    down = np.arange(a.shape[0])[:, None] / a.shape[0]
    t = (l / 170).clip(0, 1)
    warm = (sun.clip(0, 1) * .6 + (t - .4).clip(0, .6) * 1.2 + (.35 - down).clip(0, 1) * .5).clip(0, 1)[..., None]
    cold = ((-sun).clip(0, 1) * .6 + (.45 - t).clip(0, .45) * 1.3).clip(0, 1)[..., None] * (t * 4 + .25).clip(0, 1)[..., None]
    grey = l[..., None]
    inner = np.asarray(im.getchannel("A").filter(ImageFilter.MinFilter(3))) / 255
    line = ((solid > .4) & (inner < .5) & (l < 60))[..., None] * .4
    k = (((down - .6) / .4).clip(0, 1) * (1 - t) * .3)[..., None]
    gear = (((down - .52) / .12).clip(0, 1) * .5)[..., None]
    out = []
    for strength in (1, HUE):
        col = (grey + (a[..., :3] - grey) * 1.12) * (1 + sun[..., None] * .14) + (warm * SUN + cold * SHADE) * strength
        if tracks:                              # iron and dust below the fender
            col = col * (1 - gear) + grey * np.array((1.12, .97, .78)) * gear
        col = col * (1 - k) + MEADOW * k
        behind = np.dstack([blur(col[..., i] * inner, 2) for i in range(3)]) / np.maximum(blur(inner, 2), .05)[..., None]
        out.append(col * (1 - line) + behind * .7 * line)
    plain, turned = out                         # the stronger hue keeps the brightness of the plain one
    return picture(turned * ((lum(plain) + 2) / (lum(turned) + 2))[..., None], a[..., 3])


def even(col, l, solid):
    """Brightness without the camouflage: tan, brown and green patches get the same mean, form and light stay."""
    r, g, b = (col[..., i] / np.maximum(l, 12) for i in range(3))
    red, green = ((r - g - .12) / .1).clip(0, 1), ((g - r + .02) / .08).clip(0, 1)
    grey = (1 - (r - b) / .3).clip(0, 1) * (1 - red)
    kinds = [red, green * (1 - grey), grey]
    kinds.append((1 - sum(kinds)).clip(0, 1))
    paint = solid & (l > 30)                    # gaps and shadows are no paint
    if not paint.any():
        return l
    weight = [k[paint].sum() for k in kinds]
    mean = [np.average(l[paint], weights=k[paint] + 1e-6) for k in kinds]
    goal = np.average(mean, weights=np.array(weight) + 1e-6)
    out = sum(k * l * np.clip(goal / m, .55, 1.7) for k, m in zip(kinds, mean)) / (sum(kinds) + 1e-6)
    return np.where(l > 30, l * .1 + out * .9, l)


def refined(im, uid):
    """Loud camouflage muted, German ground vehicles in panzer grey, dark paint raised, rim."""
    a = np.asarray(im).astype(float)
    col, l, solid = a[..., :3], lum(a), a[..., 3] > 200
    grey = l[..., None]
    if uid in style.COMMON or uid in GROUND and nation(uid) == "ger":
        flat = even(col, l, solid)[..., None]
        col, l = flat * np.array((.97, 1.0, 1.02)) + (col - grey) * .22, flat[..., 0]
    elif uid not in MEN:
        colour = ((col.max(-1) - col.min(-1)) / np.maximum(l, 20))[solid].mean() if solid.any() else 0
        if colour > LOUD:
            col = grey + (col - grey) * max(.4, LOUD / colour)
    raised = 255 * (l / 255) ** (.95 if uid in MEN else .84) + 4
    if uid not in MEN and solid.any():
        raised = raised * min(1, BRIGHT / raised[solid].mean())
    return rimmed(picture(col * ((raised + 2) / (lum(col) + 2))[..., None], a[..., 3]))


PAINT = {}                                      # paintings put right for the map alone (build_art.py, turrets.py)


# ---- head-dress ----

def dabs(t, sun, down, tones, seed, meadow):
    """Neighbouring dabs differ a little in hue, not in brightness, as the leaves of the forest do."""
    h, w = t.shape
    dab = (cloud(h, w, 14, seed) - .5) * .7 + (cloud(h, w, 7, seed + 1) - .5) * .3
    warm = (sun.clip(0, 1) * .7 + (t - .5).clip(0, .5) * 1.1 + dab * .5).clip(0, 1)[..., None]
    cold = ((-sun).clip(0, 1) * .6 + (.5 - t).clip(0, .5) * 1.1 - dab * .5).clip(0, 1)[..., None]
    col = ramp(t, tones) + warm * np.array((20, 9, -20)) + cold * np.array((-7, -2, 13))
    k = (((down - .55) / .45).clip(0, 1) * (1 - t) * meadow)[..., None]
    return col * (1 - k) + np.array((58, 92, 26)) * k


def light(a, form, fall):
    """Brightness 0-1, outline, how far each place looks towards the light, height from the top 0-1."""
    solid, l = a[..., 3] / 255, lum(a)
    lo, hi = np.percentile(l[solid > .8], (3, 98))
    t = ((l - lo) / (hi - lo)).clip(0, 1)
    gy, gx = np.gradient(blur(solid, min(a.shape[:2]) * .11))
    sun = gx * .62 + gy * .78
    sun = sun / (np.abs(sun).max() + 1e-6)
    down = np.arange(len(t))[:, None] / len(t)
    broad = blur(t, 5)
    return (broad + (t - broad) * .85 + sun * form + (.45 - down) * fall).clip(0, 1), solid, sun, down


def finish(col, solid, size, seed):
    a = np.asarray(sized(picture(col, solid * 255), *size)).astype(float)
    detail = a[..., :3] - np.dstack([blur(a[..., k], 1) for k in range(3)])
    a[..., :3] += np.minimum(detail * .45, 7)   # dark lines get crisper, light ones do not flare
    a[..., :3] += np.random.default_rng(seed).normal(0, 1, a.shape[:2])[..., None] * np.array((4.5, 3.5, -2))
    return picture(a[..., :3], a[..., 3])


def headdress(im, uid):
    a = np.asarray(sized(im, im.width * K)).astype(float)
    t, solid, sun, down = light(a, .4, .34)
    return finish(dabs(t * .95, sun, down, OWN.get(uid) or TONES[nation(uid)], 5, .55), solid, im.size, 5)


def horse(source, size):
    source = source.crop(source.getbbox())
    a = np.asarray(sized(source, size[0] * K, size[1] * K)).astype(float)
    t, solid, sun, down = light(a, .16, .1)
    own = a[..., :3]
    own = lum(own)[..., None] + (own - lum(own)[..., None]) * .6
    col = dabs(t, sun, down, HORSE, 9, .4) * .72 + own * (.55 + t * .25)[..., None] * .28
    return finish(col, solid, size, 9)


def apply(images, load):
    head = helmets.draw(load("objects").convert("RGBA"))[669]
    for name in [n for n in images if re.fullmatch(r"icon\d+_4", n)]:
        uid, old = int(name[4:-2]), images[name]
        if uid in RIDERS:
            im = horse(head, old.size)
        elif uid in MEN:
            im = headdress(old, uid)
        else:
            paint = PAINT.get(uid) or images[f"u{uid}_r0_0"]
            if uid in units.VEHICLES:           # the same shortened gun as in the icon
                paint, _ = units.for_map(paint, paint.width / PER_METRE)
            im = lit(within(sized(paint, *old.size), old), uid in range(277, 575))
        im = refined(calmer(im, style.MAP_ICON), uid)
        images[name] = im
        far = images[f"icon{uid}_2"].width
        images[f"icon{uid}_2"] = sized(im, round(far * im.width / old.width))
