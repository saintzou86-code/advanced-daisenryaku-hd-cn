/*
 * ad_fx.c - fire, smoke and earth of the battles (docs/notes/hd-art.md, "Fire and smoke").
 *
 * The pictures are small fluid simulations, computed beforehand: fx_<kind><variant>_<frame>. A frame shows the step s_step[frame] of
 * its simulation, one step lasts about a V-int. Here they are placed, scaled, played, and get their flash, splinters and light.
 */
#include "ad_fx.h"

#include <stdio.h>
#include <stdlib.h>

void ad_parallel(int n, void (*fn)(void *ctx, int i), void *ctx);       /* ad_pool.c */

#define FRAMES 22
static const uint8_t s_step[FRAMES + 1] = { 0, 1, 2, 3, 4, 6, 8, 10, 12, 14, 17, 20, 23, 26, 30, 34, 38, 43, 48, 54, 60, 67, 75 };
/* speed: steps per V-int; from / to: V-ints between which it fades out; ax, ay: the place in the picture that (x, y) names */
static const struct { const char *name; int variants; float speed, from, to, ax, ay; } s_kind[FX_KINDS] = {
    [FX_TANK]   = { "tank",   2, .95f, 22, 46, .5f, 1 },
    [FX_AIR]    = { "air",    2, .95f, 26, 54, .5f, .5f },
    [FX_EARTH]  = { "earth",  2, 1.05f, 26, 50, .5f, 1 },
    [FX_BOMB]   = { "bomb",   1, .95f, 24, 52, .5f, 1 },
    [FX_MUZZLE] = { "muzzle", 1, .9f, 20, 44, .9f, .5f },
};
typedef struct { int what, rank, flip; float x, y, size, age, angle; unsigned seed; } Fx;
#define FXS 640
static Fx s_fx[FXS], *s_newest;
static const uint16_t *s_tint;

static const Image *frame_of(int what, unsigned variant, int frame)
{
    static const Image *im[FX_KINDS][2][FRAMES];
    static uint8_t asked[FX_KINDS][2][FRAMES];
    if (!asked[what][variant][frame]) {
        char name[24];
        snprintf(name, sizeof name, "fx_%s%u_%02d", s_kind[what].name, variant, frame);
        im[what][variant][frame] = ad_image(name);
        asked[what][variant][frame] = 1;
    }
    return im[what][variant][frame];
}

/* ---- drawing ---- */

