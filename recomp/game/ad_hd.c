/*
 * ad_hd.c – full-colour HD art of the map and the battles, and the Chinese names of the 8x8 font
 * (docs/notes/hd-art.md).
 *
 * Presentation only: everything is drawn from what the game keeps in RAM and VRAM, nothing the
 * game reads is changed. The art is laid over the finished HD rows (framework patch 0016); what
 * has no art (other units, terrain or seasons) stays the game's own picture, hex by hex and
 * battle side by battle side.
 *
 *   map     terrain painted in 256x256 chunks from $FFA000, units from $FFB000, fog and movement
 *           range from $FF7000, the area from ad_mapzoom.c
 *   battle  objects $FFD100 / $FFD380 for places, poses and losses; the sprite table says what is
 *           visible and where the shots are
 *   text    the 8x8 font has no Chinese: names (8 characters) and labels are read off the screen in
 *           English and drawn in Chinese; tables and glyphs are in the art file (tools/hd/hantext.py)
 *
 * Art file: build/hd/art.bin (tools/hd/build_art.py), AD_HD_ART=<file>, else art.bin next to the
 * HD pack. F10 switches the art; the choice is kept in ad-port.ini (hd_art = on|off).
 */
#include "ad_crew.h"
#include "ad_draw.h"
#include "ad_fx.h"
#include "ad_weapons.h"
#include "ad_extra.h"
#include "ad_ground.h"
#include "ad_minimap.h"
#include "ad_hd.h"
#include "ad_menu.h"
#include "ad_sea.h"
#include "genesis_machine.h"

#include <SDL2/SDL.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

extern uint8_t g_rom[0x400000];
extern uint8_t g_ram[0x010000];

const char *ad_port_setting(const char *key);           /* ad_lang.c */
void ad_port_store(const char *key, const char *value);
const char *ad_lang_code(void);

#define ROM_FONT8        0x03850Eu                      /* 169 glyphs of 8 bytes */
#define FONT8_GLYPHS     169
#define ROM_TERRAIN      0x02AB3Au
#define RAM_FLAGS        0x7000u
#define RAM_TERRAIN      0xA000u
#define RAM_UNITS        0xB000u
#define RAM_SEASON       0xCDABu
#define RAM_BATTLE_A     0xD060u
#define RAM_BATTLE_D     0xD080u

static unsigned r16(unsigned a) { return (unsigned)g_ram[a] << 8 | g_ram[a + 1]; }
static uint32_t r32(unsigned a) { return (uint32_t)r16(a) << 16 | r16(a + 2); }
static unsigned v16(const GVDP *v, unsigned a) { return (unsigned)v->vram[a & 0xFFFFu] << 8 | v->vram[(a + 1) & 0xFFFFu]; }

/* ---- art file ---- */
static Image *s_img;
static int    s_imgs;
static int    s_loaded, s_on = 1;

/* Packed pictures (tools/hd/pack.py): u32 base picture + 1 (0 = none), u32 words; then runs: u16 pixels as in the base picture (or
 * clear), u16 pixels that follow. The steps of a track differ from the first picture in little, and half of a picture is clear. */
static const uint32_t **s_pack;
static int unpack(int i)
{
    if (s_img[i].px) return 1;
    if (!s_pack || !s_pack[i]) return 0;
    const uint32_t *p = s_pack[i] + 2, *end = p + s_pack[i][1], *base = NULL;
    int b = (int)s_pack[i][0] - 1, total = s_img[i].w * s_img[i].h, at = 0;
    if (b >= 0) {
        if (b >= s_imgs || b == i || (s_pack[b] && s_pack[b][0]) || s_img[b].w != s_img[i].w || s_img[b].h != s_img[i].h || !unpack(b)) return 0;
        base = s_img[b].px;
    }
    uint32_t *px = calloc((size_t)total, 4);
    if (!px) return 0;
    while (p < end) {
        int same = (int)(*p & 0xFFFFu), own = (int)(*p >> 16);
        p++;
        if (at + same + own > total || own > end - p) break;
        if (base) memcpy(px + at, base + at, (size_t)same * 4);
        at += same;
        memcpy(px + at, p, (size_t)own * 4);
        at += own; p += own;
    }
    if (base) memcpy(px + at, base + at, (size_t)(total - at) * 4);     /* the rest is as in the base picture */
    s_img[i].px = px;
    return 1;
}

static int index_art(void);
static int load_art(const char *path)
{
    FILE *f = fopen(path, "rb");
    if (!f) return 0;
    fseek(f, 0, SEEK_END);
    long size = ftell(f);
    fseek(f, 0, SEEK_SET);
    uint8_t *b = size > 12 ? malloc((size_t)size) : NULL;
    int ok = b && fread(b, 1, (size_t)size, f) == (size_t)size && (!memcmp(b, "ADHDART1", 8) || !memcmp(b, "ADHDART2", 8));
    fclose(f);
    uint32_t n = 0;
    if (ok) memcpy(&n, b + 8, 4);
    if (!ok || n == 0 || 12 + (uint64_t)n * 36 > (uint64_t)size || !(s_img = calloc(n, sizeof *s_img))) { free(b); return 0; }
    for (uint32_t i = 0; i < n; i++) {
        uint32_t h[3];
        memcpy(s_img[i].name, b + 12 + i * 36, 23);
        memcpy(h, b + 12 + i * 36 + 24, 12);
        int packed = h[0] >> 31;                /* kept in few bytes until it is asked for (unpack) */
        h[0] &= 0x7FFFFFFFu;
        if (!h[0] || !h[1] || h[0] > 4096 || h[1] > 4096 || (h[2] & 3u) ||
            (uint64_t)h[2] + (packed ? 8 : (uint64_t)h[0] * h[1] * 4) > (uint64_t)size) { free(b); free(s_img); s_img = NULL; return 0; }
        if (packed) {
            if (!s_pack && !(s_pack = calloc(n, sizeof *s_pack))) { free(b); free(s_img); s_img = NULL; return 0; }
            uint32_t words;
            memcpy(&words, b + h[2] + 4, 4);
            if ((uint64_t)h[2] + 8 + (uint64_t)words * 4 > (uint64_t)size) { free(b); free(s_pack); free(s_img); s_pack = NULL; s_img = NULL; return 0; }
            s_pack[i] = (const uint32_t *)(const void *)(b + h[2]);
            s_img[i].w = (int)h[0]; s_img[i].h = (int)h[1];
            continue;
        }
        s_img[i].w = (int)h[0]; s_img[i].h = (int)h[1];
        s_img[i].px = (const uint32_t *)(const void *)(b + h[2]);
    }
    s_imgs = (int)n;
    return index_art();
}
static int *s_index;                            /* open addressing by name: image number + 1 */
static unsigned s_index_mask;
static unsigned name_hash(const char *n)
{
    unsigned h = 2166136261u;
    while (*n) h = (h ^ (uint8_t)*n++) * 16777619u;
    return h;
}
static int index_art(void)
{
    unsigned cap = 64;
    while (cap < (unsigned)s_imgs * 2u) cap *= 2;
    if (!(s_index = calloc(cap, sizeof *s_index))) return 0;
    s_index_mask = cap - 1;
    for (int i = 0; i < s_imgs; i++) {
        unsigned h = name_hash(s_img[i].name) & s_index_mask;
        while (s_index[h]) h = (h + 1) & s_index_mask;
        s_index[h] = i + 1;
    }
    return 1;
}
static const Image *find(const char *name)
{
    if (!s_index) return NULL;
    for (unsigned h = name_hash(name) & s_index_mask; s_index[h]; h = (h + 1) & s_index_mask)
        if (!strcmp(s_img[s_index[h] - 1].name, name)) return unpack(s_index[h] - 1) ? &s_img[s_index[h] - 1] : NULL;
    return NULL;
}
const Image *ad_image(const char *name) { return find(name); }
const uint32_t *ad_art(const char *name, int *w, int *h)
{
    const Image *im = find(name);
    if (!im) return NULL;
    *w = im->w; *h = im->h;
    return im->px;
}

/* A sprite standing on the ground at row `foot`. Light comes from the upper left, so the shadow is
 * the sprite's own outline laid down to the right and behind it: it starts at the contact line and
 * never shows below it (an ellipse under the sprite makes it hover). Below raised edges (track ends,
 * a gun's trail) only a low strip of ground is dark, the less the higher the edge: filling the whole
 * gap gave tanks square shadows. The ground's lowest blades cover the last rows.
 * vehicle: 0 for men, 1, or with a raised barrel the height of the resting picture. */
static void place(const Canvas *c, const Image *im, int left, int foot, int flip, unsigned alpha, const uint16_t *tint, int blades, int vehicle)
{
    enum { MW = 900, MH = 80, GW = 700, GH = 16 };    /* as wide as a train; what is wider gets no shadow */
    static uint8_t mask[MH][MW];
    static uint32_t ground[GH][GW];
    int low[GW], base = 0, w = im->w, h = im->h, body = vehicle > 1 ? vehicle : h;
    if (!vehicle) base = h - 1;                 /* the ground, also while no foot touches it */
    if (w > GW || w + body / 2 + 8 > MW || w + h / 2 + 8 > MW) { blit(c, im, left, foot - h, flip, alpha, tint); return; }
#define AT(i, j) (im->px[(j) * w + (flip ? w - 1 - (i) : (i))] >> 24)
    for (int i = 0; i < w; i++) {
        low[i] = -1;
        for (int j = h - 1; j >= 0 && low[i] < 0; j--) if (AT(i, j) > 140) low[i] = j;
        if (low[i] > base) base = low[i];
    }
    int top = foot - h, floor_y = top + base + 1;           /* first row below the contact line */
    for (int j = 0; j < GH; j++) for (int i = 0; i < w; i++) {
        int X = left + i, Y = floor_y - GH + 3 + j;
        ground[j][i] = X >= 0 && Y >= 0 && X < c->w && Y < c->h ? c->px[Y * c->stride + X] : 0;
    }
    memset(mask, 0, sizeof mask);
    for (int j = 0; j <= base; j++) {
        int up = base - j, y = MH - 3 - up * 3 / 10;
        if (y < 1) continue;
        for (int i = 0; i < w; i++) if (AT(i, j) > 140) mask[y][2 + i + up / 2] = 1;
    }
    for (int y = 1; y < MH - 1; y++) for (int x = 1; x < w + h / 2 + 4; x++) {
        unsigned n = mask[y][x] * 4u + (mask[y - 1][x] + mask[y + 1][x] + mask[y][x - 1] + mask[y][x + 1]) * 2u +
                     mask[y - 1][x - 1] + mask[y - 1][x + 1] + mask[y + 1][x - 1] + mask[y + 1][x + 1];
        if (n) blend(c, left + x - 2, floor_y - 1 + y - (MH - 3), 0x080C04u, (n * 12u * alpha) >> 8);
    }
    for (int i = 0; i < w; i++) {
        int gap = base - low[i];
        if (low[i] < 0 || gap > body * 2 / 5) continue;
        float open = 1 - (float)gap / (float)(body * 2 / 5 + 1);
        int strip = gap < 2 + body / 16 ? gap : 2 + body / 16;
        for (int k = 0; vehicle && k <= strip; k++)
            blend(c, left + i, floor_y - 1 - k, 0x060804u, (unsigned)(225 * open * open * (1 - (float)k / (float)(strip + 1))) * alpha >> 8);
        if (gap <= body / 12)                    /* soft, ragged edge where it presses on the ground */
            for (int k = 0; k < 3; k++) blend(c, left + i, floor_y + k, 0x0A0D06u, (unsigned)((float)(150 - 50 * k) * (.45f + .55f * rnd(left + i, k, 84))) * alpha >> 8);
    }
    blit(c, im, left, top, flip, alpha, tint);
    for (int i = 0; i < w && blades; i++) {
        if (low[i] < 0 || base - low[i] > body / 5 || rnd(left + i, foot, 85) < .5f) continue;
        int X = left + i, n = 1 + (int)(rnd(X, foot, 80) * rnd(X / 2, foot, 81) * (float)blades);
        for (int k = 0; k < n && k < GH - 3; k++) {
            uint32_t g = ground[GH - 4 - k][i];
            if (g) blend(c, X, floor_y - 1 - k, light(g, 216, 216, 206), (k == n - 1 ? 150u : 225u) * alpha >> 8);
        }
    }
#undef AT
}

/* ==== map ==== */

/* ---- the frame ---- */
#define SCENE_W GENESIS_HD_STRIDE
#define SCENE_H (182 * Z4)
static uint32_t s_scene[SCENE_H][SCENE_W];      /* 0 = keep the game's picture */
enum { M_NONE, M_MAP, M_BATTLE, M_INTRO };
static int s_left_over;                         /* sprites of the game seen in this battle */
static int s_mode, s_scene_w;
static int s_scene_kept;                        /* s_scene holds the map as map_scene left it */
static uint32_t s_ground[SCENE_H][SCENE_W];     /* the map's ground and fog, kept while nothing changes */
static int s_ground_whole, s_holes;             /* no hole in s_ground / the scene has holes for the game's tiles */

/* The icons wear their real paint; the army shows as its scheme, by palette line: B blue-grey, R red-brown primer, G dark
 * green, Y sand (256 = unchanged). Same table in tools/hd/style.py. */
static const uint16_t s_army_tint[4][3] = { { 230, 250, 288 }, { 304, 234, 216 }, { 214, 288, 222 }, { 294, 276, 208 } };

/* What a unit is, from its class in the ROM's type table ($02B1F2, 34 bytes, class at +22). */
#define UNIT_TYPES 690
enum { U_AIR, U_VEHICLE, U_GUN, U_FIXED, U_MEN, U_RIDERS, U_SHIP };
static int unit_kind(unsigned type)
{
    if (type >= UNIT_TYPES) return U_FIXED;
    unsigned k = g_rom[0x02B1F2u + 34u * type + 22u];
    return type == 669 || type == 656 ? U_RIDERS : k < 13 ? U_AIR : k < 29 ? U_VEHICLE : k < 33 ? U_GUN : k < 36 ? U_FIXED : k == 36 ? U_MEN : k < 42 ? U_SHIP : k == 42 ? U_AIR : U_FIXED;    /* 42 V-1, 43 V-2 */
}
/* Vehicles and guns every nation may own have grey icons and take the colour of the army's own vehicles (style.COMMON).
 * Aircraft of the red army get half the red: the whole of it turns their paint to copper. */
static const uint16_t *icon_tint(unsigned type, unsigned pal)
{
    static const uint16_t common[4][3] = { { 230, 250, 288 }, { 306, 222, 160 }, { 226, 283, 168 }, { 292, 262, 156 } };
    static const uint16_t red_air[3] = { 280, 245, 236 };
    int any = type == 318 || type == 330 || (type >= 334 && type <= 339) || type == 350 || type == 351 || type == 421 || type == 422 ||
              (type >= 570 && type <= 574) || type == 590 || (type >= 605 && type <= 607) || type == 626 || (type >= 683 && type <= 685);
    const uint16_t *t = any ? common[pal] : pal == 1 && unit_kind(type) == U_AIR ? red_air : s_army_tint[pal];
#if AD_UNIT_RIM
    static uint16_t lit[3][4][3];               /* 8 % more light than their real paint */
    uint16_t *l = lit[any ? 0 : t == red_air ? 1 : 2][pal];
    for (int i = 0; i < 3; i++) l[i] = (uint16_t)(t[i] * 108u / 100u);
    return l;
#else
    if (!ad_ground_low()) return t;
    static uint16_t clear[3][4][3];             /* on the calmer ground 12 % more light */
    uint16_t *l = clear[any ? 0 : t == red_air ? 1 : 2][pal];
    for (int i = 0; i < 3; i++) l[i] = (uint16_t)(t[i] * 112u / 100u);
    return l;
#endif
}
/* Ships, trains and the flak tower: the game puts one picture together from all ten objects. */
static int is_whole(unsigned type) { return unit_kind(type) == U_SHIP || (type >= 625 && type <= 632); }
static int has_art(unsigned type)
{
    static int8_t known[UNIT_TYPES];            /* 0 not looked up, 1 yes, -1 no */
    if (type >= UNIT_TYPES) return 0;
    if (!known[type]) {
        char name[24];
        snprintf(name, sizeof name, "icon%u_4", type);
        known[type] = find(name) ? 1 : -1;
    }
    return known[type] > 0;
}
static const Image *icon_of(unsigned type, int zoom)
{
    static const Image *im[UNIT_TYPES][2];
    if (!has_art(type)) return NULL;
    if (!im[type][zoom - 1]) {
        char name[24];
        snprintf(name, sizeof name, "icon%u_%d", type, Z4 / zoom);
        im[type][zoom - 1] = find(name);
    }
    return im[type][zoom - 1];
}
/* The icon reduced to `width` (HD pixels of the near map), for units that share a hex; every target pixel is the mean of
 * what it covers. An armed man's icon is 82 wide, others 66: head-dress in the left 74 of 94 parts, his weapon to the right. */
enum { P_ALL, P_HEAD, P_WEAPON };
static int armed_icon(unsigned type, int zoom)
{
    const Image *im = icon_of(type, zoom);
    return im && unit_kind(type) == U_MEN && im->w * zoom > 74;
}
static const Image *small_icon(unsigned type, int zoom, int part, int width)
{
    enum { MADE = 512 };
    static Image made[MADE];
    static struct { unsigned type; int zoom, part, width; } key[MADE];
    static int n;
    for (int i = 0; i < n; i++) if (key[i].type == type && key[i].zoom == zoom && key[i].part == part && key[i].width == width) return &made[i];
    const Image *im = icon_of(type, zoom);
    if (!im || n == MADE) return im;
    int x0 = part == P_WEAPON ? im->w * 74 / 94 : 0, x1 = part == P_HEAD ? im->w * 72 / 94 : im->w, y0 = im->h, y1 = 0;
    for (int j = 0; j < im->h; j++) for (int i = x0; i < x1; i++) if (im->px[j * im->w + i] >> 24 > 40) { if (j < y0) y0 = j; y1 = j + 1; }
    if (y1 <= y0) return NULL;
    int sw = x1 - x0, sh = y1 - y0, w = width / zoom < sw ? width / zoom : sw, h = sh * w / sw;
    if (h < 1) h = 1;
    uint32_t *px = calloc((size_t)(w * h), sizeof *px);
    if (!px) return im;
    for (int y = 0; y < h; y++) for (int x = 0; x < w; x++) {
        unsigned sum[4] = { 0, 0, 0, 0 }, all = 0;
        for (int j = y0 + y * sh / h; j < y0 + (y + 1) * sh / h; j++) for (int i = x0 + x * sw / w; i < x0 + (x + 1) * sw / w; i++) {
            uint32_t p = im->px[j * im->w + i];
            unsigned a = p >> 24;
            all++; sum[0] += a;
            for (int k = 1; k < 4; k++) sum[k] += (p >> (24 - 8 * k) & 255u) * a;
        }
        if (sum[0]) px[y * w + x] = sum[0] / all << 24 | sum[1] / sum[0] << 16 | sum[2] / sum[0] << 8 | sum[3] / sum[0];
    }
    key[n].type = type; key[n].zoom = zoom; key[n].part = part; key[n].width = width;
    made[n].w = w; made[n].h = h; made[n].px = px;
    return &made[n++];
}
/* The dark rim that parts a unit from the ground: 2 HD pixels of the near map, 1 of the far one. It is worked out once for a picture. */
#if AD_UNIT_RIM
enum { RIM = 3, RIMS = 4096 };                  /* room round the picture; more places than there are icons and small ones */
static const Image *rim_of(const Image *im, int zoom)
{
    static struct { const Image *of; Image rim; } made[RIMS];
    unsigned h = (unsigned)((uintptr_t)im >> 4) * 2654435761u >> 20, tries = 0;
    for (; made[h].of && made[h].of != im; h = (h + 1) & (RIMS - 1)) if (++tries == RIMS) return NULL;
    Image *r = &made[h].rim;
    if (made[h].of) return r;
    r->w = im->w + 2 * RIM; r->h = im->h + 2 * RIM;
    uint32_t *px = calloc((size_t)(r->w * r->h), sizeof *px);
    if (!px) return NULL;
    float wide = 2.f / (float)zoom;
    for (int y = 0; y < r->h; y++) for (int x = 0; x < r->w; x++) {
        float best = 99;
        for (int j = -RIM; j <= RIM; j++) for (int i = -RIM; i <= RIM; i++) {
            int u = x - RIM + i, v = y - RIM + j;
            if (u < 0 || v < 0 || u >= im->w || v >= im->h) continue;
            unsigned a = im->px[v * im->w + u] >> 24;
            if (a < 90) continue;
            float d = sqrtf((float)(i * i + j * j)) + (a < 200 ? .5f : 0);
            if (d < best) best = d;
        }
        float k = wide + .5f - best;
        if (k > 0) px[y * r->w + x] = (uint32_t)(205 * (k > 1 ? 1 : k)) << 24 | 0x080C0Au;
    }
    r->px = px;
    made[h].of = im;
    return r;
}
static void rim(const Canvas *c, const Image *im, int left, int top, int flip, int zoom)
{
    static const uint16_t plain[3] = { 256, 256, 256 };
    blit(c, rim_of(im, zoom), left - RIM, top - RIM, flip, 256, plain);
}
#else
static void rim(const Canvas *c, const Image *im, int left, int top, int flip, int zoom) { (void)c; (void)im; (void)left; (void)top; (void)flip; (void)zoom; }
#endif
/* A picture that stands on the map, with its rim. */
static void stand_unit(const Canvas *c, const Image *im, int left, int foot, int flip, const uint16_t *tint, int blades, int zoom)
{
    rim(c, im, left, foot - im->h, flip, zoom);
    place(c, im, left, foot, flip, 256, tint, blades, 1);
}
/* A symbol in front of other pictures, parted from them by a dark seam. */
static void blit_seamed(const Canvas *c, const Image *im, int left, int top, int zoom, const uint16_t *tint)
{
    int r = zoom == 1 ? 3 : 1;
    for (int y = -r; y < im->h + r; y++) for (int x = -r; x < im->w + r; x++) {
        unsigned most = 0;
        if (x >= 0 && y >= 0 && x < im->w && y < im->h && im->px[y * im->w + x] >> 24 > 250) continue;      /* covered anyway */
        for (int j = -r; j <= r; j++) for (int i = -r; i <= r; i++) {
            int u = x + i, v = y + j, d = i * i + j * j;
            if (d > r * r || u < 0 || v < 0 || u >= im->w || v >= im->h || im->px[v * im->w + u] >> 24 < 140) continue;
            unsigned a = d <= 2 ? 190 : d <= 5 ? 140 : 60;
            if (a > most) most = a;
        }
        if (most) blend(c, left + x, top + y, 0x0C100Eu, most);
    }
    blit(c, im, left, top, 0, 256, tint);
}
/* A unit that owns a vehicle or a gun: in front and largest is what it is at the moment, the rest stands behind it. */
static void draw_group(const Canvas *c, unsigned type, unsigned partner, unsigned gun, int x, int y, int zoom, unsigned pal)
{
#define Q(v) ((v) / zoom)
    const uint16_t *tint = icon_tint(type, pal);
    int riding = partner && unit_kind(type) == U_VEHICLE, blades = 2 * Z4 / zoom;
    unsigned car = riding ? type : partner, foot = riding ? partner : type;
    if (riding && unit_kind(foot) == U_GUN) { gun = foot; foot = 0; }           /* a towed gun on its tow */
    const Image *im, *piece = gun ? small_icon(gun, zoom, P_ALL, riding ? 58 : 60) : NULL;
    if (riding) {
        if (!(im = small_icon(car, zoom, P_ALL, gun ? 72 : 80))) return;
        if (gun && im->h > Q(34)) im = small_icon(car, zoom, P_ALL, 72 * Q(34) / im->h);      /* a tall lorry would hide the gun */
        if (piece) {
            int foot_row = y + Q(29) - im->h;
            if (foot_row > y - Q(5)) foot_row = y - Q(5);
            stand_unit(c, piece, x + Q(46) - piece->w, foot_row, 1, icon_tint(gun, pal), blades, zoom);
        }
        stand_unit(c, im, gun ? x - Q(45) : x - im->w / 2, y + Q(25), 0, tint, blades, zoom);
        im = foot ? small_icon(foot, zoom, armed_icon(foot, zoom) ? P_HEAD : P_ALL, unit_kind(foot) == U_RIDERS ? 26 : 32) : NULL;
        if (im) blit_seamed(c, im, x - Q(33), y - Q(34), zoom, icon_tint(foot, pal));
        return;
    }
    if (car && (im = small_icon(car, zoom, P_ALL, 60))) stand_unit(c, im, x + Q(42) - im->w, y - Q(gun ? 11 : 2), 0, icon_tint(car, pal), blades, zoom);
    if (piece) stand_unit(c, piece, x + Q(46) - piece->w, car ? y + Q(3) : y - Q(2), 1, icon_tint(gun, pal), blades, zoom);
    int left = x - Q(45), kind = unit_kind(type);
    if (kind == U_GUN) {
        if ((im = small_icon(type, zoom, P_ALL, 68))) stand_unit(c, im, left, y + Q(24), 0, tint, blades, zoom);
        return;
    }
    int armed = armed_icon(type, zoom);
    if (armed && (im = small_icon(type, zoom, P_WEAPON, 11))) {                 /* to the left: on the right it would lie on the gun */
        blit_seamed(c, im, left, y + Q(24) - im->h, zoom, tint);
        left += im->w + Q(1);
    }
    if ((im = small_icon(type, zoom, armed ? P_HEAD : P_ALL, kind == U_RIDERS ? 38 : armed ? 42 : 46))) blit_seamed(c, im, left, y + Q(24) - im->h, zoom, tint);
#undef Q
}
static void draw_icon(const Canvas *c, const uint8_t *r, int x, int y, int zoom)   /* centre of the hex, HD */
{
    unsigned type = (unsigned)r[2] << 8 | r[3], pal = (r[0x0F] >> 1) & 3u, partner = (unsigned)ad_vehicle_partner(r), gun = (unsigned)ad_unit_gun(r);
    const Image *im = icon_of(type, zoom);
    if (!im) return;
    int what = unit_kind(type), stands = what == U_VEHICLE || what == U_GUN || what == U_FIXED, k = Z4 / zoom;
    const uint16_t *tint = icon_tint(type, pal);
    /* The picture's middle is the hex's middle. Vehicles and guns stand on the ground; a helmet or a
     * horse's head is a symbol and floats, without shadow or grass, and so do aircraft and ships. */
    int left = x - im->w / 2, top = y - im->h / 2;
    if (partner || gun) draw_group(c, type, partner, gun, x, y, zoom, pal);
    else if (stands) stand_unit(c, im, left, top + im->h, 0, tint, 2 * k, zoom);
    else { rim(c, im, left, top, 0, zoom); blit(c, im, left, top, 0, 256, tint); }
    if (r[4] & 0x20u) {                         /* carries a unit: the game's white square, top left */
        static const uint8_t box[5] = { 0, 14, 10, 14, 0 };
        for (int j = 0; j < 5 * k; j++) for (int i = 0; i < 5 * k; i++)
            blend(c, x - 12 * k + i, y - 8 * k + j, box[j / k] >> (4 - i / k) & 1 ? 0xFFF4D0u : 0x101418u, 256);
    }
    if (r[4] & 0x80u) {                         /* turn finished: the game's "E" */
        /* As in the game's unit tiles: a 6x7 box at (18, 8) of the 24x16 hex, bottom right. */
        static const uint8_t e[5] = { 15, 8, 15, 8, 15 };
        for (int j = 0; j < 7 * k; j++) for (int i = 0; i < 6 * k; i++) {
            int u = i / k - 1, w = j / k - 1, on = u >= 0 && u < 4 && w >= 0 && w < 5 && (e[w] >> (3 - u) & 1);
            blend(c, x + 6 * k + i, y + j, on ? 0xFFF4D0u : 0x101418u, 256);
        }
    }
}
/* The scene is kept from frame to frame; what the pulsing cursor covers is put aside. */
static struct { int x, y, w, h; uint32_t px[(28 * Z4 + 4) * (26 * Z4 + 4)]; } s_under;
static void lift_cursor(void)
{
    for (int j = 0; j < s_under.h; j++) memcpy(&s_scene[s_under.y + j][s_under.x], &s_under.px[j * s_under.w], (size_t)s_under.w * 4);
    s_under.w = s_under.h = 0;
}
static void keep_under_cursor(const Canvas *c, float cx, float cy, float z)
{
    int x0 = (int)(cx - 14 * z) - 1, y0 = (int)(cy - 13 * z) - 1, x1 = (int)(cx + 14 * z) + 2, y1 = (int)(cy + 13 * z) + 2;
    if (x0 < 0) x0 = 0;
    if (y0 < 0) y0 = 0;
    if (x1 > c->w) x1 = c->w;
    if (y1 > c->h) y1 = c->h;
    if (x1 <= x0 || y1 <= y0) return;
    s_under.x = x0; s_under.y = y0; s_under.w = x1 - x0; s_under.h = y1 - y0;
    for (int j = 0; j < s_under.h; j++) memcpy(&s_under.px[j * s_under.w], &s_scene[y0 + j][x0], (size_t)s_under.w * 4);
}
static void draw_cursor(const Canvas *c, float cx, float cy, float z)              /* centre of the hex, HD */
{
    static unsigned t;
    t++;
    float pulse = .5f + .5f * sinf((float)t * .12f);
    for (int y = (int)(cy - 13 * z); y <= (int)(cy + 13 * z); y++)
        for (int x = (int)(cx - 14 * z); x <= (int)(cx + 14 * z); x++) {
            float dx = fabsf((float)x + .5f - cx) / z, dy = fabsf((float)y + .5f - cy) / z * 1.299f;
            float d = dx > dx * .5f + dy * .866f ? dx : dx * .5f + dy * .866f;     /* 12 on the hex's edge */
            float e = fabsf(d - 12.0f);
            if (e < .62f) blend(c, x, y, mix(0x2F9BFFu, 0xC8F0FFu, (unsigned)(pulse * 200)), 256);
            else if (e < 1.1f) blend(c, x, y, 0x04122Au, 190);
        }
}

