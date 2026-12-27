"""PAX ITALIANA: a serenade on the march. To 30.6 s two trumpet parts sing over trombones and horns (long, short, short); then the bass comes in, clarinets and flutes play the quick figures round the
same tune, and from 62 s the whole band. One pass is 78 s and does not need a second scoring."""
light = lambda x: False
def part(e, ch, n, t, d, m, p, g, L, soft):
    x = t - e.LOOP0; two = 30.6 < x < 61.9; big = 61.9 <= x < 74.5; coda = x >= 74.5; bass = two or big
    s_ = lambda stem, sus, stac: lambda pans, gg=1, oct=0, L=L: e.section(stem, sus, m, t, d, g * gg, pans, L, stac, oct=oct)
    tp, hn, tb, cl, pc = s_("trumpets", "tp_vib" if d > .42 else "tp_sus", "tp_stac"), s_("horns", "hn_sus", "hn_stac"), s_("trombones", "tb_sus", "tb_stac"), s_("clarinets", "cl_sus", "cl_stac"), s_("piccolo", "pc_sus", "pc_stac")
    fl = lambda pans, gg=1, oct=0: e.section("flutes", "fl_vib" if d > .42 else "fl_sus", m, t, d, g * gg, pans, L, "fl_stac" if m + oct > 66 else None, oct=oct); bell = lambda gg=1, oct=12: e.put("glockenspiel", *e.note("glock", m + oct, t, max(d, .5), 1, rel=.7), g * gg, .35)
    if ch in ("F1", "F6"):                      # the two voices of the tune
        s = -1 if ch == "F1" else 1
        tp((s * .12, s * .26), 1.05 if ch == "F1" else .85)
        if ch == "F1": cl((-.55,), .5, 12 if m < 74 else 0); tb((.2,), .55, 0 if m <= 65 else -12) if two or big else None
        else: hn((.42,), .6, 0 if m < 74 else -12)
        if big: fl((s * .3,), .7, 12); (pc((.45,), .7, 12), bell(.8)) if ch == "F1" else None
        elif not two and ch == "F1": bell(.45)
    elif ch == "F4" and p == 6:                 # the quick figures
        cl((-.5, .4), 1.15); fl((-.25, .2), 1.0); pc((.45,), .55, 12 if m < 82 else 0)
    elif ch in ("F2", "F4") or ch == "F5" and p == 2:          # long, short, short
        if ch == "F5" and m < 56 and not bass: e.section("tubas", "tu_sus", m - 12 if m >= 46 else m, t, d, g * .9, (0,), L, "tu_stac"); e.section("bassoons", "bn_sus", m, t, d, g * 1.1, (-.25, .25), L, "bn_stac")
        s = {"F2": .4, "F4": -.4, "F5": .1}[ch]; hn((s, s * .7), .9, 0 if m < 72 else -12); tb((-s,), .85, 0 if m <= 65 else -12)
        if d > .9: tp((s * .8,), .5, 0, .6) if 60 <= m <= 82 else None
    elif ch == "F5":                            # the bass
        e.section("tubas", "tu_sus", m, t, d, g, (-.08, .1), L, "tu_stac"); e.section("bassoons", "bn_sus", m + (12 if m < 34 else 0), t, d, g, (-.3, .3), L, "bn_stac")
        e.section("bass trombone", "tb_sus", m if m >= 34 else m + 12, t, d, g, (.42,), L, "tb_stac")
def drums(e, k, inr, light):
    i = 0
    for n in e.N["F3"]:
        if not inr(n["t"]): continue
        t = n["t"]; d = n["end"] - t; x = t - e.LOOP0; full = x > 30.6; p = n["tl"] < 20
        if not p: k.snare("mp", t, .26 * (1.1 if full else .9))
        elif d < .1: k.snare("f", t, .36)
        else:
            k.snare("f", t, .5); k.snare("p", t, .25, -.026); k.bass("f" if full else "mp", t, .75 if full else .62)
            if d > .75: k.crash("f" if full else "mp", t, .34 if full else .26, .9)
    for n in e.N["F5"]:
        if n["p"] == 1 and inr(n["t"]): k.bass("mp", n["t"], .42)
    for x, w in ((0, .6), (30.85, .7), (55.1, .6), (62.14, .8), (69.03, .7), (74.58, .5)):
        if inr(e.LOOP0 + x): k.crash("ff", e.LOOP0 + x, w, 2.)
    k.swell(e.LOOP0 + 62.14, .3) if inr(e.LOOP0 + 62.14) else None
