/*
 * ad_extra.c – rules the port adds to the game (docs/notes/controls.md, "Rules of the port").
 *
 *   airfield ring   aircraft beside an own or allied airfield get fuel and ammunition (Esc menu, default off)
 *   quick march     Move, then a hex out of range: the game asks whether it becomes the march goal
 *   hangar          units are stored outside the unit limit and sent out again later (Esc menu, default off)
 *   limit           units not sent out yet do not count against the unit limit (Esc menu, default off)
 *   shop            all developed transports and towed anti-tank guns are on sale (Esc menu, default off)
 *   vehicle         infantry and towed guns own a vehicle and turn into it (Esc menu, default off)
 *   reward          a captured unit for a campaign map won (Esc menu, default on)
 *   scout           armoured cars and scouting aircraft move in several steps (Esc menu, default off)
 *   airzoc          aircraft do not stop units on the ground and at sea (Esc menu, default on)
 *
 * AD_FEATURES=ring,hangar,limit,shop,vehicle,scout sets the switches for one launch (tests).
 */
#include "ad_extra.h"
#include "ad_menu.h"
#include "ad_words.h"
#include "genesis_runtime.h"

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

extern uint8_t g_ram[0x010000];
extern uint8_t g_rom[0x400000];

const char *ad_port_setting(const char *key);           /* ad_lang.c */
void ad_port_store(const char *key, const char *value);

#define R_ARMIES   0xC800u      /* 8 records of $20 bytes; +$B: bit n = army n is no enemy */
#define R_ARMY     0xCC17u
#define R_MAP_X0   0xCC20u      /* X0, Y0, X1, Y1; the last two exclusive */
#define R_UNIT_PTR 0xCD0Cu
#define R_ORDER    0xCD48u      /* 1 = choosing where to move */
#define R_TERRAIN  0xA000u      /* 64 bytes per row */
#define R_REACH    0x7000u      /* per hex: bit 0 reached by the flood, bit 6 the unit may move there */
#define R_COST     0x5000u      /* per hex: movement or fuel to get there */

/* ==== switches ==== */

static const char *const s_name[AD_EXTRAS] = { [AD_EXTRA_RING] = "ring", [AD_EXTRA_HANGAR] = "hangar", [AD_EXTRA_SUPPLY] = "supply",
                                               [AD_EXTRA_LIMIT] = "limit", [AD_EXTRA_SHOP] = "shop", [AD_EXTRA_VEHICLE] = "vehicle",
                                               [AD_EXTRA_EVOLVE] = "evolve", [AD_EXTRA_GUN] = "gun", [AD_EXTRA_MOBILE] = "mobile", [AD_EXTRA_REWARD] = "reward",
                                               [AD_EXTRA_AIRZOC] = "airzoc", [AD_EXTRA_SCOUT] = "scout" };
static const char *const s_key[AD_EXTRAS] = { [AD_EXTRA_RING] = "airfield_ring", [AD_EXTRA_HANGAR] = "hangar", [AD_EXTRA_SUPPLY] = "turn_supply",
                                              [AD_EXTRA_LIMIT] = "limit_field_only", [AD_EXTRA_SHOP] = "all_transports",
                                              [AD_EXTRA_VEHICLE] = "unit_vehicles", [AD_EXTRA_EVOLVE] = "evolve_keeps_experience",
                                              [AD_EXTRA_GUN] = "infantry_guns", [AD_EXTRA_MOBILE] = "destroyers_fire_after_moving",
                                              [AD_EXTRA_REWARD] = "campaign_rewards", [AD_EXTRA_AIRZOC] = "air_no_zoc", [AD_EXTRA_SCOUT] = "scouts_move_on" };
static int s_on[AD_EXTRAS];

int ad_extra_on(int which)
{
    static int init;
    if (!init) {
        const char *e = getenv("AD_FEATURES");
        init = 1;
        for (int i = 0; i < AD_EXTRAS; i++) {
            const char *v = ad_port_setting(s_key[i]);
            s_on[i] = e ? strstr(e, s_name[i]) != NULL : v ? !strcmp(v, "on") : i == AD_EXTRA_REWARD || i == AD_EXTRA_AIRZOC;
        }
    }
    return s_on[which];
}
void ad_extra_set(int which, int on)
{
    ad_extra_on(which);
    s_on[which] = on;
    ad_port_store(s_key[which], on ? "on" : "off");
}

/* ==== helpers ==== */

static unsigned rw(unsigned a) { return (unsigned)g_ram[a] << 8 | g_ram[a + 1]; }
static uint32_t stack_long(unsigned n) { return m68k_read32(g_cpu.A[7] + 4u * n) & 0xFFFFFFu; }

/* A routine of the game, called from a hook with the registers as they are. */
static void call(uint32_t pc)
{
    uint32_t sp = g_cpu.A[7];
    int popped = g_split_sp_popped;
    g_split_sp_popped = 0;
    g_cpu.A[7] = sp - 4u;
    m68k_write32(g_cpu.A[7], pc);
    recomp_call_addr(pc);
    g_cpu.A[7] = sp;
    g_split_sp_popped = popped;
}

int ad_extra_friend(int army, int other)
{
    return other == army || (g_ram[R_ARMIES + 32u * (unsigned)army + 11u] >> other & 1);
}

static int neighbour(int x, int y, int n, int *nx, int *ny)     /* 0 = off the map; order of $00C65A */
{
    static const int8_t d[2][6][2] = { { { 0, -1 }, { 1, 0 }, { 0, 1 }, { -1, 1 }, { -1, 0 }, { -1, -1 } },
                                       { { 1, -1 }, { 1, 0 }, { 1, 1 }, { 0, 1 }, { -1, 0 }, { 0, -1 } } };
    *nx = x + d[y & 1][n][0];
    *ny = y + d[y & 1][n][1];
    return *nx >= g_ram[R_MAP_X0] && *ny >= g_ram[R_MAP_X0 + 1] && *nx < g_ram[R_MAP_X0 + 2] && *ny < g_ram[R_MAP_X0 + 3];
}

/* ==== airfield ring ==== */

#define T_AIRFIELD 0x12         /* + army; $1A on are capitals */

static int friendly_airfield(int x, int y)
{
    int owner = g_ram[R_TERRAIN + 64 * y + x] - T_AIRFIELD;
    return owner >= 0 && owner < 8 && ad_extra_friend(g_ram[R_ARMY], owner);
}

static int near_airfield(int x, int y)
{
    int nx, ny, near = friendly_airfield(x, y);
    for (int n = 0; n < 6 && !near; n++) near = neighbour(x, y, n, &nx, &ny) && friendly_airfield(nx, ny);
    return near;
}

/* $008AD2: the army's turn ends, D5 = terrain - army below the aircraft A6. Away from an airfield it crashes without fuel. */
static void ring_lands(void)
{
    const uint8_t *u = &g_ram[g_cpu.A[6] & 0xFFFFu];
    if (near_airfield(u[1] & 63, u[0] & 63)) g_cpu.D[5] = (g_cpu.D[5] & ~0xFFu) | T_AIRFIELD;
}

/* $00E700: may this aircraft be supplied by the place it is on? D0 = terrain - army, the unit's copy
 * at $FFD000. Weapon change, evolution and refit ask here too and keep their own rule. The answer 2
 * is the game's "fuel and ammunition, no repair". */
static int ring_supply(void)
{
    uint32_t asks = stack_long(1);
    if ((g_cpu.D[0] & 0xFFu) == T_AIRFIELD || (asks != 0x00E39Eu && asks != 0x0115D8u && asks != 0x00E686u)) return 0;    /* the last: turn_supply */
    if (!near_airfield(g_ram[0xD001] & 63, g_ram[0xD000] & 63)) return 0;
    g_cpu.D[0] = 2;
    return 1;
}

/* ==== quick march ==== */

#define TEXT_MARCH  0x0EF29Cu
#define TEXT_CANCEL 0x0EF250u
#define TEXT_FUEL   0x0EFAB3u   /* "Fuel to march goal" */
#define TABLE       0x2FFF00u   /* unused ROM space of the translated image */
#define TYPES       0x02B1F2u

static void rom32(uint32_t a, uint32_t v) { for (int i = 0; i < 4; i++) g_rom[a + (uint32_t)i] = (uint8_t)(v >> (24 - 8 * i)); }

/* $00A8A0: A pressed on the map while the unit's destination is chosen. */
static int quick_march(void)
{
    static uint8_t maps[0x4000];
    uint8_t vars[9];
    if (g_ram[R_ORDER] != 1 || AD_ROM_SIZE < 0x300000u) return 0;
    unsigned x = g_ram[0xCD1E] + g_ram[0xCD20], y = g_ram[0xCD1F] + g_ram[0xCD21], at = 64 * y + x;
    if (x > 63 || y > 63 || (g_ram[R_REACH + at] & 0x40)) return 0;
    unsigned u = rw(R_UNIT_PTR + 2);
    M68KState cpu = g_cpu;

    /* the march's own flood ($00CB20): the whole tank of fuel, enemies are no obstacle */
    memcpy(maps, &g_ram[0x4000], sizeof maps);
    memcpy(vars, &g_ram[0xCD4A], sizeof vars);
    g_ram[0xCD4A] = g_rom[TYPES + 34u * rw(u + 2) + 13];
    g_ram[0xCD4C] = 0;
    g_ram[0xCD4D] = g_ram[u + 5];
    g_ram[0xCD4E] = g_ram[u];
    g_ram[0xCD4F] = g_ram[u + 1];
    g_ram[0xCD52] = 0x10;
    call(0x0193E2u);
    int reached = g_ram[R_REACH + at] & 1;
    unsigned fuel = g_ram[R_COST + at];
    memcpy(&g_ram[0x4000], maps, sizeof maps);
    memcpy(&g_ram[0xCD4A], vars, sizeof vars);
    g_cpu = cpu;
    if (!reached) return 1;

    static const uint32_t text[2] = { TEXT_MARCH, TEXT_CANCEL };
    for (uint32_t i = 0; i < 2; i++) {          /* condition 0 = always, text, handler */
        g_rom[TABLE + 10 * i] = g_rom[TABLE + 10 * i + 1] = 0;
        rom32(TABLE + 10 * i + 2, text[i]);
        rom32(TABLE + 10 * i + 6, text[i]);
    }
    g_rom[TABLE + 20] = g_rom[TABLE + 21] = 0xFF;
    g_cpu.A[0] = TABLE;
    g_cpu.A[1] = TEXT_MARCH;
    call(0x00F78Eu);
    int march = (g_cpu.D[0] & 0xFFu) && (g_cpu.A[0] & 0xFFFFFFu) == TEXT_MARCH;
    g_ram[0xD148] = 0;
    if (march) {                                /* as $00CC1C does, without its menu afterwards */
        g_ram[R_ORDER] = 0;
        g_ram[u + 16] = (uint8_t)((g_ram[u + 16] & 0xF0u) | 0x10u | at >> 8);
        g_ram[u + 17] = (uint8_t)at;
        g_cpu.A[0] = TEXT_FUEL;
        call(0x00D1F4u);
        g_cpu.D[1] = fuel;
        g_cpu.D[3] = 1;
        call(0x0083ACu);
        call(0x00D1E4u);
        call(0x0126E4u);
        call(0x012DC0u);
        call(0x00A0EEu);
        call(0x009A52u);
    }
    g_cpu = cpu;
    return 1;
}

