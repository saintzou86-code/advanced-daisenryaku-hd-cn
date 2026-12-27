"""PAX GERMANA. Pass 1: trumpets lead, everybody plays. Pass 2: the reeds, flutes and horns have the first half, the drums hold back; from the crash on the whole band."""
import numpy as np
CRASH = 22.40                                   # seconds into the pass
light = lambda x: x < CRASH - .03               # what pass 2 plays softly
def part(e, ch, n, t, d, m, p, g, L, soft):
    s_ = lambda stem, sus, stac: lambda pans, gg=1, oct=0: e.section(stem, sus, m, t, d, g * gg, pans, L, stac if m + oct > 50 or stem in ("trombones", "horns") else None, oct=oct)
    tp, hn, tb, cl = s_("trumpets", "tp_vib" if d > .6 else "tp_sus", "tp_stac"), s_("horns", "hn_sus", "hn_stac"), s_("trombones", "tb_sus", "tb_stac"), s_("clarinets", "cl_sus", "cl_stac"); pc = s_("piccolo", "pc_sus", "pc_stac")
    fl = lambda pans, gg=1, oct=0: e.section("flutes", "fl_vib" if d > .6 else "fl_sus", m, t, d, g * gg, pans, L, "fl_stac" if m + oct > 66 else None, oct=oct); bell = lambda gg=1, oct=12: e.put("glockenspiel", *e.note("glock", m + oct, t, max(d, .5), 1, rel=.7), g * gg, .35)
    if soft:
        if ch == "F1":
            if p == 2: hn((-.45, -.3), .8); cl((-.6, -.5), 1.0); fl((-.25,), .8, 12)
            else: cl((-.6, -.45, -.2), 2.0, 12 if m < 62 else 0); fl((-.35, -.2, .1), 2.0, 12); hn((-.3, .2), .55)
        elif ch == "F2": (cl((-.5, .3), 1.2), hn((.3,), .4)) if p == 1 else (hn((-.4, .3), .7), cl((.4,), .6))
        elif ch in ("F4", "F5"):
            s = -1 if ch == "F4" else 1
            if p == 6: cl((s * .6, s * .45), 1.2); fl((s * .3,), .9, 12 if m < 60 else 0)
            else: hn((s * .4, s * .25), .6)
        else: e.section("tubas", "tu_sus", m, t, d, g * .6, (0,), .5, "tu_stac"); e.section("bassoons", "bn_sus", m + (12 if m < 34 else 0), t, d, g * 1.7, (-.3, .3), L, "bn_stac")
    elif ch == "F1":
        if p == 2: hn((-.45, -.3, -.15)); tb((.25, .4), .75); cl((-.6, -.5), .5)
        else:
            tp((-.12, .02, .16)); cl((-.6, -.45), .55, 12 if m < 70 else 0)
            if p == 1: pc((.45,), .6, 24 if m < 66 else 12); fl((-.35, -.25), .5, 12); bell()
    elif ch == "F2":
        if m >= 74: pc((.45,), .9, 12); fl((-.35, -.25), 1.0); cl((-.6, -.45), .8, -12 if m > 80 else 0); bell(.8, 0 if m >= 79 else 12)
        elif p == 1: tp((.3, -.3), .8); cl((-.55,), .5)
        elif p == 3: tb((.3, .45)); hn((-.4,), .7)
        else: hn((-.4, -.2), .9); cl((-.6, -.5), .6)
    elif ch in ("F4", "F5"):
        s = -1 if ch == "F4" else 1
        if p == 6: cl((s * .6, s * .45), 1.0); fl((s * .3,), .6, 12 if m < 60 else 0)
        elif p == 0: hn((s * .4, s * .25), .9); tb((s * .5,), .8) if m <= 66 else tp((s * .3,), .6)
        elif p == 3: tb((s * .45, s * .3), 1.0) if m <= 66 else tp((s * .3,), .8); hn((s * .5,), .7)
        else: tb((s * .5, s * .35), .9); hn((s * .3,), .7)
    elif p == 6: cl((-.6, -.4, .4), 1.0); fl((-.3, .3), .9, 12)
    else:
        e.section("tubas", "tu_sus", m, t, d, g, (-.08, .1), L, "tu_stac"); e.section("bassoons", "bn_sus", m + (12 if m < 34 else 0), t, d, g, (-.3, .3), L, "bn_stac")
        if m >= 34: e.section("bass trombone", "tb_sus", m, t, d, g, (.42,), L, "tb_stac")
def drums(e, k, inr, light):
    big = [n for n in e.N["F3"] if inr(n["t"])]; bt = [n["t"] for n in big]
    for n in big:
        t, dur = n["t"], n["end"] - n["t"]; soft = e.db(-(n["tl"] - 14) * .85); lt = light(t) and t - e.LOOP0 < 20.9
        if n["p"] == 5: k.crash("ff", t, 1.); k.bass("ff", t, 1.); k.snare("ff", t, .8)
        elif dur < .15 and n["tl"] > 14: k.roll(t, .123, soft ** .75 * (.6 if light(t) else 1), "f" if n["tl"] < 22 else "mp")
        elif lt: k.snare("mp", t, .5); k.bass("mp", t, .5) if dur > .2 else None
        elif dur < .15: k.snare("f", t, .6)
        else:
            k.accent(t); k.bass("f", t, .95); first = not any(0 < t - u < .75 for u in bt)
            if first or dur > .44: k.crash("f", t, .6 if first else .42, 1.1)
    for t in sorted({round(n["t"], 2) for c in ("P2", "P3") for n in e.N[c] if inr(n["t"])}):
        if min((abs(t - u) for u in bt), default=9) > .05: k.snare("mp", t, .26 if light(t) else .34)
    for n in e.N["F6"]:
        if inr(n["t"]) and n["end"] - n["t"] > .1 and min((abs(n["t"] - u) for u in bt), default=9) > .3 and n["t"] - e.LOOP0 > CRASH: k.bass("mp", n["t"], .42)