static void map_scene(const AdMapView *w)
{
    int Z = Z4 / w->zf, W = w->w * Z, H = w->h * Z;
    if (W > SCENE_W || H > SCENE_H) { s_mode = M_NONE; return; }
    static uint8_t flags[4096];
    int redo = ad_ground_update(w) | (memcmp(flags, w->flags, sizeof flags) != 0);
    memcpy(flags, w->flags, sizeof flags);
    if (redo) s_ground_whole = ad_ground_draw(w, flags, &s_ground[0][0], SCENE_W);
    Canvas c = { &s_scene[0][0], W, H, SCENE_W };
    /* Units and effects as last time: only the cursor is new. */
    static struct { uint8_t unit[256 * 0x18]; AdMapSprite spr[AD_MAP_SPRITES]; int n; } was, is;
    const AdMapSprite *cursor = NULL;
    memcpy(is.unit, &g_ram[RAM_UNITS], sizeof is.unit);
    memset(is.spr, 0, sizeof is.spr);
    is.n = 0;
    for (int i = 0; i < w->sprites; i++) {
        if (w->sprite[i].kind == AD_SPR_CURSOR) cursor = &w->sprite[i];
        else is.spr[is.n++] = w->sprite[i];
    }
    int same = !redo && s_scene_kept && is.n == was.n && !memcmp(&is, &was, sizeof is);
    s_scene_kept = 1;
    if (same) { lift_cursor(); goto cursor; }
    was = is;
    s_under.w = s_under.h = 0;
    for (int y = 0; y < H; y++) memcpy(s_scene[y], s_ground[y], (size_t)W * sizeof **s_scene);
    s_holes = !s_ground_whole;
    const uint8_t *moving = NULL;
    for (int n = 0; n < 256; n++) {
        const uint8_t *r = &g_ram[RAM_UNITS + (unsigned)n * 0x18u];
        if ((r[0] & 0xC0u) == 0x80u) moving = r;
        if ((r[0] & 0x80u) || (r[4] & 0x10u) || (r[0x10] & 0x80u)) continue;    /* as in ad_mapzoom.c */
        float cx, cy;
        int idx = (r[0] & 63) * 64 + (r[1] & 63);
        ad_hex_centre(idx, &cx, &cy);
        int x = (int)((cx - (float)w->x0) * (float)Z), y = (int)((cy - (float)w->y0) * (float)Z);
        if (x < -24 * Z || y < -24 * Z || x > W + 24 * Z || y > H + 24 * Z) continue;
        if (icon_of((unsigned)r[2] << 8 | r[3], w->zf)) {
            if (!(flags[idx] & 0x40u)) {
                /* outside the movement range: dimmed like its hex */
                draw_icon(&c, r, x, y, w->zf);
                for (int j = y - 10 * Z; j < y + 9 * Z; j++) for (int i = x - 12 * Z; i < x + 12 * Z; i++)
                    if (ad_hex_at((float)i / (float)Z + (float)w->x0, (float)j / (float)Z + (float)w->y0) == idx) blend(&c, i, j, 0x060A10u, 96);
            } else draw_icon(&c, r, x, y, w->zf);
            continue;
        }
        /* no art: the game's own unit tiles over the painted terrain */
        for (int j = 0; j < 16 * Z; j++) for (int i = 0; i < 24 * Z; i++) {
            int X = x - 12 * Z + i, Y = y - 8 * Z + j;
            if (X < 0 || Y < 0 || X >= W || Y >= H) continue;
            if (w->planes[(Y / Z) * w->stride + X / Z] & 0x40u) { s_scene[Y][X] = 0; s_holes = 1; }
        }
    }
    for (int i = 0; i < w->sprites; i++) {
        const AdMapSprite *m = &w->sprite[i];
        int x = (m->x - w->x0) * Z, y = (m->y - w->y0) * Z;
        if (m->kind == AD_SPR_CURSOR) continue;
        if (m->kind == AD_SPR_UNIT && moving && icon_of((unsigned)moving[2] << 8 | moving[3], w->zf))
            draw_icon(&c, moving, x + 12 * Z, y + 8 * Z, w->zf);
        else                                    /* effects and units without art: the game's sprite */
            for (int j = 0; j < 16 * Z; j++) for (int k = 0; k < 24 * Z; k++) {
                int X = x + k, Y = y + j;
                if (X >= 0 && Y >= 0 && X < W && Y < H && (w->planes[(Y / Z) * w->stride + X / Z] & 0x40u)) { s_scene[Y][X] = 0; s_holes = 1; }
            }
    }
cursor:
    if (cursor) {
        float cx = (float)((cursor->x - w->x0 + 20) * Z), cy = (float)((cursor->y - w->y0 + 16) * Z);
        keep_under_cursor(&c, cx, cy, (float)Z);
        draw_cursor(&c, cx, cy, (float)Z);
    }
}

/* ==== battle ==== */

#define OBJECTS 10
#define FIELD_H SCENE_H
typedef struct { int x, y, w, h; unsigned tile, pal; int unit; } BSprite;   /* unit: side*10 + n, -1 = none */
static BSprite s_bspr[80];
static int     s_bsprs;

typedef struct {
    int type, left, art;
    float travel[OBJECTS];
    float from[OBJECTS], shown[OBJECTS];        /* men and riders: x between two of the game's steps */
    int age[OBJECTS];                           /* V-ints since the last step */
    int last_x[OBJECTS], seen[OBJECTS], dying[OBJECTS];
    const Image *laid[OBJECTS];                 /* the raised barrel shown last, NULL = at rest */
    struct { int x, y; unsigned tile; } part[40];       /* whole units: their sprites at the start */
    int parts, age_all, up, hit;
    int uniform, empty[OBJECTS];                /* of the men at its guns; V-ints until their next round is in hand */
    int first_x;                                /* a railway gun: where its object stood at first, HD; the camera moves it */
    float hit_x, hit_y, lit_x, lit_y;           /* of a whole unit: the burst seen now, the one that has been lit */
    int kick[OBJECTS];                          /* V-ints since its gun has fired, + 1; 0 = at rest */
    float kick_by[OBJECTS];
    int ship, rest, shift;                      /* drawn by ad_sea.c; x of its first object at rest; HD pixels the camera has left it behind */
} Side;
static int  s_ticks;                            /* V-ints since the last HD frame */
static Side s_side[2];                          /* 0 attacker ($FFD100), 1 defender ($FFD380) */
#define BATTLE_HOLD 12
static int  s_battles;                          /* so that no two look alike */
static int  s_split;                            /* the two sides stand on different grounds; s_beyond is the left one's alone, s_home the right one's. In a distant
                                                 * fight 1: a gun on the shore at a ship, water all the way; 2: the ground changes half way */
static int  s_cam, s_edge;                      /* a distant fight: how far the camera has flown, HD pixels; where the ground begins */
static int  s_in_battle, s_away = BATTLE_HOLD + 1;    /* s_away: V-ints without the battle state */
unsigned ad_battle_count(void);
int ad_army_uniform(unsigned army);             /* ad_frame.c */
static uint32_t s_back[FIELD_H][320 * Z4];
static uint32_t s_front[FIELD_H - 660][320 * Z4], s_beyond[FIELD_H][320 * Z4], s_front_over[FIELD_H - 660][320 * Z4];
static uint32_t s_home[FIELD_H][320 * Z4], s_front_home[FIELD_H - 660][320 * Z4];

/* name: terrain name index. A ground may come in several versions (bg_plain, bg_plain_1 ..): the place picks one, so
 * that neighbouring battles differ and the same place always looks the same. */
static const Image *backdrop(unsigned name, unsigned place)
{
    static const char *const bg[T_KINDS] = {
        [T_NEUTRAL] = "bg_plain", [T_PLAIN] = "bg_plain", [T_FOREST] = "bg_forest", [T_ROAD] = "bg_road", [T_ROUGH] = "bg_rough",
        [T_DESERT] = "bg_desert", [T_MOUNTAIN] = "bg_mountain", [T_RIVER] = "bg_river", [T_CITY] = "bg_city", [T_AIRPORT] = "bg_airport",
        [T_CAPITAL] = "bg_capital", [T_SEA] = "bg_sea", [T_PORT] = "bg_port", [T_BRIDGE] = "bg_bridge", [T_SEABRIDGE] = "bg_seabridge",
        [T_FORT] = "bg_fort", [T_SWAMP] = "bg_swamp", [T_RAIL] = "bg_rail", [T_RAILBRIDGE] = "bg_bridge", [T_SEARAILBRIDGE] = "bg_seabridge",
        [T_SINK] = "bg_rough", [T_BOCAGE] = "bg_bocage", [T_SHALLOWS] = "bg_river", [T_AUTOBAHN] = "bg_autobahn" };
    Ground g = ad_ground_name(name);
    if (!bg[g.kind]) return NULL;
    char other[24];
    snprintf(other, sizeof other, "%s_%u", bg[g.kind], place % 4u);
    const Image *im = place % 4u ? find(other) : NULL;
    return im ? im : find(bg[g.kind]);
}

/* ---- season and weather of the battlefield ----
 * $FFCDAB 0 dry, 1-2 mud, 3-5 snow (5: ice on the water); $FFCDAA 0-1 fair, 2 rain, 3 storm clouds,
 * 4 snow, 5 heavy snow. The alpha of a backdrop says what a pixel is (tools/hd/grounds.py). */
enum { B_SKY = 255, B_FAR = 254, B_GROUND = 253, B_WATER = 252, B_ICE = 251 };
enum { FAIR = 1, RAIN, STORM, SNOWFALL, BLIZZARD };
static int s_weather;
static uint32_t s_sea_haze;                     /* the open sea's horizon in bad weather: as the sky above it, 0 = none */
static const uint16_t s_weather_tint[6][3] = { { 256, 256, 256 }, { 256, 256, 256 }, { 206, 212, 226 }, { 158, 166, 186 }, { 236, 242, 252 }, { 228, 236, 250 } };

static float unit_range(float v) { return v < 0 ? 0 : v > 1 ? 1 : v; }

/* Mud and puddles in perspective. edge: the row where the open ground begins; the mud starts in patches on the meadow behind it. */
static uint32_t muddy(uint32_t p, int x, int y, int edge, int far)
{
    int r = p >> 16 & 255, gr = p >> 8 & 255, b = p & 255, l = (r * 77 + gr * 150 + b * 29) >> 8, dy = y - edge;
    if (dy < -120 || (far && dy >= 0)) return p;
    float fx = (float)x, fy = (float)y, s = 586.0f / (float)(200 + dy), wx = (fx - 640) * s, wz = 586 * s;
    float reach = unit_range(((float)dy + 70 + (noise(fx * .012f, fy * .03f, 67) - .5f) * 100) / 200);
    reach *= reach * (3 - 2 * reach);
    if (far) reach *= unit_range((float)(gr - b - 16) / 30) * unit_range((float)(l - 80) / 40);     /* meadow only, no trees or walls */
    if (reach <= 0) return p;
    float n = noise(wx * .009f, wz * .02f, 61), green = unit_range((float)(gr - r - 4) / 20) * unit_range((.6f - n) / .3f);
    unsigned k = 150u + (unsigned)l;
    p = mix(p, light(0xFF6B4E34u, k, k, k), (unsigned)((150 + 90 * n) * (1 - .4f * green) * reach));
    float wet = noise(wx * .0075f, wz * .02f, 62) + (noise(wx * .04f, wz * .09f, 63) - .5f) * .18f;
    float damp = unit_range((wet - .56f) / .1f) * reach, water = unit_range((wet - .66f) * 14) * unit_range((float)dy / 50);
    k = 256u - (unsigned)(66 * damp);
    p = light(p, k, k, k);
    if (water > 0) {
        uint32_t sky = mix(0xA9BAC6u, 0x5E7180u, (unsigned)(256 * unit_range((float)dy / 390)));
        k = 232u + (unsigned)(48 * noise(fx * .012f, fy * .22f, 68));
        p = mix(p, light(sky, k, k, k), (unsigned)(200 * water));
    }
    return p;
}

static uint32_t dress(uint32_t p, int x, int y, int edge, int season, Ground g, int weather)
{
    unsigned what = p >> 24, r = p >> 16 & 255u, gr = p >> 8 & 255u, b = p & 255u, l = (r * 77 + gr * 150 + b * 29) >> 8;
    int paved = g.kind == T_CITY || g.kind == T_CAPITAL || g.kind == T_PORT || is_deck(g.kind) || g.kind == T_AUTOBAHN;
    float fx = (float)x, fy = (float)y;
    if ((what == B_GROUND || what == B_FAR) && (season == 1 || season == 2) && !paved && g.kind != T_DESERT) {
        p = muddy(p, x, y, edge, what == B_FAR);
    } else if (season > 2 && what > B_WATER && what != B_SKY && g.kind != T_DESERT) {
        float n = noise(fx * .02f, fy * .07f, 64) * .6f + noise(fx * .11f, fy * .25f, 65) * .4f, t;
        if (what == B_GROUND) t = (paved ? .5f : .78f) + n * .32f - (l < 44 ? .42f : l < 104 ? (float)(104 - l) * .007f : 0);
        else t = ((float)l - 66) / 120 + (n - .5f) * .5f;        /* roofs, tree tops, slopes: the lit faces */
        t = t < 0 ? 0 : t > .93f ? .93f : t;
        unsigned w = what == B_GROUND ? 208 + (l > 175 ? 175 : l) / 5 : 214 + (l > 90 ? 90 : l) / 3;
        p = mix(p, (w - 5) << 16 | (w - 1) << 8 | (w + 5 > 255 ? 255 : w + 5), (unsigned)(t * 256));
    } else if (what == B_WATER && g.ice) {
        float n = noise(fx * .015f, fy * .06f, 66);
        p = mix(p, light(0xFFB4CCDAu, 170 + l / 2, 170 + l / 2, 170 + l / 2), 214);
        if (n > .5f) p = mix(p, 0xE6EDF4u, (unsigned)((n - .5f) * 5 > .8f ? 205 : (n - .5f) * 5 * 256));
    }
    if (weather >= RAIN) {
        const uint16_t *w = s_weather_tint[weather];
        if (what == B_SKY) {
            int storm = weather == STORM, snow = weather > STORM;
            unsigned k = snow ? 128 + l / 3 : storm ? 34 + l * 2 / 7 : 58 + l * 3 / 8;
            p = 0xFF000000u | (k - k / 24) << 16 | k << 8 | (k + k / 14);
        } else {
            r = p >> 16 & 255u; gr = p >> 8 & 255u; b = p & 255u;
            l = (r * 77 + gr * 150 + b * 29) >> 8;
            /* the blue of distant hills comes from the clear sky: it goes with it */
            int blue = what == B_FAR && b > r + 20 && b > gr + 10;
            p = mix(p, l << 16 | l << 8 | l, blue ? 214 : weather == STORM ? 60 : 84);
            p = light(p, w[0], w[1], w[2]);
            if ((what == B_WATER || what == B_ICE) && s_sea_haze && y >= 330) p = mix(p, s_sea_haze, (unsigned)(232 * expf((float)(330 - y) * .028f)));
        }
    }
    return p | 0xFF000000u;
}

typedef struct { const Image *l, *r, *fg; unsigned nl, nr; int season, el, er, coast; } Field;   /* coast: 1 the sea on the left, 2 on the right */
static int ground_edge(const Image *im)
{
    for (int i = 0; i < im->w * im->h; i++) if (im->px[i] >> 24 == B_GROUND) return i / im->w;
    return FIELD_H;
}
/* Where the sea meets the land of the other half: hills run down to the water, a beach, surf. */
static uint32_t coast_at(const Field *f, Ground land, int x, int y)
{
    const Image *sea = f->coast == 1 ? f->l : f->r, *ground = f->coast == 1 ? f->r : f->l;
    int edge = f->coast == 1 ? f->er : f->el, top = 330;
    float k = (float)(y - top) / 398, fx = (float)x, fy = (float)y;
    if (k < 0) k = 0;
    float in = f->coast == 1 ? fx : 1279 - fx;                              /* distances from the sea's side */
    in -= 690 - 84 * powf(k, .75f) + (noise(fy * .045f, 3, 111) - .5f) * (12 + 60 * k) + (noise(fy * .16f, 7, 112) - .5f) * (4 + 16 * k);
    uint32_t water = dress(sea->px[y * sea->w + x], x, y, FIELD_H, f->season, ad_ground_name(f->coast == 1 ? f->nl : f->nr), s_weather);
    if (in < -170) return water;
    float fall = in < 0 ? 1 : 1 - unit_range(in / 210);                     /* hills and trees sink towards the shore */
    int from = y < top ? y - (int)(fall * fall * (3 - 2 * fall) * 110) : y;
    if (y < edge + 30) {
        uint32_t p = from >= 0 ? ground->px[from * ground->w + x] : 0xFF000000u;
        if (y < top || in > 0) {
            if (p >> 24 == B_SKY || from < 0 || in < 0) return y < top ? dress(sea->px[y * sea->w + x], x, y, FIELD_H, f->season, land, s_weather) : in < 0 ? water :
                dress(0xFD000000u | (light(0xFFB9A57Cu, 200 + (unsigned)(60 * noise(fx * .3f, fy * .5f, 113)), 226, 220) & 0xFFFFFFu), x, y, edge, f->season, land, s_weather);
            if (y >= top || p >> 24 != B_SKY) { if (in > 14 + 40 * k || y < top) return dress(p, x, y, edge, f->season, land, s_weather); }
        }
    }
    float sand = 16 + 92 * k + (noise(fy * .03f, fx * .012f, 114) - .5f) * 40 * k, n = noise(fx * .35f, fy * .5f, 115);
    int paved = land.kind == T_CITY || land.kind == T_CAPITAL || land.kind == T_PORT;
    if (in >= 0) {
        uint32_t p = ground->px[y * ground->w + x];
        float t = unit_range((sand - in) / (6 + 34 * k) + .5f);
        unsigned l = 214 + (unsigned)(46 * n);
        uint32_t beach = light(paved ? 0xFF8C8578u : 0xFFCDB688u, l, l, l);
        if (in < (10 + 26 * k)) beach = light(beach, 186, 184, 188);        /* wet */
        p = 0xFD000000u | (mix(p, beach, (unsigned)(256 * t)) & 0xFFFFFFu);
        p = dress(p, x, y, edge, f->season, land, s_weather);
        if (in < 3 + 5 * k) p = mix(p, 0xE8F0F2u, s_weather >= RAIN ? 110 : 170);
        return p;
    }
    if (sea->px[(FIELD_H - 1) * sea->w] >> 24 != B_ICE) {
        float d = -in, wide = 14 + 60 * k, shallow = 1 - unit_range(d / (50 + 120 * k));
        water = mix(water, s_weather >= RAIN ? 0x5E7C82u : 0x5FA9A8u, (unsigned)(150 * shallow));
        for (int i = 0; i < 3; i++) {                                       /* lines of surf */
            float at = (.12f + .42f * (float)i) * wide + (noise(fy * .05f + (float)i * 9, 1, 116) - .5f) * wide * .5f, e = 1 - fabsf(d - at) / (1.8f + 5 * k);
            if (e > 0) water = mix(water, s_weather >= RAIN ? 0xB9C4C8u : 0xEEF5F6u, (unsigned)(235 * e * (.35f + .65f * noise(fx * .2f, fy * .14f, 117)) * (1 - .25f * (float)i)));
        }
    }
    return water;
}

