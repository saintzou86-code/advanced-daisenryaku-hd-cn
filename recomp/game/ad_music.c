/*
 * ad_music.c – the game's music by a military band, volumes of music and effects (docs/notes/music.md).
 *
 * The cartridge's sound driver goes on as ever: it knows when a tune begins, ends or starts again, and plays the effects.
 * While the band plays, the driver's music channels are kept silent (g_audio_write_filter: no key-on, PSG at rest) and the
 * recording is mixed in where the chips' sound is finished (audio_set_extra_source), before the master volume. So the
 * choice between the two can change at any moment, and saves, fast-forward and the effects behave as in the original.
 *
 * music.bin (tools/music/build_music.py; AD_MUSIC=<file>, else beside the HD pack): "ADMU", count, per piece 32 bytes:
 * id (12 bytes), offset, size, first and last sample of the loop (48 kHz; 0 0 = plays once), 0; then Ogg Vorbis streams.
 */
#include "ad_music.h"
#include "audio.h"
#include "audio/event_queue.h"
#include "audio/mixer.h"
#include "glue.h"
#include "video/genesis_machine.h"

#include <math.h>
#if defined(_M_X64) || defined(__SSE2__)
#include <emmintrin.h>
#define AD_SSE 1
#else
#define AD_SSE 0
#endif
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define STB_VORBIS_NO_PUSHDATA_API
#define STB_VORBIS_NO_STDIO
#ifdef _MSC_VER
#pragma warning(push, 0)
#endif
#include "stb_vorbis.c"
#ifdef _MSC_VER
#pragma warning(pop)
#endif
#undef L
#undef C
#undef R

extern uint8_t g_ram[0x010000];
const char *ad_port_setting(const char *key);           /* ad_lang.c */
void ad_port_store(const char *key, const char *value);

const char *const ad_tune_name[AD_TUNES] = { "标题　　片头曲", "德国　　PAX GERMANA", "德国　　Erika", "德国　　装甲兵之歌", "波兰　　GLORIOUS DAY", "法国　　LA MARSEILLAISE",
    "英国　　HIGHLAND LADDIE", "意大利　PAX ITALIANA", "苏联　　PAX RUSSIANA", "美国　　US ARTILLERY MARCH", "片尾　　莉莉玛莲" };
static const char *const s_id[AD_TUNES] = { "title", "germana", "erika", "panzerlied", "glorious", "marseillaise", "highland", "italiana", "russiana", "artillery", "ending" };
/* The driver's commands: $83-$89 by the army's tune number ($00855C), the title ($000B8C) and the ending ($001A4A) write theirs to
 * the driver themselves. The ending is begun by the chips; the band joins in and gives it back at the close (s_ending). */
static const uint8_t s_cmd[AD_TUNES] = { 0x81, 0x83, 0, 0, 0x88, 0x87, 0x84, 0x89, 0x85, 0x86, 0x82 };
#define IS_MUSIC(c) ((c) >= 0x81u && (c) <= 0x8Fu)
#define CMD_STOP 0xE1u
#define Z80_SLOT 0xA01C0Au                      /* the driver reads commands here */
#define BAND_GAIN .8f                           /* the recordings stand at -16 LUFS; the chips' music at about -26 */

/* ==== settings ==== */

static int setting(const char *key, int standard, int max)
{
    const char *v = ad_port_setting(key);
    int n = v ? atoi(v) : standard;
    return n < 0 || n > max ? standard : n;
}
static void store(const char *key, int v)
{
    char b[12];
    snprintf(b, sizeof b, "%d", v);
    ad_port_store(key, b);
}
static int s_band = -1, s_german, s_music_vol, s_effect_vol;
static void init(void);

/* ==== music.bin ==== */

