/*
 * ad_menu.h – the port's own menu and keys (ad_menu.c) and what they switch.
 */
#ifndef AD_MENU_H
#define AD_MENU_H

#include <stdint.h>

enum { AD_KEY_FAST, AD_KEY_SPEED, AD_KEY_SAVE, AD_KEY_LOAD, AD_KEY_SLOT, AD_KEY_AUTO, AD_KEY_ZOOM, AD_KEY_ART, AD_KEY_COUNT };
int    ad_key_down(int action);
void   ad_menu_vint(void);
void   ad_menu_open_music(void);                        /* the music page, at the next frame */
double ad_menu_speed(void);                             /* speed the player asked for, 1 = normal */
void   ad_menu_row(int y, uint32_t *row, int width);    /* a short message over the HD frame */
enum { AD_SAY_EMPTY, AD_SAY_FULL, AD_SAY_TOMORROW, AD_SAY_OTHER_PLACE, AD_SAY_AUTO, AD_SAY_AUTO_NOTHING, AD_SAY_MERGE };
void   ad_menu_say(int what);                           /* shows one */
void   ad_menu_say_supplied(int units, unsigned cost);
void ad_menu_say_reward(unsigned type);

int  ad_state_possible(void);                           /* ad_spec.c */
int  ad_ff_turn(void);
void ad_ff_set_turn(int on);
int  ad_ff_turn_speed(void);                            /* 0 as the player, then 2x 4x 8x 16x 32x unlimited */
void ad_ff_set_turn_speed(int v);
int  ad_ff_cuts(void);                                  /* black screens at full speed */
void ad_ff_set_cuts(int on);
int  ad_hd_black(void);                                 /* ad_hd.c */
int  ad_ff_battle(void);                                /* 0 1x, 1 2x, 2 4x, 3 MAX */
void ad_ff_set_battle(int v);
int  ad_mapzoom_size(void);                             /* 0 near, 1 far, 2 the game's own map */
void ad_mapzoom_set_size(int size);
int  ad_mouse_on(void);
void ad_mouse_switch(int on);
int  ad_hd_on(void);
void ad_hd_toggle(void);
const uint32_t *ad_art(const char *name, int *w, int *h);   /* image of the art file or NULL */

#endif
