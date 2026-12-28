"""Turrets that the side paintings have in a wrong place or size, put right for the map's icons (the battles have pictures of their own).
FIX: unit -> (deck, left, right, shift, long, high): row of the deck, columns between which the turret stands, how far it moves
(+ = to the rear), all as parts of the picture; its size along and up. The hull and all details stay as painted."""
import numpy as np
from PIL import Image

FIX = {
    277: (0.3563, 0.4251, 0.7063, 0.1003, 1.0, 1.0),
    278: (0.3941, 0.2905, 0.6921, 0.084, 1.0, 1.0),
    281: (0.2682, 0.234, 0.6398, -0.0876, 0.85, 1.0),
    282: (0.3045, 0.0672, 0.733, -0.0334, 0.75, 0.85),
    296: (0.3055, 0.3491, 0.6125, 0.0794, 1.0, 1.0),
    297: (0.2826, 0.3169, 0.5543, 0.0637, 1.0, 1.0),
    303: (0.2979, 0.2664, 0.629, 0.0784, 1.0, 1.0),
    317: (0.2838, 0.259, 0.6506, 0.1742, 1.1, 1.0),
    326: (0.2842, 0.2495, 0.6092, 0.1221, 1.0, 1.0),
    337: (0.3313, 0.2545, 0.6245, 0.0556, 1.0, 1.0),
    342: (0.3478, 0.2379, 0.6252, 0.0854, 1.0, 1.0),
    343: (0.4725, 0.3094, 0.9159, -0.0198, 0.9, 0.85),
    360: (0.2725, 0.3473, 0.7822, 0.0383, 1.0, 1.0),
    365: (0.3582, 0.3823, 0.7578, 0.0619, 1.0, 1.0),
    369: (0.3465, 0.3462, 0.8166, 0.0368, 1.0, 1.0),
    373: (0.3037, 0.4458, 0.8193, -0.0723, 0.95, 1.0),
    376: (0.3292, 0.2386, 0.7602, -0.0198, 0.78, 0.95),
    386: (0.2713, 0.2171, 0.5447, 0.0916, 1.0, 1.0),
    405: (0.2927, 0.4783, 0.8238, -0.0671, 1.0, 1.0),
    435: (0.3201, 0.2893, 0.7252, -0.0652, 1.0, 1.0),
    436: (0.3435, 0.2836, 0.7427, -0.0628, 1.0, 1.0),
    442: (0.2548, 0.2667, 0.6744, -0.0665, 1.0, 1.0),
    516: (0.4271, 0.0291, 0.6751, 0.0831, 1.0, 1.0),
    540: (0.4266, 0.3592, 0.8355, -0.0293, 1.1, 1.0),
    545: (0.3575, 0.4305, 0.6914, 0.134, 1.0, 1.0),
}


def split(im, deck, left, right):
    """What stands on the deck between two columns, with its gun: a mask."""
    solid = np.asarray(im.getchannel("A")) > 40
    h, w = solid.shape
    row = round(deck * h)
    m = np.zeros_like(solid)
    todo = [(y, x) for y in range(row) for x in range(round(left * w), min(w, round(right * w))) if solid[y, x]]
    for y, x in todo:
        m[y, x] = True
    while todo:
        y, x = todo.pop()
        for b, a in ((y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)):
            if 0 <= b < row and 0 <= a < round(right * w) and solid[b, a] and not m[b, a]:
                m[b, a] = True
                todo.append((b, a))
    return m, row


def fixed(im, uid):
    if uid not in FIX:
        return im
    deck, left, right, shift, long, high = FIX[uid]
    im = im.convert("RGBA")
    m, row = split(im, deck, left, right)
    a = np.asarray(im).copy()
    top = a.copy()
    top[~m] = 0
    a[m] = 0
    ys, xs = np.nonzero(m)
    body = xs[(xs >= left * im.width)]
    mid = (body.min() + body.max()) / 2         # the turret turns round here; size changes keep this place
    x0, x1, y0 = xs.min(), xs.max() + 1, ys.min()
    part = Image.fromarray(top).crop((x0, y0, x1, row))
    new = part.resize((max(1, round(part.width * long)), max(1, round(part.height * high))), Image.Resampling.LANCZOS)
    X = round(mid + shift * im.width - (mid - x0) * long)
    room, up = max(0, -X), max(0, new.height - row)
    right_ = max(0, X + new.width - im.width)
    out = Image.new("RGBA", (im.width + room + right_, im.height + up))
    line = np.nonzero(m[row - 1])[0]            # the deck shows where the turret stood
    for x in range(line.min(), line.max() + 1) if len(line) else ():
        if a[row, x, 3] > 40:
            a[row:row + 2, x, :3] = a[row:row + 2, x, :3] // 3
    out.paste(Image.fromarray(a), (room, up))
    over = Image.new("RGBA", out.size)
    over.paste(new, (X + room, up + row - new.height + 1))
    return Image.alpha_composite(out, over)
