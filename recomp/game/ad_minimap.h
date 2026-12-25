/* ad_minimap.h - small map beside the status bar (ad_minimap.c). */
#ifndef AD_MINIMAP_H
#define AD_MINIMAP_H

#include "ad_hd.h"

void ad_minimap_frame(const GVDP *v, const AdMapView *view, int margin);
void ad_minimap_row(int y, int width, int margin, const uint8_t *sprite, uint32_t *row);
void ad_minimap_mouse(int *gx, int gy);
int  ad_minimap_hex(float x, float y, int *hx, int *hy);     /* HD pixels of the frame; 0 = not on the minimap */
int  ad_minimap_on(void);
void ad_minimap_switch(int on);
int  ad_mapzoom_active(void);           /* ad_mapzoom.c */

#endif
