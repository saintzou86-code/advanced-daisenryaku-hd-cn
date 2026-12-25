"""Battle backdrops 1280x728 (docs/notes/hd-art.md, "Battle backdrops").

Painted ones are art/hd/bg-*.png; the others are put together here from their parts. The sky of all of them
is art/hd/bg-sky.png, put in once behind every painting before the others are made from it. The alpha channel
tells the program what a pixel is, so that it can lay mud, snow and weather over one picture:
255 sky, 254 far things (hills, trees, houses), 253 open ground, 252 water.
"""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

import places

W, H = 1280, 728
LANCZOS = Image.Resampling.LANCZOS
SKY, FAR, GROUND, WATER = 255, 254, 253, 252
YS, XS = np.mgrid[0:H, 0:W]
# name: first picture row used, row where the open ground begins, row where the dark front edge begins,
# all as parts of the picture's height; the ground is stretched to the lower edge of the field.
CUT = {"forest": (0, .515, 1), "plain": (0, .47, 1), "city": (.055, .555, .775), "capital": (.02, .53, .79), "airport": (0, .465, .85),
       "port": (.02, .525, .86), "river": (0, .485, .815), "fort": (0, .49, .85), "swamp": (0, .49, .84), "bocage": (0, .53, .86)}


def arr(im):
    return np.asarray(im.convert("RGB")).astype(float)


def rgb(a):
    return Image.fromarray(a.clip(0, 255).astype("uint8"))


def lum(a):
    return a @ np.array((.3, .59, .11))


def field(im, name):
    """Scaled to the field; returns the picture and the row of the ground's far edge."""
    top, far, low = CUT[name]
    h = im.width * H / W if name in ("forest", "plain") else im.height
    if name in ("forest", "plain"):
        return im.convert("RGB").crop((0, 0, im.width, round(h))).resize((W, H), LANCZOS), round(far * H)
    edge = round((far - top) / (.97 - top) * H)
    back = im.convert("RGB").crop((0, round(top * h), im.width, round(far * h))).resize((W, edge), LANCZOS)
    front = im.convert("RGB").crop((0, round(far * h), im.width, round(low * h))).resize((W, H - edge), LANCZOS)
    out = Image.new("RGB", (W, H))
    out.paste(back, (0, 0))
    out.paste(front, (0, edge))
    return out, edge


def classes(k, edge, ground=GROUND):
    """k: how much of a pixel is not sky."""
    out = np.where(k > .5, FAR, SKY).astype("uint8")
    out[edge:] = ground
    return out


# How the painted sky is cut off: rows between which the crest of the farthest hills runs, and the red value
# that parts sky (above) from hill (below) there.
CREST = {"forest": (208, 262, 122), "plain": (214, 262, 117), "city": (188, 262, 112), "capital": (222, 262, 115), "airport": (208, 268, 120),
         "port": (214, 262, 127), "river": (208, 262, 120), "fort": (208, 268, 120), "swamp": (222, 272, 128), "bocage": (216, 262, 124)}
# Where that fails (pale ridges, cranes and trees in front of the crest): guides (x, row, x, row ..) read off the painting.
GUIDE = {"capital": ((262, 240, 290, 237, 310, 237, 325, 233, 342, 229, 356, 234, 370, 231, 392, 236, 412, 237),
                     (556, 233, 572, 236, 598, 240), (690, 238, 728, 237, 746, 231, 764, 234, 780, 241), (938, 239, 952, 235, 964, 238, 974, 241),
                     (1030, 238, 1060, 233, 1080, 227, 1088, 223, 1100, 226, 1120, 228, 1152, 229, 1160, 230)),
         "forest": ((1186, 233, 1206, 230),),
         "bocage": ((58, 239, 84, 239, 112, 234, 154, 230, 168, 228, 200, 232),
                    (350, 246, 358, 247, 372, 244, 386, 244, 407, 247, 428, 244, 442, 240, 470, 234, 512, 230),
                    (1032, 237, 1054, 231, 1082, 230, 1110, 233, 1124, 237, 1146, 239)),
         "port": ((0, 238, 30, 238, 62, 236), (330, 234, 345, 235, 360, 235), (434, 238, 449, 235, 460, 233), (530, 232, 541, 233, 554, 234))}
