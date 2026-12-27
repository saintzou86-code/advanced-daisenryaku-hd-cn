"""US ARTILLERY MARCH (the Caissons), after the manner of an American concert band: bright trumpets in three parts, the trombones' own line against them, bass drum and cymbals together on every beat.
Pass 2 begins with clarinets, flutes and a piccolo alone over light drums, trombones for the answer; from "hi, hi, hee" on everybody."""
light = lambda x: x < 15.7
def part(e, ch, n, t, d, m, p, g, L, soft):
    x = t - e.LOOP0; answer = 8.4 < x < 15.7; end = x >= 15.7
    s_ = lambda stem, sus, stac: lambda pans, gg=1, oct=0, L=L: e.section(stem, sus, m, t, d, g * gg, pans, L, stac, oct=oct)
    tp, hn, tb, cl, pc = s_("trumpets", "tp_vib" if d > .6 else "tp_sus", "tp_stac"), s_("horns", "hn_sus", "hn_stac"), s_("trombones", "tb_sus", "tb_stac"), s_("clarinets", "cl_sus", "cl_stac"), s_("piccolo", "pc_sus", "pc_stac")
    fl = lambda pans, gg=1, oct=0: e.section("flutes", "fl_vib" if d > .6 else "fl_sus", m, t, d, g * gg, pans, L, "fl_stac" if m + oct > 66 else None, oct=oct); bell = lambda gg=1, oct=12: e.put("glockenspiel", *e.note("glock", m + oct, t, max(d, .5), 1, rel=.7), g * gg, .35)
    up = 12 if m < 74 else 0
    if ch == "F1":
        if soft and not answer: cl((-.5, -.35, -.2), 1.7, up); fl((-.3, -.1), 1.5, 12); pc((.4,), 1.1, 24 if m < 68 else 12); bell(.8)
        elif soft: hn((-.4, -.25), 1.1); tb((.25, .4), 1., 0 if m < 66 else -12); cl((-.5,), .8, up)
        else:
            tp((-.14, 0, .16), 1.05); cl((-.55, -.4), .6, up)
            if not answer: pc((.45,), .7, 24 if m < 68 else 12); fl((-.35, -.2), .6, 12); bell(.8)
    elif ch in ("F4", "F5"):                    # second and third part, note for note with the tune
        s = -1 if ch == "F4" else 1
        if soft and not answer: cl((s * .55,), 1.1); hn((s * .3,), .35)
        elif soft: hn((s * .45,), .8, 0 if m < 74 else -12)
        else: tp((s * .34,), .7) if ch == "F4" or end else None; hn((s * .45, s * .3), .75, 0 if m < 76 else -12); tb((s * .5,), .6, 0) if m <= 65 else None
    elif ch == "F6":                            # the counter line
        tb((.3, .42, .2), 1.25, 0 if m <= 65 else -12); hn((-.2,), .5)
        if soft: e.section("bassoons", "bn_sus", m, t, d, g * 1.5, (-.2,), L, "bn_stac")
    elif ch == "F2":
        k = .7 if soft else 1.; e.section("tubas", "tu_sus", m, t, d, g * k, (-.08, .1), L * k, "tu_stac"); e.section("bassoons", "bn_sus", m + (12 if m < 34 else 0), t, d, g, (-.3, .3), L, "bn_stac")
        if not soft and m >= 34: e.section("bass trombone", "tb_sus", m, t, d, g, (.42,), L, "tb_stac")
def drums(e, k, inr, light):
    fast = 0
    for n in e.N["F3"]:
        if not inr(n["t"]): continue
        t = n["t"]; x = t - e.LOOP0; lt = light(t); full = x > 15.7; v = n["patch"][-1]
        if n["end"] - t < .04: fast += 1; k.snare("mp", t, .2 + .025 * min(fast, 10)); continue
        fast = 0; w = {12: .55, 16: .40}.get(n["tl"], .27); k.snare("f" if w > .35 and not lt else "mp", t, w * (.62 if lt else 1.08 if full else 1.))
        if n["tl"] == 12: k.bass("f", t, .6)
    for i, n in enumerate(n for n in e.N["P4"] if n["end"] - n["t"] > .2):
        t = n["t"]
        if inr(t):
            lt = light(t); full = t - e.LOOP0 > 15.7; k.bass("mp" if lt else "f", t, .45 if lt else .8 if full else .68)
            if not lt: k.crash("f" if n["tl"] <= 3 else "mp", t, .30 if full else .22, .42)
    for x, w in ((1.81, .7), (9.03, .5), (16.27, .8), (23.49, .8)):
        t = e.LOOP0 + x
        if inr(t) and not light(t): k.crash("ff", t, w, 1.7)