/* ==== hangar ==== */

#define R_STORE    0xCC3Au      /* signature, date, sum (2 bytes each), then the units; in the game's save block $FFCC00 */
#define R_UNITS    (R_STORE + 6u)
#define STORE_SIZE 0xC6u
#define STORE_RAM  24           /* units with a place there; the others are in s_more */
#define STORE_MAX  250
#define PACKED     8
#define SIGNATURE  0x484Eu
#define LOCKED     0x10u        /* byte 7 of a packed unit: stored on the store's date */
#define R_LIST     0xE420u      /* the open list, 14 bytes per row */
#define R_CHOICE   0xEC00u      /* count, entry size, entries (number.w, record.l) */
#define R_LIST_ROW  0xCD39u     /* cursor, from the first row on screen */
#define R_LIST_TOP  0xCD3Bu     /* rows scrolled away */
#define R_LIST_SEEN 0xCDBCu     /* rows on screen */
#define R_SITE     0xCD76u      /* kinds the hex under the cursor can produce */
#define RECORDS    0x2F8000u    /* unused ROM space: the stored units as unit records, for the game's list */
#define TEXT_STORE 0x2FFE00u
#define TEXT_SEND  0x2FFE10u
#define SEND_TABLE 0x2FFF40u    /* the production hex's menu $00F76C with "出击" for the game's word */
#define UNIT_TYPES 690u

/* Word w of s_word as a string of the game at rom. */
static void put_word(uint32_t rom, unsigned w)
{
    unsigned g = AD_WORD_GLYPH + 2u * w;
    const uint8_t text[9] = { 1, 0xFF, 0xF0, (uint8_t)(g >> 8), (uint8_t)g, 0xFF, 0xF0, (uint8_t)((g + 1u) >> 8), (uint8_t)(g + 1u) };
    memcpy(&g_rom[AD_WORD_ROM], s_word, sizeof s_word);
    memcpy(&g_rom[rom], text, sizeof text);
}

static void put16(unsigned a, unsigned v) { g_ram[a] = (uint8_t)(v >> 8); g_ram[a + 1] = (uint8_t)v; }

/* Another row at the end of the open command menu, D0 = rows; its text is its action too. */
static void add_row(uint32_t text, unsigned word)
{
    unsigned rows = g_cpu.D[0] & 0xFFu, r = R_LIST + 14 * rows;
    put_word(text, word);
    put16(r, 3 * rows);                         /* id: three tile rows per line */
    put16(r + 2, text >> 16); put16(r + 4, text & 0xFFFFu);
    put16(r + 6, 0); put16(r + 8, 0x8166);
    put16(r + 10, text >> 16); put16(r + 12, text & 0xFFFFu);
    put16(r + 14, 0xFFFF); put16(r + 16, 0xFFFF);
    g_cpu.D[0]++;
}

/* ==== vehicles of units ====
 * Byte +$17 of a unit record, unused by the game and part of its saves: 0 none; bits 0-3 = 1..11 the unit is on foot and
 * owns vehicle 559 + n; $80 + n it rides, its record has the vehicle's type and n is its own type (foot_type).
 * +$A..+$D are passenger slots with bit 7 = free; the other 28 bits keep fuel and ammunition of the half that
 * is not in use, all ones = full. */
#define V_FIRST 559
#define V_LAST  11
#define V_CLASS 26
#define V_FULL  0x0FFFFFFFu
#define WEAPONS 0x030D96u       /* 14 bytes per weapon, +$A..+$D ammunition per load */
#define R_FOR_SALE 0x9E00u      /* four types per class, $FFFF = none */

static unsigned type_of(const uint8_t *u) { return (unsigned)u[2] << 8 | u[3]; }
static uint32_t type_at(unsigned type) { return TYPES + 34u * type; }
static int foot_index(unsigned type)            /* -1 = neither infantry nor a towed gun */
{
    return type >= 633 && type <= 670 ? (int)type - 633 : type >= 575 && type <= 618 ? (int)type - 575 + 38 : type == 685 ? 82 : -1;
}
static unsigned foot_type(unsigned i) { return i < 38 ? 633 + i : i < 82 ? 575 + i - 38 : 685; }
static int riding(const uint8_t *u) { return (u[23] & 0x80) && u[23] < 0x80 + 83 && type_of(u) - (V_FIRST + 1) < V_LAST; }
static int owns_vehicle(const uint8_t *u) { return !(u[23] & 0x80) && (u[23] & 15) && (u[23] & 15) <= V_LAST && foot_index(type_of(u)) >= 0; }
int ad_vehicle_partner(const uint8_t *u) { return riding(u) ? (int)foot_type(u[23] & 0x7Fu) : owns_vehicle(u) ? V_FIRST + (u[23] & 15) : 0; }

static uint32_t spare_get(const uint8_t *u) { return (u[10] & 127u) << 21 | (u[11] & 127u) << 14 | (u[12] & 127u) << 7 | (u[13] & 127u); }
static void spare_set(uint8_t *u, uint32_t v) { for (int i = 0; i < 4; i++) u[10 + i] = (uint8_t)(0x80u | (v >> (21 - 7 * i) & 127u)); }
static unsigned ammo_max(unsigned type, unsigned slot, unsigned load)
{
    uint32_t t = type_at(type) + 26u + 2u * slot;
    return g_rom[WEAPONS + 14u * ((unsigned)g_rom[t] << 8 | g_rom[t + 1]) + 10u + load];
}
static unsigned least(unsigned a, unsigned b) { return a < b ? a : b; }
static void set_type(uint8_t *u, unsigned type) { u[2] = (uint8_t)(type >> 8); u[3] = (uint8_t)type; }

/* ==== anti-tank guns of infantry ====
 * The unit is infantry in every respect and has one weapon more. +$17 bits 4-6: 0 none, else the nation's gun of that
 * number (gun_type); while riding it is in bits 25-27 of the spare bits. The game finds weapons through the type, so
 * the gun's weapon stands in the table, in a slot the unit's load leaves empty, while such a unit is dealt with. */
#define C_TOWED_AT 29

static int is_infantry(unsigned type) { return type >= 633 && type <= 670; }
static uint32_t nation_of(unsigned type) { return m68k_read32(0x0099AAu + 4u * g_rom[0x0280ECu + 12u * type + 6u]); }
static unsigned gun_type(unsigned infantry, unsigned n)
{
    if (!is_infantry(infantry) || !n) return 0;
    for (unsigned t = 575; t < 690; t++)
        if (g_rom[type_at(t) + 22u] == C_TOWED_AT && (nation_of(t) & nation_of(infantry)) && !--n) return t;
    return 0;
}
static unsigned gun_number(const uint8_t *u) { return riding(u) ? spare_get(u) >> 25 & 7u : u[23] & 0x80 ? 0 : u[23] >> 4; }
int ad_unit_gun(const uint8_t *u) { return (int)gun_type(riding(u) ? foot_type(u[23] & 0x7Fu) : type_of(u), gun_number(u)); }
static uint32_t gun_weapon(unsigned gun) { return WEAPONS + 14u * ((unsigned)g_rom[type_at(gun) + 26u] << 8 | g_rom[type_at(gun) + 27u]); }

static struct { int on; unsigned slot; uint32_t word, room; uint8_t was[3]; } s_gun;
static void gun_clear(void)
{
    if (!s_gun.on) return;
    s_gun.on = 0;
    g_rom[s_gun.room] = s_gun.was[2];
    g_rom[s_gun.word] = s_gun.was[0]; g_rom[s_gun.word + 1] = s_gun.was[1];
}
static unsigned gun_slot(unsigned type, unsigned load)      /* the fourth slot is only for counter attacks */
{
    gun_clear();
    return !ammo_max(type, 2, load) ? 2 : !ammo_max(type, 1, load) ? 1 : 0;
}
static void gun_ready(const uint8_t *u)
{
    unsigned gun = u && !riding(u) ? (unsigned)ad_unit_gun(u) : 0, load;
    gun_clear();
    if (!gun) return;
    load = u[16] >> 5 & 3u;
    s_gun.slot = gun_slot(type_of(u), load);
    s_gun.word = type_at(type_of(u)) + 26u + 2u * s_gun.slot;
    s_gun.room = gun_weapon(gun) + 10u + load;
    s_gun.was[0] = g_rom[s_gun.word]; s_gun.was[1] = g_rom[s_gun.word + 1]; s_gun.was[2] = g_rom[s_gun.room];
    g_rom[s_gun.word] = g_rom[type_at(gun) + 26u]; g_rom[s_gun.word + 1] = g_rom[type_at(gun) + 27u];
    g_rom[s_gun.room] = g_rom[gun_weapon(gun) + 10u];
    s_gun.on = 1;
}
static uint8_t *acting(void) { return rw(R_UNIT_PTR) == 0xFFFF ? &g_ram[rw(R_UNIT_PTR + 2)] : NULL; }
static void gun_load(uint8_t *u)                /* the gun's ammunition is full */
{
    unsigned gun = (unsigned)ad_unit_gun(u);
    if (gun) u[6 + gun_slot(type_of(u), u[16] >> 5 & 3u)] = (uint8_t)ammo_max(gun, 0, 0);
}