# Rigging above the crest, too thin and blue to be told from the old sky: drawn again where it was (x, y to x, y).
ROPES = {"port": ((166, 225, 145, 262), (170, 225, 181, 229), (181, 229, 194, 235), (169, 226, 178, 247), (274, 228, 287, 234), (287, 234, 300, 239), (272, 227, 255, 238),
                  (371, 226, 349, 245), (374, 225, 395, 250), (374, 226, 382, 243))}
# Walls and copper whose colours come near those of the old sky: outlines (x, y, x, y ..) inside which nothing is sky.
WALLS = {"capital": ((632, 186, 648, 186, 662, 191, 672, 199, 680, 210, 685, 223, 686, 252, 594, 252, 595, 223, 600, 210, 608, 199, 618, 191),
                     (634, 167, 636, 162, 640, 160, 644, 162, 647, 167),
                     (879, 188, 881, 188, 883, 203, 885, 215, 887, 224, 889, 229, 890, 250, 868, 250, 868, 229, 873, 222, 876, 210, 878, 200))}
HAZE = np.array((196, 220, 246.))


def heaven(im):
    """The approved sky as every ground backdrop shows it: the same place and the same haze in every row, whatever
    stands before it, because two grounds meet in the middle of the field."""
    h = round(im.height * W / im.width * .6)                            # flatter with the distance, but not squashed
    a = arr(im.resize((W, h), LANCZOS))
    y = np.arange(H) - 228 + round(.89 * h)                              # foot of the big cloud: above the hills
    t = ((y - (h - 26)) / 26).clip(0, 1)[:, None, None]
    a = a[y.clip(0, h - 1)] * (1 - t) + a[-6:].mean((0, 1)) * t
    k = ((np.arange(H) - 90) / 150).clip(0, 1)
    k = (k * k * (3 - 2 * k) * .46)[:, None, None]
    return a * (1 - k) + HAZE * k


def box(v, r):
    """Mean over the square of 2 r + 1 pixels."""
    for ax in (0, 1):
        pad = [(r + 1, r) if i == ax else (0, 0) for i in range(2)]
        s = np.cumsum(np.pad(v.astype(float), pad, "edge"), ax)
        n = s.shape[ax]
        v = (np.take(s, range(2 * r + 1, n), ax) - np.take(s, range(n - 2 * r - 1), ax)) / (2 * r + 1)
    return v


def spread(a, m, r):
    """Values of a where m is set, carried into the surroundings."""
    f = lambda v: box(box(v, r), r)
    w = f(m.astype(float))
    return np.stack([f(a[..., i] * m) for i in range(3)], -1) / np.maximum(w, 1e-5)[..., None], w


def skyline(a, name, thing):
    """Row of the farthest crest in every column: the cheapest border between light above and dark below; what
    stands in front of it (thing) has no say."""
    y0, y1, t = CREST[name]
    red = box(a[..., 0], 1)[y0:y1]
    free = 1 - thing[y0:y1].clip(0, 1)
    dark, light = ((t + 4 - red) / 30).clip(0, 1) * free, ((red - t + 4) / 30).clip(0, 1) * free
    cost = np.cumsum(dark, 0) - dark + (light.sum(0) - np.cumsum(light, 0) + light)          # border above row y
    step = np.roll(red, 2, 0) - np.roll(red, -1, 0)
    step[:2] = step[-1:] = 0
    cost = cost - (step / 40).clip(0, 1.2) * free
    n = y1 - y0
    best, back = cost[:, 0], np.zeros((n, W), int)
    move = np.abs(np.arange(n)[:, None] - np.arange(n)[None]) * .22
    for x in range(1, W):
        c = best[None] + move
        back[:, x] = c.argmin(1)
        best = cost[:, x] + c.min(1)
    row = np.zeros(W, int)
    row[-1] = best.argmin()
    for x in range(W - 1, 0, -1):
        row[x - 1] = back[row[x], x]
    row += y0
    edge = box(a[..., 0], 1)
    edge = (np.roll(edge, 2, 0) - np.roll(edge, -1, 0)) * (1 - thing.clip(0, 1))
    for line in GUIDE.get(name, ()):
        xs = np.arange(line[0], line[-2])
        ys = np.interp(xs, line[::2], line[1::2]).round().astype(int)
        gain = np.stack([edge[ys + d, xs] - abs(d) * 1.5 for d in range(-4, 5)])            # up to four rows off the guide
        best, back = gain[:, 0], []
        for i in range(1, len(xs)):
            c = best[None] - np.abs(np.arange(9)[:, None] - np.arange(9)[None]) * 9
            back.append(c.argmax(1))
            best = gain[:, i] + c.max(1)
        d = [int(best.argmax())]
        for b in reversed(back):
            d.append(int(b[d[-1]]))
        row[xs] = ys + np.array(d[::-1]) - 4
    return row


