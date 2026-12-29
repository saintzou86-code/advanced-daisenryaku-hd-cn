/*
 * ad_mouse.c – mouse control (docs/notes/controls.md, "Mouse").
 *
 *   hover        map: the cursor follows the mouse; lists: the row under the mouse is selected;
 *                choice of a target: the unit under the mouse is selected
 *   left click   map: cursor to the hex, then A; lists: the row, then A; elsewhere A
 *   right click  B (cancel)          middle click  C (map menu)
 *   wheel        lists: up / down one row
 *   merging two units: a click left / right of the middle moves one vehicle to that side, a click on the panel below is A
 *
 * No 68000 code is changed and the framework is not patched. A mouse request enters the game's
 * own direction handling: both direction tables (map loop $008918, list cursor $007F00) map the
 * d-pad value 3 (up + down, impossible on a pad) to a plain rts. At the hook before the d-pad
 * value is used, a pending request turns it into 3; at the hook before the moved cursor is
 * stored, the cursor registers are replaced by the target. Everything after that – bounds
 * check, cursor sprite, status bar, view scroll, list redraw, skipping separator rows – is the
 * game's own code. Buttons are pressed by OR-ing into the joypad bytes right after the V-int
 * read them ($0050F0: $FF0140 held, $FF0141 newly pressed; bits up 0, down 1, left 2, right 3,
 * B 4, C 5, A 6, Start 7).
 *
 * Hook sites (game.toml):
 *   $005222  V-int, after the joypad read: poll the mouse, press buttons
 *   $008828  map loop $0086BE: d7 = held d-pad ($FF0140), before andi.w #$F
 *   $00883E  map loop: d1/d2 = cursor relative to the view after the direction routine,
 *            before the 12 x 10 bounds check and the store to $FFCD1E/$FFCD1F
 *   $007E56  list engine $007D64: d7 = held d-pad (every 6 frames), before andi.w #$F
 *   $007E74  list engine: d1/d2 = column/row after the direction routine, before the store
 *            to $FFCD38/$FFCD39
 *   $00EC2C  the picture where two units merge: d7 = buttons, before they are used
 *
 * The keyboard and pad keep working as before: a real d-pad press cancels a mouse target, and
 * nothing happens while the mouse is not moved or clicked. AD_MOUSE=0 turns it off.
 */
#include "ad_extra.h"
#include "ad_menu.h"
#include "ad_minimap.h"
#include "game_spec.h"
#include "genesis_runtime.h"

#include <SDL2/SDL.h>
#include <math.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

extern uint8_t g_ram[0x010000];

const char *ad_port_setting(const char *key);           /* ad_lang.c */
void ad_port_store(const char *key, const char *value);
int ad_mapzoom_screen_to_map(int gx, int gy, int *mx, int *my);   /* ad_mapzoom.c */

#define SITE_VINT_PAD   0x005222u
#define SITE_MAP_DPAD   0x008828u
#define SITE_MAP_STORE  0x00883Eu
#define SITE_LIST_DPAD  0x007E56u
#define SITE_LIST_STORE 0x007E74u
#define SITE_MERGE_PAD  0x00EC2Cu
#define MERGE_PANEL     168       /* first line of its panel, 320x224 screen */

#define PAD_B     0x10u
#define PAD_C     0x20u
#define PAD_A     0x40u
#define DPAD_MOUSE 3u            /* up + down: a plain rts in both direction tables */

#define SEEN_VINTS   12u         /* a loop counts as running when its hook ran this recently */
#define CLICK_VINTS  180u        /* a click waits this long for the cursor to arrive */
#define PRESS_VINTS  4           /* a synthetic press is held this many V-ints */

/* RAM ($FFxxxx) */
#define R_CUR_X   0xCD1Eu        /* map cursor, relative to the view */
#define R_CUR_Y   0xCD1Fu
#define R_VIEW_X  0xCD20u        /* view origin (hexes) */
#define R_VIEW_Y  0xCD21u
#define R_FINE_X  0xCD14u        /* fine scroll while the view scrolls (words) */
#define R_FINE_Y  0xCD16u
#define R_MAP_X0  0xCC20u        /* bounds of the view origin: X0..X1-12, Y0..Y1-10 */
#define R_MAP_Y0  0xCC21u
#define R_MAP_X1  0xCC22u
#define R_MAP_Y1  0xCC23u
#define R_LIST    0xE420u        /* list records, 14 bytes: x.b, y.b, Text.l, Draw.l, Action.l */
#define R_L_COL   0xCD38u        /* list cursor column / row (row relative to the scroll) */
#define R_L_ROW   0xCD39u
#define R_L_FIRST 0xCD3Au        /* first record index offset */
#define R_L_SCROLL 0xCD3Bu       /* scrolled rows */
#define R_L_COLS  0xCD32u        /* columns (word) */
#define R_L_X     0xCD34u        /* origin tile column / row; row bit 7 = drawn to a RAM window */
#define R_L_Y     0xCD35u
#define R_L_W     0xCD36u        /* records are drawn while their offset is below these */
#define R_L_H     0xCD37u

