/*
 * ad_sea.c - ships, the water round them, gunfire and hits of the sea battles (docs/notes/hd-art.md, "Ships", "Sea").
 *
 * Pictures only: tools/hd/ships.py draws every ship once for each side of the field, with the turrets at rest, half way and on
 * the enemy, and tells where its muzzles, funnels and the like are; tools/hd/smoke.py makes the clouds and the thrown-up water.
 * What happens, and when, is read from the game by ad_hd.c.
 */
#include "ad_sea.h"
#include "ad_hd.h"

#include <stdio.h>
#include <stdlib.h>

#define FIELD_W 1280
#define FIELD_H 728
#define HORIZON 330                             /* tools/hd/ships.py */

typedef struct { int x, y, w, h; uint32_t *px; } Layer;
typedef struct {
    unsigned type;
    int low;
    Layer pose[3], under, foam;
    float cx, hy, f, high, x0, dist, ax, ay, stem;      /* the camera, ships.py: blob */
    const int16_t *pt[SEA_LISTS];
    int n[SEA_LISTS];
    float push;                                 /* how hard the last salvo lit it, 1 -> 0 */
} Ship;
static Ship s_ship[2];
static uint8_t s_lace[256][256];
static int s_rough, s_ice, s_time;
static const uint16_t *s_tint;

/* ---- pictures packed by ships.py ---- */

static void unpack(uint32_t *d, int w, int h, const uint8_t *b)
{
    for (int y = 0; y < h; y++, d += w)
        for (int x = 0; x < w; ) {
            unsigned v = b[0] | (unsigned)b[1] << 8, kind = v >> 14, n = v & 0x3FFFu;
            b += 2;
            if (!n || x + (int)n > w) return;
            if (kind == 1) for (unsigned i = 0; i < n; i++, b += 3) d[x + (int)i] = 0xFF000000u | (uint32_t)b[2] << 16 | (uint32_t)b[1] << 8 | b[0];
            else if (kind == 2) for (unsigned i = 0; i < n; i++, b += 4) d[x + (int)i] = (uint32_t)b[3] << 24 | (uint32_t)b[2] << 16 | (uint32_t)b[1] << 8 | b[0];
            else if (kind == 3) memset(d + x, 0, n * sizeof *d);
            x += (int)n;
        }
}

static void drop(Ship *s)
{
    for (int i = 0; i < 3; i++) free(s->pose[i].px);
    free(s->under.px);
    free(s->foam.px);
    memset(s, 0, sizeof *s);
}

int ad_sea_ship(int right, unsigned type, int low)
{
    Ship *s = &s_ship[right];
    char name[24];
    snprintf(name, sizeof name, "ship%u%s_%d", type, low ? "t" : "", right);
    const Image *im = ad_image(name);
    drop(s);
    if (!im) return 0;
    const uint8_t *b = (const uint8_t *)im->px;
    const int32_t *h = (const int32_t *)(const void *)im->px;
    if (h[0] != 0x32504853 || h[1] != 5 || h[2] != SEA_LISTS) return 0;
    Layer *to[5] = { &s->pose[0], &s->pose[1], &s->pose[2], &s->under, &s->foam };
    for (int i = 0; i < 5; i++) {
        const int32_t *q = h + 12 + 6 * i;
        size_t size = (size_t)(q[2] * q[3]);
        *to[i] = (Layer){ q[0], q[1], q[2], q[3], calloc(size, sizeof(uint32_t)) };
        if (!to[i]->px) { drop(s); return 0; }
        if (i == 1 || i == 2) memcpy(to[i]->px, s->pose[0].px, size * sizeof(uint32_t));
        unpack(to[i]->px, q[2], q[3], b + q[5]);
    }
    for (int i = 0; i < SEA_LISTS; i++) { s->n[i] = h[42 + 2 * i]; s->pt[i] = (const int16_t *)(const void *)(b + h[43 + 2 * i]); }
    memcpy(&s->cx, h + 3, 9 * sizeof(float));
    s->type = type;
    s->low = low;
    return 1;
}