def cut_sky(im, name, new):
    """Another sky behind a painting. Returns the picture and how much of every pixel is not sky (0..1)."""
    a = arr(im)
    # The old sky has only colours between its blue and white: what green and blue belong to a red is read off it.
    top = a[:CREST[name][0] - 4].reshape(-1, 3)
    top = top[(top[:, 2] > 205) & (top[:, 2] > top[:, 0]) & (top[:, 2] >= top[:, 1])]
    bins = np.arange(40, 256, 12)
    mid = [np.median(top[np.abs(top[:, 0] - b) < 9], 0) if (np.abs(top[:, 0] - b) < 9).sum() > 60 else None for b in bins]
    known = [(b, m) for b, m in zip(bins, mid) if m is not None]
    g, b = (np.interp(a[..., 0], [k for k, _ in known], [m[i] for _, m in known]) for i in (1, 2))
    off = np.hypot(a[..., 1] - g, (a[..., 2] - b) * .8)
    crest = skyline(a, name, ((off - 14) / 16))
    above = YS < crest[None]
    sure = above & (off > 60)
    body, near = spread(a, sure, 2)                                      # colour of the thing an edge pixel belongs to
    full = np.hypot(body[..., 1] - np.interp(body[..., 0], [k for k, _ in known], [m[1] for _, m in known]),
                    (body[..., 2] - np.interp(body[..., 0], [k for k, _ in known], [m[2] for _, m in known])) * .8)
    full = np.where(near > .01, full, 70).clip(48)
    solid = ((off - 13) / (full * .8 - 13)).clip(0, 1)
    near_row = YS - crest
    # hill: read off between the light above the crest and the dark below it, so that its tree tops stay
    red, cols = a[..., 0], np.arange(W)
    up = np.stack([red[crest - d, cols] for d in range(4, 10)])           # the darkest old sky near by, not a cloud
    up = np.percentile(np.concatenate([np.roll(up, d, 1) for d in range(-7, 8)]), 12, 0)
    down = np.mean([red[crest + d, cols] for d in (2, 3, 4)], 0)
    hill = ((up - red - 7) / np.maximum(up - down - 14, 12)).clip(0, 1)
    hill = np.where(near_row > 1, 1, np.where(near_row < -4, 0, hill))
    hill[::-1] = np.minimum.accumulate(hill[::-1], 0)                    # nothing hangs above a gap
    plain_edge = ((near_row + 1.5) / 2).clip(0, 1)
    hill = np.where((up - down > 58)[None], np.maximum(hill, near_row >= 1), plain_edge)
    if name in ROPES:
        fine = Image.new("L", (W * 4, 300 * 4))
        for x0, y0, x1, y1 in ROPES[name]:
            ImageDraw.Draw(fine).line((x0 * 4 + 2, y0 * 4 + 2, x1 * 4 + 2, y1 * 4 + 2), fill=255, width=4)
        rope = np.asarray(fine.resize((W, 300), Image.Resampling.BOX)) / 255 * .5
        rope = np.pad(rope, ((0, H - 300), (0, 0)))
        solid = np.maximum(solid, rope)
    k = np.maximum(solid * (YS < crest + 1), hill)
    for line in WALLS.get(name, ()):
        m = Image.new("L", (W, H))
        ImageDraw.Draw(m).polygon(line, fill=1)
        k[np.asarray(m) > 0] = 1
    n = crest.max() + 3                                                  # what hangs in the air is a trace of the old clouds
    m = Image.fromarray(((k[:n] > .25) * 255).astype("uint8")).filter(ImageFilter.MaxFilter(5))
    ImageDraw.floodfill(m, (0, n - 1), 128)
    k[:n] *= np.asarray(m) == 128
    # at the edge the thing's own colour, without the old sky's light in it
    old, _ = spread(a, above & (off < 13), 4)
    own = (a - old * (1 - k[..., None])) / np.maximum(k, .25)[..., None]
    lo, hi = body - 26, body + 26
    own = np.where((near > .01)[..., None], np.clip(own, lo, hi), own)
    under = a[(crest + 3)[None].repeat(H, 0), XS]
    free = np.max([off[crest + d, cols] for d in range(5)], 0) < 30                                     # no chimney or tree there
    own = np.where(((near_row >= -5) & (near_row < 2) & (solid < .3) & free)[..., None], under, own)
    if name in ROPES:
        own[(rope > 0) & (k <= .5) & (rope >= k)] = (92, 112, 160)
    own = np.where(((k > .97) | (YS >= crest + 2))[..., None], a, own)
    return rgb(own * k[..., None] + new * (1 - k[..., None])), k, crest


