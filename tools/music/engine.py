"""The band: players, drums, room. Each tune has a folder (notes.json, form.json: start, loop0, period in seconds) and an arrangement <folder>_band.py.
The notes, lengths and accents come from the game's own writes to the sound chips; the instruments are VSCO 2 CE (CC0)."""
import json, sys
from pathlib import Path
import numpy as np, soundfile as sf
from scipy.ndimage import map_coordinates
from scipy.signal import fftconvolve, butter, sosfilt
from bank import bank, load, drone, SR, V
D = Path(__file__).parent / sys.argv[1]; N = json.load(open(D / "notes.json")); FORM = json.load(open(D / "form.json")); START, LOOP0, PERIOD = FORM["start"], FORM["loop0"], FORM["period"]; END = LOOP0 + PERIOD; TAIL = 5.0
rng = np.random.default_rng(1991); LEN = int((END - START + TAIL) * SR); STEM = {}
db = lambda x: 10 ** (x / 20)
MED = {}
for k, v in N.items():
    for n in v: MED.setdefault((k, n["p"]), []).append(n["tl"])
MED = {k: np.median(v) for k, v in MED.items()}

def put(stem, y, t, gain, pan):
    """pan -1 .. 1, equal power; the recording's own width is kept by half"""
    s = STEM.setdefault(stem, np.zeros((LEN, 2))); i = int((t - START) * SR)
    if i < 0: y = y[-i:]; i = 0
    y = y[:LEN - i]; mid, side = y.mean(1), (y[:, 0] - y[:, 1]) * .35; a = (pan + 1) * np.pi / 4
    s[i:i + len(y)] += gain * np.stack([mid * np.cos(a) * 1.414 + side, mid * np.sin(a) * 1.414 - side], 1)

last = {}
def note(inst, m, t, dur, gain, layer=1.0, cents=0, rel=.09, att=0.0):
    """One player: the nearest sample, never the same one twice running; layer 0 .. 1 soft .. loud"""
    b = bank(inst); near = min(abs(s["m"] - m) for s in b); c = [s for s in b if abs(s["m"] - m) < near + .6]
    vs = sorted({s["v"] for s in c}); v = vs[min(len(vs) - 1, int(layer * len(vs)))]; c = [s for s in c if s["v"] == v]
    if len(c) > 1: c = [s for s in c if s["name"] != last.get(inst)]
    s = c[rng.integers(len(c))]; last[inst] = s["name"]
    r = 2 ** ((m + cents / 100 - s["m"]) / 12); n = int((dur + rel + .02) * SR); src = max(0, s["on"] - 240) + np.arange(n) * r; src = src[src < len(s["y"]) - 2]
    y = np.stack([map_coordinates(s["y"][:, k], [src], order=3, mode="nearest") for k in (0, 1)], 1) / s["lev"] * .05; n = len(y)
    x = np.arange(n) / SR; e = np.minimum(1, (x + .0005) / max(att, .002)); q = (x - dur) / rel; e = e * np.where(q > 0, np.cos(np.clip(q, 0, 1) * np.pi / 2) ** 2, 1)
    return y * e[:, None], t - 240 / SR / r

def section(stem, inst, m, t, dur, g, pans, layer=1.0, stac=None, oct=0, spread=6):
    """Several players of one part: each with its own sample, a little early or late, a little sharp or flat."""
    for k, pan in enumerate(pans):
        dt = rng.normal(0, .005) + .002 * k; c = rng.normal(0, spread) + (k - (len(pans) - 1) / 2) * 3; h = g * db(rng.normal(0, .7)) / len(pans) ** .5
        if stac and dur < .17: y, a = note(stac, m + oct, t + dt, max(dur, .10), h * 1.15, layer, c, rel=.10); put(stem, y, a, h * 1.15, pan)
        else:
            y, a = note(inst, m + oct, t + dt, dur * .97, h, layer, c); put(stem, y, a, h, pan)
            if stac: y, a = note(stac, m + oct, t + dt, min(dur, .16), h, layer, c, rel=.12); put(stem, y, a, h * .5, pan)          # the tongue: march notes begin with a stroke

def fade(y, s): n = min(len(y), int(s * SR)); y = y[:n].copy(); k = min(n, int(.5 * SR)); y[-k:] *= np.cos(np.linspace(0, np.pi / 2, k))[:, None] ** 2; return y