static int s_enabled = -1;
static uint32_t s_vint;
static uint32_t s_map_seen = 0x80000000u, s_list_seen = 0x80000000u;

static SDL_atomic_t s_down_l, s_down_r, s_down_m, s_wheel;

static int s_gx = -1000, s_gy = -1000;          /* mouse in 1x game pixels */
static int s_hover_hx = -1, s_hover_hy = -1;    /* last hovered hex / list record */
static int s_hover_rec = -1;

static int s_tx = -1, s_ty = -1;                /* map target (absolute hex) */
static int s_map_req;                           /* this pass of the map loop carries it */
static int s_map_click;                         /* press A once the cursor is there */
static uint32_t s_map_click_vint;

static float s_hd_x, s_hd_y;                     /* mouse in HD pixels of the frame, finer than s_gx */
static int s_jump_x = -1, s_jump_y;             /* hex clicked on the minimap */

static int s_lcol = -1, s_lrow = -1;            /* list target */
static int s_list_req;
static int s_list_click;
static uint32_t s_list_click_vint;
static int s_wheel_pending;                     /* + up, - down */

static uint32_t s_merge_seen = 0x80000000u;
static int s_merge_steps, s_merge_end;          /* vehicles to move over: - left, + right; the panel was clicked */

static uint8_t s_press;                         /* synthetic buttons */
static int s_press_left;

static unsigned rw(unsigned a) { return (unsigned)g_ram[a] << 8 | g_ram[a + 1]; }
static int seen(uint32_t v) { return s_vint - v <= SEEN_VINTS; }
static int map_active(void) { return seen(s_map_seen) && (!seen(s_list_seen) || s_map_seen > s_list_seen); }
static int list_active(void) { return seen(s_list_seen) && !map_active(); }

static void press(uint8_t buttons)
{
    s_press = buttons;
    s_press_left = PRESS_VINTS;
}

static int SDLCALL event_watch(void *user, SDL_Event *e)
{
    (void)user;
    if (e->type == SDL_MOUSEBUTTONDOWN) {
        if (e->button.button == SDL_BUTTON_LEFT)        SDL_AtomicAdd(&s_down_l, 1);
        else if (e->button.button == SDL_BUTTON_RIGHT)  SDL_AtomicAdd(&s_down_r, 1);
        else if (e->button.button == SDL_BUTTON_MIDDLE) SDL_AtomicAdd(&s_down_m, 1);
    } else if (e->type == SDL_MOUSEWHEEL) {
        int y = e->wheel.y;
        if (e->wheel.direction == SDL_MOUSEWHEEL_FLIPPED) y = -y;
        SDL_AtomicAdd(&s_wheel, y);
    }
    return 1;
}

/* Mouse position in 1x game pixels: the renderer's logical canvas is 224 lines high and
 * 320 px plus both side margins wide (1x, HD and the 16:9 frame alike). */
static int mouse_game_xy(int *gx, int *gy)
{
    static const char *file;
    static int asked;
    if (!asked) { asked = 1; file = getenv("AD_MOUSE_FILE"); }
    if (file) {                                     /* tests without a window: "x y left-clicks" */
        static int clicks;
        FILE *f = fopen(file, "r");
        int n = 0, ok = f && fscanf(f, "%d %d %d", gx, gy, &n) == 3;
        if (f) fclose(f);
        if (ok) { s_hd_x = (float)(*gx + 39) * 4 + 2; s_hd_y = (float)*gy * 4 + 2; }
        if (ok && n > clicks) { clicks = n; SDL_AtomicAdd(&s_down_l, 1); }
        return ok;
    }
    SDL_Window *w = SDL_GetMouseFocus();
    if (!w || SDL_GetKeyboardFocus() != w) return 0;
    SDL_Renderer *r = SDL_GetRenderer(w);
    if (!r) return 0;
    int wx, wy, lw, lh;
    SDL_GetMouseState(&wx, &wy);
    SDL_RenderGetLogicalSize(r, &lw, &lh);
    if (lw <= 0 || lh <= 0) return 0;
    float lx, ly;
    SDL_RenderWindowToLogical(r, wx, wy, &lx, &ly);
    double s = lh / 224.0;
    *gx = (int)floor(lx / s - (lw / s - 320.0) / 2.0);
    *gy = (int)floor(ly / s);
    s_hd_x = (float)(lx / s * 4);
    s_hd_y = (float)(ly / s * 4);
    return 1;
}

