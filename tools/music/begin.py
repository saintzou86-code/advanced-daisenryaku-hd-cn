"""Where a piece really begins (after the silence that the stop command makes) and where its loop begins: -> form.json "begin", "loop_from". The old "loop0" stays the zero of the arrangement."""
import json, sys, numpy as np
for n in sys.argv[1:]:
    N = json.load(open(n + "/notes.json")); F = json.load(open(n + "/form.json")); P = F["period"]; ref = F["loop0"]
    ev = sorted((x["t"], x["end"], k, round(x["m"]) if k[0] == "F" else 0) for k in N if k[0] == "F" for x in N[k]); on = [e[0] for e in ev]
    # the longest silence that lies before ref: nothing sounds at all
    last = 0; best = (0, 0)
    for t, e, k, m in ev:
        if t >= ref: break
        if t - last > best[0]: best = (t - last, t)
        last = max(last, min(e, t + 3))
    b = best[1]; out = [f"{n}: silence {best[0]:.1f} s, begins {b:.3f}, {ref - b:.2f} s before the old zero"]
    if not F.get("once"):
        bad = b
        for k in ("F1", "F2", "F3", "F4", "F5", "F6"):
            v = [(x["t"], round(x["m"]), x["p"]) for x in N[k] if b - .01 <= x["t"] < ref + 1.2 * P]; T = np.array([a for a, _, _ in v])
            for t, m, p in v:
                if t > ref: break
                i = np.where(abs(T - t - P) < .03)[0]
                if not any(v[j][1:] == (m, p) for j in i): bad = max(bad, t + .02)
            for t, m, p in v:                   # and notes of the loop that the opening does not have
                if not b + P <= t < ref + P: continue
                if not any(abs(a - (t - P)) < .03 and (mm, pp) == (m, p) for a, mm, pp in v): bad = max(bad, t - P + .02)
        F["loop_from"] = round(bad, 4) if bad > b else round(b, 4); out.append(f"loop begins {F['loop_from'] - b:.2f} s after the beginning ({ref - F['loop_from']:.2f} before the old zero)")
    F["begin"] = round(b, 4); json.dump(F, open(n + "/form.json", "w"), ensure_ascii=False); print(*out)
