/*
 * ad_minimap.c - small map in the lower right corner, beside the status bar (docs/notes/frame.md, "Minimap").
 * The status panel moves left over the camouflage plate, the map gets the room on the right. Switch in the Esc
 * menu, default on; AD_MINIMAP=0|1 sets it for one launch.
 *
 * Terrain in plain colours, towns and units in their armies' colours, a frame for the part of the map in
 * view. Only while the HD map with HD art is up; everything is read from RAM, nothing is written to it.
 *
 * Fog of war: a unit is shown by the test of the game's own map ($012D4A: byte 4 bit 4, byte $10 bit 7), and
 * a unit of another side only on a hex the player sees now ($FF4000, one bit per hex, $012776). Those
 * flags belong to the army in play: while the computer moves no units are drawn at all. (The game's
 * own overview, C key, shows no units, only terrain and towns.)
 */
#include "ad_ground.h"
#include "ad_draw.h"
#include "ad_minimap.h"

#include <stdio.h>
#include <stdlib.h>
#include <string.h>

extern uint8_t g_ram[0x010000];

const char *ad_port_setting(const char *key);           /* ad_lang.c */
void ad_port_store(const char *key, const char *value);

#define RAM_SEEN     0x4000u                    /* 64 x 64 bits: hexes the army in play sees */
#define RAM_TERRAIN  0xA000u
#define RAM_UNITS    0xB000u
#define RAM_ARMIES   0xC800u                    /* +9: 1 player, 2 computer; +11: armies on its side, one bit each */
#define RAM_ARMY     0xCC17u
#define RAM_FOG      0xCC27u                    /* 0 nobody, 1 all, 2 players, 3 computer ($0128FE) */
#define RAM_DEMO     0xCDE6u                    /* not 0: no fog */
#define RAM_SEASON   0xCDABu

/* HD pixels; the status bar is lines 168-223 */
#define TOP    (168 * Z4)
#define ROWS   (56 * Z4)
#define PANEL  (320 * Z4)                       /* the picture's width */
#define FROM   32                               /* the panel's frame is columns 36-1243 of the picture */
#define TO     1248
#define LEFT   8                                /* where column FROM goes */
#define SHIFT(margin) ((margin) + FROM - LEFT)
#define BOX_W  344
static uint32_t s_box[ROWS][BOX_W];
static uint32_t s_land[ROWS][BOX_W];            /* terrain, fog and towns, without units */

static int s_on = -1, s_up, s_bright, s_margin;
static int s_hold;                              /* another army has just taken over: its flags may not be there yet */
static uint8_t s_fade[3][256];

/* What the picture was made from. */
typedef struct {
    uint8_t terrain[4096], seen[512];
    uint8_t season, fog, made, pad;
} Land;
typedef struct {
    uint8_t unit[256][4];                       /* x + 1, y, colour, side; 0 = not shown */
    int view[4];
} Top;
static Land s_land_of;
static Top s_top_of;

static struct { int px0, py0, px1, py1; float scale; int x, y, w, h; } s_m;    /* map pixels; place in the box */

static const uint32_t s_colour[4] = { 0x5AA2FFu, 0xFF4A34u, 0x5CF07Cu, 0xFFDC3Cu };    /* B R G Y */

int ad_minimap_on(void)
{
    if (s_on < 0) {
        const char *e = getenv("AD_MINIMAP"), *v = ad_port_setting("minimap");
        s_on = e ? *e != '0' : !v || strcmp(v, "off") != 0;
    }
    return s_on;
}
void ad_minimap_switch(int on)
{
    s_on = on;
    ad_port_store("minimap", on ? "on" : "off");
}

/* ==== terrain ==== */

