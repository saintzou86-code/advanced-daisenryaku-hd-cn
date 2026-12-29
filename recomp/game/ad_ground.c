/*
 * ad_ground.c - the hex map's ground in full colour (docs/notes/hd-art.md, "Terrain").
 *
 * Painted from the terrain codes at $FFA000 and the season/weather $FFCDAB in chunks of 64x64 map
 * pixels. Every one of the 69 codes has art. A code's summer name gives its kind, the name of the
 * current season says whether mud, snow or ice lies on it (table $02AB3A). Layers, bottom up: ground
 * with ragged borders, water and shores, rivers, roads and rails, bridges, objects, flags, grid.
 */
#include "ad_ground.h"
#include "ad_draw.h"

#include <SDL2/SDL.h>
#include <stdio.h>
#include <stdlib.h>

extern uint8_t g_rom[0x400000];
extern uint8_t g_ram[0x010000];

#define ROM_TERRAIN 0x02AB3Au                   /* 12 bytes per code: 6 seasons x (class, name) */
#define RAM_TERRAIN 0xA000u
#define RAM_SEASON  0xCDABu
#define RAM_GRID_OFF 0xCC25u
#define CODES       0x45u

/* ==== kinds ==== */

Ground ad_ground_name(unsigned n)
{
    Ground g = { T_NONE, 0, 0, W_DRY, -1 };
    if (n == 0x00) g.kind = T_NEUTRAL;
    else if (n <= 0x03) { g.kind = T_PLAIN; g.weather = (uint8_t)(n - 1); }
    else if (n <= 0x05) { g.kind = T_FOREST; g.weather = n == 0x05 ? W_SNOW : W_DRY; }
    else if (n == 0x06) g.kind = T_ROAD;
    else if (n <= 0x08) { g.kind = T_ROUGH; g.weather = n == 0x08 ? W_SNOW : W_DRY; }
    else if (n == 0x09) g.kind = T_DESERT;
    else if (n <= 0x0B) { g.kind = T_MOUNTAIN; g.weather = n == 0x0B ? W_SNOW : W_DRY; }
    else if (n <= 0x0D) { g.kind = T_RIVER; g.ice = n == 0x0D; }
    else if (n <= 0x16) { g.kind = T_CITY; g.army = (int8_t)((int)n - 0x0F); }
    else if (n <= 0x1F) { g.kind = T_AIRPORT; g.army = (int8_t)((int)n - 0x18); }
    else if (n <= 0x27) { g.kind = T_CAPITAL; g.army = (int8_t)(n - 0x20); }
    else if (n <= 0x29) { g.kind = T_SEA; g.ice = n & 1; }
    else if (n <= 0x3B) { g.kind = T_PORT; g.ice = n & 1; g.army = (int8_t)(((int)n - 0x2C) >> 1); }
    else if (n <= 0x3D) { g.kind = T_BRIDGE; g.ice = n & 1; }
    else if (n <= 0x3F) { g.kind = T_SEABRIDGE; g.ice = n & 1; }
    else if (n <= 0x41) { g.kind = T_FORT; g.weather = n == 0x41 ? W_SNOW : W_DRY; }
    else if (n <= 0x43) { g.kind = T_SWAMP; g.weather = n == 0x43 ? W_SNOW : W_DRY; }
    else if (n == 0x44) { g.kind = T_ROAD; g.broken = 1; }
    else if (n <= 0x46) { g.kind = T_BRIDGE; g.broken = 1; g.ice = n == 0x46; }
    else if (n <= 0x48) { g.kind = T_SEABRIDGE; g.broken = 1; g.ice = n == 0x48; }
    else if (n == 0x49) { g.kind = T_CITY; g.broken = 1; }
    else if (n == 0x4A) { g.kind = T_AIRPORT; g.broken = 1; }
    else if (n <= 0x4C) { g.kind = T_PORT; g.broken = 1; g.ice = n == 0x4C; }
    else if (n <= 0x4E) g.kind = T_RAIL;
    else if (n == 0x4F) { g.kind = T_RAIL; g.broken = 1; }
    else if (n <= 0x5B) {
        unsigned k = n - 0x50;
        g.kind = (k & 2) ? T_SEARAILBRIDGE : T_RAILBRIDGE;
        g.ice = k & 1; g.broken = k >= 8;
    } else if (n == 0x5C) g.kind = T_SINK;
    else if (n <= 0x5E) { g.kind = T_BOCAGE; g.weather = n == 0x5E ? W_SNOW : W_DRY; }
    else if (n <= 0x60) { g.kind = T_SHALLOWS; g.ice = n == 0x60; }
    else if (n <= 0x62) { g.kind = T_AUTOBAHN; g.broken = n == 0x62; }
    if (g.army > 7) g.army = -1;
    return g;
}

static uint8_t s_terrain[4096];                 /* as painted */
static int s_season, s_no_grid;
static Ground s_look[4096];

static Ground look_of(unsigned code)
{
    if ((code & 0x80u) || code >= CODES) return (Ground){ T_NONE, 0, 0, 0, -1 };
    const uint8_t *t = &g_rom[ROM_TERRAIN + 12u * code];
    Ground g = ad_ground_name(t[1]), now = ad_ground_name(t[2 * s_season + 1]);
    g.ice = now.ice;
    g.weather = now.weather;
    /* Towns, rivers and the like keep one name all year: they lie in the season's ground. */
    if (g.weather == W_DRY && now.kind == g.kind && (s_season == 1 || s_season == 2)) g.weather = W_MUD;
    else if (g.weather == W_DRY && now.kind == g.kind && s_season > 2) g.weather = W_SNOW;
    return g;
}
static int kind_at(int idx) { return idx < 0 ? T_NONE : s_look[idx].kind; }
static int on_map(int idx) { return idx >= 0 && !(s_terrain[idx] & 0x80u); }

/* ==== hexes ==== */

void ad_hex_centre(int idx, float *x, float *y)
{
    *x = (float)(24 * (idx & 63) + 12 + ((idx & 64) ? 12 : 0));
    *y = (float)(16 * (idx >> 6) + 8);
}
#define ASPECT 1.299f                           /* the grid is a regular one pressed to 16 px rows */
int ad_hex_at(float x, float y)
{
    int row = (int)floorf(y / 16), best = -1;
    float bd = 1e9f;
    for (int r = row - 1; r <= row + 1; r++) {
        if (r < 0 || r > 63) continue;
        int c = (int)floorf((x - ((r & 1) ? 12 : 0)) / 24);
        if (c < 0 || c > 63) continue;
        float cx, cy;
        ad_hex_centre(r * 64 + c, &cx, &cy);
        float dx = x - cx, dy = (y - cy) * ASPECT, d = dx * dx + dy * dy;
        if (d < bd) { bd = d; best = r * 64 + c; }
    }
    return best;
}
/* The six directions in the order of the ROM's tables: lower right, lower left, left, upper left,
 * upper right, right. Opposite: k + 3 for 0-2 ... (0-3, 1-4, 2-5). */
static const float s_dir[6][2] = { { 12, 16 }, { -12, 16 }, { -24, 0 }, { -12, -16 }, { 12, -16 }, { 24, 0 } };
static int neighbour(int idx, int k)
{
    int x = idx & 63, y = idx >> 6, odd = y & 1;
    y += s_dir[k][1] > 0 ? 1 : s_dir[k][1] < 0 ? -1 : 0;
    x += s_dir[k][1] == 0 ? (s_dir[k][0] > 0 ? 1 : -1) : s_dir[k][0] > 0 ? odd : odd - 1;
    return x < 0 || y < 0 || x > 63 || y > 63 ? -1 : y * 64 + x;
}
/* Distance from a point of hex idx to its nearest edge towards a hex for which `is` holds. */
static float edge_distance(int idx, float x, float y, int (*is)(int nb))
{
    float cx, cy, best = 99;
    ad_hex_centre(idx, &cx, &cy);
    float dx = (x - cx) / 24, dy = (y - cy) * ASPECT / 24;
    for (int k = 0; k < 6; k++) {
        int nb = neighbour(idx, k);
        if (!is(nb)) continue;
        float d = 12 - (dx * s_dir[k][0] + dy * s_dir[k][1] * ASPECT);
        if (d < best) best = d;
    }
    return best;
}

