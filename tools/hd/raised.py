"""Guns that raise the barrel before a long shot: the pictures of the half and of the fully raised barrel.

The original does it in two steps; its table $087254 names the units (three pictures for the distant scene,
docs/notes/hd-art.md, "Raised barrels"). Guns drawn in code are drawn again with LAY, painted ones are cut in two along
a line round the barrel. All poses of a gun have the same left, right and lower edge, only the upper one grows: what
stands still stays on the same pixels.
"""
import hashlib
import importlib
import json
import sys
import time
from concurrent.futures import ProcessPoolExecutor

import numpy as np
from PIL import Image, ImageDraw

import units

POSE = 3                                        # number of a resting pose in the art file + 1 = half raised, + 2 = raised; 0-3 are the running gear
ROOM = .35                                      # canvas above, share of the width
STEPS = (9, 18)                                 # degrees above the resting barrel, as in the original
# Anti-aircraft guns that were drawn high keep that angle as their highest.
MORE = {612: (12, 24), 613: (16, 33), 614: (13, 26), 615: (13, 26), 616: (16, 33), 617: (16, 33), 618: (14, 28), 548: (7, 14), 557: (8, 16), 623: (7, 14),
        542: (10, 21), 543: (9, 17), 544: (12, 25), 546: (14, 29), 547: (10, 21), 549: (10, 20), 550: (12, 25), 552: (9, 18), 553: (12, 25)}      # against aircraft in near fights
ICON = (542, 543, 546, 547)                     # the map shows them with their guns up
DRAWN = {"drawn": (594, 605, 607, 610), "drawn_cars": (549, 550, 552, 553, 557, 559), "drawn_flak": (523, 526, 542, 543, 544, 546, 547, 548, 555, 556), "drawn_more": (623,),
         "drawn_guns": (*range(595, 605), 606, *range(611, 619)), "drawn_tanks": (525, 527, 528, 529, 530)}


# Painted guns, in pixels of their pictures. at: trunnion; cut: outlines of what turns, each with the way in which it goes on
# behind the armour (1 right, -1 left, 0 not); over: the turning part lies on the picture, not behind it, except behind `front`;
# fill: what the barrel hid is taken from above and below it, along lines that lean by so many pixels a row.
PAINTED = {
    520: dict(at=(200, 45), steps=(0, 9, 18), cut=[([(5, 30), (148, 30), (175, 27), (186, 27), (177, 48), (171, 64), (150, 65), (138, 60), (140, 52), (5, 54)], 1)]),
    521: dict(at=(262, 45), steps=(0, 9, 18), cut=[([(0, 31), (145, 28), (182, 28), (182, 15), (249, 15), (246, 30), (238, 55), (232, 73), (158, 73), (145, 55), (0, 53)], 1)]),
    554: dict(at=(335, 50), steps=(0, 9, 18), cut=[
        ([(0, 32), (110, 31), (200, 29), (248, 30), (248, 20), (275, 10), (298, 10), (290, 48), (283, 84), (240, 83), (235, 60), (250, 55), (200, 54), (0, 52)], 1),
        ([(383, 12), (410, 14), (434, 24), (434, 52), (472, 54), (472, 76), (432, 76), (426, 90), (404, 94), (394, 84), (392, 60), (385, 58)], -1)]),
    558: dict(at=(316, 92), steps=(-17, -8, 0), over=True, cut=[([(185, 10), (200, 4), (262, 36), (300, 56), (322, 56), (345, 73), (366, 88), (362, 108), (355, 123),
              (338, 122), (328, 106), (312, 104), (296, 98), (262, 78), (241, 66), (240, 54), (185, 24)], 0)]),
    620: dict(at=(250, 66), steps=(0, 9, 18), over=True, fill=.55, front=[(250, 0), (250, 25), (240, 50), (228, 82), (210, 130), (205, 165), (508, 165), (508, 0)],
              cut=[([(10, 35), (14, 12), (60, 15), (150, 33), (195, 43), (240, 49), (228, 84), (200, 82), (150, 73), (70, 57), (20, 48)], 1)]),
    624: dict(at=(212, 192), steps=(0, 7, 14), over=True, fill=0, cut=[([(22, 165), (30, 158), (45, 158), (130, 165), (200, 173), (214, 176), (221, 184), (223, 197),
              (218, 212), (206, 220), (195, 215), (188, 209), (150, 203), (100, 197), (40, 190), (25, 184)], 0)]),
    # railway guns: level at rest, as in the original
    630: dict(at=(845, 155), steps=(-8, 2, 12), cut=[([(0, -4), (32, -4), (409, 47), (694, 87), (868, 112), (967, 127), (1033, 135), (1033, 182), (925, 163), (897, 163), (870, 133), (821, 133), (792, 167), (694, 165), (461, 144), (449, 116), (398, 104), (0, 38)], 0)]),
    631: dict(at=(637, 53), steps=(0, 9, 18), cut=[([(499, 23), (552, 19), (552, 0), (656, -6), (720, 19), (722, 49), (667, 49), (654, 40), (637, 38), (622, 47), (612, 64), (586, 66), (586, 49), (499, 49)], 0)]),
    632: dict(at=(545, 289), steps=(-38, -19, 0), cut=[([(286, 46), (385, -22), (431, 0), (480, 55), (517, 40), (581, 92), (695, 240), (689, 335), (658, 335), (618, 289), (575, 255), (517, 255), (505, 295), (474, 323), (409, 228)], 0)]),
}