static uint32_t hex_colour(Ground g)
{
    static const uint32_t c[T_KINDS] = {
        [T_NEUTRAL] = 0x1C1C18u, [T_PLAIN] = 0x86A44Eu, [T_FOREST] = 0x33602Au, [T_ROUGH] = 0xAB9360u,
        [T_DESERT] = 0xD6BE82u, [T_MOUNTAIN] = 0x7C634Au, [T_SEA] = 0x2B5F92u, [T_PORT] = 0x2B5F92u,
        [T_SEABRIDGE] = 0x2B5F92u, [T_SEARAILBRIDGE] = 0x2B5F92u, [T_FORT] = 0x8F8468u, [T_SWAMP] = 0x5D7F62u,
        [T_SINK] = 0x46503Cu, [T_BOCAGE] = 0x5F863Au, [T_SHALLOWS] = 0x5A98BEu,
    };
    uint32_t p = c[g.kind] ? c[g.kind] : c[T_PLAIN];        /* roads, rivers and towns lie in the plain */
    int water = g.kind == T_SEA || g.kind == T_PORT || g.kind == T_SEABRIDGE || g.kind == T_SEARAILBRIDGE || g.kind == T_SHALLOWS;
    if (g.kind == T_NEUTRAL) return p;
    if (water) return g.ice ? 0xB4CAD8u : p;
    if (g.weather == W_SNOW) return mix(p, 0xEEF2F6u, g.kind == T_FOREST ? 90 : 170) & 0xFFFFFFu;
    if (g.weather == W_MUD) return mix(p, 0x6E5436u, 90) & 0xFFFFFFu;
    return p;
}

static int fog_on(void)                         /* $0128FE */
{
    int fog = g_ram[RAM_FOG], who = g_ram[RAM_ARMIES + (g_ram[RAM_ARMY] & 7u) * 32u + 9u];
    if (g_ram[RAM_DEMO] || !fog) return 0;
    return fog == 1 || (fog == 2 ? who == 1 : who == 2);
}
static int seen(int i) { return !s_land_of.fog || (s_land_of.seen[i >> 3] >> (i & 7) & 1); }

static void to_box(float mx, float my, float *x, float *y)
{
    *x = (float)s_m.x + (mx - (float)s_m.px0) * s_m.scale;
    *y = (float)s_m.y + (my - (float)s_m.py0) * s_m.scale;
}

/* The map's place: as large as the room allows, one scale for both directions. */
static void fit(void)
{
    int x0 = 64, y0 = 64, x1 = -1, y1 = -1;
    for (int i = 0; i < 4096; i++) {
        if (s_land_of.terrain[i] & 0x80u) continue;
        int x = i & 63, y = i >> 6;
        if (x < x0) x0 = x;
        if (x > x1) x1 = x;
        if (y < y0) y0 = y;
        if (y > y1) y1 = y;
    }
    s_m.w = 0;
    if (x1 < 0) return;
    int room_w = BOX_W - 12, room_h = ROWS - 12;
    s_m.px0 = 24 * x0; s_m.px1 = 24 * x1 + 36;
    s_m.py0 = 16 * y0; s_m.py1 = 16 * y1 + 16;
    float a = (float)room_w / (float)(s_m.px1 - s_m.px0), b = (float)room_h / (float)(s_m.py1 - s_m.py0);
    s_m.scale = a < b ? a : b;
    s_m.w = (int)((float)(s_m.px1 - s_m.px0) * s_m.scale + .01f);
    s_m.h = (int)((float)(s_m.py1 - s_m.py0) * s_m.scale + .01f);
    s_m.x = 6 + (room_w - s_m.w) / 2;
    s_m.y = (ROWS - s_m.h) / 2;
}

/* Hexes under the four quarters of every pixel; made once per map. */
static int16_t s_hex[ROWS][BOX_W][4];
static void hex_row(void *ctx, int j)
{
    (void)ctx;
    for (int i = 0; i < s_m.w; i++)
        for (int q = 0; q < 4; q++)
            s_hex[j][i][q] = (int16_t)ad_hex_at((float)s_m.px0 + ((float)i + .25f + .5f * (float)(q & 1)) / s_m.scale,
                                                (float)s_m.py0 + ((float)j + .25f + .5f * (float)(q >> 1)) / s_m.scale);
}