/* ==== self-propelled guns after moving ====
 * The game takes the attack after moving from class 18, assault guns and tank destroyers, all of range 1; here they keep it.
 * They and the self-propelled guns 21-23 and 25 then have the initiative of the German infantry of 1939 (634). Weapons of
 * range 2 and more stay refused for everybody. */
#define C_DESTROYER 18
#define INITIATIVE_634 1
static unsigned acting_class(void) { return g_rom[(m68k_read32(0xFFFFCD10u) & 0xFFFFFFu) + 22u]; }
static void moved_initiative(void)              /* $00D758: +7 of the attacker's battle values */
{
    unsigned class = acting_class();
    if (!g_ram[R_ORDER] || !ad_extra_on(AD_EXTRA_MOBILE) || (class != C_DESTROYER && (class < 21 || class > 23) && class != 25)) return;
    g_ram[0xD067] = (uint8_t)least(g_ram[0xD067], INITIATIVE_634);
}

/* $00D42A: D6 = the range of the weapon chosen; from 2 on the game refuses it after moving. */
static void gun_stands(void)
{
    if (s_gun.on && rw(0xCD86) == s_gun.slot) g_cpu.D[6] = 2;
}
/* $00DE40: A5 answers the attack of A6 with weapon A2, slot D0, worth D1; A4 = the attacker's type. */
static void gun_answers(void)
{
    uint32_t attacker = g_cpu.A[4] & 0xFFFFFFu, w;
    if (!s_gun.on || (g_rom[attacker + 23u] & 15) != 1 || !g_ram[(g_cpu.A[5] & 0xFFFFu) + 6u + s_gun.slot]) return;
    w = WEAPONS + 14u * ((unsigned)g_rom[s_gun.word] << 8 | g_rom[s_gun.word + 1]);
    if (!g_rom[w + 3]) return;
    g_cpu.A[2] = w;
    g_cpu.D[0] = s_gun.slot;
    g_cpu.D[1] = least((g_rom[w + 7] & 15u) * g_rom[w + 3], 255);
}
/* $00E240: A6 gets load D0; the gun moves to the slot that is empty there. */
static void gun_moves(void)
{
    uint8_t *u = &g_ram[g_cpu.A[6] & 0xFFFFu], ammo;
    if (!ad_unit_gun(u)) return;
    unsigned from = gun_slot(type_of(u), u[16] >> 5 & 3u), to = gun_slot(type_of(u), g_cpu.D[0] & 3u);
    ammo = u[6 + from]; u[6 + from] = u[6 + to]; u[6 + to] = ammo;
}
/* $00ED82: $FFCD0C and $FFCD42 have merged. What the one that is gone owned goes to the other if that has none. */
static void gun_merged(void)
{
    uint8_t *u[2] = { &g_ram[rw(R_UNIT_PTR + 2)], &g_ram[rw(0xCD44)] };
    if (!(u[0][23] | u[1][23])) return;
    for (int i = 0; i < 2; i++) {
        uint8_t *gone = u[i], *left = u[!i];
        if (gone[0] != 0xFF || left[0] == 0xFF) continue;
        if (owns_vehicle(gone) && !(left[23] & 15)) { left[23] |= gone[23] & 15; memcpy(left + 10, gone + 10, 4); }
        if (!(left[23] & 0x70)) left[23] |= gone[23] & 0x70;
    }
    for (int i = 0; i < 2; i++) {               /* the game has shared out the ammunition slot by slot */
        unsigned type = type_of(u[i]), load = u[i][16] >> 5 & 3u, gun = (unsigned)ad_unit_gun(u[i]), slot = gun_slot(type, load);
        if (!is_infantry(type)) continue;
        for (unsigned k = 0; k < 4; k++) u[i][6 + k] = (uint8_t)least(u[i][6 + k], gun && k == slot ? ammo_max(gun, 0, 0) : ammo_max(type, k, load));
    }
}

static int s_shown[2];
static uint32_t s_shown_was[2];
int ad_gun_shown(int defender) { return s_shown[defender]; }
static void battle_over(void)                   /* $00D996 */
{
    for (int s = 0; s < 2; s++) if (s_shown[s]) {
        unsigned at = s ? 0xCD8A : 0xCD10;
        put16(at, s_shown_was[s] >> 16); put16(at + 2, s_shown_was[s] & 0xFFFFu);
        s_shown[s] = 0;
    }
}
/* $014E5C: the battle's picture. A side that fires its gun is drawn as the gun; +$D of its battle record is 0 without a shot. */
static void battle_picture(void)
{
    s_shown[0] = s_shown[1] = 0;
    for (int s = 0; s < 2; s++) {
        unsigned at = s ? 0xCD8A : 0xCD10, unit = rw(s ? 0xCD44 : R_UNIT_PTR + 2), weapon = s ? 0xCD8E : 0xCD82;
        unsigned gun = (unsigned)ad_unit_gun(&g_ram[unit]);
        if (!gun || riding(&g_ram[unit]) || !g_ram[s ? 0xD08D : 0xD06D] || ((uint32_t)rw(weapon) << 16 | rw(weapon + 2)) != gun_weapon(gun)) continue;
        s_shown[s] = (int)gun;
        s_shown_was[s] = (uint32_t)rw(at) << 16 | rw(at + 2);
        put16(at, type_at(gun) >> 16); put16(at + 2, type_at(gun) & 0xFFFFu);
    }
}

/* on foot: fuel 7 bits, ammunition 4; riding: gun 3, fuel 7, ammunition 4 x 4, load 2 */
static void vehicle_mount(uint8_t *u)
{
    unsigned foot = type_of(u), type = V_FIRST + (u[23] & 15);
    uint32_t was = spare_get(u), own = (uint32_t)(u[23] >> 4) << 25 | least(u[5], 127) << 18 | (uint32_t)(u[16] >> 5 & 3u);
    for (unsigned k = 0; k < 4; k++) own |= (uint32_t)least(u[6 + k], 15) << (14 - 4 * k);
    u[23] = (uint8_t)(0x80 + foot_index(foot));
    set_type(u, type);
    u[5] = (uint8_t)least(was >> 4 & 127u, g_rom[type_at(type) + 12u]);
    for (unsigned k = 0; k < 4; k++) u[6 + k] = (uint8_t)least(was & 15u, ammo_max(type, k, 0));
    u[16] &= 0x9F;
    spare_set(u, own);
}
static void vehicle_dismount(uint8_t *u)
{
    unsigned type = type_of(u), foot = foot_type(u[23] & 0x7Fu), gun = (unsigned)ad_unit_gun(u), n = gun_number(u), ammo = 0;
    uint32_t own = spare_get(u);
    for (unsigned k = 0; k < 4; k++) if (u[6 + k] > ammo) ammo = u[6 + k];
    spare_set(u, (uint32_t)least(u[5], 127) << 4 | least(ammo, 15));
    u[23] = (uint8_t)(type - V_FIRST + (gun ? n << 4 : 0));
    set_type(u, foot);
    u[5] = (uint8_t)least(own >> 18 & 127u, g_rom[type_at(foot) + 12u]);
    unsigned slot = gun_slot(foot, own & 3u);
    for (unsigned k = 0; k < 4; k++) u[6 + k] = (uint8_t)least(own >> (14 - 4 * k) & 15u, gun && k == slot ? ammo_max(gun, 0, 0) : ammo_max(foot, k, own & 3u));
    u[16] = (uint8_t)((u[16] & 0x9Fu) | (own & 3u) << 5);
}

/* $00E50E: the unit has been supplied; so is its other half. */
static void vehicle_supplied(void)
{
    uint8_t *u = &g_ram[rw(R_UNIT_PTR + 2)];
    if (riding(u)) spare_set(u, spare_get(u) | 0x01FFFFFCu);
    else if (owns_vehicle(u)) spare_set(u, V_FULL);
}

/* $00E4DC: D4 = the price of one point of strength; vehicle and gun are replaced with it. */
static void vehicle_replaced(void)
{
    const uint8_t *u = &g_ram[rw(R_UNIT_PTR + 2)];
    unsigned own[2] = { (unsigned)ad_vehicle_partner(u), (unsigned)ad_unit_gun(u) };
    for (int i = 0; i < 2; i++) if (own[i]) g_cpu.D[4] += (unsigned)g_rom[type_at(own[i]) + 14u] << 8 | g_rom[type_at(own[i]) + 15u];
}

static unsigned hex_cost(unsigned type, unsigned ground)    /* the table $0238FA of its way of moving, as $0198E4; $FF = no entry */
{
    unsigned season = g_ram[0xCDAB];
    if ((ground & 0x80) || season > 5) return 0xFF;
    return g_rom[0x0238FAu + 60u * g_rom[type_at(type) + 13u] + g_rom[0x02AB3Au + 12u * ground + 2u * season]];
}
static int passable(unsigned type, unsigned ground) { return hex_cost(type, ground) != 0xFF; }
static int may_stand(unsigned type, const uint8_t *u) { return passable(type, g_ram[R_TERRAIN + 64u * (u[0] & 63u) + (u[1] & 63u)]); }

/* $0193F0: $FF6000 has the cost of every hex for the unit about to move. What it owns must get there too. */
static void owned_go_along(void)
{
    const uint8_t *u = acting();
    if (!u || (u[0] & 63) != (g_ram[0xCD4E] & 63) || (u[1] & 63) != (g_ram[0xCD4F] & 63) || g_rom[type_at(type_of(u)) + 13u] != g_ram[0xCD4A]) return;
    unsigned own[2] = { (unsigned)ad_vehicle_partner(u), (unsigned)ad_unit_gun(u) };
    for (int i = 0; i < 2; i++) if (own[i])
        for (unsigned at = 0; at < 0x1000; at++) if (!passable(own[i], g_ram[R_TERRAIN + at])) g_ram[0x6000 + at] = 0xFF;
}

#define TEXT_VEHICLE  0x2FFE20u
#define TEXT_MOUNT    0x2FFE30u
#define TEXT_DISMOUNT 0x2FFE40u
#define TEXT_GUN      0x2FFE50u
#define TEXT_ITS_GUN  0x2FFE60u
#define TEXT_ALL      0x2FFE70u
#define TEXT_DISBAND  0x0EF297u
#define ACT_MERGE  0x00E88Cu
#define ACT_DISBAND 0x00E7E8u
#define ACT_EVOLVE 0x00EEB8u
#define ACT_REFIT  0x00F092u

