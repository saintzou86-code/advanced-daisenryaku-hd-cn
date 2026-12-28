/*
 * ad_music.h – the game's music by a military band, volumes of music and effects (ad_music.c).
 */
#ifndef AD_MUSIC_H
#define AD_MUSIC_H

#include <stdint.h>

/* The pieces of the listening page, in its order. */
enum { AD_TUNE_TITLE, AD_TUNE_GERMANY, AD_TUNE_ERIKA, AD_TUNE_PANZER, AD_TUNE_POLAND, AD_TUNE_FRANCE, AD_TUNE_BRITAIN, AD_TUNE_ITALY,
       AD_TUNE_SOVIET, AD_TUNE_USA, AD_TUNE_ENDING, AD_TUNES };
extern const char *const ad_tune_name[AD_TUNES];

int  ad_music_ready(void);                      /* the band's file is there */
int  ad_music_band(void);                       /* 1 = the band plays, 0 = the original sound */
void ad_music_set_band(int on);
int  ad_music_german(void);                     /* what the German army hears: 0 PAX GERMANA, 1 Erika, 2 Panzerlied, 3 in turn */
int  ad_music_german_next(int d);              /* the next one this music.bin has; the present one if there is no other */
void ad_music_set_german(int v);
int  ad_music_volume(void);                     /* 0-200, 100 as recorded */
void ad_music_set_volume(int pct);
int  ad_effect_volume(void);
void ad_effect_set_volume(int pct);

void ad_music_command(uint8_t cmd);             /* the 68000 is about to give the driver a command ($00857E) */
void ad_music_vint(void);
void ad_music_state_loaded(void);

/* Listening while the game stands still (ad_menu.c). */
int  ad_music_has(int tune, int original);
void ad_music_listen(int tune, int original);   /* -1 = stop */
int  ad_music_listening(void);                  /* the piece that plays now or -1 */
void ad_music_listen_frame(void);               /* 1/59.92 s of sound for the speakers */
void ad_music_listen_end(void);                 /* back to what the game was playing */

#endif
