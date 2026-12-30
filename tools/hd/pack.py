"""The art file: "ADHDART2", u32 count, then per picture char name[24], u32 width, u32 height, u32 offset. Pixels are ARGB, not premultiplied.
Bit 31 of the width: the picture is packed (ad_hd.c unpack): u32 base picture + 1 (0 = none), u32 words, then runs of u16 pixels as in the
base picture (without one: clear), u16 pixels that follow. Nothing is lost but the colour of clear pixels. Vehicles' pictures are packed;
"ADHDART1" had none."""
import re
import struct
from pathlib import Path

import numpy as np
from PIL import Image

VEHICLE = re.compile(r"([ul]\d+_r\d_)(\d+)$")


def argb(im):
    a = np.asarray(im.convert("RGBA"))[..., [2, 1, 0, 3]].copy()
    a[a[..., 3] == 0] = 0
    return a.view("<u4").reshape(-1)


def runs(px, base):
    """A row of words; gaps of up to two pixels stay in the run that is written out."""
    own = px != (base if base is not None else 0)
    gap = np.zeros(len(own) + 2, bool)
    gap[1:-1] = own
    edge = np.nonzero(gap[1:] != gap[:-1])[0]
    out, at = [], 0
    pairs = []
    for a, b in zip(edge[::2], edge[1::2]):
        if pairs and a - pairs[-1][1] <= 2:
            pairs[-1][1] = int(b)
        else:
            pairs.append([int(a), int(b)])
    for a, b in pairs:
        while a - at > 65535:
            out.append(np.array([65535], "<u4"))
            at += 65535
        while a < b:
            n = min(b - a, 65535)
            out.append(np.array([(a - at) | n << 16], "<u4"))
            out.append(px[a:a + n])
            at = a = a + n
    return np.concatenate(out) if out else np.zeros(0, "<u4")


def write(path, images):
    number = {name: i for i, name in enumerate(images)}
    offset, head, body = 12 + 36 * len(images), [b"ADHDART2" + struct.pack("<I", len(images))], []
    flat = {}
    for name, im in images.items():
        m, w, base = VEHICLE.match(name), im.width, 0
        if m:
            first = m[1] + "0"
            px = argb(im)
            if m[2] == "0":
                flat = {name: px}
            elif first in flat and images[first].size == im.size:
                base = number[first] + 1
            elif first in images and images[first].size == im.size:
                flat, base = {first: argb(images[first])}, number[first] + 1
            r = runs(px, flat[first] if base else None)
            data, w = struct.pack("<II", base, len(r)) + r.astype("<u4").tobytes(), im.width | 0x80000000
        elif name.startswith("fx_"):                      # mostly clear
            r = runs(argb(im), None)
            data, w = struct.pack("<II", 0, len(r)) + r.astype("<u4").tobytes(), im.width | 0x80000000
        else:
            data = np.asarray(im.convert("RGBA"))[..., [2, 1, 0, 3]].tobytes()
        head.append(struct.pack("<24sIII", name.encode(), w, im.height, offset))
        body.append(data)
        offset += len(data)
    path = Path(path)
    new = path.with_suffix(".new")               # a game may be starting with the old file
    new.write_bytes(b"".join(head + body))
    new.replace(path)
    return offset


def read(path):
    data = Path(path).read_bytes()
    entries = [struct.unpack_from("<24sIII", data, 12 + 36 * i) for i in range(struct.unpack_from("<I", data, 8)[0])]
    done = {}

    def flat(i):
        if i not in done:
            _, w, h, o = entries[i]
            if w >> 31:
                base, n = struct.unpack_from("<II", data, o)
                r, px, at, k = np.frombuffer(data, "<u4", n, o + 8), (flat(base - 1).copy() if base else np.zeros((w & 0x7FFFFFFF) * h, "<u4")), 0, 0
                while k < n:
                    v = int(r[k])
                    at += v & 0xFFFF
                    px[at:at + (v >> 16)] = r[k + 1:k + 1 + (v >> 16)]
                    at += v >> 16
                    k += 1 + (v >> 16)
                done[i] = px
            else:
                done[i] = np.frombuffer(data, "<u4", w * h, o)
        return done[i]

    out = {}
    for i, (name, w, h, o) in enumerate(entries):
        a = flat(i).copy().view(np.uint8).reshape(h, w & 0x7FFFFFFF, 4)[..., [2, 1, 0, 3]]
        out[name.split(b"\0")[0].decode()] = Image.fromarray(a.copy())
    return out