int ad_sea_points(int right, int list) { return s_ship[right].type ? s_ship[right].n[list] : 0; }
SeaPoint ad_sea_point(int right, int list, int i)
{
    const Ship *s = &s_ship[right];
    if (!s->type || !s->n[list]) return (SeaPoint){ right ? 960.0f : 320.0f, 560, 6 };
    const int16_t *p = s->pt[list] + 4 * ((unsigned)i % (unsigned)s->n[list]);
    return (SeaPoint){ p[0], p[1], (float)p[2] / 16 };
}

/* ---- the sea ---- */

const Image *ad_sea_backdrop(int kind)
{
    static const char *const name[] = { NULL, "sea_rough", "sea_ice", "sea_harbour" };
    static Image made[4];
    const Image *sky = ad_image(kind < SEA_HARBOUR ? "bg_sea" : "bg_port"), *im;
    if (kind == SEA_FAIR || !sky) return sky;
    if (made[kind].px) return &made[kind];
    if (!(im = ad_image(name[kind])) || sky->w != FIELD_W || sky->h != FIELD_H) return sky;
    /* packed: the first row, then three bytes a pixel down to the lower edge */
    const uint8_t *b = (const uint8_t *)im->px;
    int top = b[0] | b[1] << 8;
    if (top >= FIELD_H || 4 + (size_t)(FIELD_W * (FIELD_H - top)) * 3 > (size_t)im->w * (size_t)im->h * 4) return sky;     /* a damaged file must not end the game */
    uint32_t *px = malloc(FIELD_W * FIELD_H * sizeof *px);
    if (!px) return sky;
    uint32_t what = kind == SEA_ICE ? 0xFB000000u : 0xFC000000u;
    memcpy(px, sky->px, (size_t)(FIELD_W * top) * sizeof *px);
    b += 4;
    for (int i = FIELD_W * top; i < FIELD_W * FIELD_H; i++, b += 3) px[i] = what | (uint32_t)b[2] << 16 | (uint32_t)b[1] << 8 | b[0];
    made[kind].w = FIELD_W; made[kind].h = FIELD_H; made[kind].px = px;
    return &made[kind];
}

static float wrapped(float x, float y, int period, unsigned seed)
{
    int xi = (int)floorf(x), yi = (int)floorf(y);
    float u = x - (float)xi, w = y - (float)yi;
    u = u * u * (3 - 2 * u); w = w * w * (3 - 2 * w);
#define R(a, b) rnd(((a) % period + period) % period, ((b) % period + period) % period, seed)
    float p = R(xi, yi), q = R(xi + 1, yi), r = R(xi, yi + 1), t = R(xi + 1, yi + 1);
#undef R
    return (p + (q - p) * u) * (1 - w) + (r + (t - r) * u) * w;
}
static void make_lace(void)
{
    if (s_lace[7][7] | s_lace[90][31]) return;
    for (int y = 0; y < 256; y++) for (int x = 0; x < 256; x++) {
        float fx = (float)x, fy = (float)y;
        float bend = wrapped(fx / 16, fy / 16, 16, 301) * 9;
        float web = 1 - fabsf(wrapped(fx / 8 + bend * .12f, fy / 8 + bend * .10f, 32, 302) * 2 - 1);
        float v = web * web * .55f + wrapped(fx / 4, fy / 4, 64, 303) * .25f + wrapped(fx / 32, fy / 32, 8, 304) * .32f;
        s_lace[y][x] = (uint8_t)(v < 0 ? 0 : v > 1 ? 255 : v * 255);
    }
}