static void dress_row(void *ctx, int y)
{
    const Field *f = ctx;
    Ground gl = ad_ground_name(f->nl), gr = ad_ground_name(f->nr);
    if (f->coast) {
        Ground land = f->coast == 1 ? gr : gl;
        for (int x = 0; x < 320 * Z4; x++) {
            s_back[y][x] = coast_at(f, land, x, y);
            if (y < 660) continue;
            uint32_t q = f->fg && land.kind == T_FOREST && (f->coast == 1 ? x > 760 : x < 520) ? f->fg->px[(y - 660) * f->fg->w + x] : 0;
            if (q >> 24) q = (q & 0xFF000000u) | (dress((q & 0xFFFFFFu) | (uint32_t)B_FAR << 24, x, y, 0, f->season, land, s_weather) & 0xFFFFFFu);
            s_front[y - 660][x] = q;
        }
        return;
    }
    for (int x = 0; x < 320 * Z4; x++) {
        float t = ((float)x - 640 + (noise((float)x * .03f, (float)y * .03f, 60) - .5f) * 110) / 70 + .5f;
        unsigned a = t <= 0 ? 0 : t >= 1 ? 256 : (unsigned)(t * 256);
        if (f->l == f->r) a = a < 128 ? 0 : 256;
        uint32_t p = a < 256 ? dress(f->l->px[y * f->l->w + x], x, y, f->el, f->season, gl, s_weather) : 0;
        if (a) { uint32_t q = dress(f->r->px[y * f->r->w + x], x, y, f->er, f->season, gr, s_weather); p = a == 256 ? q : mix(p, q, a); }
        s_back[y][x] = p;
        if (y < 660) continue;
        uint32_t q = f->fg && (a < 128 ? gl : gr).kind == T_FOREST ? f->fg->px[(y - 660) * f->fg->w + x] : 0;
        if (q >> 24) q = (q & 0xFF000000u) | (dress((q & 0xFFFFFFu) | (uint32_t)B_FAR << 24, x, y, 0, f->season, gl, s_weather) & 0xFFFFFFu);
        s_front[y - 660][x] = q;
    }
}

/* Rain and snow over the field: every drop has its own place, depth and speed. At sea a storm drives the rain across. */
static void falling(const Canvas *c, unsigned t, int sea)
{
    float lean = s_weather == STORM ? .55f : .16f;
    int snow = s_weather >= SNOWFALL, n = s_weather == RAIN ? 620 : s_weather == STORM && sea ? 1150 : s_weather == SNOWFALL ? 520 : s_weather == BLIZZARD ? 1250 : 0;
    for (int i = 0; i < n; i++) {
        float near = .35f + .65f * rnd(i, 1, 91), way = (float)t * (snow ? 1.6f + 2.6f * near : 26 * near + 9) + rnd(i, 2, 91) * 900;
        int turn = (int)(way / 900);
        float y = way - (float)turn * 900 - 60, x = rnd(i, turn, 92) * 1500 - 60;
        if (!snow) {
            x -= (y - (s_weather == STORM ? 364 : 0)) * lean;
            int len = (int)(10 + 26 * near);
            for (int k = 0; k < len; k++) blend(c, (int)(x - (float)k * lean), (int)y + k, 0xC4D2E2u, (unsigned)(34 + 84 * near));
            if (i < 150) {                      /* splashes on the ground */
                int age = (int)(t + (unsigned)i * 7u) % 14, sx = (int)(rnd(i, (int)(t + (unsigned)i * 7u) / 14, 93) * 1280), sy = 380 + (int)(rnd(i, (int)(t + (unsigned)i * 7u) / 14, 94) * 340);
                if (age < 5) for (int k = -age - 1; k <= age + 1; k++) blend(c, sx + k, sy - (age < 3 ? abs(k) / 2 : 0), 0xD6E2EEu, (unsigned)(110 - age * 20));
            }
        } else {
            x += sinf((float)t * .03f + (float)i) * 16 * near + (s_weather == BLIZZARD ? -y * .55f : -y * .12f);
            x = fmodf(x + 2600, 1300);
            float r = 1.0f + 2.1f * near;
            ellipse(c, x, y, r, r, 0xF4F8FEu, (unsigned)(120 + 130 * near));
        }
    }
}
static uint32_t record_unit(unsigned rec)
{
    uint32_t p = r32(rec + 8);
    return p >= 0xFFFFB000u && p < 0xFFFFC800u ? p & 0xFFFFu : 0;
}
static unsigned object_base(int side) { return side ? 0xD380u : 0xD100u; }
/* The unit that acts: $FFCD0C. $00D88A copies it into the attacker's record, but only for a fight between
 * two units; bombing the ground leaves both records as the last fight wrote them. */
static uint32_t acting_unit(void)
{
    uint32_t p = r32(0xCD0C);
    return p >= 0xFFFFB000u && p < 0xFFFFC800u ? p & 0xFFFFu : record_unit(RAM_BATTLE_A);
}
/* Bombing the ground: an aircraft acts and the defender's side has no objects. */
int ad_battle_bombing(void)
{
    uint32_t u = acting_unit();
    if (!u || unit_kind(r16(u + 2)) != U_AIR) return 0;
    for (int i = 0; i < OBJECTS; i++) if (r32(object_base(1) + (unsigned)i * 0x40u)) return 0;
    return 1;
}

/* ---- shots ----
 * Every shot is an object of its own: 32 of $40 bytes from $FFD600, laid out like the units' (x +$10, y
 * +$14, speed +$18 / +$1C, 16.16). Byte +7 is what flies = the weapon's class in the ROM's weapon table
 * ($030D96, 14 bytes, byte 1) + $19; byte +8 is $0D while it flies. */
#define SHOTS 32
#define RAM_SHOTS 0xD600u
enum { S_NONE, S_BULLET, S_CANNON, S_SHELL, S_ROCKET, S_BOMB, S_TORPEDO, S_FLAME, S_FLYBOMB };
enum { LOST = -2 };
typedef struct { int what, age, side, rank, n, fresh; float x, y, vx, vy, ox, oy, size, tx[28], ty[28];      /* HD pixels; tx, ty: where it was */
                 int aimed; float gun, goal, sx, sy, ex, ey; } Shot;       /* 1: from or at a ship, straight from (sx, sy) to (ex, ey) while the game's x goes from gun to goal */
typedef struct { int what, age; float x, y, f, vx, vy, size; } Blast;
static Shot s_shot[SHOTS];
static Blast s_blast[64];
/* The weapon each side fights with: every flash, burst and kick follows from it and from the unit. The game keeps pointers to both in its table. */
enum { A_NONE, A_BULLET, A_CANNON, A_GUN, A_HOWITZER, A_BOMB, A_ROCKET, A_FAUST, A_TORPEDO, A_DEPTH, A_FLAME, A_BOTTLE };
static struct { int kind; float size; } s_arm[2];          /* size: millimetres, of bombs kilograms */
static void read_arm(int s)
{
    uint32_t p = r32(s ? 0xCD8E : 0xCD82) & 0xFFFFFFu;
    s_arm[s].kind = A_NONE; s_arm[s].size = 75;
    if (p < 0x30D96u || p > 0x34000u || (p - 0x30D96u) % 14) return;
    unsigned name = g_rom[p], class_ = g_rom[p + 1] + 0x19u;
    float size = name < sizeof s_weapon_size / sizeof *s_weapon_size ? s_weapon_size[name] : 0;
    if (size > 0) s_arm[s].size = size;
    switch (class_) {
    case 0x27: case 0x28: case 0x29: case 0x2A: case 0x2B: s_arm[s].kind = size >= 50 ? A_GUN : size >= 15 ? A_CANNON : A_BULLET; break;
    case 0x2C: case 0x32: s_arm[s].kind = A_GUN; break;
    case 0x2D: case 0x2E: case 0x2F: case 0x31: s_arm[s].kind = A_HOWITZER; break;
    case 0x21: case 0x22: case 0x39: case 0x3A: s_arm[s].kind = A_BOMB; break;
    case 0x30: s_arm[s].kind = A_FAUST; break;
    case 0x33: case 0x34: case 0x35: s_arm[s].kind = A_TORPEDO; break;
    case 0x36: s_arm[s].kind = A_DEPTH; break;
    case 0x37: s_arm[s].kind = A_FLAME; break;
    case 0x38: s_arm[s].kind = A_BOTTLE; break;
    default: s_arm[s].kind = A_ROCKET;
    }
}
static float arm_grows(int s, float of, float by) { return powf(s_arm[s].size / of, by); }
/* A round that strikes the ground, or men. */
static void ground_burst(int by, float x, float y, float k, int rank, unsigned seed)
{
    int flip = (int)(seed & 1u);
    switch (s_arm[by].kind) {
    case A_BULLET: ad_fx_strikes(x, y, k, s_side[by].left ? 1.0f : -1.0f, rank, seed); break;
    case A_CANNON: ad_fx_strikes(x, y, k * 1.25f * arm_grows(by, 20, .35f), s_side[by].left ? 1.0f : -1.0f, rank, seed); break;
    case A_FLAME: break;                        /* the jet itself burns there */
    case A_BOTTLE: ad_fx_add(FX_TANK, x, y, .40f * k, flip, 0, rank, seed); break;
    case A_FAUST: ad_fx_add(FX_EARTH, x, y, .62f * k, flip, 0, rank, seed); break;
    case A_BOMB: ad_fx_add(FX_BOMB, x, y, .74f * k * arm_grows(by, 250, .36f), flip, 0, rank, seed); break;
    case A_ROCKET: ad_fx_add(FX_BOMB, x, y, .52f * k * arm_grows(by, 132, .5f), flip, 0, rank, seed); break;
    case A_HOWITZER:
        if (s_arm[by].size >= 200) ad_fx_add(FX_BOMB, x, y, .95f * k * arm_grows(by, 250, .4f), flip, 0, rank, seed);
        else ad_fx_add(FX_EARTH, x, y, 1.05f * k * arm_grows(by, 105, .6f), flip, 0, rank, seed);
        break;
    default:
        if (s_arm[by].size >= 200) ad_fx_add(FX_BOMB, x, y, .85f * k * arm_grows(by, 250, .4f), flip, 0, rank, seed);
        else ad_fx_add(FX_EARTH, x, y, .68f * k * arm_grows(by, 75, .6f), flip, 0, rank, seed);
    }
}
/* A jet of burning oil. The game's flame is at the target in a dozen V-ints and gone in as many more; here it grows, stays and dies away. */
typedef struct { int on, age, rank, back; float x, y, x1, y1, size, len; } Jet;       /* back: it passes behind the tanks of its own row */
#define JET_SPEED 30.0f                         /* pixels a V-int in the front rank */
#define JET_STAYS 36
#define JET_ENDS 22
static Jet s_jet[24];
static int s_jets[2], s_runs[2];                /* this side's have begun */
static void start_runs(int s);
static int s_fired[2][OBJECTS];                 /* shots a unit has fired in this battle */

#define POSES 24                                /* 8.. = the march (tools/hd/figures.py) */
#define MARCH 8
static const Image *pose(int type, int rank, int frame)
{
    static const Image *im[UNIT_TYPES][4][POSES];
    static uint8_t asked[UNIT_TYPES][4][POSES];
    if (type < 0 || type >= UNIT_TYPES) return NULL;
    rank &= 3; frame %= POSES;
    if (!asked[type][rank][frame]) {
        char name[24];
        snprintf(name, sizeof name, "u%d_r%d_%d", type, rank, frame);
        im[type][rank][frame] = find(name);
        asked[type][rank][frame] = 1;
    }
    return im[type][rank][frame];
}

/* Vehicles seen by the field's own camera have pictures of their own for the left side, l<n>_r<rank>_<frame>, that face right: the
 * light comes from the upper left on both. NULL = none, the right side's picture is mirrored. */
static const Image *left_pose(int type, int rank, int frame)
{
    static const Image *im[UNIT_TYPES][4][6];
    static uint8_t asked[UNIT_TYPES][4][6];
    if (type < 0 || type >= UNIT_TYPES || frame > 5) return NULL;
    rank &= 3;
    if (!asked[type][rank][frame]) {
        char name[24];
        snprintf(name, sizeof name, "l%d_r%d_%d", type, rank, frame);
        im[type][rank][frame] = find(name);
        asked[type][rank][frame] = 1;
    }
    return im[type][rank][frame];
}

/* A gun with raised barrel, NULL at rest and for all that do not raise it. In a distant fight the game lays the gun in two
 * steps before it fires: animation frame 0 -> 1 -> 2 of the object ($0170BA). */
#define RAISED 3                                /* + 1, + 2 (tools/hd/raised.py) */
/* Flak in a near fight with aircraft: the original has a second picture of these units, with the guns up; 548 and 612 have none there and
 * raise them here all the same. */
static int is_flak(int type) { return (type >= 535 && type <= 553) || type == 684 || type == 612; }
static int aims_up(const Side *sd)
{
    int type = sd->type, foe = s_side[sd == &s_side[0]].type;
    return is_flak(type) && g_ram[0xCDC5] != 1 && foe >= 0 && unit_kind((unsigned)foe) == U_AIR &&
           pose(type, 0, RAISED + 2) != NULL;
}
/* A picture with raised guns whose running gear turns: the lower part comes from the driving picture, where all that stands still is the same. */
static const Image *rolling(const Image *up, const Image *drive, int step)
{
    static struct { const Image *up, *drive; Image im; } made[64];
    static int n;
    if (!step || !up || !drive || drive->w != up->w || drive->h > up->h) return up;
    for (int i = 0; i < 64; i++) if (made[i].up == up && made[i].drive == drive) return &made[i].im;
    int k = n++ & 63, low = drive->h * 2 / 5;
    uint32_t *px = malloc((size_t)up->w * (size_t)up->h * 4);
    if (!px) return up;
    memcpy(px, up->px, (size_t)up->w * (size_t)up->h * 4);
    memcpy(px + (size_t)up->w * (size_t)(up->h - low), drive->px + (size_t)up->w * (size_t)(drive->h - low), (size_t)up->w * (size_t)low * 4);
    free((void *)made[k].im.px);
    made[k].up = up; made[k].drive = drive; made[k].im = *up; made[k].im.px = px;
    return &made[k].im;
}
static const Image *raised(const Side *sd, unsigned o)
{
    int type = sd->type;
    if (aims_up(sd)) return pose(type, (int)(r16(o + 4) & 3u), RAISED + 2);
    unsigned frame = r16(o + 4) >> 2, code = r32(o);
    return (frame == 1 || frame == 2) && !(code >= 0x16880u && code < 0x16B20u) ? pose(type, (int)(r16(o + 4) & 3u), RAISED + (int)frame) : NULL;
}

/* The railway guns 630-632 are laid too, by code of their own ($016D52): +4 of the object is 1 for 90 V-ints, 2 for 10, then 3. */
static const Image *laid_whole(int type, unsigned o)
{
    unsigned step = r16(o + 4);
    return type >= 630 && type <= 632 && g_ram[0xCDC5] == 1 && r32(o) && (step == 2 || step == 3) ? pose(type, 0, RAISED + (int)step - 1) : NULL;
}
static void whole_place(const Side *sd, unsigned o, const Image *im, int *x, int *foot)
{
    *foot = sd->type == 625 ? 736 : 606;
    *x = sd->left ? 24 + im->w / 2 : 1280 - 24 - im->w / 2;
    if (im->w > 616) *x = sd->left ? 640 - im->w / 2 - 20 : 640 + im->w / 2 + 20;
    if (sd->type >= 630 && sd->type <= 632 && g_ram[0xCDC5] == 1 && !sd->left && r32(o)) *x += ((int32_t)r32(o + 0x10) >> 14) - sd->first_x;
}

/* ---- ships and the sea (ad_sea.c) ---- */
static int s_wet[2];                            /* the left, the right half of the field is water */
static uint8_t s_slot[32];                      /* what a shot's object showed last: 1 a burst, 2 water thrown up, 3 it flew */
static int side_of(int right) { return s_side[0].left == !right ? 0 : 1; }
static int ship_at(int right) { return s_side[side_of(right)].ship; }

/* Loads the ships, puts water under them and on every sea hex. Returns where a coast lies between the halves (Field). */
static int sea_start(unsigned l, unsigned r, const Image **bl, const Image **br)
{
    int ice = 0, rough = s_weather == STORM || s_weather == BLIZZARD;
    for (int h = 0; h < 2; h++) if (ad_ground_name(h ? r : l).kind == T_SEA) ice |= ad_ground_name(h ? r : l).ice;
    if (*bl == find("bg_sky")) return 0;
    ad_sea_start(rough && !ice, ice, s_weather >= RAIN ? s_weather_tint[s_weather] : NULL);
    memset(s_slot, 0, sizeof s_slot);
    const Image *open = find("bg_sea");
    s_sea_haze = open && s_weather >= RAIN ? dress(open->px[322 * open->w + 640], 640, 322, FIELD_H, 0, ad_ground_name(1), s_weather) & 0xFFFFFFu : 0;
    for (int h = 0; h < 2; h++) {
        Side *sd = &s_side[side_of(h)];
        unsigned o = object_base(side_of(h));
        Ground g = ad_ground_name(h ? r : l);
        if (sd->type >= 0 && sd->art && unit_kind((unsigned)sd->type) == U_SHIP) {
            sd->ship = ad_sea_ship(h, (unsigned)sd->type, sd->type == 679 && g_ram[o + 7] == 0x0E);      /* $0E: the submarine's picture for torpedoes */
            sd->rest = (int)(int16_t)r16(o + 0x10) - 128;           /* a distant fight begins one or two screens away */
            sd->rest = (sd->rest % 320 + 320) % 320;
        }
        s_wet[h] = sd->ship || g.kind == T_SEA;
        if (s_wet[h]) *(h ? br : bl) = ad_sea_backdrop(g.kind == T_PORT ? SEA_HARBOUR : ice ? SEA_ICE : rough ? SEA_ROUGH : SEA_FAIR);
    }
    if (!s_wet[0] && !s_wet[1]) s_sea_haze = 0;
    return s_wet[0] == s_wet[1] || !(s_side[0].ship || s_side[1].ship) ? 0 : s_wet[0] ? 1 : 2;
}

static int battle_start(void)
{
    unsigned rec[2] = { RAM_BATTLE_A, RAM_BATTLE_D };
    int kind[2];
    float mean[2];
    int bombing = ad_battle_bombing();
    for (int s = 0; s < 2; s++) {
        uint32_t u = s ? record_unit(rec[s]) : acting_unit();
        memset(&s_side[s], 0, sizeof s_side[s]);
        if (s && bombing) { s_side[s].type = -1; s_side[s].art = 1; }           /* nobody there */
        else if (!u) return 0;
        else {
            s_side[s].type = ad_gun_shown(s) ? ad_gun_shown(s) : (int)r16(u + 2);
            s_side[s].uniform = ad_army_uniform(g_ram[u + 15] & 7u);
            s_side[s].art = has_art((unsigned)s_side[s].type) && (pose(s_side[s].type, 0, 0) || pose(s_side[s].type, 0, MARCH));
        }
        kind[s] = g_ram[rec[s] + 12];
        float sum = 0;
        int n = 0;
        for (int i = 0; i < OBJECTS; i++) {
            unsigned o = object_base(s) + (unsigned)i * 0x40u;
            if (!r32(o)) continue;
            sum += (float)((int16_t)r16(o + 0x10) - 128);
            n++;
            if (s_side[s].type >= 0 && unit_kind((unsigned)s_side[s].type) == U_SHIP) break;    /* small ships leave the last objects unused, anywhere */
        }
        mean[s] = n ? sum / (float)n : -10000;
    }
    if (mean[0] < -9999 && mean[1] < -9999) return 0;
    s_side[0].left = mean[0] < -9999 ? mean[1] >= 160 : mean[1] < -9999 ? mean[0] < 160 : mean[0] < mean[1];
    s_side[1].left = !s_side[0].left;
    int l = kind[s_side[0].left ? 0 : 1], r = kind[s_side[0].left ? 1 : 0];
    uint32_t host = bombing ? acting_unit() : record_unit(rec[1]);
    unsigned place = host ? (g_ram[host] & 63u) * 7u + (g_ram[host + 1] & 63u) * 13u : 0;      /* the defender's hex */
    place = (place ^ place >> 3) & 3u;
    const Image *bl = backdrop((unsigned)l, place), *br = backdrop((unsigned)r, place);
    if (unit_kind((unsigned)s_side[0].type) == U_AIR && unit_kind((unsigned)s_side[1].type) == U_AIR) {
        bl = br = find("bg_sky");               /* aircraft among themselves: the game shows nothing but sky */
        l = r = 1;
    }
    if (!bl || !br) return 0;
    s_weather = g_ram[0xCDAA] < 6 ? g_ram[0xCDAA] : 0;
    s_sea_haze = 0;
    int coast = sea_start((unsigned)l, (unsigned)r, &bl, &br);
    Field f = { bl, br, find("fg_forest"), (unsigned)l, (unsigned)r, g_ram[RAM_SEASON] < 6 ? g_ram[RAM_SEASON] : 0, ground_edge(bl), ground_edge(br), coast };
    s_split = coast == 1 ? 1 : coast || l != r || bl != br ? 2 : 0;
    if (s_split == 2) {
        Field all = f;
        all.l = br; all.nl = all.nr; all.el = all.er; all.coast = 0;
        ad_parallel(FIELD_H, dress_row, &all);
        memcpy(s_home, s_back, sizeof s_home);
        memcpy(s_front_home, s_front, sizeof s_front_home);
    }
    if (s_split) {
        Field all = f;
        all.r = bl; all.nr = all.nl; all.er = all.el; all.coast = 0;
        ad_parallel(FIELD_H, dress_row, &all);
        memcpy(s_beyond, s_back, sizeof s_beyond);
        memcpy(s_front_over, s_front, sizeof s_front_over);
    }
    ad_parallel(FIELD_H, dress_row, &f);
    s_left_over = 0;
    memset(s_shot, 0, sizeof s_shot);
    memset(s_blast, 0, sizeof s_blast);
    memset(s_fired, 0, sizeof s_fired);
    memset(s_jet, 0, sizeof s_jet);
    s_jets[0] = s_jets[1] = s_runs[0] = s_runs[1] = 0;
    read_arm(0); read_arm(1);
    ad_fx_start(s_weather >= RAIN ? s_weather_tint[s_weather] : NULL);
    s_cam = 0; s_edge = s_wet[0] || s_wet[1] ? 334 : ground_edge(bl) > ground_edge(br) ? ground_edge(bl) : ground_edge(br); s_battles++;
    fprintf(stderr, "[ADS] HD battle: unit %d (%s) on %d, unit %d (%s) on %d\n", s_side[0].type,
            s_side[0].art ? "art" : "original", kind[0], s_side[1].type, s_side[1].art ? "art" : "original", kind[1]);
    return 1;
}