/* ---- map ---- */

static void cursor_abs(int *x, int *y)
{
    *x = g_ram[R_CUR_X] + g_ram[R_VIEW_X];
    *y = g_ram[R_CUR_Y] + g_ram[R_VIEW_Y];
}

/* Hex under a screen point; 0 when it is off the map. Hex (X, Y) covers map pixels
 * x 24X (+12 on odd Y) .. +24, y 16Y .. +16 (docs/notes/map.md). */
static int screen_hex(int gx, int gy, int *hx, int *hy)
{
    int mx, my, z = ad_mapzoom_screen_to_map(gx, gy, &mx, &my);
    if (z == 0) return 0;
    if (z < 0) {
        /* the game's view: screen = map - (24*X0 - 10, 16*Y0 - 8) - 8*fine scroll; the
         * viewport is y 8-167, the edge masks cover 10 px on each side */
        if (gy < 8 || gy >= 168 || gx < 10 || gx >= 310) return 0;
        mx = gx + 24 * g_ram[R_VIEW_X] - 10 + 8 * (int16_t)rw(R_FINE_X);
        my = gy + 16 * g_ram[R_VIEW_Y] - 8 + 8 * (int16_t)rw(R_FINE_Y);
    }
    if (mx < 0 || my < 0) return 0;
    int y = my / 16, x = mx - ((y & 1) ? 12 : 0);
    if (x < 0) return 0;
    x /= 24;
    /* the cursor reaches what the view can show: X0 .. X1-1, Y0 .. Y1-1 */
    if (x < g_ram[R_MAP_X0] || x >= g_ram[R_MAP_X1] || y < g_ram[R_MAP_Y0] || y >= g_ram[R_MAP_Y1]) return 0;
    *hx = x;
    *hy = y;
    return 1;
}

static int clampi(int v, int lo, int hi) { return v < lo ? lo : v > hi ? hi : v; }

/* ---- lists ---- */

int ad_mapzoom_ui_dx(void);      /* ad_mapzoom.c */
int ad_mapzoom_on_map(void);

/* Screen pixel of the list's tile (0, 0). A plain list is drawn into plane A (no scroll); over the
 * map it is the status bar, whose buffer rows stand 3 rows further up on screen (weapon menu: row
 * 25 at line 176). With bit 7 of $FFCD35 it is drawn into the window buffer $FFE200, shown as the
 * sprite object $FFD140 (+$10 x, +$14 y, VDP coordinates = screen + 128; $00F78E). */
static int list_origin(int *ox, int *oy)
{
    if (!(g_ram[R_L_Y] & 0x80u)) { *ox = 0; *oy = ad_mapzoom_on_map() ? -24 : 0; return 1; }
    int x = (int)rw(0xD150) - 128, y = (int)rw(0xD154) - 128;
    if (x < -64 || x >= 320 || y < -64 || y >= 224) return 0;
    *ox = x + ad_mapzoom_ui_dx();
    *oy = y;
    return 1;
}

/* Record under a screen point (absolute index into $FFE420), or -1. Records are drawn at tile
 * (origin + their offset from the first visible record) in 16x16 text, two tile rows high
 * ($007FD6). A row is hit from 4 px above its text to 4 px below (rows 16 or 24 px apart);
 * the nearest row wins, and on it the record starting furthest right left of the mouse.
 * Rows one tile apart (the weapon menu) hold 8x8 text: exactly the row under the mouse. */
