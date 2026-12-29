/*
 * ad_ground.h - the painted ground of the hex map (ad_ground.c) and the kinds of terrain.
 */
#ifndef AD_GROUND_H
#define AD_GROUND_H

#include "ad_hd.h"

#include <stdint.h>

/* Kinds, from the terrain's summer name (index into the ROM's 99 names, docs/notes/map.md). */
enum {
    T_NONE, T_NEUTRAL, T_PLAIN, T_FOREST, T_ROAD, T_ROUGH, T_DESERT, T_MOUNTAIN, T_RIVER, T_CITY, T_AIRPORT,
    T_CAPITAL, T_SEA, T_PORT, T_BRIDGE, T_SEABRIDGE, T_FORT, T_SWAMP, T_RAIL, T_RAILBRIDGE, T_SEARAILBRIDGE,
    T_SINK, T_BOCAGE, T_SHALLOWS, T_AUTOBAHN, T_KINDS
};
/* Ground lying on it now: weather and season change the name, not the kind. */
enum { W_DRY, W_MUD, W_SNOW };
typedef struct { uint8_t kind, broken, ice, weather; int8_t army; } Ground;
static inline int is_deck(int k) { return k == T_BRIDGE || k == T_SEABRIDGE || k == T_RAILBRIDGE || k == T_SEARAILBRIDGE; }
Ground ad_ground_name(unsigned name);                   /* of a terrain name index */

void ad_ground_init(void);                              /* once the art file is loaded; 0 images missing = off */
int  ad_ground_ready(void);
int  ad_ground_low(void);                               /* "地图细节": 1 low (standard), a calmer ground and lighter units; 0 as painted */
void ad_ground_detail(int low);
int  ad_ground_update(const AdMapView *w);              /* 1 = the view's ground has to be drawn again */
/* Units stand out from the map: a little less colour and light in the ground (-DAD_CALM_GROUND=0: as painted). A dark rim round the
 * units and more light on them were tried and are off (-DAD_UNIT_RIM=1). docs/notes/hd-art.md, "Units against the ground". */
#ifndef AD_CALM_GROUND
#define AD_CALM_GROUND 1
#endif
#ifndef AD_UNIT_RIM
#define AD_UNIT_RIM 0
#endif
int  ad_ground_draw(const AdMapView *w, const uint8_t *flags, uint32_t *out, int stride);   /* 1 = no hole left */
/* The strategic map of the enemy's turn: hex (X, Y) at screen (8 + 4X, 8 + 3Y), odd rows 2 px to the
 * right. out = 1280 x OVERVIEW_H HD pixels, 0 = off the map. Returns 1 when it was drawn anew. */
#define OVERVIEW_H (196 * 4)
int  ad_ground_overview(uint32_t *out);
/* For the minimap, as of the last ad_ground_update: the ground of a hex; its links as bits 0-5, directions in the ROM's order. */
Ground ad_ground_look(int idx);
enum { AD_LINK_ROAD, AD_LINK_RAIL, AD_LINK_RIVER, AD_LINK_BAHN };
int  ad_ground_links(int idx, int what);
void ad_hex_centre(int idx, float *x, float *y);        /* map pixels */
int  ad_hex_at(float x, float y);                       /* index into $FFA000, -1 outside */

#endif