static void drop_rows_riding(void)
{
    unsigned rows = g_cpu.D[0] & 0xFFu, n = 0;
    for (unsigned i = 0; i < rows; i++) {
        unsigned r = R_LIST + 14 * i, to = R_LIST + 14 * n;
        uint32_t act = (uint32_t)rw(r + 10) << 16 | rw(r + 12);
        if (act == ACT_MERGE || act == ACT_EVOLVE || act == ACT_REFIT) continue;
        if (n != i) memmove(&g_ram[to], &g_ram[r], 14);
        put16(to, 3 * n++);
    }
    put16(R_LIST + 14 * n, 0xFFFF); put16(R_LIST + 14 * n + 2, 0xFFFF);
    g_cpu.D[0] = (g_cpu.D[0] & ~0xFFu) | n;
}

static int may_buy(unsigned type)               /* developed, and the nation's own */
{
    unsigned nation = g_ram[rw(0xCC12) + 15u] & 31u;
    return (g_ram[0xCA00u + type / 4u] >> 2u * (type & 3u) & 3) == 1 && (nation_of(type) >> nation & 1u);
}
/* The guns the unit can get now, as numbers for gun_type; the one it has is not among them. */
static unsigned guns_sold(const uint8_t *u, unsigned out[8])
{
    unsigned count = 0, sold = rw(R_FOR_SALE + 8u * C_TOWED_AT), gun;
    if (sold & 0x8000) return 0;
    for (unsigned n = 1; n < 8 && (gun = gun_type(type_of(u), n)) != 0; n++) if (n != gun_number(u) && (gun == sold || may_buy(gun))) out[count++] = n;
    return count;
}

/* $00A7E8 / $00A90E: the command menu before and after moving is in the list. */
static void vehicle_rows(int moved)
{
    const uint8_t *u = &g_ram[rw(R_UNIT_PTR + 2)];
    unsigned rows = g_cpu.D[0] & 0xFFu;
    if (AD_ROM_SIZE < 0x300000u || g_ram[0xCDE6] || rows > 20 || (u[4] & 0xB0) || u[15] != g_ram[R_ARMY]) return;
    if (riding(u)) {                            /* also with the switch off, so that nobody stays aboard */
        drop_rows_riding();
        if (may_stand(foot_type(u[23] & 0x7Fu), u)) add_row(TEXT_DISMOUNT, 4);
        return;
    }
    unsigned guns[8];
    int vehicle = ad_extra_on(AD_EXTRA_VEHICLE) && foot_index(type_of(u)) >= 0, gun = ad_extra_on(AD_EXTRA_GUN) && guns_sold(u, guns);
    if (vehicle && owns_vehicle(u)) {
        if (may_stand(V_FIRST + (u[23] & 15), u)) add_row(TEXT_MOUNT, 3);
        vehicle = 0;
    }
    if (rw(R_FOR_SALE + 8u * V_CLASS) & 0x8000) vehicle = 0;
    if (moved || (!vehicle && !gun)) return;
    M68KState cpu = g_cpu;
    g_cpu.D[1] = u[1] & 63u;
    g_cpu.D[2] = u[0] & 63u;
    call(0x0101A8u);
    unsigned site = g_cpu.D[0];
    g_cpu = cpu;
    if ((site & 2) && vehicle) add_row(TEXT_VEHICLE, 2);
    if ((site & 2) && gun) add_row(TEXT_GUN, 5);
}

static unsigned s_buyer, s_bought;              /* the unit a vehicle or gun is chosen for, the type bought */
static int s_wants_gun;

/* $00FA14: the shop's list $FFEC00, only vehicles or only guns. */
static void vehicle_shop(void)
{
    const uint8_t *u = &g_ram[s_buyer];
    unsigned n = 0, count = 0, sold = rw(R_FOR_SALE + 8u * V_CLASS), types[V_LAST + 8], guns[8];
    if (s_wants_gun) for (unsigned all = guns_sold(u, guns); count < all; count++) types[count] = gun_type(type_of(u), guns[count]);
    else for (unsigned type = V_FIRST + 1; type <= V_FIRST + V_LAST; type++) if (type == sold || may_buy(type)) types[count++] = type;
    for (; n < count; n++) {
        put16(R_CHOICE + 4u + 4u * n, type_at(types[n]) >> 16);
        put16(R_CHOICE + 6u + 4u * n, type_at(types[n]) & 0xFFFFu);
    }
    put16(R_CHOICE, n);
    put16(0xCD42, 0xFFFF); put16(0xCD44, 0xD000);       /* the info page writes into the "free record": give it the scratch copy */
}
/* $00FC78: A1 = the entry bought; the shop has compared price and money. */
static int vehicle_buy(void)
{
    uint32_t t = m68k_read32(g_cpu.A[1]) & 0xFFFFFFu;
    unsigned army = rw(0xCC12), price = ((unsigned)g_rom[t + 14] << 8 | g_rom[t + 15]) * (g_rom[t + 18] & 15u);
    uint32_t money = ((uint32_t)rw(army) << 16 | rw(army + 2)) - price;
    put16(army, money >> 16); put16(army + 2, money & 0xFFFFu);
    s_bought = (t - TYPES) / 34u;
    return 1;
}

/* A menu of the port's words; 0 = taken back. */
static uint32_t choose(const uint32_t *text, int n)
{
    for (int i = 0; i < n; i++) {               /* condition 0 = always, text, handler */
        g_rom[TABLE + 10 * i] = g_rom[TABLE + 10 * i + 1] = 0;
        rom32(TABLE + 10 * i + 2, text[i]);
        rom32(TABLE + 10 * i + 6, text[i]);
    }
    g_rom[TABLE + 10 * n] = g_rom[TABLE + 10 * n + 1] = 0xFF;
    g_cpu.A[0] = TABLE;
    call(0x007C4Eu);
    call(0x00A9C2u);                            /* frame and place of the unit's menu */
    call(0x007D5Eu);
    call(0x007D64u);
    g_ram[0xD148] = 0;
    return g_cpu.D[0] & 0xFFu ? g_cpu.A[0] & 0xFFFFFFu : 0;
}
/* "Disband" for a unit that owns a vehicle or a gun: which of them, or all? 0 = the game goes on with the whole unit,
 * 1 = back to the unit's menu, 2 = it has got off its vehicle and has acted, as with "下车". */
static int disband_part(uint8_t *u)
{
    uint32_t text[3];
    int n = 0, rides = riding(u);
    if (rides ? may_stand(foot_type(u[23] & 0x7Fu), u) : owns_vehicle(u)) { put_word(TEXT_VEHICLE, 2); text[n++] = TEXT_VEHICLE; }
    if (ad_unit_gun(u)) { put_word(TEXT_ITS_GUN, 6); text[n++] = TEXT_ITS_GUN; }
    if (!n) return 0;
    put_word(TEXT_ALL, 7);
    text[n++] = TEXT_ALL;
    uint32_t which = choose(text, n);
    if (which == TEXT_ALL) return 0;
    if (!which) return 1;
    g_cpu.A[0] = 0x00E806u;                     /* the game's "Cancel / Exec.", the part as its title */
    g_cpu.A[1] = which;
    call(0x00F78Eu);
    g_ram[0xD148] = 0;
    if (!(g_cpu.D[0] & 0xFFu) || (g_cpu.A[0] & 0xFFFFFFu) != 0x00E81Cu) return 1;
    gun_clear();
    if (which == TEXT_VEHICLE) {
        if (rides) vehicle_dismount(u);
        u[23] &= 0x70;
        spare_set(u, V_FULL);
        return rides ? 2 : 1;
    }
    if (rides) spare_set(u, spare_get(u) & 0x01FFFFFFu);        /* its rounds go when the unit gets off */
    else {
        unsigned load = u[16] >> 5 & 3u, slot = gun_slot(type_of(u), load);
        u[23] &= 15;
        u[6 + slot] = (uint8_t)least(u[6 + slot], ammo_max(type_of(u), slot, load));
    }
    return 1;
}

/* $00A7FC / $00A922: a row was chosen, A1 = its text. Buying goes on like the game's weapon change ($00E258): the unit
 * has not acted, and $00A638 opens its menu again, also when nothing was bought. */
static int vehicle_chosen(void)
{
    uint32_t text = g_cpu.A[1] & 0xFFFFFFu;
    if (text == TEXT_DISBAND && (g_cpu.A[0] & 0xFFFFFFu) == ACT_DISBAND && rw(R_UNIT_PTR) == 0xFFFF && AD_ROM_SIZE >= 0x300000u) {
        unsigned at = rw(R_UNIT_PTR + 2);
        int done = disband_part(&g_ram[at]);
        put16(R_UNIT_PTR, 0xFFFF); put16(R_UNIT_PTR + 2, at);
        g_cpu.A[0] = done ? 0x00A638u : ACT_DISBAND;
        g_cpu.A[1] = text;
        if (done) call(0x00CA90u);              /* type and working copy of the unit */
        g_cpu.A[0] = done ? 0x00A638u : ACT_DISBAND;
        if (done == 2) call(0x00C6B0u);
        return done == 2;
    }
    if (text != TEXT_VEHICLE && text != TEXT_GUN && text != TEXT_MOUNT && text != TEXT_DISMOUNT) return 0;
    unsigned at = rw(R_UNIT_PTR + 2);
    uint8_t *u = &g_ram[at];
    if (text == TEXT_VEHICLE || text == TEXT_GUN) {
        s_buyer = at; s_bought = 0; s_wants_gun = text == TEXT_GUN;
        g_ram[R_SITE] = 2;
        call(0x00F948u);
        s_buyer = 0;
        put16(R_UNIT_PTR, 0xFFFF); put16(R_UNIT_PTR + 2, at);
        if (s_bought && s_wants_gun) {
            unsigned n = 1;
            while (n < 7 && gun_type(type_of(u), n) != s_bought) n++;
            u[23] = (uint8_t)((u[23] & 15) | n << 4);
            gun_load(u);
        } else if (s_bought) {
            u[23] = (uint8_t)((u[23] & 0x70) | (s_bought - V_FIRST));
            spare_set(u, V_FULL);
        }
        call(0x00CA90u);                        /* type and working copy of the unit, as after "supply" */
        g_cpu.A[0] = 0x00A638u;                 /* the hook's instruction is jmp (a0) */
        g_cpu.A[1] = text;
        return 0;
    } else if (text == TEXT_MOUNT) vehicle_mount(u);
    else vehicle_dismount(u);
    put16(0xCD10, type_at(type_of(u)) >> 16); put16(0xCD12, type_at(type_of(u)) & 0xFFFFu);
    call(0x00C6B0u);                            /* as "wait": the unit has acted */
    return 1;
}