typedef struct { const Canvas *c; const Ship *s; int dx; } Job;
static uint32_t between(const Layer *l, int x, int y)               /* half sized pictures: x, y in full pixels from its corner */
{
    int i = x >> 1, j = y >> 1, i1 = i + (x & 1 && i + 1 < l->w), j1 = j + (y & 1 && j + 1 < l->h);
    uint32_t p[4] = { l->px[j * l->w + i], l->px[j * l->w + i1], l->px[j1 * l->w + i], l->px[j1 * l->w + i1] }, out = 0;
    unsigned a = 0, k[3] = { 0, 0, 0 };
    for (int n = 0; n < 4; n++) {
        unsigned q = p[n] >> 24;
        a += q;
        for (int m = 0; m < 3; m++) k[m] += (p[n] >> (8 * m) & 255u) * q;
    }
    if (!a) return 0;
    for (int m = 0; m < 3; m++) out |= (k[m] / a) << (8 * m);
    return out | (a / 4) << 24;
}
/* The pattern of foam at u, v (1/256 of its cells). */
static int lace(int u, int v)
{
    int i = u >> 8 & 255, j = v >> 8 & 255, i1 = (i + 1) & 255, j1 = (j + 1) & 255, a = u & 255, b = v & 255;
    return ((s_lace[j][i] * (256 - a) + s_lace[j][i1] * a) * (256 - b) + (s_lace[j1][i] * (256 - a) + s_lace[j1][i1] * a) * b) >> 16;
}
static void water_row(void *ctx, int j)
{
    const Job *q = ctx;
    const Ship *s = q->s;
    const Layer *u = &s->under, *f = &s->foam;
    int Y = f->y + j, x0 = f->x + q->dx, from = x0 < 0 ? -x0 : 0, to = x0 + 2 * f->w > q->c->w ? q->c->w - x0 : 2 * f->w;
    if (Y < 0 || Y >= q->c->h || Y <= HORIZON) return;
    uint32_t *d = &q->c->px[Y * q->c->stride + x0];
    float t = (float)s_time, wide = 1.2f + (float)(Y - HORIZON) * .008f * (s_rough ? 2.2f : 1);
    int slip = (int)lrintf((sinf((float)Y * .42f + t * .06f) + .6f * sinf((float)Y * .19f - t * .043f)) * wide);
    unsigned mirror = s_ice ? 90 : s_rough ? 150 : 256;
    /* metres behind the stem and to port at the row's first pixel, and what a pixel adds to them */
    float away = s->f * s->high / ((float)Y + .5f - s->hy), step = away / s->f, wx = ((float)f->x + .5f - s->cx) * step - s->x0, wy = s->dist - away;
    float aft = s->stem - (wx * s->ax + wy * s->ay), port = wx * s->ay - wy * s->ax;
    const float cell = 2.6f * 256;
    int U = (int)(aft * cell), V = (int)(port * cell), dU = (int)(-step * s->ax * cell), dV = (int)(step * s->ay * cell), run = s_time * 110;
    for (int i = from; i < to; i++) {
        int k = i + slip;
        if (k >= 0 && k < 2 * u->w) {
            uint32_t p = between(u, k, j);
            if (p >> 24) d[i] = mix(d[i], p, (p >> 24) * mirror >> 8);
        }
        int e = i >> 1, g = j >> 1, e1 = e + (i & 1 && e + 1 < f->w), g1 = (g + (j & 1 && g + 1 < f->h)) * f->w;
        g *= f->w;
        int a = (int)((f->px[g + e] >> 24) + (f->px[g + e1] >> 24) + (f->px[g1 + e] >> 24) + (f->px[g1 + e1] >> 24)) / 4;
        if (a < 6) continue;
        int U1 = U + dU * i, V1 = V + dV * i;
        if (s_ice) {                            /* a lane of open water, broken pieces at its rim */
            int n = lace(U1 / 2, V1 / 2), m = (a * 2 + n / 2 - 120) * 4;
            if (m <= 0) continue;
            unsigned l = 200 + (unsigned)n / 2;
            if (m < 170) d[i] = mix(d[i], n > 128 ? 0xF4F8FCu : 0x8FB0C4u, 150);
            else d[i] = mix(d[i], light(0xFF2C5068u, l, l, l), m > 400 ? 236 : 190);
            continue;
        }
        int n = (lace(U1 - run, V1) * 5 + lace(U1 * 2 - run * 3 / 2 + 9000, V1 * 2 + 5000) * 3) >> 3, m = (a + a / 2 + n - 238) * 5 / 2;
        if (m <= 0) continue;
        if (m > a + 24) m = a + 24;
        unsigned l = 206 + (unsigned)n / 5;
        d[i] = mix(d[i], light(0xFFF0F7FAu, s_tint ? l * s_tint[0] >> 8 : l, s_tint ? l * s_tint[1] >> 8 : l, s_tint ? l * s_tint[2] >> 8 : l), m > 236 ? 236 : (unsigned)m);
    }
}
void ad_sea_draw_water(const Canvas *c, int right, int dx)
{
    Job q = { c, &s_ship[right], dx };
    if (!q.s->type || dx <= -FIELD_W || dx >= FIELD_W) return;
    ad_parallel(2 * q.s->foam.h, water_row, &q);
}

