"""The men at the towed guns, three at each as in the original, made from the painted infantry (art/hd/units/inf-*.png).

All sheets hold the same poses in nearly the same places, so one set of cuts serves every nation: head, body and arms come from the running
man, his rifle is taken away or replaced by a round; the legs come from the standing man and are laid anew for a kneeling one.
`pictures` gives crew<nation>_<pose>_r<rank>: facing left like the guns, the hip in the middle, the foot on the last row.
Poses: 0 kneeling, 1 kneeling with a round, 2 standing, 3 standing with a round. ad_crew.c sets them beside each gun.

    python tools/hd/crew.py OUT.png        all of them on one sheet
"""
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import figures

UNITS = Path(__file__).resolve().parents[2] / "art" / "hd" / "units"
SHEETS = ("inf-ger-conscript", "inf-gbr", "inf-usa", "inf-ussr", "inf-fra", "inf-ita", "inf-minor")       # C_* of ad_crew.c
RANKS = (1, .82, .62, .5)
TALL = 330                                      # both men are brought to this height; the places below were read on a sheet 290 high
MAN = 68                                        # height of a standing man in the front rank
K = TALL / 290


def at(points, x0, y0):
    return [((x - x0) * K, (y - y0) * K) for x, y in points]


def run_(*points):
    return at(points, 325, 320)


def stand_(*points):
    return at(points, 325, 10)


RIFLE = run_((318, 418), (352, 418), (402, 434), (452, 446), (502, 464), (560, 484), (560, 512), (500, 500), (455, 488), (398, 472), (360, 474), (326, 470))
MUZZLE, HAND, FAR_HAND, WAIST = run_((550, 496), (402, 453), (470, 471), (400, 468))
BODY = run_((330, 310), (500, 310), (500, 500), (452, 490), (436, 474), (420, 478), (392, 478), (366, 474), (344, 452), (330, 420))
COAT = run_((362, 404), (395, 412), (434, 432), (438, 466), (418, 478), (378, 475), (367, 446))             # cloth behind the rifle
ROUND = run_((386, 449), (512, 488))
THIGH = stand_((398, 166), (437, 158), (464, 216), (458, 228), (436, 232), (428, 222))
SHIN = stand_((428, 214), (464, 208), (492, 284), (490, 300), (436, 300), (434, 250))
LEGS = stand_((330, 162), (480, 162), (500, 310), (320, 310))
HIP, KNEE, BELT = stand_((420, 170), (446, 219), (408, 170))


def mask(size, points):
    m = Image.new("L", size, 0)
    ImageDraw.Draw(m).polygon(points, fill=255)
    return np.asarray(m) > 0


def cut(im, points):
    a = np.asarray(im).copy()
    a[..., 3] = np.where(mask(im.size, points), a[..., 3], 0)
    return Image.fromarray(a)


def filtered(m, f):
    return np.asarray(Image.fromarray((m * 255).astype("uint8")).filter(f)) > 0


def largest(on):
    """The largest piece of a mask: crumbs of the rifle go."""
    lab, best, k = np.zeros(on.shape, int), (0, 0), 0
    for sy, sx in zip(*np.nonzero(on)):
        if lab[sy, sx]:
            continue
        k, n, stack = k + 1, 0, [(sy, sx)]
        lab[sy, sx] = k
        while stack:
            y, x = stack.pop()
            n += 1
            for v, w in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
                if 0 <= v < on.shape[0] and 0 <= w < on.shape[1] and on[v, w] and not lab[v, w]:
                    lab[v, w] = k
                    stack.append((v, w))
        best = max(best, (n, k))
    return lab == best[1]


