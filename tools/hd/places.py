"""Buildings, ground textures and snow for the HD map (docs/notes/hd-art.md, "Terrain").

Drawn here, seen from the same height as the painted town in art/hd/objects.png, light from the
upper left. Everything is drawn four times too large and scaled down by build_art.py.
"""
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

K = 4                                           # drawing scale
RNG = np.random.default_rng(23)


class Plan:
    """Small oblique drawing: x to the right, y down the picture, heights upwards."""

    def __init__(self, w, h):
        self.im = Image.new("RGBA", (w * K, h * K))
        self.d = ImageDraw.Draw(self.im)

    def poly(self, pts, col, edge=None, width=1):
        p = [(x * K, y * K) for x, y in pts]
        self.d.polygon(p, fill=col)
        if edge:
            self.d.line(p + p[:1], fill=edge, width=round(width * K), joint="curve")

    def line(self, pts, col, width=1.0):
        self.d.line([(x * K, y * K) for x, y in pts], fill=col, width=max(1, round(width * K)), joint="curve")

    def disc(self, x, y, rx, ry, col, edge=None):
        self.d.ellipse(((x - rx) * K, (y - ry) * K, (x + rx) * K, (y + ry) * K), fill=col, outline=edge, width=K)

    def house(self, x, y, w, depth, h, roof, wall, ridge=True):
        """Front wall h high on the ground line y, roof going back `depth`."""
        dark = tuple(int(c * .45) for c in roof)
        self.poly([(x, y - h), (x + w, y - h), (x + w, y), (x, y)], wall, dark, .5)
        back = y - h - depth
        if ridge:
            mid = y - h - depth * .55
            self.poly([(x - .6, y - h), (x + w + .6, y - h), (x + w - .8, mid), (x + .8, mid)], tuple(int(c * .82) for c in roof), dark, .5)
            self.poly([(x + .8, mid), (x + w - .8, mid), (x + w - .2, back), (x + .2, back)], tuple(min(255, int(c * 1.14)) for c in roof), dark, .5)
        else:
            self.poly([(x, back), (x + w, back), (x + w, y - h), (x, y - h)], roof, dark, .5)
        for i in range(int(w // 3)):
            self.poly([(x + 1 + i * 3, y - h * .75), (x + 2.2 + i * 3, y - h * .75), (x + 2.2 + i * 3, y - h * .35), (x + 1 + i * 3, y - h * .35)], (42, 40, 38))

    def grain(self, amount=9, seed=1):
        a = np.asarray(self.im).astype(float)
        n = np.random.default_rng(seed).normal(0, 1, (self.im.height // 2 + 1, self.im.width // 2 + 1))
        n = np.kron(n, np.ones((2, 2)))[:a.shape[0], :a.shape[1]]
        a[..., :3] += n[..., None] * amount
        return Image.fromarray(a.clip(0, 255).astype("uint8"))


def hangar(ruin=False):
    p = Plan(76, 34)
    for i, x in enumerate((2, 21, 40)):         # three round-roofed hangars
        for s in range(9):                      # roof from the back to the front
            y = 8 + s * 1.05
            col = (112 + s * 5, 122 + s * 5, 104 + s * 4)
            arch = [(x + 9 - 9 * np.cos(t), y + 9 - 8.5 * np.sin(t)) for t in np.linspace(0, np.pi, 14)]
            p.poly(arch, col, tuple(int(c * .6) for c in col), .25)
        arch = [(x + 9 - 9 * np.cos(t), 27 - 8.5 * np.sin(t)) for t in np.linspace(0, np.pi, 16)]
        p.poly(arch, (150, 154, 140), (44, 46, 40), .7)
        p.poly([(x + 3, 27), (x + 3, 21.2), (x + 15, 21.2), (x + 15, 27)], (34, 36, 38), (70, 72, 66), .5)
        p.line([(x + 9, 21.2), (x + 9, 27)], (84, 86, 80), .5)
    p.house(62, 27, 10, 6, 7, (150, 120, 96), (206, 198, 178), False)       # control tower
    p.poly([(63, 14), (71, 14), (71, 10), (63, 10)], (178, 212, 224), (40, 44, 48), .7)
    p.poly([(62.4, 10), (71.6, 10), (70.6, 7.6), (63.4, 7.6)], (196, 190, 172), (60, 58, 50), .5)
    im = p.grain()
    return wreck(im, 5) if ruin else im


def port(ruin=False):
    p = Plan(94, 70)
    stone, lit, dark = (164, 158, 144), (204, 198, 182), (82, 78, 70)
    quay = [(3, 12), (20, 5), (90, 5), (92, 24), (4, 27)]
    p.poly([(x, y + 4) for x, y in quay], (70, 68, 64))
    p.poly(quay, stone, dark, .8)
    p.line([(4, 26), (92, 23)], lit, .9)
    for x, long in ((12, 58), (38, 64), (64, 56)):                          # piers
        p.poly([(x, 27), (x + 11, 26), (x + 11, long + 4), (x, long + 4)], (66, 64, 60))
        p.poly([(x, 24), (x + 11, 23), (x + 11, long), (x, long)], stone, dark, .7)
        p.line([(x + .8, 25), (x + .8, long - .6)], lit, .8)
        for y in range(29, long - 2, 5):
            p.disc(x + 9.6, y, .7, .6, (50, 48, 44))
        p.line([(x + 4, 25), (x + 4, long - 2)], (112, 106, 96), .4)
        p.line([(x + 6, 25), (x + 6, long - 2)], (112, 106, 96), .4)
    for x, w, c in ((8, 17, (158, 84, 62)), (28, 20, (128, 122, 116)), (52, 17, (150, 80, 58))):
        p.house(x + 2, 21, w - 2, 8, 6, c, (190, 172, 146))
    for x in (46, 20):                                                      # cranes
        p.line([(x, 34), (x + 3, 20), (x + 6, 34)], (58, 62, 66), .9)
        p.line([(x + 3, 21), (x + 17, 14)], (88, 92, 94), 1.1)
        p.line([(x + 3, 21), (x - 3, 24)], (88, 92, 94), 1.0)
        p.line([(x + 16, 14.5), (x + 16, 27)], (40, 42, 44), .35)
    for x, y, n in ((27, 34, 24), (54, 38, 22), (79, 32, 24)):               # ships at the piers
        hull = [(x, y), (x + 3.4, y - 4), (x + 6.8, y), (x + 6.8, y + n - 3), (x + 5, y + n), (x + 1.8, y + n), (x, y + n - 3)]
        p.poly([(a + 1, b + 1.4) for a, b in hull], (28, 44, 58))
        p.poly(hull, (74, 82, 92), (26, 30, 36), .7)
        p.poly([(x + 1.4, y + 1), (x + 5.4, y + 1), (x + 5.4, y + n - 4), (x + 1.4, y + n - 4)], (146, 118, 86))
        p.poly([(x + 1.6, y + n * .45), (x + 5.2, y + n * .45), (x + 5.2, y + n * .72), (x + 1.6, y + n * .72)], (214, 214, 206), (60, 62, 66), .4)
        p.disc(x + 3.4, y + n * .56, 1.1, .9, (164, 62, 44), (40, 26, 24))
    im = p.grain()
    return wreck(im, 9) if ruin else im


def fort():
    p = Plan(90, 66)
    ring = [(8, 30), (18, 14), (36, 8), (56, 8), (74, 16), (83, 32), (76, 50), (56, 60), (34, 60), (14, 50)]
    p.poly(ring, (124, 108, 72))
    p.line(ring + ring[:2], (92, 76, 50), 6)
    p.line(ring + ring[:2], (54, 42, 30), 3.2)                              # trench with traverses
    for (x0, y0), (x1, y1) in zip(ring, ring[1:] + ring[:1]):
        mx, my = (x0 + x1) / 2, (y0 + y1) / 2
        p.line([(mx, my), (mx + (45 - mx) * .16, my + (34 - my) * .16)], (54, 42, 30), 2)
    p.line([(x + 1, y - 1.4) for x, y in ring + ring[:1]], (168, 148, 104), .8)
    for x, y, w in ((14, 40, 20), (34, 28, 24), (58, 42, 20), (36, 54, 20)):  # concrete works
        p.poly([(x - 2, y + 2), (x + w + 3, y + 2), (x + w + 1, y - 9), (x, y - 9)], (96, 84, 56))
        p.poly([(x, y - 6), (x + w, y - 6), (x + w - 2.4, y - 13), (x + 2.4, y - 13)], (192, 190, 178), (70, 70, 64), .6)
        p.poly([(x, y - 6), (x + w, y - 6), (x + w, y), (x, y)], (146, 144, 134), (60, 60, 54), .6)
        p.poly([(x + 3, y - 4), (x + w - 3, y - 4), (x + w - 3, y - 2.2), (x + 3, y - 2.2)], (22, 22, 22))
        p.disc(x + w * .62, y - 9.6, 2.6, 1.8, (124, 126, 120), (56, 56, 52))
        p.line([(x + w * .62, y - 9.8), (x + w * .62 - 6.5, y - 11)], (46, 48, 48), 1.0)
    for i in range(18):                                                     # wire
        a = i / 18 * 2 * np.pi
        x, y = 45 + 43 * np.cos(a), 34 + 31 * np.sin(a)
        p.line([(x - 1.6, y - 1.6), (x + 1.6, y + 1.2)], (70, 66, 60), .5)
        p.line([(x + 1.6, y - 1.6), (x - 1.6, y + 1.2)], (70, 66, 60), .5)
    return p.grain()


def crater(seed):
    p = Plan(26, 18)
    r = np.random.default_rng(seed)
    ang = np.linspace(0, 2 * np.pi, 18, endpoint=False)
    rim = 1 + r.uniform(-.16, .16, 18)
    ring = lambda k, dy=0: [(13 + 11 * k * m * np.cos(a), 9 + dy + 7 * k * m * np.sin(a)) for a, m in zip(ang, rim)]
    p.poly(ring(1), (138, 112, 78))
    p.poly(ring(.8, .2), (176, 148, 108))
    p.poly(ring(.66, .3), (74, 56, 40))
    p.poly(ring(.46, 1.1), (44, 34, 28))
    for i in range(16):
        a, k = r.uniform(0, 2 * np.pi), r.uniform(.7, 1.1)
        p.disc(13 + 11 * k * np.cos(a), 9 + 7 * k * np.sin(a), .8, .6, (108, 86, 60))
    return p.grain(seed=seed)


def bush(seed):
    p = Plan(24, 20)
    r = np.random.default_rng(seed)
    for i in range(26):
        t = i / 26
        x, y = 12 + r.uniform(-8, 8) * (1 - t * .4), 15 - t * 9 + r.uniform(-2, 2)
        g = 58 + t * 86 + r.uniform(-12, 12)
        p.disc(x, y, 3.4 - t, 2.7 - t * .7, (int(g * .62), int(g), int(g * .3)))
    return p.grain(12, seed)


def reed(seed):
    p = Plan(20, 18)
    r = np.random.default_rng(seed)
    for i in range(22):
        x = 10 + r.uniform(-7, 7)
        top = r.uniform(7, 14)
        g = r.uniform(.8, 1.25)
        p.line([(x, 17), (x + r.uniform(-2.5, 2.5), 17 - top)], (int(132 * g), int(140 * g), int(62 * g)), .8)
    return p.im


def helmet(man):
    """Map symbol of infantry: the painted soldier's head-dress alone. In every column it ends at the
    dark outline of its lower edge."""
    a = np.asarray(man.convert("RGBA")).copy()
    lum = a[..., :3] @ np.array((.3, .59, .11))
    solid = a[..., 3] > 120
    top = int(np.nonzero(solid.any(1))[0][0])
    head = solid[top:top + 18]
    xs = np.nonzero(head.any(0))[0]
    x0, x1 = xs[0] - 26, xs[-1] + 27
    first, last = {}, {}
    for x in range(max(0, x0), min(a.shape[1], x1)):
        ys = np.nonzero(solid[top:top + 62, x])[0]
        if not len(ys) or ys[0] > 46:
            continue
        first[x] = y = top + int(ys[0])
        inside = 0
        while y < top + 62 and solid[y, x]:
            if lum[y, x] >= 46:
                inside += 1
            elif inside > 3 and (lum[y:y + 2, x] < 46).all():
                last[x] = y + 2
                break
            y += 1
    keep = np.zeros_like(solid)
    middle = int(np.median(xs))
    for way in (1, -1):                         # from the middle outwards until the brim ends
        x = middle if way > 0 else middle - 1
        while x in first:
            near = [last[i] for i in range(x - 5, x + 6) if i in last]
            if not near or abs(first[x] - first.get(x - way, first[x])) > 12:
                break
            keep[first[x]:int(np.median(near)), x] = True
            x += way
    a[~keep, 3] = 0
    im = Image.fromarray(a)
    return im.crop(im.getbbox())


def cloudy(w, h, cell, seed):
    r = np.random.default_rng(seed)
    g = Image.fromarray(r.random((h // cell + 3, w // cell + 3)).astype("float32"))
    return np.asarray(g.resize(((w // cell + 3) * cell, (h // cell + 3) * cell), Image.Resampling.BICUBIC))[:h, :w]


def wreck(im, seed):
    """Burnt out: roofs broken open, walls sooty, rubble at the foot."""
    a = np.asarray(im.convert("RGBA")).astype(float)
    h, w = a.shape[:2]
    unit = max(4, w // 34)
    holes = cloudy(w, h, unit * 2, seed)
    fine = cloudy(w, h, unit, seed + 1)
    grey = a[..., :3] @ np.array((.3, .59, .11))
    a[..., :3] = a[..., :3] * .35 + grey[..., None] * .42 + 8
    solid = a[..., 3] > 120
    broken = solid & (holes > .56)
    a[broken, :3] = np.stack([30 + fine[broken] * 34, 26 + fine[broken] * 28, 24 + fine[broken] * 24], -1)
    rim = solid & (holes > .52) & ~broken
    a[rim, :3] = np.array((150, 136, 118)) * (.7 + fine[rim, None] * .5)
    gone = np.zeros((h, w), bool)               # the skyline is no longer straight
    first = np.where(solid.any(0), solid.argmax(0), h)
    bite = (cloudy(w, 4, unit * 2, seed + 2)[0] * unit * 3).astype(int)
    for x in range(w):
        gone[first[x]:first[x] + bite[x], x] = True
    a[gone, 3] = 0
    r = np.random.default_rng(seed + 3)
    im = Image.fromarray(a.clip(0, 255).astype("uint8"))
    d = ImageDraw.Draw(im)
    for _ in range(90):
        x, y = r.uniform(.05, .95) * w, r.uniform(.35, .97) * h
        if a[int(y), int(x), 3] < 100:
            continue
        s, g = r.uniform(.4, 1.1) * unit * .5, r.uniform(.6, 1.2)
        d.rectangle((x - s, y - s * .7, x + s, y + s * .7), fill=tuple(int(c * g) for c in (138, 122, 104)))
    return im


def snowy(im, amount=.8, seed=3, top=.16):
    """Snow where it would lie: on bright, upward faces and along the upper edge of every column."""
    a = np.asarray(im.convert("RGBA")).astype(float)
    h, w = a.shape[:2]
    lum = a[..., :3] @ np.array((.3, .59, .11))
    solid = a[..., 3] > 100
    if not solid.any():
        return im
    lo, hi = np.percentile(lum[solid], (35, 88))
    t = ((lum - lo) / max(1, hi - lo)).clip(0, 1)
    first = np.where(solid.any(0), solid.argmax(0), h)
    depth = np.arange(h)[:, None] - first[None]
    t = np.maximum(t * .92, (1 - depth / max(2, h * top)).clip(0, 1) * (depth >= 0))
    n = cloudy(w, h, max(3, w // 12), seed)
    t = (t * (.72 + n * .6) * amount).clip(0, .94)[..., None]
    white = np.array((236, 241, 249)) * (.82 + .18 * (lum / max(1, lum[solid].max())).clip(0, 1))[..., None]
    a[..., :3] = a[..., :3] * (1 - t) + white * t
    return Image.fromarray(a.clip(0, 255).astype("uint8"))


# ---- ground textures, 512x512, meeting at their edges ----

def tiled(cell, seed, stretch=1, size=512):
    """Periodic value noise 0-1."""
    r = np.random.default_rng(seed)
    nx, ny = size // cell, max(1, size // max(1, cell // stretch))
    g = r.random((ny, nx))
    x, y = np.arange(size) / size * nx, np.arange(size) / size * ny
    xi, yi = x.astype(int), y.astype(int)
    fx, fy = x - xi, y - yi
    fx, fy = fx * fx * (3 - 2 * fx), fy * fy * (3 - 2 * fy)
    a, b = g[yi % ny][:, xi % nx], g[yi % ny][:, (xi + 1) % nx]
    c, d = g[(yi + 1) % ny][:, xi % nx], g[(yi + 1) % ny][:, (xi + 1) % nx]
    fx, fy = fx[None], fy[:, None]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def grain(seed, blur=.7, size=512):
    n = np.random.default_rng(seed).normal(0, 1, (size, size))
    im = Image.fromarray(np.tile((n * 32 + 128).clip(0, 255).astype("uint8"), (2, 2))).filter(ImageFilter.GaussianBlur(blur))
    a = np.asarray(im).astype(float)[size // 2:size // 2 + size, size // 2:size // 2 + size]
    a = np.roll(a, (size // 2, size // 2), (0, 1))
    return (a - a.mean()) / a.std()


def textures():
    out = {}

    def add(name, base, *layers):
        a = np.array(base, float)[None, None].repeat(512, 0).repeat(512, 1)
        for field, col in layers:
            a += field[..., None] * np.array(col, float)
        out[name] = Image.fromarray(a.clip(0, 255).astype("uint8"))
    n = lambda cell, seed, stretch=1: tiled(cell, seed, stretch) - .5
    add("tex_mud", (118, 88, 56), (n(32, 1), (46, 36, 24)), (n(8, 2, 2), (34, 28, 20)), (grain(3), (9, 8, 6)))
    add("tex_snow", (232, 237, 245), (n(64, 4), (14, 12, 8)), (n(16, 5, 2), (16, 13, 7)), (grain(6), (4, 4, 3)))
    add("tex_sand", (216, 186, 128), (n(32, 7), (20, 18, 16)), (n(8, 8, 2), (16, 15, 12)), (grain(9), (8, 8, 6)))
    x, y = np.meshgrid(np.arange(512), np.arange(512))
    turn = 2 * np.pi / 512
    bend = (tiled(64, 10) - .5) * 5 + (tiled(32, 11) - .5) * 2.4            # rippled lines, no patches
    waves = np.sin(turn * (y * 46 + x * 3) + bend * 2.2) * .5 + np.sin(turn * (y * 27 - x * 5) + bend * 3) * .5
    crest = ((waves - .55) / .45).clip(0, 1) * (tiled(32, 12) * 1.6 - .5).clip(0, 1)
    add("tex_water", (58, 108, 150), (waves, (7, 10, 11)), (n(64, 13), (16, 22, 24)), (crest, (58, 60, 56)), (grain(14), (3, 4, 4)))
    crack = np.minimum(np.abs(tiled(64, 15) - .5), np.abs(tiled(32, 16) - .5) * 1.6)
    add("tex_ice", (186, 208, 222), (n(64, 17), (22, 18, 14)), ((1 - crack / .012).clip(0, 1), (-52, -40, -30)), (n(16, 18), (14, 12, 10)), (grain(19), (3, 3, 3)))
    add("tex_stone", (176, 172, 162), (n(16, 20), (22, 22, 22)), (grain(21), (9, 9, 9)))
    return out
