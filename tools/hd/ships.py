"""The nine ships of the battles, built as solids and lit by one sun (docs/notes/hd-art.md, "Ships").

    python tools/hd/ships.py [--only 674 ...] [--out DIR]      pictures to look at

Each stands for its class as the game's own sprite shows it: seen from the bow quarter, the bow away from the enemy, the
heavy turrets turned on him before they fire. The hulls are shorter than the real ones (about four fifths), so that
turrets and bridges come out as large as the tanks on land. The game shows both sides, and the light always
comes from the upper left: every ship is therefore drawn twice, not turned round.
"""
import argparse
import hashlib
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

sys.path.insert(0, str(Path(__file__).resolve().parent))
import render3d
from render3d import Model, View, noise3

SHIPS = range(671, 680)
W, H = 1280, 728
HORIZON = 330                                   # row of the open sea's horizon (seas.py)
SS = 3                                          # drawn so many times larger

# ---- paint ----

PAINT = {
    "hull": (100, 112, 124), "wall": (152, 160, 165), "pale": (172, 178, 180), "steel": (90, 98, 101), "dark": (66, 72, 78), "gun": (140, 148, 154),
    "top": (104, 112, 117), "barrel": (98, 106, 113), "teak": (150, 126, 90), "black": (34, 35, 38), "mast": (92, 98, 102), "boat": (176, 172, 158),
    "canvas": (150, 142, 116), "raft": (134, 118, 84), "flight": (112, 104, 92), "white": (206, 206, 198), "red": (118, 44, 36), "sub": (84, 93, 100),
    "subdeck": (74, 76, 74), "cargo": (108, 104, 78), "glass": (38, 48, 58), "rust": (124, 78, 50),
}


def paint(mat, windows, p, n, waterline):
    """Colour of places p (n, 3) of one part, before the light."""
    col = np.repeat(np.array(PAINT[mat], float)[None], len(p), 0)
    broad = noise3(p, 6.5, 3) - .5
    fine = noise3(p * (1, 1, .35), .8, 4) - .5                      # runs downwards
    grain = noise3(p, .38, 5) - .5
    side = np.abs(n[:, 2]) < .5
    col *= (1 + broad * .13 + fine * .10 + grain * .08)[:, None]
    if mat in ("hull", "sub", "wall", "pale"):
        along = p[:, 0] if mat in ("hull", "sub") else p[:, 0] + p[:, 1]
        if mat in ("hull", "sub"):
            seam = (np.abs(along / 7.3 % 1 - .5) > .487) | (np.abs(p[:, 2] / 2.5 % 1 - .5) > .478)
            col[seam & side] *= .88
            run = noise3(np.column_stack([along, p[:, 1] * 0, p[:, 2] * .10]), .9, 9)
            rust = ((run - .66) * 5).clip(0, 1) * ((6.5 - p[:, 2]) / 7).clip(0, 1) * side
            col = col * (1 - .34 * rust[:, None]) + np.array(PAINT["rust"]) * .34 * rust[:, None]
        wet = p[:, 2] < waterline[1]
        if mat == "hull":
            edge = waterline[1] + (noise3(p, 3, 12) - .5) * .25
            wet = p[:, 2] < edge
            col[wet] = np.array((44, 46, 50)) * (1 + fine[wet, None] * .3)
            low = p[:, 2] < waterline[0]
            col[low] = np.array(PAINT["red"]) * (1 + fine[low, None] * .4)
            salt = ((1.6 - np.abs(p[:, 2] - edge - 1.1)) / 1.6).clip(0, 1) * (noise3(p * (1, 1, .5), 1.7, 8) > .5)
            col += (salt * 13)[:, None]
    if mat in ("teak", "subdeck", "flight"):
        k = 1.05 if mat == "teak" else 1.7
        plank = np.abs(p[:, 1] / k % 1 - .5) > .43
        col *= (1 + (noise3(np.column_stack([p[:, 0] * .12, np.floor(p[:, 1] / k) * 3.1, p[:, 0] * 0]), 1, 6) - .5) * .34)[:, None]
        col[plank] *= .8
    if windows and side.any():
        z0, z1, pitch, share = windows[:4]
        t = np.where(np.abs(n[:, 0]) > np.abs(n[:, 1]), p[:, 1], p[:, 0])
        if len(windows) > 4:                                        # rows of round lights
            for z in windows[4:]:
                d = np.hypot((t / pitch % 1 - .5) * pitch, p[:, 2] - z)
                col[side & (d < share)] = (30, 36, 44)
                col[side & (d >= share) & (d < share * 1.6) & (p[:, 2] > z)] *= 1.18
        else:
            m = side & (p[:, 2] > z0) & (p[:, 2] < z1) & ((t / pitch % 1) < share)
            col[m] = np.array(PAINT["glass"]) * (1 + ((p[m, 2] - z0) / (z1 - z0))[:, None] * .7)
    return col


# ---- parts of ships ----

def shape(t, bow, stern, full):
    """Half breadth 0-1 along the hull, t from the stern 0 to the bow 1; full: breadth kept at the stern's end."""
    b = np.sin(((1 - t) / bow).clip(0, 1) * np.pi / 2) ** .92
    s = full + (1 - full) * np.sin((t / stern).clip(0, 1) * np.pi / 2)
    return b * s


class Hull:
    """length on deck, breadth, height of the deck at stern, middle and bow; rake: how far the stem leans ahead."""

    def __init__(self, length, breadth, deck, rake=8, over=4, bow=.42, stern=.3, full=.5, fine=.6, flare=1.5, draught=2.5, step=None, waterline=(.35, 1.2)):
        self.l, self.b, self.deck3, self.rake, self.over = length, breadth, deck, rake, over
        self.bow, self.stern, self.full, self.fine, self.flare, self.draught = bow, stern, full, fine, flare, draught
        self.step, self.waterline = step, waterline

    def sheer(self, x, low=False):
        t = np.asarray(x, float) / self.l + .5
        a, m, b = self.deck3
        z = np.where(t > .45, m + (b - m) * ((t - .45) / .55).clip(0, 1) ** 1.9, m + (a - m) * ((.45 - t) / .45).clip(0, 1) ** 2)
        if self.step and not low:                                   # a forecastle ahead of x, so much higher
            z = z + np.where(np.asarray(x) > self.step[0], self.step[1], 0)
        return z

    def half(self, t, h):
        """Half breadth at the height share h (0 water, 1 deck)."""
        d = shape(t, self.bow, self.stern, self.full) * self.b / 2
        w = shape(t, self.bow * 1.25, self.stern * 1.15, self.full * self.fine) * self.b / 2 * .95
        return w + (d - w) * h ** self.flare

    def ends(self, h):
        return -self.l / 2 + self.over * (1 - h), self.l / 2 - self.rake * (1 - h) ** .85

    def add(self, m, mat="hull", deckmat="teak", lights=None):
        n, k = 90, 14
        t = np.linspace(0, 1, n)
        part = m.new_part(mat, lights)
        rows = []
        for h in np.concatenate([[-.35, -.12], np.linspace(0, 1, k)]):
            q = max(h, 0)
            a, b = self.ends(q)
            x = a + (b - a) * t
            top = self.sheer(-self.l / 2 + self.l * t, True)
            z = top * h if h >= 0 else np.full(n, h * self.draught * 2.8)
            rows.append(np.column_stack([x, self.half(t, q), z]))
        g = np.array(rows)
        m.grid(g, part, flip=False)
        g2 = g * (1, -1, 1)
        m.grid(g2, part, flip=True)
        m.grid(np.stack([g[:, 0], g2[:, 0]], 0), part, smooth=False)                    # transom
        e = g[-1]
        inner = np.column_stack([e[:, 0], e[:, 1] - .15, e[:, 2] - .25])
        lines = np.stack([inner * (1, s, 1) for s in np.linspace(-1, 1, 5)])
        m.grid(lines, m.new_part(deckmat), smooth=False)
        if self.step:
            x0, up = self.step
            e = e[e[:, 0] >= x0]
            e = np.vstack([[x0, e[0, 1], e[0, 2]], e])
            u = np.stack([e + (0, 0, up * h) + np.column_stack([np.linspace(0, .9 * h, len(e)), np.full(len(e), .16 * h), np.zeros(len(e))]) for h in (0, .5, 1)])
            u[:, -1, 1] = 0
            m.grid(u, part)
            m.grid(u * (1, -1, 1), part, flip=True)
            deck = u[-1] - (0, .12, .2)
            m.grid(np.stack([deck * (1, s, 1) for s in np.linspace(-1, 1, 5)]), m.new_part(deckmat), smooth=False)
            m.box(x0 - .1, x0 + .1, -e[0, 1], e[0, 1], e[0, 2] - .2, e[0, 2] + up, "wall")
        return self

    def outline(self, n=120):
        """The water line, from the stem along the port side to the stern."""
        t = np.linspace(1, 0, n)
        a, b = self.ends(0)
        return np.column_stack([a + (b - a) * t, self.half(t, 0), np.zeros(n)])


