/*
 * ad_hd.h – shared by ad_mapzoom.c (where the map area is) and ad_hd.c (full-colour art).
 */
#ifndef AD_HD_H
#define AD_HD_H

#include "genesis_vdp.h"

#include <stdint.h>

#define AD_MAP_SPRITES 24
enum { AD_SPR_CURSOR, AD_SPR_UNIT, AD_SPR_EFFECT };
typedef struct { int x, y; unsigned attr; int kind; } AdMapSprite;   /* map pixels */

typedef struct {
    int x0, y0, w, h;             /* area in map pixels */
    int zf;                       /* map pixels per screen pixel: 1 near, 2 far */
    const uint8_t *flags;         /* $FF7000 as the picture shows it (ad_map_flags) */
    const uint8_t *planes;        /* plane A of the area, one byte per map pixel (bit 6 = opaque) */
    int stride;
    int sprites;
    AdMapSprite sprite[AD_MAP_SPRITES];
} AdMapView;

/* First line of an HD frame; view = NULL when the zoomed map is not on screen. */
void ad_hd_frame(const GVDP *v, const AdMapView *view);
/* A battle sprite that is drawn as art (screen x/y of its top-left)? */
int ad_hd_hides_sprite(int x, int y, unsigned size, unsigned attr);
int ad_hd_covers(int line);    /* the art fills this line completely */
void ad_hd_vint(void);

/* The game fades by lowering the palette, each colour on its own: red first, then green, then blue.
 * Every screen's palette holds pure white, so the highest level of each colour tells how far it is.
 * tab[0..2] = red, green, blue of a full-brightness pixel -> now. Returns 0 black, 1 fading, 2 full. */
int ad_fade_tables(const GVDP *v, uint8_t tab[3][256]);

int ad_mapzoom_joins(unsigned idx, int k, unsigned *nbr);
int ad_mapzoom_ui_dx(void);

/* ad_pool.c: fn(ctx, 0..n-1) on several threads, returns when all are done. */
void ad_parallel(int n, void (*fn)(void *ctx, int i), void *ctx);

#endif
