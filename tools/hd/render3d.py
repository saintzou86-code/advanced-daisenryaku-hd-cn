"""A small renderer for things built from solids (docs/notes/hd-art.md, "Ships"): triangles, one sun with shadows, light
of the sky with dark corners, paint that is computed at the place on the thing. NumPy only.

A Model is built in metres: x ahead, y to port, z up, the water at z = 0. A View puts it on the screen as a pinhole camera
looks at it that is not tilted, so upright things stay upright and the horizon is a straight row.
"""
import numpy as np

SUN = np.array((-.56, .50, .74))                # from the upper left, a little from behind the viewer: right, to the viewer, up
SUN = SUN / np.linalg.norm(SUN)


def noise3(p, cell, seed):
    """Smooth noise 0-1 at points (n, 3)."""
    q = p / cell + 1000
    i = np.floor(q).astype(np.int64)
    f = q - i
    f = f * f * (3 - 2 * f)
    out = 0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                h = (i[:, 0] + dx) * 374761393 + (i[:, 1] + dy) * 668265263 + (i[:, 2] + dz) * 2147483647 + seed * 1274126177
                h = (h ^ (h >> 13)) * 1274126177 & 0xFFFFFFFF
                h = ((h ^ (h >> 16)) & 0xFFFF) / 65535
                out = out + h * np.abs(1 - dx - f[:, 0]) * np.abs(1 - dy - f[:, 1]) * np.abs(1 - dz - f[:, 2])
    return out