class Ship:
    def __init__(self, uid):
        self.uid, self.m, self.turrets, self.lines = uid, Model(), [], []
        self.light, self.fires, self.smoke, self.tubes = [], [], [], []     # places of flak, of fires, of the funnels' mouths, of torpedoes

    def turret(self, x, y, z, rest, half, length, high, guns, barrel, r, foot=0, gap=None, mat="gun", train=True, open_back=False):
        """Kept apart: it turns. rest: degrees from ahead; foot: height of the ring below it."""
        if foot:
            self.m.cyl(x, y, z - foot, z, half * .84, "wall", n=24)
        self.turrets.append(dict(x=x, y=y, z=z, rest=rest, half=half, length=length, high=high, guns=guns, barrel=barrel, r=r,
                                 gap=gap or half * 1.1 / max(guns, 1), mat=mat, train=train))

    def turned(self, pose, enemy):
        """The turrets of a pose (0 at rest, 1 half way, 2 on the enemy) and the places of their muzzles."""
        m, out = Model(), []
        for t in self.turrets:
            turn = t["rest"]
            if t["train"]:
                goal = enemy
                d = (goal - turn + 180) % 360 - 180
                turn += d * (0, .5, 1)[pose]
            old = m.placed(t["x"], t["y"], t["z"], turn)
            w, l, h = t["half"], t["length"], t["high"]
            front, back = l * .46, -l * .54
            body = [(front, w * .72), (front - l * .16, w), (back + l * .22, w), (back, w * .66), (back, -w * .66), (back + l * .22, -w), (front - l * .16, -w), (front, -w * .72)]
            m.prism(body, 0, h * .22, t["mat"], k=1.0, roof=False)
            m.prism(body, h * .22, h, t["mat"], k=.86, top="top", shift=-l * .055)
            if w > 3.4:
                m.tube((back + l * .2, -w * 1.12, h * .74), (back + l * .2, w * 1.12, h * .74), h * .12, "top", n=8)      # range finder
                for y in (-w * .4, w * .35):
                    m.box(-l * .12, l * .02, y - .5, y + .5, h, h + .4, "top")
            lift = np.radians(3 + (9 if t["train"] else 0) * (0, .4, 1)[pose])
            for i in range(t["guns"]):
                y = (i - (t["guns"] - 1) / 2) * t["gap"]
                a = np.array((front - l * .1, y, h * .56))
                d = np.array((np.cos(lift), 0, np.sin(lift)))
                m.tube(a, a + d * t["barrel"] * .32, t["r"] * 1.45, "gun", t["r"] * 1.3)
                m.tube(a, a + d * t["barrel"], t["r"] * 1.12, "barrel", t["r"] * .82)
                m.tube(a + d * (t["barrel"] - .15), a + d * (t["barrel"] + .12), t["r"] * .95, "barrel", t["r"] * .8)
                m.tube(a + d * (t["barrel"] + .10), a + d * (t["barrel"] + .14), t["r"] * .55, "black")
                if t["train"]:
                    tip = m.at @ np.append(a + d * (t["barrel"] + .3), 1)
                    out.append(tip[:3])
            m.at = old
        return m, out

    def flak(self, x, y, z, turn=0, k=1.0, guns=2, barrel=2.6):
        """Light gun in a round tub."""
        m = self.m
        m.cyl(x, y, z, z + 1.0 * k, 1.5 * k, "wall", n=14, cap=False)
        m.cyl(x, y, z, z + .25 * k, 1.45 * k, "steel", n=14)
        old = m.placed(x, y, z, turn)
        m.box(-.5 * k, .4 * k, -.6 * k, .6 * k, .3 * k, 1.5 * k, "gun", k=.7)
        for i in range(guns):
            s = (i - (guns - 1) / 2) * .5 * k
            m.tube((.2 * k, s, 1.3 * k), ((.2 + barrel * .8) * k, s, (1.3 + barrel * .6) * k), .12 * k, "barrel", n=6)
        m.at = old
        self.light.append((x, y, z + 2 * k))

    def mast(self, x, y, z0, z1, r=.35, yards=((.7, 6),), rake=0.0, mat="mast", legs=False):
        """yards: (share of the height, half length)."""
        m, d = self.m, z1 - z0
        m.tube((x, y, z0), (x - rake, y, z1), r, mat, r * .45, n=8)
        if legs:
            for s in (-1, 1):
                m.tube((x - d * .16, s * d * .11, z0), (x - rake * .7, y, z0 + d * .72), r * .7, mat, r * .5, n=6)
        for at, half in yards:
            X, Z = x - rake * at, z0 + d * at
            m.tube((X, y - half, Z), (X, y + half, Z), r * .42, mat, n=6)
        return x - rake, y, z1

    def funnel(self, x, z0, z1, r, lean=0.0, squeeze=.78, cap=1.8, mat="wall", y=0):
        m = self.m
        m.cyl(x, y, z0, z1, r, mat, r * .94, n=28, lean=lean, squeeze=squeeze, cap=False)
        k = lean / (z1 - z0)
        m.cyl(x - lean, y, z1 - cap, z1 + .3, r * 1.05, "black", r * 1.05, n=28, lean=k * cap, squeeze=squeeze, top="black")
        for z in np.linspace(z0 + (z1 - z0) * .3, z1 - cap * 1.5, 2):
            m.cyl(x - k * (z - z0), y, z, z + .35, r * 1.05, "steel", n=28, squeeze=squeeze)
        m.tube((x + r * 1.02, y, z0), (x + r * 1.02 - lean, y, z1 - .3), .28, "steel", n=6)
        self.smoke.append((x - lean, y, z1))

    def boat(self, x, y, z, l=8.0, w=1.5, mat="boat"):
        m = self.m
        t = np.linspace(0, 1, 9)
        s = np.sin(np.pi * (t * .92 + .04)) ** .6
        g = np.array([np.column_stack([x + (t - .5) * l, y + s * w * c, z + 1.5 + .35 * (2 * t - 1) ** 2 - 1.3 * d]) for c, d in ((-1, 0), (-.8, .6), (0, 1), (.8, .6), (1, 0))])
        m.grid(g, m.new_part(mat))
        m.grid(g[[0, 4]] - (0, 0, .15), m.new_part("canvas"), smooth=False)

    def rail(self, pts, z, high=1.05, mat="pale"):
        """A thin railing along places (x, y)."""
        for a, b in zip(pts, pts[1:]):
            self.lines.append(((a[0], a[1], z + high), (b[0], b[1], z + high), .55))
        for a in pts:
            self.lines.append(((a[0], a[1], z), (a[0], a[1], z + high), .5))

    def side_rail(self, x0, x1, step=3.0, inset=.35, dz=0.0):
        """Railing along both edges of the deck."""
        h = self.hull
        xs = np.arange(x0, x1 + .01, step)
        y = h.half(xs / h.l + .5, 1) - inset
        z = h.sheer(xs) + dz
        for s in (-1, 1):
            for i in range(len(xs)):
                self.lines.append(((xs[i], s * y[i], z[i]), (xs[i], s * y[i], z[i] + 1.05), .4))
                if i:
                    for up in (1.05, .55):
                        self.lines.append(((xs[i - 1], s * y[i - 1], z[i - 1] + up), (xs[i], s * y[i], z[i] + up), .5 if up > 1 else .3))

    def rope(self, a, b, k=.5):
        self.lines.append((a, b, k))

    def clutter(self, x0, x1, y0, y1, z, n, seed, high=1.6):
        """Lockers, ventilators, ladders and reels on a deck, on both sides."""
        rng = np.random.default_rng(seed)
        m = self.m
        for i in range(n):
            x, y, k = rng.uniform(x0, x1), rng.uniform(y0, y1), rng.uniform(.6, 1)
            side = 1 if i % 2 else -1
            what = rng.integers(5)
            if what == 0:
                m.box(x - 1.1 * k, x + 1.1 * k, side * y - .6 * k, side * y + .6 * k, z, z + high * .7 * k, ("wall", "steel", "canvas")[rng.integers(3)])
            elif what == 1:
                m.cyl(x, side * y, z, z + high * k, .34, "wall", n=8)
                m.ball(x + .25, side * y, z + high * k + .2, .52, "pale", .8, n=8)
            elif what == 2:
                m.tube((x, side * y - .8 * k, z + .7), (x, side * y + .8 * k, z + .7), .6 * k, "canvas", n=10)
            elif what == 3:
                m.box(x - 1.7 * k, x + 1.7 * k, side * y - .8 * k, side * y + .8 * k, z + .2, z + .8, "raft")
                m.box(x - 1.2 * k, x + 1.2 * k, side * y - .45 * k, side * y + .45 * k, z + .8, z + .82, "dark")
            else:
                m.box(x - .5 * k, x + .5 * k, side * y - .5 * k, side * y + .5 * k, z, z + high * 1.1 * k, "pale", top="dark")

    def ladders(self, places):
        """(x, y, foot, head) on walls that look to the side."""
        for x, y, a, b in places:
            for s in (-1, 1):
                self.m.box(x - .55, x - .4, s * y, s * (y + .12), a, b, "dark")
                self.m.box(x + .4, x + .55, s * y, s * (y + .12), a, b, "dark")
                for z in np.arange(a + .4, b, .55):
                    self.m.box(x - .5, x + .5, s * y, s * (y + .1), z, z + .12, "dark")

    def doors(self, places, w=.9, high=2.0):
        """(x, y, foot): dark doors in both side walls."""
        for x, y, z in places:
            for s in (-1, 1):
                self.m.box(x - w / 2, x + w / 2, s * y - .04, s * y + .06, z + .2, z + .2 + high, "dark")

    def anchor_gear(self, x):
        h, m = self.hull, self.m
        z = float(h.sheer(x))
        for s in (-1, 1):
            m.cyl(x - 4, s * 1.7, z - .3, z + .8, .7, "steel", n=12)
            m.tube((x - 4, s * 1.7, z + .1), (x + 5, s * 1.2, float(h.sheer(x + 5)) + .05), .16, "black", n=5)
            X = x + 3.2
            y = float(h.half(np.array(X / h.l + .5), .72)) * s
            q = z * .72
            m.tube((X, y * 1.02, q + 1.2), (X - .2, y * 1.05, q - .7), .3, "dark", n=6)
            m.tube((X - 1.1, y * 1.03, q - .5), (X + .9, y * 1.03, q - .5), .32, "dark", n=6)


# ---- the nine ----

LIGHTS = lambda *z, pitch=2.6, r=.24: (0, 0, pitch, r, *z)


def bridge_wing(s, x, z, half, deep=3.0):
    """An open platform across, with a screen."""
    m = s.m
    m.box(x - deep / 2, x + deep / 2, -half, half, z, z + .35, "steel")
    m.box(x + deep / 2 - .3, x + deep / 2, -half, half, z + .35, z + 1.4, "wall")
    for y in (-half, half):
        m.box(x - deep / 2, x + deep / 2, y - .15, y + .15, z + .35, z + 1.3, "wall")


def director(s, x, z, r=2.0, arm=4.5, turn=0):
    """Fire control: a drum with a range finder across."""
    m = s.m
    old = m.placed(x, 0, z, turn)
    m.cyl(0, 0, 0, r * .9, r, "pale", r * .94, n=20, top="top")
    m.tube((r * .25, -arm, r * .55), (r * .25, arm, r * .55), r * .27, "gun", n=8)
    for y in (-arm, arm):
        m.box(r * .1, r * .62, y - .5, y + .5, r * .2, r * .92, "gun")
    m.at = old


def dome(s, x, y, z, r=1.8):
    s.m.cyl(x, y, z, z + r * .9, r * .8, "wall", n=16)
    s.m.ball(x, y, z + r * 1.1, r, "pale", .85)