/* Up and down with the swell; ice holds a ship still. */
static float swell(int right)
{
    float t = (float)s_time + (float)right * 71;
    return s_ice ? 0 : s_rough ? sinf(t * .038f) * 5 + sinf(t * .021f) * 2.5f : sinf(t * .030f) * 1.7f;
}

void ad_sea_draw_ship(const Canvas *c, int right, int dx, int pose)
{
    const Ship *s = &s_ship[right];
    if (!s->type) return;
    const Layer *l = &s->pose[pose < 0 || pose > 2 ? 0 : pose];
    int up = (int)lrintf(swell(right));
    uint16_t t[3] = { 256, 256, 256 };
    for (int k = 0; k < 3; k++) t[k] = (uint16_t)((s_tint ? s_tint[k] : 256u) * (256u + (unsigned)(s->push * (k == 0 ? 62 : k == 1 ? 40 : 8))) >> 8);
    int plain = t[0] == 256 && t[1] == 256 && t[2] == 256;
    int from = l->x + dx < 0 ? -(l->x + dx) : 0, to = l->x + dx + l->w > c->w ? c->w - l->x - dx : l->w;
    for (int j = 0; j < l->h; j++) {
        int Y = l->y + j + up;
        if (Y < 0 || Y >= c->h) continue;
        const uint32_t *p = &l->px[j * l->w];
        uint32_t *d = &c->px[Y * c->stride + l->x + dx];
        for (int i = from; i < to; i++) {
            unsigned a = p[i] >> 24;
            if (!a || Y > s->pt[SEA_FLOOR][4 * i + 1]) continue;
            uint32_t q = plain ? p[i] : light(p[i], t[0], t[1], t[2]);
            d[i] = a == 255 ? q | 0xFF000000u : mix(d[i], q, a + (a >> 7));
        }
    }
}

/* ---- smoke, fire, thrown-up water ---- */