/* $00E904: partners for a merger, 12 bytes each, record at +4. */
static void vehicle_no_merge(void)
{
    unsigned count = rw(R_CHOICE), n = 0;
    for (unsigned i = 0; i < count; i++) {
        unsigned e = R_CHOICE + 4u + 12u * i;
        if (riding(&g_ram[rw(e + 6)])) continue;
        if (n != i) memmove(&g_ram[R_CHOICE + 4u + 12u * n], &g_ram[e], 12);
        n++;
    }
    if (n != count) put16(R_CHOICE, n);
}
/* $019564: may A6 take the unit aboard? Not a vehicle in use; who has a vehicle or gun of its own only goes aboard a landing ship,
 * as one unit. */
#define C_LANDING_SHIP 39
static int vehicle_taken(void)
{
    const uint8_t *u = acting(), *by = &g_ram[g_cpu.A[6] & 0xFFFFu];
    if (!riding(by) && !(u && (ad_vehicle_partner(u) || ad_unit_gun(u)) && g_rom[type_at(type_of(by)) + 22u] != C_LANDING_SHIP)) return 0;
    g_cpu.SR |= 1u;                             /* the caller's bhi = there is room */
    return 1;
}
/* ==== scouts move on ====
 * Armoured cars and the aircraft that see far may move again in the same turn with the movement they have left. +$17, which
 * only infantry, towed guns and vehicles use otherwise, is the movement spent this turn. "Wait" with some left does not end
 * the unit's turn; whatever else ends it does. In an enemy's zone of control the march is over, as without the switch: the
 * game lets a unit leave such a hex freely at the start of a move. */
#define C_ARMOURED_CAR 13
#define ACT_SUPPLY 0x00E38Cu
#define ACT_ARM    0x00E110u

static unsigned s_step;                         /* cost of the move that waits for its command */
static int s_goes_on;

static int is_scout(const uint8_t *u)
{
    uint32_t t = type_at(type_of(u));
    return type_of(u) < UNIT_TYPES && (g_rom[t + 22u] == C_ARMOURED_CAR || ((g_rom[t + 24u] & 3u) == 2 && g_rom[t + 18u] >> 4 >= 5));
}
static unsigned scout_spent(const uint8_t *u) { return u && is_scout(u) ? u[23] : 0; }     /* also with the switch off */
static void scout_less(unsigned reg, const uint8_t *u)      /* register - what has been spent, not below 0 */
{
    unsigned v = g_cpu.D[reg] & 0xFFu, n = scout_spent(u);
    g_cpu.D[reg] = (g_cpu.D[reg] & ~0xFFu) | (v > n ? v - n : 0);
}
static void scout_rows(void)                    /* $00A7E8: who has moved gets what the menu after moving has, and "move" */
{
    if (!scout_spent(acting())) return;
    unsigned rows = g_cpu.D[0] & 0xFFu, n = 0;
    for (unsigned i = 0; i < rows; i++) {
        unsigned r = R_LIST + 14 * i, to = R_LIST + 14 * n;
        uint32_t act = (uint32_t)rw(r + 10) << 16 | rw(r + 12);
        if (act == ACT_SUPPLY || act == ACT_ARM || act == ACT_EVOLVE || act == ACT_REFIT) continue;
        if (n != i) memmove(&g_ram[to], &g_ram[r], 14);
        put16(to, 3 * n++);
    }
    put16(R_LIST + 14 * n, 0xFFFF); put16(R_LIST + 14 * n + 2, 0xFFFF);
    g_cpu.D[0] = (g_cpu.D[0] & ~0xFFu) | n;
}
static void scout_waits(void)                   /* $00C6AC: "wait" after a move */
{
    uint8_t *u = acting();
    s_goes_on = 0;
    if (!u || !ad_extra_on(AD_EXTRA_SCOUT) || g_ram[0xCDD2] || !g_ram[R_ORDER] || !is_scout(u)) return;
    unsigned spent = u[23] + s_step;
    u[23] = (uint8_t)least(spent, 99);
    unsigned speed = g_rom[type_at(type_of(u)) + 8u], left = spent < speed ? least(speed - spent, u[5]) : 0;
    int x = u[1] & 63, y = u[0] & 63, nx, ny;
    if (g_ram[R_REACH + 64 * y + x] & 0x88) return;
    for (int n = 0; n < 6; n++)                 /* enough for one more hex? */
        if (neighbour(x, y, n, &nx, &ny) && hex_cost(type_of(u), g_ram[R_TERRAIN + 64 * ny + nx]) <= left) s_goes_on = left > 0;
}
static void scout_goes_on(void)                 /* $00C718: the game has marked the unit as done */
{
    uint8_t *u = acting();
    if (s_goes_on && u) u[4] = (uint8_t)((u[4] & 0x7F) | 0x40);         /* but it does not get supplies any more */
    s_goes_on = 0;
}

/* $00C17E: $FFCD42 is put ashore at D1, D2; the game asks whether its cost there, (A5 + D3), is $FF. What it owns has to land too. */
static void owned_land(void)
{
    const uint8_t *u = &g_ram[rw(0xCD44)];
    unsigned ground = g_ram[R_TERRAIN + 64u * (g_cpu.D[2] & 63u) + (g_cpu.D[1] & 63u)], own[2] = { (unsigned)ad_vehicle_partner(u), (unsigned)ad_unit_gun(u) };
    for (int i = 0; i < 2; i++) if (own[i] && !passable(own[i], ground))
        for (unsigned k = 0; k < 60; k++) if (g_rom[(g_cpu.A[5] & 0xFFFFFFu) + k] == 0xFF) { g_cpu.D[3] = k; return; }
}
/* $006930: map change, A6 = a unit about to be stored. */
static void vehicle_store(void)
{
    uint8_t *u = &g_ram[g_cpu.A[6] & 0xFFFFu];
    if (riding(u)) vehicle_dismount(u);
    if (is_scout(u)) u[23] = 0;
}
static void vehicle_forget(unsigned u, unsigned n, int all)    /* +$17 of free records, before they are used again */
{
    for (; n > 0; n--, u += 24) if (g_ram[u + 23] && (all || g_ram[u] == 0xFF)) g_ram[u + 23] = 0;
}

/* ==== the hangar's store ==== */

static uint8_t s_more[PACKED * (STORE_MAX - STORE_RAM)];     /* only used while the first ones are all taken */
static uint8_t *stored(int i) { return i < STORE_RAM ? &g_ram[R_UNITS + (unsigned)(PACKED * i)] : &s_more[PACKED * (i - STORE_RAM)]; }
static unsigned strength_of(const uint8_t *p) { return p[1] >> 2 & 15u; }      /* 0 = free entry */
static unsigned today(void) { return (g_ram[0xCC14] * 12u + g_ram[0xCC15]) * 31u + g_ram[0xCC16]; }
static unsigned store_sum(void)
{
    unsigned s = 0;
    for (unsigned i = 2; i < STORE_SIZE; i++) if (i != 4 && i != 5) s = (s * 31u + g_ram[R_STORE + i] + 1u) & 0xFFFFu;
    return s;
}

static int store_count(void)                    /* 0 also when the bytes are not a store */
{
    int n = 0;
    if (rw(R_STORE) != SIGNATURE || rw(R_STORE + 4) != store_sum()) return 0;
    while (n < STORE_MAX && strength_of(stored(n))) {
        if (((unsigned)stored(n)[0] << 2 | stored(n)[1] >> 6) >= UNIT_TYPES) return 0;
        n++;
    }
    return n;
}
static void store_close(int n)
{
    for (int i = n; i < STORE_MAX; i++) memset(stored(i), 0, PACKED);
    if (!n) { memset(&g_ram[R_STORE], 0, STORE_SIZE); return; }
    put16(R_STORE, SIGNATURE);
    put16(R_STORE + 4, store_sum());
}
static void store_drop(int i, int n)
{
    for (; i < n - 1; i++) memcpy(stored(i), stored(i + 1), PACKED);
    store_close(n - 1);
}

/* The units beyond STORE_RAM as a block of bytes: "ADH1", their number, sum, units. The game's saves, the map start
 * (ad_restart.c) and save states carry it. */
static unsigned block_sum(const uint8_t *b)
{
    unsigned s = 0;
    for (unsigned i = 0; i < AD_HANGAR_BLOCK; i++) if (i != 6 && i != 7) s = (s * 31u + b[i] + 1u) & 0xFFFFu;
    return s;
}
void ad_hangar_out(uint8_t *b)
{
    int n = store_count() - STORE_RAM;
    memset(b, 0, AD_HANGAR_BLOCK);
    memcpy(b, "ADH1", 4);
    if (n > 0) { b[5] = (uint8_t)n; memcpy(b + 8, s_more, (size_t)(PACKED * n)); }
    unsigned s = block_sum(b);
    b[6] = (uint8_t)(s >> 8); b[7] = (uint8_t)s;
}
void ad_hangar_in(const uint8_t *b)             /* NULL or anything else = none */
{
    memset(s_more, 0, sizeof s_more);
    if (b && !memcmp(b, "ADH1", 4) && ((unsigned)b[6] << 8 | b[7]) == block_sum(b)) memcpy(s_more, b + 8, sizeof s_more);
}
/* A save state holds the machine only. The map loop needs R_COST not before the next flood fills it, and states are
 * taken there only: the block lies in it. */
static void hangar_to_state(void)
{
    if (store_count() > STORE_RAM) ad_hangar_out(&g_ram[R_COST]);
    else if (!memcmp(&g_ram[R_COST], "ADH1", 4)) memset(&g_ram[R_COST], 0, 4);
}
void ad_hangar_state_loaded(void) { ad_hangar_in(&g_ram[R_COST]); }

/* type 10 bits, strength 4, weapon load 2, fuel 8, experience 8, ammunition 4 x 6, army 3, lock 1, vehicle 4.
 * Infantry never has more than 15 rounds: the upper bits of the first two counts are its gun. */