typedef struct { uint32_t at, size, from, to; } Piece;
static Piece s_piece[AD_TUNES];
static FILE *s_file;
static uint32_t le32(const uint8_t *p) { return p[0] | (uint32_t)p[1] << 8 | (uint32_t)p[2] << 16 | (uint32_t)p[3] << 24; }
static void open_file(void)
{
    const char *e = getenv("AD_MUSIC"), *pack = getenv("GENESIS_HD_PACK");
    char path[600] = "music.bin";
    if (e) snprintf(path, sizeof path, "%s", e);
    else if (pack) {
        const char *s = strrchr(pack, '/'), *b = strrchr(pack, '\\');
        if (b > s) s = b;
        snprintf(path, sizeof path, "%.*smusic.bin", s ? (int)(s - pack) + 1 : 0, pack);
    }
    uint8_t h[32];
    s_file = fopen(path, "rb");
    if (s_file && (fread(h, 1, 8, s_file) != 8 || memcmp(h, "ADMU", 4))) { fclose(s_file); s_file = NULL; }
    uint32_t n = s_file ? le32(h + 4) : 0, found = 0;
    for (uint32_t i = 0; i < n && i < 64 && fread(h, 1, 32, s_file) == 32; i++)
        for (int k = 0; k < AD_TUNES; k++)
            if (!strncmp((const char *)h, s_id[k], 12)) { s_piece[k] = (Piece){ le32(h + 12), le32(h + 16), le32(h + 20), le32(h + 24) }; found++; }
    fprintf(stderr, "[ADS] Band music: %s, %u pieces\n", s_file ? path : "none", found);
}

/* ==== the player ==== */

static stb_vorbis *s_ogg;
static unsigned char *s_data;
static int s_tune = -1, s_over;                 /* the piece that plays; it has come to its end */
#define TAPS 32
#define PHASES 256
#define SHELF .055
#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif
static float s_buf[4096][2], s_hist[TAPS * 2][2];       /* decoded; the samples round the present place, twice, so that they always lie in a row */
static int s_at;
static float s_sinc[PHASES + 1][TAPS];
static int s_have, s_used;
static uint32_t s_pos;                          /* sample the decoder stands at */
static double s_phase;
/* 48 kHz to the chips' 223.7 kHz without losing the top: a windowed sinc, a little raised above 6 kHz for what the way to the
 * sound card takes away again (runner/recomp_audio_drc.h; measured, docs/notes/music.md). */
static void sinc_init(void)
{
    for (int p = 0; p <= PHASES; p++) {
        double sum = 0;
        for (int k = 0; k < TAPS; k++) {
            double x = k - (TAPS / 2 - 1) - (double)p / PHASES, w = .5 + .5 * cos(M_PI * x / (TAPS / 2)), v = 0;
            for (int j = -1; j <= 1; j++) {     /* the kernel with a small high shelf: y = (1 + 2 a) x - a x(-1) - a x(+1) */
                double u = x + j, y = fabs(u) < 1e-9 ? 1 : sin(M_PI * u) / (M_PI * u);
                v += y * (j ? -SHELF : 1 + 2 * SHELF);
            }
            sum += v = fabs(x) >= TAPS / 2 ? 0 : v * w;
            s_sinc[p][k] = (float)v;
        }
        for (int k = 0; k < TAPS; k++) s_sinc[p][k] /= (float)sum;
    }
}
static float s_gain, s_goal, s_step;            /* fades */
static int s_next = -1;                         /* begins when the present one has faded out */