static uint32_t flame(float h)
{
    static const float at[5] = { 0, .25f, .5f, .75f, 1 };
    static const uint8_t col[5][3] = { { 60, 30, 22 }, { 176, 52, 14 }, { 238, 116, 22 }, { 255, 188, 66 }, { 255, 244, 196 } };
    if (h >= 1) h = .999f;
    int i = (int)(h * 4);
    float k = (h - at[i]) * 4;
    uint32_t out = 0;
    for (int m = 0; m < 3; m++) out = out << 8 | (uint32_t)((float)col[i][m] + ((float)col[i + 1][m] - (float)col[i][m]) * k);
    return out;
}
/* One cloud: r = half its size; heat 0 smoke .. 1 all fire; alpha 0-256. */
static void cloud(const Canvas *c, unsigned which, float x, float y, float r, uint32_t smoke, float heat, float alpha, int flip)
{
    static const Image *im[8];
    char name[8];
    which &= 7u;
    if (!im[which]) { snprintf(name, sizeof name, "puff%u", which); if (!(im[which] = ad_image(name))) return; }
    const Image *m = im[which];
    if (r < 1.5f || alpha < 3) return;
    uint32_t fire[17];
    if (heat > 0) for (int i = 0; i < 17; i++) fire[i] = flame(heat * 1.25f - .42f + (float)i / 16 * .5f);
    int x0 = (int)floorf(x - r), y0 = (int)floorf(y - r), n = (int)(2 * r) + 1, step = (int)((float)((m->w - 1) << 8) / (float)n);
    unsigned al = (unsigned)(alpha > 256 ? 256 : alpha), sr = smoke >> 16 & 255u, sg = smoke >> 8 & 255u, sb = smoke & 255u;
    if (s_tint) { sr = sr * s_tint[0] >> 8; sg = sg * s_tint[1] >> 8; sb = sb * s_tint[2] >> 8; }
    int i0 = x0 < 0 ? -x0 : 0, i1 = x0 + n > c->w ? c->w - x0 : n;
    for (int j = 0; j < n; j++) {
        int Y = y0 + j, v = j * step, vf = v & 255;
        if (Y < 0 || Y >= c->h) continue;
        const uint32_t *a = &m->px[(v >> 8) * m->w], *b = a + m->w;
        uint32_t *d = &c->px[Y * c->stride + x0];
        for (int i = i0; i < i1; i++) {
            int u = (flip ? n - 1 - i : i) * step, uf = u & 255, k = u >> 8;
            uint32_t p00 = a[k], p01 = a[k + 1], p10 = b[k], p11 = b[k + 1];
            if (!((p00 | p01 | p10 | p11) >> 24)) continue;
#define TWO(s) (unsigned)((((int)(p00 >> (s) & 255u) * (256 - uf) + (int)(p01 >> (s) & 255u) * uf) * (256 - vf) + ((int)(p10 >> (s) & 255u) * (256 - uf) + (int)(p11 >> (s) & 255u) * uf) * vf) >> 16)
            unsigned A = TWO(24) * al >> 8, L = TWO(16);
            if (!A) continue;
            uint32_t q;
            if (heat > 0) {
                unsigned h = TWO(8);
                uint32_t f = fire[h >> 4];
                float w = heat * 1.5f + (float)h / 255 - .75f;          /* fire breaks through where the picture says so */
                unsigned W = w <= 0 ? 0 : w >= 1 ? 256 : (unsigned)(w * 256), dim = 84 + L * 3 / 4;
                q = mix((sr * dim >> 8) << 16 | (sg * dim >> 8) << 8 | (sb * dim >> 8), f, W);
            } else {
                unsigned dim = 84 + L * 3 / 4;
                q = (sr * dim >> 8) << 16 | (sg * dim >> 8) << 8 | (sb * dim >> 8);
            }
#undef TWO
            d[i] = mix(d[i], q, A + (A >> 7));
        }
    }
}

/* Warm light in the air round a flash. */
static void glow(const Canvas *c, float x, float y, float r, unsigned a)
{
    int R = (int)r;
    for (int j = -R; j <= R; j++) for (int i = -R; i <= R; i++) {
        float d = 1 - (float)(i * i + j * j) / (r * r);
        int X = (int)x + i, Y = (int)y + j;
        if (d <= 0 || X < 0 || Y < 0 || X >= c->w || Y >= c->h) continue;
        uint32_t *p = &c->px[Y * c->stride + X];
        unsigned k = (unsigned)((float)a * d * d), r_ = (*p >> 16 & 255u) + k, g = (*p >> 8 & 255u) + k * 3 / 5, b = (*p & 255u) + k / 6;
        *p = 0xFF000000u | (r_ > 255 ? 255 : r_) << 16 | (g > 255 ? 255 : g) << 8 | (b > 255 ? 255 : b);
    }
}

