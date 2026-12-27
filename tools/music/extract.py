"""Notes out of the writes to the YM2612 and the PSG -> notes.json: per channel [start s, end s, midi pitch (float), level dB, patch, pan, bends]"""
import re, json, math, collections, sys, os
os.chdir(sys.argv[1]); SINCE = float(sys.argv[2]) if len(sys.argv) > 2 else 913          # frame of the start
FM, FR = 7670454.0, 59.922743
W = []
for l in open("writes.txt"):
    m = re.match(r"f=(\d+) sl=\d+ (PSG|FM  p(\d)) \$(\w\w) mc=(\d+)", l)
    if m: W.append((int(m[1]) + int(m[5]) / (3420 * 262), -1 if m[3] is None else int(m[3]), int(m[4], 16)))
T0 = 0
reg = [[0] * 256, [0] * 256]; latch = [0, 0]; hi = {}
notes = {f"F{c + 1}": [] for c in range(6)}; notes.update({f"P{c + 1}": [] for c in range(4)}); on = {}
def freq(c):
    p, k = c // 3, c % 3; f = (reg[p][0xA4 + k] & 7) << 8 | reg[p][0xA0 + k]; b = reg[p][0xA4 + k] >> 3 & 7
    return f * FM / (144 * 2 ** (21 - b))
midi = lambda f: 69 + 12 * math.log2(f / 440) if f > 0 else 0
def patch(c):
    p, k = c // 3, c % 3; alg = reg[p][0xB0 + k] & 7; car = {0: [3], 1: [3], 2: [3], 3: [3], 4: [2, 3], 5: [1, 2, 3], 6: [1, 2, 3], 7: [0, 1, 2, 3]}[alg]; off = [0, 8, 4, 12]          # S1 S2 S3 S4 -> register offsets
    op = lambda base, i: reg[p][base + off[i] + k]
    mods = [i for i in range(4) if i not in car]
    sig = (reg[p][0xB0 + k], *[op(b, i) for b in (0x30, 0x50, 0x60, 0x70, 0x80) for i in range(4)], *[op(0x40, i) for i in mods])
    return sig, min(op(0x40, i) for i in car), {0xC0: "C", 0x80: "L", 0x40: "R", 0: "-"}[reg[p][0xB4 + k] & 0xC0]
def off_(name, t):
    if name in on: n = on.pop(name); n["end"] = t; notes[name].append(n)
per, vol, lat = [0] * 4, [15] * 4, (0, 0)
for f, p, v in W:
    t = f / FR
    if p in (0, 2): latch[p // 2] = v; continue
    if p in (1, 3):
        q, r = p // 2, latch[p // 2]
        if 0xA4 <= r <= 0xA6: hi[q, r] = v; continue
        if 0xA0 <= r <= 0xA2 and (q, r + 4) in hi: reg[q][r + 4] = hi[q, r + 4]
        if q == 0 and r == 0x28:
            c = {0: 0, 1: 1, 2: 2, 4: 3, 5: 4, 6: 5}.get(v & 7)
            if c is None: continue
            name = f"F{c + 1}"
            if v >> 4:
                off_(name, t); s, tl, pan = patch(c); on[name] = dict(t=t, m=midi(freq(c)), tl=tl, patch=s, pan=pan, bend=[], vol=[])
            else: off_(name, t)
            continue
        reg[q][r] = v
        if 0xA0 <= r <= 0xA2:
            c = q * 3 + r - 0xA0; n = on.get(f"F{c + 1}")
            if n: n["bend"].append((round(t - n["t"], 4), round(midi(freq(c)), 2)))
        if 0x40 <= r <= 0x4E:
            c = q * 3 + (r & 3); n = on.get(f"F{c + 1}")
            if n: n["vol"].append((round(t - n["t"], 4), patch(c)[1]))
        continue
    if v & 0x80: lat = (v >> 5 & 3, v >> 4 & 1); ch, ty = lat; d = v & 15
    else: ch, ty = lat; d = v & 63
    if ty:
        old = vol[ch]; vol[ch] = d & 15; name = f"P{ch + 1}"; m = midi(3579545 / (32 * per[ch])) if ch < 3 and per[ch] else per[3]
        if vol[ch] < 15 and (old == 15 or vol[ch] < old - 1): off_(name, t); on[name] = dict(t=t, m=m, tl=vol[ch], patch=("psg",), pan="C", bend=[], vol=[])
        elif vol[ch] == 15: off_(name, t)
        elif name in on: on[name]["vol"].append((round(t - on[name]["t"], 4), vol[ch]))
    elif ch == 3: per[3] = v & 7
    else:
        per[ch] = per[ch] & 0x3F0 | d if v & 0x80 else per[ch] & 15 | d << 4
        n = on.get(f"P{ch + 1}")
        if n and per[ch]: n["bend"].append((round(t - n["t"], 4), round(midi(3579545 / (32 * per[ch])), 2)))
pid = {}
for k in notes:
    for n in notes[k]: n["p"] = pid.setdefault(str(n["patch"]), len(pid))
json.dump(notes, open("notes.json", "w"))
if __name__ == "__main__":
    s = {v: k for k, v in pid.items()}
    for k, v in notes.items():
        v = [n for n in v if n["t"] > SINCE / FR]
        if v: print(k, len(v), "patches", dict(collections.Counter(n["p"] for n in v)), "pan", dict(collections.Counter(n["pan"] for n in v)), "range %.1f-%.1f" % (min(n["m"] for n in v), max(n["m"] for n in v)), "tl", min(n["tl"] for n in v), max(n["tl"] for n in v))
    for i, x in s.items(): print(i, x)