class Kit:
    """The drums. Levels as they are struck; the mix puts every group into its place."""
    def __init__(self):
        P = V / "VSCO 1 Percussion"
        def cut(*pats):
            o = []
            for pat in pats:
                for p in sorted(P.glob(pat)):
                    y = load(p); e = np.abs(y).max(1); i = max(0, int(np.argmax(e > .1 * e.max())) - 48); o.append(y[i:] / e.max())
            return o
        M = "drums/snare/drum3_marching/snare3_"; O = "drums/snare/drum1/snare1_"; B = "drums/bass/bdrum_"; C = "varMetal/Cymbals/"
        self.s = dict(p=cut(M + "p_*.wav"), mp=cut(M + "mp_*.wav", O + "mp_?.wav"), f=cut(M + "f_*.wav", O + "f_*.wav"), ff=cut(M + "fff_*.wav")); self.b = dict(mp=cut(B + "mp_*.wav"), f=cut(B + "f_*.wav", B + "ff_1.wav"), ff=cut(B + "fff_*.wav"))
        self.c = dict(f=cut(C + "clash/crash_hit_ff_*.wav"), ff=cut(C + "clash/crash_hit_fff_*.wav"), mp=cut(C + "clash/crash_hit_mp_*.wav")); self.r = cut(C + "susp/susp_hit_softmall_roll2_cresc.wav")[0]
    def snare(self, kind, t, g, d=0.): q = self.s[kind]; put("snare", q[rng.integers(len(q))][:SR // 2], t + rng.normal(0, .003) + d, g * db(rng.normal(0, .8)), rng.choice([-.22, .05, .28]))
    def bass(self, kind, t, g): q = self.b[kind]; put("bass drum", q[rng.integers(len(q))], t, g, -.05)
    def crash(self, kind, t, g, s=None): q = self.c[kind]; y = q[rng.integers(len(q))]; put("cymbal", fade(y, s) if s else y, t, g, .12)
    def accent(self, t, g=1.): self.snare("ff", t, .55 * g); self.snare("f", t, .5 * g, .008); self.snare("p", t, .30 * g, -.028)          # with a flam
    def roll(self, t, dur, g, kind="f"):
        """one stroke of the original's roll: the stroke and the bounces of a real roll until the next"""
        for q, a in ((0, 1), (.26, .42), (.5, .62), (.76, .42)): self.snare(kind, t + q * dur, .62 * a * g)
    def swell(self, t, g=.28): put("cymbal", fade(self.r[-int(2.2 * SR):], 3) if len(self.r) > 2.2 * SR else self.r, t - .95, g, .3)

# ---- the mix: each group brought to its place by its loudness while it plays ----
LEVEL = dict(pipes=-20.5, drones=-29, trumpets=-20, horns=-23.5, trombones=-23.5, clarinets=-27.5, flutes=-29, piccolo=-31, glockenspiel=-33, tubas=-22, bassoons=-29, **{"bass trombone": -27, "bass drum": -23, "snare": -24.5, "cymbal": -28})
DEPTH = dict(pipes=.9, drones=.7, trumpets=.8, horns=1.2, trombones=1.0, clarinets=.8, flutes=.8, piccolo=.9, glockenspiel=1.0, tubas=.9, bassoons=.7, **{"bass trombone": .9, "bass drum": .9, "snare": 1.0, "cymbal": 1.0})
def kw(y): return sosfilt(butter(2, 60, "high", fs=SR, output="sos"), y, axis=0) + .6 * sosfilt(butter(1, 1500, "high", fs=SR, output="sos"), y, axis=0)
def active(y):
    q = kw(y)[:len(y) // 9600 * 9600].reshape(-1, 9600, 2); e = (q ** 2).mean((1, 2)) * 2; e = e[e > e.max() * 1e-3]; return 10 * np.log10(e.mean())
def room(sec=1.9, pre=.022):
    n = int(sec * 1.3 * SR); x = np.arange(n) / SR; h = np.zeros((n, 2)); r = np.random.default_rng(3)
    for lo, hi_, rt in ((80, 400, 1.0), (400, 2000, .95), (2000, 6000, .72), (6000, 14000, .42)):
        z = sosfilt(butter(2, (lo, hi_), "band", fs=SR, output="sos"), r.normal(size=(n, 2)), axis=0); h += z * np.exp(-6.91 * x / (sec * rt))[:, None]
    h *= np.minimum(1, x / .03)[:, None] * .5; h /= np.sqrt((h ** 2).sum(0)); e = np.zeros((n, 2))
    for ms, a, pan in ((11, .5, -.7), (17, .45, .6), (23, .38, -.3), (31, .33, .8), (39, .28, -.9), (47, .22, .2), (61, .18, .5)): i = int(ms * SR / 1000); e[i] += a * np.array([1 - pan, 1 + pan]) / 1.4
    return np.vstack([np.zeros((int(pre * SR), 2)), h * .85]) + np.vstack([e * .55, np.zeros((int(pre * SR), 2))])
def reverb(wet_in, n):
    h = room(); return np.stack([fftconvolve(wet_in[:, k], h[:, k])[:n] for k in (0, 1)], 1)
def tone(y, floor=None):
    y = y + .35 * sosfilt(butter(1, 2200, "high", fs=SR, output="sos"), y, axis=0); y = sosfilt(butter(2, 32, "high", fs=SR, output="sos"), y, axis=0)
    e = np.sqrt(fftconvolve((y ** 2).mean(1), np.hanning(2400) / np.hanning(2400).sum(), "same").clip(1e-12)); L = 20 * np.log10(e); floor = np.percentile(L, 60) if floor is None else floor
    return y * db(-np.maximum(0, L - floor) * .3)[:, None], floor