def finish(im, k):
    out = im.convert("RGBA")
    out.putalpha(Image.fromarray(k))
    return out


def recolour(im, edge, col, contrast, soft=14):
    """The ground's light and texture in the colour of another ground."""
    a = arr(im)
    l = lum(a)
    low = places_blur(l, 40)
    depth = np.linspace(.9, 1.06, H)[:, None]
    new = np.array(col)[None, None] * depth[..., None] + ((l - low) * contrast)[..., None] * np.array((1, .95, .85))
    t = ((YS - edge) / soft).clip(0, 1)[..., None]
    return rgb(a * (1 - t) + new * t)


def places_blur(a, r):
    lo, hi = a.min(), max(a.max(), a.min() + 1e-6)
    im = Image.fromarray(((a - lo) * 255 / (hi - lo)).round().astype("uint8"))
    return np.asarray(im.filter(ImageFilter.GaussianBlur(r))).astype(float) * (hi - lo) / 255 + lo


def cloudy(cell, seed):
    return places.cloudy(W, H, cell, seed)


def scatter(im, sprites, n, y0, y1, w0, w1, seed, scaled, xs=None):
    rng = np.random.default_rng(seed)
    for y, x in sorted((y0 + (y1 - y0) * rng.random() ** 1.3, rng.random()) for _ in range(n)):
        t = (y - y0) / max(1, y1 - y0)
        s = sprites[rng.integers(len(sprites))]
        s = scaled(s, w=max(6, round((w0 + (w1 - w0) * t) * rng.uniform(.75, 1.25))))
        px = round((xs(x, t) if xs else x * W) - s.width / 2)
        # shadow from the thing's own outline, to the right
        a = np.asarray(s.getchannel("A"))
        sh = Image.fromarray(a).resize((s.width, max(1, round(s.height * .3))))
        sh = sh.transform((sh.width + sh.height, sh.height), Image.Transform.AFFINE, (1, 1, -sh.height, 0, 1, 0))
        im.paste((38, 30, 22), (px, round(y - sh.height * .95)), sh.point(lambda v: v * .45).filter(ImageFilter.GaussianBlur(1)))
        im.paste(s, (px, round(y - s.height * .95)), s)