static int is_water_kind(int k) { return k == T_SEA || k == T_PORT || k == T_SEABRIDGE || k == T_SEARAILBRIDGE || k == T_SHALLOWS; }
static int is_water(int idx) { return is_water_kind(kind_at(idx)); }
static int is_land(int idx) { return on_map(idx) && !is_water(idx); }
static int is_no_sink(int idx) { return on_map(idx) && kind_at(idx) != T_SINK; }
static int is_no_neutral(int idx) { return kind_at(idx) != T_NEUTRAL; }

/* ==== lines: roads, rails, rivers ==== */

static uint32_t class_bits(int idx)             /* as the ROM keeps them, $0130FC */
{
    unsigned a = 0x0130FCu + 4u * (s_terrain[idx] & 0x7Fu);
    return (uint32_t)g_rom[a] << 24 | (uint32_t)g_rom[a + 1] << 16 | (uint32_t)g_rom[a + 2] << 8 | g_rom[a + 3];
}
static int is_rail_bridge(int k) { return k == T_RAILBRIDGE || k == T_SEARAILBRIDGE; }
/* A bridge runs towards the first of the three lower directions with a road (rails) in it, else to
 * the left ($012EDA, step 5). Returns that direction, 0-2. */
static int bridge_axis(int idx)
{
    uint32_t m = is_rail_bridge(kind_at(idx)) ? 0x60300u : 0x80002u;
    for (int k = 0; k < 3; k++) {
        int nb = neighbour(idx, k);
        if (!on_map(nb)) continue;
        uint32_t c = class_bits(nb);
        c = (c & 0xFF00FFFFu) | (c >> 24) << 16;
        if (c & m) return k;
    }
    return 2;
}
static int is_place(int k) { return k == T_CITY || k == T_CAPITAL || k == T_AIRPORT || k == T_PORT; }

enum { L_ROAD, L_RAIL, L_RIVER, L_BAHN };
static int linked(int what, int a, int k, int b)
{
    int ka = kind_at(a), kb = kind_at(b);
    if (ka == T_NONE || kb == T_NONE) return 0;
    switch (what) {
    case L_ROAD:
        if (kb == T_BRIDGE || kb == T_SEABRIDGE) return ka == T_ROAD && bridge_axis(b) % 3 == k % 3;
        return (ka == T_ROAD && (kb == T_ROAD || is_place(kb) || kb == T_AUTOBAHN)) || (is_place(ka) && kb == T_ROAD);
    case L_BAHN:
        if (kb == T_BRIDGE || kb == T_SEABRIDGE) return ka == T_AUTOBAHN && bridge_axis(b) % 3 == k % 3;
        return ka == T_AUTOBAHN ? kb == T_AUTOBAHN || kb == T_ROAD || is_place(kb) : is_place(ka) && kb == T_AUTOBAHN;
    case L_RAIL:
        if (is_rail_bridge(kb)) return ka == T_RAIL && bridge_axis(b) % 3 == k % 3;
        if (ka != T_RAIL && kb != T_RAIL) return 0;
        return ((ka == T_RAIL || is_place(ka)) && (kb == T_RAIL || is_place(kb))) && (class_bits(a) & class_bits(b) & 0x60300u) != 0;
    default:
        return (ka == T_RIVER || ka == T_BRIDGE || ka == T_RAILBRIDGE) && (kb == T_RIVER || kb == T_BRIDGE || kb == T_RAILBRIDGE || is_water_kind(kb));
    }
}
/* Distance to the lines of a hex, each from its centre to the middle of an edge; *along = way from
 * the centre. A lone piece of road is a spot. */
static float line_distance(int what, int idx, float x, float y, float *along)
{
    float cx, cy, best = 1e9f;
    int links = 0;
    ad_hex_centre(idx, &cx, &cy);
    x -= cx; y -= cy;
    for (int k = 0; k < 6; k++) {
        if (!linked(what, idx, k, neighbour(idx, k))) continue;
        float nx = s_dir[k][0] * .52f, ny = s_dir[k][1] * .52f, len = nx * nx + ny * ny;
        float t = (x * nx + y * ny) / len;
        t = t < 0 ? 0 : t > 1 ? 1 : t;
        float dx = x - nx * t, dy = y - ny * t, d = sqrtf(dx * dx + dy * dy);
        if (d < best) { best = d; if (along) *along = t * sqrtf(len); }
        links++;
    }
    if (!links) {
        int k = kind_at(idx);
        if ((what == L_ROAD && k == T_ROAD) || (what == L_RIVER && k == T_RIVER)) best = sqrtf(x * x + y * y);
        else if ((what == L_RAIL && k == T_RAIL) || (what == L_BAHN && k == T_AUTOBAHN)) {
            float ax = fabsf(x) - 7;
            best = ax > 0 ? sqrtf(ax * ax + y * y) : fabsf(y);
            if (along) *along = fabsf(x);
        }
    }
    return best;
}

Ground ad_ground_look(int idx) { return s_look[idx]; }
int ad_ground_links(int idx, int what)
{
    int m = 0, k = kind_at(idx);
    if (is_deck(k) && what == (is_rail_bridge(k) ? L_RAIL : L_ROAD)) return 9 << bridge_axis(idx);     /* the way over the bridge */
    for (int d = 0; d < 6; d++) m |= linked(what, idx, d, neighbour(idx, d)) << d;
    return m;
}

const char *ad_port_setting(const char *key);           /* ad_lang.c */
void ad_port_store(const char *key, const char *value);

/* ==== art ==== */

enum { SNOWY = 2 };                             /* [0] plain, [1] under snow */
static const Image *s_tex[14], *s_tree[8][SNOWY], *s_peak[4][SNOWY], *s_stone[4][SNOWY], *s_crater[3];
static const Image *s_town[SNOWY], *s_capital[SNOWY], *s_ruin[SNOWY], *s_hangar[SNOWY], *s_hangar_ruin[SNOWY];
static const Image *s_port[SNOWY], *s_port_ruin[SNOWY], *s_fort[SNOWY], *s_bush[4][SNOWY], *s_reed[2];
enum { X_GRASS, X_ROCK, X_ROUGH, X_ROAD, X_SOIL, X_MUD, X_SNOW, X_SAND, X_WATER, X_ICE, X_STONE, X_COUNT };
static int s_ready;

/* Every picture of the ground in two versions: as painted, and calmer, worked out here: textures without their fine grain, less contrast
 * and colour in all, hardly any less in towns. Players found the painted map tiring after an hour, and blue units hard to see on it. */
