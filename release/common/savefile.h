/* A battery save from an emulator or another copy of the game -> the 64 KiB file the port loads (docs/notes/saving.md).
 *
 * The cartridge keeps its 32 KiB on the odd bytes of $200001-$20FFFF. The port wants that whole range, 65,536 bytes; emulators write
 * the 32 KiB alone, or the range with $FF (or 0) on the even bytes, often without the $FF at its end. Same rules as
 * tools/srm_convert.py to-port. The names in it need no conversion: the game puts them into the player's language when it loads. */
#ifndef AD_SAVEFILE_H
#define AD_SAVEFILE_H
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

#define SAVE_SIZE 0x10000u
#define SAVE_DATA 0x8000u

/* Saved games in one lane (0 even, 1 odd bytes, or -1: the 32 KiB alone): signature and the six sums right. Bits 0-2. */
static int save_slots(const uint8_t *raw, int lane)
{
    static const char sign[65] = "SEGA MEGA DRIVE (C)SEGA 1990.AUGSUPER DAISENRYAK      BACKUP RAM";
    static const unsigned block[6] = { 0x100, 0x1000, 0x1400, 0x200, 0x200, 0x100 };
#define AT(i) (lane < 0 ? raw[i] : raw[2 * (i) + (unsigned)lane])
    int found = 0;
    for (unsigned k = 0; k < 3; k++) {
        unsigned at = 1 + k * 0x2A80u, p = at, good = 1;
        for (unsigned i = 0; i < 64; i++) good &= AT(at + 0x2A00u + i) == (uint8_t)sign[i];
        for (unsigned b = 0; good && b < 6; b++) {
            uint32_t sum = 0, kept = 0;
            for (unsigned i = 0; i < block[b]; i++) sum += AT(p++);
            for (unsigned i = 0; i < 4; i++) kept = kept << 8 | AT(at + 0x2A40u + 4 * b + i);
            good = sum == kept;
        }
        if (good) found |= 1 << k;
    }
#undef AT
    return found;
}

/* The file in the port's form (malloc, SAVE_SIZE bytes) and its saved games, or NULL: no save of this game. */
static uint8_t *save_import(const uint8_t *file, size_t len, int *slots)
{
    *slots = 0;
    if (!file || !len || len > SAVE_SIZE) return NULL;
    uint8_t *raw = malloc(SAVE_SIZE), *out = calloc(1, SAVE_SIZE);
    if (!raw || !out) { free(raw); free(out); return NULL; }
    memset(raw, 0xFF, SAVE_SIZE);                       /* what was cut off at the end */
    memcpy(raw, file, len);
    int lane = 1, odd = save_slots(raw, 1), even = save_slots(raw, 0), alone = len <= SAVE_DATA ? save_slots(raw, -1) : 0;
    if (odd) *slots = odd;
    else if (even) { *slots = even; lane = 0; }
    else if (alone) { *slots = alone; lane = -1; }
    if (*slots) {
        for (unsigned i = 0; i < SAVE_DATA; i++) out[2 * i + 1] = lane < 0 ? raw[i] : raw[2 * i + (unsigned)lane];
        if (lane == 1 && len == SAVE_SIZE)              /* the port's own file: units 25 on of the hangar are on the even bytes */
            for (unsigned k = 0; k < 3; k++) {
                const unsigned at = 2 * (1 + k * 0x2A80u);
                if (raw[at + 48] == 'A' && raw[at + 50] == 'D' && raw[at + 52] == 'H' && raw[at + 54] == '1')
                    for (unsigned i = 0; i < 0x2A80u; i++) out[at + 2 * i] = raw[at + 2 * i];
            }
    }
    free(raw);
    if (!*slots) { free(out); out = NULL; }
    return out;
}
#endif