static int list_record_at(int gx, int gy)
{
    int ox, oy;
    if (!list_origin(&ox, &oy)) return -1;
    int cols = (int)rw(R_L_COLS);
    if (cols <= 0 || cols > 16) return -1;
    int first = g_ram[R_L_SCROLL] * cols + g_ram[R_L_FIRST];
    const uint8_t *a3 = &g_ram[R_LIST + first * 14];
    int best = -1, best_d = 1 << 30, best_x = -1;
    const uint8_t *below = a3 + cols * 14;
    int small = !(below[0] == 0xFF && below[1] == 0xFF) && (uint8_t)(below[1] - a3[1]) == 1;
    int above = small ? 0 : 4, high = small ? 8 : 20, mid = small ? 4 : 8;
    for (int k = first; k < first + 64 && R_LIST + (k + 1) * 14 <= 0xE800; k++) {
        const uint8_t *r = &g_ram[R_LIST + k * 14];
        if (r[0] == 0xFF && r[1] == 0xFF) break;
        uint8_t dx = (uint8_t)(r[0] - a3[0]), dy = (uint8_t)(r[1] - a3[1]);
        if (dx >= g_ram[R_L_W] || dy >= g_ram[R_L_H]) continue;
        if (r[10] == 1) continue;                    /* separator (skipped by the cursor) */
        if (!(r[10] | r[11] | r[12] | r[13])) continue;   /* no action: not selectable */
        int px = ox + 8 * ((g_ram[R_L_X] & 0x7F) + dx), py = oy + 8 * ((g_ram[R_L_Y] & 0x7F) + dy);
        if (gy < py - above || gy >= py + high || gx < px - 8) continue;
        int d = abs(gy - (py + mid));
        if (d < best_d || (d == best_d && px > best_x)) { best_d = d; best_x = px; best = k; }
    }
    return best;
}

static void list_target(int rec)
{
    int cols = (int)rw(R_L_COLS);
    s_lcol = rec % cols;
    s_lrow = rec / cols - g_ram[R_L_SCROLL];
}

/* Choice of a unit on the map (target of an attack, partner of a merger): a list that shows one row
 * at a time and moves the map cursor to that unit. Its records draw with $00D5D8; their text pointer
 * leads to an entry with the unit's record at +4. Returns the unit's row, -1 none there, -2 another list. */
#define DRAW_UNIT_ROW 0x00D5D8u
static uint32_t rl(unsigned a) { return (uint32_t)rw(a) << 16 | rw(a + 2); }
static int unit_row_at(int gx, int gy)
{
    if (rl(R_LIST + 6) != DRAW_UNIT_ROW || rw(R_L_COLS) != 1) return -2;
    int hx, hy;
    if (!screen_hex(gx, gy, &hx, &hy)) return -1;
    for (int k = 0; k < 64; k++) {
        unsigned r = R_LIST + (unsigned)k * 14u;
        if (rw(r) == 0xFFFFu || rl(r + 6) != DRAW_UNIT_ROW) break;
        unsigned e = rl(r + 2) & 0xFFFFu, u = rw(e + 6);
        if (u >= 0xB000u && u < 0xC800u && g_ram[u] == hy && g_ram[u + 1] == hx) return k;
    }
    return -1;
}
static int s_unit_row = -1;                     /* row wanted in such a list: reached by single steps */
static int unit_row_now(void) { return g_ram[R_L_SCROLL] + g_ram[R_L_ROW]; }

static int list_at_target(void)
{
    if (s_unit_row >= 0) return unit_row_now() == s_unit_row;
    return g_ram[R_L_COL] == s_lcol && g_ram[R_L_ROW] == s_lrow;
}

/* ---- per V-int ---- */