static void line(const Canvas *c, float x0, float y0, float x1, float y1, float r, uint32_t col)
{
    float dx = x1 - x0, dy = y1 - y0, len = dx * dx + dy * dy;
    int ax = (int)floorf((x0 < x1 ? x0 : x1) - r - 1), bx = (int)ceilf((x0 > x1 ? x0 : x1) + r + 1);
    int ay = (int)floorf((y0 < y1 ? y0 : y1) - r - 1), by = (int)ceilf((y0 > y1 ? y0 : y1) + r + 1);
    for (int y = ay; y <= by; y++) for (int x = ax; x <= bx; x++) {
        if (x < s_m.x || y < s_m.y || x >= s_m.x + s_m.w || y >= s_m.y + s_m.h) continue;
        float u = (float)x + .5f - x0, v = (float)y + .5f - y0, t = len > 0 ? (u * dx + v * dy) / len : 0;
        t = t < 0 ? 0 : t > 1 ? 1 : t;
        u -= dx * t; v -= dy * t;
        float a = r + .5f - sqrtf(u * u + v * v);
        if (a > 0) blend(c, x, y, col, a >= 1 ? 256 : (unsigned)(a * 256));
    }
}
static void rect(const Canvas *c, int x, int y, int w, int h, uint32_t col)
{
    for (int j = y; j < y + h; j++) for (int i = x; i < x + w; i++) blend(c, i, j, col, 256);
}
static uint32_t shaded(uint32_t p, int i) { return seen(i) ? p : light(p, 142, 148, 158) & 0xFFFFFFu; }

/* A mark on a hex: size in pixels from the size of a hex, never less than 2. */
static void mark(const Canvas *c, int i, float part, int rim, uint32_t edge, uint32_t col)
{
    float hx, hy, x, y;
    int w = (int)(24 * s_m.scale * part + .5f), h = (int)(16 * s_m.scale * part + .5f);
    if (h < 2) h = 2;
    if (w > h * 5 / 4 + 1) w = h * 5 / 4 + 1;
    if (w < 2) w = 2;
    ad_hex_centre(i, &hx, &hy);
    to_box(hx, hy, &x, &y);
    int l = (int)(x - (float)w * .5f + .5f), t = (int)(y - (float)h * .5f + .5f);
    if (rim) rect(c, l - rim, t - rim, w + 2 * rim, h + 2 * rim, edge);
    if (col != edge) rect(c, l, t, w, h, col);
}

static void draw_land(void)
{
    static uint32_t colour[4096];
    static const uint32_t water = 0x4C90CCu, ice = 0xC0D4E0u, rail = 0x54483Eu, road = 0xD8C8A4u, bahn = 0xF0EEE4u;
    Canvas c = { &s_land[0][0], BOX_W, ROWS, BOX_W };
    for (int y = 0; y < ROWS; y++) for (int x = 0; x < BOX_W; x++) {
        unsigned d = 7u + ((y & 31) < 16) + (hash2(x >> 2, y, 90) & 1u);       /* the panels' black */
        s_land[y][x] = 0xFF000000u | d << 16 | (d + (d >> 2)) << 8 | d;
    }
    if (!s_m.w) return;
    rect(&c, s_m.x - 4, s_m.y - 4, s_m.w + 8, s_m.h + 8, 0x0A0B08u);
    rect(&c, s_m.x - 3, s_m.y - 3, s_m.w + 6, s_m.h + 6, 0x8C8A5Cu);
    rect(&c, s_m.x - 1, s_m.y - 1, s_m.w + 2, s_m.h + 2, 0x0A0B08u);
    for (int i = 0; i < 4096; i++) colour[i] = s_land_of.terrain[i] & 0x80u ? 0x0A0B08u : shaded(hex_colour(ad_ground_look(i)), i);
    for (int j = 0; j < s_m.h; j++) for (int i = 0; i < s_m.w; i++) {
        uint32_t rb = 0, g = 0;
        for (int q = 0; q < 4; q++) {
            int h = s_hex[j][i][q];
            uint32_t p = h < 0 ? 0x0A0B08u : colour[h];
            rb += p & 0xFF00FFu; g += p & 0xFF00u;
        }
        s_land[s_m.y + j][s_m.x + i] = 0xFF000000u | (rb >> 2 & 0xFF00FFu) | (g >> 2 & 0xFF00u);
    }
    static const int what[4] = { AD_LINK_RIVER, AD_LINK_RAIL, AD_LINK_ROAD, AD_LINK_BAHN };
    float hex = 24 * s_m.scale;
    for (int k = 0; k < 4; k++) for (int i = 0; i < 4096; i++) {
        if (s_land_of.terrain[i] & 0x80u) continue;
        int m = ad_ground_links(i, what[k]);
        if (!m) continue;
        uint32_t col = k == 0 ? ad_ground_look(i).ice ? ice : water : k == 1 ? rail : k == 2 ? road : bahn;
        float hx, hy, x, y, r = hex * (k == 0 ? .11f : k == 1 ? .06f : .08f);
        if (r < .3f) r = .3f;
        ad_hex_centre(i, &hx, &hy);
        to_box(hx, hy, &x, &y);
        static const float dir[6][2] = { { 6, 8 }, { -6, 8 }, { -12, 0 }, { -6, -8 }, { 6, -8 }, { 12, 0 } };
        for (int d = 0; d < 6; d++) if (m >> d & 1)
            line(&c, x, y, x + dir[d][0] * s_m.scale, y + dir[d][1] * s_m.scale, r, shaded(col, i));
    }
    for (int i = 0; i < 4096; i++) {            /* whose town: a light square with the owner's colour inside */
        Ground g = ad_ground_look(i);
        if ((s_land_of.terrain[i] & 0x80u) || (g.kind != T_CITY && g.kind != T_CAPITAL && g.kind != T_AIRPORT && g.kind != T_PORT)) continue;
        uint32_t col = g.broken ? 0x4A4038u : g.army < 0 ? 0xA8A494u : light(s_colour[g.army >> 1], 214, 214, 214);
        mark(&c, i, .5f, 1, shaded(0xF2ECD6u, i), shaded(col, i));
    }
}