static void column(const Canvas *c, float x, float y, float size, float stage, int flip)
{
    int i = (int)stage;
    float part = stage - (float)i;
    for (int n = 0; n < 2; n++) {
        char name[12];
        snprintf(name, sizeof name, "column%d", i + n);
        const Image *im = i + n < 10 ? ad_image(name) : NULL;
        unsigned al = (unsigned)(256 * (n ? part : 1 - part * part));
        if (!im || al < 8) continue;
        int w = (int)((float)im->w * size * 1.25f), h = (int)((float)im->h * size), x0 = (int)(x - (float)w * .5f), y0 = (int)(y - (float)h * .965f);
        if (w < 3 || h < 3) return;
        int step = ((im->w - 1) << 8) / w, down = ((im->h - 1) << 8) / h;
        for (int j = 0; j < h; j++) for (int q = 0; q < w; q++) {
            int X = x0 + q, Y = y0 + j;
            if (X < 0 || Y < 0 || X >= c->w || Y >= c->h) continue;
            uint32_t p = im->px[(j * down + 128 >> 8) * im->w + ((flip ? w - 1 - q : q) * step + 128 >> 8)];
            unsigned a = (p >> 24) * al >> 8;
            if (!a) continue;
            if (s_tint) p = light(p, s_tint[0], s_tint[1], s_tint[2]);
            uint32_t *d = &c->px[Y * c->stride + X];
            *d = mix(*d, p, a + (a >> 7));
        }
    }
}

enum { F_NONE, F_GUN, F_BURST, F_COLUMN, F_FIRE };
typedef struct { int what, age, side, behind; float x, y, cs, sn, k, power; unsigned seed; } Fx;
#define FXS 96
static Fx s_fx[FXS];

static Fx *new_fx(int what, int right, float x, float y, float k, float power)
{
    static unsigned count;
    Fx *f = &s_fx[0];
    for (int i = 0; i < FXS; i++) {
        if (!s_fx[i].what) { f = &s_fx[i]; break; }
        if (s_fx[i].what != F_FIRE && s_fx[i].age > f->age) f = &s_fx[i];
    }
    *f = (Fx){ what, 0, right, 0, x, y, 1, 0, k, power, ++count * 37u };
    return f;
}

void ad_sea_start(int rough, int ice, const uint16_t *tint)
{
    memset(s_fx, 0, sizeof s_fx);
    drop(&s_ship[0]);
    drop(&s_ship[1]);
    make_lace();
    s_rough = rough; s_ice = ice; s_tint = tint;
    s_time = 0;
}

void ad_sea_gun(int right, float x, float y, float cs, float sn, float k, float power)
{
    Fx *f = new_fx(F_GUN, right, x, y, k, power);
    f->cs = cs; f->sn = sn;
    s_ship[right].push = 1;
}

void ad_sea_burst(int right, int place, float power)
{
    SeaPoint p = ad_sea_point(right, SEA_HITS, place);
    new_fx(F_BURST, right, p.x, p.y, p.k, power);
    if (s_ship[right].low) return;                      /* the sea puts out what burns on a submarine */
    int n = 0;
    for (int i = 0; i < FXS; i++) if (s_fx[i].what == F_FIRE && s_fx[i].side == right) { n++; if (fabsf(s_fx[i].x - p.x) + fabsf(s_fx[i].y - p.y) < 40) return; }
    if (n < 4) { Fx *f = new_fx(F_FIRE, right, p.x, p.y, p.k, power); f->age = -14; }
}

void ad_sea_column(int right, float x, float y, float size, int behind)
{
    new_fx(F_COLUMN, right, x, y, 1, size)->behind = behind;
}

void ad_sea_tick(int ticks)
{
    s_time += ticks;
    for (int r = 0; r < 2; r++) { s_ship[r].push -= (float)ticks / 7; if (s_ship[r].push < 0) s_ship[r].push = 0; }
    for (int i = 0; i < FXS; i++) {
        Fx *f = &s_fx[i];
        if (f->what) f->age += ticks;
        if ((f->what == F_GUN && f->age > 74) || (f->what == F_BURST && f->age > 58) || (f->what == F_COLUMN && f->age > 56)) f->what = F_NONE;
    }
}

