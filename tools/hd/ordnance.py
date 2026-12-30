"""Bombs, rockets, shells and torpedoes in flight: bodies of revolution with fins after the measures of the real ones, lit from above.

`pictures` gives ord_<name>, facing left, 47 pixels a metre (twice the front rank's scale); ad_fx_body (ad_fx.c) turns them to where they fly.
    python tools/hd/ordnance.py FILE.png      a sheet of them
"""
import sys

import numpy as np
from PIL import Image

# length and radius in metres; outline: (place from the nose in parts of the length, radius in parts of the greatest);
# fins: from, to, half span in radii, a ring round their end; paint; a painted band: from, to, colour
KINDS = {
    "sc250": (1.64, .184, ((0, .02), (.03, .42), (.10, .80), (.20, .98), (.30, 1), (.52, 1), (.66, .86), (.80, .52), (.93, .22), (1, .16)), (.70, .985, 1.22, True), (66, 72, 66), None),
    "gp500": (1.50, .164, ((0, .10), (.05, .55), (.14, .88), (.24, 1), (.50, 1), (.62, .84), (.72, .50), (1, .42)), (.74, 1, 1.25, True), (74, 78, 56), (.17, .19, (150, 122, 44))),
    "an64": (1.51, .180, ((0, .12), (.04, .50), (.12, .88), (.20, 1), (.56, 1), (.70, .70), (.78, .34), (1, .30)), (.76, 1, 1.05, True), (80, 82, 60), (.10, .125, (156, 128, 46))),
    "fab250": (1.50, .163, ((0, .05), (.05, .50), (.14, .85), (.25, 1), (.55, 1), (.70, .72), (.84, .34), (1, .22)), (.70, 1, 1.30, True), (70, 74, 72), None),
    "shell": (.56, .080, ((0, .06), (.12, .45), (.28, .82), (.42, 1), (1, .98)), None, (128, 124, 114), (.0, .30, (52, 50, 48))),
    "rp132": (1.42, .066, ((0, .05), (.10, .62), (.22, 1), (.95, 1), (1, .8)), (.76, 1, 2.3, False), (72, 78, 62), None),
    "nw150": (.98, .079, ((0, .05), (.12, .55), (.28, .95), (.34, 1), (1, 1)), None, (76, 80, 74), (.68, .70, (40, 40, 38))),
    "rkt380": (1.44, .190, ((0, .05), (.10, .48), (.24, .90), (.34, 1), (1, 1)), None, (78, 82, 74), (.70, .72, (40, 40, 38))),
    "faust": (.55, .075, ((0, .25), (.08, .62), (.26, 1), (.36, 1), (.46, .30), (1, .26)), (.80, 1, .9, False), (108, 100, 70), None),
    "torpedo": (5.5, .225, ((0, .30), (.02, .75), (.06, 1), (.80, 1), (.92, .55), (1, .12)), (.88, .97, 1.15, False), (112, 118, 120), (.0, .17, (84, 74, 60))),
    "v2": (14.0, .825, ((0, .01), (.12, .42), (.25, .80), (.38, 1), (.62, 1), (.85, .78), (1, .62)), (.72, .97, 2.0, False), (92, 98, 74), (.40, .56, (206, 204, 194))),
}


def picture(name, scale=47, q=4):
    length, radius, outline, fins, paint, band = KINDS[name]
    if name == "v2":
        scale = 24
    L, r = length * scale * q, max(radius * scale * q, 1.2 * q)
    span = r * max(1, fins[2] if fins else 1)
    w, h = int(L / q) + 3, int(2 * span / q) + 3
    y, x = np.mgrid[0:h * q, 0:w * q] + .5
    u, v = (x - q * 1.5) / L, y - h * q / 2
    P = np.array(outline, float)
    wide = np.interp(u, P[:, 0], P[:, 1]) * r
    t = np.clip(v / np.maximum(wide, 1e-3), -1, 1)
    facing = np.sqrt(1 - t * t)
    lit = .34 + .62 * np.clip(-t * .75 + facing * .42 + .12, 0, 1) + .18 * np.exp(-((t + .45) / .16) ** 2)
    rng = np.random.default_rng(4)
    grime = np.asarray(Image.fromarray((rng.random((12, 40)) * 255).astype("uint8")).resize((w * q, h * q), Image.Resampling.BICUBIC)) / 255
    colour = np.array(paint, float) * (.86 + .28 * grime[..., None])
    if band:
        colour[(u > band[0]) & (u < band[1])] = band[2]
    out = np.zeros((h * q, w * q, 4))
    if fins:
        a, b, half, ring = fins
        edge = np.clip((u - a) / (b - a) / .42, 0, 1) * half * r
        m = (np.abs(v) < edge) & (u > a) & (u < b)
        out[m, :3] = (colour * np.where(np.abs(v) < .10 * r, 1.15, np.where(v < 0, .92, .60))[..., None] * .8)[m]
        out[m, 3] = 255
        if ring:
            m, k = (np.abs(v) < half * r) & (u > b - .13) & (u < b), v / (half * r)
            out[m, :3] = (colour * (.55 + .55 * np.clip(-k * .8 + .45 * np.sqrt(np.clip(1 - k * k, 0, 1)), 0, 1))[..., None])[m]
            out[m, 3] = 255
    body = (np.abs(v) < wide) & (u >= 0) & (u <= 1)
    out[body, :3] = (colour * lit[..., None] * 1.05)[body]
    out[body, 3] = 255
    out[..., :3] *= out[..., 3:] / 255
    out = out.reshape(h, q, w, q, 4).mean((1, 3))
    out[..., :3] /= np.maximum(out[..., 3:] / 255, 1e-3)
    return Image.fromarray(out.clip(0, 255).astype("uint8"))


def pictures():
    return {f"ord_{name}": picture(name) for name in KINDS}


if __name__ == "__main__":
    sheet, y = Image.new("RGB", (360, 640), (120, 130, 84)), 6
    for im in pictures().values():
        sheet.paste(im, (8, y), im)
        y += im.height + 8
    sheet.save(sys.argv[1] if len(sys.argv) > 1 else "ordnance.png")