/* ==== units and view ==== */

static void read_top(Top *t, const AdMapView *view)
{
    memset(t, 0, sizeof *t);
    t->view[0] = view->x0; t->view[1] = view->y0; t->view[2] = view->w; t->view[3] = view->h;
    const uint8_t *me = &g_ram[RAM_ARMIES + (g_ram[RAM_ARMY] & 7u) * 32u];
    if (g_ram[RAM_FOG] && !g_ram[RAM_DEMO] && (me[9] != 1 || s_hold)) return;       /* the flags are the computer's */
    for (int n = 0; n < 256; n++) {
        const uint8_t *r = &g_ram[RAM_UNITS + (unsigned)n * 24u];
        int y = r[0], x = r[1] & 63, army = r[0x0F] & 7, ours = me[11] >> army & 1;
        if ((y & 0xC0) == 0x80) y &= 63;                                /* on its way */
        if (y > 63 || (r[4] & 0x10u) || (r[0x10] & 0x80u)) continue;
        if (!ours && !seen(y * 64 + x)) continue;
        t->unit[n][0] = (uint8_t)(x + 1); t->unit[n][1] = (uint8_t)y;
        t->unit[n][2] = (uint8_t)(army >> 1); t->unit[n][3] = (uint8_t)ours;
    }
}
static void draw_top(void)
{
    Canvas c = { &s_box[0][0], BOX_W, ROWS, BOX_W };
    memcpy(s_box, s_land, sizeof s_box);
    if (!s_m.w) return;
    for (int pass = 0; pass < 2; pass++)                                /* dark rims first: they never cover a neighbour */
        for (int n = 0; n < 256; n++) {
            const uint8_t *u = s_top_of.unit[n];
            if (!u[0]) continue;
            int i = u[1] * 64 + u[0] - 1;
            if (pass == 0) mark(&c, i, .72f, 1, 0x10120Cu, 0x10120Cu);
            else mark(&c, i, .72f, 0, 0, s_colour[u[2]]);
        }
    float x0, y0, x1, y1;
    to_box((float)s_top_of.view[0], (float)s_top_of.view[1], &x0, &y0);
    to_box((float)(s_top_of.view[0] + s_top_of.view[2]), (float)(s_top_of.view[1] + s_top_of.view[3]), &x1, &y1);
    int l = (int)(x0 + .5f), t = (int)(y0 + .5f), r = (int)(x1 + .5f), b = (int)(y1 + .5f), wide = 2;
    if (l < s_m.x) l = s_m.x;
    if (t < s_m.y) t = s_m.y;
    if (r > s_m.x + s_m.w) r = s_m.x + s_m.w;
    if (b > s_m.y + s_m.h) b = s_m.y + s_m.h;
    for (int k = -1; k <= wide; k++) {                                  /* dark, light, dark */
        uint32_t col = k < 0 || k == wide ? 0x14160Eu : 0xFFFFFFu;
        unsigned a = k < 0 || k == wide ? 150 : 256;
        for (int x = l + k; x < r - k; x++) { blend(&c, x, t + k, col, a); blend(&c, x, b - 1 - k, col, a); }
        for (int y = t + k + 1; y < b - k - 1; y++) { blend(&c, l + k, y, col, a); blend(&c, r - 1 - k, y, col, a); }
    }
}