static void pack(uint8_t *p, const uint8_t *u)
{
    unsigned type = (unsigned)u[2] << 8 | u[3];
    uint32_t ammo = (u[6] & 63u) << 18 | (u[7] & 63u) << 12 | (u[8] & 63u) << 6 | (u[9] & 63u);
    if (ad_unit_gun(u)) ammo |= (gun_number(u) & 3u) << 22 | (gun_number(u) >> 2) << 16;
    p[0] = (uint8_t)(type >> 2);
    p[1] = (uint8_t)(type << 6 | (u[4] & 15u) << 2 | (u[16] >> 5 & 3u));
    p[2] = u[5]; p[3] = u[14];
    p[4] = (uint8_t)(ammo >> 16); p[5] = (uint8_t)(ammo >> 8); p[6] = (uint8_t)ammo;
    p[7] = (uint8_t)(u[15] << 5 | LOCKED | (owns_vehicle(u) ? u[23] & 15 : 0));
}
static void unpack(uint8_t *u, const uint8_t *p)
{
    uint32_t ammo = (uint32_t)p[4] << 16 | (uint32_t)p[5] << 8 | p[6];
    memset(u, 0, 24);
    u[0] = 0xFE;                                /* the game's mark of a unit in store */
    u[2] = p[0] >> 6; u[3] = (uint8_t)(p[0] << 2 | p[1] >> 6);
    u[4] = (uint8_t)strength_of(p); u[5] = p[2];
    for (int k = 0; k < 4; k++) u[6 + k] = (uint8_t)(ammo >> (18 - 6 * k) & 63u);
    memset(u + 10, 0xFF, 4);
    u[14] = p[3]; u[15] = p[7] >> 5; u[16] = (uint8_t)((p[1] & 3u) << 5); u[23] = p[7] & 15;
    if (is_infantry(type_of(u))) {
        u[23] |= (uint8_t)((u[6] >> 4 | (u[7] >> 4 & 1) << 2) << 4);
        u[6] &= 15; u[7] &= 15;
    }
}

static unsigned kind_of(const uint8_t *u) { return g_rom[TYPES + 34u * ((unsigned)u[2] << 8 | u[3]) + 24u] & 3u; }
static unsigned free_slot(void)                 /* of the army on turn, 0 = none */
{
    unsigned army = R_ARMIES + 32u * g_ram[R_ARMY], u = rw(army + 6);
    for (int n = g_ram[army + 8]; n > 0; n--, u += 24) if (g_ram[u] == 0xFF) return u;
    return 0;
}

/* $00A7E8 / $00A90E: the unit's command menu before and after moving is in the list, D0 = rows. */
static void hangar_row(void)
{
    const uint8_t *u = &g_ram[rw(R_UNIT_PTR + 2)];
    unsigned rows = g_cpu.D[0] & 0xFFu;
    if (AD_ROM_SIZE < 0x300000u || g_ram[0xCDE6] || rows > 20 || (u[4] & 0xB0) || u[15] != g_ram[R_ARMY] ||
        !(u[10] & u[11] & u[12] & u[13] & 0x80) || store_count() == STORE_MAX) return;
    M68KState cpu = g_cpu;
    g_cpu.D[1] = u[1] & 63u;
    g_cpu.D[2] = u[0] & 63u;
    call(0x0101A8u);
    unsigned site = g_cpu.D[0];
    g_cpu = cpu;
    if (!(site >> kind_of(u) & 1u)) return;
    if (g_ram[R_ORDER] && (g_ram[R_REACH + 64u * (u[0] & 63u) + (u[1] & 63u)] & 2)) return;    /* on another unit's hex, to board it */
    add_row(TEXT_STORE, 0);
}

/* $00A7FC / $00A922: a row was chosen, A1 = its text. */
static int hangar_store(void)
{
    if ((g_cpu.A[1] & 0xFFFFFFu) != TEXT_STORE) return 0;
    uint8_t *u = &g_ram[rw(R_UNIT_PTR + 2)];
    int n = store_count(), moved = g_ram[R_ORDER];
    if (moved || scout_spent(u)) call(0x00C9C2u);   /* the least fuel of an aircraft that has flown, as with "wait" */
    if (riding(u)) vehicle_dismount(u);
    if (n < STORE_MAX) {
        if (!n) store_close(0);
        if (rw(R_STORE + 2) != today()) for (int i = 0; i < n; i++) stored(i)[7] &= (uint8_t)~LOCKED;
        put16(R_STORE + 2, today());
        pack(stored(n), u);
        store_close(n + 1);
        memset(u, 0, 24);
        u[0] = 0xFF;
    }
    if (moved) {                                /* the end of a move, $00C73C and $00C6B4: the moving picture, the reach */
        g_ram[0xD208] = 0;
        g_ram[R_ORDER] = 0;
        call(0x0126E4u);
    }
    call(0x00A0EEu);                            /* as after Disband */
    call(0x009A52u);
    call(0x012DC0u);
    return 1;
}

/* The game's list has bytes for its rows and $FFF000 on is its drawing buffer, so a long list is a window of
 * WINDOW entries that moves along under the cursor: only the entries change, the rows point to them. */
#define WINDOW     64
#define DRAW_STORED 0x0108F8u
typedef struct { uint16_t number, order; uint32_t rec; } Entry;
static Entry s_long[256 + STORE_MAX];
static int s_long_n, s_window, s_base, s_scrolled;

static void window_write(void)
{
    for (int i = 0; i < s_window; i++) {
        unsigned e = R_CHOICE + 4u + 6u * (unsigned)i;
        put16(e, s_long[s_base + i].number);
        put16(e + 2, s_long[s_base + i].rec >> 16); put16(e + 4, s_long[s_base + i].rec & 0xFFFFu);
    }
    put16(R_CHOICE, (unsigned)s_window);
}
static int by_class(const void *a, const void *b)          /* as $01087E: class, type */
{
    const Entry *x = a, *y = b;
    unsigned ta = m68k_read16(x->rec + 2u), tb = m68k_read16(y->rec + 2u);
    int d = g_rom[type_at(ta) + 22u] - g_rom[type_at(tb) + 22u];
    if (!d) d = (int)ta - (int)tb;
    return d ? d : x->order - y->order;
}
static int window_open(void)
{
    unsigned e = R_CHOICE + 4u;
    return s_long_n > s_window && rw(R_CHOICE) == (unsigned)s_window && rw(R_LIST + 6) == DRAW_STORED >> 16 && rw(R_LIST + 8) == (DRAW_STORED & 0xFFFFu) &&
           rw(e) == s_long[s_base].number && ((uint32_t)rw(e + 2) << 16 | rw(e + 4)) == s_long[s_base].rec;
}
/* $007E56: the list engine is about to answer the d-pad, D7. Left and right turn a page. */
void ad_extra_list_before(void)
{
    if (!window_open()) return;
    int seen = (int)rw(R_LIST_SEEN), at = s_base + g_ram[R_LIST_TOP], last = s_long_n - seen, turn = g_cpu.D[7] & 4u ? -1 : g_cpu.D[7] & 8u ? 1 : 0;
    if (turn) {
        if (turn < 0 && !at) g_ram[R_LIST_ROW] = 0;
        if (turn > 0 && at >= last) g_ram[R_LIST_ROW] = (uint8_t)(seen - 1);
        at += turn * (seen - 1);
        at = at < 0 ? 0 : at > last ? last : at;
    }
    int top = at - s_base;
    if (turn || top < 8 || top > s_window - seen - 8) {
        int base = at - (s_window - seen) / 2, end = s_long_n - s_window;
        base = base < 0 ? 0 : base > end ? end : base & ~1;     /* even: the rows' two shades stay */
        if (base != s_base) { s_base = base; window_write(); }
        g_ram[R_LIST_TOP] = (uint8_t)(at - s_base);
    }
    s_scrolled = g_ram[R_LIST_TOP];
}
/* $007E74: it has. From one end of the window to the other = from one end of the list to the other. */
void ad_extra_list_after(void)
{
    int top = g_ram[R_LIST_TOP];
    if (!window_open() || abs(top - s_scrolled) < 2) return;
    s_base = top ? s_long_n - s_window : 0;
    s_scrolled = top;
    window_write();
}

/* $010964: a row's number is about to be drawn at A1, two cells wide. The third digit goes to the left, over the frame,
 * where the game never clears it: the frame comes back when a shorter number follows. The row under the cursor is
 * drawn another way, with two digits only, so the third is always written here. */
static struct { uint16_t at, was; } s_frame[32];
static void list_number(void)
{
    unsigned at = (g_cpu.A[1] - 2u) & 0xFFFFu, i = 0;
    while (i < 32 && s_frame[i].at && s_frame[i].at != at) i++;
    if (i == 32 || s_long_n < 100) return;
    unsigned n = m68k_read16(g_cpu.A[0]);
    if (n < 100) { if (s_frame[i].at) put16(at, s_frame[i].was); return; }
    if (!s_frame[i].at) { s_frame[i].at = (uint16_t)at; s_frame[i].was = (uint16_t)rw(at); }
    put16(at, rw(0xCD3E) + n / 100);                           /* $FFCD3E: the font's first tile and the row's colours */
}

/* $0105FC: the game has listed its own stored units for the hex; ours follow. */
static void hangar_list(void)
{
    int n = store_count();
    s_long_n = 0;
    memset(s_frame, 0, sizeof s_frame);
    if (!n || AD_ROM_SIZE < 0x300000u || g_ram[0xCDE6] || !free_slot()) return;
    unsigned count = rw(R_CHOICE), slots = g_ram[R_ARMIES + 32u * g_ram[R_ARMY] + 8u];
    int same_day = rw(R_STORE + 2) == today();
    for (unsigned i = 0; i < count; i++) {
        unsigned e = R_CHOICE + 4u + 6u * i;
        s_long[i].number = (uint16_t)rw(e); s_long[i].order = (uint16_t)i; s_long[i].rec = (uint32_t)rw(e + 2) << 16 | rw(e + 4);
    }
    for (int i = 0; i < n; i++) {
        uint32_t rec = RECORDS + 24u * (uint32_t)i;
        const uint8_t *p = stored(i);
        unpack(&g_rom[rec], p);
        if (p[7] >> 5 != g_ram[R_ARMY] || (same_day && (p[7] & LOCKED)) || !(g_ram[R_SITE] >> kind_of(&g_rom[rec]) & 1)) continue;
        s_long[count].number = (uint16_t)(slots + (unsigned)i); s_long[count].order = (uint16_t)count; s_long[count].rec = rec;
        count++;
    }
    s_long_n = (int)count;
    s_window = s_long_n > WINDOW ? WINDOW - (s_long_n & 1) : s_long_n;
    s_base = s_scrolled = 0;
    if (s_long_n > s_window) {
        qsort(s_long, count, sizeof *s_long, by_class);
        for (unsigned i = 0; i < count; i++) s_long[i].number = (uint16_t)(i + 1);
    }
    window_write();
}