static void player_close(void)
{
    if (s_ogg) stb_vorbis_close(s_ogg);
    free(s_data);
    s_ogg = NULL; s_data = NULL; s_tune = -1;
}
static void player_open(int k)
{
    player_close();
    s_have = s_used = 0; s_pos = 0; s_phase = 0; s_over = 0;
    memset(s_hist, 0, sizeof s_hist);
    s_at = 0;
    if (!s_file || k < 0 || !s_piece[k].size) return;
    s_data = malloc(s_piece[k].size);
    int err = 0;
    if (!s_data || fseek(s_file, (long)s_piece[k].at, SEEK_SET) || fread(s_data, 1, s_piece[k].size, s_file) != s_piece[k].size ||
        !(s_ogg = stb_vorbis_open_memory(s_data, (int)s_piece[k].size, &err, NULL))) {
        fprintf(stderr, "[ADS] Band music: %s cannot be read (%d)\n", s_id[k], err);
        player_close();
        return;
    }
    s_tune = k;
    s_gain = s_goal = 1;
}
static void band_play(int k)                    /* -1 = stop */
{
    if (s_tune >= 0 && s_gain > .01f && !s_over) { s_next = k; s_goal = 0; s_step = k < 0 ? 1.f / 12000 : 1.f / 3000; }      /* .25 s, .06 s */
    else { s_next = -1; if (k < 0) player_close(); else player_open(k); }
}
static int pull(float out[2])
{
    if (s_used >= s_have) {
        const Piece *p = &s_piece[s_tune];
        int want = 4096;
        if (p->to) {
            if (s_pos >= p->to) { stb_vorbis_seek(s_ogg, p->from); s_pos = p->from; }
            if (p->to - s_pos < 4096u) want = (int)(p->to - s_pos);
        }
        s_have = stb_vorbis_get_samples_float_interleaved(s_ogg, 2, &s_buf[0][0], want * 2);
        s_used = 0;
        s_pos += (uint32_t)s_have;
        if (s_have <= 0) { s_have = 0; s_over = 1; return 0; }
    }
    out[0] = s_buf[s_used][0]; out[1] = s_buf[s_used++][1];
    return 1;
}
static float chips_gain(void);
/* A volume whose square is the gain: up to 100 the setting itself, an even step for the ear; above, 200 is twice as loud (+6 dB). */
static double even(int v) { return v <= 100 ? v : 10 * sqrt((double)v); }
static int s_quiet;                             /* the driver's music is not to be heard */
static int s_listen_gain;                       /* listening: at full height, the volume only */
static int s_alone;                             /* the chips play the ending beside a band that lacks it */
static int16_t ceiling(float x)                 /* gun fire over loud brass: bent above -2 dB, never cut */
{
    float a = fabsf(x), k = 26000.f, room = 32700.f - k;
    if (a > k) x = (x < 0 ? -1.f : 1.f) * (k + room * tanhf((a - k) / room));
#if AD_SSE
    return (int16_t)_mm_cvtss_si32(_mm_set_ss(x));                              /* lrintf without the call */
#else
    return (int16_t)lrintf(x);
#endif
}
static void mix_in(int16_t *out, size_t frames, double rate)
{
    /* The chips' music is about 13 dB softer than the band. Where the two are heard in turn it is raised: listening, and the ending, which the
     * chips begin (measured against the version made for it) or, without a recording, play to the end. */
    float chips = chips_gain();
    if (s_tune == AD_TUNE_ENDING) chips *= s_listen_gain ? 7.2f : 5.75f;
    else if (s_listen_gain) chips *= 4.5f;
    else if (s_alone) chips *= 5.75f;
    else if (s_quiet) chips *= 2.f;             /* only effects: 6 dB up beside the band, which is 10 dB over the old music */
    if (chips < .999f || chips > 1.001f) for (size_t i = 0; i < frames * 2; i++) out[i] = ceiling(out[i] * chips);
    if (s_tune < 0) return;
    float v = (s_listen_gain ? 1.f : BAND_GAIN) * (float)(even(s_music_vol) * even(s_music_vol)) / 10000.f * 32768.f;
    double step = 48000.0 / rate;
    for (size_t i = 0; i < frames; i++) {
        for (s_phase += step; s_phase >= 1; s_phase -= 1) {
            float in[2] = { 0, 0 };
            if (s_over || !pull(in)) in[0] = in[1] = 0;
            for (int c = 0; c < 2; c++) s_hist[s_at][c] = s_hist[s_at + TAPS][c] = in[c];
            s_at = (s_at + 1) % TAPS;
            if (s_gain != s_goal) {
                s_gain += s_goal > s_gain ? s_step : -s_step;
                if (s_gain <= 0) {
                    int k = s_next;
                    s_gain = 0; s_next = -1;
                    if (k < 0) { player_close(); return; }
                    player_open(k);
                    if (s_tune < 0) return;
                }
            }
        }
        double at = s_phase * PHASES;
        int ph = (int)at;
        float t = (float)(at - ph);
        const float *a = s_sinc[ph], *b = s_sinc[ph + 1];
        float y[4] = { 0, 0, 0, 0 };
#if AD_SSE                                      /* 224,000 times a second: plain C took 2-3 ms of every picture's 16.7 */
        __m128 sum = _mm_setzero_ps(), tt = _mm_set1_ps(t);
        const float *h = s_hist[s_at];
        for (int k = 0; k < TAPS; k += 4) {
            __m128 a4 = _mm_loadu_ps(a + k), w = _mm_add_ps(a4, _mm_mul_ps(tt, _mm_sub_ps(_mm_loadu_ps(b + k), a4)));
            sum = _mm_add_ps(sum, _mm_mul_ps(_mm_loadu_ps(h + 2 * k), _mm_unpacklo_ps(w, w)));
            sum = _mm_add_ps(sum, _mm_mul_ps(_mm_loadu_ps(h + 2 * k + 4), _mm_unpackhi_ps(w, w)));
        }
        _mm_storeu_ps(y, sum);
        y[0] += y[2]; y[1] += y[3];
#else
        for (int k = 0; k < TAPS; k++) for (int c = 0; c < 2; c++) y[c] += s_hist[s_at + k][c] * (a[k] + t * (b[k] - a[k]));
#endif
        for (int c = 0; c < 2; c++) out[i * 2 + c] = ceiling(out[i * 2 + c] + y[c] * v * s_gain);
    }
}