def shell(size, a, b, half):
    """A round from a (its base) to b: brass, band, dark projectile."""
    S = 4
    (x0, y0), (x1, y1) = ((x * S, y * S) for x, y in (a, b))
    length = math.hypot(x1 - x0, y1 - y0)
    ux, uy = (x1 - x0) / length, (y1 - y0) / length
    yy, xx = np.mgrid[0:size[1] * S, 0:size[0] * S]
    u, v = ((xx - x0) * ux + (yy - y0) * uy) / length, (-(xx - x0) * uy + (yy - y0) * ux) / S
    w = half * np.where(u < .60, 1, np.where(u < .72, 1 - (u - .60) / .12 * .16, .84 * np.sqrt(np.clip(1 - np.clip((u - .72) / .28, 0, 1) ** 2.2, 0, 1))))
    on = (u >= 0) & (u <= 1) & (np.abs(v) <= w)
    q = np.clip(v / np.maximum(w, .1), -1, 1)
    light = .52 + .62 * np.sqrt(1 - q * q) - .22 * q + .30 * np.exp(-((q + .35) / .14) ** 2)
    col = np.where((u < .62)[..., None], (176, 134, 62), np.where((u < .66)[..., None], (128, 70, 40), (70, 76, 68))) * light[..., None]
    col = np.where((on & ((np.abs(v) > w - 1.6) | (u < .012)))[..., None], (30, 26, 20), col)
    return Image.fromarray(np.dstack([col.clip(0, 255), on * 255]).astype("uint8"), "RGBA").resize(size, Image.Resampling.LANCZOS)