#define HIT (-3)                                /* a hit in the air, drawn by draw_hits */
#define EFFECT (-2)                             /* a hit on a whole unit, drawn by draw_whole */
#define UNIT_TILES 0x1AAu                       /* tiles of the two units; explosions, bombs and the like lie below */
#define SHOT (-4)                               /* a shot, drawn by draw_shots */

static int shot_kind(unsigned k)
{
    switch (k) {
    case 0x27: case 0x28: case 0x29: return S_BULLET;                               /* machine guns, rifles */
    case 0x2A: case 0x2B: return S_CANNON;                                          /* automatic cannon */
    case 0x2C: case 0x2D: case 0x2E: case 0x2F: case 0x31: case 0x32: return S_SHELL;    /* guns, howitzers, anti-aircraft */
    case 0x1A: case 0x1F: case 0x20: case 0x23: case 0x24: case 0x25: case 0x26: case 0x30: return S_ROCKET;
    case 0x21: case 0x22: case 0x36: case 0x38: case 0x39: case 0x3A: return S_BOMB;    /* $39 a bomber's load; also depth charges, bottles */
    case 0x33: case 0x34: case 0x35: return S_TORPEDO;
    case 0x37: return S_FLAME;
    }
    return S_NONE;
}
/* A V-1 turns from a unit into a shot of kind 0 when it dives. */
static int shot_flies(unsigned o) { return g_ram[o + 8] == 0x0D && r32(o) == 0x16480u ? S_FLYBOMB : g_ram[o + 8] == 0x0D && r32(o) >= 0x16000u && r32(o) < 0x18000u ? shot_kind(g_ram[o + 7]) : S_NONE; }
static int torpedo_swims(unsigned o) { return r32(o) == 0x1653Au; }
static float fixed(unsigned a) { return (float)(int32_t)r32(a) / 65536.0f; }

/* Does the sprite belong to a shot? Wakes of torpedoes do not count: they are drawn as foam. */
static int is_shot(const BSprite *b)
{
    for (unsigned i = 0; i < SHOTS; i++) {
        unsigned o = RAM_SHOTS + i * 0x40u;
        int what = shot_flies(o);
        if (!what || (what == S_TORPEDO && torpedo_swims(o))) continue;
        float x = fixed(o + 0x10) - 128, y = fixed(o + 0x14) - 128;
        if (x > (float)b->x - 14 && x < (float)(b->x + b->w) + 14 && y > (float)b->y - 9 && y < (float)(b->y + b->h) + 9) return 1;
    }
    return 0;
}

static void read_whole(Side *sd, int s)
{
    if (!is_whole((unsigned)sd->type)) return;
    int learn = sd->age_all++ < 4, hx = 0, hy = 0, hits = 0;
    sd->up = 0;
    if (learn) sd->first_x = (int32_t)r32(object_base(s) + 0x10) >> 14;
    for (int k = 0; k < s_bsprs; k++) {
        BSprite *b = &s_bspr[k];
        if (b->unit != -1 || (b->x + b->w / 2 < 160) != sd->left || b->x <= -40 || b->y >= 184) continue;
        int small = b->w * b->h <= 128;         /* masts and the like; later small ones are shots */
        int own = 0;
        if (g_ram[0xCDC5] == 1 && sd->left) own = b->tile >= UNIT_TILES && !is_shot(b);        /* the target comes into sight late: not learnt, known by where its tiles lie */
        else for (int i = 0; i < sd->parts && !own; i++) own = sd->part[i].tile == b->tile || (sd->part[i].x == b->x && sd->part[i].y == b->y);
        if (!own && learn && sd->parts < 40) {
            sd->part[sd->parts].x = b->x; sd->part[sd->parts].y = b->y; sd->part[sd->parts++].tile = b->tile;
            own = 1;
        }
        /* A railway gun that is laid gets other sprites for its barrel. Nobody fires back at it in a distant fight: they are its own, no hits. */
        if (!own && sd->type >= 630 && sd->type <= 632 && g_ram[0xCDC5] == 1 && !sd->left && !is_shot(b)) own = 1;
        if (own) { b->unit = s * OBJECTS; sd->up++; }
        else if (small) continue;
        else if (is_shot(b)) b->unit = SHOT;
        else { b->unit = EFFECT; hx += b->x + b->w / 2; hy += b->y + b->h / 2; hits++; }
    }
    if (sd->ship) return;
    if (hits) { sd->hit = sd->hit > 0 ? sd->hit + 1 : 1; sd->hit_x = (float)(hx * Z4) / (float)hits; sd->hit_y = (float)(hy * Z4) / (float)hits; }
    else sd->hit = 0;
}

static void read_sprites(const GVDP *v)
{
    unsigned sat = (unsigned)(v->reg[5] & 0x7Fu) << 9;
    int link = 0;
    s_bsprs = 0;
    for (int n = 0; n < 80; n++) {
        unsigned e = sat + (unsigned)link * 8u, sz = v->vram[(e + 2) & 0xFFFFu], at = v16(v, e + 4);
        BSprite *b = &s_bspr[s_bsprs++];
        b->y = (int)(v16(v, e) & 0x3FFu) - 128;
        b->x = (int)(v16(v, e + 6) & 0x1FFu) - 128;
        b->w = (int)((sz >> 2 & 3u) + 1u) * 8; b->h = (int)((sz & 3u) + 1u) * 8;
        b->tile = at & 0x7FFu; b->pal = at >> 13 & 3u; b->unit = -1;
        link = v->vram[(e + 3) & 0xFFFFu] & 0x7F;
        if (!link) break;
    }
    /* A unit's sprites stand on its object's y; the ones of an explosion or a fall do too. The units of
     * the last rank stand 32 px apart, so a sprite goes to the unit whose middle is nearest, not to the
     * first one in reach. Long barrels reach 46 px ahead when they fire. */
    /* Whether a unit is there is the game's own flag, object +8: $0F shown, 0 when its explosion is over.
     * Its sprites do not tell: where two units overlap, one of them seems to have none. */
    for (int s = 0; s < 2; s++) for (int i = 0; i < OBJECTS; i++) {
        unsigned o = object_base(s) + (unsigned)i * 0x40u;
        s_side[s].seen[i] = r32(o) && g_ram[o + 8];
    }
    for (int k = 0; k < s_bsprs; k++) {
        BSprite *b = &s_bspr[k];
        if (b->w * b->h <= 64) continue;
        int best = 1000;
        for (int s = 0; s < 2; s++) {
            if (is_whole((unsigned)s_side[s].type)) continue;
            for (int i = 0; i < OBJECTS; i++) {
                unsigned o = object_base(s) + (unsigned)i * 0x40u;
                if (!r32(o)) continue;
                int dx = b->x - ((int16_t)r16(o + 0x10) - 128), foot = b->y + b->h - ((int)r16(o + 0x14) - 128), off = abs(dx + b->w / 2);
                if (dx < -52 || dx > 32 || foot > 2 || foot < -((g_ram[o + 7] & 0x40u) ? 14 : 2)) continue;
                if (dx < -38 || dx > 24) off += 100;
                if (off < best) { best = off; b->unit = s * OBJECTS + i; }
            }
        }
    }
    for (int s = 0; s < 2; s++) read_whole(&s_side[s], s);
    int air[2] = { unit_kind((unsigned)s_side[0].type) == U_AIR && s_side[0].art, unit_kind((unsigned)s_side[1].type) == U_AIR && s_side[1].art };
    if (!air[0] && !air[1]) {
        /* shells striking the ground, and debris: larger sprites of no unit (read_whole has taken those on
         * the side of a ship or a train) */
        if (s_side[0].art && s_side[1].art)
            for (int k = 0; k < s_bsprs; k++) if (s_bspr[k].unit == -1 && s_bspr[k].w * s_bspr[k].h > 128 && s_bspr[k].y < 184) s_bspr[k].unit = is_shot(&s_bspr[k]) ? SHOT : HIT;
        return;
    }
    /* Large aircraft: tail and wing tips are sprites of their own, further away from the object. */
    for (int k = 0; k < s_bsprs; k++) {
        BSprite *b = &s_bspr[k];
        if (b->unit != -1 || b->w * b->h <= 64 || b->y >= 184) continue;
        int effect = b->tile < UNIT_TILES;
        int best = 1 << 30, cx = b->x + b->w / 2, cy = b->y + b->h / 2;
        for (int s = 0; s < 2 && !effect; s++) for (int i = 0; i < OBJECTS && air[s]; i++) {
            unsigned o = object_base(s) + (unsigned)i * 0x40u;
            if (r32(o) != 0x173C0u) continue;               /* flying */
            int dx = abs(cx - ((int16_t)r16(o + 0x10) - 128)), dy = abs(cy - ((int)r16(o + 0x14) - 128 - 8));
            if (dx < 52 && dy < 18 && dx + dy < best && !(b->w == b->h && b->pal == 2)) { best = dx + dy; b->unit = s * OBJECTS + i; }
        }
        if (b->unit == -1 && b->w * b->h > 128) b->unit = is_shot(b) ? SHOT : HIT;
    }
    /* The tip of a small aircraft's tail is a sprite of 8x8, no bigger than a tracer. */
    for (int k = 0; k < s_bsprs; k++) {
        BSprite *b = &s_bspr[k];
        if (b->unit != -1 || b->w * b->h > 64 || b->tile < UNIT_TILES || is_shot(b)) continue;
        for (int n = 0; n < s_bsprs && b->unit == -1; n++) {
            const BSprite *q = &s_bspr[n];
            if (q->unit >= 0 && air[q->unit / OBJECTS] && q->pal == b->pal && b->x >= q->x - b->w && b->x <= q->x + q->w && b->y >= q->y - 8 && b->y + b->h <= q->y + q->h + 8) b->unit = q->unit;
        }
    }
}

static void puff(const Canvas *c, float x, float y, float r, uint32_t col, unsigned a, unsigned seed)
{
    for (int j = (int)-r; j <= (int)r; j++)
        for (int i = (int)-r; i <= (int)r; i++) {
            float d = sqrtf((float)(i * i + j * j)) / r;
            float n = noise(((float)i + r * 2) * 3.2f / r, ((float)j + r * 2) * 3.2f / r, seed);
            float k = (1.15f - d) * 1.7f - (1 - n) * .95f;
            if (k > 0) blend(c, (int)x + i, (int)y + j, light(col, 200 + (unsigned)(n * 90) - (j > 0 ? 24 : 0), 200 + (unsigned)(n * 90) - (j > 0 ? 24 : 0), 200 + (unsigned)(n * 90) - (j > 0 ? 24 : 0)), (unsigned)((float)a * (k > 1 ? 1 : k)));
        }
}
static void blit_turned(const Canvas *c, const Image *im, float px, float py, int flip, float angle, float flat, unsigned alpha)
{
    /* pivot = middle of the lower edge */
    float cs = cosf(angle), sn = sinf(angle), R = (float)(im->w > im->h ? im->w : im->h) + 2;
    for (int j = (int)-R; j < (int)(R * .3f); j++)
        for (int i = (int)-R; i < (int)R; i++) {
            float J = (float)j / flat;          /* sinks to the ground as it falls */
            float u = (float)i * cs + J * sn + (float)im->w * .5f, w = -(float)i * sn + J * cs + (float)im->h;
            int x = (int)floorf(u), y = (int)floorf(w);
            if (x < 0 || y < 0 || x >= im->w || y >= im->h) continue;
            uint32_t p = im->px[y * im->w + (flip ? im->w - 1 - x : x)];
            blend(c, (int)px + i, (int)py + j, p, (p >> 24) * alpha >> 8);
        }
}

#define GALLOP 6                                /* frames of one round */
#define RUN 4
static void stand(const Canvas *c, const Image *im, int x, int foot, int flip, unsigned alpha, float s, int vehicle)
{
    if (!im) return;
    place(c, im, x - im->w / 2, foot + 2, flip, alpha, s_weather >= RAIN ? s_weather_tint[s_weather] : NULL, (int)(9 * s), vehicle);
}

/* Foot line of a whole unit, HD: the near track, the tower's base. */
/* A gun throws its carriage back: at once, and it comes home slowly. The game moves the unit by one pixel for one V-int, which nobody sees. */
#define KICK 20
static int recoil(Side *sd, int i)
{
    static int off = -1;                        /* AD_RECOIL=0: for tests that look for the unit in its place */
    if (off < 0) { const char *e = getenv("AD_RECOIL"); off = e && !atoi(e); }
    if (off) return 0;
    if (!sd->kick[i]) return 0;
    float t = (float)(sd->kick[i] - 1), a = t < 2 ? (t + 1) / 3 : 1 - (t - 2) / (KICK - 2);
    if ((sd->kick[i] += s_ticks) > KICK) sd->kick[i] = 0;
    return (int)lrintf((sd->left ? -1.0f : 1.0f) * sd->kick_by[i] * (t < 2 ? a : a * a));
}
static void draw_whole(const Canvas *c, int s)
{
    Side *sd = &s_side[s];
    unsigned o = object_base(s);
    if (sd->ship) {                             /* +4 of its first object: 1 the turrets turn, 2 they are on the enemy ($016DA4) */
        unsigned pose_ = r16(o + 4);
        if (r32(o) && g_ram[o + 8]) ad_sea_draw_ship(c, !sd->left, sd->shift, pose_ == 1 || pose_ == 2 ? (int)pose_ : 0);
        return;
    }
    const Image *im = pose(sd->type, 0, 0);
    if (!sd->art || !im) return;
    int foot, x;
    whole_place(sd, o, im, &x, &foot);
    if (!sd->up) return;
    if (g_ram[0xCDC5] == 1 && sd->left) x += s_cam - 2560;              /* two screens away until the camera is there */
    const Image *up = laid_whole(sd->type, o);
    stand(c, up ? up : im, x + recoil(sd, 0), foot, sd->left, 256, 1, up ? im->h : 1);
    if (sd->hit && (sd->hit == 1 || fabsf(sd->hit_x - sd->lit_x) + fabsf(sd->hit_y - sd->lit_y) > 56)) {
        int arm = s_arm[!s].kind;
        ad_fx_add(FX_AIR, sd->hit_x + (sd->type != 625 ? 0 : sd->left ? -58 : 58), sd->hit_y, arm == A_BULLET ? .25f : arm == A_CANNON ? .4f : arm == A_BOMB ? 1.1f * arm_grows(!s, 250, .36f) : .85f * arm_grows(!s, 88, .4f), sd->hit & 1, 0, 1, (unsigned)(s * 7 + (int)sd->hit_x));
        sd->lit_x = sd->hit_x; sd->lit_y = sd->hit_y;
    }
}

/* The men at a towed gun, those behind it or those before it; dead: V-ints since it was hit, they fall with it, 0 = alive. */
#define RELOAD 80
static void draw_crew(const Canvas *c, const Side *sd, int i, int rank, int x, int foot, int flip, float k, int back, int dead)
{
    static const Image *im[7][4][4];
    const Image *gun = pose(sd->type, 0, 0);
    static int off_ = -1;                       /* AD_CREW=0: for tests that compare the gun's picture */
    int n = -1;
    if (off_ < 0) { const char *e = getenv("AD_CREW"); off_ = e && !atoi(e); }
    if (off_) return;
    for (int j = 0; j < (int)(sizeof s_crew / sizeof *s_crew); j++) if (s_crew[j].gun == sd->type) n = j;
    if (n < 0 || !gun) return;
    for (int j = 0; j < 3; j++) {
        const CrewMan *m = &s_crew[n].man[j];
        if (m->back != back) continue;
        int p = (m->pose & 1) && sd->empty[i] > 0 ? m->pose - 1 : m->pose, u = sd->uniform % 7;
        if (!im[u][p][rank]) {
            char name[24];
            snprintf(name, sizeof name, "crew%d_%d_r%d", u, p, rank);
            if (!(im[u][p][rank] = find(name))) return;
        }
        int off = (int)((float)(m->x - 500) * (float)gun->w / 1000 * k), mx = x + (flip ? -off : off), my = foot + (int)((float)m->down * k);
        if (!dead) { stand(c, im[u][p][rank], mx, my, flip, 256, k, 0); continue; }
        float a = (float)(dead > 16 ? 16 : dead) / 16 * .42f * ((i + j) & 1 ? -1 : 1);
        if (dead < 42) blit_turned(c, im[u][p][rank], (float)mx, (float)my, flip, a, 1 - fabsf(a) * 1.38f, dead > 14 ? (unsigned)(256 - (dead - 14) * 9) : 256);
    }
}

#define STEP 8
static void draw_side(const Canvas *c, int s, int rank)
{
    static const float scale[4] = { 1, .82f, .62f, .5f };
    Side *sd = &s_side[s];
    if (!sd->art) return;
    int what = unit_kind((unsigned)sd->type), rider = what == U_RIDERS, vehicle = what != U_MEN && !rider, air = what == U_AIR;
    if (is_whole((unsigned)sd->type)) return;
    int flip = vehicle ? sd->left : !sd->left;              /* vehicles are drawn facing left, men right */
    float k = scale[rank];
    for (int i = 0; i < OBJECTS; i++) {
        unsigned o = object_base(s) + (unsigned)i * 0x40u;
        uint32_t code = r32(o);
        if (!code || (r16(o + 4) & 3u) != (unsigned)rank) continue;
        int x16 = (int32_t)r32(o + 0x10) >> 14;             /* quarter pixels = HD pixels */
        int x = x16 - 128 * Z4, foot = ((int)r16(o + 0x14) - 128) * Z4, frame = (int)(r16(o + 4) >> 2 & 7u);
        int stepped = sd->last_x[i] != x16, first = !sd->last_x[i] || abs(x16 - sd->last_x[i]) >= 200, moved = stepped;
        float cycle = 1;                                    /* HD pixels of one round of the march */
        if (vehicle) {
            if (!first) sd->travel[i] += (float)abs(x16 - sd->last_x[i]);
        } else {
            /* Men and riders step 8 pixels (less in the ranks behind) every 8th V-int and stand still
             * in between. The step is spread over those V-ints, the legs follow the way covered. */
            if (first) { sd->from[i] = sd->shown[i] = (float)x16; sd->age[i] = STEP; }
            else if (stepped) { sd->from[i] = sd->shown[i]; sd->age[i] = 0; }
            else if (sd->age[i] < STEP) sd->age[i] += s_ticks;
            float t = (float)(sd->age[i] + 1) / STEP, was = sd->shown[i];
            sd->shown[i] = t >= 1 ? (float)x16 : sd->from[i] + ((float)x16 - sd->from[i]) * t;
            sd->travel[i] += fabsf(sd->shown[i] - was);
            moved = sd->age[i] < STEP;
            x = (int)lrintf(sd->shown[i]) - 128 * Z4;
            cycle = fabsf((float)(int32_t)r32(o + 0x18)) / 16384.0f;
            if (cycle < 4) cycle = 32 * k;
            cycle *= rider ? 4 : 3;
        }
        sd->last_x[i] = x16;
        x += (int)((vehicle ? (sd->left ? 20 : -20) : (sd->left ? 8 : -8)) * k);
        int blown = code >= 0x16880u && code < (air ? 0x16A80u : 0x16950u), falls = !air && ((g_ram[o + 7] & 0x40u) || (code >= 0x16A80u && code < 0x16B20u));
        if (!sd->seen[i]) { if (blown || falls) sd->dying[i] = 1000; continue; }
        if (sd->dying[i] >= 1000) continue;
        unsigned seed = (unsigned)(s * 16 + i);
        const Image *rest = pose(sd->type, rank, 0);
        if (blown || falls) {
            int t = sd->dying[i]++;
            if (blown && vehicle) {
                const Image *up = sd->laid[i];
                const Image *own = sd->left && vehicle && !up ? left_pose(sd->type, rank, 0) : NULL;
                if (sd->left && up && aims_up(sd) && left_pose(sd->type, rank, RAISED + 2)) own = up = left_pose(sd->type, rank, RAISED + 2);
                if (!t) {                       /* the fire is as large as what burns, and as what set it on fire */
                    int by = !s, arm = s_arm[by].kind, gun = what == U_GUN || what == U_FIXED;
                    unsigned n = seed * 7u + (unsigned)s_battles;
                    float big = rest ? (float)rest->w / k / (air ? 210 : 155) : 1, hard = arm == A_BULLET ? .74f : arm == A_CANNON ? .84f : arm == A_BOMB || s_arm[by].size >= 150 ? 1.15f : 1;
                    big = big < .72f ? .72f : big > 1.25f ? 1.25f : big;
                    if (air) ad_fx_add(FX_AIR, (float)x, (float)foot - 22 * k, .92f * k * big * hard, i & 1, 0, rank, n);
                    else if (gun) {             /* nothing in it burns but its rounds */
                        if (arm == A_BULLET || arm == A_CANNON || arm == A_FLAME || arm == A_BOTTLE) ad_fx_add(FX_EARTH, (float)x, (float)foot, .6f * k, i & 1, 0, rank, n);
                        else ground_burst(by, (float)x, (float)foot, k * (what == U_FIXED ? 1.4f : 1.15f), rank, n);
                        ad_fx_add(FX_TANK, (float)x, (float)foot, .46f * k * hard, i & 1, 0, rank, n + 1);
                    } else ad_fx_add(FX_TANK, (float)x, (float)foot, k * big * hard, i & 1, 0, rank, n);
                }
                unsigned left_ = air ? t < 3 ? 256 : t < 9 ? (unsigned)(256 - (t - 2) * 42) : 0 : t < 6 ? 256 : (unsigned)(256 - (t - 5) * 24);
                if (t < 16 && air && rest) blit(c, rest, x - rest->w / 2, foot - (int)(26 * k) - rest->h / 2 + t / 2, flip, left_, s_weather >= RAIN ? s_weather_tint[s_weather] : NULL);
                else if (t < 16 && !air) stand(c, up ? up : own ? own : rest, x, foot, own ? 0 : flip, left_, k, up && rest ? rest->h : vehicle);
                if (!air) { draw_crew(c, sd, i, rank, x, foot, flip, k, 1, t + 1); draw_crew(c, sd, i, rank, x, foot, flip, k, 0, t + 1); }
            } else {
                if (!t && s_arm[!s].kind != A_BULLET && s_arm[!s].kind != A_CANNON) ground_burst(!s, (float)x, (float)foot, .9f * k, rank, seed * 5u + (unsigned)s_battles);
                /* where they are: the man who stands sinks down, the one who lies stays there */
                float a = (float)(t > 16 ? 16 : t) / 16;
                unsigned al = t > 22 ? (unsigned)(t > 50 ? 0 : 256 - (t - 22) * 9) : 256;
                int f = sd->left ? 1 : -1, marched = !rider && sd->age[i] < STEP;
                const Image *im = pose(sd->type, rank, rider ? 6 : marched ? MARCH : 4), *lies = rider ? NULL : pose(sd->type, rank, marched ? MARCH + 1 : 5);
                if (im) blit_turned(c, im, (float)x - (rider ? 0 : (float)f * 20 * k), (float)foot, flip, flip ? -a * .42f : a * .42f, 1 - a * .62f, al);
                if (lies && marched) blit_turned(c, lies, (float)x + (float)f * 22 * k, (float)foot + 2, flip, flip ? a * .38f : -a * .38f, 1 - a * .62f, al);
                else if (lies && al) stand(c, lies, x + (int)((float)f * 30 * k), foot, flip, al, k, vehicle);
                if (t < 22) puff(c, (float)x, (float)foot - 3 * k, (12 + (float)t * .6f) * k, 0x9A8A68u, (unsigned)(90 - t * 4), seed);
            }
            continue;
        }
        if (air) {
            const Image *im = pose(sd->type, rank, 0);
            float sway = sinf((float)(sd->travel[i] * .004f) + (float)i * 1.7f) * 5 * k;
            if (im) blit(c, im, x - im->w / 2, foot - (int)(26 * k) - im->h / 2 + (int)lrintf(sway), flip, 256, s_weather >= RAIN ? s_weather_tint[s_weather] : NULL);
        } else if (vehicle) {
            const Image *up = raised(sd, o);
            sd->laid[i] = up;
            int step_ = moved && pose(sd->type, rank, 1) ? (int)(sd->travel[i] / 5) & 3 : 0;
            const Image *own = sd->left && !up ? left_pose(sd->type, rank, step_) : NULL;
            if (up && aims_up(sd)) {            /* they come with their guns up, as in the original */
                if (sd->left && left_pose(sd->type, rank, RAISED + 2)) own = up = rolling(left_pose(sd->type, rank, RAISED + 2), left_pose(sd->type, rank, step_), step_);
                else up = rolling(up, pose(sd->type, rank, step_), step_);
            }
            if (sd->empty[i] > 0) sd->empty[i] -= s_ticks;
            x += recoil(sd, i);
            draw_crew(c, sd, i, rank, x, foot, flip, k, 1, 0);
            stand(c, up ? up : own ? own : pose(sd->type, rank, step_), x, foot, own ? 0 : flip, 256, k, up && rest ? rest->h : vehicle);
            draw_crew(c, sd, i, rank, x, foot, flip, k, 0, 0);
        } else if (rider) {
            stand(c, pose(sd->type, rank, moved ? MARCH + ((int)(sd->travel[i] / cycle * GALLOP) + i * 5) % GALLOP : frame >= 3 ? 7 : 6), x, foot, flip, 256, k, vehicle);
        } else {
            /* one object is a pair: a man standing and one in front of him */
            int f = sd->left ? 1 : -1, step = (int)(sd->travel[i] / cycle * RUN) + i;
            stand(c, pose(sd->type, rank, moved ? MARCH + step % RUN : 4), x - (int)((float)f * 20 * k), foot, flip, 256, k, vehicle);
            stand(c, pose(sd->type, rank, moved ? MARCH + (step + 1) % RUN : 5), x + (int)((float)f * (moved ? 22 : 30) * k), foot + (moved ? 2 : 0), flip, 256, k, vehicle);
        }
    }
}