/* ==== the chips ====
 * The driver keeps the channel it works on in IX: music $1C40-$1E7F, effects $1E80-$1F9F (docs/notes/sound.md). FM loudness is the
 * total level ($40-$4F, .75 dB a step) of the operators that are heard, PSG 2 dB a step. */

enum { BY_NOBODY, BY_MUSIC, BY_EFFECT };
static uint8_t s_reg[2], s_tl[6][4], s_alg[6], s_tl_by[6], s_tl_known[6], s_key_by[6], s_psg_vol[4] = { 15, 15, 15, 15 }, s_psg_by[4];
static float s_chip = 1;                        /* the ending: how loud the chips are beside the band, 0-1 */
static const uint8_t s_heard[8] = { 8, 8, 8, 8, 0xC, 0xE, 0xE, 0xF };   /* registers +0 +4 +8 +C = operators 1 3 2 4 */
static int by_now(void) { unsigned ix = machine_z80_ix(); return ix >= 0x1C40u && ix < 0x1E80u ? BY_MUSIC : ix >= 0x1E80u && ix < 0x1FA0u ? BY_EFFECT : BY_NOBODY; }
/* What both have in common is taken off the finished sound (chips_gain); the chips themselves only play the quieter of the
 * two lower: the YM2612 is coarse at small levels. The square of the setting: an even step for the ear. */