/* $00F75A: the menu of an empty production hex, A0 = its table. */
static void hangar_menu(void)
{
    if (AD_ROM_SIZE < 0x300000u || g_ram[0xCDE6]) return;
    put_word(TEXT_SEND, 1);
    memcpy(&g_rom[SEND_TABLE], &g_rom[0x00F76C], 32);
    rom32(SEND_TABLE + 2, TEXT_SEND);
    g_cpu.A[0] = SEND_TABLE;
}

/* $010502: that row was chosen. Nothing to send out: say why instead of an empty list. */
static int hangar_none(void)
{
    M68KState cpu = g_cpu;
    if (AD_ROM_SIZE < 0x300000u || g_ram[0xCDE6]) return 0;
    call(0x0105A4u);
    g_cpu = cpu;
    if (rw(R_CHOICE)) return 0;
    int n = store_count(), own = 0, locked = 0;
    for (int i = 0; i < n; i++) {
        uint8_t u[24];
        const uint8_t *p = stored(i);
        if (p[7] >> 5 != g_ram[R_ARMY]) continue;
        own++;
        unpack(u, p);
        locked += rw(R_STORE + 2) == today() && (p[7] & LOCKED) && (g_ram[R_SITE] >> kind_of(u) & 1);
    }
    ad_menu_say(!own ? AD_SAY_EMPTY : !free_slot() ? AD_SAY_FULL : locked ? AD_SAY_TOMORROW : AD_SAY_OTHER_PLACE);
    return 1;
}

/* $01051E: A0 = the record chosen to be sent out; the game writes place and "has acted" into it. */
static void hangar_send(void)
{
    uint32_t rec = g_cpu.A[0] & 0xFFFFFFu;
    int i = (int)((rec - RECORDS) / 24u), n = store_count();
    unsigned u = free_slot();
    if (rec < RECORDS || i >= n || !u) return;
    unpack(&g_ram[u], stored(i));
    store_drop(i, n);
    g_cpu.A[0] = 0xFFFF0000u | u;
    put16(R_UNIT_PTR, 0xFFFF); put16(R_UNIT_PTR + 2, u);
}

static void hangar_beaten(unsigned army)        /* $00B616 */
{
    int n = store_count();
    for (int i = n - 1; i >= 0; i--) if (stored(i)[7] >> 5 == army) store_drop(i, n--);
}

/* ==== the unit limit counts only units sent out ==== */

/* The limit is the army's number of unit records, and the campaign's own store is records with Y = $FE.
 * They move to the hangar's store as far as it has room, the last records first: a map with a lower limit
 * gives those to the next army. */
static void limit_free(void)
{
    unsigned army = rw(0xCC12);
    int n = store_count(), was = n;
    if (g_ram[0xCDE6]) return;
    for (int k = g_ram[army + 8] - 1; k >= 0 && n < STORE_MAX; k--) {
        uint8_t *u = &g_ram[rw(army + 6) + 24u * (unsigned)k];
        if (u[0] != 0xFE || !(u[4] & 15)) continue;
        if (!n) { store_close(0); put16(R_STORE + 2, today()); }
        pack(stored(n), u);
        stored(n++)[7] &= (uint8_t)~LOCKED;
        memset(u, 0, 24);
        u[0] = 0xFF;
    }
    if (n != was) store_close(n);
}

/* $006988: map change, the game has stored, refuelled and repaired the units in the records ($00E3C2, D0 = 3). */
static void limit_map_change(void)
{
    unsigned u = rw(rw(0xCC12) + 6), old = rw(R_UNIT_PTR + 2);
    int n = store_count();
    uint8_t was[24];
    M68KState cpu = g_cpu;
    memcpy(was, &g_ram[u], sizeof was);
    for (int i = 0; i < n; i++) {
        unpack(&g_ram[u], stored(i));
        uint32_t type = TYPES + 34u * rw(u + 2);
        put16(R_UNIT_PTR, 0xFFFF); put16(R_UNIT_PTR + 2, u);
        put16(0xCD10, type >> 16); put16(0xCD12, type & 0xFFFFu);
        g_cpu.D[0] = 3;
        call(0x00E3C2u);
        pack(stored(i), &g_ram[u]);
        stored(i)[7] &= (uint8_t)~LOCKED;
    }
    memcpy(&g_ram[u], was, sizeof was);
    put16(R_UNIT_PTR + 2, old);
    g_cpu = cpu;
    if (n) store_close(n);
    limit_free();
}

/* ==== aircraft do not stop units below them ====
 * The game gives every enemy that can hurt the moving unit a zone of control: its own hex and the six around it (bit 3 of
 * R_REACH, bit 7 when the enemy is hidden) can be entered but not left. Without the zone a unit also passes through the
 * enemy's own hex, as it always could with an enemy that cannot hurt it; no move ends there. */
#define K_AIRCRAFT 2
static int flies_over(const uint8_t *enemy)     /* an aircraft, and the unit about to move is none */
{
    return kind_of(enemy) == K_AIRCRAFT && kind_of(&g_ram[rw(R_UNIT_PTR + 2)]) != K_AIRCRAFT;
}
/* $019752: may the enemy A6 stop the unit? $00AD6E: may the hidden enemy A1 attack the unit it has stopped? D1 = the worth
 * of its best weapon, 0 = no. */
static void air_no_zone(uint32_t enemy)
{
    if (ad_extra_on(AD_EXTRA_AIRZOC) && flies_over(&g_ram[enemy & 0xFFFFu])) g_cpu.D[1] = 0;
}

/* The status bar's count: every record that is taken; with the switch "limit" not those waiting to be sent out. */
int ad_extra_units(int *limit)
{
    unsigned army = R_ARMIES + 32u * (g_ram[R_ARMY] & 7u), u = rw(army + 6);
    int n = 0;
    if (g_ram[0xCDE6] || g_ram[army + 9] != 1 || u < 0xB000u) return -1;
    *limit = g_ram[army + 8];
    for (int k = 0; k < *limit; k++, u += 24) n += g_ram[u] != 0xFF && !(g_ram[u] == 0xFE && ad_extra_on(AD_EXTRA_LIMIT));
    return n;
}

/* As the game goes to a unit chosen in a list: a hex out of view comes to the middle. */
void ad_extra_jump(int x, int y)
{
    M68KState cpu = g_cpu;
    g_cpu.D[1] = (uint32_t)x;
    g_cpu.D[2] = (uint32_t)y;
    call(0x008FEAu);
    call(0x009A52u);                            /* the status bar */
    g_cpu = cpu;
}

/* ==== rewards for campaign maps ==== */

/* Unit types for a great and for a normal victory; none is on offer later than the map's date in the table. */
static const uint16_t s_reward[43][2] = {
    [4] = { 333, 589 }, [6] = { 347, 591 }, [7] = { 423, 346 }, [8] = { 427, 592 }, [9] = { 428, 64 }, [10] = { 15, 12 },
    [11] = { 192, 436 }, [13] = { 597, 447 }, [14] = { 397, 584 }, [15] = { 391, 387 }, [16] = { 616, 600 }, [17] = { 516, 150 },
    [18] = { 399, 28 }, [19] = { 533, 154 }, [20] = { 601, 249 }, [21] = { 393, 450 }, [22] = { 400, 151 }, [23] = { 401, 32 },
    [24] = { 518, 33 }, [25] = { 614, 612 }, [26] = { 439, 449 }, [27] = { 235, 579 }, [28] = { 438, 44 }, [29] = { 376, 686 },
    [30] = { 17, 580 }, [31] = { 507, 31 }, [32] = { 378, 406 }, [33] = { 493, 103 }, [34] = { 107, 598 }, [35] = { 529, 293 },
    [36] = { 583, 29 }, [37] = { 383, 443 }, [38] = { 52, 457 }, [39] = { 444, 491 }, [40] = { 496, 495 }, [41] = { 404, 395 },
};
static unsigned s_given;                        /* told when the player gets the next map */

/* $00B712: the player has won the map, D0 = 0 great victory, 1 victory. The hangar takes the unit, or with both of
 * its switches off the game's own store: a record with Y = $FE. */
static void reward_give(void)
{
    unsigned map = g_ram[0xCC37], type = map < 43 ? s_reward[map][g_cpu.D[0] & 1u] : 0, army = 0;
    if (g_ram[0xCC38] || g_ram[0xCDE6] || !type || g_ram[0xCC39] == 3) return;         /* 3: the campaign is over */
    while (army < 8 && g_ram[R_ARMIES + 32u * army + 9u] != 1) army++;
    if (army == 8) return;
    uint8_t u[24] = { 0xFE };
    uint32_t t = type_at(type);
    set_type(u, type);
    u[4] = g_rom[t + 18] & 15; u[5] = g_rom[t + 12];
    for (unsigned k = 0; k < 4; k++) u[6 + k] = (uint8_t)ammo_max(type, k, 0);
    memset(u + 10, 0xFF, 4);
    u[15] = (uint8_t)army;
    int n = store_count(), own = !ad_extra_on(AD_EXTRA_HANGAR) && !ad_extra_on(AD_EXTRA_LIMIT);
    unsigned free = 0, r = rw(R_ARMIES + 32u * army + 6u);
    for (int k = g_ram[R_ARMIES + 32u * army + 8u]; k > 0 && !free; k--, r += 24) if (g_ram[r] == 0xFF) free = r;
    if (free && (own || n == STORE_MAX)) memcpy(&g_ram[free], u, sizeof u);
    else if (n < STORE_MAX) {
        if (!n) { store_close(0); put16(R_STORE + 2, today()); }
        pack(stored(n), u);
        stored(n)[7] &= (uint8_t)~LOCKED;
        store_close(n + 1);
    } else { fprintf(stderr, "[ADS] Reward: no room for unit %u\n", type); return; }
    s_given = type;
    fprintf(stderr, "[ADS] Reward: map %u, %s victory, unit %u\n", map, g_cpu.D[0] & 1u ? "normal" : "great", type);
}