enum { PICTURES = 72 };
static Image s_own[PICTURES];                   /* what the pointers above lead to; px is one of the two below */
static const uint32_t *s_full[PICTURES];
static uint32_t *s_calm[PICTURES];
static int s_pictures, s_low = -1, s_redo;
#define LUMA(r, g, b) ((r) * .30f + (g) * .59f + (b) * .11f)
static uint32_t *calm(const Image *im)
{
    int tex_ = !strncmp(im->name, "tex_", 4), snow = !strcmp(im->name, "tex_snow"), w = im->w, h = im->h, n = w * h;
    int built = !strncmp(im->name, "town", 4) || !strncmp(im->name, "capital", 7) || !strncmp(im->name, "ruin", 4) || !strncmp(im->name, "port", 4) ||
                !strncmp(im->name, "hangar", 6) || !strncmp(im->name, "fort", 4);
    float *a = malloc((size_t)n * 3 * sizeof *a), *b = malloc((size_t)n * 3 * sizeof *b), k[13], sum = 0, mean[3] = { 0, 0, 0 }, all = 0;
    uint32_t *out = malloc((size_t)n * sizeof *out);
    if (!a || !b || !out) { free(a); free(b); free(out); return NULL; }
    for (int i = 0; i < n; i++) for (int c = 0; c < 3; c++) a[i * 3 + c] = (float)(im->px[i] >> (16 - 8 * c) & 255u);
    if (tex_) {                                 /* they repeat: the blur goes round the edges */
        for (int i = 0; i < 13; i++) sum += k[i] = expf(-(float)((i - 6) * (i - 6)) / (2 * 1.92f * 1.92f));
        for (int pass = 0; pass < 2; pass++) {
            const float *s = pass ? b : a;
            float *d = pass ? a : b;
            for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) for (int c = 0; c < 3; c++) {
                float v = 0;
                for (int i = 0; i < 13; i++) v += k[i] * s[(pass ? ((y + i - 6 + h) % h) * w + x : y * w + (x + i - 6 + w) % w) * 3 + c];
                d[(y * w + x) * 3 + c] = v / sum;
            }
        }
    }
    for (int i = 0; i < n; i++) { float t = tex_ ? 1 : (float)(im->px[i] >> 24); all += t; for (int c = 0; c < 3; c++) mean[c] += a[i * 3 + c] * t; }
    float contrast = tex_ ? .70f : built ? .93f : .76f, colour = built ? .93f : .80f, light_ = snow ? .964f : tex_ ? .982f : 1;
    for (int i = 0; i < n; i++) {
        float v[3];
        for (int c = 0; c < 3; c++) { float m = all > 0 ? mean[c] / all : 0; v[c] = m + (a[i * 3 + c] - m) * contrast; }
        float g = LUMA(v[0], v[1], v[2]);
        uint32_t q = im->px[i] & 0xFF000000u;
        for (int c = 0; c < 3; c++) { float t = (g + (v[c] - g) * colour) * light_; q |= (uint32_t)(t < 0 ? 0 : t > 255 ? 255 : t + .5f) << (16 - 8 * c); }
        out[i] = im->px[i] >> 24 ? q : 0;
    }
    free(a); free(b);
    return out;
}
static void calm_job(void *ctx, int i) { (void)ctx; Image im = s_own[i]; im.px = s_full[i]; s_calm[i] = calm(&im); }
static void detail_set(void)
{
    if (s_low > 0 && s_pictures && !s_calm[0]) ad_parallel(s_pictures, calm_job, NULL);
    for (int i = 0; i < s_pictures; i++) s_own[i].px = s_low > 0 && s_calm[i] ? s_calm[i] : s_full[i];
}
int ad_ground_low(void)
{
    if (s_low < 0) { const char *v = ad_port_setting("map_detail"); s_low = !(v && !strcmp(v, "high")); }
    return s_low;
}

static const Image *need(const char *name, int n, int snow)
{
    char b[24];
    if (n < 0) snprintf(b, sizeof b, "%s%s", name, snow ? "_s" : "");
    else snprintf(b, sizeof b, "%s%d%s", name, n, snow ? "_s" : "");
    const Image *im = ad_image(b);
    if (!im || s_pictures == PICTURES) { fprintf(stderr, "[ADS] HD map: no picture %s in the art file\n", b); s_ready = 0; return im; }
    s_own[s_pictures] = *im;
    s_full[s_pictures] = im->px;
    return &s_own[s_pictures++];
}
void ad_ground_init(void)
{
    static const char *const tex[X_COUNT] = { "tex_grass", "tex_rock", "tex_rough", "tex_road", "tex_soil", "tex_mud",
                                              "tex_snow", "tex_sand", "tex_water", "tex_ice", "tex_stone" };
    s_ready = 1;
    memset(s_terrain, 0x80, sizeof s_terrain);
    for (int i = 0; i < X_COUNT; i++) s_tex[i] = need(tex[i], -1, 0);
    for (int i = 0; i < 3; i++) s_crater[i] = need("crater", i, 0);
    for (int i = 0; i < 2; i++) s_reed[i] = need("reed", i, 0);
    for (int w = 0; w < 2; w++) {
        for (int i = 0; i < 8; i++) s_tree[i][w] = need("tree", i, w);
        for (int i = 0; i < 4; i++) { s_peak[i][w] = need("peak", i, w); s_stone[i][w] = need("stone", i, w); s_bush[i][w] = need("bush", i, w); }
        s_town[w] = need("town", -1, w); s_capital[w] = need("capital", -1, w); s_ruin[w] = need("ruin", -1, w);
        s_hangar[w] = need("hangar", -1, w); s_hangar_ruin[w] = need("hangar_ruin", -1, w);
        s_port[w] = need("port", -1, w); s_port_ruin[w] = need("port_ruin", -1, w); s_fort[w] = need("fort", -1, w);
    }
    ad_ground_low();
    detail_set();
}
int ad_ground_ready(void) { return s_ready; }

/* Terrain objects (stones, peaks, trees, towns) are part of the ground. A sprite can hold several
 * separate things, e.g. loose stones: every one throws its own shadow from its own foot, to the
 * right as in place() of ad_hd.c, and its lowest `bury` rows sink into the ground around it. */
static void settle(const Canvas *c, const Image *im, int left, int foot, int bury)
{
    enum { BW = 128, SW = 224 };                /* on the stack: chunks are painted on several threads */
    uint32_t ground[BW][BW];
    uint8_t mask[BW + 2][SW];
    int w = im->w, h = im->h, top = foot - h;
    if (w > BW || h > BW) { blit(c, im, left, top, 0, 256, NULL); return; }
    if (left >= c->w || top >= c->h || left + w + h < 0 || foot < 0) return;
#define SOLID(i, j) ((im->px[(j) * w + (i)] >> 24) > 140)
    memset(mask, 0, sizeof mask);
    for (int j = 0; j < h; j++) for (int i = 0; i < w; i++) {
        int X = left + i, Y = top + j;
        ground[j][i] = X >= 0 && Y >= 0 && X < c->w && Y < c->h ? c->px[Y * c->stride + X] : 0;
    }
    for (int i = 0; i < w; i++)
        for (int j = h - 1; j >= 0; j--) {
            if (!SOLID(i, j)) continue;
            int foot_row = j;
            while (j > 0 && SOLID(i, j - 1)) j--;
            for (int up = 0; up <= foot_row - j; up++) {
                int x = 1 + i + up * 11 / 20, y = 1 + foot_row - up / 5;
                if (x < SW - 1 && y > 0 && y <= BW) mask[y][x] = 1;
            }
        }
    for (int y = 1; y <= h; y++) for (int x = 1; x < SW - 1; x++) {
        unsigned n = mask[y][x] * 4u + (mask[y - 1][x] + mask[y + 1][x] + mask[y][x - 1] + mask[y][x + 1]) * 2u +
                     mask[y - 1][x - 1] + mask[y - 1][x + 1] + mask[y + 1][x - 1] + mask[y + 1][x + 1];
        if (n) blend(c, left + x - 1, top + y - 1, 0x140E06u, n * 10u);
    }
    blit(c, im, left, top, 0, 256, NULL);
    for (int i = 0; i < w && bury; i++)
        for (int j = h - 1; j >= 0; j--) {
            if (!SOLID(i, j)) continue;
            int foot_row = j;
            while (j > 0 && SOLID(i, j - 1)) j--;
            int tall = foot_row - j + 1, X = left + i;
            float deep = (float)bury * (.45f + noise((float)X * .22f, (float)foot * .1f, 83) * 1.1f);
            if (deep > (float)tall * .4f) deep = (float)tall * .4f;
            for (int k = 0; (float)k < deep + 1; k++) {
                float a = (deep + 1 - (float)k) / 2.2f;
                uint32_t g = foot_row - k >= 0 ? ground[foot_row - k][i] : 0;
                if (g) blend(c, X, top + foot_row - k, light(g, 206, 202, 194), (unsigned)(256 * (a > 1 ? 1 : a)));
            }
        }
#undef SOLID
}

/* ==== chunks ==== */