static double common(void) { double m = s_quiet ? 0 : even(s_music_vol) * s_chip, e = even(s_effect_vol); return m > e ? m : e; }
static float chips_gain(void) { double c = common(); return (float)(c * c / 10000); }
static double lower_db(int by)
{
    double c = common(), v = by == BY_MUSIC ? even(s_music_vol) * s_chip : by == BY_EFFECT ? even(s_effect_vol) : c;
    return v >= c ? 0 : v < 1 ? 200 : -40 * log10(v / c);
}
static uint8_t tl_out(int c, int op)
{
    int v = s_tl[c][op] & 127;
    if (s_heard[s_alg[c] & 7] >> op & 1) v += (int)(lower_db(s_tl_by[c]) / .75 + .5);
    return (uint8_t)(v > 127 ? 127 : v);
}
static uint8_t psg_out(int c)
{
    int v = s_psg_vol[c] + (int)(lower_db(s_psg_by[c]) / 2 + .5);
    return (uint8_t)(v > 15 || (s_quiet && s_psg_by[c] == BY_MUSIC) ? 15 : v);
}
static void put(uint32_t at, int part, uint8_t reg, uint8_t v)
{
    audio_event_push(at, (uint8_t)(part * 2), reg);
    audio_event_push(at, (uint8_t)(part * 2 + 1), v);
    audio_event_push(at, (uint8_t)(part * 2), s_reg[part]);
}
static void put_levels(uint32_t at, int c)
{
    for (int op = 0; op < 4; op++) if (s_tl_known[c] >> op & 1) put(at, c / 3, (uint8_t)(0x40 + op * 4 + c % 3), tl_out(c, op));
}
static int filter(uint32_t at, uint8_t port, uint8_t *value)
{
    static int psg_latch;
    uint8_t v = *value;
    int by = by_now();
    if (port == AUDIO_PORT_PSG) {
        if (v & 0x80) psg_latch = v >> 4 & 7;
        if (psg_latch & 1) {
            int c = psg_latch >> 1;
            s_psg_vol[c] = v & 15; s_psg_by[c] = (uint8_t)by;
            *value = (uint8_t)((v & 0xF0) | psg_out(c));
        }
        return 1;
    }
    int part = port >> 1;
    if (!(port & 1)) { s_reg[part] = v; return 1; }
    uint8_t reg = s_reg[part];
    if (reg == 0x28 && !part) {
        int c = v & 3;
        if (c == 3) return 1;
        c += v & 4 ? 3 : 0;
        s_key_by[c] = v & 0xF0 ? (uint8_t)by : BY_NOBODY;
        if (s_quiet && by == BY_MUSIC) *value = v & 7;
    } else if (reg >= 0x40 && reg < 0x50 && (reg & 3) != 3) {
        int c = part * 3 + (reg & 3), op = reg >> 2 & 3;
        s_tl[c][op] = v; s_tl_known[c] |= (uint8_t)(1 << op);
        if (by && s_tl_by[c] != by) { s_tl_by[c] = (uint8_t)by; put_levels(at, c); }
        *value = tl_out(c, op);
    } else if (reg >= 0xB0 && reg < 0xB3) {
        int c = part * 3 + (reg & 3);
        if ((s_alg[c] ^ v) & 7) { s_alg[c] = v & 7; put_levels(at, c); }
    }
    return 1;
}
static void levels_again(void)                  /* a volume has changed */
{
    for (int c = 0; c < 6; c++) put_levels(0, c);
    for (int c = 0; c < 4; c++) audio_event_push(0, AUDIO_PORT_PSG, (uint8_t)(0x90 | c << 5 | psg_out(c)));
}
static void quiet(int on)
{
    if (on == s_quiet) return;
    s_quiet = on;
    if (on) for (int c = 0; c < 6; c++) if (s_key_by[c] == BY_MUSIC) put(0, 0, 0x28, (uint8_t)(c < 3 ? c : c + 1));
    levels_again();
}

/* ==== what the game plays ==== */

static uint8_t s_now;                           /* its last music command, 0 = none */
static int s_turn_tune;                         /* "in turn": the next German one */
static int s_silent, s_began;                   /* V-ints without a music channel in play; the driver has begun the piece */
static int s_listen = -1, s_listen_original, s_in_listen;

