"""PAX RUSSIANA: D minor, quick, heavy brass on the beat over a snare drum that never rests. Pass 1: trumpets, then horns and trombones together like a choir, then everybody.
Pass 2: the reeds take the first part, a trumpet the song of the second; from the third part on the whole band again."""
EXTRA = ("P1", "P2", "P3"); light = lambda x: x < 17.5
def part(e, ch, n, t, d, m, p, g, L, soft):
    x = (t - e.LOOP0) % e.PERIOD; song = 9.9 < x < 17.55; high = 17.55 <= x < 26.1; end = x >= 26.1
    s_ = lambda stem, sus, stac: lambda pans, gg=1, oct=0, L=L: e.section(stem, sus, m, t, d, g * gg, pans, L, stac, oct=oct)
    tp, hn, tb, cl, pc = s_("trumpets", "tp_vib" if d > .6 else "tp_sus", "tp_stac"), s_("horns", "hn_sus", "hn_stac"), s_("trombones", "tb_sus", "tb_stac"), s_("clarinets", "cl_sus", "cl_stac"), s_("piccolo", "pc_sus", "pc_stac")
    fl = lambda pans, gg=1, oct=0: e.section("flutes", "fl_vib" if d > .6 else "fl_sus", m, t, d, g * gg, pans, L, "fl_stac" if m + oct > 66 else None, oct=oct); bell = lambda gg=1, oct=12: e.put("glockenspiel", *e.note("glock", m + oct, t, max(d, .5), 1, rel=.7), g * gg, .35)
    if ch == "F2":
        if p == 3:                              # the tune, quick and short
            if soft: cl((-.5, -.3, .1), 1.8); fl((-.25, .2), 1.4); pc((.45,), .5, 12); e.section("bassoons", "bn_sus", m - 24, t, d, g * 1.6, (.25,), L, "bn_stac")
            else:
                tp((-.15, 0, .16), 1.05); cl((-.55, -.4), .6)
                if end: pc((.45,), .7, 12); fl((-.35, -.2), .7, 12); bell(.9); hn((.4,), .5, -12)
                else: fl((-.3,), .5, 12)
        elif p == 4:                            # the song of the second part
            if soft: tp((.08,), 1.15); fl((-.3,), .5, 12)
            else: hn((-.42, -.28, -.14), 1.25); tb((.2, .34, .48), 1.2, -12)
        elif p == 5: tp((-.15, 0, .16), 1.1) if m <= 86 else None; pc((.45,), .7, 0 if m > 84 else 12); fl((-.35, -.2), .8); cl((-.5,), .5); bell(.9, 0 if m >= 79 else 12)
    elif ch == "F4":                            # its answer; in the third part the running figure
        if p == 4: cl((-.6, .5), .75 if not soft else .6); hn((.45,), .3) if soft else None
        elif p == 19: hn((-.45,), .55); tp((-.4,), .4, 0, .5)
    elif ch == "F5" and p == 19: hn((.45,), .55); tp((.4,), .4, 0, .5)
    elif ch in ("F5", "F6"):                    # chords on the beat
        s = -1 if ch == "F5" else 1; hn((s * .45, s * .3), 1.0 if not soft else .6); 
        if not soft: tb((s * .5, s * .35), 1.0, 0 if m <= 65 else -12)
    elif ch == "F1":
        k = .7 if soft else 1.; lo = m - 12 if m >= 45 and not soft else m          # as deep as the tuba goes with weight
        e.section("tubas", "tu_sus", m, t, d, g * k, (-.08, .1), L * k, "tu_stac"); e.section("bassoons", "bn_sus", m + (12 if m < 34 else 0), t, d, g, (-.3, .3), L, "bn_stac")
        if not soft: e.section("bass trombone", "tb_sus", max(m, 34) if m >= 34 else m + 12, t, d, g, (.42, .3), L, "tb_stac"); (e.section("tubas", "tu_sus", lo, t, d, g * .7, (0,), L, "tu_stac") if (end or high) and lo >= 29 and lo != m else None)
    elif ch == "P1": cl((-.65,), .5, 0) if not song else hn((-.5,), .35, 0 if m < 72 else -12)          # chords off the beat
    elif ch == "P2": cl((.65,), .5, 0) if not song else hn((.5,), .35)
    elif ch == "P3": hn((-.2, .2), .3, 0, .3)
def drums(e, k, inr, light):
    for n in e.N["F3"]:
        if not inr(n["t"]): continue
        t = n["t"]; x = t - e.LOOP0; lt = light(t); full = x >= 17.5
        if n["patch"][0] == 252: k.bass("mp" if lt else "f", t, (.45 if lt else .8 if full else .68))
        else: v = 1 - (n["patch"][-1] - 15) / 42; k.snare("f" if v > .7 and not lt else "mp" if v > .35 else "p", t, (.12 + .40 * v) * (.65 if lt else 1.1 if full else 1.))
    for x, w in ((.235, "f"), (17.65, "ff"), (26.18, "ff"), (2.16, "f"), (21.24, "f"), (23.04, "ff"), (30.85, "f")):
        t = e.LOOP0 + x
        if inr(t) and not light(t): k.crash(w, t, .8 if w == "ff" else .5, 1.8 if w == "ff" else 1.)
    if inr(e.LOOP0 + 17.65): k.swell(e.LOOP0 + 17.65, .3)