def battleship():
    """After Bismarck: four twin turrets, one funnel, a tall fighting tower."""
    s = Ship(674)
    m = s.m
    h = s.hull = Hull(196, 35, (8.6, 8.2, 11.4), rake=9, over=5, bow=.46, stern=.33, full=.42).add(m, lights=LIGHTS(5.6, pitch=3.4))
    s.turret(50, 0, 10.6, 0, 6.0, 13.5, 4.5, 2, 15.5, .72, foot=3.0)
    s.turret(32, 0, 16.0, 0, 6.0, 13.5, 4.5, 2, 15.5, .72, foot=8.2)
    s.turret(-44, 0, 15.6, 180, 6.0, 13.5, 4.5, 2, 15.5, .72, foot=8.0)
    s.turret(-62, 0, 10.6, 180, 6.0, 13.5, 4.5, 2, 15.5, .72, foot=3.0)
    m.round(-31, 27, 10.5, 8, 12.2, "wall", top="steel", windows=LIGHTS(10.6))
    m.round(-27, 22, 8.6, 12.2, 15.6, "wall", top="steel", windows=LIGHTS(14.1))
    m.round(5, 21, 7.0, 15.6, 19.4, "wall", top="steel", windows=LIGHTS(17.6))
    m.round(7, 20.5, 5.6, 19.4, 23.0, "pale", top="steel", windows=(21.0, 22.1, 1.5, .72))
    bridge_wing(s, 17, 23.0, 10.5, 4)
    m.round(8, 17.5, 4.2, 23.0, 29.5, "wall", top="steel", windows=LIGHTS(25.4, 27.7, pitch=2))
    m.house(8.5, 16.5, 4.6, 29.5, 32.0, "pale", top="steel", windows=(30.4, 31.3, 1.3, .7))
    bridge_wing(s, 13, 29.2, 6.6, 3)
    director(s, 13, 32.0, 2.6, 5.6)
    director(s, 20, 19.4, 2.0, 4.4) if False else None
    s.mast(8, 0, 31, 49, .42, ((.38, 6.5), (.72, 4.2)))
    s.funnel(-6, 15, 32.5, 5.6, lean=1.6, squeeze=.74)
    for y in (-6.2, 6.2):
        dome(s, 2, y, 15.6, 1.9)
        dome(s, -17, y * .7, 15.6, 1.7)
    m.house(-30, -17, 6.0, 15.6, 19.5, "wall", top="steel", windows=LIGHTS(17.9))
    m.house(-27, -19, 4.2, 19.5, 22.5, "pale", top="steel")
    director(s, -23, 22.5, 2.2, 4.8)
    s.mast(-17, 0, 19, 43, .4, ((.62, 5.0),), legs=True)
    for side in (-1, 1):
        for x in (21, 3, -15):
            s.turret(x, side * 13.0, 9.9, 0 if x > 0 else 180, 2.9, 6.8, 2.8, 2, 6.8, .3, foot=1.6, train=False)
            s.turrets[-1]["rest"] = side * (55 if x > 10 else 90 if x > 0 else 125)
        for x in (11, -5, -24):
            s.flak(x, side * 9.3, 12.3, side * 80, 1.15)
        s.flak(-33, side * 8, 8.4, side * 100, 1.0)
        s.flak(66, side * 3.5, float(h.sheer(66)), side * 60, .9)
        s.flak(15, side * 8.6, 23.2, side * 70, .8)
        s.boat(-10, side * 9.6, 12.4, 8.5, 1.5)
        s.boat(-21, side * 9.4, 12.4, 7.5, 1.3)
        m.tube((-9, side * 5, 15.6), (-20, side * 7.5, 22), .3, "mast", n=6)
    s.anchor_gear(82)
    s.side_rail(-94, 92)
    s.rope((8, 0, 47), (-17, 0, 42)); s.rope((-17, 0, 41), (-92, 0, 10)); s.rope((8, 0, 47), (92, 0, 12.5))
    s.mast(-95, 0, 8.5, 14, .14, ())
    s.clutter(-30, 24, 11.2, 13.5, 8.2, 26, 3)
    s.clutter(-24, 2, 6.8, 8.0, 12.2, 14, 4)
    s.clutter(56, 78, 2.5, 6.5, 10.2, 12, 5, 1.1)
    s.clutter(-84, -70, 2, 7, 8.6, 10, 6, 1.2)
    s.doors([(x, 10.5, 8.2) for x in (15, 6, -2, -11, -19, -27)] + [(x, 8.6, 12.2) for x in (10, -1, -14, -22)] + [(14, 7.0, 15.6), (13, 4.2, 23.4)])
    s.ladders([(2, 8.6, 12.2, 15.6), (9, 7.0, 15.6, 19.4), (10, 4.2, 23, 29.4), (-7, 10.5, 8.2, 12.2)])
    s.fires = [(26, 4, 13), (-10, 6, 15), (-28, -3, 17), (5, 9, 12)]
    s.tubes = [(20, 0, 0), (0, 0, 0)]
    return s


def battlecruiser():
    """After Scharnhorst: three triple turrets, one funnel with a high cap, the mainmast far aft."""
    s = Ship(675)
    m = s.m
    h = s.hull = Hull(198, 30, (8.4, 7.8, 12.2), rake=12, over=5, bow=.5, stern=.33, full=.40).add(m, lights=LIGHTS(5.4, pitch=3.2))
    s.turret(50, 0, 10.4, 0, 5.4, 12.5, 4.1, 3, 13.5, .56, foot=3.0, gap=3.0)
    s.turret(32, 0, 15.4, 0, 5.4, 12.5, 4.1, 3, 13.5, .56, foot=8.0, gap=3.0)
    s.turret(-58, 0, 10.6, 180, 5.4, 12.5, 4.1, 3, 13.5, .56, foot=3.2, gap=3.0)
    m.round(-40, 25, 9.0, 7.6, 11.8, "wall", top="steel", windows=LIGHTS(10.1))
    m.round(-24, 21.5, 7.4, 11.8, 15.2, "wall", top="steel", windows=LIGHTS(13.6))
    m.round(8, 21, 6.0, 15.2, 19.0, "wall", top="steel", windows=LIGHTS(17.2))
    m.round(10, 20, 4.9, 19.0, 22.0, "pale", top="steel", windows=(20.1, 21.2, 1.4, .72))
    bridge_wing(s, 17, 22.0, 9.4, 3.6)
    m.cyl(13.5, 0, 22, 33, 3.3, "wall", 2.7, n=20, top="steel")
    m.house(9.5, 16.5, 3.8, 27.6, 30.2, "pale", top="steel", windows=(28.6, 29.4, 1.2, .7))
    director(s, 13.5, 33.0, 2.3, 5.2)
    s.mast(9.5, 0, 31, 50, .4, ((.4, 6), (.74, 3.8)))
    s.funnel(-6, 14.6, 31.5, 4.9, lean=.8, squeeze=.76, cap=3.4)
    m.box(-22, -12, -5.2, 5.2, 15.2, 19.8, "wall", top="steel")                  # hangar
    m.tube((-17, 0, 20.4), (-27, 0, 21.4), .9, "steel", n=8)                     # catapult
    m.house(-40, -28, 5.2, 11.8, 16.4, "wall", top="steel", windows=LIGHTS(14.4))
    m.house(-38, -31, 3.7, 16.4, 19.2, "pale", top="steel")
    director(s, -35, 19.2, 2.0, 4.6)
    s.mast(-27, 0, 15, 45, .42, ((.6, 5.4), (.82, 3)), legs=True)
    for y in (-5.4, 5.4):
        dome(s, 5, y, 15.2, 1.7)
        dome(s, -26, y * .8, 12, 1.6)
    for side in (-1, 1):
        for x, a in ((20, 55), (-14, 110)):
            s.turret(x, side * 11.2, 9.4, side * a, 2.7, 6.4, 2.7, 2, 6.6, .28, foot=1.6, train=False)
        for x, a in ((6, 80), (-26, 100), (-1, 90)):
            s.flak(x, side * 8.2, 11.9, side * a, 1.1)
        s.flak(-44, side * 6.5, 8, side * 110, 1.0)
        s.flak(66, side * 3.2, float(h.sheer(66)), side * 60, .9)
        s.flak(14, side * 8, 22.2, side * 70, .8)
        s.boat(-8, side * 8.2, 12, 8, 1.4)
        s.boat(-19, side * 8.0, 12, 7, 1.3)
    s.anchor_gear(82)
    s.side_rail(-94, 92)
    s.rope((9.5, 0, 48), (-27, 0, 44)); s.rope((-27, 0, 43), (-94, 0, 10)); s.rope((9.5, 0, 48), (92, 0, 13))
    s.clutter(-38, 22, 9.6, 11.6, 7.9, 26, 13)
    s.clutter(-22, 4, 5.8, 7.0, 11.8, 12, 14)
    s.clutter(56, 78, 2.3, 5.5, 10.2, 12, 15, 1.1)
    s.clutter(-86, -68, 2, 6, 8.4, 10, 16, 1.2)
    s.doors([(x, 9.0, 7.8) for x in (14, 3, -6, -16, -24, -33)] + [(x, 7.4, 11.8) for x in (12, 0, -10, -18)] + [(14, 6.0, 15.2), (-17, 5.2, 15.4)], high=1.9)
    s.ladders([(4, 7.4, 11.8, 15.2), (10, 6.0, 15.2, 19), (-12, 9, 7.8, 11.8), (-35, 5.2, 11.8, 16.4)])
    s.fires = [(26, 3, 12), (-8, 5, 15), (-34, -2, 16), (4, 8, 12)]
    s.tubes = [(5, 0, 0)]
    return s