static int driver_plays(void)                   /* a music channel's record: bit 7 of its first byte */
{
    for (unsigned a = 0x1C40u; a < 0x1E80u; a += 0x30u) if (glue_peek8(0xA00000u + a) & 0x80u) return 1;
    return 0;
}
/* The German choice; a music.bin may lack the songs that are not in the game. */
static const uint8_t s_german_tune[3] = { AD_TUNE_GERMANY, AD_TUNE_ERIKA, AD_TUNE_PANZER };
static int german_has(int g)
{
    int a = s_piece[AD_TUNE_ERIKA].size != 0, b = s_piece[AD_TUNE_PANZER].size != 0;
    return g == 0 || (g == 1 && a) || (g == 2 && b) || (g == 3 && (a || b));
}
static int band_for(uint8_t cmd)
{
    if (cmd == 0x83u) {
        int g = german_has(s_german) ? s_german : 0;
        if (g == 3) { do g = s_turn_tune, s_turn_tune = (s_turn_tune + 1) % 3; while (!german_has(g)); }
        return s_german_tune[g];
    }
    for (int k = 0; k < AD_TUNES; k++) if (s_cmd[k] == cmd) return k;
    return -1;
}
/* The ending with the band: seconds from its first note, the square root of the chips' loudness. */
static const float s_ending[][2] = { { 0, 1 }, { 23.4f, 1 }, { 29.3f, .92f }, { 31.5f, .84f }, { 33.46f, 0 }, { 49.9f, 0 }, { 51.66f, .87f }, { 90, .87f } };
static void ending_vint(int on)
{
    float v = 1, t = (float)(s_pos - (uint32_t)(s_have - s_used)) / 48000.f;
    static float was = 1;
    if (on && s_tune == AD_TUNE_ENDING)
        for (int i = 0; i + 1 < (int)(sizeof s_ending / sizeof *s_ending); i++)
            if (t >= s_ending[i][0]) v = s_ending[i][1] + (s_ending[i + 1][1] - s_ending[i][1]) * (t - s_ending[i][0]) / (s_ending[i + 1][0] - s_ending[i][0]);
    if (fabsf(v - was) < .01f && !(v != was && (v == 1 || v == 0))) return;
    s_chip = was = v;
    levels_again();
}
static void begin(uint8_t cmd)                  /* the driver begins this piece */
{
    int k = s_band && s_file ? band_for(cmd) : -1;
    if (k >= 0 && !s_piece[k].size) k = -1;
    s_now = cmd;
    s_silent = s_began = 0;
    quiet(k >= 0 && k != AD_TUNE_ENDING);
    s_alone = cmd == 0x82u && k < 0 && s_band && s_file;
    band_play(k);
    fprintf(stderr, "[ADS] Music $%02X: %s\n", cmd, k >= 0 ? s_id[k] : "original");
}
static void end(void)
{
    s_now = s_alone = 0;
    band_play(-1);
}
void ad_music_command(uint8_t cmd)
{
    init();
    if (IS_MUSIC(cmd)) begin(cmd);
    else if (cmd == CMD_STOP) end();
}
void ad_music_vint(void)
{
    init();
    ending_vint(s_now == 0x82u);
    if (s_now) {
        if (driver_plays()) { s_began = 1; s_silent = 0; } else if (s_began) s_silent++;
        if (s_silent > 20) { if (s_now < 0x83u) s_now = s_alone = 0; else end(); }        /* title and ending ring on in the band's own files */
    }
}
static uint8_t army_command(void)               /* what the map would play now */
{
    static const uint8_t table[8] = { 0x83, 0x84, 0x85, 0x86, 0x87, 0x89, 0x88, 0 };
    unsigned p = ((unsigned)g_ram[0xCC12] << 8 | g_ram[0xCC13]);
    if (!g_ram[0xCC1A] || !(g_ram[0xCC10] | g_ram[0xCC11] | p)) return 0;
    return table[g_ram[(p + 10) & 0xFFFF] & 7];
}
static void again(void)                         /* the army's tune from its beginning */
{
    uint8_t c = army_command();
    glue_poke8(0xA01C18u, 0);
    glue_poke8(Z80_SLOT, c ? c : CMD_STOP);
    if (c) begin(c); else end();
}
void ad_music_state_loaded(void)
{
    init();
    for (int c = 0; c < 6; c++) s_tl_known[c] = 0;
    quiet(0);
    again();
}

