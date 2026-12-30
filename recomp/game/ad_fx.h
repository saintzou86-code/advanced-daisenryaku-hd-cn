/*
 * ad_fx.h - fire, smoke and earth of the battles, played from pictures (tools/hd/blasts.py), and bodies in flight, for ad_hd.c and ad_sea.c.
 */
#ifndef AD_FX_H
#define AD_FX_H

#include "ad_draw.h"

enum { FX_TANK, FX_AIR, FX_EARTH, FX_BOMB, FX_MUZZLE, FX_KINDS };

/* A battle begins. tint: the weather's light, NULL = fair. */
void ad_fx_start(const uint16_t *tint);
/* (x, y): the foot of what stands on the ground, the middle of a burst in the air, the mouth of a gun (flip: it fires to the right). */
void ad_fx_add(int what, float x, float y, float size, int flip, float angle, int rank, unsigned seed);
void ad_fx_strikes(float x, float y, float size, float dir, int rank, unsigned seed);      /* bullets that miss */
void ad_fx_run(float x, float y, float size, float heavy, float dir, int rank, unsigned seed, float later);       /* an aircraft strafes */
void ad_fx_tick(int ticks, float pan);                      /* pan: how far the camera moved everything */
void ad_fx_draw(const Canvas *c, int rank);
/* One picture, for effects that somebody else keeps; age in V-ints. 0 = over. */
int  ad_fx_show(const Canvas *c, int what, float age, float x, float y, float size, int flip, float angle, unsigned seed, float alpha);
int  ad_fx_muzzle(const Canvas *c, float age, float x, float y, float size, int flip, float angle, unsigned seed);
/* A jet of burning oil from (x, y) down to (x1, y1), of which the first `part` is there, its tail `rest` pixels from the nozzle. */
void ad_fx_flame(const Canvas *c, float x, float y, float x1, float y1, float part, float rest, float size, int age);
/* A picture that flies along (cs, sn), drawn facing left; len: its length in HD pixels. */
void ad_fx_body(const Canvas *c, const Image *im, float x, float y, float cs, float sn, float len, unsigned alpha);
void ad_fx_line(const Canvas *c, float x0, float y0, float x1, float y1, float r, uint32_t col, float alpha);     /* faint at (x0, y0) */
void ad_fx_light(const Canvas *c, float x, float y, float rx, float ry, float k);

#endif
