"""loop.py FOLDER: the tune as the game would play it: the opening once, then two passes with different scoring without end.
<folder>/out/intro.wav + loop.wav (joined exactly), <name>_循环试听.mp3 = opening, four passes, fade."""
import importlib, subprocess, types
import engine as E
from engine import *
from final_tools import FF, loud
A = importlib.import_module(D.name + "_band"); O = D / "out"; O.mkdir(exist_ok=True); PASSES = FORM.get("passes", 2); P = int(round(PERIOD * SR)); PRE = .03; NAME = FORM["name"]
def stems(a, b, var, zero=LOOP0):
    E.LOOP0 = zero; E.SEG = (a, b)          # the arrangement counts its seconds from `zero`
    E.STEM.clear(); E.rng = np.random.default_rng(1991 + var); E.last.clear(); inr = lambda t: a <= t < b
    for ch in ("F1", "F2", "F3", "F4", "F5", "F6", *getattr(A, "EXTRA", ())):
        for n in N[ch]:
            if inr(n["t"]) and (ch != "F3" or FORM.get("f3_tonal")):
                d = n["end"] - n["t"]; q = n["tl"] - MED[ch, n["p"]]; A.part(E, ch, n, n["t"], d, round(n["m"]), n["p"], db(-q * .6), float(np.clip(.8 - q * .06, .35, 1)), bool(var) and A.light(n["t"] - zero))
    k = Kit(); A.drums(E, k, inr, lambda t: bool(var) and A.light(t - zero)); k.swell(b + PRE) if b - a > 2 and not FORM.get("once") else None; return {x: y.copy() for x, y in E.STEM.items()}
if FORM.get("once"):                            # a piece that ends: one file, no loop
    p = stems(START, END, 0); dry, wet = np.zeros((LEN, 2)), np.zeros((LEN, 2))
    for k, y in p.items(): g = db(LEVEL[k] + FORM.get("level", {}).get(k, 0) - active(y)); dry += g * y; wet += g * DEPTH[k] * y; print(k, "peak %.2f" % abs(g * y).max())
    y, _ = tone(dry + .42 * reverb(wet, LEN)); y = y[:int((END - START + FORM.get("ring", 4)) * SR)]; y[-SR:] *= np.linspace(1, 0, SR)[:, None]; sf.write(O / "t.wav", y, SR, subtype="FLOAT"); g = db(-16 - loud(O / "t.wav")[0]); (O / "t.wav").unlink(); y = y * g
    y = np.where(abs(y) < .6, y, np.sign(y) * (.6 + .26 * np.tanh((abs(y) - .6) / .26))); sf.write(O / "once.wav", y, SR, subtype="PCM_16"); w = O / f"{NAME}.mp3"; subprocess.run([FF, "-v", "error", "-y", "-i", str(O / "once.wav"), "-b:a", "256k", str(w)], check=True)
    print(NAME, "once, %.1f s, loudness %.1f peak %.1f" % (len(y) / SR, *loud(w)), "level per s", [int(20 * np.log10(np.sqrt((q ** 2).mean()) + 1e-6)) for q in np.array_split(y, len(y) // SR)]); raise SystemExit
# the opening: what is played once, then the loop from the place where it really begins to the zero of the arrangement
FROM = FORM.get("loop_from", LOOP0); one_, two_ = stems(START, FROM - PRE, 0), (stems(FROM - PRE, LOOP0 - PRE, 0, LOOP0 - PERIOD) if FROM < LOOP0 - .1 else {})
parts = [{k: one_.get(k, 0) + two_.get(k, 0) for k in {*one_, *two_}}] + [stems(LOOP0 - PRE, END - PRE, v) for v in range(PASSES)]; z = np.zeros((LEN, 2)); one = []
G = {k: db(LEVEL[k] + FORM.get("level", {}).get(k, 0) - active(parts[0].get(k, z) + parts[1].get(k, z))) for k in {k for p in parts for k in p} if k in parts[1] or k in parts[0]}
for p in parts:
    dry, wet = np.zeros((LEN, 2)), np.zeros((LEN, 2))
    for k, y in p.items(): dry += G[k] * y; wet += G[k] * DEPTH[k] * y
    one.append(dry + .34 * reverb(wet, LEN))
o = int((LOOP0 - START) * SR) - int(PRE * SR); R = 2; y = np.zeros((o + (R * PASSES) * P + LEN, 2)); y[:LEN] += one[0]
for q in range(R * PASSES): y[q * P:q * P + LEN] += one[1 + q % PASSES]
y, floor = tone(y); C = PASSES * P; X, B = y[:o + C], y[o + C:o + 2 * C]; sf.write(O / "t.wav", B, SR, subtype="FLOAT"); g = db(-16 - loud(O / "t.wav")[0]); (O / "t.wav").unlink()
lim = lambda y: np.where(abs(y) < .6, y, np.sign(y) * (.6 + .26 * np.tanh((abs(y) - .6) / .26)))
X, B = lim(X * g), lim(B * g); sf.write(O / "intro.wav", X, SR, subtype="PCM_16"); sf.write(O / "loop.wav", B, SR, subtype="PCM_16"); X, B = sf.read(O / "intro.wav")[0], sf.read(O / "loop.wav")[0]
f = np.vstack([X, B, B[:6 * SR] * np.linspace(1, 0, 6 * SR)[:, None] ** 1.5]); w = O / f"{NAME}_循环试听.wav"; sf.write(w, f, SR, subtype="PCM_16"); subprocess.run([FF, "-v", "error", "-y", "-i", str(w), "-b:a", "256k", str(w.with_suffix(".mp3"))], check=True); print(NAME, "length %.1f s, a pass %.3f s, loudness %.1f peak %.1f" % (len(f) / SR, P / SR, *loud(w))); w.unlink()
for name, a, b in (("opening + passes -> loop", X, B), ("loop -> loop", B, B), ("pass 1 -> pass 2", B[:P], B[P:])):
    if len(b) < SR: continue
    j = np.vstack([a[-SR:], b[:SR]]); d = np.abs(np.diff(j, axis=0)).max(1); print(name, "step %.4f, usual (95 %%) %.4f" % (d[SR - 1], np.percentile(d, 95)), "level per 50 ms", [int(20 * np.log10(np.sqrt((q ** 2).mean()) + 1e-6)) for q in np.array_split(j[SR - 24000:SR + 24000], 20)])
print("level per 2 s", [int(20 * np.log10(np.sqrt((q ** 2).mean()) + 1e-6)) for q in np.array_split(B, len(B) // (2 * SR))])
for i, p in enumerate(parts): print("part", i, {k: round(active(G[k] * v), 1) for k, v in p.items()})