/* ==== settings, from the menu ==== */

static void init(void)
{
    if (s_band >= 0) return;
    const char *v = ad_port_setting("music");
    s_german = setting("german_music", 0, 3);
    s_music_vol = setting("music_volume", 100, 200);
    s_effect_vol = setting("effect_volume", 100, 200);
    open_file();
    sinc_init();
    s_band = !(v && !strcmp(v, "original"));
    g_audio_write_filter = filter;
    audio_set_extra_source(mix_in);
}
int  ad_music_ready(void) { init(); return s_file != NULL; }
int  ad_music_band(void) { init(); return s_band && s_file; }
void ad_music_set_band(int on)
{
    init();
    s_band = on != 0;
    ad_port_store("music", on ? "band" : "original");
    if (s_now && !s_in_listen) begin(s_now);
}
int  ad_music_german(void) { init(); return german_has(s_german) ? s_german : 0; }
int  ad_music_german_next(int d)
{
    int g = ad_music_german();
    do g = (g + (d < 0 ? 3 : 1)) % 4; while (!german_has(g));
    return g;
}
void ad_music_set_german(int g)
{
    init();
    s_german = g;
    store("german_music", g);
    if (s_now == 0x83u && s_band && !s_in_listen) begin(s_now);
}
int  ad_music_volume(void) { init(); return s_music_vol; }
void ad_music_set_volume(int pct) { init(); s_music_vol = pct; store("music_volume", pct); levels_again(); }
int  ad_effect_volume(void) { init(); return s_effect_vol; }
void ad_effect_set_volume(int pct) { init(); s_effect_vol = pct; store("effect_volume", pct); levels_again(); }

/* ==== listening ==== */

static int s_wait;                              /* frames until the driver gets the command */
int ad_music_has(int k, int original) { init(); return original ? s_cmd[k] != 0 : s_piece[k].size != 0; }
void ad_music_listen(int k, int original)
{
    init();
    s_in_listen = 1;
    s_listen = k; s_listen_original = original;
    s_listen_gain = 1;
    glue_poke8(0xA01C18u, 0);
    glue_poke8(Z80_SLOT, CMD_STOP);
    quiet(0);
    band_play(k >= 0 && !original && k != AD_TUNE_ENDING ? k : -1);
    s_wait = k >= 0 && (original || k == AD_TUNE_ENDING) ? 6 : 0;
}
int ad_music_listening(void) { return s_listen; }
void ad_music_listen_frame(void)
{
    static int16_t fm[4096 * 2], psg[16384];
    static uint32_t n;
    size_t a = 0, b = 0;
    if (s_wait && !--s_wait) { glue_poke8(0xA01C18u, 0); glue_poke8(Z80_SLOT, s_cmd[s_listen]); if (!s_listen_original) band_play(s_listen); }
    ending_vint(s_listen == AD_TUNE_ENDING && !s_listen_original);
    machine_run_sound_frame();
    audio_mixer_drain(895780u, fm, 4096, &a, psg, 16384, &b);
    if (s_listen >= 0 && !s_listen_original && s_over && !s_wait) s_listen = -1;
    audio_flush(n++, 1, fm, a, psg, b);
}
void ad_music_listen_end(void)
{
    if (!s_in_listen) return;
    s_in_listen = 0;
    s_listen = -1; s_wait = 0; s_listen_gain = 0;
    player_close();
    s_next = -1;
    ending_vint(0);
    again();
}