typedef struct { const Canvas *c; const Image *im; int x0, y0, w, h; unsigned alpha; float u, v, ux, vx, uy, vy; } Placed;      /* picture place of (x0, y0), its way per column and row */
/* Four neighbours of a straight-alpha picture; the colours count by their alpha. */
static inline uint32_t between(uint32_t a, uint32_t b, uint32_t p, uint32_t q, unsigned u, unsigned v)
{
    unsigned wa = (256 - u) * (256 - v) * (a >> 24) >> 8, wb = u * (256 - v) * (b >> 24) >> 8, wp = (256 - u) * v * (p >> 24) >> 8, wq = u * v * (q >> 24) >> 8, sum = wa + wb + wp + wq;
    if (sum < 256) return 0;
#define PART(s) ((((a >> (s)) & 255u) * wa + ((b >> (s)) & 255u) * wb + ((p >> (s)) & 255u) * wp + ((q >> (s)) & 255u) * wq) / sum)
    return (sum >> 8) << 24 | PART(16) << 16 | PART(8) << 8 | PART(0);
#undef PART
}
static void placed_row(void *ctx, int j)
{
    const Placed *s = ctx;
    int Y = s->y0 + j, W = s->im->w;
    if (Y < 0 || Y >= s->c->h) return;
    int from = s->x0 < 0 ? -s->x0 : 0;
    int u = (int)((s->u + s->uy * (float)j + s->ux * (float)from) * 256), v = (int)((s->v + s->vy * (float)j + s->vx * (float)from) * 256), du = (int)(s->ux * 256), dv = (int)(s->vx * 256);
    uint32_t *d = &s->c->px[Y * s->c->stride + s->x0];
    for (int i = from; i < s->w && s->x0 + i < s->c->w; i++, u += du, v += dv) {
        int k = u >> 8, l = v >> 8;
        if (k < 0 || l < 0 || k >= W - 1 || l >= s->im->h - 1) continue;
        const uint32_t *a = &s->im->px[l * W + k], *b = a + W;
        if (!((a[0] | a[1] | b[0] | b[1]) >> 24)) continue;
        uint32_t p = between(a[0], a[1], b[0], b[1], (unsigned)u & 255u, (unsigned)v & 255u);
        unsigned al = (p >> 24) * s->alpha >> 8;
        if (!al) continue;
        if (s_tint) p = light(p, s_tint[0], s_tint[1], s_tint[2]);
        d[i] = mix(d[i], p, al + (al >> 7));
    }
}
/* (ax, ay) of the picture comes to (x, y); it is turned round that place by `angle`, clockwise on the screen. */
static void placed(const Canvas *c, const Image *im, float x, float y, float ax, float ay, float size, int flip, float angle, float alpha)
{
    if (!im || alpha <= .01f || size < .02f || im->w < 3 || im->h < 3) return;
    float cs = cosf(angle), sn = sinf(angle), X0 = 1e9f, X1 = -1e9f, Y0 = 1e9f, Y1 = -1e9f, m = flip ? -1.0f : 1.0f;
    for (int n = 0; n < 4; n++) {
        float px = ((n & 1 ? 1 : 0) - ax) * (float)im->w * size * m, py = ((n & 2 ? 1 : 0) - ay) * (float)im->h * size, X = x + px * cs - py * sn, Y = y + px * sn + py * cs;
        if (X < X0) X0 = X;
        if (X > X1) X1 = X;
        if (Y < Y0) Y0 = Y;
        if (Y > Y1) Y1 = Y;
    }
    Placed s = { c, im, (int)floorf(X0), (int)floorf(Y0), (int)(X1 - X0) + 2, (int)(Y1 - Y0) + 2, (unsigned)(256 * (alpha > 1 ? 1 : alpha)), 0, 0, cs * m / size, -sn / size, sn * m / size, cs / size };
    float dx = (float)s.x0 - x, dy = (float)s.y0 - y;
    s.u = ax * (float)im->w + dx * s.ux + dy * s.uy; s.v = ay * (float)im->h + dx * s.vx + dy * s.vy;
    if (s.w * s.h > 9000) ad_parallel(s.h, placed_row, &s);
    else for (int j = 0; j < s.h; j++) placed_row(&s, j);
}

void ad_fx_line(const Canvas *c, float x0, float y0, float x1, float y1, float r, uint32_t col, float alpha)
{
    int X0 = (int)((x0 < x1 ? x0 : x1) - r - 1), X1 = (int)((x0 > x1 ? x0 : x1) + r + 2), Y0 = (int)((y0 < y1 ? y0 : y1) - r - 1), Y1 = (int)((y0 > y1 ? y0 : y1) + r + 2);
    if (X0 < 0) X0 = 0;
    if (Y0 < 0) Y0 = 0;
    if (X1 > c->w) X1 = c->w;
    if (Y1 > c->h) Y1 = c->h;
    float dx = x1 - x0, dy = y1 - y0, L = dx * dx + dy * dy + 1e-6f;
    for (int y = Y0; y < Y1; y++) for (int x = X0; x < X1; x++) {
        float t = (((float)x - x0) * dx + ((float)y - y0) * dy) / L;
        t = t < 0 ? 0 : t > 1 ? 1 : t;
        float u = (float)x - x0 - t * dx, v = (float)y - y0 - t * dy, d = 1 - (u * u + v * v) / (r * r);
        if (d > 0) blend(c, x, y, col, (unsigned)(256 * alpha * d * (.10f + .90f * t)));
    }
}