/* ==== all developed transports and towed anti-tank guns on sale ==== */

#define C_TRANSPORT V_CLASS
#define SHOP_MAX    128

/* $00FA14: the list $FFEC00 holds the types on sale, one per class. A class the map or the nation does not
 * have is missing there and stays so. */
static void shop_types(void)
{
    uint32_t list[SHOP_MAX];
    unsigned count = rw(R_CHOICE), n = 0;
    for (unsigned i = 0; i < count && n < SHOP_MAX; i++) {
        unsigned e = R_CHOICE + 4u + 4u * i;
        uint32_t type = (uint32_t)rw(e) << 16 | rw(e + 2);
        unsigned class = g_rom[type + 22];
        if (class != C_TRANSPORT && class != C_TOWED_AT) { list[n++] = type; continue; }
        for (unsigned k = 0; k < UNIT_TYPES && n < SHOP_MAX; k++) {
            uint32_t t = TYPES + 34u * k;
            if (g_rom[t + 22] == class && (t == type || may_buy(k))) list[n++] = t;
        }
    }
    for (unsigned i = 0; i < n; i++) { put16(R_CHOICE + 4u + 4u * i, list[i] >> 16); put16(R_CHOICE + 6u + 4u * i, list[i] & 0xFFFFu); }
    put16(R_CHOICE, n);
}

/* ==== experience after evolution ==== */

#define C_INFANTRY 36

/* $00F06E: A6 = the unit, its new type set and its experience cleared. Refit comes here too and restores its own. */
static void evolve_experience(void)
{
    uint8_t *u = &g_ram[g_cpu.A[6] & 0xFFFFu];
    if (ad_extra_on(AD_EXTRA_EVOLVE)) u[14] = g_rom[type_at(type_of(u)) + 22u] == C_INFANTRY ? 200 : 150;
    gun_load(u);                                /* the game has filled the other weapons */
}

/* ==== supply at the start of the turn, automation ==== */

static int s_new_turn, s_auto;

/* The game's "supply all" ($01159C) without its tour of the map. */
static void turn_supply(void)
{
    unsigned army = rw(0xCC12), u = rw(army + 6), old = rw(R_UNIT_PTR + 2);
    M68KState cpu = g_cpu;
    uint32_t money = (uint32_t)rw(army) << 16 | rw(army + 2);
    int units = 0;
    for (int n = g_ram[army + 8]; n > 0; n--, u += 24) {
        if (g_ram[u] >= 0xFE || (g_ram[u + 4] & 0xC0)) continue;
        uint8_t was[24];
        put16(R_UNIT_PTR, 0xFFFF); put16(R_UNIT_PTR + 2, u);
        call(0x00CA90u);
        call(0x00E686u);
        if (g_cpu.SR & 4u) continue;            /* nobody supplies it */
        memcpy(was, &g_ram[u], sizeof was);
        call(0x00E3C2u);
        if (!memcmp(was, &g_ram[u], sizeof was)) continue;
        if (g_ram[0xCDB8]) g_ram[u + 4] |= 0x40;
        units++;
    }
    put16(R_UNIT_PTR + 2, old);
    money -= (uint32_t)rw(army) << 16 | rw(army + 2);
    if (units) {
        call(0x009A52u);                        /* the status bar shows the money */
        ad_menu_say_supplied(units, money);
    }
    g_cpu = cpu;
}

void ad_extra_auto(void) { s_auto = 1; }
void ad_extra_map(void)
{
    hangar_to_state();
    if (!s_auto) return;
    s_auto = 0;
    if (g_ram[R_ORDER] || g_ram[0xCDE6] || g_ram[0xCDD2] == 1) return;
    if (!(g_ram[rw(0xCC12) + 0x18] & 0x0F)) { ad_menu_say(AD_SAY_AUTO_NOTHING); return; }
    M68KState cpu = g_cpu;
    ad_menu_say(AD_SAY_AUTO);
    call(0x011428u);                            /* menu "全自动", row "开始" */
    g_cpu = cpu;
}

int ad_extra_hook(uint32_t pc)
{
    switch (pc) {
    case 0x0093FCu: gun_clear(); s_new_turn = 1; return 0;   /* the turn screen */
    case 0x008674u:                             /* the player gets the map */
        if (s_new_turn && !g_ram[0xCDE6] && ad_extra_on(AD_EXTRA_SUPPLY)) turn_supply();
        s_new_turn = 0;
        if (s_given && !g_ram[0xCDE6]) { ad_menu_say_reward(s_given); s_given = 0; }
        return 0;
    case 0x00B712u: if (ad_extra_on(AD_EXTRA_REWARD)) reward_give(); return 0;
    case 0x00E700u: return ad_extra_on(AD_EXTRA_RING) && ring_supply();
    case 0x008AD2u: if (ad_extra_on(AD_EXTRA_RING)) ring_lands(); return 0;
    case 0x00A8A0u: return quick_march();
    case 0x00AB12u: scout_less(6, &g_ram[g_cpu.A[6] & 0xFFFFu]); return 0;      /* D6 = speed: where can it go */
    case 0x011782u: scout_less(6, &g_ram[g_cpu.A[6] & 0xFFFFu]); return 0;      /* the same for the march */
    case 0x00C8E2u: scout_less(1, acting()); return 0;                          /* the panel's "movement" */
    case 0x00ABB8u: s_step = g_cpu.D[6] & 0xFFu; return 0;
    case 0x00C6ACu: scout_waits(); return 0;
    case 0x00C9C2u: return s_goes_on;                                           /* an aircraft's least fuel: when it is done, or at the end of the turn */
    case 0x00C9E0u: scout_less(5, acting()); return 0;
    case 0x00C718u: scout_goes_on(); return 0;
    case 0x00EA12u: scout_less(5, &g_ram[g_cpu.A[6] & 0xFFFFu]); return 0;      /* a partner that has not acted */
    case 0x008A7Au: scout_less(6, &g_ram[g_cpu.A[6] & 0xFFFFu]); return 0;
    case 0x008A84u: {                           /* the army's turn ends, A6 = each unit on the map */
        uint8_t *u = &g_ram[g_cpu.A[6] & 0xFFFFu];
        if (is_scout(u)) u[23] = 0;
        return 0;
    }
    case 0x00FA14u: gun_clear(); if (s_buyer) vehicle_shop(); else if (ad_extra_on(AD_EXTRA_SHOP)) shop_types(); return 0;
    case 0x00FC78u: return s_buyer && vehicle_buy();
    case 0x00C7B4u: case 0x00D212u: case 0x00E3C2u: gun_ready(acting()); return 0;
    case 0x00DD84u: gun_ready(&g_ram[g_cpu.A[5] & 0xFFFFu]); return 0;
    case 0x00DE40u: gun_answers(); return 0;
    case 0x00D42Au: gun_stands(); return 0;
    case 0x0193F0u: owned_go_along(); return 0;
    case 0x019752u: air_no_zone(g_cpu.A[6]); return 0;
    case 0x00AD6Eu: air_no_zone(g_cpu.A[1]); return 0;
    case 0x00A8F2u: {                           /* the row "attack", as $00AA38: with an enemy beside the unit */
        const uint8_t *u = acting();
        if (u && ad_extra_on(AD_EXTRA_MOBILE) && acting_class() == C_DESTROYER && (g_ram[R_REACH + 64u * (u[0] & 63u) + (u[1] & 63u)] & 4)) g_ram[0xCD74] |= 0x40;
        return 0;
    }
    case 0x00D758u: moved_initiative(); return 0;
    case 0x00C6B0u: case 0x00E12Eu: gun_clear(); return 0;
    case 0x00E240u: gun_moves(); return 0;
    case 0x00ED82u: gun_merged(); return 0;
    case 0x014E5Cu: battle_picture(); return 0;
    case 0x00D996u: battle_over(); return 0;
    case 0x00E4DCu: vehicle_replaced(); return 0;
    case 0x00E50Eu: vehicle_supplied(); return 0;
    case 0x00F06Eu: evolve_experience(); return 0;
    case 0x00E904u: vehicle_no_merge(); return 0;
    case 0x019564u: return vehicle_taken();
    case 0x00C17Eu: owned_land(); return 0;
    case 0x006930u: vehicle_store(); return 0;
    case 0x00A90Eu: vehicle_rows(1); if (ad_extra_on(AD_EXTRA_HANGAR)) hangar_row(); return 0;
    case 0x00A922u: return vehicle_chosen() || hangar_store();
    /* also with the switch off: units left in store must not turn up in another game */
    case 0x006088u: case 0x0060EAu:
        if (rw(R_STORE) == SIGNATURE) store_close(0);
        ad_hangar_in(NULL);
        s_given = 0;
        vehicle_forget(0xB000, 256, 1);
        return 0;
    case 0x00B616u: hangar_beaten(g_ram[0xCDBB]); return 0;
    /* a row on screen stays valid when the switch goes off meanwhile (Esc menu) */
    case 0x00A7FCu: return vehicle_chosen() || hangar_store();
    case 0x01051Eu: hangar_send(); return 0;
    case 0x010964u: list_number(); return 0;
    default: break;
    }
    if (pc == 0x0125EEu) vehicle_forget(rw(rw(0xCC12) + 6), g_ram[rw(0xCC12) + 8], 0);
    if (pc == 0x00A7E8u) { vehicle_rows(0); scout_rows(); }
    if (ad_extra_on(AD_EXTRA_LIMIT)) {
        if (pc == 0x0125EEu) limit_free();      /* the player's menus count the free records */
        if (pc == 0x006988u) limit_map_change();
    } else if (!ad_extra_on(AD_EXTRA_HANGAR)) return 0;
    if (pc == 0x00A7E8u && ad_extra_on(AD_EXTRA_HANGAR)) hangar_row();
    if (pc == 0x0105FCu) hangar_list();
    if (pc == 0x00F73Au && !g_ram[0xCDE6]) g_ram[0xCD74] |= 2;      /* the row is there even with nothing to send */
    if (pc == 0x00F75Au) hangar_menu();
    if (pc == 0x010502u) return hangar_none();
    return 0;
}