/* White small sprites are water thrown up and the wakes of torpedoes; coloured ones are shots. */
static int is_foam(const GVDP *v, const BSprite *b)
{
    unsigned sum[3] = { 0, 0, 0 }, n = 0;
    for (unsigned i = 0; i < 64; i++) {
        unsigned q = v->vram[(b->tile * 32u + (i >> 1)) & 0xFFFFu], nib = (i & 1) ? q & 15u : q >> 4;
        if (!nib) continue;
        unsigned w = v->cram[b->pal * 16u + nib];
        for (unsigned k = 0; k < 3; k++) sum[k] += w >> (1 + 4 * k) & 7u;
        n++;
    }
    return n && sum[2] * 10 >= sum[0] * 8 && sum[0] >= n * 3;
}

static const float s_rank_size[4] = { 1, .82f, .62f, .5f };
/* Hits in the air and shells on the ground: the game's burst is a sprite that stays for some frames; its age gives the stage. */
static void draw_hits(const Canvas *c)
{
    int flying = (unit_kind((unsigned)s_side[0].type) == U_AIR) + (unit_kind((unsigned)s_side[1].type) == U_AIR);
    static struct { float x, y; int age, idle; } hit[16];
    for (int i = 0; i < 16; i++) hit[i].idle++;
    for (int k = 0; k < s_bsprs; k++) {
        const BSprite *b = &s_bspr[k];
        if (b->unit != HIT) continue;
        if (b->x + b->w / 2 < -8 || b->x + b->w / 2 > 328) continue;      /* guns that the camera leaves behind come round at the other side */
        int ground = !flying || (flying == 1 && b->y + b->h > 84);         /* below the horizon: bombs, not flak */
        if (ground && s_cam < 1280 && ship_at(b->x + b->w / 2 >= 160)) continue;           /* sea_hits; the camera may have left the ship */
        if (!flying && b->y + b->h < 76) continue;                         /* objects not in use wait at the upper edge and burst there */
        float x = ((float)b->x + (float)b->w * .5f) * Z4, y = ((float)b->y + (float)b->h * (ground ? 1 : .5f)) * Z4;
        int at = -1, free_ = 0;
        for (int i = 0; i < 16; i++) {
            if (hit[i].idle <= 2 && fabsf(hit[i].x - x) + fabsf(hit[i].y - y) < 90) { at = i; break; }
            if (hit[i].idle > hit[free_].idle) free_ = i;
        }
        int fresh = at < 0;
        if (at < 0) { at = free_; hit[at].age = 0; }
        else if (hit[at].idle == 0) continue;               /* second sprite of the same burst */
        hit[at].x = x; hit[at].y = y; hit[at].idle = 0; hit[at].age++;
        if (!fresh) continue;
        unsigned seed = (unsigned)((int)x * 3 + at + s_battles);
        int by = flying == 1 ? (ground ? unit_kind((unsigned)s_side[0].type) != U_AIR : unit_kind((unsigned)s_side[0].type) == U_AIR) : !side_of(x >= 640);        /* whose shot it is */
        if (!ground) {                          /* flak bursts by its bore; of bullets nothing is seen but a spark */
            int light_ = s_arm[by].kind == A_BULLET || s_arm[by].kind == A_CANNON;
            ad_fx_add(FX_AIR, x, y, light_ ? .16f : .5f * arm_grows(by, 88, .5f), at & 1, 0, 0, seed);
            continue;
        }
        int rank = y > 646 ? 0 : y > 531 ? 1 : y > 446 ? 2 : 3;
        ground_burst(by, x, y, s_rank_size[rank], rank, seed);
    }
}

/* The mouth of a raised barrel in its picture, which faces left: the foremost columns that the resting picture leaves empty. */
static int mouth(const Image *im, const Image *rest, float *x, float *y)
{
    int n = 0, sum = 0, first = -1;
    for (int i = 0; i < im->w && (first < 0 || i < first + 4); i++)
        for (int j = 0; j < im->h; j++) {
            int q = j - (im->h - rest->h);
            if (im->px[j * im->w + i] >> 24 <= 140 || (q >= 0 && i < rest->w && rest->px[q * rest->w + i] >> 24 > 40)) continue;
            if (first < 0) first = i;
            sum += j; n++;
        }
    if (!n) return 0;
    *x = (float)first; *y = (float)sum / (float)n;
    return 1;
}
/* Where unit i of a side fires from, HD; f = 1 to the right. */
static void muzzle(const Side *sd, int s, int i, int what, float *mx, float *my)
{
    unsigned o = object_base(s) + (unsigned)i * 0x40u;
    int whole = is_whole((unsigned)sd->type) && !sd->ship, rank = whole ? 0 : (int)(r16(o + 4) & 3u), kind = unit_kind((unsigned)sd->type), rider = kind == U_RIDERS, vehicle = kind != U_MEN && !rider;
    const Image *im = pose(sd->type, rank, vehicle ? 0 : rider ? 7 : 4);
    float k = s_rank_size[rank], f = sd->left ? 1.0f : -1.0f, w = im ? (float)im->w : 60, h = im ? (float)im->h : 50, ahead, up;
    if (kind == U_AIR) {
        ahead = what == S_BULLET || what == S_CANNON ? .42f * w : 0;
        up = 26 * k - (what == S_BULLET || what == S_CANNON ? 4 * k : h * .34f);     /* bombs and rockets hang under the wing */
    } else {
        ahead = !vehicle ? (rider ? 8 * k + .293f * w : -12 * k + .5f * w) : what == S_ROCKET ? .12f * w : what == S_BULLET ? .3f * w : .5f * w + 12 * k;
        up = h * (!vehicle ? (rider ? .62f : .85f) : what == S_ROCKET ? .9f : kind == U_GUN ? .8f : .74f);
        const Image *high = vehicle && (what == S_SHELL || aims_up(sd)) ? whole ? laid_whole(sd->type, o) : raised(sd, o) : NULL;
        float x, y;
        if (high && im && mouth(high, im, &x, &y)) {
            ahead = .5f * w - x + 20 * k;       /* draw_side sets vehicles 20 ahead, stand 2 lower */
            up = (float)high->h - y - 2;
        } else if (!high && vehicle && im && is_flak(sd->type) && (what == S_SHELL || what == S_BULLET || what == S_CANNON)) {
            const Image *laid = pose(sd->type, rank, RAISED + 2);
            if (laid && mouth(im, laid, &x, &y)) {              /* the level barrel: what the picture with raised guns has not */
                ahead = .5f * w - x + 20 * k;
                up = (float)im->h - y - 2;
            }
            if (laid && ahead < .2f * w && mouth(laid, im, &x, &y)) {       /* hidden behind the sides (M15): it fires over the cab */
                ahead = .5f * w - x + 20 * k;
                up = .86f * h;
            }
        }
    }
    if (whole && im) {                          /* one picture for the whole side, set by draw_whole */
        int x, foot;
        whole_place(sd, o, im, &x, &foot);
        *mx = (float)x + f * (ahead - 20 * k);
        *my = (float)foot - up;
        return;
    }
    *mx = (fixed(o + 0x10) - 128) * Z4 + f * ahead;
    *my = ((float)(int)r16(o + 0x14) - 128) * Z4 - up;
}

static void fire(int what, float x, float y, float f, float vx, float vy, float size)
{
    int at = 0;
    for (int i = 0; i < 64; i++) { if (!s_blast[i].what) { at = i; break; } if (s_blast[i].age > s_blast[at].age) at = i; }
    s_blast[at] = (Blast){ what, 0, x, y, f, vx, vy, size };
}

/* Calibre of a ship's guns against 120 mm. */
static float calibre(int s) { return s_arm[s].kind == A_GUN || s_arm[s].kind == A_HOWITZER ? s_arm[s].size / 120 : 1; }
static int distant(void) { return g_ram[0xCDC5] == 1; }

/* The place on a ship a shot comes from; every round has a barrel of its own. */
static SeaPoint ship_gun(int s, int what)
{
    int right = !s_side[s].left, list = what == S_SHELL ? calibre(s) < 1.2f && s_side[s].type >= 672 && s_side[s].type <= 676 ? SEA_SECOND : SEA_MAIN : what == S_TORPEDO || what == S_ROCKET || what == S_BOMB ? SEA_TUBES : SEA_LIGHT;
    if (!ad_sea_points(right, list)) list = ad_sea_points(right, SEA_SECOND) ? SEA_SECOND : ad_sea_points(right, SEA_LIGHT) ? SEA_LIGHT : SEA_HITS;
    return ad_sea_point(right, list, s_fired[s][list]++);
}
/* Is object b of side s a place on the unit? Small ships use only the first few of the ten, the rest lie at the upper edge. */
static int in_use(int s, unsigned b) { return r32(b) && g_ram[b + 8] && (!s_side[s].ship || fixed(b + 0x14) - 128 > 40); }
/* The object of a side that a shot at (x, y) hits when it goes on as now, -1 = none; game pixels. */
static int will_hit(int s, float x, float y, float vx, float vy)
{
    int hit = -1;
    float best = 3.2f;
    for (int n = 0; n < OBJECTS; n++) {
        unsigned o = object_base(s) + (unsigned)n * 0x40u;
        if (!in_use(s, o)) continue;
        float tx = fixed(o + 0x10) - 128, ty = fixed(o + 0x14) - 128, t = (tx - x) / vx;
        if (t > 0 && fabsf(y + vy * t - ty) < best) { best = fabsf(y + vy * t - ty); hit = n; }
    }
    return hit;
}
static float shore_of(int right, float x)       /* row of a ship's water line nearest to column x */
{
    float best = 1e9f, y = 600;
    for (int i = 0; i < ad_sea_points(right, SEA_LINE); i++) {
        SeaPoint p = ad_sea_point(right, SEA_LINE, i);
        if (fabsf(p.x - x) < best) { best = fabsf(p.x - x); y = p.y; }
    }
    return y;
}
/* The attacker's shots lie in the slots 0-19, the defender's from 20 on. A big ship fires more rounds than a small one has places to be
 * hit: those fly to an unused object at the upper edge, some of them backwards. They are not shown. */
#define DEFENDERS_SHOTS 20u
/* From here on the shot goes straight to where its object will strike, or past the ship. */
static void aim(Shot *q)
{
    int s = q->side, e = !s, right = !s_side[e].left, torpedo = q->what == S_TORPEDO;
    float gx = q->x / Z4, gy = q->y / Z4, vx = q->vx / Z4, vy = q->vy / Z4, mean = 0;
    if (distant() || fabsf(vx) < 1 || !(s_side[s].ship || s_side[e].ship)) return;
    if (s_side[e].ship && (vx > 0) != right) { q->aimed = LOST; return; }
    int hit = will_hit(e, gx, gy, vx, vy), n = 0;
    for (int i = 0; i < OBJECTS; i++) {
        unsigned b = object_base(e) + (unsigned)i * 0x40u;
        if (in_use(e, b)) { mean += fixed(b + 0x10) - 128; n++; }
    }
    if (!n) return;
    mean = hit >= 0 ? fixed(object_base(e) + (unsigned)hit * 0x40u + 0x10) - 128 : mean / (float)n;
    if (fabsf(mean - gx) < 24) return;
    q->gun = gx; q->goal = mean;
    q->sx = q->x + q->ox; q->sy = q->y + q->oy;
    q->ex = mean * Z4; q->ey = (gy + vy * (mean - gx) / vx) * Z4;
    if (s_side[e].ship) {
        SeaPoint p = ad_sea_point(right, SEA_HITS, hit < 0 ? 0 : hit), stem = ad_sea_point(right, SEA_LINE, 0), stern = ad_sea_point(right, SEA_LINE, 23);
        if (hit >= 0) { q->ex = p.x; q->ey = torpedo ? shore_of(right, p.x) : p.y; }
        else if (torpedo) q->ey = vy > 0 ? stem.y + 34 : stern.y - 12;      /* past the bow or the stern */
        else if (q->ey > stem.y) q->ey = stem.y + 10;
    }
    if (torpedo && q->sy < 380) return;
    q->aimed = 1;
}

/* Bursts on ships and water thrown up: their objects tell when and where ($0168B6-$01692E, $0167D8). */
static void sea_hits(void)
{
    for (unsigned i = 0; i < SHOTS; i++) {
        unsigned o = RAM_SHOTS + i * 0x40u, on = g_ram[o + 8] == 0x0D;
        uint32_t code = r32(o);
        uint8_t now = !on ? 0 : code >= 0x168B6u && code <= 0x1692Eu ? 1 : code == 0x167D8u ? 2 : shot_flies(o) == S_SHELL ? 3 : 0, was = s_slot[i];
        s_slot[i] = now;
        if (now == was || (!now && was != 3) || now == 3) continue;
        float x = fixed(o + 0x10) - 128, y = fixed(o + 0x14) - 128;
        int s = i < DEFENDERS_SHOTS, right = !s_side[s].left;
        if (!s_side[s].ship || y < 40) continue;
        int place = 0;
        float best = 1e9f, power = 1;
        switch (s_arm[!s].kind) {
        case A_BULLET: power = .06f; break;
        case A_CANNON: power = .16f; break;
        case A_BOMB: power = 1.9f * arm_grows(!s, 250, .8f); break;
        case A_ROCKET: case A_FAUST: power = .9f; break;
        case A_TORPEDO: case A_DEPTH: power = 1.6f; break;
        default: power = s_arm[!s].size / 120;
        }
        for (int n = 0; n < OBJECTS; n++) {
            unsigned b = object_base(s) + (unsigned)n * 0x40u;
            if (!in_use(s, b)) continue;
            float d = fabsf(fixed(b + 0x10) - 128 - x) + fabsf(fixed(b + 0x14) - 128 - y);
            if (d < best) { best = d; place = n; }
        }
        if (now == 1) { ad_sea_burst(right, place, power); continue; }
        if (now == 2 && g_ram[o + 7] == 4) {                                /* a torpedo has struck */
            SeaPoint p = ad_sea_point(right, SEA_HITS, place);
            ad_sea_column(right, p.x, shore_of(right, p.x) + 4, .135f * p.k, 0);
            continue;
        }
        float X = x * Z4 - (float)s_side[s].shift, Y = y * Z4;
        if (now != 2 && (x < 6 || x > 314)) continue;                       /* a round that missed is off the field */
        if (Y < 420) Y = 420;
        if (Y > 716) Y = 716;
        ad_sea_column(right, X, Y, (Y - 330) * .0021f * powf(power, .25f) * (now == 2 ? 1.15f : 1), Y < shore_of(right, X));
    }
}

static void read_shots(void)
{
    static uint32_t told[8];
    for (unsigned i = 0; i < SHOTS; i++) {
        unsigned o = RAM_SHOTS + i * 0x40u, k = g_ram[o + 7];
        if (g_ram[o + 8] != 0x0D || r32(o) < 0x16000u || r32(o) >= 0x16600u || shot_flies(o) || (told[k >> 5] >> (k & 31) & 1u)) continue;
        told[k >> 5] |= 1u << (k & 31);
        fprintf(stderr, "[ADS] HD battle: original sprite of an unknown shot, kind %02X\n", k);
    }
    float pan = 0;                              /* the camera follows shots in a curve: what stays behind moves off */
    int start = 0;
    for (int i = 0; i < 64; i++) if (s_blast[i].what && (s_blast[i].age += s_ticks) > 64) s_blast[i].what = S_NONE;
    for (unsigned i = 0; i < SHOTS; i++) {
        unsigned o = RAM_SHOTS + i * 0x40u;
        Shot *q = &s_shot[i];
        int what = shot_flies(o);
        float x = (fixed(o + 0x10) - 128) * Z4, y = (fixed(o + 0x14) - 128) * Z4;
        if (!what) { q->what = S_NONE; continue; }
        if (q->what != what || fabsf(x - q->x) > 260 || fabsf(y - q->y) > 260) {
            memset(q, 0, sizeof *q);
            q->what = what;
            q->vx = fixed(o + 0x18) * Z4; q->vy = fixed(o + 0x1C) * Z4;
            q->side = s_side[0].left == (q->vx > 0) ? 0 : 1;            /* it flies away from its own side */
            if (s_side[0].ship || s_side[1].ship) q->side = i >= DEFENDERS_SHOTS;
            if ((what == S_BULLET || what == S_CANNON) && !s_runs[q->side] && unit_kind((unsigned)s_side[q->side].type) == U_AIR && unit_kind((unsigned)s_side[!q->side].type) != U_AIR &&
                !s_side[!q->side].ship) { s_runs[q->side] = 1; start = q->side + 1; }
            if (s_arm[q->side].kind == A_NONE) s_arm[q->side].kind = what == S_BULLET ? A_BULLET : what == S_CANNON ? A_CANNON : what == S_BOMB ? A_BOMB : what == S_ROCKET ? A_ROCKET : what == S_FLAME ? A_FLAME : what == S_TORPEDO ? A_TORPEDO : A_GUN;
            if (s_arm[q->side].kind == A_BOMB && s_arm[q->side].size == 75) s_arm[q->side].size = 250;
            const Side *sd = &s_side[q->side];
            int from = -1;
            float best = 1e9f, f = q->vx > 0 ? 1.0f : -1.0f;
            q->size = 1;
            q->rank = 0;
            if (sd->art && !is_whole((unsigned)sd->type))
                for (int n = 0; n < OBJECTS; n++) {
                    if (!sd->seen[n]) continue;
                    float mx, my;
                    muzzle(sd, q->side, n, what, &mx, &my);
                    float d = fabsf(mx - x) + 2 * fabsf(my - y) + (what == S_SHELL ? 70 * (float)s_fired[q->side][n] : 0);    /* one gun, one round */
                    if (d < best) { best = d; from = n; q->ox = mx - x; q->oy = my - y; q->rank = (int)(r16(object_base(q->side) + (unsigned)n * 0x40u + 4) & 3u); }
                }
            if (sd->ship) {
                SeaPoint p = ship_gun(q->side, what);
                float far_ = distant() ? .3f : 0, len = sqrtf(1 + far_ * far_);
                q->ox = p.x + (float)sd->shift - x; q->oy = p.y - y;
                q->size = what == S_SHELL ? .55f + .13f * calibre(q->side) : what == S_BOMB ? .55f : .85f;
                q->fresh = 1;
                if (what == S_SHELL) ad_sea_gun(!sd->left, p.x, p.y, f / len, -far_ / len, p.k, calibre(q->side));
                else if (what == S_BULLET || what == S_CANNON || what == S_ROCKET) fire(what, x + q->ox, y + q->oy, f, q->vx, q->vy, .7f);
                goto known;
            }
            if (sd->art && !sd->ship && sd->type >= 630 && sd->type <= 632 && distant()) {
                float mx, my;
                muzzle(sd, q->side, 0, what, &mx, &my);
                q->ox = mx - x; q->oy = my - y;
                best = 0; from = 0;
            }
            if (best > 230) q->ox = q->oy = 0;
            else if (from >= 0) { s_fired[q->side][from]++; s_side[q->side].empty[from] = RELOAD; }
            q->size = is_whole((unsigned)sd->type) ? 1.1f : s_rank_size[q->rank];
            q->fresh = 1;
            if (what == S_SHELL || what == S_ROCKET) {
                int raised_ = distant() && from >= 0;
                float tilt = raised_ ? atanf(q->vy / (fabsf(q->vx) + .01f)) * f : 0;
                int arm = s_arm[q->side].kind;
                float loud = arm == A_FAUST ? .34f : arm == A_ROCKET ? .8f * arm_grows(q->side, 132, .4f) : arm_grows(q->side, 88, .6f);
                loud = loud < .4f ? .4f : loud > 2.2f ? 2.2f : loud;
                if (arm != A_FAUST || s_arm[q->side].size != 83)                        /* a PIAT is a spring */
                    ad_fx_add(FX_MUZZLE, x + q->ox, y + q->oy, q->size * loud, what == S_ROCKET ? f < 0 : f > 0, tilt, q->rank, i + (unsigned)s_battles);
                if (what == S_SHELL && from >= 0) {
                    float kick = (unit_kind((unsigned)sd->type) == U_GUN ? 6.5f : unit_kind((unsigned)sd->type) == U_FIXED ? 0 : 10) * arm_grows(q->side, 88, .5f);
                    s_side[q->side].kick[from] = 1; s_side[q->side].kick_by[from] = (kick > 17 ? 17 : kick) * q->size;
                }
            } else if (what != S_BOMB && what != S_TORPEDO && what != S_FLYBOMB) fire(what, x + q->ox, y + q->oy, f, q->vx, q->vy, q->size * (what == S_CANNON ? .8f * arm_grows(q->side, 20, .5f) : 1));
        known:;
        }
        float slip = q->fresh || !distant() ? 0 : x - q->x - q->vx * (float)s_ticks;       /* only there the camera moves */
        if (fabsf(slip) > 2) { pan = slip; for (int n = 0; n < q->n; n++) q->tx[n] += slip; }
        q->fresh = 0;
        q->x = x; q->y = y;
        q->vx = fixed(o + 0x18) * Z4; q->vy = fixed(o + 0x1C) * Z4;
        float t = (float)q->age / 12, k = t < 1 ? 1 - t : 0;            /* from our muzzle into the game's path */
        for (int n = 27; n > 0; n--) { q->tx[n] = q->tx[n - 1]; q->ty[n] = q->ty[n - 1]; }
        q->tx[0] = x + q->ox * k; q->ty[0] = y + q->oy * k;
        if (!q->aimed && !q->age && what != S_TORPEDO && what != S_BOMB && what != S_FLYBOMB) aim(q);
        if (what == S_TORPEDO && torpedo_swims(o) && !q->aimed) {       /* its track begins where it goes under */
            float ox = q->ox, oy = q->oy;
            q->ox *= k; q->oy *= k; q->n = 0;
            aim(q);
            if (!q->aimed) { q->aimed = -1; q->ox = ox; q->oy = oy; }
        }
        if (q->aimed > 0) {
            float p = (x / Z4 - q->gun) / (q->goal - q->gun);
            if (p > 1) q->ty[0] = q->ey + (q->ey - q->sy) * (p - 1) * (what == S_TORPEDO ? .25f : 1);
            else q->ty[0] = q->sy + (q->ey - q->sy) * p;
            q->tx[0] = q->sx + (q->ex - q->sx) * p;
        }
        if (q->n < 28) q->n++;
        q->age += s_ticks;
    }
    for (int i = 0; i < 64; i++) if (s_blast[i].age) s_blast[i].x += pan;
    if (start) start_runs(start - 1);
}