#define CHUNK 64                                /* map pixels */
#define CPX   (CHUNK * Z4)
#define CX_N  25
#define CY_N  17
typedef struct { uint32_t px[CPX * CPX], half[CPX * CPX / 4]; uint16_t hex[CPX * CPX]; } Chunk;

static uint32_t tex(int t, int x, int y) { const Image *i = s_tex[t]; return i->px[(y & (i->h - 1)) * i->w + (x & (i->w - 1))]; }
static unsigned part(float t) { return t <= 0 ? 0 : t >= 1 ? 256 : (unsigned)(t * 256); }      /* 0-1 -> 0-256 */

typedef struct { const Image *im; int x, y, bury; } Feature;    /* foot of the sprite, HD map pixels */
static int by_y(const void *a, const void *b) { return ((const Feature *)a)->y - ((const Feature *)b)->y; }

static int features_of(int idx, Feature *f)
{
    float cx, cy;
    Ground g = s_look[idx];
    int n = 0, k = g.kind, w = g.weather == W_SNOW;
    ad_hex_centre(idx, &cx, &cy);
#define ADD(image, X, Y, B) f[n++] = (Feature){ image, (int)((X) * Z4), (int)((Y) * Z4), B }
    if (k == T_FOREST) {
        for (int j = -2; j <= 2; j++)
            for (int i = -2; i <= 2; i++) {
                float x = ((float)i + ((j & 1) ? .5f : 0)) * 6.1f, y = (float)j * 3.9f;
                x += (rnd(idx * 8 + i, j, 1) - .5f) * 2.6f;
                y += (rnd(idx * 8 + i, j, 2) - .5f) * 2.0f;
                if (ad_hex_at(cx + x * .93f, cy + y * .9f) != idx) continue;
                ADD(s_tree[hash2(idx * 8 + i, j, 3) & 7u][w], cx + x, cy + y + 4.4f, 2);
            }
    } else if (k == T_MOUNTAIN) {
        for (int j = -1; j <= 1; j++)
            for (int i = -1; i <= 1; i++) {
                float x = ((float)i + ((j & 1) ? .5f : 0)) * 10.5f, y = (float)j * 5.6f;
                x += (rnd(idx * 8 + i, j, 4) - .5f) * 3;
                y += (rnd(idx * 8 + i, j, 5) - .5f) * 2;
                if (ad_hex_at(cx + x * .9f, cy + y * .9f) != idx) continue;
                ADD(s_peak[hash2(idx * 8 + i, j, 6) & 3u][w], cx + x, cy + y + 5, 9);
            }
    } else if (k == T_ROUGH || k == T_SHALLOWS || k == T_DESERT) {
        int count = k == T_ROUGH ? 6 : k == T_DESERT ? 1 : 3;
        for (int i = 0; i < count; i++) {
            float x = (rnd(idx, i, 7) - .5f) * 19, y = (rnd(idx, i, 8) - .5f) * 13;
            if (ad_hex_at(cx + x, cy + y) != idx) continue;
            ADD(s_stone[hash2(idx, i, 9) & 3u][w], cx + x, cy + y + 2.5f, 4);
        }
    } else if (k == T_BOCAGE) {
        /* small fields between hedges: two rows and one cross line, a little off in every hex */
        static const float hedge[3][4] = { { -10, -4.6f, 10, -5.2f }, { -11, 3.6f, 11, 2.6f }, { -2, -5, 1.5f, 8.5f } };
        for (int h = 0; h < 3; h++)
            for (int i = 0; i <= 8; i++) {
                float t = ((float)i + rnd(idx * 4 + h, i, 10) * .7f) / 8.4f;
                float x = hedge[h][0] + (hedge[h][2] - hedge[h][0]) * t, y = hedge[h][1] + (hedge[h][3] - hedge[h][1]) * t;
                x += (rnd(idx * 4 + h, 40, 11) - .5f) * 3; y += (rnd(idx * 4 + h, 41, 12) - .5f) * 2;
                if (rnd(idx * 4 + h, i, 13) > .9f || ad_hex_at(cx + x, cy + y) != idx) continue;
                ADD(s_bush[hash2(idx * 4 + h, i, 14) & 3u][w], cx + x, cy + y + 1.6f, 1);
            }
    } else if (k == T_SWAMP) {
        for (int i = 0; i < 9; i++) {
            float x = (rnd(idx, i, 15) - .5f) * 21, y = (rnd(idx, i, 16) - .5f) * 15;
            if (ad_hex_at(cx + x, cy + y) != idx) continue;
            ADD(s_reed[hash2(idx, i, 17) & 1u], cx + x, cy + y + 1.5f, 1);
        }
    } else if (k == T_CITY) ADD(g.broken ? s_ruin[w] : s_town[w], cx, cy + 8.5f, 2);
    else if (k == T_CAPITAL) ADD(s_capital[w], cx, cy + 9.5f, 2);
    else if (k == T_PORT) ADD(g.broken ? s_port_ruin[w] : s_port[w], cx, cy + 8.6f, 0);
    else if (k == T_FORT) ADD(s_fort[w], cx, cy + 8.6f, 2);
    else if (k == T_AIRPORT) ADD(g.broken ? s_hangar_ruin[w] : s_hangar[w], cx - 1.5f, cy - .6f, 1);
    if (g.broken && (k == T_ROAD || k == T_RAIL || k == T_AIRPORT || k == T_AUTOBAHN))
        for (int i = 0; i < 3; i++)
            ADD(s_crater[i], cx + ((float)i - 1) * 6 + (rnd(idx, i, 18) - .5f) * 3, cy + 2.5f + (rnd(idx, i, 19) - .5f) * 6 + (k == T_AIRPORT ? 2 : 0), 0);
#undef ADD
    return n;
}

static uint32_t snow_at(int X, int Y, float fx, float fy)
{
    float t = noise(fx * .05f, fy * .05f, 25) * 26 + 236;
    return light(tex(X_SNOW, X, Y), (unsigned)t, (unsigned)t, (unsigned)t + 3);
}
/* The ground of the season under everything that is no landscape of its own. */
static uint32_t open_ground(int weather, int X, int Y, float fx, float fy)
{
    if (weather == W_SNOW) return snow_at(X, Y, fx, fy);
    float tone = noise(fx * .045f, fy * .045f, 24) * 34 + 239;    /* broad patches of the meadow */
    if (weather == W_MUD) {
        uint32_t m = light(tex(X_MUD, X, Y), (unsigned)tone, (unsigned)tone, (unsigned)tone);
        float wet = noise(fx * .21f, fy * .33f, 26);             /* standing water */
        if (wet > .69f) m = mix(m, 0x5E6460u, part((wet - .69f) * 9) * 5 / 8);
        return m;
    }
    return light(tex(X_GRASS, X, Y), (unsigned)tone + 4, (unsigned)tone, (unsigned)tone);
}
static uint32_t water_at(int ice, float depth, int X, int Y, float fx, float fy)
{
    if (ice) {
        uint32_t c = tex(X_ICE, X, Y);
        float drift = noise(fx * .13f, fy * .2f, 27);
        return drift > .56f ? mix(c, snow_at(X, Y, fx, fy), part((drift - .56f) * 8)) : c;
    }
    uint32_t c = tex(X_WATER, X, Y), shoal = mix(c, 0x7DA69Cu, 130);
    float d = depth + (noise(fx * .2f, fy * .3f, 28) - .5f) * 3;
    c = mix(shoal, c, part(d / 7));
    return mix(c, 0x23496Eu, part((depth - 9) / 30) / 2);
}