static void draw_gun(const Canvas *c, const Fx *f, float dx)
{
    float t = (float)f->age / 74, out = 1 - (1 - t) * (1 - t) * (1 - t), L = 5.6f * f->k * powf(f->power, .55f), x = f->x + dx, y = f->y;
    for (int i = 0; i < 5; i++) {               /* powder smoke: rolls out ahead, rises, thins */
        float u = (.18f + .30f * (float)i) * L * (.35f + 1.05f * out), r = L * (.15f + .36f * out) * (.75f + .10f * (float)i) * (.85f + .3f * rnd(i, (int)f->seed, 201));
        float X = x + f->cs * u + (rnd(i, (int)f->seed, 202) - .5f) * L * .25f * out, Y = y + f->sn * u - out * L * (.16f + .26f * rnd(i, (int)f->seed, 203));
        cloud(c, f->seed + (unsigned)i, X, Y, r, f->age < 9 ? 0xE2BC86u : 0xD0CABEu, f->age < 9 ? .52f - .05f * (float)f->age : 0, 215 * powf(1 - t, 1.5f), i & 1);
    }
    if (f->age < 8) {
        float a = (float)f->age, k = a < 3 ? .75f + .12f * a : 1 - (a - 3) * .14f;
        glow(c, x + f->cs * L * .4f, y + f->sn * L * .4f, L * 1.5f, (unsigned)(74 * k));
        for (int i = 0; i < 4; i++) {
            float u = (.10f + .26f * (float)i) * L * k, r = L * k * (i == 0 ? .13f : i == 1 ? .21f : i == 2 ? .20f : .13f);
            cloud(c, f->seed + 3u + (unsigned)i, x + f->cs * u, y + f->sn * u, r * 1.25f, 0xE07818u, .92f - .07f * a, 250, i & 1);
        }
        ellipse(c, x + f->cs * L * .16f * k, y + f->sn * L * .16f * k, L * .17f * k, L * .055f * k, 0xFFFBE8u, (unsigned)(250 * k));
    }
}

static void draw_burst(const Canvas *c, const Fx *f, float dx, float dy)
{
    float t = (float)f->age / 58, R = f->k * 3.3f * powf(f->power, .42f), x = f->x + dx, y = f->y + dy;
    float grow = 1 - (1 - t) * (1 - t) * (1 - t), heat = 1.0f - (float)f->age / 25;
    if (f->age < 9) glow(c, x, y, R * 3.0f, (unsigned)(120 - f->age * 13));
    for (int i = 5; i >= 0; i--) {              /* the hot middle last, dark smoke round it */
        float a = rnd(i, (int)f->seed, 211) * 6.28f, d = R * (.15f + .75f * grow) * (i ? 1 : 0), hot = heat * (i ? .92f - .09f * (float)i : 1.15f);
        cloud(c, f->seed + (unsigned)i, x + cosf(a) * d, y + sinf(a) * d * .75f - grow * R * (.35f + .85f * rnd(i, (int)f->seed, 212)),
              R * (.60f + .46f * grow) * (.8f + .4f * rnd(i, (int)f->seed, 213)), 0x57504Au, hot > .04f ? hot : 0, 245 * powf(1 - t, .8f), i & 1);
    }
    if (f->age < 7) ellipse(c, x, y - R * .1f, R * (.62f - .05f * (float)f->age), R * (.50f - .04f * (float)f->age), 0xFFF9DCu, (unsigned)(250 - f->age * 30));
    if (f->age < 34) for (int i = 0; i < 11; i++) {                /* pieces and sparks */
        float a = -2.9f + rnd(i, (int)f->seed, 214) * 2.7f, v = R * (.05f + .085f * rnd(i, (int)f->seed, 215)), q = (float)f->age;
        float X = x + cosf(a) * v * q, Y = y + sinf(a) * v * q + .055f * q * q;
        if (f->age < 20) ellipse(c, X, Y, 1.4f + f->k * .12f, 1.2f + f->k * .10f, i & 1 ? 0xFFD27Au : 0xFF9A30u, (unsigned)(250 - q * 9));
        else ellipse(c, X, Y, 1.6f, 1.4f, 0x26262Au, 200);
    }
}