class Model:
    """Solids as triangles. Every solid is a part: its material and the row of windows it carries."""

    def __init__(self):
        self.v, self.n, self.part, self.parts, self.at = [], [], [], [], np.eye(4)

    def new_part(self, mat, windows=None):
        self.parts.append((mat, windows))
        return len(self.parts) - 1

    def tris(self, v, n, part):
        """v, n: (k, 3, 3); n None = flat."""
        v = np.asarray(v, float).reshape(-1, 3, 3)
        if n is None:
            f = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0])
            f /= np.maximum(np.linalg.norm(f, axis=1), 1e-9)[:, None]
            n = np.repeat(f[:, None], 3, 1)
        m = self.at
        v = v @ m[:3, :3].T + m[:3, 3]
        n = np.asarray(n, float).reshape(-1, 3, 3) @ m[:3, :3].T
        self.v.append(v)
        self.n.append(n)
        self.part.append(np.full(len(v), part))

    def placed(self, x=0, y=0, z=0, turn=0):
        """What follows stands at (x, y, z), turned by degrees to port. Returns the frame before."""
        old, t = self.at, np.radians(turn)
        m = np.eye(4)
        m[:2, :2] = (np.cos(t), -np.sin(t)), (np.sin(t), np.cos(t))
        m[:3, 3] = x, y, z
        self.at = old @ m
        return old

    # ---- solids ----

    def grid(self, p, part, smooth=True, flip=False):
        """A net of points (a, b, 3)."""
        p = np.asarray(p, float)
        du, dv = np.gradient(p, axis=0), np.gradient(p, axis=1)
        n = np.cross(du, dv)
        n /= np.maximum(np.linalg.norm(n, axis=2), 1e-9)[..., None]
        if flip:
            n = -n
        a, b, c, d = (p[:-1, :-1], p[1:, :-1], p[1:, 1:], p[:-1, 1:])
        na, nb, nc, nd = (n[:-1, :-1], n[1:, :-1], n[1:, 1:], n[:-1, 1:])
        v = np.concatenate([np.stack([a, b, c], 2).reshape(-1, 3, 3), np.stack([a, c, d], 2).reshape(-1, 3, 3)])
        m = np.concatenate([np.stack([na, nb, nc], 2).reshape(-1, 3, 3), np.stack([na, nc, nd], 2).reshape(-1, 3, 3)])
        if not smooth:
            m = np.cross(v[:, 1] - v[:, 0], v[:, 2] - v[:, 0]) * (-1 if flip else 1)
            m = np.repeat((m / np.maximum(np.linalg.norm(m, axis=1), 1e-9)[:, None])[:, None], 3, 1)
        self.tris(v, m, part)

    def prism(self, outline, z0, z1, mat, k=1.0, top=None, windows=None, shift=0.0, roof=True):
        """An upright block on a convex outline (x, y); k: size of the top against the foot, shift: the top further ahead."""
        o = np.asarray(outline, float)
        if np.sum(o[:, 0] * np.roll(o[:, 1], -1) - np.roll(o[:, 0], -1) * o[:, 1]) < 0:
            o = o[::-1]
        c = (o.min(0) + o.max(0)) / 2
        u = c + (o - c) * k + (shift, 0)
        a, b = np.column_stack([o, np.full(len(o), z0)]), np.column_stack([u, np.full(len(o), z1)])
        a2, b2 = np.roll(a, -1, 0), np.roll(b, -1, 0)
        side = self.new_part(mat, windows)
        self.tris(np.concatenate([np.stack([a, a2, b2], 1), np.stack([a, b2, b], 1)]), None, side)
        if roof:
            m = b.mean(0)
            self.tris(np.stack([np.repeat(m[None], len(b), 0), b, b2], 1), None, self.new_part(top or mat))

    def box(self, x0, x1, y0, y1, z0, z1, mat, **kw):
        self.prism([(x0, y0), (x1, y0), (x1, y1), (x0, y1)], z0, z1, mat, **kw)

    def house(self, x0, x1, half, z0, z1, mat, nose=.35, tail=.1, **kw):
        """A deckhouse with cut corners, `half` wide to each side; nose, tail: how much of the width the front and the back lose."""
        d, e = nose * half, tail * half
        self.prism([(x1 - d * 1.2, half), (x1, half - d), (x1, d - half), (x1 - d * 1.2, -half), (x0 + e, -half), (x0, e - half), (x0, half - e), (x0 + e, half)],
                   z0, z1, mat, **kw)

    def round(self, x0, x1, half, z0, z1, mat, n=10, **kw):
        """A deckhouse with a round front."""
        t = np.linspace(-np.pi / 2, np.pi / 2, n)
        pts = [(x1 - half + half * np.cos(a), half * np.sin(a)) for a in t]
        self.prism([*pts, (x0, half), (x0, -half)], z0, z1, mat, **kw)

    def cyl(self, x, y, z0, z1, r0, mat, r1=None, n=20, lean=0.0, squeeze=1.0, top=None, cap=True):
        """An upright tube; lean: the top so much further aft, squeeze: width across against length."""
        r1 = r0 if r1 is None else r1
        t = np.linspace(0, 2 * np.pi, n + 1)
        c, s = np.cos(t), np.sin(t)
        a = np.stack([x + r0 * c, y + r0 * s * squeeze, np.full(n + 1, z0)], 1)
        b = np.stack([x - lean + r1 * c, y + r1 * s * squeeze, np.full(n + 1, z1)], 1)
        nn = np.stack([c, s / squeeze, np.full(n + 1, (r0 - r1) / max(z1 - z0, .01))], 1)
        nn /= np.linalg.norm(nn, axis=1)[:, None]
        v = np.concatenate([np.stack([a[:-1], a[1:], b[1:]], 1), np.stack([a[:-1], b[1:], b[:-1]], 1)])
        m = np.concatenate([np.stack([nn[:-1], nn[1:], nn[1:]], 1), np.stack([nn[:-1], nn[1:], nn[:-1]], 1)])
        self.tris(v, m, self.new_part(mat))
        if cap:
            mid = np.array((x - lean, y, z1))
            self.tris(np.stack([np.repeat(mid[None], n, 0), b[:-1], b[1:]], 1), None, self.new_part(top or mat))

    def tube(self, p, q, r0, mat, r1=None, n=10, cap=True):
        """A round bar from p to q."""
        p, q = np.asarray(p, float), np.asarray(q, float)
        r1 = r0 if r1 is None else r1
        d = (q - p) / np.linalg.norm(q - p)
        u = np.cross(d, (0, 0, 1) if abs(d[2]) < .9 else (1, 0, 0))
        u /= np.linalg.norm(u)
        w = np.cross(d, u)
        t = np.linspace(0, 2 * np.pi, n + 1)
        m = np.cos(t)[:, None] * u + np.sin(t)[:, None] * w
        a, b = p + m * r0, q + m * r1
        part = self.new_part(mat)
        self.tris(np.concatenate([np.stack([a[:-1], a[1:], b[1:]], 1), np.stack([a[:-1], b[1:], b[:-1]], 1)]),
                  np.concatenate([np.stack([m[:-1], m[1:], m[1:]], 1), np.stack([m[:-1], m[1:], m[:-1]], 1)]), part)
        if cap:
            self.tris(np.stack([np.repeat(q[None], n, 0), b[:-1], b[1:]], 1), np.broadcast_to(d, (n, 3, 3)), part)

    def ball(self, x, y, z, r, mat, squash=1.0, n=14):
        a, b = np.meshgrid(np.linspace(0, 2 * np.pi, n + 1), np.linspace(-np.pi / 2, np.pi / 2, n // 2 + 1), indexing="ij")
        d = np.stack([np.cos(a) * np.cos(b), np.sin(a) * np.cos(b), np.sin(b)], -1)
        p = d * (r, r, r * squash) + (x, y, z)
        v = [p[:-1, :-1], p[1:, :-1], p[1:, 1:], p[:-1, 1:]]
        m = [d[:-1, :-1], d[1:, :-1], d[1:, 1:], d[:-1, 1:]]
        self.tris(np.concatenate([np.stack([v[0], v[1], v[2]], 2).reshape(-1, 3, 3), np.stack([v[0], v[2], v[3]], 2).reshape(-1, 3, 3)]),
                  np.concatenate([np.stack([m[0], m[1], m[2]], 2).reshape(-1, 3, 3), np.stack([m[0], m[2], m[3]], 2).reshape(-1, 3, 3)]), self.new_part(mat))

    def merged(self):
        return np.concatenate(self.v), np.concatenate(self.n), np.concatenate(self.part)


class View:
    """Pinhole camera, upright; world places are right, towards the viewer, up."""

    def __init__(self, place, stem, side, width, horizon):
        """place: (x, y, pixels per metre) of the stem at the water, degrees the bow is turned to the viewer from side on (0 = it
        points to the left), focal length in pixels, column of the vanishing point; side 1 = the mirrored place."""
        x, y, scale, turn, focus, centre = place
        heading = turn
        if side:
            x, centre, heading = width - x, width - centre, 180 - turn
        t = np.radians(heading)
        ahead = np.array((-np.cos(t), np.sin(t)))               # right, towards the viewer
        self.f, self.cx, self.hy, self.high = focus, centre, horizon, (y - horizon) / scale     # high: camera above the water
        self.x0, self.dist = (x - centre) / scale - ahead[0] * stem, focus / scale + ahead[1] * stem
        self.turn = np.array([[ahead[0], ahead[1], 0], [ahead[1], -ahead[0], 0], [0, 0, 1.]])    # rows: ahead, port, up
        self.enemy = turn - 180 if side else 180 - turn         # direction to the other side of the field, degrees from ahead

    def world(self, p):
        """From the thing's metres to the world's, whose origin is on the water below the camera."""
        return p @ self.turn + np.array((self.x0, -self.dist, 0))

    def screen(self, w):
        d = -w[..., 1]
        return self.cx + self.f * w[..., 0] / d, self.hy + self.f * (self.high - w[..., 2]) / d, d

    def point(self, p):
        x, y, _ = self.screen(self.world(np.asarray(p, float)[None]))
        return float(x[0]), float(y[0])

    def size(self, p):
        """Pixels per metre at a place on the thing."""
        return float(self.f / -self.world(np.asarray(p, float)[None])[0, 1])

    def back(self, w):
        """World -> thing."""
        return (w - np.array((self.x0, -self.dist, 0))) @ self.turn.T


def raster(X, Y, D, w, h, only=None):
    """Nearest triangle in every pixel; X, Y, D: (n, 3) screen places and distances. Returns 1/distance and the triangle, -1 = none."""
    q = 1 / D
    near, who = np.zeros((h, w), "float32"), np.full((h, w), -1, "int32")
    x0, x1 = np.ceil(X.min(1) - .5).astype(int).clip(0), np.floor(X.max(1) - .5).astype(int).clip(None, w - 1)
    y0, y1 = np.ceil(Y.min(1) - .5).astype(int).clip(0), np.floor(Y.max(1) - .5).astype(int).clip(None, h - 1)
    area = (X[:, 1] - X[:, 0]) * (Y[:, 2] - Y[:, 0]) - (X[:, 2] - X[:, 0]) * (Y[:, 1] - Y[:, 0])
    use = (x1 >= x0) & (y1 >= y0) & (np.abs(area) > 1e-6) & (D.min(1) > .5)
    if only is not None:
        use &= only
    for i in np.nonzero(use)[0]:
        a, b, c, d = x0[i], x1[i] + 1, y0[i], y1[i] + 1
        xs, ys = np.arange(a, b) + .5, (np.arange(c, d) + .5)[:, None]
        (ax, bx, cx), (ay, by, cy), k = X[i], Y[i], 1 / area[i]
        u = ((bx - xs) * (cy - ys) - (cx - xs) * (by - ys)) * k
        v = ((cx - xs) * (ay - ys) - (ax - xs) * (cy - ys)) * k
        s = 1 - u - v
        z = u * q[i, 0] + v * q[i, 1] + s * q[i, 2]
        part = near[c:d, a:b]
        m = (u >= 0) & (v >= 0) & (s >= 0) & (z > part)
        if m.any():
            part[m] = z[m]
            who[c:d, a:b][m] = i
    return near, who


def shadow_map(w, sun, cell):
    """The scene seen from the sun: w (n, 3, 3) world places."""
    up = np.array((0, 0, 1.))
    e = np.cross(up, sun)
    e /= np.linalg.norm(e)
    g = np.cross(sun, e)
    p = np.stack([w @ e, w @ g, w @ sun], -1)
    lo = p[..., :2].reshape(-1, 2).min(0) - 2 * cell
    n = np.ceil((p[..., :2].reshape(-1, 2).max(0) - lo) / cell).astype(int) + 3
    top = p[..., 2].max() + 1
    near, _ = raster((p[..., 0] - lo[0]) / cell, (p[..., 1] - lo[1]) / cell, 1 + top - p[..., 2], n[0], n[1])
    depth = np.where(near > 0, 1 / np.maximum(near, 1e-9), 1e9)

    def lit(q, bias=.35, soft=1):
        """0 = in the shadow, 1 = in the sun, for places (n, 3)."""
        a, b, d = ((q @ e) - lo[0]) / cell - .5, ((q @ g) - lo[1]) / cell - .5, 1 + top - q @ sun
        out = np.zeros(len(q))
        steps = [(i, j) for i in range(-soft, soft + 1) for j in range(-soft, soft + 1)]
        for i, j in steps:
            x, y = np.rint(a + i).astype(int), np.rint(b + j).astype(int)
            ok = (x >= 0) & (y >= 0) & (x < n[0]) & (y < n[1])
            v = np.full(len(q), 1e9)
            v[ok] = depth[y[ok], x[ok]]
            out += v > d - bias
        return out / len(steps)
    return lit


def corners(P, N, solid, dist, f, reach, seed=5, rays=14):
    """How open to the sky each pixel is, 0-1, from what stands near it on the screen."""
    h, w = solid.shape
    rng = np.random.default_rng(seed)
    ys, xs = np.nonzero(solid)
    p, n = P[ys, xs], N[ys, xs]
    dark = np.zeros(len(ys))
    r = np.maximum(reach * f / dist[ys, xs], 2)
    turn = rng.random((h, w))[ys, xs] * 6.283                        # by the place: another pose changes only what is near it
    for i in range(rays):
        a, k = turn + i * 2.399, ((i + .5) / rays) ** .7
        x, y = np.rint(xs + np.cos(a) * r * k).astype(int).clip(0, w - 1), np.rint(ys + np.sin(a) * r * k).astype(int).clip(0, h - 1)
        d = P[y, x] - p
        l = np.sqrt((d * d).sum(1)) + 1e-6
        dark += ((d * n).sum(1) / l - .12).clip(0, 1) * (1 - l / (reach * 1.3)).clip(0, 1) * solid[y, x]
    out = np.ones((h, w))
    out[ys, xs] = (1 - dark / rays * 2.6).clip(0, 1)
    return out