static uint32_t ground_at(int h, int X, int Y, float fx, float fy, float qx, float qy)
{
    Ground g = s_look[h];
    int snow = g.weather == W_SNOW;
    uint32_t c;
    switch (g.kind) {
    case T_ROUGH:
        c = tex(X_ROUGH, X, Y);
        if (snow) c = light(c, 190, 204, 246);
        return snow ? mix(c, snow_at(X, Y, fx, fy), part(noise(fx * .5f, fy * .5f, 29) * 2.4f - .45f)) : c;
    case T_MOUNTAIN:
        c = light(tex(X_ROCK, X, Y), 214, 210, 200);
        return snow ? mix(c, snow_at(X, Y, fx, fy), part(noise(fx * .5f, fy * .5f, 29) * 2.2f - .3f)) : c;
    case T_FOREST:
        c = mix(tex(X_GRASS, X, Y), tex(X_SOIL, X, Y), 200);
        return snow ? mix(c, snow_at(X, Y, fx, fy), 170) : c;
    case T_DESERT: {
        float wave = sinf(fx * .62f + fy * 1.5f + noise(fx * .09f, fy * .09f, 30) * 9);
        unsigned l = (unsigned)(250 + wave * 11);
        return light(tex(X_SAND, X, Y), l, l, l);
    }
    case T_SWAMP: {
        c = snow ? snow_at(X, Y, fx, fy) : light(open_ground(g.weather, X, Y, fx, fy), 190, 206, 196);
        float pond = noise(fx * .27f, fy * .42f, 31) + (noise(fx * 1.1f, fy * 1.4f, 32) - .5f) * .16f;
        if (pond > .47f) c = mix(c, snow ? tex(X_ICE, X, Y) : mix(tex(X_WATER, X, Y), 0x2B4A3Cu, 120), part((pond - .47f) * 26));
        else if (pond > .42f) c = light(c, 176, 176, 166);
        return c;
    }
    case T_SINK: {                              /* below sea level: a brown floor inside a cliff */
        float d = edge_distance(h, qx, qy, is_no_sink) + (noise(fx * .8f, fy * .8f, 33) - .5f) * 1.6f;
        c = light(tex(X_ROUGH, X, Y), 176, 150, 128);
        if (d < 2.6f) c = light(c, 118, 112, 108);
        else if (d < 3.4f) c = light(c, 190, 184, 176);
        return c;
    }
    case T_SEA: case T_PORT: case T_SEABRIDGE: case T_SEARAILBRIDGE: case T_SHALLOWS: {
        float d = edge_distance(h, qx, qy, is_land);
        if (g.kind == T_SHALLOWS && !g.ice) {
            float bar = noise(fx * .3f, fy * .5f, 34);
            c = mix(water_at(0, 1, X, Y, fx, fy), tex(X_SAND, X, Y), part((bar - .5f) * 5) * 3 / 4);
        } else c = water_at(g.ice, d, X, Y, fx, fy);
        if (!g.ice) {                           /* surf */
            float s = d + (noise(fx * .9f, fy * .9f, 35) - .5f) * .9f;
            if (s < .55f) c = mix(c, 0xB9CDC2u, 150);
            else if (s > 1.5f && s < 1.9f) c = mix(c, 0x97B9BCu, 80);
        }
        return c;
    }
    default: {
        c = open_ground(g.weather, X, Y, fx, fy);
        float d = edge_distance(h, qx, qy, is_water) + (noise(fx * .5f, fy * .5f, 36) - .5f) * 1.2f;
        if (d < 1.7f) c = mix(snow ? light(tex(X_SAND, X, Y), 226, 230, 240) : light(tex(X_SAND, X, Y), 226, 218, 200), c, part((d - 1.0f) / .7f));
        return c;
    }
    }
}

/* Deck of a bridge along its axis. */
static uint32_t bridge_at(int idx, uint32_t c, int X, int Y, float fx, float fy)
{
    Ground g = s_look[idx];
    float cx, cy;
    int k = bridge_axis(idx), rail = is_rail_bridge(g.kind);
    ad_hex_centre(idx, &cx, &cy);
    float len = sqrtf(s_dir[k][0] * s_dir[k][0] + s_dir[k][1] * s_dir[k][1]), ux = -s_dir[k][0] / len, uy = -s_dir[k][1] / len;
    if (ux < 0) { ux = -ux; uy = -uy; }
    float a = (fx - cx) * ux + (fy - cy) * uy, b = -(fx - cx) * uy + (fy - cy) * ux;
    float half = len / 2 + .6f, wide = rail ? 2.7f : 3.3f;
    if (fabsf(a) > half) return c;
    if (g.broken) {
        float gap = fabsf(a + 1) + (noise(fx * 1.1f, fy * 1.1f, 37) - .5f) * 3.4f;
        if (gap < 3.2f) {
            float r = noise(fx * 1.6f, fy * 1.6f, 38);           /* pieces in the water */
            return fabsf(b) < wide && r > .6f ? light(tex(X_STONE, X, Y), 150, 146, 140) : c;
        }
    }
    if (b > wide && b < wide + 1.5f) return light(c, 120, 124, 130);     /* shadow below */
    if (fabsf(b) > wide) return c;
    if (rail) {
        c = light(tex(X_STONE, X, Y), 116, 116, 122);
        float t = fmodf(a + 48, 2.0f);
        if (fabsf(b) < 1.8f) c = t < .8f ? 0xFF5A4836u : 0xFF26282Cu;
        if (fabsf(fabsf(b) - 1.0f) < .2f) c = 0xFFC4C8CCu;
        if (fabsf(b) > 2.2f) c = fmodf(a + 48, 3.0f) < .7f ? 0xFF8E969Eu : 0xFF4A5058u;          /* girders */
        return c;
    }
    c = light(tex(X_STONE, X, Y), 232, 226, 212);
    if (fabsf(b) > wide - .6f) c = b < 0 ? 0xFFBFB79Fu : 0xFF8C8472u;    /* parapets */
    else if (fabsf(b) > wide - .95f) c = light(c, 160, 156, 150);
    if (fmodf(a + 48, 4.0f) < .22f) c = light(c, 196, 194, 188);
    return c;
}

static uint32_t rail_at(uint32_t c, float d, float along, int X, int Y, int snow)
{
    if (d > 3.0f) return c;
    uint32_t bed = light(tex(X_STONE, X, Y), 190, 172, 150);
    if (snow) bed = mix(bed, 0xC4C7CAu, 130);
    c = d < 2.3f ? bed : mix(bed, c, part((d - 2.3f) / .7f));
    if (d < 1.9f && fmodf(along, 1.9f) < .75f) c = 0xFF4E3A28u;
    if (fabsf(d - 1.0f) < .21f) c = 0xFFB8BCC0u;
    else if (d > 1.2f && d < 1.45f) c = light(c, 170, 166, 160);
    return c;
}
static uint32_t road_at(uint32_t c, float d, int X, int Y, int weather)
{
    if (d >= 3.9f) return c;
    uint32_t r = tex(X_ROAD, X, Y);
    unsigned a = 256;
    if (weather == W_MUD) { r = light(tex(X_MUD, X, Y), 200, 196, 190); a = 200; }   /* churned up */
    if (weather == W_SNOW) { r = mix(r, 0xA8A294u, 160); a = 170; }                    /* only just to be seen */
    if (d >= 2.7f) r = mix(r, light(c, 200, 200, 190), part((d - 2.7f) / 1.2f));
    else if (d < 2.3f && d > 1.1f) r = light(r, 236, 234, 228);                         /* wheel ruts */
    return mix(c, r, a);
}
static uint32_t bahn_at(uint32_t c, float d, float along, int X, int Y, int snow)
{
    if (d > 3.8f) return c;
    if (d > 3.3f) return light(c, 190, 188, 180);
    uint32_t r = light(tex(X_STONE, X, Y), 250, 248, 240);
    if (snow) r = mix(r, 0xC4C7CAu, 90);
    if (d < .55f) r = mix(c, 0x5F7A2Cu, snow ? 60 : 130);       /* green strip between the lanes */
    else if (d < .8f || d > 3.0f) r = 0xFFC6BFAAu;
    else if (fmodf(along, 3.0f) < .2f) r = light(r, 206, 204, 200);
    return r;
}
static uint32_t airfield_at(uint32_t c, int idx, float fx, float fy, int X, int Y, int snow)
{
    float cx, cy;
    ad_hex_centre(idx, &cx, &cy);
    float x = fx - cx, y = fy - cy, best = 99, along = 0;
    static const float strip[3][4] = { { -10, 3.8f, 10, 3.8f }, { -5, 3.8f, 8.2f, -5.6f }, { -9.5f, .4f, 1, .4f } };
    for (int i = 0; i < 3; i++) {
        float ax = strip[i][2] - strip[i][0], ay = strip[i][3] - strip[i][1], len = ax * ax + ay * ay;
        float t = ((x - strip[i][0]) * ax + (y - strip[i][1]) * ay) / len;
        t = t < 0 ? 0 : t > 1 ? 1 : t;
        float dx = x - strip[i][0] - ax * t, dy = y - strip[i][1] - ay * t, d = sqrtf(dx * dx + dy * dy);
        if (i == 2) d += .6f;
        if (d < best) { best = d; along = t * sqrtf(len); }
    }
    if (best > 2.0f) return c;
    if (best > 1.7f) return light(c, 196, 194, 186);
    uint32_t r = light(tex(X_STONE, X, Y), 246, 244, 238);
    if (snow) r = mix(r, 0xC4C7CAu, 70);
    if (best < .2f && fmodf(along, 2.6f) < 1.4f) r = 0xFFD2CCB6u;
    else if (fmodf(along, 3.3f) < .2f) r = light(r, 214, 212, 206);
    return r;
}