static void draw_fire(const Canvas *c, const Fx *f, float dx, float dy)
{
    if (f->age <= 0) return;
    float in = f->age < 30 ? (float)f->age / 30 : 1, k = f->k * 1.25f * powf(f->power, .3f), x = f->x + dx, y = f->y + dy;
    for (int i = 0; i < 9; i++) {
        float p = (float)f->age * .0085f + (float)i / 9, turn = floorf(p), q = p - turn;
        if (p < 1 && q * 90 > (float)f->age) continue;
        int n = (int)turn * 9 + i;
        float up = k * 15 * powf(q, .8f), side = k * 5.5f * q * q + sinf(q * 5 + (float)n) * k * .6f;
        cloud(c, (unsigned)n + f->seed, x + side, y - up - k * .4f, k * (1.15f + 3.1f * q), 0x4E4A48u, 0, 205 * in * powf(1 - q, .9f) * (q < .1f ? q * 10 : 1), n & 1);
    }
    for (int i = 0; i < 3; i++) {
        float p = (float)(f->age + i * 9) / 27, q = p - floorf(p);
        int n = (int)p * 3 + i;
        cloud(c, (unsigned)n + 1u + f->seed, x + (rnd(n, 3, 221) - .5f) * k * 1.3f, y - q * k * 1.7f, k * (1.05f - .45f * q), 0x5A4030u, .66f - .34f * q, 235 * in * (1 - q * q), n & 1);
    }
}

void ad_sea_draw_effects(const Canvas *c, int behind, const int dx[2])
{
    float up[2] = { swell(0), swell(1) };
    for (int i = 0; i < FXS && !behind; i++) if (s_fx[i].what == F_FIRE) draw_fire(c, &s_fx[i], (float)dx[s_fx[i].side], up[s_fx[i].side]);
    for (int i = 0; i < FXS; i++) {
        const Fx *f = &s_fx[i];
        if (f->what == F_COLUMN && f->behind == behind) column(c, f->x + (float)dx[f->side], f->y, f->power, (float)f->age / 5.7f, (int)(f->seed / 37u) & 1);
        else if (behind) continue;
        else if (f->what == F_BURST) draw_burst(c, f, (float)dx[f->side], up[f->side]);
        else if (f->what == F_GUN) draw_gun(c, f, (float)dx[f->side]);
    }
}

/* The track of a torpedo, (x, y)[0] its head: a line of bubbles that widens and fades. */
void ad_sea_draw_wake(const Canvas *c, const float *x, const float *y, int n, float k)
{
    for (int i = 0; i + 1 < n; i++) {
        float a = x[i], b = x[i + 1], len = fabsf(b - a);
        for (int s = 0; s < (int)len + 1; s++) {
            float t = len > 0 ? (float)s / len : 0, X = a + (b - a) * t, Y = y[i] + (y[i + 1] - y[i]) * t, age = ((float)i + t) / 28;
            float half = (.55f + 1.7f * age) * k * .6f;
            for (int j = (int)-half - 1; j <= (int)half + 1; j++) {
                float e = 1 - fabsf((float)j) / (half + 1);
                int q = s_lace[((int)Y + j) * 5 & 255][(int)X * 2 & 255], v = (int)(e * 380 * (1 - .8f * age)) + q - 190;
                if (v > 0) blend(c, (int)X, (int)Y + j, 0xEAF4F8u, (unsigned)(v > 225 ? 225 : v));
            }
        }
    }
    if (n > 1) {
        float f = x[0] > x[1] ? 1.0f : -1.0f;
        for (int i = 0; i < (int)(k * 6); i++) for (int j = -1; j <= 1; j++) blend(c, (int)(x[0] + f * (float)i), (int)y[0] + j, 0x10303Eu, 120);
        ellipse(c, x[0] + f * k * 5.5f, y[0], k * .9f, k * .35f, 0xF2F8FAu, 235);
    }
}