static void vint(void)
{
    s_vint++;
    int gx, gy, have = mouse_game_xy(&gx, &gy);
    if (have) ad_minimap_mouse(&gx, gy);
    int moved = have && (gx != s_gx || gy != s_gy);
    if (have) { s_gx = gx; s_gy = gy; }

    int l = SDL_AtomicSet(&s_down_l, 0), r = SDL_AtomicSet(&s_down_r, 0), m = SDL_AtomicSet(&s_down_m, 0);
    int wheel = SDL_AtomicSet(&s_wheel, 0);
    if (!have) l = r = m = wheel = 0;               /* outside the window or not focused */

    if (r) { s_tx = -1; s_map_click = 0; s_lcol = s_unit_row = -1; s_list_click = 0; press(PAD_B); }
    else if (m) { s_tx = -1; s_map_click = 0; press(PAD_C); }

    if (l && map_active() && ad_minimap_hex(s_hd_x, s_hd_y, &s_jump_x, &s_jump_y)) {
        s_jump_x = clampi(s_jump_x, g_ram[R_MAP_X0], g_ram[R_MAP_X1] - 1);
        s_jump_y = clampi(s_jump_y, g_ram[R_MAP_Y0], g_ram[R_MAP_Y1] - 1);
        s_tx = -1; s_map_click = 0;
        l = 0;
    }
    if (map_active()) {
        int hx, hy, on = screen_hex(s_gx, s_gy, &hx, &hy);
        if (!s_map_click && moved && on && (hx != s_hover_hx || hy != s_hover_hy)) {
            s_tx = hx; s_ty = hy;                    /* hover: follow */
        }
        if (on) { s_hover_hx = hx; s_hover_hy = hy; } else { s_hover_hx = s_hover_hy = -1; }
        if (l && on) {
            s_tx = hx; s_ty = hy;
            s_map_click = 1;
            s_map_click_vint = s_vint;
        }
        if (s_map_click) {
            int cx, cy;
            cursor_abs(&cx, &cy);
            int still = rw(R_FINE_X) == 0 && rw(R_FINE_Y) == 0;
            if (cx == s_tx && cy == s_ty && still) {
                s_map_click = 0;
                s_tx = -1;
                press(PAD_A);
            } else if (s_vint - s_map_click_vint > CLICK_VINTS) {
                s_map_click = 0;
                s_tx = -1;
            }
        }
    } else {
        s_tx = -1; s_map_click = 0; s_hover_hx = s_hover_hy = -1;
    }

    if (list_active()) {
        int rec = list_record_at(s_gx, s_gy), unit = rec < 0 ? unit_row_at(s_gx, s_gy) : -2;
        if (unit < 0 && !s_list_click) s_unit_row = -1;
        if (!s_list_click && moved && unit >= 0) s_unit_row = unit;
        if (!s_list_click && moved && rec >= 0 && rec != s_hover_rec) list_target(rec);
        s_hover_rec = rec;
        if (l && unit >= 0) {
            s_unit_row = unit;
            s_list_click = 1;
            s_list_click_vint = s_vint;
        } else if (l && unit == -2) {
            s_unit_row = -1;
            if (rec >= 0) {
                list_target(rec);
                s_list_click = 1;
                s_list_click_vint = s_vint;
            } else {
                int ox, oy;
                if (!list_origin(&ox, &oy)) press(PAD_A);   /* place unknown: confirm the highlighted row */
            }                                        /* else: beside the rows, nothing */
        }
        if (wheel) { s_wheel_pending = clampi(s_wheel_pending + wheel, -3, 3); s_lcol = s_unit_row = -1; s_list_click = 0; }
        if (s_list_click && (s_lcol >= 0 || s_unit_row >= 0) && list_at_target()) {
            s_list_click = 0;
            s_lcol = s_unit_row = -1;
            press(PAD_A);
        } else if (s_list_click && s_vint - s_list_click_vint > CLICK_VINTS) {
            s_list_click = 0;
            s_lcol = s_unit_row = -1;
        }
    } else {
        s_lcol = s_unit_row = -1; s_list_click = 0; s_hover_rec = -1; s_wheel_pending = 0;
        if (seen(s_merge_seen)) {
            if (l && s_gy >= MERGE_PANEL) s_merge_end = 1;
            else if (l) s_merge_steps = clampi(s_merge_steps + (s_gx < 160 ? -1 : 1), -9, 9);
        } else if (l && !map_active()) press(PAD_A);        /* other screens: briefings, turn screen ... */
    }

    if (s_press_left > 0) {
        g_ram[0x0140] |= s_press;
        if (s_press_left == PRESS_VINTS) g_ram[0x0141] |= s_press;   /* newly pressed: first V-int */
        s_press_left--;
    }
}

int ad_mouse_on(void) { return s_enabled > 0; }
void ad_mouse_switch(int on)
{
    s_enabled = on;
    s_tx = s_lcol = s_unit_row = -1;
    s_map_click = s_list_click = s_wheel_pending = 0;
    SDL_AtomicSet(&s_down_l, 0); SDL_AtomicSet(&s_down_r, 0); SDL_AtomicSet(&s_down_m, 0); SDL_AtomicSet(&s_wheel, 0);
    ad_port_store("mouse", on ? "on" : "off");
}