def heavy_cruiser():
    """After Admiral Graf Spee, as the sprite: a triple turret at each end, the tower mast, one funnel, a crane."""
    s = Ship(673)
    m = s.m
    h = s.hull = Hull(158, 25, (6.6, 6.8, 9.6), rake=7, over=3, bow=.46, stern=.34, full=.44).add(m, lights=LIGHTS(4.6, pitch=3.0, r=.22))
    s.turret(43, 0, 9.6, 0, 5.2, 12, 3.9, 3, 12.5, .52, foot=3.0, gap=2.9)
    s.turret(-47, 0, 9.0, 180, 5.2, 12, 3.9, 3, 12.5, .52, foot=2.8, gap=2.9)
    m.round(-33, 27, 7.6, 6.8, 10.6, "wall", top="steel", windows=LIGHTS(9.0))
    m.round(8, 24, 6.0, 10.6, 14.4, "wall", top="steel", windows=LIGHTS(12.6))
    m.round(9, 22.5, 5.0, 14.4, 17.6, "pale", top="steel", windows=(15.6, 16.8, 1.4, .72))
    bridge_wing(s, 19, 17.6, 8.6, 3.4)
    m.house(9.5, 18, 3.6, 17.6, 27.5, "wall", top="steel", windows=LIGHTS(20.4, 23.0, 25.6, pitch=1.9, r=.2), k=.9)
    bridge_wing(s, 14, 23.2, 5.6, 3)
    m.house(10.5, 17.2, 4.0, 27.5, 29.8, "pale", top="steel", windows=(28.3, 29.1, 1.2, .7))
    director(s, 14, 29.8, 2.2, 5.0)
    s.mast(10.5, 0, 29, 44, .36, ((.4, 5.6), (.75, 3.4)))
    s.funnel(-9, 10.6, 25.5, 4.6, lean=1.2, squeeze=.76)
    m.house(-32, -22, 4.6, 10.6, 14.6, "wall", top="steel", windows=LIGHTS(12.8))
    director(s, -28, 14.6, 1.9, 4.2)
    s.mast(-14, 0, 14, 36, .34, ((.7, 4),))
    m.tube((-20, 0, 11.6), (-20, 0, 15), .8, "steel", n=10)
    m.tube((-25, -1.5, 15.2), (-14, 3.5, 15.8), .7, "steel", n=8)                # catapult
    for side in (-1, 1):
        m.tube((0, side * 5.5, 10.6), (0, side * 5.5, 19), .45, "mast", n=8)      # cranes
        m.tube((0, side * 5.5, 18.6), (-13, side * 6.4, 25), .3, "mast", n=6)
        s.rope((0, side * 5.5, 19), (-13, side * 6.4, 25), .4)
        for x, a in ((25, 60), (4, 85), (-14, 95), (-35, 120)):
            s.turret(x, side * 9.4, 7.9, side * a, 1.9, 4.6, 2.5, 1, 6.0, .24, foot=1.0, train=False)
        for x, a in ((9, 75), (-23, 100)):
            s.flak(x, side * 6.6, 10.7, side * a, 1.0)
        s.boat(-6, side * 7.2, 10.8, 7.5, 1.3)
        s.flak(56, side * 2.6, float(h.sheer(56)), side * 60, .85)
    s.anchor_gear(65)
    s.side_rail(-75, 73)
    s.rope((10.5, 0, 42), (-14, 0, 35)); s.rope((-14, 0, 35), (-75, 0, 8)); s.rope((10.5, 0, 42), (74, 0, 10.5))
    s.clutter(-32, 22, 8.2, 10, 6.9, 22, 23)
    s.clutter(-20, 6, 5.4, 6.6, 10.6, 12, 24)
    s.clutter(50, 64, 2, 4.6, 8.4, 9, 25, 1.0)
    s.clutter(-68, -56, 2, 5, 6.7, 8, 26, 1.1)
    s.doors([(x, 7.6, 6.9) for x in (18, 8, -3, -12, -20, -29)] + [(16, 6, 10.6), (11, 6, 10.6), (14, 3.6, 17.9)], w=.8, high=1.8)
    s.ladders([(13, 6, 10.6, 14.4), (12, 3.5, 17.8, 27), (-8, 7.6, 6.8, 10.6), (-27, 4.6, 10.6, 14.6)])
    s.fires = [(22, 2, 11), (-10, 4, 12), (-27, 0, 13)]
    s.tubes = [(-58, 6, 0), (-60, -6, 0)]
    return s


def light_cruiser():
    """After the Dido class, as the sprite: three twin turrets one above the other ahead, two aft, two raked funnels, tripod masts."""
    s = Ship(672)
    m = s.m
    h = s.hull = Hull(142, 20, (5.6, 5.8, 9.2), rake=8, over=3, bow=.5, stern=.36, full=.46, step=None).add(m, lights=LIGHTS(3.9, pitch=2.8, r=.2), deckmat="teak")
    s.turret(47, 0, 8.9, 0, 3.7, 8.4, 3.4, 2, 8.6, .36, foot=2.4, gap=2.6)
    s.turret(37, 0, 12.4, 0, 3.7, 8.4, 3.4, 2, 8.6, .36, foot=6.0, gap=2.6)
    s.turret(27, 0, 15.8, 0, 3.7, 8.4, 3.4, 2, 8.6, .36, foot=9.6, gap=2.6)
    s.turret(-40, 0, 11.6, 180, 3.7, 8.4, 3.4, 2, 8.6, .36, foot=5.6, gap=2.6)
    s.turret(-50, 0, 7.8, 180, 3.7, 8.4, 3.4, 2, 8.6, .36, foot=2.4, gap=2.6)
    m.round(-36, 33, 6.6, 5.8, 9.0, "wall", top="steel", windows=LIGHTS(7.6))
    m.round(9, 23, 5.4, 9, 13, "wall", top="steel", windows=LIGHTS(11.2))
    m.round(10, 22, 4.8, 13, 17, "wall", top="steel", windows=LIGHTS(15.2))
    m.round(11, 21.5, 4.4, 17, 20, "pale", top="steel", windows=(18.2, 19.2, 1.3, .72))
    bridge_wing(s, 18, 17.0, 7.6, 3.4)
    m.house(12, 18, 2.6, 20, 22.4, "wall", top="steel")
    director(s, 15, 22.4, 1.7, 3.4)
    s.mast(9, 0, 13, 41, .36, ((.62, 5.2), (.82, 3.2)), rake=1.6, legs=True)
    s.funnel(1, 9, 23.5, 3.5, lean=2.4, squeeze=.74)
    s.funnel(-15, 9, 22.5, 3.1, lean=2.4, squeeze=.74)
    s.mast(-22, 0, 9, 36, .34, ((.66, 4.4),), rake=1.4, legs=True)
    m.house(-35, -25, 4.0, 9, 12.6, "wall", top="steel", windows=LIGHTS(11))
    director(s, -30, 12.6, 1.6, 3.2)
    for side in (-1, 1):
        for x in (6, -7):
            s.flak(x, side * 5.4, 9.1, side * 80, 1.1, guns=4)
        s.flak(-21, side * 4.9, 9.1, side * 95, 1.0)
        m.box(-14, -6, side * 7.6 - .9, side * 7.6 + .9, 6.6, 7.6, "steel")       # torpedo tubes
        for q in (-.55, 0, .55):
            m.tube((-15, side * 7.6 + q, 7.7), (-5, side * 7.6 + q, 7.7), .28, "dark", n=6)
        s.boat(0, side * 7.2, 9, 7, 1.2)
        s.flak(12, side * 6.4, 13.1, side * 70, .85)
    s.anchor_gear(58)
    s.side_rail(-68, 66)
    s.rope((7.5, 0, 38), (-23, 0, 34)); s.rope((-23, 0, 34), (-68, 0, 7)); s.rope((7.5, 0, 38), (67, 0, 10))
    s.clutter(-32, 24, 7.0, 8.2, 5.9, 16, 33, 1.3)
    s.clutter(-20, 6, 4.4, 5.8, 9, 10, 34, 1.3)
    s.clutter(52, 60, 1.6, 3.4, 8, 6, 35, .9)
    s.clutter(-62, -56, 1.6, 4, 5.7, 6, 36, .9)
    s.doors([(x, 6.6, 5.9) for x in (22, 13, 3, -5, -18, -27)] + [(18, 5.4, 9.1), (13, 4.8, 13.1)], w=.75, high=1.7)
    s.ladders([(14, 5.4, 9, 13), (16, 4.8, 13, 17), (-1, 6.6, 5.8, 9)])
    s.fires = [(18, 2, 11), (-7, 3, 10), (-30, 0, 11)]
    s.tubes = [(-10, 8, 0), (-10, -8, 0)]
    return s


def destroyer():
    """Two guns ahead, two aft, two funnels, two sets of torpedo tubes, depth charges at the stern."""
    s = Ship(671)
    m = s.m
    h = s.hull = Hull(108, 12.6, (3.6, 3.7, 5.0), rake=7, over=2, bow=.5, stern=.36, full=.5, step=(18, 2.3)).add(m, deckmat="steel", lights=LIGHTS(4.6, pitch=2.4, r=.17))
    s.turret(37, 0, 7.6, 0, 2.6, 6.2, 2.9, 1, 7.2, .30, foot=1.4)
    s.turret(28.5, 0, 10.2, 0, 2.6, 6.2, 2.9, 1, 7.2, .30, foot=4.2)
    s.turret(-33, 0, 7.4, 180, 2.6, 6.2, 2.9, 1, 7.2, .30, foot=3.8)
    s.turret(-42, 0, 4.9, 180, 2.6, 6.2, 2.9, 1, 7.2, .30, foot=1.4)
    m.round(10, 32, 3.8, 6, 8.8, "wall", top="steel", windows=LIGHTS(7.6, pitch=2.1, r=.18))
    m.round(12.5, 23.5, 3.7, 8.8, 11.6, "wall", top="steel", windows=LIGHTS(10.4, pitch=2, r=.18))
    m.round(14, 23.2, 3.5, 11.6, 14.0, "pale", top="steel", windows=(12.5, 13.4, 1.1, .74))
    bridge_wing(s, 20.5, 14.0, 5.0, 2.6)
    m.house(15, 19, 1.7, 14, 15.8, "wall", top="steel")
    director(s, 17, 15.8, 1.3, 2.7)
    s.mast(12, 0, 8.8, 31, .26, ((.62, 3.8), (.82, 2.2)), rake=1.2, legs=True)
    m.house(-24, 10, 2.8, 3.7, 6.0, "wall", top="steel", windows=LIGHTS(5.0, pitch=2.2, r=.16))
    s.funnel(5, 6, 15.4, 2.5, lean=1.7, squeeze=.76, cap=1.2)
    s.funnel(-9, 6, 14.8, 2.5, lean=1.7, squeeze=.76, cap=1.2)
    for x, a in ((-2, 14), (-18.5, -10)):
        m.cyl(x, 0, 6, 6.8, 1.6, "steel", n=14)
        old = m.placed(x, 0, 6.8, a)
        for q in (-.95, -.32, .32, .95):
            m.tube((-3.8, q, .5), (3.8, q, .5), .32, "gun", n=8)
        m.box(-1, .8, -1.2, 1.2, .7, 1.5, "wall")
        m.at = old
    s.mast(-14, 0, 6, 23, .22, ((.72, 2.6),), rake=.8)
    m.house(-37, -26, 2.7, 3.7, 6.2, "wall", top="steel", windows=LIGHTS(5.2, pitch=2, r=.16))
    for side in (-1, 1):
        s.flak(9, side * 3.3, 6.1, side * 80, .75)
        s.flak(-13.5, side * 3.3, 4.0, side * 90, .75)
        s.flak(-24.5, side * 1.8, 6.1, side * 100, .75)
        s.boat(9.5, side * 4.7, 4.1, 5.5, .95)
        for i in range(4):
            m.tube((-47 - i * 1.1, side * 2.4 - .7, 4.0), (-47 - i * 1.1, side * 2.4 + .7, 4.0), .42, "dark", n=8)       # depth charges
    s.anchor_gear(43)
    s.side_rail(-52, 17, 2.6)
    s.side_rail(19, 50, 2.6)
    s.rope((10.8, 0, 29), (-14.8, 0, 22)); s.rope((-14.8, 0, 22), (-52, 0, 5)); s.rope((10.8, 0, 29), (51, 0, 8))
    s.clutter(-24, 8, 3.6, 4.6, 3.8, 14, 43, 1.0)
    s.clutter(-22, 8, .6, 2.2, 6, 10, 44, .9)
    s.clutter(-46, -36, 2.9, 4, 3.7, 4, 45, .8)
    s.doors([(x, 2.8, 3.7) for x in (7, -4, -12, -21)] + [(27, 3.8, 6.1), (18, 3.7, 8.9)], w=.7, high=1.6)
    s.ladders([(20, 3.8, 6, 8.8), (16, 3.7, 8.8, 11.6), (1, 2.8, 3.7, 6)])
    s.fires = [(12, 1, 9), (-6, 1, 7), (-28, 0, 7)]
    s.tubes = [(-2, 3, 0), (-18.5, 3, 0)]
    return s