static const uint32_t s_army_flag[4] = { 0x4886E6u, 0xE04634u, 0x58D676u, 0xFCD242u };   /* B R G Y */

static void paint_chunk(Chunk *c, int cx0, int cy0)
{
    typedef struct { Feature f[4096]; int16_t id[(CPX + 2) * (CPX + 2)]; } Work;
    Work *work = malloc(sizeof *work);
    if (!work) { memset(c, 0, sizeof *c); return; }
    Feature *f = work->f;
    int16_t *id = work->id;
    int X0 = cx0 * CPX, Y0 = cy0 * CPX;
    for (int y = 0; y < CPX + 2; y++)
        for (int x = 0; x < CPX + 2; x++) {
            int h = ad_hex_at(((float)(X0 + x) + .5f) / Z4, ((float)(Y0 + y) + .5f) / Z4);
            id[y * (CPX + 2) + x] = (int16_t)(on_map(h) ? h : -1);
        }
    for (int y = 0; y < CPX; y++)
        for (int x = 0; x < CPX; x++) {
            int own = id[y * (CPX + 2) + x], X = X0 + x, Y = Y0 + y;
            c->hex[y * CPX + x] = (uint16_t)(own + 1);
            uint32_t *d = &c->px[y * CPX + x];
            *d = own < 0 ? 0xFF000000u : 0;             /* 0 = no art for this terrain */
            if (own < 0 || kind_at(own) == T_NONE) continue;
            float fx = ((float)X + .5f) / Z4, fy = ((float)Y + .5f) / Z4;
            float n1 = noise(fx * .34f, fy * .34f, 20) - .5f, n2 = noise(fx * .34f, fy * .34f, 21) - .5f;
            n1 += (noise(fx * 1.3f, fy * 1.3f, 22) - .5f) * .5f;
            n2 += (noise(fx * 1.3f, fy * 1.3f, 23) - .5f) * .5f;
            float qx = fx + n1 * 5.5f, qy = fy + n2 * 4.5f;     /* ragged borders between grounds */
            int h = ad_hex_at(qx, qy);
            if (!on_map(h) || kind_at(h) == T_NONE) { h = own; qx = fx; qy = fy; }
            Ground g = s_look[own];
            int snow = g.weather == W_SNOW;
            uint32_t p = ground_at(h, X, Y, fx, fy, qx, qy);
            float along = 0, r;
            if (g.kind == T_RIVER || g.kind == T_BRIDGE || g.kind == T_RAILBRIDGE) {
                float bend = (noise(fx * .19f, fy * .19f, 39) - .5f) * 5 + n1 * 1.2f;
                r = line_distance(L_RIVER, own, fx + bend, fy + (noise(fx * .19f, fy * .19f, 40) - .5f) * 4, NULL);
                if (r < 2.1f) p = water_at(g.ice, 2.1f - r + 1.5f, X, Y, fx, fy);
                else if (r < 2.5f) p = mix(p, g.ice ? 0xC8D4DCu : 0x2C4420u, 170);
                else if (r < 3.8f) p = mix(light(p, 196, 204, 190), p, part((r - 2.5f) / 1.3f));
            }
            if (g.kind == T_ROAD || is_place(g.kind)) p = road_at(p, line_distance(L_ROAD, own, fx, fy, NULL) + n1 * 1.1f, X, Y, g.weather);
            if (g.kind == T_AUTOBAHN || is_place(g.kind)) { r = line_distance(L_BAHN, own, fx, fy, &along); p = bahn_at(p, r, along, X, Y, snow); }
            if (g.kind == T_RAIL || is_place(g.kind)) { r = line_distance(L_RAIL, own, fx, fy, &along); p = rail_at(p, r, along, X, Y, snow); }
            if (g.kind == T_AIRPORT) p = airfield_at(p, own, fx, fy, X, Y, snow);
            if (is_deck(g.kind)) p = bridge_at(own, p, X, Y, fx, fy);
            if (g.kind == T_NEUTRAL) {                  /* no man's land: a red broken line around it */
                r = edge_distance(own, fx, fy, is_no_neutral);
                if (r < 1.5f && r > .7f && ((X + Y) / 9 & 1)) p = 0xFFC23A2Au;
            }
            *d = p | 0xFF000000u;
        }
    int n = 0;
    for (int i = 0; i < 4096; i++) {
        if (!on_map(i)) continue;
        float x, y;
        ad_hex_centre(i, &x, &y);
        if (x < (float)(cx0 * CHUNK) - 26 || x > (float)((cx0 + 1) * CHUNK) + 26 ||
            y < (float)(cy0 * CHUNK) - 14 || y > (float)((cy0 + 1) * CHUNK) + 26 || n > 4000) continue;
        n += features_of(i, f + n);
    }
    qsort(f, (size_t)n, sizeof *f, by_y);
    Canvas cv = { c->px, CPX, CPX, CPX };
    for (int i = 0; i < n; i++) {
        const Image *im = f[i].im;
        int crater = im == s_crater[0] || im == s_crater[1] || im == s_crater[2];
        if (crater) blit(&cv, im, f[i].x - X0 - im->w / 2, f[i].y - Y0 - im->h, 0, 256, NULL);
        else settle(&cv, im, f[i].x - X0 - im->w / 2, f[i].y - Y0, f[i].bury);
    }
    /* the owner's flag: the game colours the city itself */
    for (int i = 0; i < 4096; i++) {
        if (!is_place(kind_at(i)) || s_look[i].army < 0 || s_look[i].broken) continue;
        float x, y;
        ad_hex_centre(i, &x, &y);
        int fx = (int)((x + 6.6f) * Z4) - X0, fy = (int)((y - 7.6f) * Z4) - Y0;
        if (fx < -24 || fy < -30 || fx > CPX + 4 || fy > CPX + 4) continue;
        for (int j = -1; j < 27; j++) { blend(&cv, fx - 1, fy + j, 0x14100Cu, 256); blend(&cv, fx, fy + j, 0xE8DCC0u, 256); blend(&cv, fx + 1, fy + j, 0x14100Cu, 256); }
        for (int j = -1; j <= 11; j++) for (int m = 2; m <= 18; m++) {
            int wave = (m > 6 && m < 13) ? 1 : 0, edge = j == -1 || j == 11 || m == 18;
            unsigned l = j < 4 ? 280 : 226;
            blend(&cv, fx + m, fy + j + wave, edge ? 0x14100Cu : light(s_army_flag[s_look[i].army >> 1], l, l, l), 256);
        }
    }
    /* grid */
    for (int y = 0; y < CPX; y++)
        for (int x = 0; x < CPX; x++) {
            int a = id[y * (CPX + 2) + x];
            uint32_t *d = &c->px[y * CPX + x];
            if (a < 0) { *d = 0xFF000000u; continue; }  /* trees do not grow over the map's edge */
            if (kind_at(a) == T_NONE) { *d = 0; continue; }
            int e = 0;
            for (int j = 0; j < 3; j++) for (int i = 0; i < 3; i++) e |= id[(y + j > CPX + 1 ? CPX + 1 : y + j) * (CPX + 2) + (x + i > CPX + 1 ? CPX + 1 : x + i)] != a;
            if (e && !s_no_grid) *d = mix(*d, 0x141C0Au, 118);
        }
#if AD_CALM_GROUND
    for (int i = 0; i < CPX * CPX; i++) {           /* the ground a little greyer (86 %) and darker (95 %) than the units on it */
        uint32_t p = c->px[i];
        if (!(p & 0xFFFFFFu)) continue;
        int r = (int)(p >> 16 & 255u), g = (int)(p >> 8 & 255u), b = (int)(p & 255u), y = (r * 77 + g * 150 + b * 29) >> 8;
        r = ((y * 36 + r * 220) >> 8) * 243 >> 8; g = ((y * 36 + g * 220) >> 8) * 243 >> 8; b = ((y * 36 + b * 220) >> 8) * 243 >> 8;
        c->px[i] = (p & 0xFF000000u) | (uint32_t)r << 16 | (uint32_t)g << 8 | (uint32_t)b;
    }
#endif
    for (int y = 0; y < CPX / 2; y++)
        for (int x = 0; x < CPX / 2; x++) {
            const uint32_t *p = &c->px[y * 2 * CPX + x * 2];
            uint32_t q[4] = { p[0], p[1], p[CPX], p[CPX + 1] }, o = 0;
            for (int s = 0; s < 32; s += 8) o |= (((q[0] >> s & 255u) + (q[1] >> s & 255u) + (q[2] >> s & 255u) + (q[3] >> s & 255u)) >> 2) << s;
            c->half[y * CPX / 2 + x] = (o >> 24) == 255 ? o : 0;
        }
    free(work);
}