static void haze(const Canvas *c, float x, float y, float r, uint32_t col, unsigned a)
{
    for (int j = (int)-r; j <= (int)r; j++) for (int i = (int)-r; i <= (int)r; i++) {
        float d = (float)(i * i + j * j) / (r * r);
        if (d < 1) blend(c, (int)x + i, (int)y + j, col, (unsigned)((float)a * (1 - d) * (1 - d)));
    }
}
/* A glowing streak, (x, y) its head, (cs, sn) where it flies. */
static void streak(const Canvas *c, float x, float y, float cs, float sn, float len, float r, uint32_t col, unsigned alpha)
{
    int R = (int)(len + r) + 2;
    for (int j = -R; j <= R; j++) for (int i = -R; i <= R; i++) {
        float u = (float)i * cs + (float)j * sn, v = (float)j * cs - (float)i * sn;
        if (u > r || u < -len) continue;
        float w = u > 0 ? r - u : r * (1 + u / len), d = w > .2f ? fabsf(v) / w : 9;
        if (d < 1) blend(c, (int)x + i, (int)y + j, col, (unsigned)((float)alpha * (1 - d * d) * (u > 0 ? 1 : 1 + .5f * u / len)));
    }
}
/* A solid body flying along (cs, sn), (x, y) its middle: bomb, torpedo, rocket. */
static void missile(const Canvas *c, float x, float y, float cs, float sn, float len, float r, uint32_t col, int fins)
{
    int R = (int)(len * .5f + r) + 3;
    for (int j = -R; j <= R; j++) for (int i = -R; i <= R; i++) {
        float u = ((float)i * cs + (float)j * sn) / (len * .5f), v = (float)j * cs - (float)i * sn, up = cs >= 0 ? v : -v;
        if (u > 1 || u < -1) continue;
        float w = u > .35f ? r * sqrtf(1 - (u - .35f) * (u - .35f) / .4225f) : u > -.45f ? r : r * (1 - (-.45f - u) * 1.35f);
        if (fins && u < -.62f) w = r * 1.35f;
        if (fabsf(v) > w + .7f) continue;
        unsigned l = (unsigned)(250 - 95 * (up / (r + .5f)));
        if (fins && u < -.62f && fabsf(v) > r * .35f) l = l * 3 / 4;
        blend(c, (int)x + i, (int)y + j, fabsf(v) > w - .8f || u > .97f || u < -.95f ? 0x15171Au : light(col, l, l, l) & 0xFFFFFFu, 250);
    }
}

/* What an aircraft drops, by whose aircraft it is and what it carries; len: metres. */
static const Image *bomb_of(int type, int uniform, float *len)
{
    static const Image *im[4];
    static const char *const name[4] = { "ord_sc250", "ord_gp500", "ord_an64", "ord_fab250" };
    static const float length[4] = { 1.64f, 1.50f, 1.51f, 1.50f };
    int k = uniform == 1 ? 1 : uniform == 2 ? 2 : uniform == 3 ? 3 : 0;
    float big = 1;
    if (type == 133 || type == 173) big = .62f;
    else if (type == 192 || type == 148 || type == 189) big = .78f;
    else if (type == 93 || (type >= 135 && type <= 138) || type == 186 || type == 143 || type == 144 || type == 147 || type == 183 || (type >= 156 && type <= 166) || type == 190) big = 1.22f;
    if ((type >= 139 && type <= 147) || type == 94 || type == 167 || type == 168 || type == 171 || (type >= 177 && type <= 183 && type != 180) || type == 192) k = 1;
    else if ((type >= 158 && type <= 166) || type == 190) k = 2;
    else if ((type >= 148 && type <= 157) || type == 189) k = 3;
    else if (type == 93 || (type >= 132 && type <= 138) || (type >= 172 && type <= 176) || type == 180 || (type >= 184 && type <= 188)) k = 0;
    *len = length[k] * big;
    if (!im[k]) im[k] = find(name[k]);
    return im[k];
}
#define METRE 23.5f                             /* HD pixels in the front rank */

static void draw_blasts(const Canvas *c)
{
    for (int n = 0; n < 64; n++) {
        const Blast *b = &s_blast[n];
        if (!b->what) continue;
        float s = b->size, v = sqrtf(b->vx * b->vx + b->vy * b->vy) + .001f, cs = b->vx / v, sn = b->vy / v, a = (float)b->age;
        unsigned seed = (unsigned)n * 13u + 7u;
        if (b->what == S_BULLET || b->what == S_CANNON) {
            float k = s * (b->what == S_CANNON ? 1.25f : .8f);
            if (b->age > 3) continue;
            streak(c, b->x + cs * 20 * k, b->y + sn * 20 * k, cs, sn, 24 * k, 8 * k, 0xFF9A2Au, 150);
            streak(c, b->x + cs * 14 * k, b->y + sn * 14 * k, cs, sn, 16 * k, 5 * k, 0xFFF0B0u, 256);
        }
    }
}

/* One for every flame-thrower of the side, level, at the enemy in front of it: the game's own flames cross from row to row. */
static void start_jets(int s)
{
    const Side *sd = &s_side[s], *foe = &s_side[!s];
    float f = sd->left ? 1.0f : -1.0f;
    for (int n = 0, at = 0; n < OBJECTS && at < 24; n++) {
        unsigned o = object_base(s) + (unsigned)n * 0x40u;
        if (!r32(o) || !sd->seen[n] || sd->dying[n]) continue;
        while (at < 24 && s_jet[at].on) at++;
        if (at == 24) return;
        int rank = is_whole((unsigned)sd->type) ? 0 : (int)(r16(o + 4) & 3u);
        float k = s_rank_size[rank], mx, my, way = 660 * k, own = fixed(o + 0x10);
        int behind = 0, after = 0;              /* friends before him, and behind */
        for (int e = 0; e < OBJECTS; e++) {
            unsigned b = object_base(s) + (unsigned)e * 0x40u;
            if (e != n && r32(b) && sd->seen[e] && !sd->dying[e] && (r16(b + 4) & 3u) == (unsigned)rank && fabsf(fixed(b + 0x10) - own) > 8) { if ((fixed(b + 0x10) - own) * f > 0) behind++; else after++; }
        }
        muzzle(sd, s, n, S_FLAME, &mx, &my);
        const Image *im = pose(sd->type, rank, 0);
        if (im) { my += .16f * (float)im->h; mx -= f * 10 * k; }        /* not from the gun's mouth: lower and further back */
        /* every enemy of the row gets his share: the first tank reaches over to the last of them, the last tank burns the nearest */
        float far_[OBJECTS];
        int many = 0;
        for (int e = 0; e < OBJECTS; e++) {
            unsigned b = object_base(!s) + (unsigned)e * 0x40u;
            if (!r32(b) || !foe->seen[e] || (!is_whole((unsigned)foe->type) && (r16(b + 4) & 3u) != (unsigned)rank)) continue;
            float d = ((fixed(b + 0x10) - 128) * Z4 - mx) * f + 6 * k;
            if (d < 60 * k) continue;
            int at_ = many++;
            for (; at_ > 0 && far_[at_ - 1] > d; at_--) far_[at_] = far_[at_ - 1];
            far_[at_] = d;
        }
        int whom = after < many ? after : many - 1;
        if (many) way = far_[whom];
        if (way > 1150 * k) way = 1150 * k;
        if (behind) my -= 3 * k;
        s_jet[at] = (Jet){ 1, 0, rank, behind || whom > 0, mx, my, mx + f * way, (fixed(o + 0x14) - 128) * Z4 - (behind || whom > 0 ? 14 : 5) * k, k, -(float)((n * 7) % 10) * 7 * k - (float)behind * 190 * k };
    }
}
static void tick_jets(void)
{
    for (int i = 0; i < 24; i++) {
        Jet *j = &s_jet[i];
        if (!j->on) continue;
        float way = fabsf(j->x1 - j->x);
        if (j->len < way) j->len += JET_SPEED * j->size * (float)s_ticks;
        else { j->len = way; j->age += s_ticks; }
        if (j->age >= JET_STAYS + JET_ENDS) j->on = 0;
    }
}
static void draw_jets(const Canvas *c, int rank, int back)
{
    for (int i = 0; i < 24; i++) {
        const Jet *j = &s_jet[i];
        if (!j->on || j->len <= 0 || j->rank != rank) continue;
        float way = fabsf(j->x1 - j->x), rest = j->age > JET_STAYS ? way * (float)(j->age - JET_STAYS) / JET_ENDS : 0, t = j->len < way ? j->len / way : 1;
        if (!j->back == !back) ad_fx_flame(c, j->x, j->y, j->x1, j->y1, t, rest, j->size, (int)(j->len / (5 * j->size)) + j->age + i * 9);
        if (!back && j->len >= way) ad_fx_show(c, FX_TANK, 5 + (float)j->age * .52f, j->x1, j->y1 + 9 * j->size, .62f * j->size, i & 1, 0, (unsigned)i, 1);      /* it burns where it falls */
    }
}
/* Aircraft fire along the ground: the bullets of every machine walk in two lines up to the target of its row, over it and beyond. */
static void start_runs(int s)
{
    const Side *sd = &s_side[s], *foe = &s_side[!s];
    static const int row[4] = { 700, 578, 477, 411 };
    float f = sd->left ? 1.0f : -1.0f, heavy = s_arm[s].kind == A_CANNON ? 1.3f * arm_grows(s, 20, .3f) : 1;
    int turn[4] = { 0, 0, 0, 0 };
    for (int n = 0; n < OBJECTS; n++) {
        unsigned o = object_base(s) + (unsigned)n * 0x40u;
        if (!r32(o) || !sd->seen[n] || sd->dying[n]) continue;
        int rank = is_whole((unsigned)sd->type) ? 0 : (int)(r16(o + 4) & 3u), want = turn[rank]++, found = 0;
        float k = s_rank_size[rank], x = 640 + f * 330, y = (float)row[rank];
        for (int e = 0; e < OBJECTS; e++) {
            unsigned b = object_base(!s) + (unsigned)e * 0x40u;
            if (!r32(b) || !foe->seen[e] || (!is_whole((unsigned)foe->type) && (r16(b + 4) & 3u) != (unsigned)rank)) continue;
            if (!found || found <= want) { x = (fixed(b + 0x10) - 128) * Z4; found++; }
        }
        ad_fx_run(x + (rnd(n, s_battles, 321) - .5f) * 70 * k, y, k, heavy, f, rank, (unsigned)(n * 31 + s_battles * 7), (float)(n * 5 % 13));
    }
}

static void draw_shots(const Canvas *c)
{
    for (int i = 0; i < SHOTS; i++) {
        const Shot *q = &s_shot[i];
        unsigned o = RAM_SHOTS + (unsigned)i * 0x40u, code = g_ram[o + 7];
        if (!q->what || !q->n || q->aimed == LOST) continue;
        float s = q->size, x = q->tx[0], y = q->ty[0], vx = q->aimed > 0 ? q->ex - q->sx : q->vx, vy = q->aimed > 0 ? q->ey - q->sy : q->vy, v = sqrtf(vx * vx + vy * vy) + .001f, cs = vx / v, sn = vy / v;
        if (x < -80 || x > 1360 || y < -60 || y > 736) continue;
        switch (q->what) {
        case S_BULLET:
            streak(c, x, y, cs, sn, 26 * s, 2.6f * s + .8f, 0xFF9A30u, 150);
            streak(c, x, y, cs, sn, 17 * s, 1.3f * s + .6f, 0xFFF3C8u, 250);
            break;
        case S_CANNON:
            streak(c, x, y, cs, sn, 40 * s, 4 * s + .8f, 0xFF7A18u, 170);
            streak(c, x, y, cs, sn, 27 * s, 2.2f * s + .6f, 0xFFF0B8u, 256);
            break;
        case S_SHELL: {
            float bore = arm_grows(q->side, 88, .35f);
            s *= bore < .7f ? .7f : bore > 1.6f ? 1.6f : bore;
            /* The camera flies with a distant round: only its way through the air tells how fast it is, so that way is drawn. */
            float l = distant() ? 1.9f : 1;
            int heavy = s_side[q->side].type >= 630 && s_side[q->side].type <= 632;
            if (heavy && i % 4) break;                      /* the game sends a stack of eight; two are enough to see */
            if (distant()) ad_fx_line(c, x - cs * 190 * s, y - sn * 190 * s, x, y, (heavy ? 6 : 3.2f) * s, 0xE9EDEFu, .30f);
            if (distant()) {
                ad_fx_line(c, x - cs * 46 * s * l, y - sn * 46 * s * l, x, y, 2.6f * s + .5f, 0xFF9A40u, .42f);
                ad_fx_line(c, x - cs * 26 * s * l, y - sn * 26 * s * l, x, y, 1.2f * s + .55f, 0xFFF8DEu, 1);
            } else {                                        /* as large as the original's, 5 x 2 of its pixels: a body that can be seen, hot at its base */
                sn *= .4f;                                  /* it crosses from row to row, but it flies flat */
                float flat = sqrtf(cs * cs + sn * sn) + .001f;
                cs /= flat; sn /= flat;
                ad_fx_line(c, x - cs * 44 * s, y - sn * 44 * s, x - cs * 6 * s, y - sn * 6 * s, 4.4f * s + .6f, 0xFF8A34u, .62f);
                ad_fx_line(c, x - cs * 25 * s, y - sn * 25 * s, x - cs * 7 * s, y - sn * 7 * s, 2.9f * s + .5f, 0xFFF2CCu, 1);
            }
            ad_fx_body(c, find("ord_shell"), x + cs * 5 * s, y + sn * 5 * s, cs, sn, (heavy ? 52 : 27) * s, 256);
            break;
        }
        case S_ROCKET: {
            float len = (code == 0x20 ? 160 : code == 0x30 ? 20 : code == 0x26 ? 34 : 30) * s;
            for (int n = q->n - 1; n > 0; n--) {        /* smoke along its way, wider and thinner with age */
                float t = (float)n / 28, dx = q->tx[n - 1] - q->tx[n], dy = q->ty[n - 1] - q->ty[n];
                float gap = (3 + 5 * t) * s, way = sqrtf(dx * dx + dy * dy);
                for (float e = 0; e < way; e += gap)    /* close together and soft, so that they run into one */
                    haze(c, q->tx[n] + dx * e / way - cs * len * .6f, q->ty[n] + dy * e / way - sn * len * .6f - t * 5 * s + (rnd(n, i, 100) - .5f) * 5 * t * s,
                         (5 + 11 * t) * s + 1.5f, 0xF0EEE8u, (unsigned)(105 * (1 - t) * (1 - t * .5f)));
            }
            streak(c, x - cs * len * .5f, y - sn * len * .5f, -cs, -sn, 1, 5 * s, 0xFFF0C0u, 256);
            streak(c, x - cs * len * .42f, y - sn * len * .42f, cs, sn, len * .95f, 6 * s, 0xFF8A20u, 230);
            streak(c, x - cs * len * .42f, y - sn * len * .42f, cs, sn, len * .5f, 3.4f * s, 0xFFF4CCu, 256);
            {
                int own = s_side[q->side].type, nation = s_side[q->side].uniform;
                const char *name = code == 0x20 ? "ord_v2" : own == 515 || own == 531 ? "ord_rkt380" : unit_kind((unsigned)own) == U_MEN || code == 0x30 ? "ord_faust" : unit_kind((unsigned)own) == U_AIR || nation == 1 || nation == 2 || nation == 3 ? "ord_rp132" : "ord_nw150";
                float metres = code == 0x20 ? 7 : own == 515 ? 1.44f : own == 531 ? 1.2f : own == 609 ? 1.5f : own == 121 ? .7f : name[4] == 'f' ? .8f : name[4] == 'r' ? 1.42f : 1.2f;
                ad_fx_body(c, find(name), x, y, cs, sn, metres * METRE * s, 256);
            }
            break;
        }
        case S_BOMB:
            if (code == 0x38) {                         /* a burning bottle, turning over */
                float a = (float)q->age * .35f;
                missile(c, x, y, cosf(a), sinf(a), 15 * s, 3.6f * s, 0x4C6A3Cu, 0);
                puff(c, x, y - 7 * s, 8 * s, 0xFF9A1Cu, 230, (unsigned)q->age);
            } else if (code == 0x36) missile(c, x, y, cosf((float)q->age * .12f), sinf((float)q->age * .12f), 21 * s, 8 * s, 0x5C6066u, 0);    /* depth charge */
            else {                                      /* leaves level, then the nose drops */
                float a = atan2f(sn, fabsf(cs)) * 1.15f;
                if (a > 1.45f) a = 1.45f;
                float metres;
                const Image *im = bomb_of(s_side[q->side].type, s_side[q->side].uniform, &metres);
                ad_fx_body(c, im, x, y, cs < 0 ? -cosf(a) : cosf(a), sinf(a), metres * METRE * s, 256);
            }
            break;
        case S_FLYBOMB: {
            const Side *sd = &s_side[q->side];
            const Image *im = pose(sd->type, (int)(r16(o + 4) & 3u), 0);
            float a = atan2f(sn, fabsf(cs));
            if (im) blit_turned(c, im, x - sinf(a) * (float)im->h * .5f * (sd->left ? 1 : -1), y + cosf(a) * (float)im->h * .5f, sd->left, sd->left ? a : -a, 1, 256);
            break;
        }
        case S_TORPEDO:
            if (!torpedo_swims(o) && !s_side[q->side].ship) ad_fx_body(c, find("ord_torpedo"), x, y, cs, sn * .6f, 5.5f * METRE * s, 256);
            break;
        case S_FLAME: {
            if (!s_jets[q->side]) { s_jets[q->side] = 1; start_jets(q->side); }
            break;
        }
        }
    }
}

/* A distant fight begins at the guns, then the camera follows the rounds for two screens: the game scrolls its whole picture by 7 pixels a V-int. Here
 * the ground rushes by, blurred by its speed, and what lies beyond its edge goes slowly. The ground's picture is laid down mirrored every
 * other time, so that after two screens it is the one it began with. */
typedef struct { int cam, step, edge; } Rush;
static int mirrored(int x)
{
    x = (x % 2560 + 2560) % 2560;
    return x < 1280 ? x : 2559 - x;
}
/* What the camera sees at column x of the first picture's row: left of it lies the target's ground, all the way. */
static uint32_t back_at(int y, int x)
{
    if (s_split == 2) {                         /* the screen where one ground becomes the other is the second of three */
        x += 1280;
        return x < 0 ? s_beyond[y][mirrored(x)] : x < 1280 ? s_back[y][x] : s_home[y][mirrored(x)];
    }
    return x < 0 && s_split ? s_beyond[y][mirrored(x)] : s_back[y][mirrored(x)];
}
/* What lies beyond the ground's edge moves too little to change with it: it changes in its place. */
static uint32_t far_at(int y, int x, unsigned over)
{
    if (s_split != 2) return back_at(y, x);
    x = mirrored(x + 1280);
    return over == 0 ? s_home[y][x] : over >= 256 ? s_beyond[y][x] : mix(s_home[y][x], s_beyond[y][x], over);
}
static void rush_row(void *ctx, int y)
{
    const Rush *q = ctx;
    enum { LONG = 40 };
    uint32_t line[1280 + LONG], *d = s_scene[y];
    float near = unit_range((float)(y - q->edge) / 34);
    int far_ = q->cam / 6, n = (int)((float)q->step * (near > 0 ? .45f + .5f * unit_range((float)(y - q->edge) / 380) : .12f));
    if (n > LONG) n = LONG;
    if (n < 1) n = 1;
    unsigned a = (unsigned)(256 * near), over = (unsigned)(256 * unit_range((float)(q->cam - 900) / 900));
    for (int x = 0; x < 1280 + n; x++) {
        uint32_t p = a ? back_at(y, x - q->cam) : 0;
        line[x] = a == 256 ? p : a ? mix(far_at(y, x - far_, over), p, a) : far_at(y, x - far_, over);
    }
    if (n == 1) { memcpy(d, line, 1280 * sizeof *d); return; }
    unsigned R = 0, G = 0, B = 0, m = 65536u / (unsigned)n;
    for (int x = 0; x < n; x++) { R += line[x] >> 16 & 255u; G += line[x] >> 8 & 255u; B += line[x] & 255u; }
    for (int x = 0; x < 1280; x++) {
        d[x] = 0xFF000000u | (R * m >> 16) << 16 | (G * m >> 16) << 8 | B * m >> 16;
        uint32_t o = line[x], i = line[x + n];
        R += (i >> 16 & 255u) - (o >> 16 & 255u); G += (i >> 8 & 255u) - (o >> 8 & 255u); B += (i & 255u) - (o & 255u);
    }
}
static int camera(const GVDP *v)
{
    if (!distant()) return 0;
    unsigned at = ((unsigned)(v->reg[13] & 0x3Fu) << 10) + 144u * 4u + 2u;                 /* one entry for eight lines */
    int x = (int16_t)v16(v, at);
    return x < 0 || x > 1024 ? s_cam : x * Z4;
}

static void battle_scene(const GVDP *v)
{
    static unsigned t;
    static uint8_t tick;
    t++;
    s_ticks = (uint8_t)(g_ram[0x0122] - tick);  /* counted by the V-int, also in frames not shown */
    tick = g_ram[0x0122];
    if (s_ticks > 16) s_ticks = 16;
    read_sprites(v);
    Canvas c = { &s_scene[0][0], 320 * Z4, FIELD_H, SCENE_W };
    int cam = camera(v), moved = cam - s_cam;
    if (moved < 0 || moved > 640) moved = 0;
    s_cam = cam;
    int apart = s_split == 2 && distant();
    if (cam || apart) { Rush q = { cam, moved / (s_ticks > 0 ? s_ticks : 1), s_edge }; ad_parallel(FIELD_H, rush_row, &q); }
    else for (int y = 0; y < FIELD_H; y++) memcpy(s_scene[y], s_back[y], sizeof s_back[y]);
    ad_fx_tick(s_ticks, (float)moved);
    tick_jets();
    int ships = s_side[0].ship || s_side[1].ship, shift[2] = { 0, 0 };
    if (ships) {
        ad_sea_tick(s_ticks);
        for (int h = 0; h < 2; h++) {
            Side *sd = &s_side[side_of(h)];
            unsigned o = object_base(side_of(h));
            if (sd->ship && r32(o)) sd->shift = ((int)(int16_t)r16(o + 0x10) - 128 - sd->rest) * Z4;
            shift[h] = sd->shift;
            if (sd->ship && r32(o) && g_ram[o + 8]) ad_sea_draw_water(&c, h, sd->shift);
        }
        for (int i = 0; i < SHOTS; i++) if (s_shot[i].what == S_TORPEDO && s_shot[i].aimed != LOST && torpedo_swims(RAM_SHOTS + (unsigned)i * 0x40u) && s_shot[i].ty[0] > 350)     /* the game lets some run up into the sky */
            ad_sea_draw_wake(&c, s_shot[i].tx, s_shot[i].ty, s_shot[i].n, unit_range((s_shot[i].ty[0] - 330) / 300) * 6.5f + .5f);
        ad_sea_draw_effects(&c, 1, shift);
    }
    for (int rank = 3; rank >= 0; rank--) {
        if (rank == 1) for (int s = 0; s < 2; s++) if (is_whole((unsigned)s_side[s].type)) draw_whole(&c, s);
        draw_jets(&c, rank, 1);
        draw_side(&c, 0, rank);
        draw_side(&c, 1, rank);
        draw_jets(&c, rank, 0);
        ad_fx_draw(&c, rank);
    }
    read_shots();
    if (ships) { sea_hits(); ad_sea_draw_effects(&c, 0, shift); }
    draw_blasts(&c);
    draw_hits(&c);
    /* only ships throw up water; tracers on land have white frames too */
    int at_sea = unit_kind((unsigned)s_side[0].type) == U_SHIP || unit_kind((unsigned)s_side[1].type) == U_SHIP;
    int up[2] = { unit_kind((unsigned)s_side[0].type) == U_AIR, unit_kind((unsigned)s_side[1].type) == U_AIR };
    /* between aircraft and the ground the tracers climb towards the aircraft's side */
    float slope = up[0] == up[1] ? 0 : (up[0] ? s_side[0].left : s_side[1].left) ? .72f : -.72f;
    /* small sprites that belong to no unit and no shot: sparks, water, or something new */
    for (int k = 0; k < s_bsprs; k++) {
        const BSprite *b = &s_bspr[k];
        if (ships && ship_at(b->x + b->w / 2 >= 160) && b->y > 60) continue;     /* sparks on a ship */
        if (b->unit != -1 || b->w * b->h > 128 || is_shot(b) || (b->y < 40 && !up[0] && !up[1]) || b->x <= -16 || b->y + b->h > 184) continue;
        float x = ((float)b->x + (float)b->w * .5f) * Z4, y = ((float)b->y + (float)b->h * .5f) * Z4;
        if (at_sea && is_foam(v, b)) continue;              /* wakes and splashes: ad_sea.c */
        if (slope != 0) {
            for (int q = -17; q <= 17; q++) for (int w = -2; w <= 2; w++)
                blend(&c, (int)(x + (float)q * .81f), (int)(y + (float)q * slope * .81f) + w, abs(w) < 2 ? 0xFFE9A8u : 0xFF8A22u, abs(w) < 1 ? 250 : 120);
            continue;
        }
        ellipse(&c, x, y, 24, 4, 0xFF7A18u, 70);
        ellipse(&c, x, y, 17, 1.9f, 0xFFB93Au, 230);
        ellipse(&c, x, y, 9, 1.2f, 0xFFF6D0u, 256);
    }
    draw_shots(&c);
    for (int y = 660; y < FIELD_H; y++)
        for (int x = 0; x < 320 * Z4; x++) {
            int at = x - cam + (apart ? 1280 : 0);
            uint32_t p = !cam && !apart ? s_front[y - 660][x] : (at < 0 && s_split ? s_front_over : apart && at >= 1280 ? s_front_home : s_front)[y - 660][mirrored(at)];
            if (p >> 24) s_scene[y][x] = mix(s_scene[y][x], p, (p >> 24) + (p >> 31));
        }
    if (s_weather >= RAIN) falling(&c, t, ships);
}