int ad_mouse_hook(uint32_t pc)
{
    if (s_enabled < 0) {
        const char *e = getenv("AD_MOUSE"), *v = ad_port_setting("mouse");
        s_enabled = e ? atoi(e) != 0 : !v || strcmp(v, "off") != 0;
        SDL_AddEventWatch(event_watch, NULL);
        fprintf(stderr, "[ADS] Mouse control: %s\n", s_enabled ? "on (AD_MOUSE=0 = off)" : "off");
    }
    if (!s_enabled) return 0;
    switch (pc) {
    case SITE_VINT_PAD:
        vint();
        return 0;
    case SITE_MAP_DPAD:
        s_map_seen = s_vint;
        s_map_req = 0;
        if (s_jump_x >= 0) {
            ad_extra_jump(s_jump_x, s_jump_y);
            s_jump_x = -1;
            return 0;
        }
        if ((g_cpu.D[7] & 0x0Fu) != 0) { s_tx = -1; s_map_click = 0; return 0; }   /* the pad wins */
        if (s_tx >= 0) {
            int cx, cy;
            cursor_abs(&cx, &cy);
            if (cx != s_tx || cy != s_ty) {
                g_cpu.D[7] = (g_cpu.D[7] & ~0xFFu) | DPAD_MOUSE;
                s_map_req = 1;
            } else if (!s_map_click) {
                s_tx = -1;                           /* hover reached */
            }
        }
        return 0;
    case SITE_MAP_STORE:
        if (s_map_req) {
            s_map_req = 0;
            /* relative to the view, held inside it: at an edge the game's scroll routines move
             * the view and the next pass goes on from there */
            int rx = clampi(s_tx - g_ram[R_VIEW_X], 0, 11), ry = clampi(s_ty - g_ram[R_VIEW_Y], 0, 9);
            g_cpu.D[1] = (g_cpu.D[1] & ~0xFFFFu) | (uint32_t)rx;
            g_cpu.D[2] = (g_cpu.D[2] & ~0xFFFFu) | (uint32_t)ry;
        }
        return 0;
    case SITE_LIST_DPAD:
        s_list_seen = s_vint;
        s_list_req = 0;
        if ((g_cpu.D[7] & 0x0Fu) != 0) { s_lcol = s_unit_row = -1; s_list_click = 0; s_wheel_pending = 0; return 0; }
        if (s_wheel_pending) {
            g_cpu.D[7] = (g_cpu.D[7] & ~0xFFu) | (s_wheel_pending > 0 ? 0x01u : 0x02u);
            s_wheel_pending += s_wheel_pending > 0 ? -1 : 1;
        } else if (s_unit_row >= 0) {
            int now = unit_row_now();
            if (now != s_unit_row) g_cpu.D[7] = (g_cpu.D[7] & ~0xFFu) | (now > s_unit_row ? 0x01u : 0x02u);
            else if (!s_list_click) s_unit_row = -1;
        } else if (s_lcol >= 0) {
            if (!list_at_target()) {
                g_cpu.D[7] = (g_cpu.D[7] & ~0xFFu) | DPAD_MOUSE;
                s_list_req = 1;
            } else if (!s_list_click) {
                s_lcol = -1;
            }
        }
        return 0;
    case SITE_MERGE_PAD:
        if (!seen(s_merge_seen)) { s_merge_steps = s_merge_end = 0; ad_menu_say(AD_SAY_MERGE); }
        s_merge_seen = s_vint;
        if (g_cpu.D[7] & 0x7Fu) { s_merge_steps = 0; return 0; }           /* the pad wins */
        if (s_merge_steps) {
            g_cpu.D[7] = (g_cpu.D[7] & ~0xFFu) | (s_merge_steps < 0 ? 0x04u : 0x08u);
            s_merge_steps += s_merge_steps < 0 ? 1 : -1;
        } else if (s_merge_end) { s_merge_end = 0; g_cpu.D[7] = (g_cpu.D[7] & ~0xFFu) | PAD_A; }
        return 0;
    case SITE_LIST_STORE:
        if (s_list_req) {
            s_list_req = 0;
            g_cpu.D[1] = (g_cpu.D[1] & ~0xFFFFu) | (uint32_t)s_lcol;
            g_cpu.D[2] = (g_cpu.D[2] & ~0xFFFFu) | (uint32_t)s_lrow;
        }
        return 0;
    default:
        return 0;
    }
}