def upper(run, load):
    """The running man above his belt, facing right, with a round of the half width `load` (0 none) instead of his rifle."""
    a = np.asarray(run).astype(float)
    opaque = a[..., 3] > 120
    mx = np.nonzero(opaque[int(150 * K):int(200 * K)].any(0))[0].max()                          # the muzzle: the sheets differ by a few pixels
    my = np.nonzero(opaque[int(120 * K):int(210 * K), mx - 4:mx + 1].any(1))[0].mean() + int(120 * K)
    dx, dy = mx - MUZZLE[0], my - MUZZLE[1]
    moved = lambda ps: [(x + dx, y + dy) for x, y in ps]
    (hx, hy), (fx, fy) = moved((HAND, FAR_HAND))
    yy, xx = np.mgrid[0:run.height, 0:run.width]
    by_hand = ((xx - hx) ** 2 + (yy - hy) ** 2 < 225) | ((xx - fx) ** 2 + (yy - fy) ** 2 < 169)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    skin = (r > 165) & (r > b * 1.45) & (g > b * 1.05) & (g < r * .86) & by_hand
    hand = filtered(filtered(skin, ImageFilter.MinFilter(3)), ImageFilter.MaxFilter(7)) & by_hand
    gun, coat = mask(run.size, moved(RIFLE)) & ~hand, mask(run.size, COAT)
    hands, out = a.copy(), a.copy()
    hands[..., 3] *= hand
    out[gun & ~coat, 3] = 0
    cloth = a[int(90 * K):int(125 * K), int(40 * K):int(75 * K)]
    cloth = cloth[(cloth[..., 3] > 200) & (cloth[..., :3].sum(-1) > 150)][:, :3]
    middle = np.median(cloth, 0) if len(cloth) > 20 else np.array((90, 92, 80.))
    hole = gun & coat
    ys, xs = np.nonzero(hole)
    rng = np.random.default_rng(5)
    folds = np.asarray(Image.fromarray(rng.random((run.height // 4 + 1, run.width // 4 + 1)).astype("float32")).resize(run.size, Image.Resampling.BICUBIC))
    grain = rng.random((run.height, run.width))
    light = 1.06 - .34 * np.clip((ys - 90 * K) / (70 * K), 0, 1) + .26 * (folds[ys, xs] - .5) + .14 * (grain[ys, xs] - .5)
    out[ys, xs, :3], out[ys, xs, 3] = middle * light[:, None], 255
    rim = hole & ~filtered(hole | (opaque & ~gun), ImageFilter.MinFilter(3))
    out[rim, :3] *= .35
    if not load:                                # the far hand would hang in the air
        mid = int((hx + fx) / 2)
        hands[:, mid:, 3] = 0
        out[int(fy - 14):int(fy + 16), mid:, 3] = 0
    out[~largest(out[..., 3] > 60), 3] = 0
    body = cut(Image.fromarray(out.clip(0, 255).astype("uint8")), BODY)
    if load:
        body.alpha_composite(shell(run.size, *moved(ROUND), load))
    body.alpha_composite(Image.fromarray(hands.clip(0, 255).astype("uint8")))
    return body


def put(c, part, joint, to, turn, light=1.0):
    """part, turned clockwise about its joint, with the joint at `to`."""
    w = max(part.size) * 2
    q = Image.new("RGBA", (w, w))
    q.paste(part, (round(w / 2 - joint[0]), round(w / 2 - joint[1])))
    q = q.rotate(-turn, Image.Resampling.BICUBIC, center=(w / 2, w / 2))
    if light != 1:
        a = np.asarray(q).astype(float)
        a[..., :3] *= light
        q = Image.fromarray(a.astype("uint8"))
    c.alpha_composite(q, (round(to[0] - w / 2), round(to[1] - w / 2)))


W, H, X = 480, 380, 240                         # canvas of one man, his hip in its middle


def man(sheet, pose):
    """One man facing right, at TALL's scale; his foot on row H - 20."""
    f = figures.figures(Image.open(UNITS / f"{sheet}.png").convert("RGBA"))
    run, still = (f[i].resize((round(f[i].width * TALL / f[i].height), TALL), Image.Resampling.LANCZOS) for i in (1, 4))
    c, ground, load = Image.new("RGBA", (W, H)), H - 20, (0, 9, 0, 11)[pose]
    if pose > 1:
        c.alpha_composite(cut(still, LEGS), (round(X - BELT[0]), ground - TALL))
        put(c, upper(run, load), WAIST, (X + 2, ground - TALL + BELT[1] + 4), -8)
        return c
    thigh, shin, hip = cut(still, THIGH), cut(still, SHIN), (X, ground - 70)
    base, length = math.degrees(math.atan2(KNEE[1] - HIP[1], KNEE[0] - HIP[0])), math.dist(HIP, KNEE)
    for start, up, down, light in (((hip[0] + 6, hip[1]), -20, 90, .80), (hip, 100, 176, 1.0)):    # directions of thigh and shin, from ahead down
        knee = start[0] + length * math.cos(math.radians(up)), start[1] + length * math.sin(math.radians(up))
        put(c, shin, KNEE, knee, down - 79, light)
        put(c, thigh, HIP, start, up - base, light)
    put(c, upper(run, load), WAIST, (hip[0] + 2, hip[1] + 8), 2)
    return c


def pictures():
    out = {}
    for n, sheet in enumerate(SHEETS):
        for pose in range(4):
            im = man(sheet, pose).transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            low = im.getbbox()[3] if pose < 2 else H - 20
            im = im.crop((0, 0, W, low))
            for rank, k in enumerate(RANKS):
                s = k * MAN / TALL
                q = im.resize((round(W * s / 2) * 2, round(im.height * s)), Image.Resampling.LANCZOS)
                x0, y0, x1, _ = q.getbbox()
                half = max(q.width // 2 - x0, x1 - q.width // 2)
                out[f"crew{n}_{pose}_r{rank}"] = q.crop((q.width // 2 - half, y0, q.width // 2 + half, q.height))
    return out


if __name__ == "__main__":
    found = pictures()
    sheet = Image.new("RGB", (len(SHEETS) * 180, 4 * 160), (128, 136, 96))
    for n in range(len(SHEETS)):
        for pose in range(4):
            q = found[f"crew{n}_{pose}_r0"]
            q = q.resize((q.width * 2, q.height * 2), Image.Resampling.LANCZOS)
            sheet.paste(q, (n * 180 + 90 - q.width // 2, pose * 160 + 150 - q.height), q)
    sheet.save(sys.argv[1])
    print(len(found), "pictures")