/* ==== intro: the title's characters and the two magazines of the credits ==== */

/* Tiles of the title's three characters (sprites, palettes 2 and 3) and where they stand. */
static const struct { unsigned first, last; int x, y; } s_title[3] = { { 0x3B7, 0x406, 53, 74 }, { 0x407, 0x46A, 119, 72 }, { 0x46B, 0x4D0, 188, 72 } };
static int title_char(unsigned attr)
{
    unsigned t = attr & 0x7FFu, pal = attr >> 13 & 3u;
    for (int i = 0; i < 3; i++) if (t >= s_title[i].first && t <= s_title[i].last && pal == (i == 2 ? 3u : 2u)) return i;
    return -1;
}
static int intro_scene(const GVDP *v)
{
    unsigned base = (unsigned)(v->reg[2] & 0x38u) << 10;
    Canvas c = { &s_scene[0][0], 320 * Z4, SCENE_H, SCENE_W };
    static const Image *im[5];
    static const char *const name[5] = { "title0", "title1", "title2", "credit0", "credit1" };
    for (int i = 0; i < 5; i++) if (!im[i] && !(im[i] = find(name[i]))) return 0;
    /* credits: the caption in plane A, the magazines' names in rows 12-21 of plane B */
    if ((v16(v, base + 5u * 128u + 28u) & 0x7FFu) == 0x04Bu && (v16(v, base + 44u * 128u + 20u) & 0x7FFu) == 0x06Fu &&
        (v16(v, base + 49u * 128u + 24u) & 0x7FFu) == 0x0B4u) {
        for (int y = 0; y < SCENE_H; y++)
            for (int x = 0; x < 320 * Z4; x++) s_scene[y][x] = y >= 96 * Z4 && y < 176 * Z4 ? 0xFF000000u : 0;
        blit(&c, im[3], 640 - im[3]->w / 2, 112 * Z4 - im[3]->h / 2, 0, 256, NULL);
        blit(&c, im[4], 640 - im[4]->w / 2, 156 * Z4 - im[4]->h / 2, 0, 256, NULL);
        return 1;
    }
    int up[3] = { 0, 0, 0 }, link = 0;
    unsigned sat = (unsigned)(v->reg[5] & 0x7Fu) << 9;
    for (int n = 0; n < 80; n++) {
        unsigned e = sat + (unsigned)link * 8u, a = v16(v, e + 4), t = a & 0x7FFu;
        int i = title_char(a), x = (int)(v16(v, e + 6) & 0x1FFu) - 128, y = (int)(v16(v, e) & 0x3FFu) - 128;
        if (i >= 0 && ((t == 0x3B7u && x == 84 && y == 72) || (t == 0x407u && x == 124 && y == 72) || (t == 0x46Bu && x == 188 && y == 72))) up[i] = 1;
        link = v->vram[(e + 3) & 0xFFFFu] & 0x7F;
        if (!link) break;
    }
    if (!up[0]) return 0;
    for (int y = 0; y < SCENE_H; y++) memset(s_scene[y], 0, 320 * Z4 * sizeof **s_scene);
    for (int i = 2; i >= 0; i--) {
        if (!up[i]) continue;
        const Image *m = im[i];
        for (int y = 0; y < m->h; y++) for (int x = 0; x < m->w; x++) {
            uint32_t p = m->px[y * m->w + x], *d = &s_scene[s_title[i].y * Z4 + y][s_title[i].x * Z4 + x];
            if (p >> 24 > 127) *d = p | 0xFF000000u;
        }
    }
    return 1;
}

int ad_hd_hides_sprite(int x, int y, unsigned size, unsigned attr)
{
    if (s_mode == M_INTRO) return title_char(attr) >= 0;
    if (s_mode != M_BATTLE) return 0;
    (void)size;
    for (int k = 0; k < s_bsprs; k++) {
        const BSprite *b = &s_bspr[k];
        if (b->x != x || b->y != y || b->tile != (attr & 0x7FFu)) continue;
        if (b->unit == HIT || b->unit == SHOT) return 1;
        if (b->unit == EFFECT) return s_side[(b->x + b->w / 2 < 160) == s_side[0].left ? 0 : 1].art;
        if (b->unit >= 0) return s_side[b->unit / OBJECTS].art;
        if (b->w * b->h <= 128) return 1;                   /* a shot, drawn above */
        if (s_side[0].art && s_side[1].art && b->y < 184 && s_left_over < 6) {      /* tools/sweep_battles.py looks for these */
            s_left_over++;
            fprintf(stderr, "[ADS] HD battle: original sprite %dx%d, tile %03X, at %d,%d\n", b->w, b->h, b->tile, b->x, b->y);
        }
        return 0;
    }
    return 0;
}

/* ==== names and labels of the 8x8 font in Chinese ==== */

typedef struct { int16_t x, y; uint8_t sprite, attr, ink, paper; int16_t w; const uint8_t *bits; int scale, mag; } Item;   /* mag 2 = 16x16 */
#define ITEMS 512
static Item s_item[ITEMS];                      /* bits NULL: w pixels of paper */
static int  s_items;
typedef struct { int x, y; int tile; unsigned attr; int code, ink, paper; } Cell;

static uint64_t s_font_key[FONT8_GLYPHS];
static int s_mag = 1;                            /* size of the items being added */

static uint64_t key8(const uint8_t *p) { uint64_t k = 0; for (int i = 0; i < 8; i++) k = k << 8 | p[i]; return k; }

/* Code of a tile that holds a glyph of the 8x8 font, -1 none, -2 one colour. */
static int tile_code(const GVDP *v, int tile, int *ink, int *paper)
{
    const uint8_t *p = &v->vram[(unsigned)(tile & 0x7FF) * 32u];
    int a = p[0] >> 4, b = -1;
    uint64_t m = 0;
    for (int i = 0; i < 64; i++) {
        int n = (i & 1) ? p[i >> 1] & 15 : p[i >> 1] >> 4;
        if (n != a) { if (b < 0) b = n; else if (n != b) return -1; m |= 1ull << (63 - i); }
    }
    *ink = *paper = a;
    if (b < 0) return -2;
    for (int c = 0; c < FONT8_GLYPHS; c++) {
        if (s_font_key[c] == m) { *ink = b; *paper = a; return c; }
        if (s_font_key[c] == ~m) { *ink = a; *paper = b; return c; }
    }
    return -1;
}

/* Tables of the art file (tools/hd/hantext.py says what a row holds). */
#define HAN 0x100u                              /* + number of the glyph; below: a code of the 8x8 font */
#define NAME 8
#define MAX_LABEL 20
typedef struct { uint8_t code[NAME], m, scenario; uint16_t glyph[2][NAME]; } Name;                /* glyph: small, big */
typedef struct { uint8_t n, m, code[MAX_LABEL]; uint16_t glyph[MAX_LABEL]; } Label;
typedef struct { int n, scale; uint8_t *bits, *advance; const uint32_t *px; int w; } Glyphs;
static Name  *s_name;
static Label *s_label;
static int s_names, s_labels, s_han;            /* s_han: the tables are there */
static Glyphs s_glyphs[2];                      /* 32 and 64 pixels a side */
static int *s_name_at;                          /* open addressing by the codes: number + 1 */
static unsigned s_name_mask;

static unsigned codes_hash(const uint8_t *c) { unsigned h = 2166136261u; for (int i = 0; i < NAME; i++) h = (h ^ c[i]) * 16777619u; return h ^ h >> 15; }
static int s_scenarios;                         /* the scenario list is on the screen */
static const Name *name_of(const uint8_t *code, int scenario)   /* Maginot is a scenario and a unit */
{
    const Name *found = NULL;
    for (unsigned h = codes_hash(code) & s_name_mask; s_name_at[h]; h = (h + 1) & s_name_mask) {
        const Name *n = &s_name[s_name_at[h] - 1];
        if (!memcmp(n->code, code, NAME) && (!found || n->scenario == scenario)) found = n;
    }
    return found;
}
static int load_glyphs(Glyphs *g, const char *picture, int side)
{
    const Image *im = find(picture);
    int words = side * side / 32;
    if (!im || im->w != 2 + words || im->h > 0xF00) return 0;
    g->n = im->h; g->w = im->w; g->px = im->px; g->scale = side / 8;
    g->bits = malloc((size_t)g->n * (size_t)words * 4u); g->advance = malloc((size_t)g->n);
    if (!g->bits || !g->advance) return 0;
    for (int i = 0; i < g->n; i++) {
        g->advance[i] = (uint8_t)im->px[i * im->w + 1];
        for (int k = 0; k < words * 4; k++) g->bits[i * words * 4 + k] = (uint8_t)(im->px[i * im->w + 2 + k / 4] >> (24 - 8 * (k % 4)));
    }
    return 1;
}
static uint16_t glyph_no(const Glyphs *g, uint32_t character)
{
    for (int i = 0; i < g->n; i++) if (g->px[i * g->w] == character) return (uint16_t)(HAN + (unsigned)i);
    return 0x14;
}
static void put_codes(uint8_t *to, const uint32_t *from, int n) { for (int i = 0; i < n; i++) to[i] = (uint8_t)(from[i / 4] >> (24 - 8 * (i % 4))); }
static void load_han(void)
{
    const Image *names = find("zh_names"), *labels = find("zh_labels");
    if (!names || names->w != 3 + NAME || !labels || labels->w != 2 + MAX_LABEL / 4 + MAX_LABEL ||
        !load_glyphs(&s_glyphs[0], "zh_small", 32) || !load_glyphs(&s_glyphs[1], "zh_big", 64)) return;
    unsigned cap = 64;
    while (cap < (unsigned)names->h * 2u) cap *= 2;
    s_name = calloc((size_t)names->h, sizeof *s_name);
    s_label = calloc((size_t)labels->h, sizeof *s_label);
    s_name_at = calloc(cap, sizeof *s_name_at);
    if (!s_name || !s_label || !s_name_at) return;
    s_name_mask = cap - 1;
    for (int i = 0; i < names->h; i++) {
        const uint32_t *r = names->px + i * names->w;
        Name *n = &s_name[s_names];
        if ((r[2] & 255u) < 1 || (r[2] & 255u) > NAME) continue;     /* no names: one empty row */
        put_codes(n->code, r, NAME);
        n->m = (uint8_t)r[2];
        n->scenario = r[2] >> 8 & 1u;
        for (int k = 0; k < n->m; k++) for (int b = 0; b < 2; b++) n->glyph[b][k] = glyph_no(&s_glyphs[b], r[3 + k]);
        unsigned h = codes_hash(n->code) & s_name_mask;
        while (s_name_at[h]) h = (h + 1) & s_name_mask;
        s_name_at[h] = ++s_names;
    }
    for (int i = 0; i < labels->h; i++) {
        const uint32_t *r = labels->px + i * labels->w;
        Label *l = &s_label[s_labels];
        if (r[0] < 1 || r[0] > MAX_LABEL || r[1] > MAX_LABEL) continue;
        l->n = (uint8_t)r[0]; l->m = (uint8_t)r[1];
        put_codes(l->code, r + 2, l->n);
        for (int k = 0; k < l->m; k++) l->glyph[k] = glyph_no(&s_glyphs[0], r[2 + MAX_LABEL / 4 + k]);
        s_labels++;
    }
    s_han = 1;
    fprintf(stderr, "[ADS] Chinese: %d names, %d labels\n", s_names, s_labels);
}

static const uint8_t *glyph_bits(unsigned g, int *scale)
{
    if (g >= HAN) {
        const Glyphs *t = &s_glyphs[s_mag == 2];
        *scale = t->scale;
        return (int)(g - HAN) < t->n ? t->bits + (size_t)(g - HAN) * 8u * (size_t)(t->scale * t->scale) : NULL;
    }
    const uint8_t *p = &g_rom[ROM_FONT8 + g * 8u], *b = gvdp_hd_shape(p, scale);
    if (!b) { *scale = 1; b = p; }
    return b;
}
static void put_item(const Cell *c, int x, int w, int sprite, unsigned glyph, int ink, int paper)
{
    if (s_items >= ITEMS) return;
    Item *i = &s_item[s_items];
    i->scale = 0;
    i->bits = w ? NULL : glyph_bits(glyph, &i->scale);
    if (!w && !i->bits) return;
    i->x = (int16_t)x; i->y = (int16_t)c->y; i->w = (int16_t)(w ? w : 8 * s_mag);
    i->mag = s_mag;
    i->sprite = (uint8_t)sprite; i->ink = (uint8_t)ink; i->paper = (uint8_t)paper;
    i->attr = (uint8_t)((c->attr >> 9 & 0x30u) | (c->attr >> 8 & 0x80u));
    s_items++;
}
static int letter(int code) { return code >= 0x15 && code <= 0x48; }
static int advance(unsigned glyph) { return glyph >= HAN ? s_glyphs[s_mag == 2].advance[glyph - HAN] : 8 * s_mag; }
/* m glyphs over `cells` cells from c on; spread: the middle of the field, 20 px from one to the next. */
static void put_text(const Cell *c, int cells, int sprite, const uint16_t *glyph, int m, int spread, int ink, int paper)
{
    int width = cells * 8 * s_mag, x = spread ? c->x + width / 2 - 10 * (m - 1) - 4 : c->x;
    put_item(c, c->x, width, sprite, 0, ink, paper);
    for (int k = 0; k < m; k++) {
        if (glyph[k] != 0x14) put_item(c, x, 0, sprite, glyph[k], ink, paper);
        x += spread ? 20 : advance(glyph[k]);
    }
}

/* A name that is being typed ($00698E, Esc of the map editor's "Edit" and the hidden scenario settings): the cursor lies on some of its
 * letters, not on all. The letters are what the player needs to see then. */
static int typed(const Cell *c)
{
    if (r32(0xE422) != 0xFFC810u) return 0;       /* the screen's list begins with the first army's name */
    for (int k = 1; k < NAME; k++) if (c[k].paper != c[0].paper) return 1;
    return 0;
}
/* A row of cells: whole names (8 cells, the rest blank as the ROM keeps them) and labels. */
static void text_row(const Cell *c, int n, int sprite, int battle)
{
    static const uint8_t scenario[8] = { 0x27, 0x17, 0x19, 0x22, 0x15, 0x26, 0x1D, 0x23 };
    for (int i = 0; i < n;) {
        if (c[i].code < 0 || c[i].code == 0x14 || (i && letter(c[i - 1].code) && letter(c[i].code))) { i++; continue; }
        int step = 1;
        if (i + NAME <= n) {
            uint8_t code[NAME];
            int k = 0;
            while (k < NAME && c[i + k].code >= 0) { code[k] = (uint8_t)c[i + k].code; k++; }
            const Name *name = k == NAME ? name_of(code, s_scenarios) : NULL;
            if (name && !sprite && typed(&c[i])) { i += NAME; continue; }
            if (name) { put_text(&c[i], NAME, sprite, name->glyph[0], name->m, 0, c[i].ink, c[i].paper); i += NAME; continue; }
        }
        for (int a = 0; a < s_labels; a++) {
            const Label *l = &s_label[a];
            int k = 0;
            if (i + l->n > n || (i + l->n < n && letter(l->code[l->n - 1]) && letter(c[i + l->n].code))) continue;
            while (k < l->n && c[i + k].code == l->code[k]) k++;
            if (k < l->n) continue;
            put_text(&c[i], l->n > l->m ? l->n : l->m, sprite, l->glyph, l->m, battle && l->m == 2, c[i].ink, c[i].paper);
            step = l->n;
            if (l->n == 8 && !memcmp(l->code, scenario, 8)) s_scenarios = 1;    /* the list's head, above the names */
            break;
        }
        i += step;
    }
}

/* Names in the 16x16 font. Four routines ($00B7EA, $0021FA, $00CD04, $00E1A6) draw an 8-byte name
 * field as eight 16x16 glyphs. Find what they drew from the same bytes and put the name in its place. */
#define ROM_FONT16 0x03C86Au
static uint8_t mem8(uint32_t a) { a &= 0xFFFFFFu; return a >= 0xFF0000u ? g_ram[a & 0xFFFFu] : a < 0x400000u ? g_rom[a] : 0; }
static int tile_is(const GVDP *v, unsigned tile, const uint8_t *glyph, int *ink, int *paper)
{
    const uint8_t *p = &v->vram[(tile & 0x7FFu) * 32u];
    uint64_t want = key8(glyph), m = 0;
    int a = p[0] >> 4, b = -1;
    for (int i = 0; i < 64; i++) {
        int n = (i & 1) ? p[i >> 1] & 15 : p[i >> 1] >> 4;
        if (n != a) { if (b < 0) b = n; else if (n != b) return 0; m |= 1ull << (63 - i); }
    }
    if (b < 0) return want == 0;
    if (m == want) { *ink = b; *paper = a; return 1; }
    if (m == ~want) { *ink = a; *paper = b; return 1; }
    return 0;
}
static void big_name(const GVDP *v, uint32_t field, unsigned base, int scenario)
{
    uint8_t code[NAME];
    for (uint32_t k = 0; k < NAME; k++) code[k] = mem8(field + k);
    const Name *name = name_of(code, scenario);
    if (!name) return;
    for (unsigned r = 0; r < 27; r++)
        for (unsigned x = 0; x + 16 <= 40; x++) {
            int k = 0, ink = 0, paper = 0;
            unsigned attr = v16(v, base + r * 128u + x * 2u);
            for (; k < 8; k++) {
                unsigned at = base + r * 128u + (x + (unsigned)k * 2u) * 2u, t = v16(v, at) & 0x7FFu;
                const uint8_t *g = &g_rom[ROM_FONT16 + code[k] * 32u];
                if ((v16(v, at + 2) & 0x7FFu) != t + 1 || (v16(v, at + 128) & 0x7FFu) != t + 2 || (v16(v, at + 130) & 0x7FFu) != t + 3) break;
                if (!tile_is(v, t, g, &ink, &paper) || !tile_is(v, t + 1, g + 8, &ink, &paper) ||
                    !tile_is(v, t + 2, g + 16, &ink, &paper) || !tile_is(v, t + 3, g + 24, &ink, &paper)) break;
            }
            if (k < 8 || ink == paper) continue;
            Cell c = { (int)x * 8, (int)r * 8, 0, attr, 0, ink, paper };
            s_mag = 2;
            put_text(&c, NAME, 0, name->glyph[1], name->m, 0, ink, paper);
            s_mag = 1;
        }
}

static void collect_text(const GVDP *v, int battle, int map)
{
    static Cell row[80];
    int ink, paper;
    s_items = s_scenarios = 0;
    int names = s_han && s_on && !strcmp(ad_lang_code(), "zh");
    unsigned base = (unsigned)(v->reg[2] & 0x38u) << 10, hb = (unsigned)(v->reg[0x0D] & 0x3Fu) << 10;
    for (int r = !names ? 28 : battle ? 23 : map ? 21 : 0; r < 28; r++) {
        int mode = v->reg[0x0B] & 3, line = r * 8;
        unsigned hs = v16(v, hb + (mode == 0 ? 0u : (unsigned)line * 4u)) & 0x3FFu, vs = v->vsram[0] & 0x3FFu;
        if ((hs & 7u) || (vs & 7u)) continue;
        for (int x = 0; x < 40; x++) {
            unsigned e = v16(v, base + (((unsigned)r + (vs >> 3)) & 31u) * 128u + (((unsigned)x - (hs >> 3)) & 63u) * 2u);
            Cell *c = &row[x];
            c->x = x * 8; c->y = line; c->tile = (int)(e & 0x7FFu); c->attr = e;
            c->code = (e & 0x1800u) ? -1 : tile_code(v, c->tile, &c->ink, &c->paper);
            if (c->code == -2) c->code = 0x14;
        }
        for (int x = 0; r < 3 && x + 3 < 40; x++)   /* the settings' last head, UNIT: its T has a tile of its own */
            if (row[x].code == 0x29 && row[x + 1].code == 0x22 && row[x + 2].code == 0x1D && row[x + 3].code == -1 && r32(0xE422) == 0xFFC810u) {
                row[x + 3].code = 0x28; row[x + 3].ink = row[x].ink; row[x + 3].paper = row[x].paper;
            }
        text_row(row, 40, 0, battle);
        if (battle)                             /* the INITIATIVE plate: tiles of its own */
            for (int x = 0; x + 7 <= 40; x++)
                if (row[x].tile == 0x6BA && row[x + 1].tile == 0x6BB && row[x + 2].tile == 0x6BC) {
                    int count[16] = { 0 }, p0 = 0, p1 = -1;
                    for (int k = 0; k < 64; k++) { uint8_t b = v->vram[0x6BA * 32 + k % 32]; count[k < 32 ? b >> 4 : b & 15]++; }
                    for (int k = 1; k < 16; k++) if (count[k] > count[p0]) p0 = k;
                    for (int k = 0; k < 16; k++) if (k != p0 && count[k] && (p1 < 0 || count[k] > count[p1])) p1 = k;
                    static const uint8_t initiative[10] = { 0x1D, 0x22, 0x1D, 0x28, 0x1D, 0x15, 0x28, 0x1D, 0x2A, 0x19 };
                    for (int a = 0; a < s_labels; a++)
                        if (s_label[a].n == 10 && !memcmp(s_label[a].code, initiative, 10)) put_text(&row[x], 7, 0, s_label[a].glyph, s_label[a].m, 1, p1, p0);
                }
    }
    if (names && !battle && !map && !(v->vsram[0] & 0x3FFu)) {
        for (uint32_t n = 0; n < 8; n++) big_name(v, 0xFFC810u + n * 0x20u, base, 0);
        big_name(v, 0xFFCC00u, base, 1);
        if (r32(0xCD10)) big_name(v, r32(0xCD10), base, 0);
    }
    if (battle || !names) return;
    /* menus and windows made of sprites: their tiles by screen position */
    static Cell cell[1280];
    static int16_t at[4096];
    int n = 0, link = 0;
    memset(at, 0xFF, sizeof at);
    unsigned sat = (unsigned)(v->reg[5] & 0x7Fu) << 9;
#define SLOT(px, py) (((unsigned)((px) + 512) * 31u + (unsigned)((py) + 512) * 977u) & 4095u)
    for (int k = 0; k < 80; k++) {
        unsigned e = sat + (unsigned)link * 8u, sz = v->vram[(e + 2) & 0xFFFFu], a = v16(v, e + 4);
        int y = (int)(v16(v, e) & 0x3FFu) - 128, x = (int)(v16(v, e + 6) & 0x1FFu) - 128;
        int hs = (int)(sz >> 2 & 3u) + 1, vs = (int)(sz & 3u) + 1;
        if (!(a & 0x1800u) && y > -32 && y < 224 && x > -32 && x < 320)
            for (int i = 0; i < hs; i++) for (int j = 0; j < vs && n < 1280; j++) {
                int px = x + 8 * i, py = y + 8 * j, dup = 0;
                unsigned h = SLOT(px, py);
                for (; at[h] >= 0 && !dup; h = (h + 1) & 4095u) if (cell[at[h]].x == px && cell[at[h]].y == py) dup = 1;
                if (dup) continue;
                Cell *c = &cell[n];
                c->x = px; c->y = py; c->tile = (int)((a + (unsigned)(i * vs + j)) & 0x7FFu); c->attr = a;
                c->code = tile_code(v, c->tile, &c->ink, &c->paper);
                if (c->code == -2) c->code = 0x14;
                at[h] = (int16_t)n++;
            }
        link = v->vram[(e + 3) & 0xFFFFu] & 0x7F;
        if (!link) break;
    }
    for (int k = 0; k < n; k++) {
        int m = 0, x = cell[k].x, y = cell[k].y, first = 1;
        for (unsigned h = SLOT(x - 8, y); at[h] >= 0; h = (h + 1) & 4095u) if (cell[at[h]].x == x - 8 && cell[at[h]].y == y) first = 0;
        if (!first) continue;
        for (;;) {
            int hit = -1;
            for (unsigned h = SLOT(x, y); at[h] >= 0; h = (h + 1) & 4095u) if (cell[at[h]].x == x && cell[at[h]].y == y) { hit = at[h]; break; }
            if (hit < 0 || m >= 80) break;
            row[m++] = cell[hit];
            x += 8;
        }
        text_row(row, m, 1, 0);
    }
#undef SLOT
}