def carrier():
    """A fleet carrier: flight deck over an open hangar side, the island to starboard with its funnel."""
    s = Ship(676)
    m = s.m
    h = s.hull = Hull(190, 25, (9.0, 9.0, 13.2), rake=9, over=4, bow=.44, stern=.32, full=.5).add(m, lights=LIGHTS(3.6, 6.4, pitch=3.2), deckmat="steel")
    top, half = 17.6, 14.5
    xs = np.linspace(66, 20, 12)                                    # the hangar's sides follow the hull ahead
    ys = np.minimum(11.4, h.half(xs / h.l + .5, 1) - .15)
    m.prism([*zip(xs, ys), (-88, 11.4), (-88, -11.4), *zip(xs[::-1], -ys[::-1])], 9, top - .6, "hull", top="steel", windows=LIGHTS(10.2, pitch=3.0))
    m.round(60, 80, 5.5, 10, top - .7, "hull", top="steel")
    for side in (-1, 1):                                            # shutters of the hangar and the posts of the deck
        for i, x in enumerate(np.arange(-80, 48, 10.5)):
            if i % 3 != 1:
                m.box(x, x + 7, side * 11.42 - .06, side * 11.42 + .06, 11.6, 15.6, "dark")
        for x in np.arange(-84, 58, 7):
            m.tube((x, side * 11.4, 13), (x, side * (half - .6), top - .5), .22, "steel", n=5)
    deck = [(92, 9.5), (88, 11.5), (70, half), (-86, half), (-94, 11), (-94, -11), (-86, -half), (70, -half), (88, -11.5), (92, -9.5)]
    m.prism(deck, top - .9, top, "steel", top="flight")
    for x, y in ((52, 0), (0, 0), (-52, 0)):                          # lifts
        for a, b in (((x - 6, -5.5), (x + 6, -5.5)), ((x + 6, -5.5), (x + 6, 5.5)), ((x + 6, 5.5), (x - 6, 5.5)), ((x - 6, 5.5), (x - 6, -5.5))):
            m.tube((*a, top + .02), (*b, top + .02), .13, "black", n=4)
    for y, w in ((0, .32), (-9.2, .2), (9.2, .2)):                    # painted lines, broken in the middle
        for x in np.arange(-90, 86, 9 if y == 0 else 176):
            m.box(x, x + (5.2 if y == 0 else 170), y - w, y + w, top, top + .04, "white")
    for x in np.arange(-86, -50, 5):
        m.tube((x, -10, top + .12), (x, 10, top + .12), .07, "black", n=4)        # arrester wires
    y = -11.6                                                       # island
    old = m.placed(2, y, 0)
    m.round(-14, 13, 3.0, top, top + 5, "wall", top="steel", windows=LIGHTS(top + 3.1))
    m.round(-1, 12, 2.8, top + 5, top + 9, "wall", top="steel", windows=LIGHTS(top + 7.2))
    m.round(1, 11.5, 2.9, top + 9, top + 12, "pale", top="steel", windows=(top + 10.2, top + 11.2, 1.2, .72))
    m.box(2, 10, -3.6, 3.6, top + 12, top + 12.4, "steel")
    m.cyl(6, 0, top + 12.4, top + 15, 1.5, "pale", n=16, top="top")
    m.tube((6.5, -3.4, top + 14), (6.5, 3.4, top + 14), .45, "gun", n=8)
    m.at = old
    s.funnel(-6, top + 4, top + 15.5, 4.2, lean=1.4, squeeze=.6, y=y)
    s.mast(4, y, top + 12, top + 33, .32, ((.4, 4.2), (.72, 2.6)))
    for side in (-1, 1):
        for x in (60, 40, -40, -64):
            m.box(x - 4, x + 4, min(side * 11.6, side * 16.6), max(side * 11.6, side * 16.6), 13.4, 13.9, "steel")
            s.turret(x, side * 14.6, 14.0, side * (60 if x > 0 else 110), 1.7, 4.4, 2.0, 2, 4.8, .22, foot=0, train=False)
        for x in (22, 8, -14, -26):
            s.flak(x, side * 15.4, 15.0, side * 85, 1.1, guns=4)
        s.boat(-52, side * 12.6, 10, 8, 1.4)
    for i, (x, yy, a) in enumerate(((-76, 4, 14), (-76, -5, 8), (-66, 5, 10), (-65, -4, 12), (-30, 6.5, 6))):
        parked(s, x, yy, top, 180 + 180 + a)
    s.clutter(-60, 50, 12.4, 13.6, 13.5, 16, 73, 1.1)
    s.doors([(x, 11.42, 9.1) for x in (-70, -48, -20, 6, 30)], w=1.1, high=1.9)
    s.anchor_gear(80)
    s.rope((3, y, top + 31), (-90, -8, top + 1), .4)
    s.fires = [(10, 3, 18), (-30, 0, 18), (45, -4, 18), (-8, -10, 24)]
    s.tubes = []
    return s


def parked(s, x, y, z, turn):
    """An aircraft with folded wings on deck."""
    m = s.m
    old = m.placed(x, y, z, turn)
    m.tube((4.2, 0, 2.0), (-1, 0, 1.8), .75, "sub", .7, n=10)
    m.tube((-1, 0, 1.8), (-5, 0, 1.1), .7, "sub", .2, n=10)
    m.box(.2, 2.6, -4.2, 4.2, 1.3, 1.6, "sub")
    m.box(-5, -3.8, -1.9, 1.9, 1.2, 1.35, "sub")
    m.box(-5, -4, -.1, .1, 1.2, 2.8, "sub")
    m.box(-.6, 1.4, -.45, .45, 2.4, 3.0, "glass", k=.8)
    m.ball(4.2, 0, 2, .72, "black")
    for q in (-1.4, 1.4):
        m.tube((1.8, q, 1.4), (2.0, q, .3), .22, "dark", n=6)
    m.at = old


def landing_ship():
    """A tank landing ship: blunt bow with doors, open tank deck with vehicles, bridge aft; rockets on the forecastle."""
    s = Ship(677)
    m = s.m
    h = s.hull = Hull(96, 17, (7.2, 7.0, 8.8), rake=3.5, over=1, bow=.24, stern=.16, full=.76, fine=.9, flare=1.0).add(m, deckmat="teak", lights=LIGHTS(4.9, pitch=3.0, r=.2))
    for side in (-1, 1):                                            # bow doors
        m.tube((42.6, side * 3.4, .4), (45.6, side * 3.1, 8.2), .16, "dark", n=5)
    m.tube((44.7, 0, .2), (48.0, 0, 8.6), .2, "dark", n=5)
    m.box(-6, 30, -4.4, 4.4, 7.0, 7.5, "steel")                     # hatch
    for i, x in enumerate((24, 14, 4)):
        for y in (-2.4, 2.4):
            lorry(s, x + (i % 2), y, 7.5, 0)
    m.round(-40, -17, 6.8, 7.0, 10.4, "wall", top="steel", windows=LIGHTS(8.9))
    m.round(-36, -19, 5.4, 10.4, 13.6, "wall", top="steel", windows=LIGHTS(12.2))
    m.round(-30, -19.5, 4.6, 13.6, 16.4, "pale", top="steel", windows=(14.7, 15.8, 1.2, .74))
    bridge_wing(s, -22, 16.4, 6.6, 3)
    s.funnel(-32, 13.4, 19.6, 2.1, lean=.8, squeeze=.8, cap=1.2)
    s.mast(-26, 0, 16.4, 35, .28, ((.5, 4.2), (.78, 2.4)))
    for side in (-1, 1):
        s.flak(38, side * 4.6, float(h.sheer(38)) + .2, side * 40, 1.25)
        s.flak(-16, side * 6.6, 7.2, side * 80, 1.15)
        s.flak(-38, side * 4.6, 10.5, side * 110, 1.05)
        s.boat(-27, side * 7.4, 10.4, 6.5, 1.2)
        for x in (31, 27):                                          # rocket racks
            old = m.placed(x, side * 6.0, 7.4, 90 * side + 14)
            for a in range(4):
                for b in range(2):
                    m.tube((-1.2, (a - 1.5) * .62, .9 + b * .6), (2.0, (a - 1.5) * .62, 2.2 + b * .6), .24, "dark", n=6)
            m.box(-.8, .6, -1.4, 1.4, 0, 1.0, "steel")
            m.at = old
            s.tubes.append((x, side * 6.0, 9.6))
        for x in (20, 9, -3, -11):
            m.cyl(x, side * 6.4, 7, 9.2, .55, "wall", n=10)
            m.cyl(x, side * 6.4, 9.2, 9.8, .85, "steel", n=10)
    s.turret(0, 0, 0, 0, .1, .1, .1, 0, .1, .1, train=False) if False else None
    s.turret(35, 0, float(h.sheer(35)) + .7, 0, 1.9, 4.6, 2.3, 1, 5.4, .26, foot=.9)
    s.turret(-42.5, 0, 8.2, 180, 1.9, 4.6, 2.3, 1, 5.4, .26, foot=1.0)
    s.anchor_gear(38)
    s.side_rail(-46, 44, 2.6)
    s.rope((-26, 0, 34), (46, 0, 10)); s.rope((-26, 0, 34), (-47, 0, 9))
    s.clutter(-14, 32, 5.2, 6.4, 7.0, 14, 53, 1.1)
    s.doors([(x, 6.8, 7.1) for x in (-21, -29, -36)] + [(-24, 5.4, 10.5)], w=.8, high=1.8)
    s.ladders([(-26, 6.8, 7, 10.4), (-30, 5.4, 10.4, 13.6)])
    s.fires = [(10, 2, 8), (-24, 2, 11), (28, -2, 8)]
    return s


