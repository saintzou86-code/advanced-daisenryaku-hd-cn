"""HIGHLAND LADDIE. The original already copies the bagpipe: the tune lies in the pipe's own range and holds B flat below. Pass 1: pipes, drones and drums alone, then with the brass.
Pass 2: a fife and drum band begins, the pipes come back at 16.8 s for the rest."""
light = lambda x: x < 16.75; NEXT = {}; _done = {}
def part(e, ch, n, t, d, m, p, g, L, soft):
    x = t - e.LOOP0; brass = x > 6.2
    if not NEXT:
        f = sorted(e.N["F1"], key=lambda q: q["t"]); NEXT.update({round(a["t"], 4): b["t"] - a["t"] for a, b in zip(f, f[1:])}); NEXT["last"] = {round(b["t"], 4): round(a["m"]) for a, b in zip(f, f[1:])}
    s_ = lambda stem, sus, stac: lambda pans, gg=1, oct=0, L=L: e.section(stem, sus, m, t, d, g * gg, pans, L, stac, oct=oct)
    tp, hn, tb, cl, pc = s_("trumpets", "tp_vib" if d > .6 else "tp_sus", "tp_stac"), s_("horns", "hn_sus", "hn_stac"), s_("trombones", "tb_sus", "tb_stac"), s_("clarinets", "cl_sus", "cl_stac"), s_("piccolo", "pc_sus", "pc_stac")
    fl = lambda pans, gg=1, oct=0: e.section("flutes", "fl_vib" if d > .6 else "fl_sus", m, t, d, g * gg, pans, L, "fl_stac" if m + oct > 66 else None, oct=oct)
    if ch == "F1":
        if soft:
            fl((-.3, -.1, .15), 1.7, 0 if m >= 72 else 12); pc((.4, .25), 1.2, 12); cl((-.5,), .9)
            if brass: tp((.05,), .7)
        else:                                   # the pipe has one loudness and no pauses: every note lasts until the next, a grace note parts the same one twice and marks the beat
            full = min(NEXT.get(round(t, 4), d), .8); same = NEXT["last"].get(round(t, 4)) == m; beat = abs((x + .33) / .66 - round((x + .33) / .66)) < .06
            for k, (pan, cents, late) in enumerate(((-.3, -4, .004), (.0, 1, 0.), (.3, 5, .009))):
                t2, d2 = t + late, full
                if (same or beat and d > .2) and m < 82:
                    y, a = e.note("pipe", 80 if m < 79 else 82, t2, .024, 1, cents=cents, rel=.006, att=.003); e.put("pipes", y, a, .5, pan); t2 += .027; d2 -= .027
                y, a = e.note("pipe", m, t2, d2 - .006, 1, cents=cents, rel=.012, att=.005); e.put("pipes", y, a, .58, pan)
            if x > 16.75: cl((-.55,), .5); fl((-.35,), .5, 12); pc((.45,), .5, 12)
    elif p == 3: pass                           # the held B flat: the drones below
    elif ch == "F2":
        k = .75 if soft else 1.; e.section("tubas", "tu_sus", m, t, d, g * k, (-.08, .1), L * k, "tu_stac"); e.section("bassoons", "bn_sus", m, t, d, g, (-.3, .3), L, "bn_stac")
        if not soft: e.section("bass trombone", "tb_sus", m, t, d, g, (.42,), L, "tb_stac")
    elif ch in ("F5", "F6"):
        s = 1 if ch == "F5" else -1
        if p == 9: hn((s * .42, s * .28), 1. if not soft else .8); tb((s * .5, s * .35), .9 if not soft else .5, 0 if m <= 65 else -12)
        elif p == 10: tp((s * .3, s * .15), .95 if not soft else .7); hn((s * .45,), .5, -12 if m > 74 else 0)
def drums(e, k, inr, light):
    a = 16.45 if light(e.LOOP0 + 1) else -.03
    if inr(e.LOOP0) :                           # drones: two tenors and a bass, as long as the pipes play
        for m, c, pan, g in ((58, -3, -.25, .7), (58, 4, .25, .7), (46, 0, .05, 1.1)): e.put("drones", e.drone(m, e.PERIOD - a + .06, c), e.LOOP0 + a, g, pan)
    elif e.SEG[0] > e.LOOP0 + 30:               # the opening: from the first note of the pipes to the first full pass
        for m, c, pan, g in ((58, -3, -.25, .7), (58, 4, .25, .7), (46, 0, .05, 1.1)): e.put("drones", e.drone(m, e.SEG[1] - 28.75 + .06, c), 28.75, g, pan)
    for n in e.N["F3"]:
        if not inr(n["t"]): continue
        t = n["t"]; x = t - e.LOOP0; lt = light(t); full = x > 16.75
        if n["patch"][0] == 252: k.bass("f" if not lt else "mp", t, .75 if full else .6)
        elif n["patch"][-1] < 18: k.snare("f", t, .46 * (.8 if lt else 1.08 if full else 1)); k.snare("p", t, .2, -.022)
        else: k.snare("mp", t, .22 * (.8 if lt else 1.1 if full else 1))
    for x in (6.27, 16.82, 22.1, 27.38, 32.66):
        t = e.LOOP0 + x
        if inr(t) and not light(t): k.crash("ff" if x in (16.82, 27.38) else "f", t, .7 if x in (16.82, 27.38) else .5, 1.5)
