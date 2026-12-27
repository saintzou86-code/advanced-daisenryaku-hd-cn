"""The samples: real pitch measured, silence before the attack cut, level evened out. bank(name) -> list of dict(m, v, y, on)"""
import re, sys, functools
from pathlib import Path
import numpy as np, soundfile as sf
from scipy.signal import resample_poly
SR = 48000; V = Path("vsco"); NAMES = {n: i for i, n in enumerate("C C# D D# E F F# G G# A A# B".split())}
DIRS = dict(tp_sus="Brass/Trumpet/sus", tp_vib="Brass/Trumpet/susvib", tp_stac="Brass/Trumpet/stac", hn_sus="Brass/F Horn/sus", hn_stac="Brass/F Horn/stac", tb_sus="Brass/Tenor Trombone/sus", tb_stac="Brass/Tenor Trombone/stac", tu_sus="Brass/Tuba/sus", tu_stac="Brass/Tuba/stac",
            cl_sus="Woodwinds/Clarinet/susLong", cl_stac="Woodwinds/Clarinet/stac", fl_sus="Woodwinds/Flute/susNV", fl_vib="Woodwinds/Flute/susvib", fl_stac="Woodwinds/Flute/stac", pc_sus="Woodwinds/Piccolo/Sus", pc_stac="Woodwinds/Piccolo/Stac", bn_sus="Woodwinds/Bassoon/sus", bn_stac="Woodwinds/Bassoon/stac", glock="Percussion/Glock")
def load(p):
    y, sr = sf.read(p, dtype="float64", always_2d=True)
    if sr != SR: g = np.gcd(sr, SR); y = resample_poly(y, SR // g, sr // g, axis=0)
    return y if y.shape[1] == 2 else np.repeat(y[:, :1], 2, 1)
def pitch(y, guess):
    """Fundamental near one of guess + 0 / 12 / 24 semitones: the comb of harmonics that holds most of the sound."""
    a = y.mean(1); k = np.argmax(np.abs(a)); a = a[k + 2400:k + 2400 + 24000] if len(a) > k + 12000 else a[k:k + 12000]
    n = 1 << 18; s = np.abs(np.fft.rfft(a * np.hanning(len(a)), n)); s /= s.max(); best = None
    for o in (0, 12, 24):
        for c in np.arange(-.7, .7, .02):
            f = 440 * 2 ** ((guess + o + c - 69) / 12); q = [s[int(round(f * h * n / SR))] / h ** .3 for h in range(1, 9) if f * h < SR / 2]; e = sum(q); sub = sum(s[int(round(f * (h - .5) * n / SR))] for h in range(1, 7) if f * h < SR / 2)
            if best is None or e - .7 * sub > best[0]: best = (e - .7 * sub, guess + o + c)
    return best[1]
@functools.lru_cache(None)
def bank(name):
    if name == "pipe": return pipe()
    import pickle; c = Path("cache") / f"{name}.pkl"
    if c.exists(): return pickle.loads(c.read_bytes())
    out = []
    for p in sorted((V / DIRS[name]).glob("*.wav")):
        m = re.search(r"_([A-G]#?)(-?\d)(?:_|\.)", p.name)
        if not m: continue
        y = load(p); v = re.search(r"_v(\d)", p.name); g = NAMES[m[1]] + 12 * (int(m[2]) + 1); e = np.convolve(np.abs(y).max(1), np.ones(96) / 96, "same"); top = e.max(); on = int(np.argmax(e > .12 * top)); st = max(0, on - 480)
        out.append(dict(name=p.name, g=g, m=pitch(y, g), v=int(v[1]) if v else 1, y=y[st:], on=on - st, lev=max(np.sqrt((y[i:i + 3600] ** 2).mean()) for i in range(on, on + 16800, 1200) if len(y) > i + 600)))
    shift = 12 * round(np.median([round((s["m"] - s["g"]) / 12) for s in out]))          # one naming for a whole folder
    for s in out:
        d = s["m"] - s["g"] - shift; d -= 12 * round(d / 12); s["m"] = s["g"] + shift + (d if abs(d) < .69 else 0)
    c.parent.mkdir(exist_ok=True); c.write_bytes(pickle.dumps(out)); return out
_sf = {}
def _pipes():
    """The bagpipe of MuseScore_General / FluidR3 (MIT): the pipe alone, without drones"""
    if not _sf:
        import sf2; smpl, hdr, _ = sf2.load("sf/MuseScore_General.sf2")
        for x in hdr:
            n = x[0].split(b"\0")[0].decode("latin1")
            if n.startswith("Bagpipe"): _sf[n] = (smpl[x[1]:x[2]].astype(float) / 32768, x[5], x[3] - x[1], x[4] - x[1], x[6] - x[7] / 100)
    return _sf
@functools.lru_cache(None)
def pipe():
    out = []
    for n, (y, sr, a, b, key) in _pipes().items():
        if "A4" in n: continue
        g = np.gcd(sr, SR); z = resample_poly(y, SR // g, sr // g); z = np.stack([z, z], 1); m = pitch(z[int(.8 * SR):], round(key)); out.append(dict(name=n, g=round(key), m=m if abs(m - round(key)) < .7 else key, v=1, y=z, on=int(.35 * SR), lev=np.sqrt((z[SR // 2:2 * SR] ** 2).mean())))
    return out
def drone(m, dur, cents=0):
    y, sr, a, b, key = _pipes()["Bagpipe A4"]; r = 2 ** ((m + cents / 100 - 57) / 12) * sr / SR; x = a + np.arange(int(dur * SR)) * r; x = np.where(x < b, x, a + (x - a) % (b - a)); i = x.astype(int); f = x - i; j = np.where(i + 1 >= b, a, i + 1)
    z = y[np.minimum(i, len(y) - 1)] * (1 - f) + y[np.minimum(j, len(y) - 1)] * f; z = z / np.sqrt((z ** 2).mean()) * .05; k = int(.12 * SR); z[:k] *= np.linspace(0, 1, k); z[-k:] *= np.linspace(1, 0, k); return np.stack([z, z], 1)
if __name__ == "__main__":
    for n in (sys.argv[1:] or DIRS):
        b = bank(n); print(n, len(b), "layers", sorted({s["v"] for s in b}), "range", round(min(s["m"] for s in b), 1), round(max(s["m"] for s in b), 1), "octave", {round((s["m"] - s["g"]) / 12) for s in b}, "cents", sorted({int(100 * (s["m"] - round(s["m"]))) for s in b})[::6], "dur", round(np.median([len(s["y"]) / SR for s in b]), 1))
