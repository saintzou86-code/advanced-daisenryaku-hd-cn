"""Command $81, the title: "Advanced Daisenryaku" over the map of Europe ($000B8C). Drums call, the brass comes in one above the other, one great chord, and the drums go away into the distance."""
EXTRA = ("P1", "P2", "P3"); light = lambda x: False
def part(e, ch, n, t, d, m, p, g, L, soft):
    if m < 20: return
    x = t - e.LOOP0; s_ = lambda stem, sus: lambda pans, gg=1, oct=0, L=L, d=d: e.section(stem, sus, m, t, d, g * gg, pans, L, None, oct=oct)
    if ch in ("F5", "F6") and x < 7: return     # the drums' notes
    if x > 7:                                   # the chord B A D G D G
        s_("trumpets", "tp_sus")((-.2, 0, .2), 1.2, 0 if m <= 84 else -12); s_("horns", "hn_sus")((-.4, -.25), 1., 0 if m <= 76 else -12); s_("trombones", "tb_sus")((.25, .4, .5), 1.2, 0 if m <= 65 else -12 if m <= 77 else -24); s_("flutes", "fl_sus")((-.3,), .6, 0 if m > 66 else 12)
        s_("tubas", "tu_sus")((0, .1), 1.2, -24 if m > 60 else -12); s_("clarinets", "cl_sus")((-.55,), .6)
    elif ch in ("F1", "F2", "F4"): {"F1": s_("trombones", "tb_sus"), "F2": s_("horns", "hn_sus"), "F4": s_("trumpets", "tp_sus")}[ch](((.2, .35, .5), (-.45, -.3, -.15), (-.1, .05, .15))[("F1", "F2", "F4").index(ch)], 1.)
    else: s_("clarinets", "cl_sus")((-.6, .6), .5, 0, .4)          # each one held on, softly, by the reeds
def drums(e, k, inr, light):
    run = 0
    for n in e.N["F3"]:
        t = n["t"]; d = n["end"] - t; x = t - e.LOOP0
        if not inr(t) or n["patch"][0] != 60: continue
        grow = .7 + .3 * min(1, x / 6.5)
        if d < .1: run += 1; k.snare("f", t, (.26 + .03 * run) * grow); k.snare("mp", t + .02, .16 * grow)
        else: run = 0; k.accent(t, 1.0 * grow); k.bass("ff" if d > .4 else "f", t, 1. * grow)
    t = e.LOOP0 + 7.25
    if inr(t): k.crash("ff", t, 1.1); k.crash("ff", t + .01, .8); k.bass("ff", t, 1.4); k.accent(t, 1.2); k.swell(t, .5)
    for n in e.N["F1"]:                         # the end: strokes that go away
        if round(n["m"]) < 20 and inr(n["t"]): v = 10 ** (-(n["tl"] - 8) * .75 * .8 / 20); k.bass("ff" if v > .3 else "f" if v > .1 else "mp", n["t"], 1.3 * v); k.bass("mp", n["t"] + .245, .5 * v)