def painted(im, at, steps, cut, over=False, front=None, fill=None):
    """The poses of a painted gun; its barrel turned about `at`."""
    room = int(im.width * ROOM)
    a = np.pad(np.asarray(im.convert("RGBA")).astype(float), ((room, 0), (0, 0), (0, 0)))
    a[..., :3] *= a[..., 3:] / 255              # premultiplied: no fringe
    size, at = (a.shape[1], a.shape[0]), (at[0], at[1] + room)

    def area(points):
        m = Image.new("L", size)
        ImageDraw.Draw(m).polygon([(x, y + room) for x, y in points], fill=1)
        return np.asarray(m) > 0
    body, part = a.copy(), np.zeros_like(a)
    for points, way in cut:
        m = area(points)
        part[m] = a[m]
        body[m] = 0
        for y in np.nonzero(m.any(1))[0] if way else ():
            x = np.nonzero(m[y])[0][-1 if way > 0 else 0]
            if a[y, x - 2 * way, 3] > 128:
                part[y, x - way:x + 45 * way:way] = a[y, x - 2 * way]
        if fill is not None:
            body = filled(a, body, m, fill)
    out = []
    for deg in steps:
        if not deg:
            out.append(Image.fromarray(np.pad(np.asarray(im.convert("RGBA")), ((room, 0), (0, 0), (0, 0)))))
            continue
        t = np.dstack([np.asarray(Image.fromarray(part[..., i].astype("float32")).rotate(-deg, Image.Resampling.BICUBIC, center=at)) for i in range(4)]).clip(0, 255)
        low, high = (body, t) if over else (t, body)
        q = high + low * (1 - high[..., 3:] / 255)
        if front:
            q = np.where(area(front)[..., None], body, q)
        q[..., :3] *= 255 / np.maximum(q[..., 3:], 1)
        out.append(Image.fromarray(q.round().clip(0, 255).astype("uint8")))
    return framed(out)


def filled(a, body, m, lean):
    """What stood behind the part `m`, continued from both sides of it."""
    out = body.copy()
    h, w = m.shape
    for y, x in zip(*np.nonzero(m)):
        ends = []
        for way in (-1, 1):
            d = 1
            while m[min(max(y + way * d, 0), h - 1), min(max(round(x - way * d * lean), 0), w - 1)]:
                d += 1
            j = min(max(y + way * (2 * d + 1), 0), h - 1)
            ends.append((d, a[j, min(max(round(x - (j - y) * lean), 0), w - 1)]))
        (d, above), (e, below) = ends
        t = d / (d + e)
        out[y, x] = below if above[3] < 40 <= below[3] else above * (1 - t) + below * t
    return out


def framed(poses):
    """The canvases of a gun, resting first, cut to the resting picture's left, right and lower edge."""
    x0, _, x1, y1 = poses[0].getbbox()
    out = [poses[0].crop(poses[0].getbbox())]
    for im in poses[1:]:
        a, top, b, c = im.getbbox()
        assert a >= x0 and b <= x1 and c <= y1 and top > 0, "the raised barrel leaves the picture"
        out.append(im.crop((x0, max(0, top - (x1 - x0) // 40), x1, y1)))        # a free row or two for scaling
    return out


def version(name):
    return units.version(name) + hashlib.sha1(units.HERE.joinpath("raised.py").read_bytes()).hexdigest()[:6]


def prepare(name):
    """{unit: files of its poses} of a drawing module, kept like the pictures of units.prepare."""
    key = version(name)
    index = units.STORE / f"raised-{name}-{key}.json"
    if not index.exists():
        units.STORE.mkdir(parents=True, exist_ok=True)
        for old in units.STORE.glob(f"raised-{name}-*"):
            if time.time() - old.stat().st_mtime > 6 * 3600:
                old.unlink(missing_ok=True)
        for other in (*units.DRAWN, "vehicles"):
            sys.modules.pop(other, None)
        module = importlib.import_module(name)
        lay, files = sys.modules["vehicles"].LAY, {}
        for numbers, draw in module.UNITS:
            uid = numbers[0]
            if uid not in DRAWN[name]:
                continue
            canvases = []
            for deg in (0, *MORE.get(uid, STEPS)):
                lay.update(deg=deg, room=ROOM)
                canvases.append(draw()[0])
            lay.update(deg=0, room=0)
            files[uid] = []
            for i, im in enumerate(framed(canvases)):
                files[uid].append(f"raised-{name}-{key}-{uid}-{i}.png")
                im.save(units.STORE / files[uid][-1], compress_level=1)
        index.write_text(json.dumps(files), encoding="utf-8")
    return {int(uid): [units.STORE / f for f in files] for uid, files in json.loads(index.read_text(encoding="utf-8")).items()}


_drawn = {}


def poses(uid, im):
    """[resting, half raised, raised] of a unit whose resting picture is im; None: the barrel stays as it is."""
    if uid in PAINTED:
        return painted(im, **PAINTED[uid])
    if not _drawn:
        _drawn.update(drawn())
    found = _drawn.get(uid)
    assert not found or found[0].width == im.width, uid
    return found and [im, *found[1:]]


def drawn():
    """{unit: [resting, half raised, raised]} of the guns drawn in code."""
    with ProcessPoolExecutor(len(DRAWN)) as pool:
        return {uid: [Image.open(f).convert("RGBA") for f in files] for part in pool.map(prepare, DRAWN) for uid, files in part.items()}