def sea(sky, edge):
    """Open water in perspective: ripples in world coordinates, larger towards the viewer."""
    a = arr(sky)
    t = ((YS - edge + 1) / (H - edge)).clip(1e-4, 1)
    dist = 1 / (t + .035)
    u, v = (XS - W / 2) * dist * .055, dist * 26
    big, small = places.tiled(64, 81), places.tiled(32, 82)
    pick = lambda f, x, y: f[(y.astype(int)) % 512, (x.astype(int)) % 512]
    bend = pick(big, u * 7 + 90, v * 9) * 7
    wave = np.sin(v * 2.3 + bend + u * .24) * .55 + np.sin(v * 4.9 - u * .5 + bend * 1.9) * .3 + np.sin(v * 9.5 + u * 1.3 + bend * 2.7) * .2
    chop = pick(small, u * 26, v * 38) - .5
    fade = (t * 7).clip(.12, 1)
    wave = (wave + chop * .8) * fade
    deep, near = np.array((44, 92, 146.)), np.array((26, 82, 112.))
    c = deep * (1 - t[..., None] ** .6) + near * t[..., None] ** .6
    c = c + wave[..., None] * np.array((15, 25, 27.))
    crest = ((wave - .52) * 3.4).clip(0, 1) * (pick(big, u * 11, v * 13 + 40) > .52)
    c = c * (1 - crest[..., None] * .75) + np.array((206, 226, 232.)) * crest[..., None] * .75
    glit = (pick(small, u * 60, v * 90) > .86) & (wave > .1) & (np.abs(XS - 430) < 60 + 330 * t)
    c[glit] = c[glit] * .5 + np.array((226, 240, 246.)) * .5
    haze = np.exp(-(YS - edge).clip(0) / 9)[..., None] * .5
    c = c * (1 - haze) + np.array((128, 168, 206.)) * haze
    m = (YS >= edge)[..., None]
    return rgb(np.where(m, c, a))


def slopes(base, edge, rock, stones, scaled):
    """A pass: two painted rock slopes that run down to the middle, scree at their feet."""
    a = arr(base)
    tex = arr(rock.convert("RGB").resize((620, 620), LANCZOS))
    foot = np.zeros((H, W), bool)
    grey = []
    for t in stones:                            # the map stones, in the colour of this rock
        q = np.asarray(t.convert("RGBA")).astype(float)
        q[..., :3] = (lum(q[..., :3])[..., None] * np.array((.98, .86, .68))).clip(0, 255)
        grey.append(Image.fromarray(q.astype("uint8")))
    for side in (0, 1):
        x = XS if side == 0 else W - 1 - XS
        n = (cloudy(90, 21 + side) - .5) * 74 + (cloudy(22, 23 + side) - .5) * 26 + (cloudy(8, 25 + side) - .5) * 9
        crest = edge - 176 + x * .36 + n[:1].repeat(H, 0) * .9          # upper edge against the sky
        base_y = edge + 14 + (470 - x) * 1.02 + n * .5                 # where it meets the floor
        inside = (YS > crest) & (YS < base_y) & (x < 505)
        far = (x / 505).clip(0, 1)
        k = 1.0 + .5 * (1 - far)
        ty = ((YS - crest) / k * .9 + x * .32).astype(int) % 620        # strata dip towards the pass
        tx = (x / k + side * 211).astype(int) % 620
        r = tex[ty, tx]
        light = (1.06 if side == 0 else .8) + (cloudy(60, 27 + side) - .5) * .42
        light = light * (1 - .22 * np.exp(-((base_y - YS) / 26).clip(0, 9)))
        rock_c = r * light[..., None]
        blue = np.array((150, 168, 190.))
        rock_c = rock_c * (1 - .3 * far[..., None]) + blue * .3 * far[..., None]
        moss = ((cloudy(40, 29 + side) - .5) * 4 + (cloudy(7, 31 + side) - .5) * 2.2 - .3).clip(0, .62)     # scrub in the folds
        moss = (moss * (lum(rock_c) < 150) * (.55 + .45 * far))[..., None]
        rock_c = rock_c * (1 - moss) + np.array((82, 96, 48.)) * (.55 + lum(rock_c)[..., None] / 190) * moss
        foot_mix = ((YS - base_y + 30 + n * .3) / 34).clip(0, 1)[..., None]        # scree runs out into the floor
        gravel = np.array((166, 142, 106.)) * (.62 + cloudy(4, 33 + side)[..., None] * .6)
        rock_c = rock_c * (1 - foot_mix) + gravel * foot_mix
        edge_lit = inside & ~np.roll(inside, 2, 0)
        a[inside] = rock_c[inside]
        a[edge_lit] = a[edge_lit] * .5 + np.array((226, 206, 168.)) * .5
        shade = (YS >= base_y) & (YS < base_y + 26) & (x < 505) & (YS > edge + 12)
        s = ((YS - base_y) / 26)[shade][:, None]
        a[shade] = a[shade] * (.74 + .26 * s)
        foot |= inside
    im = rgb(a)
    for side in (0, 1):
        def along(t0, t, side=side):
            x = (1 - t) * 470 * (.86 + .28 * t0) + 8
            return x if side == 0 else W - x
        scatter(im, grey, 46, edge + 24, H - 6, 8, 44, 41 + side, scaled, along)
    return im, foot