def lorry(s, x, y, z, turn):
    m = s.m
    old = m.placed(x, y, z, turn)
    m.box(-2.8, .9, -1.1, 1.1, .9, 2.6, "cargo", k=.92)
    m.box(1.0, 2.2, -1.0, 1.0, .7, 2.3, "cargo", k=.9)
    m.box(2.2, 3.2, -.8, .8, .7, 1.6, "cargo", k=.9)
    for q in (-2, 1.9):
        for w in (-1, 1):
            m.tube((q, w * .8, .5), (q, w * 1.15, .5), .5, "black", n=10)
    m.at = old


def supply_ship():
    """An armed transport after the sprite: long house amidships with rows of lights, one funnel, derricks over the holds."""
    s = Ship(678)
    m = s.m
    h = s.hull = Hull(138, 19.5, (9.0, 8.0, 11.6), rake=7, over=5, bow=.36, stern=.28, full=.45, fine=.78, waterline=(.7, 1.7)).add(m, lights=LIGHTS(5.9, pitch=2.8, r=.24), deckmat="teak")
    m.house(-28, 21, 9.2, 8, 11.4, "pale", top="teak", windows=LIGHTS(9.9, pitch=2.2, r=.26), nose=.2)
    m.house(-24, 20, 8.4, 11.4, 14.6, "pale", top="teak", windows=(12.5, 13.8, 2.0, .6), nose=.2)
    m.round(4, 19.5, 7.6, 14.6, 17.6, "pale", top="teak", windows=(15.7, 16.9, 1.7, .7))
    m.round(9, 19, 6.4, 17.6, 20.4, "pale", top="steel", windows=(18.6, 19.7, 1.3, .74))
    bridge_wing(s, 16, 17.6, 9.4, 3.4)
    s.funnel(-6, 14.4, 27.5, 3.8, lean=1.2, squeeze=.8, cap=3.0)
    for x, lift in ((-13, 14.6), (-20, 14.6), (0, 14.6)):
        for side in (-1, 1):
            m.cyl(x + 3, side * 3.8, lift, lift + 2.6, .7, "wall", n=10)
            m.ball(x + 3.4, side * 3.8, lift + 2.9, .95, "wall", .8)
    for side in (-1, 1):
        for x in (-19, -9.5, 0):
            s.boat(x, side * 8.4, 14.6, 7.6, 1.35)
            for q in (-2.6, 2.6):
                m.tube((x + q, side * 7.0, 14.6), (x + q, side * 8.6, 18.2), .16, "mast", n=5)
        s.flak(56, side * 3.4, float(h.sheer(56)), side * 50, 1.0)
        s.flak(-57, side * 3.6, float(h.sheer(-57)), side * 120, 1.0)
        s.flak(12, side * 7.6, 17.8, side * 75, .85)
    for x in (30, 44, -36, -50):                                      # hatches with cargo
        z = float(h.sheer(x))
        m.box(x - 4.5, x + 4.5, -4, 4, z - .2, z + 1.2, "steel", top="canvas")
        if x in (30, -36):
            m.box(x - 3, x + 2, -2.6, 2.2, z + 1.2, z + 3.2, "cargo", k=.94)
    for x in (37, -43):                                               # pairs of posts and derricks
        z = float(h.sheer(x))
        for y in (-3.6, 3.6):
            m.cyl(x, y, z, z + 16, .62, "wall", .45, n=10)
            for d in (-1, 1):
                m.tube((x + d * .8, y, z + 2.4), (x + d * 8.6, y * .5, z + 12.6), .24, "mast", .16, n=6)
                s.rope((x, y, z + 15.6), (x + d * 8.6, y * .5, z + 12.6), .4)
        m.tube((x, -3.8, z + 15.2), (x, 3.8, z + 15.2), .4, "wall", n=8)
        s.mast(x, 0, z + 15.4, z + 25, .2, ())
    s.mast(14, 0, 20.4, 34, .28, ((.55, 4),))
    s.turret(62, 0, float(h.sheer(62)) + .4, 0, 1.7, 4.2, 2.2, 1, 5.4, .25, foot=.8, train=False)
    s.turret(-63, 0, float(h.sheer(-63)) + .4, 180, 1.7, 4.2, 2.2, 1, 5.4, .25, foot=.8, train=False)
    s.anchor_gear(56)
    s.side_rail(-66, 64)
    s.rope((37, 0, 35), (14, 0, 33)); s.rope((14, 0, 33), (-43, 0, 34)); s.rope((37, 0, 35), (66, 0, 13)); s.rope((-43, 0, 34), (-67, 0, 10))
    s.clutter(24, 54, 4.6, 7.0, 8.3, 14, 63, 1.2)
    s.clutter(-60, -30, 4.6, 7.0, 8.3, 14, 64, 1.2)
    s.doors([(x, 9.2, 8.1) for x in (16, 4, -8, -20)] + [(x, 8.4, 11.5) for x in (12, -4, -18)], w=.85, high=1.8)
    s.fires = [(30, 0, 11), (-6, 3, 15), (-36, 0, 10)]
    return s


def submarine():
    """An ocean boat of about 750 t, surfaced: saddle tanks, casing, tower with a railed platform, gun ahead of it."""
    s = Ship(679)
    m = s.m
    n, k = 80, 18
    t = np.linspace(-1, 1, n)
    x = t * 34
    r = 3.1 * (1 - np.abs(t) ** 3.2) ** .62 + .05
    a = np.linspace(0, 2 * np.pi, k)
    g = np.array([np.column_stack([x - 3.4 * t.clip(0, 1) ** 4, r * np.cos(q) * 1.12, -1.35 + r * np.sin(q) * .95]) for q in a])
    m.grid(g, m.new_part("sub"))
    for side in (-1, 1):
        b = 1.5 * (1 - np.abs(t) ** 2.4) ** .8 + .02
        g = np.array([np.column_stack([x * .62, side * (3.0 * (1 - .12 * t * t)) + b * np.cos(q) * .9, -.55 + b * np.sin(q)]) for q in a])
        m.grid(g, m.new_part("sub"))
    w = 1.75 * (1 - np.abs(t) ** 3.4) ** .75 + .03                       # casing
    z = 2.35 + .7 * np.clip(t, 0, 1) ** 2.2 - 1.5 * np.clip(-t, 0, 1) ** 5
    rake = 3.4 * t.clip(0, 1) ** 6 - 2.4 * (-t).clip(0, 1) ** 8       # stem and stern lean out over the water
    side = np.array([np.column_stack([x - rake * (np.max(d) > 0), w * q, z - d]) for q, d in ((1.25, 2.6 - .5 * t ** 8), (1, 0), (-1, 0), (-1.25, 2.6 - .5 * t ** 8))])
    m.grid(side[:2], m.new_part("sub", (0, 0, 1.25, .13, 1.6)), smooth=False)
    m.grid(side[2:], m.new_part("sub", (0, 0, 1.25, .13, 1.6)), smooth=False)
    m.grid(side[1:3], m.new_part("subdeck"), smooth=False)
    m.tube((28.0, 0, 3.0), (32.4, 0, 4.0), .10, "steel", n=5)         # net cutter
    m.tube((32.4, 0, 4.0), (33.2, 0, 3.0), .10, "steel", n=5)
    m.prism([(5.2, 0), (4.4, 1.1), (2.4, 1.6), (-1.6, 1.6), (-2.6, .9), (-2.6, -.9), (-1.6, -1.6), (2.4, -1.6), (4.4, -1.1)], 2.3, 6.4, "sub", top="subdeck", k=.94)
    m.prism([(5.5, 0), (4.6, 1.3), (2.4, 1.8), (-1.6, 1.8), (-1.6, -1.8), (2.4, -1.8), (4.6, -1.3)], 6.0, 7.1, "pale", top="subdeck", roof=False)
    m.box(-7.6, -1.6, -1.8, 1.8, 4.3, 4.6, "steel", top="subdeck")     # the platform behind the tower
    m.cyl(-5.0, 0, 2.3, 4.4, .5, "sub", n=10)
    for q in np.linspace(-7.5, -1.6, 5):
        for y in (-1.75, 1.75):
            m.tube((q, y, 4.6), (q, y, 5.8), .06, "pale", n=4)
    for y in (-1.75, 1.75):
        for up in (5.2, 5.8):
            m.tube((-7.5, y, up), (-1.6, y, up), .055, "pale", n=4)
    s.flak(-5.0, 0, 4.4, 160, .72)
    m.tube((1.6, 0, 6.2), (1.6, 0, 11.2), .17, "steel", .1, n=8)
    m.tube((.4, 0, 6.2), (.4, 0, 9.8), .20, "steel", .12, n=8)
    m.tube((2.8, .7, 6.4), (2.8, .7, 8.4), .08, "steel", n=5)
    s.turret(11.0, 0, 3.6, 0, .75, 2.0, 1.3, 1, 5.0, .16, foot=1.3)
    s.rope((5.0, 0, 7.4), (33, 0, 3.6), .4); s.rope((-2.6, .5, 6.6), (-33, 0, 2.6), .4)
    s.lines += [((q, y, 2.6), (q, y, 3.5), .3) for q in np.arange(-14, 26, 2.6) for y in (-1.6, 1.6)]
    s.fires = [(4, 0, 4), (-8, 0, 3)]
    s.tubes = [(34, 0, 0)]
    s.hull = type("Sub", (), dict(l=68, waterline=(-9, .25), outline=lambda self, n=90: np.column_stack([np.linspace(30.4, -32.5, n), 4.3 * (1 - np.abs(np.linspace(1, -1, n)) ** 2.6) ** .75 + .05, np.zeros(n)])))()
    return s


MAKE = {671: destroyer, 672: light_cruiser, 673: heavy_cruiser, 674: battleship, 675: battlecruiser, 676: carrier, 677: landing_ship, 678: supply_ship, 679: submarine}

# ---- the picture ----

# Where the stem meets the water on the left side of the field, pixels per metre there, how far the ship is turned to the
# viewer (0 = side on), focal length in pixels, column of the vanishing point.
PLACE = {                                       # turned by 50-56 degrees and nearer until 0.9: too steep for the sea behind them
    671: (66, 584, 6.11, 42, 1875, 330),
    672: (60, 598, 5.27, 42, 1875, 330),
    673: (56, 609, 4.98, 42, 1875, 330),
    674: (52, 622, 4.47, 42, 1800, 330),
    675: (50, 620, 4.47, 42, 1800, 330),
    676: (92, 620, 4.38, 42, 1800, 330),
    677: (84, 598, 5.76, 42, 1875, 330),
    678: (56, 609, 5.1, 42, 1875, 330),
    679: (90, 600, 9.4, 40, 1500, 330),
}
TORPEDO_VIEW = (30, 590, 8.3, 8, 1900, 330)      # the submarine side on, as the game shows it when torpedoes are fired
TALL = np.array((1, 1, 1.14))                   # everything a little higher than to scale, as the sprites have it
SUNLIGHT, SKYLIGHT, SEALIGHT = np.array((1.16, 1.07, .90)), np.array((.52, .60, .71)), np.array((.20, .30, .33))


