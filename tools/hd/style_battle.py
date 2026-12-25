"""Battle pictures in the painted style: every detail of the paint stays, only the broad light and its hue change.

Each pixel keeps its brightness against its surroundings, so rivets, seams and tracks come along when the light moves.
All numbers of a type (raise, strength and reach of the light) come from its first picture in the nearest rank: ranks
and frames then agree. Camouflage and late yellow paint stay as painted, whatever the unit wears on the map.
"""
import hashlib
import re

import numpy as np

from style import blur, lum, picture, step

NAME = re.compile(r"u(\d+)_r(\d)_(\d+)$")
WARM, COLD = np.array((15, 6, -15.)), np.array((-7, -1, 11.))

FLYING = {*range(277), 680, 682, 689}
SHIPS = set(range(671, 680))
MEN = set(range(633, 671))                      # riders 656 and 669 among them

# Covenanter and Matilda I never fought in the desert: their light bands are khaki green, not sand.
HOME_GREEN, KHAKI = {437, 448}, np.array((.94, 1.01, 1.02))

# Upper quartile of the broad brightness, which is paint and not running gear: T-34 (393) and Tiger I (369).
DARK, LIGHT, RAISE = 59, 92, .86
TOP = 236                                       # raising makes nothing lighter than this

# Light from the left and from above, strength of its hue.
VEHICLE, AIR, SHIP, MAN = (.62, .78, 1), (.15, .98, .7), (.62, .78, .25), (.62, .78, .55)


def kind(uid):
    return AIR if uid in FLYING else SHIP if uid in SHIPS else MAN if uid in MEN else VEHICLE


def field(im):
    a = np.asarray(im.convert("RGBA")).astype(float)
    return a, lum(a), a[..., 3] / 255


def broad_light(l, solid, size):
    return blur(l * solid, size * .09) / np.maximum(blur(solid, size * .09), .02)


def slope(solid, size, light, room):
    """How far the outline looks towards the light, before it is brought to -1..1; the same in every rank."""
    pad = round(size * .4) if room else 0
    gy, gx = np.gradient(blur(np.pad(solid, pad), size * .12))
    sun = (gx * light[0] + gy * light[1]) * size
    return sun[pad:sun.shape[0] - pad, pad:sun.shape[1] - pad]


class Type:
    """What all pictures of a type share."""

    def __init__(self, uid, first):
        _, l, solid = field(first)
        self.light, self.men = kind(uid), uid in MEN
        self.size, self.height = min(l.shape), l.shape[0]
        self.most = np.abs(slope(solid, self.size, self.light, self.men)).max() + 1e-6
        paint = np.percentile(broad_light(l, solid, self.size)[solid > .78], 75)
        self.power = float(np.interp(paint, (DARK, LIGHT), (RAISE, 1)))

    def shine(self, l, solid, k, high=False):
        """Gain, warm and cold share of a picture in a rank k times the size of the nearest; high: a raised barrel reaches above it."""
        size, h = self.size * k, l.shape[0]
        broad = broad_light(l, solid, size)
        sun = (slope(solid, size, self.light, self.men) / self.most).clip(-1, 1)
        down = 1 - (h - np.arange(h))[:, None] / (self.height * k)      # from the ground up: poses differ in height
        if high:
            down = np.maximum(down, 0)
        goal = (broad * (1 + sun * .07 + (.4 - down) * .06)).clip(0, 255)
        goal = 255 * (goal / 255) ** self.power
        lit = (sun.clip(0, 1) * .6 + (.45 - down).clip(0, 1) * .8).clip(0, 1)
        shade = ((-sun).clip(0, 1) * .7 + (down - .55).clip(0, 1) * .6).clip(0, 1)
        return (goal + 3) / (broad + 3), lit[..., None], shade[..., None]

    def paint(self, a, l, shine):
        gain, lit, shade = shine
        gain = np.minimum(gain, np.maximum(1, TOP / np.maximum(l, 1)))[..., None]
        share = (l / 110).clip(.15, 1) * self.light[2]                  # gaps stay dark and neutral
        if self.men:                                                    # skin, leather and khaki wool are warm enough
            share = share * (1 - .85 * step((a[..., 0] - a[..., 2]) / np.maximum(l, 20), .4, .65))
        hue = (lit * WARM + shade * COLD) * share[..., None]
        return a[..., :3] * gain + hue - lum(hue)[..., None]


def khaki(a, l):
    """Sand turned to khaki green at the same brightness; the dark green bands and the grey of the tracks stay."""
    r, g, b = (a[..., k] / np.maximum(l, 12) for k in range(3))
    sand = (step(r - g, 0, .07) * step(r - b, .25, .4))[..., None]
    col = a[..., :3] * (1 + (KHAKI - 1) * sand)
    return np.dstack([col * ((l + 1) / (lum(col) + 1))[..., None], a[..., 3]])


def mean(col, solid):
    return (col * solid[..., None]).sum((0, 1)) / max(solid.sum(), 1e-6)


def lifted(look, im, rest, done, k):
    """A gun with raised barrel: what stands still is taken from the finished resting picture `done`."""
    a, l, solid = field(im)
    out = np.dstack([look.paint(a, l, look.shine(l, solid, k, True)).round(), a[..., 3]]).clip(0, 255)
    low = a[-rest.height:]
    same = (np.abs(low - np.asarray(rest.convert("RGBA")).astype(float)).max(-1) <= 8) | (low[..., 3] == 0)
    out[-rest.height:][same] = np.asarray(done).astype(float)[same]
    out[..., 3] = a[..., 3]
    return picture(out[..., :3], out[..., 3])


def repaint(uid, pictures):
    """{(rank, frame): picture} of one type -> the same in the new light."""
    first = pictures[min(pictures)]
    look, out = Type(uid, first), {}
    for rank in sorted({r for r, _ in pictures}):
        frames = sorted(f for r, f in pictures if r == rank)
        start = pictures[rank, frames[0]]
        k, shine = start.height / first.height, None
        for f in frames:
            im = pictures[rank, f]
            if f > 3 and not look.men:
                out[rank, f] = lifted(look, im, start, out[rank, frames[0]], k)
                continue
            a, l, solid = field(im)
            if uid in HOME_GREEN:
                a = khaki(a, l)
            if shine is None or look.men or im.size != start.size:
                shine = look.shine(l, solid, k)
            col = look.paint(a, l, shine)
            now, new = mean(a[..., :3], solid), mean(col.clip(0, 255), solid)
            if f == frames[0]:
                was, base = now, new
            else:                               # between two frames the whole picture changes no more than it did
                col = col * (base + now - was) / np.maximum(new, 1)
            out[rank, f] = picture(col.round(), a[..., 3])
    return out


def apply(images, load):
    """images: {name: RGBA picture} as build_art.py made them, changed in place."""
    types = {}
    for name in images:
        found = NAME.match(name)
        if found:
            uid, rank, frame = map(int, found.groups())
            types.setdefault(uid, {})[rank, frame] = name
    done = {}                                   # many types share their pictures
    for uid, names in types.items():
        mark = hashlib.sha256(repr((kind(uid), uid in MEN, uid in HOME_GREEN, sorted(names))).encode())
        for key in sorted(names):
            mark.update(repr(images[names[key]].size).encode() + images[names[key]].tobytes())
        mark = mark.digest()
        if mark not in done:
            done[mark] = repaint(uid, {key: images[name] for key, name in names.items()})
        for key, name in names.items():
            images[name] = done[mark][key]
