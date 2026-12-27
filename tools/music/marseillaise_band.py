"""LA MARSEILLAISE. One pass has its own shape: the opening in full brass, the dark middle for reeds and horns, the bugles, then "Aux armes" twice with everybody."""
EXTRA = ("P1", "P2"); light = lambda x: False
dark = lambda x: 16.6 < x < 22.25; armes = lambda x: x >= 22.25; again = lambda x: x > 39.9
def part(e, ch, n, t, d, m, p, g, L, soft):
    x = t - e.LOOP0
    s_ = lambda stem, sus, stac: lambda pans, gg=1, oct=0, L=L: e.section(stem, sus, m, t, d, g * gg, pans, L, stac, oct=oct)
    tp, hn, tb, cl, pc = s_("trumpets", "tp_vib" if d > .7 else "tp_sus", "tp_stac"), s_("horns", "hn_sus", "hn_stac"), s_("trombones", "tb_sus", "tb_stac"), s_("clarinets", "cl_sus", "cl_stac"), s_("piccolo", "pc_sus", "pc_stac")
    fl = lambda pans, gg=1, oct=0: e.section("flutes", "fl_vib" if d > .6 else "fl_sus", m, t, d, g * gg, pans, L, "fl_stac" if m + oct > 66 else None, oct=oct); bell = lambda gg=1, oct=12: e.put("glockenspiel", *e.note("glock", m + oct, t, max(d, .5), 1, rel=.7), g * gg, .35)
    if ch == "F1":                              # the tune
        if dark(x): cl((-.5, -.35, -.2), 1.3); fl((-.3, -.1), 1.1, 12); hn((.2,), .5, 0, .4)
        else:
            tp((-.14, 0, .16), 1.0 if not again(x) else 1.1); cl((-.55, -.4), .6)
            if armes(x): pc((.45,), .7, 12); fl((-.35, -.22), .7, 12); bell(.9)
            if again(x) and m <= 77: hn((-.45, -.3), .7, -12)
    elif p == 5: tp((-.3, .3), .75, 0); tb((.3,), .6, -12)          # the bugles
    elif ch in ("F4", "F5"):
        s = -1 if ch == "F4" else 1
        if dark(x): hn((s * .4,), .6, 0, .4); cl((s * .6,), .5)
        else:
            hn((s * .42, s * .28), 1.); cl((s * .6,), .45)
            if m <= 65: tb((s * .5,), .7)
            elif armes(x): tp((s * .4,), .5, 0, .6)
    elif ch == "F6":
        if dark(x): hn((.1,), .5, 0, .4)
        else: tb((.2, .38), 1.) if m <= 66 else hn((.3,), .7)
    elif ch == "F2":                            # the bass
        q = .6 if dark(x) else 1.; e.section("tubas", "tu_sus", m, t, d, g * q, (-.08, .1), L * q, "tu_stac"); e.section("bassoons", "bn_sus", m + (12 if m < 34 else 0), t, d, g * (1.5 if dark(x) else 1), (-.3, .3), L, "bn_stac")
        if m >= 34 and not dark(x): e.section("bass trombone", "tb_sus", m, t, d, g, (.42,), L, "tb_stac")
    elif ch in ("P1", "P2") and not dark(x): cl((-.65 if ch == "P1" else .65,), .4); fl((.1,), .25, 12) if d > .5 and m > 58 else None
def drums(e, k, inr, light):
    big = {round(n["t"], 1) for n in e.N["P4"] if n["tl"] <= 2 and n["end"] - n["t"] > .5}; run = []
    for n in e.N["F3"]:
        if not inr(n["t"]): continue
        t, p = n["t"], n["p"]; x = t - e.LOOP0
        if p == 8:
            if run and t - run[-1] < .06: run.append(t)
            else: run = [t]
            i = len(run); grow = min(1., .5 + i * .018); k.snare("f" if i % 4 == 1 else "mp", t, (.42 if i % 4 == 1 else .26) * grow)          # the roll swells into the next beat
        elif p == 7:
            k.accent(t, .9); k.bass("f", t, .9); loud = min(abs(round(t, 1) - b) for b in big) < .11; k.crash("ff" if loud and armes(x) else "f", t, .75 if loud and armes(x) else .55 if loud else .4, 1.5 if loud else .7)
        elif p == 9: k.bass("f", t, .75); k.snare("f", t, .40)
        elif p == 10: k.bass("mp", t, .5)
        elif p == 11: k.crash("mp", t, .3, 1.); k.snare("p", t, .3)
        elif p == 12: k.snare("f", t, .48); k.bass("mp", t, .4)
    k.swell(e.LOOP0 + 23.88, .3) if inr(e.LOOP0 + 23.88) else None; k.swell(e.LOOP0 + 41.57, .3) if inr(e.LOOP0 + 41.57) else None
    if inr(e.LOOP0): k.crash("f", e.LOOP0, .6, 1.4)
