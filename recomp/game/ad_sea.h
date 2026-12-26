/*
 * ad_sea.h - ships, the water round them, gunfire and hits of the sea battles (ad_sea.c), for ad_hd.c.
 */
#ifndef AD_SEA_H
#define AD_SEA_H

#include "ad_draw.h"

/* Places on a ship, on the 1280x728 field; k = HD pixels per metre there. */
typedef struct { float x, y, k; } SeaPoint;
enum { SEA_MAIN, SEA_SECOND, SEA_LIGHT, SEA_TUBES, SEA_FIRES, SEA_SMOKE, SEA_LINE, SEA_HITS, SEA_FLOOR, SEA_LISTS };
enum { SEA_FAIR, SEA_ROUGH, SEA_ICE, SEA_HARBOUR };

/* A battle begins. tint: the weather's light, NULL = fair. */
void ad_sea_start(int rough, int ice, const uint16_t *tint);
/* right: 0 the ship on the left, 1 on the right; low: the submarine side on. 0 = no picture. */
int  ad_sea_ship(int right, unsigned type, int low);
int  ad_sea_points(int right, int list);                            /* how many */
SeaPoint ad_sea_point(int right, int list, int i);                  /* i: any number */
const Image *ad_sea_backdrop(int kind);                             /* 1280x728, alpha as in tools/hd/grounds.py */

void ad_sea_tick(int ticks);
/* What moves with the camera in a distant fight: everything of one side is dx HD pixels from its place. */
void ad_sea_draw_water(const Canvas *c, int right, int dx);
void ad_sea_draw_ship(const Canvas *c, int right, int dx, int pose);
void ad_sea_draw_wake(const Canvas *c, const float *x, const float *y, int n, float k);
void ad_sea_draw_effects(const Canvas *c, int behind, const int dx[2]);

/* power: calibre against a 120 mm gun. (cs, sn): where the round goes. */
void ad_sea_gun(int right, float x, float y, float cs, float sn, float k, float power);
void ad_sea_burst(int right, int place, float power);
void ad_sea_column(int right, float x, float y, float size, int behind);

#endif
