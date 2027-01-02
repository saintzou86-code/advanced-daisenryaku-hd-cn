/*
 * ad_extra.h – rules the port adds to the game (ad_extra.c).
 */
#ifndef AD_EXTRA_H
#define AD_EXTRA_H

#include <stdint.h>

enum { AD_EXTRA_RING, AD_EXTRA_HANGAR, AD_EXTRA_SUPPLY, AD_EXTRA_LIMIT, AD_EXTRA_SHOP, AD_EXTRA_VEHICLE, AD_EXTRA_EVOLVE, AD_EXTRA_GUN, AD_EXTRA_MOBILE, AD_EXTRA_REWARD, AD_EXTRA_AIRZOC, AD_EXTRA_SCOUT, AD_EXTRAS };
int  ad_vehicle_partner(const uint8_t *unit);   /* on foot: its vehicle's type, riding: the unit's own type; 0 = none */
int  ad_unit_gun(const uint8_t *unit);          /* type of the anti-tank gun an infantry unit owns, 0 = none */
int  ad_gun_shown(int defender);                /* the battle on screen: the side fights with this gun, 0 = as itself */
void ad_extra_auto(void);                       /* the game's automation, at the map loop's next pass */
void ad_extra_map_start(void);                  /* a map begins */
void ad_extra_map(void);                        /* a pass of the map loop */
#define AD_WORD_GLYPH 30000                     /* unused 16x16 glyphs of the translated image, two per word of ad_words.h */
#define AD_WORDS      6
#define AD_WORD_ROM   (0x210000u + 32u * AD_WORD_GLYPH)
#define AD_HANGAR_BLOCK (8 + 8 * 226)           /* the stored units that have no place in the game's RAM */
void ad_hangar_out(uint8_t *block);
void ad_hangar_in(const uint8_t *block);        /* NULL = none */
void ad_hangar_state_loaded(void);
void ad_extra_list_before(void);                /* the list engine's d-pad */
void ad_extra_list_after(void);
void ad_extra_jump(int x, int y);               /* from the map loop: cursor and view to a hex */
int  ad_extra_units(int *limit);                /* units of the army in play that count against its limit, -1 = the computer's */
int  ad_extra_on(int which);
void ad_extra_set(int which, int on);
int  ad_extra_friend(int army, int other);      /* 1 = the same army or no enemy of it */
int  ad_extra_hook(uint32_t pc);                /* 1 = implicit RTS */

#endif
