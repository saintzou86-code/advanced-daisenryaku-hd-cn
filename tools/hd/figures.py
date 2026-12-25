"""Marching frames of the painted riders and riflemen (docs/notes/hd-art.md).

The paintings art/hd/cavalry.png and infantry.png are approved: they are never redrawn, only cut out,
put in the order of the movement and laid over each other by the body, so that only the legs move.
All frames of a figure share one canvas: its middle is the figure's place, its lower edge the ground.
"""
import numpy as np
from PIL import Image

# Order of a gallop, by place on the sheet: gathered in the air, hind hooves land, the leading foreleg
# comes forward, stretched, weight on the forehand, hind legs swing through.
GALLOP = (4, 0, 5, 2, 1, 3)
# Running: a stride, legs passing, the next stride, legs passing.
RUN = (0, 1, 2, 1)


def figures(sheet, cols=3, rows=2, least=4000):
    """The sheet's figures as (cut-out, x of its cell, y of its cell). A figure may reach into the
    neighbouring cell, so it is taken by its connected pixels, not by the cell's edges."""
    a = np.asarray(sheet.getchannel("A")) > 40
    small = a[::2, ::2]
    label = np.zeros(small.shape, int)
    out, n = {}, 0
    h, w = small.shape
    for y, x in zip(*np.nonzero(small)):
        if label[y, x]:
            continue
        n += 1
        stack, seen = [(y, x)], []
        label[y, x] = n
        while stack:
            cy, cx = stack.pop()
            seen.append((cy, cx))
            for ny in range(max(0, cy - 1), min(h, cy + 2)):
                for nx in range(max(0, cx - 1), min(w, cx + 2)):
                    if small[ny, nx] and not label[ny, nx]:
                        label[ny, nx] = n
                        stack.append((ny, nx))
        if len(seen) * 4 < least:
            continue
        m = np.repeat(np.repeat(label == n, 2, 0), 2, 1)[:a.shape[0], :a.shape[1]]
        ys, xs = np.nonzero(m)
        cell = int(ys.mean() * rows // a.shape[0]) * cols + int(xs.mean() * cols // a.shape[1])
        px = np.asarray(sheet).copy()
        px[~m] = 0
        assert cell not in out, cell
        out[cell] = Image.fromarray(px).crop((xs.min(), ys.min(), xs.max() + 1, ys.max() + 1))
        out[cell].info["ground"] = int(ys.max())
    return out


def aligned(frames, order, body, width):
    """The frames in order, shifted sideways until their upper `body` rows match the first one's."""
    def top(im):
        a = np.asarray(im.convert("RGBA")).astype(float)[:body]
        return np.pad(a[..., :3].mean(-1) * (a[..., 3] > 127), ((0, 0), (width, width)))

    ref = frames[order[0]]
    r = top(ref)
    columns = (r > 0).sum(0)
    middle = round((columns * np.arange(columns.size)).sum() / columns.sum()) - width
    ground = {}
    out = []
    for i in order:
        im = frames[i]
        t, best = top(im), None
        for d in range(-width // 2, width // 2):
            n = min(r.shape[1], t.shape[1]) - width
            s = np.abs(r[:, width // 2:width // 2 + n] - t[:, width // 2 - d:width // 2 - d + n]).sum() if width // 2 - d >= 0 and width // 2 - d + n <= t.shape[1] else np.inf
            if best is None or s < best[0]:
                best = (s, d)
        out.append((im, best[1] - middle))
        ground[i] = best[1]
    return out, ground


def march(sheet, order, body, width, height):
    """Canvases of width x height. Figures of one row of the sheet share its ground line."""
    a = figures(sheet)
    full = np.asarray(sheet.getchannel("A")) > 40
    half = full.shape[0] // 2
    # rows: the lowest pixel of a row's marching figures is the ground
    ys = {}
    for i, im in a.items():
        band = full[i // 3 * half:(i // 3 + 1) * half + 60]
        cx = [np.nonzero(band[:, c])[0].max(initial=0) for c in range(i % 3 * full.shape[1] // 3 + 40, (i % 3 + 1) * full.shape[1] // 3 - 40)]
        own = im.info["ground"] - i // 3 * half     # further down is a head of the row below
        ys[i] = max(cx) if abs(max(cx) - own) < 3 else own
    base = {r: max(ys[i] for i in set(order) if i // 3 == r) for r in {i // 3 for i in order}}
    placed, shift = aligned(a, order, body, width)
    out = []
    for i, (im, x) in zip(order, placed):
        c = Image.new("RGBA", (width, height))
        c.alpha_composite(im, (width // 2 + x, height - 1 - (base[i // 3] - ys[i]) - im.height + 1))
        out.append(c)
    return out, shift
