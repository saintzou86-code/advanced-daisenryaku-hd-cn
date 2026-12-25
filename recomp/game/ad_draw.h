/*
 * ad_draw.h - images of the art file and the small drawing routines of ad_hd.c and ad_ground.c.
 */
#ifndef AD_DRAW_H
#define AD_DRAW_H

#include <math.h>
#include <stdint.h>
#include <string.h>

#define Z4 4                                            /* HD pixels per screen pixel */

typedef struct { char name[24]; int w, h; const uint32_t *px; } Image;
const Image *ad_image(const char *name);                /* ad_hd.c; NULL when the art file has none */

typedef struct { uint32_t *px; int w, h, stride; } Canvas;

static inline uint32_t mix(uint32_t d, uint32_t s, unsigned a)          /* a 0-256 */
{
    uint32_t rb = ((d & 0xFF00FFu) * (256u - a) + (s & 0xFF00FFu) * a) >> 8;
    uint32_t g = ((d & 0x00FF00u) * (256u - a) + (s & 0x00FF00u) * a) >> 8;
    return 0xFF000000u | (rb & 0xFF00FFu) | (g & 0x00FF00u);
}
static inline uint32_t light(uint32_t c, unsigned r, unsigned g, unsigned b)   /* factors, 256 = 1 */
{
    r = (c >> 16 & 255u) * r >> 8; g = (c >> 8 & 255u) * g >> 8; b = (c & 255u) * b >> 8;
    if (r > 255) r = 255;
    if (g > 255) g = 255;
    if (b > 255) b = 255;
    return (c & 0xFF000000u) | r << 16 | g << 8 | b;
}
static inline void blend(const Canvas *c, int x, int y, uint32_t col, unsigned a)
{
    if (x < 0 || y < 0 || x >= c->w || y >= c->h || !a) return;
    uint32_t *d = &c->px[y * c->stride + x];
    *d = mix(*d, col, a > 256 ? 256 : a);
}
static inline void blit(const Canvas *c, const Image *im, int x, int y, int flip, unsigned alpha, const uint16_t *tint)
{
    if (!im) return;
    for (int j = 0; j < im->h; j++) {
        int dy = y + j;
        if (dy < 0 || dy >= c->h) continue;
        for (int i = 0; i < im->w; i++) {
            int dx = x + i;
            if (dx < 0 || dx >= c->w) continue;
            uint32_t s = im->px[j * im->w + (flip ? im->w - 1 - i : i)];
            unsigned a = (s >> 24) * alpha >> 8;
            if (!a) continue;
            if (tint) s = light(s, tint[0], tint[1], tint[2]);
            uint32_t *d = &c->px[dy * c->stride + dx];
            *d = mix(*d, s, a + (a >> 7));
        }
    }
}
static inline void ellipse(const Canvas *c, float cx, float cy, float rx, float ry, uint32_t col, unsigned a)
{
    for (int y = (int)(cy - ry); y <= (int)(cy + ry) + 1; y++)
        for (int x = (int)(cx - rx); x <= (int)(cx + rx) + 1; x++) {
            float u = ((float)x - cx) / rx, w = ((float)y - cy) / ry, d = 1 - u * u - w * w;
            if (d > 0) blend(c, x, y, col, (unsigned)((float)a * (d > .5f ? 1 : d * 2)));
        }
}

static inline unsigned hash2(int x, int y, unsigned seed)
{
    unsigned h = (unsigned)x * 374761393u + (unsigned)y * 668265263u + seed * 2246822519u;
    h = (h ^ h >> 13) * 1274126177u;
    return h ^ h >> 16;
}
static inline float rnd(int x, int y, unsigned seed) { return (float)(hash2(x, y, seed) & 0xFFFFu) / 65535.0f; }
static inline float noise(float x, float y, unsigned seed)
{
    int xi = (int)floorf(x), yi = (int)floorf(y);
    float u = x - (float)xi, w = y - (float)yi;
    u = u * u * (3 - 2 * u); w = w * w * (3 - 2 * w);
    float a = rnd(xi, yi, seed), b = rnd(xi + 1, yi, seed), c = rnd(xi, yi + 1, seed), d = rnd(xi + 1, yi + 1, seed);
    return (a + (b - a) * u) * (1 - w) + (c + (d - c) * u) * w;
}

#endif