/* ==== painters ==== */

/* A chunk takes ~10 ms to paint, too long for a frame: painters in the background make every chunk
 * of the map ahead of need. `want` counts the changes of its terrain, `have` is the state shown. */
typedef struct { Chunk *show; int used, want, have, ordered; } Slot;    /* used: some of it is on the map */
static Slot s_slot[CY_N][CX_N];
static int  s_map_no;                           /* a chunk begun for the map before is thrown away */


enum { PAINTERS = 3 };
static struct { SDL_atomic_t state; int cx, cy, want, map; Chunk *made; } s_job[PAINTERS];     /* state: 0 free, 1 ordered, 2 done */
static SDL_sem *s_job_sem[PAINTERS];

static int SDLCALL painter(void *user)
{
    int k = (int)(intptr_t)user;
    SDL_SetThreadPriority(SDL_THREAD_PRIORITY_LOW);
    for (;;) {
        SDL_SemWait(s_job_sem[k]);
        paint_chunk(s_job[k].made, s_job[k].cx, s_job[k].cy);
        SDL_AtomicSet(&s_job[k].state, 2);
    }
}
/* Takes finished chunks; 1 when one of the shown area came in. */
static int painters_collect(void)
{
    int fresh = 0;
    for (int k = 0; k < PAINTERS; k++) {
        if (SDL_AtomicGet(&s_job[k].state) != 2) continue;
        Slot *s = &s_slot[s_job[k].cy][s_job[k].cx];
        s->ordered = 0;
        if (s_job[k].map == s_map_no && (!s->show || s_job[k].want > s->have)) {
            free(s->show);
            s->show = s_job[k].made;
            s->have = s_job[k].want;
            fresh = 1;
        } else free(s_job[k].made);
        SDL_AtomicSet(&s_job[k].state, 0);
    }
    return fresh;
}
/* Orders the chunks that are missing or out of date, nearest to (px, py) first. */
static void painters_order(int px, int py)
{
    static int started;
    if (!started) {
        started = 1;
        for (int k = 0; k < PAINTERS; k++) {
            SDL_Thread *t = (s_job_sem[k] = SDL_CreateSemaphore(0)) ? SDL_CreateThread(painter, "ad_paint", (void *)(intptr_t)k) : NULL;
            if (t) SDL_DetachThread(t); else SDL_AtomicSet(&s_job[k].state, 3);
        }
    }
    for (int k = 0; k < PAINTERS; k++) {
        if (SDL_AtomicGet(&s_job[k].state) != 0) continue;
        int best = -1, bd = 1 << 30;
        for (int i = 0; i < CX_N * CY_N; i++) {
            const Slot *s = &s_slot[i / CX_N][i % CX_N];
            if (s->ordered || !s->used || (s->show && s->have == s->want)) continue;
            int d = abs((i % CX_N) * CHUNK + CHUNK / 2 - px) + abs((i / CX_N) * CHUNK + CHUNK / 2 - py);
            if (d < bd) { bd = d; best = i; }
        }
        if (best < 0) return;
        Slot *s = &s_slot[best / CX_N][best % CX_N];
        if (!(s_job[k].made = malloc(sizeof(Chunk)))) return;
        s->ordered = 1;
        s_job[k].cx = best % CX_N; s_job[k].cy = best / CX_N; s_job[k].want = s->want; s_job[k].map = s_map_no;
        SDL_AtomicSet(&s_job[k].state, 1);
        SDL_SemPost(s_job_sem[k]);
    }
}

static int terrain_changed(void)
{
    int changed = 0, season = g_ram[RAM_SEASON] < 6 ? g_ram[RAM_SEASON] : 0;
    for (int i = 0; i < 4096; i++) changed += g_ram[RAM_TERRAIN + (unsigned)i] != s_terrain[i];
    if (season != s_season) { s_season = season; changed = 4096; }
    int no_grid = g_ram[RAM_GRID_OFF] != 0;
    if (no_grid != s_no_grid) { s_no_grid = no_grid; changed = 4096; }
    if (!changed) return 0;
    for (int i = 0; i < 4096; i++) {
        uint8_t t = g_ram[RAM_TERRAIN + (unsigned)i];
        if (t == s_terrain[i]) continue;
        s_terrain[i] = t;
        float x, y;
        ad_hex_centre(i, &x, &y);
        for (int cy = (int)(y - 44) / CHUNK; cy <= (int)(y + 44) / CHUNK; cy++)
            for (int cx = (int)(x - 62) / CHUNK; cx <= (int)(x + 62) / CHUNK; cx++)
                if (cx >= 0 && cy >= 0 && cx < CX_N && cy < CY_N) s_slot[cy][cx].want++;
    }
    for (int i = 0; i < 4096; i++) s_look[i] = look_of(s_terrain[i]);
    if (changed > 60) {                         /* another map: nothing of the old one may show */
        s_map_no++;
        for (int i = 0; i < CX_N * CY_N; i++) {
            Slot *s = &s_slot[i / CX_N][i % CX_N];
            free(s->show);
            s->show = NULL;
            s->used = 0;
            float x0 = (float)(i % CX_N * CHUNK), y0 = (float)(i / CX_N * CHUNK);
            for (int y = -8; y <= CHUNK + 8 && !s->used; y += 8)
                for (int x = -8; x <= CHUNK + 8 && !s->used; x += 8) s->used = on_map(ad_hex_at(x0 + (float)x, y0 + (float)y));
        }
    }
    return changed;
}
void ad_ground_detail(int low)
{
    s_low = low != 0;
    ad_port_store("map_detail", low ? "low" : "high");
    detail_set();
    s_map_no++;                                 /* what is being painted is thrown away */
    for (int i = 0; i < CX_N * CY_N; i++) {
        Slot *s = &s_slot[i / CX_N][i % CX_N];
        free(s->show);
        s->show = NULL;
        s->want++;
    }
    s_redo = 1;
}
typedef struct { int cx, cy; } Place;
static void paint_place(void *ctx, int i)
{
    const Place *p = (const Place *)ctx + i;
    paint_chunk(s_slot[p->cy][p->cx].show, p->cx, p->cy);
}
/* The view needs these chunks now: paint the ones that never were, all at once. */
static void chunks_for(int x0, int y0, int x1, int y1)
{
    Place p[CX_N * CY_N];
    int n = 0;
    for (int cy = y0 < 0 ? 0 : y0; cy <= y1 && cy < CY_N; cy++)
        for (int cx = x0 < 0 ? 0 : x0; cx <= x1 && cx < CX_N; cx++) {
            Slot *s = &s_slot[cy][cx];
            if (s->show || !s->used || !(s->show = malloc(sizeof(Chunk)))) continue;
            s->have = s->want;
            p[n++] = (Place){ cx, cy };
        }
    if (n) ad_parallel(n, paint_place, p);
}
static const Chunk *chunk_at(int cx, int cy)
{
    return cx < 0 || cy < 0 || cx >= CX_N || cy >= CY_N ? NULL : s_slot[cy][cx].show;
}