/* Warm light on what lies round a fire. */
void ad_fx_light(const Canvas *c, float x, float y, float rx, float ry, float k)
{
    if (k <= .01f) return;
    int X0 = (int)(x - rx), X1 = (int)(x + rx), Y0 = (int)(y - ry), Y1 = (int)(y + ry);
    if (X0 < 0) X0 = 0;
    if (Y0 < 0) Y0 = 0;
    if (X1 > c->w) X1 = c->w;
    if (Y1 > c->h) Y1 = c->h;
    for (int Y = Y0; Y < Y1; Y++) for (int X = X0; X < X1; X++) {
        float u = ((float)X - x) / rx, v = ((float)Y - y) / ry, d = 1 - u * u - v * v;
        if (d <= 0) continue;
        unsigned g = (unsigned)(256 * k * d * d);
        uint32_t *p = &c->px[Y * c->stride + X];
        unsigned r = *p >> 16 & 255u, G = *p >> 8 & 255u, b = *p & 255u;
        r += (r * 140u + 5200u) * g >> 16; G += (G * 96u + 3000u) * g >> 16; b += (b * 40u + 700u) * g >> 16;
        *p = 0xFF000000u | (r > 255 ? 255 : r) << 16 | (G > 255 ? 255 : G) << 8 | (b > 255 ? 255 : b);
    }
}

int ad_fx_show(const Canvas *c, int what, float age, float x, float y, float size, int flip, float angle, unsigned seed, float alpha)
{
    float t = age * s_kind[what].speed, to = s_kind[what].to, from = s_kind[what].from;
    if (age < 0) return 1;
    if (age >= to || t >= s_step[FRAMES]) return 0;
    int i = 0;
    while (i < FRAMES - 1 && s_step[i + 1] <= t) i++;
    unsigned v = seed % (unsigned)s_kind[what].variants;
    if (age > from) alpha *= (to - age) / (to - from);
    placed(c, frame_of(what, v, i), x, y, s_kind[what].ax, s_kind[what].ay, size, flip, angle, alpha);
    return 1;
}

/* The flash with its rays, then glowing splinters and pieces; k = size, up: the middle of the fire above (x, y). */
static void sparks(const Canvas *c, float x, float y, float k, float age, unsigned seed, int ground)
{
    int s = (int)seed;
    float up = ground ? 18 * k : 0;
    if (age < 5) {
        float f = 1 - age / 5;
        ad_fx_light(c, x, y - up, 74 * k, 60 * k, 3.2f * f * f);
        for (int i = 0; i < 11; i++) {
            float a = ground ? -3.02f + 2.9f * rnd(i, s, 301) : 6.28f * rnd(i, s, 301), L = (26 + 46 * rnd(i, s, 302)) * k * (.7f + .2f * age);
            ad_fx_line(c, x + cosf(a) * L, y - up + sinf(a) * L, x + cosf(a) * 7 * k, y - up + sinf(a) * 7 * k, 1.9f * k + .4f, 0xFFF4D2u, .9f * f);
        }
    }
    float e = (1 - expf(-.05f * age)) / .05f, slow = expf(-.05f * age);
    for (int i = 0; i < 22; i++) {
        float life = 13 + 26 * rnd(i, s, 303);
        if (age > life) continue;
        float a = ground ? -3.0f + 2.86f * rnd(i, s, 304) : 6.28f * rnd(i, s, 304), v = (1.7f + 3.7f * powf(rnd(i, s, 305), 1.5f)) * k, g = .10f * k;
        float vx = cosf(a) * v, vy = sinf(a) * v, X = x + vx * e, Y = y - up + vy * e + g * age * age * .5f, h = 1 - age / life;
        if (ground && Y > y - 1) continue;
        vx *= slow; vy = vy * slow + g * age;
        if (i < 13) ad_fx_line(c, X - vx * 2, Y - vy * 2, X, Y, 1.1f * k + .35f, 0xFF0000u | (unsigned)(120 + 110 * h) << 8 | (unsigned)(30 + 120 * h * h), .25f + .75f * h);
        else ad_fx_line(c, X - vx * .6f, Y - vy * .6f, X, Y, (.9f + 1.7f * rnd(i, s, 306)) * k + .3f, 0x26221Eu, .9f * (h > .3f ? 1 : h / .3f));
    }
}

