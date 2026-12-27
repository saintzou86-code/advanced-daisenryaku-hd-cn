"""GLORIOUS DAY (the Polish army's tune). One pass has three verses of its own: trumpets with horns an octave below; the same with flutes and piccolo on top; from 46.6 s on the whole band,
the tune answered from horn to trombone as in the original's echoes. The fife figure over it is the original's PSG."""
FULL = 46.6; EXTRA = ("P1", "P2")
light = lambda x: False
def part(e, ch, n, t, d, m, p, g, L, soft):
    x = t - e.LOOP0; full = x > FULL; second = 26 < x < FULL
    s_ = lambda stem, sus, stac: lambda pans, gg=1, oct=0, L=L: e.section(stem, sus, m, t, d, g * gg, pans, L, stac, oct=oct)
    tp, hn, tb, cl, pc = s_("trumpets", "tp_vib" if d > .9 else "tp_sus", "tp_stac"), s_("horns", "hn_sus", "hn_stac"), s_("trombones", "tb_sus", "tb_stac"), s_("clarinets", "cl_sus", "cl_stac"), s_("piccolo", "pc_sus", "pc_stac")
    fl = lambda pans, gg=1, oct=0: e.section("flutes", "fl_vib" if d > .6 else "fl_sus", m, t, d, g * gg, pans, L, "fl_stac" if m + oct > 66 else None, oct=oct); bell = lambda gg=1, oct=0: e.put("glockenspiel", *e.note("glock", m + oct, t, max(d, .5), 1, rel=.7), g * gg, .35)
    if ch == "F4":                              # the tune
        if p == 7: tp((-.12, .04, .18)); cl((-.55, -.4), .5); (fl((-.3, -.2), .7, 12 if m < 82 else 0), bell(.8)) if second else None
        else: tp((-.15, 0, .15), 1.1); tb((.25, .4), .8, -12); cl((-.55, -.4), .7, 12 if m < 74 else 0)
    elif ch == "F5":
        if p == 8: hn((-.4, -.25), 1.0) if m <= 77 else tp((-.4,), .5)          # the same an octave lower, a tenth of a second later
        else: fl((-.3, -.18), 1.2, -12); pc((.4,), .5, 0 if m <= 98 else -12); bell(1., 0)
    elif ch in ("F1", "F2"):
        s = -1 if ch == "F1" else 1
        if p == 2: cl((s * .5,), .85); fl((s * .3,), .8, 0); tp((s * .45,), .45, 0, .4) if d > .15 else None
        elif ch == "F1": hn((-.45, -.3), .75)
        else: cl((.5,), .6, 0); hn((.35,), .4)
    elif ch == "F6":
        if p == 10:                             # the chip sounds an octave below the written note
            e.section("tubas", "tu_sus", m - 12, t, d, g, (-.08, .1), L, "tu_stac"); e.section("bassoons", "bn_sus", m - 12 + (12 if m < 46 else 0), t, d, g, (-.3, .3), L, "bn_stac"); e.section("bass trombone", "tb_sus", m - 12 if m >= 46 else m, t, d, g, (.42,), L, "tb_stac") if full or second else None
        else: tb((.45,), .5, 0) if m <= 65 else hn((.45,), .4)
    elif ch == "P1": pc((.45,), .5 if full else .75, 0) if m <= 103 else None
    elif ch == "P2": hn((-.5, .3), .32, 0, .35)
def drums(e, k, inr, light):
    beat = [(n["t"], n["tl"]) for n in e.N["P4"] if n["tl"] <= 5 and n["end"] - n["t"] > .05 and inr(n["t"])]
    for n in e.N["F3"]:
        if not inr(n["t"]): continue
        t, dur, x = n["t"], n["end"] - n["t"], n["t"] - e.LOOP0; full = x > FULL
        if n["p"] == 6: k.bass("f", t, .62 if full else .5); k.snare("f", t, .42)
        else:
            on = min((abs(t - u) for u, q in beat if q == 2), default=9) < .04 or (not beat and False)
            k.snare("f" if on or dur > .18 else "mp", t, (.40 if on else .34 if dur > .18 else .24) * (1.15 if full else 1))
    B = .42857; q = 0                           # bass drum on one and three, all through; the original beats them on its noise channel
    while q * 2 * B < e.PERIOD - .01:
        t = e.LOOP0 + q * 2 * B; x = q * 2 * B
        if inr(t):
            k.bass("f" if x > FULL else "mp", t, .8 if x > FULL else .55)
            if q % 2 == 0 and x > FULL - .1: k.crash("f", t, .42, .8)
            elif q % 4 == 0 and 26 < x < FULL: k.crash("mp", t, .35, .7)
        q += 1
    for x in (0., 47.13, 60.84): k.crash("ff", e.LOOP0 + x, .8, 2.) if inr(e.LOOP0 + x) else None