/* ==== frame ==== */

/* First line of an HD frame, alone; view = NULL: the HD map is not up. */
void ad_minimap_frame(const GVDP *v, const AdMapView *view, int margin)
{
    static int army = -1;
    if (g_ram[RAM_ARMY] != army) { army = g_ram[RAM_ARMY]; s_hold = 2; } else if (s_hold) s_hold--;
    s_up = 0;
    if (!ad_minimap_on() || !view || margin * Z4 != 156) return;                 /* made for the 16:9 frame only */
    s_up = 1;
    s_bright = ad_fade_tables(v, s_fade);
    if (g_ram[0x0110] == 4 && s_land_of.made) return;                 /* a battle begins: RAM is a buffer, keep the picture */
    s_margin = margin * Z4;
    static Land now;
    memcpy(now.terrain, &g_ram[RAM_TERRAIN], sizeof now.terrain);
    now.fog = (uint8_t)fog_on();
    if (now.fog) memcpy(now.seen, &g_ram[RAM_SEEN], sizeof now.seen); else memset(now.seen, 0, sizeof now.seen);
    now.season = g_ram[RAM_SEASON];
    now.made = 1;
    int land = memcmp(&now, &s_land_of, sizeof now) != 0;
    if (land) {
        int x = s_m.px0, y = s_m.py0, w = s_m.w, h = s_m.h;
        s_land_of = now;
        fit();
        if (x != s_m.px0 || y != s_m.py0 || w != s_m.w || h != s_m.h) ad_parallel(s_m.h, hex_row, NULL);
        draw_land();
    }
    static Top top;
    read_top(&top, view);
    if (land || memcmp(&top, &s_top_of, sizeof top)) {
        s_top_of = top;
        draw_top();
    }
}

static uint32_t faded(uint32_t p)
{
    return s_bright == 2 ? p | 0xFF000000u :
           0xFF000000u | (uint32_t)s_fade[0][p >> 16 & 255u] << 16 | (uint32_t)s_fade[1][p >> 8 & 255u] << 8 | s_fade[2][p & 255u];
}
/* A finished HD row; sprite marks the picture's columns covered by a sprite (menus reaching below the map). */
void ad_minimap_row(int y, int width, int margin, const uint8_t *sprite, uint32_t *row)
{
    if (!s_up || !s_bright || y < TOP || y >= TOP + ROWS || width != PANEL + 2 * margin) return;
    y -= TOP;
    uint32_t old[PANEL], black = faded(0x080A08u), *box = row + width - BOX_W;
    memcpy(old, row + margin, sizeof old);
    for (int x = 0; x < width - BOX_W; x++) row[x] = black;
    for (int x = FROM; x < TO; x++) if (!sprite[x]) row[x - FROM + LEFT] = old[x];
    for (int x = 0; x < 20; x++) box[x - 20] = faded(x < 8 ? 0xFFFFCEu : x < 16 ? 0x777757u : 0);
    for (int x = 0; x < BOX_W; x++) box[x] = faded(s_box[y][x]);
    for (int x = 0; x < PANEL; x++) if (sprite[x]) row[margin + x] = old[x];
}

/* The status panel has moved, and with it the weapon menu: screen point -> the game's own place. */
void ad_minimap_mouse(int *gx, int gy)
{
    if (!s_up || gy < 168 || !ad_mapzoom_active()) return;
    int margin = s_margin / Z4, x = *gx + margin;                       /* from the frame's left edge */
    *gx = x >= (1592 - BOX_W - 20) / Z4 ? -1000 : *gx + SHIFT(s_margin) / Z4;
}

int ad_minimap_hex(float x, float y, int *hx, int *hy)
{
    if (!s_up || !s_m.w || !ad_mapzoom_active()) return 0;
    x -= (float)(PANEL + 2 * s_margin - BOX_W + s_m.x);
    y -= (float)(TOP + s_m.y);
    if (x < 0 || y < 0 || x >= (float)s_m.w || y >= (float)s_m.h) return 0;
    int i = ad_hex_at((float)s_m.px0 + x / s_m.scale, (float)s_m.py0 + y / s_m.scale);
    if (i < 0) return 0;
    *hx = i & 63; *hy = i >> 6;
    return 1;
}