/* A gun fires: powder smoke, and for some V-ints the flame at the mouth. 0 = over. */
int ad_fx_muzzle(const Canvas *c, float a, float x, float y, float k, int flip, float angle, unsigned seed)
{
    int on = ad_fx_show(c, FX_MUZZLE, a, x, y, k, flip, angle, seed, 1);
    if (a < 0 || a >= 7) return on;
    float s = flip ? 1.0f : -1.0f, q = 1 - a / 8, cs = s * cosf(angle), sn = s * sinf(angle);
    float r = k < 1.2f ? k : 1.2f;
    ad_fx_light(c, x + cs * 30 * k, y + sn * 30 * k + 4 * k, 80 * r, 46 * r, .8f * q);
    ad_fx_line(c, x + cs * (82 - 6 * a) * k, y + sn * (82 - 6 * a) * k, x, y, 10 * k * q, 0xFFB04Au, .9f);
    ad_fx_line(c, x + cs * (50 - 4 * a) * k, y + sn * (50 - 4 * a) * k, x, y, 6 * k * q, 0xFFFBE8u, 1);
    return on;
}

/* ---- the list ---- */

void ad_fx_start(const uint16_t *tint) { memset(s_fx, 0, sizeof s_fx); s_tint = tint; }

void ad_fx_add(int what, float x, float y, float size, int flip, float angle, int rank, unsigned seed)
{
    Fx *f = &s_fx[0];
    for (int i = 0; i < FXS; i++) {
        if (s_fx[i].size == 0) { f = &s_fx[i]; break; }
        if (s_fx[i].age > f->age) f = &s_fx[i];
    }
    *f = (Fx){ what, rank, flip, x, y, size, 0, angle, seed };
    s_newest = f;
}
/* A burst of bullets walks over the ground: small spurts of earth, one after the other. */
void ad_fx_strikes(float x, float y, float size, float dir, int rank, unsigned seed)
{
    for (int i = 0; i < 7; i++) {
        float at = ((float)i - 3) * 15 * size * dir + (rnd(i, (int)seed, 311) - .5f) * 9 * size;
        ad_fx_add(FX_EARTH, x + at, y + (rnd(i, (int)seed, 312) - .5f) * 12 * size, (.27f + .22f * rnd(i, (int)seed, 313)) * size, i & 1, 0, rank, seed + (unsigned)i);
        s_newest->age = -1.7f * (float)i;
    }
}
/* The guns of one aircraft: two lines of spurts that walk past (x, y) in the direction dir. */
void ad_fx_run(float x, float y, float size, float heavy, float dir, int rank, unsigned seed, float later)
{
    for (int i = 0; i < 17; i++) for (int line = 0; line < 2; line++) {
        int n = i * 2 + line;
        float along = ((float)i - 9.5f) * 25 * size * dir + (rnd(n, (int)seed, 331) - .5f) * 20 * size, big = .27f + .30f * rnd(n, (int)seed, 333) * rnd(n, (int)seed, 334) + .10f * rnd(n, (int)seed, 335);
        ad_fx_add(FX_EARTH, x + along, y + (line ? 9 : -5) * size + (rnd(n, (int)seed, 332) - .5f) * 9 * size, big * size * heavy, n & 1, 0, rank, seed + (unsigned)n);
        s_newest->age = -later - 1.5f * (float)i - 1.2f * rnd(n, (int)seed, 336);
    }
}
void ad_fx_tick(int ticks, float pan)
{
    for (int i = 0; i < FXS; i++) {
        Fx *f = &s_fx[i];
        if (f->size == 0) continue;
        f->age += (float)ticks; f->x += pan;
        if (f->age >= s_kind[f->what].to) f->size = 0;
    }
}
void ad_fx_draw(const Canvas *c, int rank)
{
    for (int i = 0; i < FXS; i++) {
        const Fx *f = &s_fx[i];
        if (f->size == 0 || f->rank != rank || f->x < -400 || f->x > 1680) continue;
        float k = f->size, a = f->age;
        if (f->what == FX_MUZZLE) {
            ad_fx_muzzle(c, a, f->x, f->y, k, f->flip, f->angle, f->seed);
            continue;
        }
        if (f->what != FX_AIR && f->what != FX_EARTH) ad_fx_light(c, f->x, f->y - 2 * k, 150 * k, 34 * k, a < 20 ? .9f * (1 - a / 20) : 0);
        ad_fx_show(c, f->what, a, f->x, f->y + (f->what == FX_AIR ? 0 : 5 * k), k, f->flip, 0, f->seed, 1);
        if (f->what != FX_EARTH) sparks(c, f->x, f->y, k * (f->what == FX_AIR ? .75f : 1), a, f->seed, f->what != FX_AIR);
    }
}