class Scene:
    """One ship on one side: camera, triangles, light."""

    def __init__(self, s, place, side):
        self.s, self.side = s, side
        self.stem = float(s.hull.outline()[0, 0])
        self.v = View(place, self.stem, side, W, HORIZON)
        v, n, part = s.m.merged()
        self.fixed = v * TALL, n / TALL, part
        x, y, _ = self.v.screen(self.v.world(self.fixed[0].reshape(-1, 3)))
        self.box = (int(max(0, x.min() - 12)), int(max(0, y.min() - 6)), int(min(W, x.max() + 14)), int(min(H, y.max() + 4)))
        line = s.hull.outline()
        _, y, _ = self.v.screen(self.v.world(line * (1, -1, 1)))
        a, b, c, d = self.box                                         # what the ship does to the water: even numbers, it is kept at half size
        self.water = (max(0, a - 70) // 2 * 2, max(HORIZON + 4, int(y.min()) - 16) // 2 * 2, min(W, c + 70) // 2 * 2, min(H, d + 60) // 2 * 2)

    def draw(self, pose, mirror=False, SS=SS):
        """Colour and alpha at SS times the size, the places of the muzzles."""
        s, vw = self.s, self.v
        gm, tips = s.turned(pose, self.v.enemy)
        v, n, part = self.fixed
        parts = s.m.parts
        if gm.v:
            a, b, c = gm.merged()
            v, n, part = np.concatenate([v, a * TALL]), np.concatenate([n, b / TALL]), np.concatenate([part, c + len(parts)])
            parts = parts + gm.parts
        w = vw.world(v)
        nw = n @ vw.turn
        self.lit = render3d.shadow_map(w, render3d.SUN, .14) if not mirror else self.lit
        X, Y, D = vw.screen(w * (1, 1, -1) if mirror else w)
        x0, y0, x1, y1 = self.box
        if mirror:                                                  # the same things upside down below the water, coarse
            y0, y1 = self.water[1], self.water[3]
            x0, x1 = self.water[0], self.water[2]
        X, Y = (X - x0) * SS, (Y - y0) * SS
        pw, ph = (x1 - x0) * SS, (y1 - y0) * SS
        near, who = render3d.raster(X, Y, D, pw, ph)
        solid = who >= 0
        ys, xs = np.nonzero(solid)
        i = who[ys, xs]
        d = 1 / near[ys, xs]
        P = np.stack([(xs + .5) / SS + x0 - vw.cx, d * 0, vw.hy - ((ys + .5) / SS + y0)], -1) * (d / vw.f)[:, None]
        P[:, 1] = -d
        P[:, 2] += vw.high
        if mirror:
            P[:, 2] *= -1
        a, b, c = w[i, 0], w[i, 1], w[i, 2]
        e1, e2, q = b - a, c - a, P - a
        d11, d12, d22 = (e1 * e1).sum(1), (e1 * e2).sum(1), (e2 * e2).sum(1)
        q1, q2 = (q * e1).sum(1), (q * e2).sum(1)
        det = np.maximum(d11 * d22 - d12 * d12, 1e-12)
        k1, k2 = ((d22 * q1 - d12 * q2) / det).clip(0, 1), ((d11 * q2 - d12 * q1) / det).clip(0, 1)
        N = nw[i, 0] * (1 - k1 - k2)[:, None] + nw[i, 1] * k1[:, None] + nw[i, 2] * k2[:, None]
        N /= np.maximum(np.linalg.norm(N, axis=1), 1e-9)[:, None]
        eye = np.array((0, 0, vw.high)) - P
        eye /= np.linalg.norm(eye, axis=1)[:, None]
        N[(N * eye).sum(1) < -.05] *= -1
        O = vw.back(P) / TALL
        No = N @ vw.turn.T
        sun = (N @ render3d.SUN).clip(0, 1) * self.lit(P + N * .12)
        full_p, full_n = np.zeros((ph, pw, 3), "float32"), np.zeros((ph, pw, 3), "float32")
        full_p[ys, xs], full_n[ys, xs] = P, N
        dist = np.ones((ph, pw))
        dist[ys, xs] = d
        near_dark = render3d.corners(full_p, full_n, solid, dist, vw.f * SS, 1.3, 5, 10)[ys, xs]
        wide_dark = render3d.corners(full_p, full_n, solid, dist, vw.f * SS, 6.0, 6, 12)[ys, xs]
        open_ = near_dark * (.35 + .65 * wide_dark)
        col = np.zeros((len(ys), 3))
        pid = part[i]
        order = np.argsort(pid, kind="stable")
        cuts = np.nonzero(np.diff(pid[order]))[0] + 1
        groups = {}
        for g in np.split(order, cuts):                              # parts of the same paint together
            groups.setdefault(parts[pid[g[0]]], []).append(g)
        for (mat, win), g in groups.items():
            g = np.concatenate(g)
            col[g] = paint(mat, win, O[g], No[g], s.hull.waterline)
        up = N[:, 2:3]
        light = SUNLIGHT * sun[:, None] * 1.02 + SKYLIGHT * (.52 + .48 * up) * open_[:, None] * 1.02 + SEALIGHT * (.5 - .5 * up) * (.4 + .6 * open_[:, None])
        half = render3d.SUN + eye
        half /= np.linalg.norm(half, axis=1)[:, None]
        shine = ((N * half).sum(1).clip(0, 1) ** 26) * (sun > .2) * .16
        out = col * light + shine[:, None] * np.array((255, 244, 220))
        out = 255 * (1 - np.exp(-out / 255 * 1.35)) * 1.13            # nothing burns out
        rgb = np.zeros((ph, pw, 3), "float32")
        rgb[ys, xs] = out
        # worn upper edges catch the light, inner edges get a dark seam
        full_id = np.full((ph, pw), -1)
        full_id[ys, xs] = pid
        upn = full_n[..., 2]
        r = 1
        below = np.roll(upn, -r, 0)
        ridge = solid & np.roll(solid, -r, 0) & (upn > .7) & (below < .45) & (np.abs(dist - np.roll(dist, -r, 0)) < 1.2)
        rgb[ridge] = rgb[ridge] * .55 + np.minimum(rgb[ridge] * 1.32 + 14, 238) * .45
        for ax in (0, 1):
            jump = solid & np.roll(solid, 1, ax) & (np.roll(dist, 1, ax) < dist - 1.1)
            rgb[jump] *= .74
            jump = solid & np.roll(solid, -1, ax) & (np.roll(dist, -1, ax) < dist - 1.1)
            rgb[jump] *= .74
        rim = solid & ~(np.roll(solid, 1, 0) & np.roll(solid, -1, 0) & np.roll(solid, 1, 1) & np.roll(solid, -1, 1))
        rgb[rim] *= .72
        under = np.zeros((ph, pw), bool)
        under[ys, xs] = O[:, 2] < (0 if mirror else -.8)              # a little below the water stays, for the swell
        alpha = (solid & ~under).astype("float32")
        if mirror:
            return rgb, alpha, []
        under[ys, xs] = O[:, 2] < -.03
        dry = (solid & ~under)[SS // 2::SS]                           # the lowest dry row of every column
        dry = dry.reshape(dry.shape[0], -1, SS).any(2)
        self.floor = np.where(dry.any(0), y0 + dry.shape[0] - np.argmax(dry[::-1], 0), 0)
        self.wires(rgb, alpha, near, x0, y0)
        return rgb, alpha, [vw.point(t * TALL) for t in tips]

    def wires(self, rgb, alpha, near, x0, y0):
        """Railings and ropes, thinner than a pixel."""
        h, w = alpha.shape
        for a, b, k in self.s.lines:
            X, Y, D = self.v.screen(self.v.world(np.array([a, b], float) * TALL))
            X, Y = (X - x0) * SS, (Y - y0) * SS
            n = int(max(abs(X[1] - X[0]), abs(Y[1] - Y[0]))) + 2
            t = np.linspace(0, 1, n)
            q = 1 / D[0] + (1 / D[1] - 1 / D[0]) * t
            x, y = X[0] + (X[1] - X[0]) * t, Y[0] + (Y[1] - Y[0]) * t
            sag = np.sin(np.pi * t) * n * .012 if n > 260 else 0
            y = y + sag
            col = np.array((196, 200, 200.)) if k != .5 and k != .4 or n < 90 else np.array((58, 62, 68.))
            for off in ((0,), (0, 1))[k >= .5]:
                xi, yi = (x + off * .7).astype(int), (y + off).astype(int)
                m = (xi >= 0) & (yi >= 0) & (xi < w) & (yi < h)
                m[m] &= q[m] > near[yi[m], xi[m]] * .9975
                xi, yi = xi[m], yi[m]
                z = min(1, k * 1.25)
                old = alpha[yi, xi]
                new = old + (1 - old) * z
                rgb[yi, xi] = (rgb[yi, xi] * (old * (1 - z))[:, None] + col * z) / np.maximum(new, 1e-3)[:, None]
                alpha[yi, xi] = new


def smaller(rgb, alpha, k):
    """Mean over k x k pixels, no fringe."""
    h, w = alpha.shape[0] // k * k, alpha.shape[1] // k * k
    a = alpha[:h, :w].reshape(h // k, k, w // k, k).mean((1, 3))
    c = (rgb[:h, :w] * alpha[:h, :w, None]).reshape(h // k, k, w // k, k, 3).mean((1, 3)) / np.maximum(a, 1e-4)[..., None]
    return c, a


def finish(rgb, alpha):
    """Down to size, a little crisper: like a picture painted at this size."""
    c, a = smaller(rgb, alpha, SS)
    im = Image.fromarray(np.dstack([c, a * 255]).clip(0, 255).astype("uint8"))
    soft = np.asarray(im.convert("RGB").filter(ImageFilter.GaussianBlur(1.1))).astype(float)
    wide = np.asarray(im.convert("RGB").filter(ImageFilter.GaussianBlur(9))).astype(float)
    inside = (a > .98)[..., None]
    c = c + ((c - soft) * .6 + (c - wide).clip(-60, 60) * .22) * inside
    l = (c @ np.array((.3, .59, .11)))[..., None] / 255
    c = c + (l - .5) * np.array((16, 5, -16)) + (l - .45) * 26        # warm in the light, cold in the shade
    return np.dstack([c, a * 255]).clip(0, 255).round().astype("uint8")


def at_water(sc):
    """What the ship does to the water, at half size: (reflection and shadow as colour and alpha, how much foam there is as alpha)."""
    v, s = sc.v, sc.s
    x0, y0, x1, y1 = sc.water
    xs, ys = np.meshgrid(np.arange(x0 + 1, x1, 2), np.arange(y0 + 1, y1, 2))
    d = v.f * v.high / (ys - v.hy)
    P = np.stack([(xs - v.cx) * d / v.f, -d, d * 0], -1).reshape(-1, 3)
    O = v.back(P)
    shade = (1 - sc.lit(P, .5, 2)).reshape(xs.shape)
    c, a, _ = sc.draw(0, mirror=True, SS=1)
    c, a = smaller(c, a, 2)
    c, a = c[:xs.shape[0], :xs.shape[1]], a[:xs.shape[0], :xs.shape[1]]
    away = O[:, 0].reshape(xs.shape), O[:, 1].reshape(xs.shape)

    line = s.hull.outline()
    half = np.interp(O[:, 0], line[::-1, 0], line[::-1, 1], left=0, right=0).reshape(xs.shape)
    x, y = away
    stern = line[-1, 0]
    aft = sc.stem - x                                                 # metres behind the stem
    out = np.abs(y) - half
    size = s.hull.l / 100
    near = np.exp(-(out.clip(0) / 14.0))
    a = a * .86 * near.clip(.30, 1)
    dark = np.array((14, 34, 50.))
    k = shade * .55 * (1 - a)
    alpha = a + k
    mirror = np.array((24, 56, 80.)) * .42 + c * .46
    col = (mirror * a[..., None] + dark * k[..., None]) / np.maximum(alpha, 1e-3)[..., None]
    under = np.dstack([col, alpha * 255]).clip(0, 255).round().astype("uint8")

    t = aft.clip(0)
    inside = (aft > 0) & (x > stern)
    lace = np.exp(-(out.clip(0) / (1.3 + .045 * t)) ** 1.3) * inside * (.80 + .20 * np.exp(-t / 14))
    crest = 1.2 + .36 * t ** .93 * (1 if size > .8 else .8)
    wide = .95 + .085 * t
    bow = np.exp(-((out - crest) / wide) ** 2) * np.exp(-t / (48 * size)) * (aft > -.8)
    fill = (out < crest) * (out > 0) * np.exp(-t / (30 * size)) * .66 * (aft > 0)
    second = np.exp(-((out - crest * .55 - .5) / (wide * .9)) ** 2) * np.exp(-t / (60 * size)) * .55 * (aft > 6)
    splash = np.exp(-((aft + .4) / 1.5) ** 2 - (y / 2.4) ** 2) * 1.1
    b = stern - x                                                      # metres behind the stern
    track = (b > -2) * np.exp(-(np.abs(y) / (s.hull.b * .36 + .10 * b.clip(0) if hasattr(s.hull, "b") else 2.2 + .1 * b.clip(0))) ** 4) * np.exp(-b.clip(0) / 120) * .8
    foam = np.max([lace, bow, fill, second, splash, track], 0) * (out > -1.0)
    foam = foam * ((v.f / d) / 3).clip(.45, 1)
    foam = np.dstack([np.zeros((*foam.shape, 3)), foam.clip(0, 1) * 255]).round().clip(0, 255).astype("uint8")
    return under, foam


# ---- the file ----

def pack(a, base=None):
    """Rows of runs: u16 = kind << 14 | pixels; 0 leave out, 1 solid (3 bytes each), 2 soft (4 bytes), 3 clear. With a base only what differs."""
    out = bytearray()
    bgra = a[..., [2, 1, 0, 3]]
    kind = np.where(a[..., 3] == 0, 0, np.where(a[..., 3] == 255, 1, 2))
    if base is not None:
        same = (np.abs(a.astype(int) - base.astype(int)).max(-1) <= 7) | ((a[..., 3] == 0) & (base[..., 3] == 0))
        kind = np.where(same, 0, np.where(kind == 0, 3, kind))
    for y in range(a.shape[0]):
        row = kind[y]
        cuts = np.concatenate([[0], np.nonzero(np.diff(row))[0] + 1, [len(row)]])
        for x0, x1 in zip(cuts, cuts[1:]):
            k = int(row[x0])
            out += int(k << 14 | (x1 - x0)).to_bytes(2, "little")
            if k == 1:
                out += bgra[y, x0:x1, :3].tobytes()
            elif k == 2:
                out += bgra[y, x0:x1].tobytes()
    return bytes(out)


def blob(pictures, points, v, stem):
    """One ship on one side. Little endian, all i32: magic, number of pictures, number of point lists; nine f32: the camera (column
    and row of the vanishing point, focal length, height above the water, place of the ship's origin to the right and away from us,
    its heading to the right and to us) and the stem in metres ahead of the origin; for a picture its x, y (on the
    field), width, height, scale (1, 2 = kept at half size), where its data begins; for a list its length and where it begins; a
    point is x, y, pixels per metre * 16 as i16 and a spare i16."""
    camera = np.array([v.cx, v.hy, v.f, v.high, v.x0, v.dist, *v.turn[0, :2], stem], "<f4").view("<i4")
    head, body = [0x32504853, len(pictures), len(points), *camera], bytearray()
    start = 4 * (12 + 6 * len(pictures) + 2 * len(points))
    for x, y, w, h, scale, data in pictures:
        head += [x, y, w, h, scale, start + len(body)]
        body += data + bytes(-len(data) % 4)
    for pts in points:
        head += [len(pts), start + len(body)]
        body += np.array([(x, y, k, 0) for x, y, k in pts], "<i2").tobytes()
    return np.array(head, "<i4").tobytes() + bytes(body)


def as_image(data):
    """Bytes as a picture of the art file (ARGB, little endian), 1024 pixels wide."""
    data = data + bytes(-len(data) % 4096)
    a = np.frombuffer(data, np.uint8).reshape(-1, 1024, 4)
    return Image.fromarray(a[..., [2, 1, 0, 3]].copy())


JOBS = [(uid, side, "") for uid in SHIPS for side in (0, 1)] + [(679, 0, "t"), (679, 1, "t")]


def build(job):
    """(name in the art file, bytes, small picture)."""
    uid, side, look = job
    s = MAKE[uid]()
    sc = Scene(s, TORPEDO_VIEW if look else PLACE[uid], side)
    v = sc.v
    rest = finish(*sc.draw(0)[:2])
    floor = [(sc.box[0] + i, int(y), 0) for i, y in enumerate(sc.floor)]
    under, foam = at_water(sc)
    x0, y0, x1, y1 = sc.box
    box = (x0, y0, x1 - x0, y1 - y0, 1)
    wet = (*sc.water[:2], under.shape[1], under.shape[0], 2)
    pictures = [(*box, pack(rest))]
    for pose in (1, 2):
        c, a, tips = sc.draw(pose)
        pictures.append((*box, pack(finish(c, a), rest)))
    pictures += [(*wet, pack(under)), (*wet, pack(foam))]

    def spots(places):
        out = []
        for p in places:
            p = np.array(p, float) * TALL
            x, y = v.point(p)
            out.append((round(x), round(y), round(v.size(p) * 16)))
        return out
    near = 1 if side == 0 else -1                                     # the side of the ship that the viewer and the enemy see: port, starboard
    muzzles = [(round(x), round(y), round(v.size((0, 0, 8)) * 16)) for x, y in tips]
    second = [(t["x"], t["y"] + near * t["barrel"] * .8, t["z"] + t["high"] * .7) for t in s.turrets if not t["train"] and t["y"] * near > 0]
    light = [p for p in s.light if p[1] * near > -1]
    line = s.hull.outline()[::5] * (1, near, 1)
    deck = 5.0 if uid != 679 else 1.4
    hits = []
    for i, k in enumerate((.42, .60, .30, .74, .50, .20, .66, .36, .54, .82)):       # places where shells strike
        at = s.hull.outline()[int(k * 119)] if uid != 679 else s.hull.outline()[int(k * 89)]
        hits.append((at[0], at[1] * near, deck * .8) if i % 2 == 0 or not s.fires else s.fires[(i // 2) % len(s.fires)])
    tubes = [(x, y * near if y else near * 3, .5) for x, y, _ in s.tubes] if uid != 677 else s.tubes
    points = [muzzles, spots(second), spots(light), spots(tubes), spots(s.fires), spots(s.smoke), spots(line), spots(hits), floor]
    small = Image.fromarray(rest).crop(Image.fromarray(rest).getbbox())
    small.thumbnail((160, 160), Image.Resampling.LANCZOS)
    return f"ship{uid}{look}_{side}", blob(pictures, points, v, sc.stem), small


STORE = Path(__file__).resolve().parents[2] / "build" / "hd" / "drawn"


def key():
    here = Path(__file__).resolve()
    return hashlib.sha1(here.read_bytes() + here.with_name("render3d.py").read_bytes()).hexdigest()[:12]


def kept(job):
    """build(), kept in build/hd/drawn until this file or the renderer changes."""
    uid, side, look = job
    name = STORE / f"ship{uid}{look}_{side}-{key()}"
    if not name.with_suffix(".bin").exists() or not name.with_suffix(".png").exists():
        STORE.mkdir(parents=True, exist_ok=True)
        for old in STORE.glob(f"ship{uid}{look}_{side}-*"):
            if time.time() - old.stat().st_mtime > 6 * 3600:
                old.unlink(missing_ok=True)
        _, data, small = build(job)
        small.save(name.with_suffix(".png"))
        name.with_suffix(".bin").write_bytes(data)
    return f"ship{uid}{look}_{side}", name.with_suffix(".bin").read_bytes(), Image.open(name.with_suffix(".png")).convert("RGBA")


def every(workers=None):
    with ProcessPoolExecutor(workers or max(2, (os.cpu_count() or 4) // 2)) as pool:
        yield from pool.map(kept, JOBS)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", type=int, nargs="*", default=list(SHIPS))
    ap.add_argument("--out", type=Path, default=Path(__file__).resolve().parents[2] / "build" / "tmp" / "ships")
    ap.add_argument("--pose", type=int, default=2)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    for uid in args.only:
        s = MAKE[uid]()
        im = Image.new("RGBA", (W, H), (92, 118, 138, 255))
        for side in (0, 1):
            sc = Scene(s, PLACE[uid], side)
            c, a, tips = sc.draw(args.pose if side else 0)
            im.alpha_composite(Image.fromarray(finish(c, a)), sc.box[:2])
        im.save(args.out / f"{uid}.png")
        print(uid, sc.box, sum(len(x) for x in s.m.v), flush=True)