def build(load, scaled, tex):
    """{name: RGBA picture}; load(name) opens art/hd/name.png, tex the ground textures."""
    pics, edges, solid = {}, {}, {}
    painted = load("bg-sky").convert("RGB")
    sky = heaven(painted)
    for name in CUT:
        im, edges[name] = field(load("bg-" + name), name)
        pics[name], solid[name], _ = cut_sky(im, name, sky)
    parts = [c.crop(c.getbbox()) for c in cells(load("features"), 4, 4)]
    stones = parts[12:]
    out = {}

    def add(name, im, edge, ground=GROUND):
        out["bg_" + name] = finish(im, classes(solid.get(name, solid["plain"]), edge, ground))
    for name in CUT:
        add(name, pics[name], edges[name], WATER if name == "river" else GROUND)
    plain, edge = pics["plain"], edges["plain"]

    rough = recolour(plain, edge, (176, 146, 103), 1.0)
    scatter(rough, stones, 46, edge + 14, 720, 14, 66, 21, scaled)
    add("rough", rough, edge)

    dune = arr(recolour(plain, edge, (214, 184, 128), .28))
    t = ((YS - edge) / (H - edge)).clip(0, 1)
    d = 1 / (t + .12)
    swell = np.sin(d * 5.2 + XS * .0045 * d + (cloudy(180, 61) - .5) * 5)
    ripple = np.sin(YS * (.9 - .5 * t) + XS * .05 + (cloudy(70, 62) - .5) * 16)
    dune += ((swell * 24 + ripple * 5 * t) * (t > 0) * (.45 + .55 * t))[..., None] * np.array((1, .95, .78))
    add("desert", rgb(dune), edge)

    a, dirt = arr(plain), arr(recolour(plain, 0, (186, 170, 141), .55))
    wob = (cloudy(46, 31) - .5) * 34
    band = lambda y0, y1, s0, s1: ((YS - y0 + wob) / s0).clip(0, 1) * ((y1 + wob - YS) / s1).clip(0, 1)
    for rut in (508, 540, 594, 640):
        dirt -= (np.exp(-((YS - rut - wob * .25) / 4) ** 2) * 26)[..., None]
    k = band(452, 668, 16, 24)[..., None]
    add("road", rgb(a * (1 - k) + dirt * k), edge)

    slab = arr(pics["port"])[H - 150:, :]                                 # concrete of the quay
    slab = np.asarray(rgb(slab).resize((W, 170), LANCZOS)).astype(float) * .55 + 88
    bahn = a.copy()
    for y0, y1 in ((456, 536), (572, 690)):
        piece = np.asarray(rgb(slab).resize((W, y1 - y0), LANCZOS)).astype(float)
        bahn[y0:y1] = piece
        for y, w in ((y0, 3), (y1 - 3, 4)):
            bahn[y:y + w] = (232, 228, 214)
        bahn[y1:y1 + 6] *= .72
        for x in range(-600, W + 600, round((y1 - y0) * 1.5)):           # slab joints lean with the perspective
            for y in range(y0, y1):
                X = round(640 + (x - 640) * (.8 + .2 * (y - y0) / (y1 - y0)))
                if 0 <= X < W:
                    bahn[y, X:X + 2] *= .78
    add("autobahn", rgb(bahn), edge)

    rail = plain.copy()
    r = arr(rail)
    for y, s in ((452, 1.0), (606, 1.75)):                               # two tracks, as in the original
        bed = ((YS - y + 24 * s + wob * .2) / 7).clip(0, 1) * ((y + 22 * s + wob * .2 - YS) / 7).clip(0, 1)
        gravel = np.array((146, 134, 120.)) + ((cloudy(5, 71) - .5) * 80 + np.random.default_rng(3).normal(0, 13, (H, W)))[..., None]
        r = r * (1 - bed[..., None]) + gravel * bed[..., None]
        step = 21 * s
        lean = (XS - 640) * (1 + (YS - y) * .0012)
        tie = ((lean % step) < step * .42) & (np.abs(YS - y) < 14 * s)
        r[tie] = np.array((92, 68, 48.)) + (cloudy(6, 72)[tie][:, None] - .5) * 46
        r[tie & (YS - y > 14 * s - 3)] *= .55
        for dy in (-8 * s, 7 * s):
            h = 2.4 * s
            top = (YS >= y + dy - h) & (YS < y + dy - h * .3)
            web = (YS >= y + dy - h * .3) & (YS < y + dy + h * .7)
            low = (YS >= y + dy + h * .7) & (YS < y + dy + h * 1.6)
            r[top] = (206, 212, 218)
            r[web] = (96, 80, 70)
            r[low] *= .55
    add("rail", rgb(r), edge)

    e = edges["river"]
    level = round(edge * .905)                                           # horizon of the open sea
    water = sea(rgb(sky), level)
    k = np.full((H, W), SKY, "uint8")
    k[level:] = WATER
    out["bg_sea"] = finish(water, k)

    deck = arr(pics["port"])[edges["port"] + 6:]
    deck = np.asarray(rgb(deck * .5 + lum(deck)[..., None] * .5 + 6).resize((W, H - e - 26), LANCZOS)).astype(float)
    for name, back, ed in (("bridge", pics["river"], e), ("seabridge", water, e)):
        b = arr(back)
        b[ed + 26:] = deck
        for x0 in range(-40, W, 64):                                      # stone parapet on the far side
            b[ed + 2:ed + 26, max(0, x0):x0 + 14] = (178, 170, 152)
            b[ed + 2:ed + 26, max(0, x0 + 14):x0 + 17] = (104, 98, 88)
        b[ed + 10:ed + 22] = np.where(((XS[:12] + 40) % 64 < 17)[..., None], b[ed + 10:ed + 22], np.array((150, 144, 130.)))
        b[ed:ed + 5] = (206, 198, 178)
        b[ed + 5:ed + 7] = (112, 106, 96)
        b[ed + 26:ed + 33] *= .66
        im = rgb(b)
        k = classes(solid["river"], ed) if name == "bridge" else np.where(YS < level, SKY, WATER).astype("uint8")
        k[ed:] = GROUND
        out["bg_" + name] = finish(im, k)

    # Open sky for air battles: the whole picture.
    out["bg_sky"] = finish(painted.resize((W, H), LANCZOS), np.full((H, W), SKY, "uint8"))

    m = recolour(plain, edge, (178, 154, 116), .85)
    scatter(m, stones, 20, edge + 10, 720, 8, 34, 26, scaled)
    m, foot = slopes(m, edge, load("mountain"), stones, scaled)
    k = classes(solid["plain"], edge)
    k[foot] = FAR
    out["bg_mountain"] = finish(m, k)

    # Bushes at the lower edge of the forest cover the nearest rank's wheels.
    strip = pics["forest"].crop((0, 660, W, H))
    a = arr(strip)
    green = (a[..., 1] > a[..., 0] * 1.14) & (a[..., 1] > a[..., 2] * 1.23) & (a.sum(-1) < 330)
    strip.putalpha(Image.fromarray((green * 255).astype("uint8")).filter(ImageFilter.MedianFilter(5)).filter(ImageFilter.GaussianBlur(.8)))
    out["fg_forest"] = strip
    return out


def cells(im, cols, rows):
    w, h = im.width // cols, im.height // rows
    return [im.crop((x * w, y * h, (x + 1) * w, (y + 1) * h)) for y in range(rows) for x in range(cols)]
