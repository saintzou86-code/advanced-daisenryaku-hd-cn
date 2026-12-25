/*
 * ad_quick.c – quick start: past the logos and menus straight into a map (docs/notes/hd-art.md,
 * "Quick start").
 *
 *   AD_START=<n>        standard mode, scenario n of the list (0 = the first)
 *   AD_START=campaign   the campaign's first map
 *
 * No jump into the game's code: the menus are walked by their own list engine, fast-forwarded, so
 * the map is set up exactly as by hand. What to do next is decided by the screen that is up, not
 * by waiting times. Control goes back to the player when the map loop runs. A key pressed
 * meanwhile does no harm; after TIMEOUT V-ints it gives up and leaves the player in the menu.
 *
 * Hook sites (shared with ad_mouse.c, which describes them): $005222 joypad read, $007E56 list
 * engine before the d-pad value is used, $008828 map loop.
 */
#include "game_spec.h"
#include "genesis_runtime.h"

#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

extern uint8_t g_ram[0x010000];

#define R_LIST     0xE420u          /* 14-byte records: ID.w, Text.l, Draw.l, Action.l; $FFFF ends */
#define ACT_CAMPAIGN 0x006088u
#define ACT_STANDARD 0x0060EAu
#define PAD_A      0x40u
#define PAD_START  0x80u
#define TIMEOUT    9000u
#define SPEED      128.0

enum { OFF, TITLE, SETTINGS, SCENARIOS, BEGIN, LOADING };
static int s_state = -1, s_scenario, s_campaign;
static uint32_t s_vint, s_list_vint, s_ready;   /* no new step before V-int s_ready */
static uint32_t s_settings;                     /* first text of the settings list */
static int s_step;                              /* d-pad value for the list engine */

static uint32_t r32(unsigned a) { return (uint32_t)g_ram[a] << 24 | (uint32_t)g_ram[a + 1] << 16 | (uint32_t)g_ram[a + 2] << 8 | g_ram[a + 3]; }
static int records(void)
{
    int n = 0;
    while (n < 64 && !(g_ram[R_LIST + n * 14] == 0xFF && g_ram[R_LIST + n * 14 + 1] == 0xFF)) n++;
    return n;
}
static int selected(void)
{
    int cols = g_ram[0xCD32] << 8 | g_ram[0xCD33];
    return (g_ram[0xCD3B] + g_ram[0xCD39]) * (cols > 0 ? cols : 1) + g_ram[0xCD3A] + g_ram[0xCD38];
}
static uint32_t action(int rec) { return r32(R_LIST + (unsigned)rec * 14u + 10u) & 0xFFFFFFu; }
static int find_action(uint32_t a)
{
    for (int i = 0, n = records(); i < n; i++) if (action(i) == a) return i;
    return -1;
}

static void finish(const char *how)
{
    s_state = OFF;
    g_game_ff_request = 0.0;
    fprintf(stderr, "[ADS] Quick start: %s after %u frames\n", how, (unsigned)s_vint);
}
/* Held a few V-ints like a real press; "newly pressed" in the first one only. A press can still be
 * missed while a screen is being built, so every state presses again when nothing came of it. */
static uint8_t s_button;
static int s_held;
static void press(uint8_t button, uint32_t rest)
{
    s_button = button;
    s_held = 4;
    s_ready = s_vint + rest;
}

static void vint(void)
{
    static int log = -1, was = -1;
    if (log < 0) log = getenv("AD_START_LOG") != NULL;
    if (log && (was != s_state || s_vint % 200u == 0))
        fprintf(stderr, "[ADS] Quick start: state %d frame %u, list %u ago, row %d of %d\n", s_state,
                (unsigned)s_vint, (unsigned)(s_vint - s_list_vint), selected(), records());
    was = s_state;
    if (++s_vint > TIMEOUT) { finish("gave up"); return; }
    g_game_ff_request = SPEED;
    s_step = 0;
    if (s_held > 0) {
        g_ram[0x0140] |= s_button;
        if (s_held-- == 4) g_ram[0x0141] |= s_button;
    }
    if (s_vint < s_ready) return;
    int list = s_vint - s_list_vint < 12 && s_list_vint,    /* its hook runs every 6 V-ints */
        at = selected(), n = records();
    int standard = list ? find_action(ACT_STANDARD) : -1;
    uint32_t text = r32(R_LIST + 2);
    switch (s_state) {
    case TITLE:
        if (standard < 0) { press(PAD_START, 240); break; }     /* START resets the intro: not again before the title is up */
        {
            int want = s_campaign ? find_action(ACT_CAMPAIGN) : standard;
            if (at != want) { s_step = at < want ? 2 : 1; break; }
        }
        press(PAD_A, 40);
        s_state = s_campaign ? LOADING : SETTINGS;
        break;
    case SETTINGS:                              /* first row: choose the scenario */
        if (!list || standard >= 0) break;
        s_settings = text;
        press(PAD_A, 40);
        s_state = SCENARIOS;
        break;
    case SCENARIOS:
        if (!list) break;
        if (text == s_settings) { press(PAD_A, 40); break; }
        if (s_scenario >= n) { finish("no such scenario"); break; }
        if (at != s_scenario) { s_step = at < s_scenario ? 2 : 1; break; }
        press(PAD_A, 40);
        s_state = BEGIN;
        break;
    case BEGIN:                                 /* last row: start */
        if (!list) break;
        if (text != s_settings) { press(PAD_A, 40); break; }
        if (at != n - 1) { s_step = 1; break; }
        press(PAD_A, 40);
        s_state = LOADING;
        break;
    case LOADING:                               /* turn screen; before it the campaign's briefing */
        press(s_campaign && !list && (s_vint / 40u & 1u) ? PAD_START : PAD_A, 40);
        break;
    default:
        break;
    }
}

void ad_quick_hook(uint32_t pc)
{
    if (s_state < 0) {
        const char *e = getenv("AD_START");
        s_state = OFF;
        if (e && *e) {
            s_campaign = !strcmp(e, "campaign");
            char *end;
            long v = strtol(e, &end, 10);
            if (s_campaign || (!*end && v >= 0 && v < 64)) { s_scenario = (int)v; s_state = TITLE; }
            else fprintf(stderr, "[ADS] AD_START: expected a scenario number or \"campaign\"\n");
        }
    }
    if (s_state == OFF) return;
    if (pc == 0x005222u) vint();
    else if (pc == 0x007E56u) {
        s_list_vint = s_vint;
        if (s_step) g_cpu.D[7] = (g_cpu.D[7] & ~0xFFu) | (uint32_t)s_step;
    } else if (pc == 0x008828u && s_state == LOADING) finish("map reached");
}