/* ---- what flies ---- */

void ad_fx_flame(const Canvas *c, float x, float y, float x1, float y1, float part, float rest, float size, int age)
{
    static const Image *im[12];
    for (int i = 0; i < 12; i++) if (!im[i]) { char name[16]; snprintf(name, sizeof name, "fx_flame_%02d", i); if (!(im[i] = ad_image(name))) return; }
    const Image *a = im[age / 4 % 22 < 12 ? age / 4 % 22 : 22 - age / 4 % 22];
    float whole = fabsf(x1 - x), way = whole * part, dir = x1 > x ? 1.0f : -1.0f;
    if (way < 4) return;
    /* the jet's picture is as long as the way of a full shot; a shorter one shows its first part, bent to the target */
    /* the first two thirds of the picture are fire, beyond is smoke: they are laid over the whole way, the smoke begins where it falls */
    float k = .70f * (float)(a->w - 1) / whole, down = .80f * (float)(a->w - 1) / (340 * size);
    int high = (int)((float)a->h / down);
    if (size < .05f || high < 2) return;
    for (int i = (int)(rest > 0 ? rest : 0); i < (int)way; i++) {
        int X = (int)(x + dir * (float)i), u = a->w - 1 - (int)((float)i * k);
        if (X < 0 || X >= c->w || u < 0) continue;
        /* thrown a little upwards, it comes down in an arc; a thin stream at the nozzle that opens out (after photographs of the Flammpanzer III and the Ronson) */
        float t = (float)i / whole, rise = .19f * whole, mid = y - rise * t + (rise + y1 - y) * t * t, open_ = .50f + .85f * t, al = (way - (float)i) / (14 * size + 1), in = rest > 0 ? ((float)i - rest) / (40 * size + 1) : 1;
        if (al > 1) al = 1;
        if (in < 1) al *= in;
        int tall = (int)((float)high * open_);
        for (int j = 0; j < tall; j++) {
            int v = (int)((float)j * down / open_);
            uint32_t p = v < a->h ? a->px[v * a->w + u] : 0;
            if (p >> 24) blend(c, X, (int)mid + j - tall / 2 - (int)(5 * size * t), p, (unsigned)((float)(p >> 24) * al));
        }
    }
}

void ad_fx_body(const Canvas *c, const Image *im, float x, float y, float cs, float sn, float len, unsigned alpha)
{
    if (!im || len < 2) return;
    /* the picture faces left; mirrored for a flight to the right, so its light stays above */
    float k = (float)im->w / len, m = cs > 0 ? -1.0f : 1.0f, C = fabsf(cs), S = sn;
    int R = (int)(len * .5f) + 3, parts = k > 1.3f ? 3 : 1;
    for (int j = -R; j <= R; j++) for (int i = -R; i <= R; i++) {
        unsigned A = 0, r = 0, g = 0, b = 0;
        for (int q = 0; q < parts * parts; q++) {
            float I = ((float)i + ((float)(q % parts) + .5f) / (float)parts - .5f) * m, J = (float)j + ((float)(q / parts) + .5f) / (float)parts - .5f;
            float u = (I * C - J * S) * k + (float)im->w * .5f, v = (I * S + J * C) * k + (float)im->h * .5f;
            if (u < 0 || v < 0 || u >= (float)im->w || v >= (float)im->h) continue;
            uint32_t p = im->px[(int)v * im->w + (int)u];
            unsigned w = p >> 24;
            A += w; r += (p >> 16 & 255u) * w; g += (p >> 8 & 255u) * w; b += (p & 255u) * w;
        }
        if (!A) continue;
        uint32_t p = (r / A) << 16 | (g / A) << 8 | b / A;
        if (s_tint) p = light(p, s_tint[0], s_tint[1], s_tint[2]);
        blend(c, (int)x + i, (int)y + j, p, A / (unsigned)(parts * parts) * alpha >> 8);
    }
}
