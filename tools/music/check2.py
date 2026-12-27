"""check2.py FOLDER: is it the same tune? Pitch classes of the band's loop against the game's own recording, pass by pass."""
import numpy as np, soundfile as sf, wave, sys, json
from pathlib import Path
D = Path(sys.argv[1]); F = json.load(open(D / "form.json")); L = F["period"]; w = wave.open(str(D / "orig.wav")); sr = w.getframerate(); sec = min(w.getnframes() / sr, 2.3 * L)
o = np.frombuffer(w.readframes(int(sec * sr)), "<i2").reshape(-1, 2).mean(1) / 32768.; o = o - o.mean(); d = 8; o = o[:len(o) // d * d].reshape(-1, d).mean(1); so = sr / d
def chroma(y, rate, t1, h=.05, lo=100, hi=1600):
    N = 1 << 15; f = np.fft.rfftfreq(N, 1 / rate); k = (f > lo) & (f < hi); pc = np.round(12 * np.log2(f[k] / 440)).astype(int) % 12; out = []
    for t in np.arange(0, t1 - .2, h):
        a = y[int(t * rate):int((t + .18) * rate)]; s = np.abs(np.fft.rfft(a * np.hanning(len(a)), N))[k] ** 2; c = np.bincount(pc, s, 12) ** .5; out.append(c / (np.sqrt((c ** 2).sum()) + 1e-9))
    return np.array(out)
y, sr2 = sf.read(D / "out/loop.wav"); A = chroma(o, so, sec)
for p in range(F.get("passes", 1)):
    B = chroma(y[int(p * L * sr2):int((p + 1) * L * sr2)].mean(1), sr2, L)[:-4]; r = sorted((((A[i:i + len(B)] * B).sum(1).mean(), i) for i in range(max(1, len(A) - len(B)))), reverse=True); i = r[0][1]; m = (A[i:i + len(B)] * B).sum(1)
    print("pass", p + 1, "match %.3f, at a wrong place %.3f" % (r[0][0], np.median([a for a, _ in r])), "per part", [round(float(q.mean()), 2) for q in np.array_split(m, 14)])