int ad_ground_update(const AdMapView *w)
{
    static int key[5];
    int now[5] = { w->x0, w->y0, w->zf, w->w, w->h };
    int redo = painters_collect() | (terrain_changed() != 0) | (memcmp(key, now, sizeof key) != 0) | s_redo;
    s_redo = 0;
    memcpy(key, now, sizeof key);
    if (redo) chunks_for((int)floorf((float)w->x0 / CHUNK), (int)floorf((float)w->y0 / CHUNK), (w->x0 + w->w) / CHUNK, (w->y0 + w->h) / CHUNK);
    painters_order(w->x0 + w->w / 2, w->y0 + w->h / 2);
    return redo;
}

typedef struct { const AdMapView *w; const uint8_t *flags; uint32_t *out; int stride; SDL_atomic_t holes; } View;
#define BAND 32                                 /* rows of one job */
static void draw_band(void *ctx, int band)
{
    View *v = ctx;
    const AdMapView *w = v->w;
    const uint8_t *flags = v->flags;
    int stride = v->stride, Z = Z4 / w->zf, W = w->w * Z, H = w->h * Z, span = CHUNK * Z, whole = 1;
    uint32_t *out = v->out;
    for (int y = band * BAND; y < H && y < (band + 1) * BAND; y++) {
        int gy = w->y0 * Z + y, cy = gy >= 0 ? gy / span : -1, oy = gy - cy * span;
        uint32_t *d = out + (size_t)y * (size_t)stride;
        for (int x = 0; x < W;) {
            int gx = w->x0 * Z + x, cx = gx >= 0 ? gx / span : -1, ox = cx < 0 ? 0 : gx - cx * span;
            int n = cx < 0 ? -gx : span - ox;
            if (n > W - x) n = W - x;
            const Chunk *c = chunk_at(cx, cy);
            if (!c) { for (int i = 0; i < n; i++) d[x + i] = 0xFF000000u; x += n; continue; }
            const uint32_t *s = Z == Z4 ? &c->px[oy * CPX + ox] : &c->half[oy * (CPX / 2) + ox];
            const uint16_t *h = &c->hex[oy * w->zf * CPX + ox * w->zf];
            for (int i = 0; i < n; i++) {
                uint32_t p = s[i];
                unsigned id = h[i * w->zf];
                if (p && id && !(flags[id - 1u] & 0x40u))       /* fog, or out of range */
                    p = 0xFF000000u | ((p >> 16 & 255u) * 116u >> 8) << 16 | ((p >> 8 & 255u) * 124u >> 8) << 8 | ((p & 255u) * 132u >> 8);
                if (!p) whole = 0;
                d[x + i] = p;
            }
            x += n;
        }
    }
    if (!whole) SDL_AtomicSet(&v->holes, 1);
}
int ad_ground_draw(const AdMapView *w, const uint8_t *flags, uint32_t *out, int stride)
{
    View v = { w, flags, out, stride, { 0 } };
    ad_parallel((w->h * (Z4 / w->zf) + BAND - 1) / BAND, draw_band, &v);
    return !SDL_AtomicGet(&v.holes);
}

/* ==== strategic map ==== */

static void overview_row(void *ctx, int y)
{
    uint32_t *d = (uint32_t *)ctx + (size_t)y * 1280;
    int y0 = (int)(((float)y * 4 / 3 - 128 / 3.f) * 2), y1 = (int)(((float)(y + 1) * 4 / 3 - 128 / 3.f) * 2);      /* half HD map pixels */
    int Y = (y - 32) / 12, height = y1 - y0;
    for (int x = 0; x < 1280; x++) {
        int x0 = 3 * x - 96, sum[3] = { 0, 0, 0 }, n = 0, X = x - 32 - (Y & 1) * 8, u = X & 15;
        d[x] = 0;
        if (y < 32 || Y > 63 || X < 0 || (X >>= 4) > 63 || !on_map(Y * 64 + X)) continue;
        /* the game's cells are oblongs: in the notches of the outermost hexes the pixel comes from further in */
        int rim = Y == 0 || !on_map((Y - 1) * 64 + X), low = Y == 63 || !on_map((Y + 1) * 64 + X), top = y0;
        if (rim && (y - 32) % 12 < 4) top += 11;
        if (low && (y - 32) % 12 > 7) top -= 11;
        if (u < 8 && (X == 0 || !on_map(Y * 64 + X - 1))) x0 += 3 * (8 - u) / 2;
        if (u > 7 && (X == 63 || !on_map(Y * 64 + X + 1))) x0 -= 3 * (u - 7) / 2;
        for (int j = top; j < top + height; j++) for (int i = x0; i < x0 + 3; i++) {
            const Chunk *q = chunk_at(i / (CPX / 2), j / (CPX / 2));
            uint32_t p = q ? q->half[j % (CPX / 2) * (CPX / 2) + i % (CPX / 2)] : 0;
            if (!p) continue;
            sum[0] += p >> 16 & 255; sum[1] += p >> 8 & 255; sum[2] += p & 255;
            n++;
        }
        if (n && kind_at(Y * 64 + X) == T_NEUTRAL) n = n * 5 / 2 + 1;       /* no entry: black in the game */
        if (n) d[x] = 0xFF000000u | (uint32_t)(sum[0] / n) << 16 | (uint32_t)(sum[1] / n) << 8 | (uint32_t)(sum[2] / n);
    }
}
int ad_ground_overview(uint32_t *out)
{
    static int map_no = -1;
    int fresh = painters_collect() | (terrain_changed() != 0);
    if (!fresh && map_no == s_map_no) return 0;
    map_no = s_map_no;
    chunks_for(0, 0, CX_N - 1, CY_N - 1);
    painters_order(768, 512);
    ad_parallel(OVERVIEW_H, overview_row, out);
    Canvas c = { out, 1280, OVERVIEW_H, 1280 };
    for (int i = 0; i < 4096; i++) {            /* whose town it is */
        if (!is_place(kind_at(i))) continue;
        int x = 32 + 16 * (i & 63) + ((i & 64) ? 8 : 0), y = 32 + 12 * (i >> 6), army = s_look[i].army;
        uint32_t col = s_look[i].broken ? 0x4A4038u : army < 0 ? 0xE8E4D4u : s_army_flag[army >> 1];
        int big = kind_at(i) == T_CAPITAL ? 1 : 0;
        for (int v = 1 - big; v < 11 + big; v++) for (int u = 2 - big; u < 14 + big; u++) {
            int rim = v < 3 - big || v > 8 + big || u < 4 - big || u > 11 + big;
            blend(&c, x + u, y + v, rim ? 0x14100Cu : v < 5 ? light(col, 286, 286, 286) & 0xFFFFFFu : col, 256);
        }
    }
    return 1;
}