static void text_hook(void *user, const GVDP *v, int line, unsigned S, int width,
                      uint8_t *a, uint8_t *b, uint8_t *si, uint8_t *so, int stride)
{
    (void)user; (void)v; (void)b;
    int dx = ad_mapzoom_ui_dx();
    for (int k = 0; k < s_items; k++) {
        const Item *t = &s_item[k];
        if (line < t->y || line >= t->y + 8 * t->mag) continue;
        int x0 = t->x + (t->sprite ? dx : 0);
        for (unsigned r = 0; r < S; r++) {
            int row = ((line - t->y) * (int)S + (int)r);
            for (int i = 0; i < t->w * (int)S; i++) {
                int X = x0 * (int)S + i;
                if (X < 0 || X >= width * (int)S) continue;
                int col = t->paper;
                if (t->bits) {
                    int side = 8 * t->scale, bit = (row * side / (8 * (int)S)) * side + i * side / (8 * (int)S);
                    if (t->mag == 1) {
                        if (!(t->bits[bit >> 3] >> (7 - (bit & 7)) & 1)) continue;
                    } else {                    /* enlarged with rounded edges */
                        float k = (float)side / (float)(8 * (int)S * t->mag), sum = 0;
                        float u = ((float)i + .5f) * k - .5f, w = ((float)row + .5f) * k - .5f;
                        int u0 = (int)floorf(u), w0 = (int)floorf(w);
                        for (int q = 0; q < 4; q++) {
                            int cx = u0 + (q & 1), cy = w0 + (q >> 1);
                            if (cx < 0 || cy < 0 || cx >= side || cy >= side) continue;
                            int b1 = cy * side + cx;
                            if (t->bits[b1 >> 3] >> (7 - (b1 & 7)) & 1)
                                sum += ((q & 1) ? u - (float)u0 : 1 - u + (float)u0) * ((q >> 1) ? w - (float)w0 : 1 - w + (float)w0);
                        }
                        if (sum < .5f) continue;
                    }
                    col = t->ink;
                }
                size_t o = (size_t)r * (size_t)stride + (size_t)X;
                if (t->sprite) { si[o] = (uint8_t)((t->attr & 0x30u) | (unsigned)col); so[o] = col != 0; }
                else a[o] = (uint8_t)(t->attr | (unsigned)col | (col ? 0x40 : 0));
            }
        }
    }
}

/* ==== frame ==== */

static int s_whole;                             /* no hole left for the game's picture */
int ad_hd_covers(int line)
{
    return s_mode == M_BATTLE ? line < 182 : s_mode == M_MAP && s_whole && line >= 8 && line < 168;
}

int ad_fade_tables(const GVDP *v, uint8_t tab[3][256])
{
    unsigned top[3] = { 0, 0, 0 }, sum = 0;
    if (gvdp_display_enabled(v))
        for (int i = 0; i < GVDP_CRAM_ENTRIES; i++)
            for (unsigned c = v->cram[i] >> 1, k = 0; k < 3; k++, c >>= 4) if ((c & 7u) > top[k]) top[k] = c & 7u;   /* 0000BBB0GGG0RRR0 */
    for (int k = 0; k < 3; k++) {
        int less = (int)(7u - top[k]) * 255 / 7;
        for (int i = 0; i < 256; i++) tab[k][i] = (uint8_t)(i > less ? i - less : 0);
        sum += top[k];
    }
    return sum == 0 ? 0 : sum == 21 ? 2 : 1;
}
static uint8_t s_fade[3][256];
static uint32_t s_fade_key;                     /* changes with the tables */
static uint32_t faded(uint32_t p)
{
    return 0xFF000000u | (uint32_t)s_fade[0][p >> 16 & 255u] << 16 | (uint32_t)s_fade[1][p >> 8 & 255u] << 8 | s_fade[2][p & 255u];
}

/* The strategic map: plane B holds a bitmap of 34 x 24 tiles, column by column from tile $081, colour 0
 * off the map and for neutral countries (terrain 0). Other screens may use the same bitmap, so every hex
 * is compared; the black rims of town symbols make a few differ. */
static uint32_t s_over[OVERVIEW_H * 1280];
static int s_overview;
static int overview_up(const GVDP *v)
{
    unsigned b = ((unsigned)(v->reg[4] & 7u) << 13) + ((unsigned)v->vsram[1] / 8u + 1u) % 64u * 128u + 2u;
    if ((v16(v, b) & 0x7FFu) != 0x081u || (v16(v, b + 2) & 0x7FFu) != 0x099u || (v16(v, b + 23u * 128u) & 0x7FFu) != 0x098u) return 0;
    if (g_ram[0xCDD2] == 1 && g_ram[0x0110] == 5) return 1;    /* computer's turn: the bitmap may be half drawn */
    int hexes = 0, wrong = 0;
    for (int i = 0; i < 4096; i++) {
        int x = 4 * (i & 63) + ((i & 64) ? 2 : 0) + 1, y = 3 * (i >> 6) + 1;       /* inside the bitmap */
        if (x >= 270 || y >= 186) continue;
        unsigned tile = 0x081u + (unsigned)(x / 8) * 24u + (unsigned)(y / 8), q = v->vram[(tile * 32u + (unsigned)(y & 7) * 4u + (unsigned)(x & 7) / 2u) & 0xFFFFu];
        int set = ((x & 1) ? q & 15u : q >> 4) != 0, code = g_ram[0xA000u + (unsigned)i], land = code && !(code & 0x80);
        hexes += land;
        wrong += set != land;
    }
    return hexes > 20 && wrong * 10 < hexes;
}

static int s_bright;                            /* 0 black, 1 fading, 2 full (ad_fade_tables) */
static int s_panel_from;                        /* first line drawn as a menu panel, 224 = none */

/* The card above the title menu (tools/hd/titlecard.py): the art file's picture with the build's version set into it. */
#define CARD_X 80
#define CARD_Y 12
#define CARD_VERSION_X 1048                     /* on the card: left edge and middle of the version */
#define CARD_VERSION_Y 25
static uint32_t *s_card;
static int s_card_w, s_card_h, s_card_up;
static void load_card(void)
{
    const Image *im = find("titlecard");
    if (!im || im->w + CARD_X > 320 * Z4 || !(s_card = malloc((size_t)im->w * (size_t)im->h * sizeof *s_card))) return;
    memcpy(s_card, im->px, (size_t)im->w * (size_t)im->h * sizeof *s_card);
    s_card_w = im->w; s_card_h = im->h;
    Canvas c = { s_card, im->w, im->h, im->w };
    int x = CARD_VERSION_X;
    for (const char *p = AD_VERSION; *p; p++) {
        char name[8];
        snprintf(name, sizeof name, "tc_%c", *p);
        const Image *digit = find(name);
        if (!digit) continue;
        blit(&c, digit, x, CARD_VERSION_Y - digit->h / 2, 0, 256, NULL);
        x += digit->w;
    }
}
/* The title menu is up: its table is the list engine's ($FFE420) and its rows stand on plane A, from (16, 10) on every
 * second row (docs/notes/menu.md). The table stays in RAM on some later screens, the rows do not. */
static int title_menu_up(const GVDP *v)
{
    const uint8_t *r = &g_ram[0xE420];
    if (r32(0xE422) != 0x0EF12Fu || r32(0xE42A) != 0x603Cu || (v->vsram[0] & 0x3FFu)) return 0;
    unsigned base = (unsigned)(v->reg[2] & 0x38u) << 10;
    for (int k = 0; k < 6 && r[0] != 0xFF; k++, r += 14) {
        uint32_t text = (uint32_t)r[3] << 16 | (uint32_t)r[4] << 8 | r[5];
        if (r[8] == 0x60 && r[9] == 0x04) continue;     /* the button layout is put together otherwise */
        for (unsigned i = 0; i <= mem8(text) && i < 24; i++) {
            int ink, paper;
            unsigned tile = v16(v, base + (10u + r[1]) * 128u + (16u + i) * 2u);
            if (!tile_is(v, tile, &g_rom[ROM_FONT8 + mem8(text + 1 + i) * 8u], &ink, &paper)) return 0;
        }
    }
    return 1;
}
static void card_row(int y, const uint8_t *sprite, uint32_t *row)       /* row = the picture's first column */
{
    if (!s_card_up || y < CARD_Y || y >= CARD_Y + s_card_h) return;
    const uint32_t *c = s_card + (y - CARD_Y) * s_card_w;
    for (int i = 0; i < s_card_w; i++) {
        unsigned a = c[i] >> 24;
        if (a && !sprite[CARD_X + i]) row[CARD_X + i] = mix(row[CARD_X + i], s_bright == 2 ? c[i] : faded(c[i]), a + (a >> 7));
    }
}

static void unit_count(const GVDP *v, int map);
void ad_hd_frame(const GVDP *v, const AdMapView *view)
{
    int battle = (g_ram[0xCD04] == 0x46 || g_ram[0xCD04] == 0x66) && g_ram[0x0110] == 4;
    s_mode = M_NONE;
    s_bright = ad_fade_tables(v, s_fade);
    s_fade_key = (uint32_t)s_fade[0][255] << 16 | (uint32_t)s_fade[1][255] << 8 | s_fade[2][255];
    int art = s_loaded && s_on && gvdp_hd_scale() == Z4;

    /* A new battle: ad_battle_count says so, or other units stand in the records. */
    static int live;
    static unsigned count;
    static uint32_t who[4];
    if (battle) {
        uint32_t a = acting_unit(), d = record_unit(RAM_BATTLE_D), now[4] = { a, d, a ? r16(a + 2) : 0, d ? r16(d + 2) : 0 };
        if (!s_in_battle || count != ad_battle_count() || (a && d && memcmp(who, now, sizeof who))) {
            s_in_battle = 1; live = -1;
            count = ad_battle_count();
            memcpy(who, now, sizeof who);
        }
        if (live < 0 && a) live = s_loaded && battle_start();
    } else if (s_away > BATTLE_HOLD) s_in_battle = 0;
    if (view) s_in_battle = 0;

    /* The battle's own picture is up when plane A holds its panel (row 23). */
    int panel = s_in_battle && (v16(v, ((unsigned)(v->reg[2] & 0x38u) << 10) + 26u * 128u + 4u) & 0x7FFu) == 0x6B2u;
    if (art && panel && live > 0 && s_bright) {
        s_mode = M_BATTLE;
        s_scene_w = 320 * Z4;
        s_scene_kept = 0;
        battle_scene(v);
    } else if (art && view) {
        s_mode = M_MAP;
        s_scene_w = view->w * Z4 / view->zf;
        map_scene(view);
        s_whole = s_mode == M_MAP && !s_holes;
    }
    if (art && !view && !s_in_battle && g_ram[0x0110] == 6 && s_bright && !strcmp(ad_lang_code(), "zh") && intro_scene(v)) {
        s_scene_kept = 0;
        s_mode = M_INTRO;
        s_scene_w = 320 * Z4;
    }
    s_overview = art && !view && !panel && s_mode == M_NONE && s_bright && overview_up(v);
    if (s_overview) ad_ground_overview(s_over);
    s_card_up = art && s_card && !view && !s_in_battle && s_mode == M_NONE && s_bright && title_menu_up(v);
    collect_text(v, panel, view != NULL);
    int intro = g_ram[0x0110] == 6;
    ad_minimap_frame(v, s_mode == M_MAP ? view : NULL, gvdp_hd_margin());
    unit_count(v, s_mode == M_MAP);
    s_panel_from = !art || intro ? 224 : panel ? 182 : view ? 168 : s_in_battle ? 224 : 0;
}

/* Units sent out and the army's limit, in the free cells right of the status bar's DMP (plane A, row 25, cells 30-37). */
#define COUNT_X (30 * 8 * Z4 + 48)
#define COUNT_Y (200 * Z4 - 4)
#define COUNT_W 232
#define COUNT_H 38
static uint32_t s_count[COUNT_H][COUNT_W];      /* alpha on top, 0 = nothing */
static int s_count_up;
static void unit_count(const GVDP *v, int map)
{
    static char was[32];
    static int full_was;
    static const uint16_t dmp[3] = { 0x861Fu, 0x8628u, 0x862Bu };
    unsigned row = ((unsigned)(v->reg[2] & 0x38u) << 10) + 25u * 128u;
    int limit = 0, n = map && !strcmp(ad_lang_code(), "zh") ? ad_extra_units(&limit) : -1;
    s_count_up = 0;
    if (n < 0 || !limit) return;
    for (unsigned k = 0; k < 3; k++) if (v16(v, row + 2u * (22u + k)) != dmp[k]) return;
    for (unsigned k = 30; k < 38; k++) if (v16(v, row + 2u * k)) return;    /* a menu stands there */
    s_count_up = 1;
    char s[32];
    snprintf(s, sizeof s, "%d/%d", n, limit);
    if (!strcmp(s, was) && full_was == (n >= limit)) return;
    snprintf(was, sizeof was, "%s", s);
    full_was = n >= limit;
    memset(s_count, 0, sizeof s_count);
    int x = 0;
    const char *const word[2] = { "g51FA", "g51FB" };       /* 出击 */
    for (int k = 0; k < 2 + (int)strlen(s); k++) {
        char name[8];
        if (k >= 2) snprintf(name, sizeof name, "g%04X", (unsigned)s[k - 2]);
        const Image *im = ad_image(k < 2 ? word[k] : name);
        if (k == 2) x += 12;
        if (!im) continue;
        uint32_t col = k >= 2 && full_was ? 0xFF7A50u : 0xFFFFFFu;
        for (int j = 0; j < im->h && j < COUNT_H; j++) for (int i = 0; i < im->w && x + i < COUNT_W; i++)
            if (im->px[j * im->w + i] >> 24) s_count[j][x + i] = (im->px[j * im->w + i] & 0xFF000000u) | col;
        x += im->w + (k >= 2);
    }
}
static void count_row(int y, const uint8_t *sprite, uint32_t *row)      /* row = the picture's first column */
{
    if (!s_count_up || y < COUNT_Y || y >= COUNT_Y + COUNT_H) return;
    const uint32_t *c = s_count[y - COUNT_Y];
    for (int i = 0; i < COUNT_W; i++) {
        unsigned a = c[i] >> 24;
        if (a && !sprite[COUNT_X + i]) row[COUNT_X + i] = mix(row[COUNT_X + i], faded(c[i] & 0xFFFFFFu), a + (a >> 7));
    }
}

/* Steel and black of the menu panels: the game's flat colours get grain and light. */
static uint32_t panel_pixel(uint32_t p, int x, int y, int line)
{
    unsigned r = p >> 16 & 255u, g = p >> 8 & 255u, b = p & 255u;
    unsigned grain = hash2(x >> 2, y, 90) & 15u;
    if (!(r | g | b)) {
        unsigned d = 7u + (unsigned)((line & 7) < 4) + (grain & 1u);
        return faded(d << 16 | (d + (d >> 2)) << 8 | d);
    }
    if (r >= b && g >= b && r - b > 12u && r < 200u) {          /* olive and brass of the frames */
        unsigned k = 226u + grain * 2u + (unsigned)((y & 3) == 0) * 26u;
        return light(p, k + 6, k, k - 14);
    }
    return p;
}

static void art_row(void *user, const GVDP *v, int line, int sub, int S, int width, int margin,
                     const uint8_t *sprite, uint32_t *row)
{
    (void)user;
    if (!gvdp_display_enabled(v)) { s_mode = M_NONE; return; }  /* black; ad_hd_frame is not called then */
    if (!s_bright || S != Z4) return;
    int y = line * S + sub, x0 = 0, w = 0;
    const uint32_t *s = NULL;
    if ((s_mode == M_BATTLE || s_mode == M_INTRO) && line < 182) { s = s_scene[y]; x0 = margin; w = s_scene_w; }
    else if (s_mode == M_MAP && line >= 8 && line < 168) { s = s_scene[y - 8 * S]; w = s_scene_w; }
    if (s && s_bright == 2 && ad_hd_covers(line) && line > 0 && gvdp_hd_row_hidden(sub)) {
        memcpy(row + x0, s, (size_t)(w < width - x0 ? w : width - x0) * sizeof *row);
    } else if (s) {
        for (int i = 0; i < w && x0 + i < width; i++) {
            int px = x0 + i - margin;
            if (!s[i] || (px >= 0 && px < width - 2 * margin && sprite[px])) continue;
            row[x0 + i] = s_bright == 2 ? s[i] : faded(s[i]);
        }
        if (s_mode == M_MAP)                    /* menus above the map get the panels' finish */
            for (int i = margin; i < width - margin; i++) if (sprite[i - margin]) row[i] = panel_pixel(row[i], i, y, line);
    } else if (line >= s_panel_from && y < GENESIS_HD_ROWS) {
        /* panels rarely change: redo a row only when its pixels or the brightness did */
        static uint32_t in[GENESIS_HD_ROWS][320 * Z4], out[GENESIS_HD_ROWS][320 * Z4];
        static uint32_t key[GENESIS_HD_ROWS];
        int n = width - 2 * margin;
        if (n <= 0 || n > 320 * Z4) return;
        if (key[y] != s_fade_key || memcmp(in[y], row + margin, (size_t)n * sizeof *row)) {
            memcpy(in[y], row + margin, (size_t)n * sizeof *row);
            key[y] = s_fade_key;
            for (int i = 0; i < n; i++) out[y][i] = panel_pixel(in[y][i], margin + i, y, line);
        }
        memcpy(row + margin, out[y], (size_t)n * sizeof *row);
        if (n == 320 * Z4) count_row(y, sprite, row + margin);
    }
}

static void row_hook(void *user, const GVDP *v, int line, int sub, int S, int width, int margin,
                     const uint8_t *sprite, uint32_t *row)
{
    art_row(user, v, line, sub, S, width, margin, sprite, row);
    if (s_overview && S == Z4 && line < OVERVIEW_H / Z4 && gvdp_display_enabled(v)) {
        const uint32_t *o = &s_over[(line * S + sub) * 1280];
        for (int i = 0; i < 1280 && margin + i < width; i++)
            if (o[i] && !sprite[i]) row[margin + i] = s_bright == 2 ? o[i] : faded(o[i]);
    }
    if (S == Z4 && gvdp_display_enabled(v) && width - 2 * margin >= 320 * Z4) card_row(line * S + sub, sprite, row + margin);
    if (S == Z4 && gvdp_display_enabled(v)) ad_minimap_row(line * S + sub, width, margin, sprite, row);
    if (S == Z4) ad_menu_row(line * S + sub, row, width);
}

int ad_hd_on(void) { return s_loaded && s_on; }
void ad_hd_toggle(void)
{
    if (!s_loaded) return;
    s_on = !s_on;
    gvdp_hd_set_smooth(s_on);
    ad_port_store("hd_art", s_on ? "on" : "off");
    fprintf(stderr, "[ADS] HD art: %s\n", s_on ? "on" : "off (original graphics)");
}

/* Nothing to see on the screen: switched off or every colour black. */
int ad_hd_black(void)
{
    const GVDP *v = &g_machine.vdp;
    if (gvdp_display_enabled(v))
        for (int i = 0; i < GVDP_CRAM_ENTRIES; i++) if (v->cram[i] & 0x0EEEu) return 0;
    return 1;
}

/* Number of the battle. The battle state leaves its values for single frames (docs/notes/frame.md), so a
 * battle is over after BATTLE_HOLD V-ints without them. V-ints, not frames shown: during the enemy's turn
 * the game runs 128 times as fast and the next battle may begin a few pictures after the last one. */
static unsigned s_battle_count;
unsigned ad_battle_count(void) { return s_battle_count; }

/* Called every V-int (ad_spec.c): sets everything up on first use. */
void ad_hd_vint(void)
{
    if ((g_ram[0xCD04] == 0x46 || g_ram[0xCD04] == 0x66) && g_ram[0x0110] == 4) {
        if (s_away > BATTLE_HOLD) s_battle_count++;
        s_away = 0;
    } else if (s_away <= BATTLE_HOLD) s_away++;
    static int init;
    if (init) return;
    init = 1;
    if (memcmp(&g_rom[0x100], "SEGA", 4) != 0 || gvdp_hd_scale() != Z4) return;
    for (int i = 0; i < FONT8_GLYPHS; i++) s_font_key[i] = key8(&g_rom[ROM_FONT8 + (unsigned)i * 8u]);
    gvdp_hd_set_text_hook(text_hook, NULL);
    gvdp_hd_set_covered_hook(ad_hd_covers);
    g_hd_parallel = ad_parallel;
    char path[1024];
    const char *e = getenv("AD_HD_ART"), *pack = getenv("GENESIS_HD_PACK"), *v = ad_port_setting("hd_art");
    path[0] = 0;
    if (e && *e) snprintf(path, sizeof path, "%s", e);
    else if (pack && *pack) {
        const char *s = strrchr(pack, '/'), *t = strrchr(pack, '\\');
        if (t > s) s = t;
        snprintf(path, sizeof path, "%.*sart.bin", s ? (int)(s - pack) + 1 : 0, pack);
    }
    s_on = !v || strcmp(v, "off") != 0;
    s_loaded = path[0] && load_art(path);
    if (s_loaded) {
        ad_ground_init();
        s_loaded = ad_ground_ready();
    }
    fprintf(stderr, "[ADS] HD art %s: %s\n", path[0] ? path : "(no file)", s_loaded ? s_on ? "on, F10 toggles" : "off, F10 toggles" : "not loaded");
    if (!s_loaded) return;
    load_han();
    load_card();
    gvdp_hd_set_smooth(s_on);
    genesis_hd_set_row_hook(row_hook, NULL);
    g_hd_toggle_hook = ad_hd_toggle;
}
