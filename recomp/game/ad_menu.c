/*
 * ad_menu.c – the port's own menu (Esc) and the keys of the port (docs/notes/controls.md, "Esc menu").
 *
 * The game stands still while the menu is open; the runner's main loop hands over in
 * g_host_menu (runner/host_menu.h) and gets control back when it is closed. Text is drawn from
 * glyph images of the art file: tools/hd/build_art.py makes one for every character that occurs
 * in the string literals of this file, so a new text only needs the art built again. Without the
 * art file there is no menu and Esc ends the game as before.
 *
 * Add a switch: one line in s_feature[], with a function that returns the text of its value and
 * one that steps it.
 */
#include "ad_extra.h"
#include "ad_minimap.h"
#include "ad_hd.h"
#include "ad_menu.h"
#include "ad_music.h"
#include "app_config.h"
#include "game_spec.h"
#include "gamepad.h"
#include "genesis_machine.h"
#include "host_menu.h"
#include "input_map.h"

#include <SDL2/SDL.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>

extern uint8_t g_ram[0x010000];

int  runner_save_state_file(const char *path);      /* runner/main.c */
int  runner_load_state_file(const char *path);
void glue_restart_game_fiber(uint32_t resume_pc);
void audio_set_master_volume(int pct);
void audio_discard_playback(void);
void audio_set_playback_enabled(int enabled);
const char *ad_port_setting(const char *key);       /* ad_lang.c */
void ad_port_store(const char *key, const char *value);

#define SOFT_RESET_PC 0x000382u
#define SLOTS 10

/* ==== keys of the port ==== */

static const struct { const char *key, *label; int standard; } s_action[AD_KEY_COUNT] = {
    [AD_KEY_FAST] = { "key_fast", "加速（按住）", SDL_SCANCODE_TAB },
    [AD_KEY_SPEED] = { "key_speed", "切换速度", SDL_SCANCODE_F6 },
    [AD_KEY_SAVE] = { "key_save", "快速存档", SDL_SCANCODE_F5 },
    [AD_KEY_LOAD] = { "key_load", "快速读档", SDL_SCANCODE_F7 },
    [AD_KEY_SLOT] = { "key_slot", "切换存档位置", SDL_SCANCODE_F4 },
    [AD_KEY_AUTO] = { "key_auto", "全自动执行", SDL_SCANCODE_F3 },
    [AD_KEY_ZOOM] = { "key_zoom", "切换地图大小", SDL_SCANCODE_F9 },
    [AD_KEY_ART] = { "key_art", "高清 / 原版画面", SDL_SCANCODE_F10 },
};
static int s_key[AD_KEY_COUNT];
static const int s_pad_key[8] = { GB_UP, GB_DOWN, GB_LEFT, GB_RIGHT, GB_A, GB_B, GB_C, GB_START };
static const char *const s_pad_label[8] = { "上", "下", "左", "右", "A 确定", "B 取消", "C 地图菜单", "START 开始" };
static const int s_pad_standard[8] = { SDL_SCANCODE_UP, SDL_SCANCODE_DOWN, SDL_SCANCODE_LEFT, SDL_SCANCODE_RIGHT,
                                       SDL_SCANCODE_Z, SDL_SCANCODE_X, SDL_SCANCODE_C, SDL_SCANCODE_RETURN };
#define KEY_ROWS (8 + AD_KEY_COUNT)

/* ==== controller ====
 * Back opens this menu and cannot be given away. The game's buttons are in g_input_map (settings.ini), the
 * port's own in ad-port.ini as pad_*. Unlike the keys, an action may have none. */
#define BTN(b)  { GP_BIND_BUTTON, SDL_CONTROLLER_BUTTON_##b, 0 }
#define AXIS(a, d) { GP_BIND_AXIS, SDL_CONTROLLER_AXIS_##a, d }
static const GamepadBind s_xbox[KEY_ROWS] = {
    BTN(DPAD_UP), BTN(DPAD_DOWN), BTN(DPAD_LEFT), BTN(DPAD_RIGHT), BTN(A), BTN(B), BTN(X), BTN(START),
    [8 + AD_KEY_FAST] = AXIS(TRIGGERRIGHT, 1), [8 + AD_KEY_SPEED] = AXIS(TRIGGERLEFT, 1), [8 + AD_KEY_SAVE] = BTN(LEFTSTICK),
    [8 + AD_KEY_LOAD] = BTN(RIGHTSTICK), [8 + AD_KEY_SLOT] = BTN(RIGHTSHOULDER), [8 + AD_KEY_AUTO] = BTN(Y),
    [8 + AD_KEY_ZOOM] = BTN(LEFTSHOULDER), [8 + AD_KEY_ART] = { GP_BIND_NONE, 0, 0 },
};
static GamepadBind s_pad_bind[AD_KEY_COUNT];
static int same_bind(const GamepadBind *a, const GamepadBind *b) { return a->kind == b->kind && (!a->kind || (a->code == b->code && a->axis_dir == b->axis_dir)); }
static const char *pad_setting(int action)      /* "key_fast" -> "pad_fast" */
{
    static char s[24];
    snprintf(s, sizeof s, "pad%s", s_action[action].key + 3);
    return s;
}
static GamepadBind *pad_at(int row) { return row < 8 ? &g_input_map.p[0].pad[s_pad_key[row]] : &s_pad_bind[row - 8]; }
static void pad_put(int row, GamepadBind b)
{
    char v[24] = "none";
    *pad_at(row) = b;
    ad_port_store("pad_layout", "1");
    if (row < 8) return;
    if (b.kind == GP_BIND_BUTTON) snprintf(v, sizeof v, "button:%d", b.code);
    if (b.kind == GP_BIND_AXIS) snprintf(v, sizeof v, "axis:%d:%c", b.code, b.axis_dir < 0 ? '-' : '+');
    ad_port_store(pad_setting(row - 8), v);
}
static void pad_init(void)
{
    static const GamepadBind old[2][3] = { { BTN(X), BTN(A), BTN(B) }, { BTN(B), BTN(A), BTN(X) } };    /* before there was a page for it: settings.ini, runner */
    PlayerInput *p = &g_input_map.p[0];
    for (int k = 0; k < 2 && !ad_port_setting("pad_layout"); k++)
        if (same_bind(&p->pad[GB_A], &old[k][0]) && same_bind(&p->pad[GB_B], &old[k][1]) && same_bind(&p->pad[GB_C], &old[k][2])) {
            for (int i = 4; i < 7; i++) *pad_at(i) = s_xbox[i];
            break;
        }
    for (int i = 0; i < AD_KEY_COUNT; i++) {
        const char *v = ad_port_setting(pad_setting(i));
        int code;
        char sign;
        s_pad_bind[i] = s_xbox[8 + i];
        if (!v) continue;
        if (!strcmp(v, "none")) s_pad_bind[i] = (GamepadBind){ GP_BIND_NONE, 0, 0 };
        else if (sscanf(v, "button:%d", &code) == 1 && code >= 0 && code < SDL_CONTROLLER_BUTTON_MAX) s_pad_bind[i] = (GamepadBind){ GP_BIND_BUTTON, code, 0 };
        else if (sscanf(v, "axis:%d:%c", &code, &sign) == 2 && code >= 0 && code < SDL_CONTROLLER_AXIS_MAX) s_pad_bind[i] = (GamepadBind){ GP_BIND_AXIS, code, sign == '-' ? -1 : 1 };
    }
}
static const char *pad_name(const GamepadBind *b)
{
    static const char *const button[] = { "A", "B", "X", "Y", "SELECT", "GUIDE", "START", "L3", "R3", "LB", "RB", "十字键上", "十字键下", "十字键左", "十字键右", "SHARE", "P1", "P2", "P3", "P4", "触摸板" };
    static const char *const axis[][2] = { { "左摇杆左", "左摇杆右" }, { "左摇杆上", "左摇杆下" }, { "右摇杆左", "右摇杆右" }, { "右摇杆上", "右摇杆下" }, { "LT", "LT" }, { "RT", "RT" } };
    if (b->kind == GP_BIND_BUTTON && b->code >= 0 && b->code < (int)(sizeof button / sizeof *button)) return button[b->code];
    if (b->kind == GP_BIND_AXIS && b->code >= 0 && b->code < 6) return axis[b->code][b->axis_dir > 0];
    return "无";
}
/* What is pressed now that can be given to an action; the left stick always moves the cursor. */
static int pad_pressed(GamepadBind *b)
{
    for (int i = 0; i < SDL_CONTROLLER_BUTTON_MAX; i++) {
        *b = (GamepadBind){ GP_BIND_BUTTON, i, 0 };
        if (i != SDL_CONTROLLER_BUTTON_GUIDE && gamepad_bind_held(b, 60)) return 1;
    }
    for (int i = SDL_CONTROLLER_AXIS_RIGHTX; i < SDL_CONTROLLER_AXIS_MAX; i++) for (int d = -1; d < 2; d += 2) {
        *b = (GamepadBind){ GP_BIND_AXIS, i, d };
        if (gamepad_bind_held(b, 60)) return 1;
    }
    return 0;
}
/* Tests: AD_TEST_PAD=<file> plugs in a virtual pad; the file holds "buttons lx ly rx ry lt rt", hex and decimal. */
static void test_pad(void)
{
    static const char *path;
    static SDL_Joystick *j;
    static int init;
    if (!init) {
        init = 1;
        path = getenv("AD_TEST_PAD");
        if (!path) return;
        SDL_VirtualJoystickDesc d;
        SDL_zero(d);
        d.version = SDL_VIRTUAL_JOYSTICK_DESC_VERSION; d.type = SDL_JOYSTICK_TYPE_GAMECONTROLLER;
        d.naxes = 6; d.nbuttons = 15; d.axis_mask = 0x3F; d.button_mask = 0x7FFF; d.name = "Test Pad";
        int n = SDL_JoystickAttachVirtualEx(&d);
        j = n >= 0 ? SDL_JoystickOpen(n) : NULL;
        if (!j) fprintf(stderr, "[ADS] No virtual pad: %s\n", SDL_GetError());
    }
    FILE *f = j ? fopen(path, "r") : NULL;
    if (!f) return;
    unsigned b;
    int a[6];
    if (fscanf(f, "%x %d %d %d %d %d %d", &b, a, a + 1, a + 2, a + 3, a + 4, a + 5) == 7) {
        for (int i = 0; i < 15; i++) SDL_JoystickSetVirtualButton(j, i, b >> i & 1);
        for (int i = 0; i < 6; i++) SDL_JoystickSetVirtualAxis(j, i, (Sint16)a[i]);
    }
    fclose(f);
}

static void keys_init(void)
{
    static int done;
    if (done) return;
    done = 1;
    for (int i = 0; i < AD_KEY_COUNT; i++) {
        const char *v = ad_port_setting(s_action[i].key);
        int k = v ? atoi(v) : 0;
        s_key[i] = k > 0 && k < SDL_NUM_SCANCODES ? k : s_action[i].standard;
    }
    pad_init();
}
int ad_key_down(int action)
{
    keys_init();
    const Uint8 *ks = SDL_GetKeyboardState(NULL);
    return (ks && ks[s_key[action]]) || ((g_input_map.p[0].device & INPUT_DEV_GAMEPAD) && gamepad_bind_held(&s_pad_bind[action], 40));
}
static int key_get(int row) { return row < 8 ? g_input_map.p[0].key[s_pad_key[row]] : s_key[row - 8]; }
static void key_put(int row, int code)
{
    if (row < 8) { g_input_map.p[0].key[s_pad_key[row]] = code; return; }
    char v[12];
    snprintf(v, sizeof v, "%d", code);
    s_key[row - 8] = code;
    ad_port_store(s_action[row - 8].key, v);
}

/* ==== text ==== */

typedef struct { uint32_t *px; int w, h; } Page;

static const uint32_t *glyph(unsigned code, int *w, int *h)
{
    char name[16];
    snprintf(name, sizeof name, "g%04X", code);
    return ad_art(name, w, h);
}
static unsigned next_char(const char **s)
{
    const unsigned char *p = (const unsigned char *)*s;
    unsigned c = *p++;
    int more = c >= 0xF0 ? 3 : c >= 0xE0 ? 2 : c >= 0xC0 ? 1 : 0;
    if (more) c &= 0x3Fu >> more;
    while (more-- && *p) c = c << 6 | (*p++ & 0x3Fu);
    *s = (const char *)p;
    return c;
}
static int text_width(const char *s)
{
    int x = 0, w, h;
    while (*s) x += glyph(next_char(&s), &w, &h) ? w : 14;
    return x;
}
static void dot(const Page *p, int x, int y, uint32_t col, unsigned a)      /* a 0-256 */
{
    if (x < 0 || y < 0 || x >= p->w || y >= p->h || !a) return;
    uint32_t *d = &p->px[y * p->w + x], o = *d;
    unsigned oa = o >> 24, na = a >= 256 ? 255 : a + oa * (256 - a) / 256;
    uint32_t r = 0;
    for (int s = 0; s < 24; s += 8) r |= (((o >> s & 255u) * (256 - a) + (col >> s & 255u) * a) >> 8) << s;
    *d = na << 24 | r;
}
static int text(const Page *p, int x, int y, const char *s, uint32_t col, unsigned alpha)
{
    int w, h;
    while (*s) {
        const uint32_t *g = glyph(next_char(&s), &w, &h);
        if (!g) { x += 14; continue; }
        for (int j = 0; j < h; j++) for (int i = 0; i < w; i++) {
            unsigned a = g[j * w + i] >> 24;
            if (a) dot(p, x + i, y + j, col, (a + (a >> 7)) * alpha >> 8);
        }
        x += w;
    }
    return x;
}
static void box(const Page *p, int x, int y, int w, int h, uint32_t col, unsigned a)
{
    for (int j = y; j < y + h; j++) for (int i = x; i < x + w; i++) dot(p, i, j, col, a);
}
/* The look of the game's own panels: near-black field, olive frame with a brass line. */
static void panel(const Page *p, int x, int y, int w, int h)
{
    static const struct { int in; uint32_t col; } ring[] = { { 0, 0x14140Cu }, { 3, 0x6E6C48u }, { 6, 0xB9B78Au }, { 9, 0x6E6C48u }, { 14, 0x2A2A1Cu } };
    for (int k = 0; k < 5; k++) box(p, x + ring[k].in, y + ring[k].in, w - 2 * ring[k].in, h - 2 * ring[k].in, ring[k].col, 256);
    box(p, x + 17, y + 17, w - 34, h - 34, 0x0A0C09u, 256);
}

/* ==== short message over the running game ==== */

static char s_toast[96];
static uint32_t s_toast_px[52 * 900];
static int s_toast_w, s_toast_left;             /* V-ints it still shows */
static void toast(const char *s)
{
    snprintf(s_toast, sizeof s_toast, "%s", s);
    fprintf(stderr, "[ADS] %s\n", s);
    s_toast_w = text_width(s) + 56;
    if (s_toast_w > 900) s_toast_w = 900;
    memset(s_toast_px, 0, sizeof s_toast_px);
    Page p = { s_toast_px, s_toast_w, 52 };
    box(&p, 0, 0, s_toast_w, 52, 0x6E6C48u, 256);
    box(&p, 3, 3, s_toast_w - 6, 46, 0x0A0C09u, 256);
    text(&p, 28, 7, s, 0xFFFFCEu, 256);
    s_toast_left = 130;
}
void ad_menu_say(int what)
{
    static const char *const say[] = {
        [AD_SAY_EMPTY] = "格纳库里没有部队", [AD_SAY_FULL] = "部队名额已满，不能出击",
        [AD_SAY_TOMORROW] = "今天格纳的部队，明天才能出击", [AD_SAY_OTHER_PLACE] = "格纳库里没有能从这里出击的部队",
        [AD_SAY_MERGE] = "点左右两边或按左右键移动车辆，点下方数据栏或按确定完成",
        [AD_SAY_AUTO] = "全自动执行", [AD_SAY_AUTO_NOTHING] = "全自动菜单里没有打开任何项目",
    };
    toast(say[what]);
    if (what == AD_SAY_MERGE) s_toast_left = 360;
}
void ad_menu_say_supplied(int units, unsigned cost)
{
    char s[64];
    snprintf(s, sizeof s, "自动补给 %d 支部队，花费 %u", units, cost);
    toast(s);
}
void ad_menu_say_reward(unsigned type)
{
    static const struct { uint16_t type; const char *name; } unit[] = {
        { 12, "飓风 I 战斗机" }, { 15, "喷火 I 战斗机" }, { 17, "喷火 V 战斗机" }, { 28, "MiG-3 战斗机" },
        { 29, "Yak-1 战斗机" }, { 31, "Yak-7B 战斗机" }, { 32, "La-5 战斗机" }, { 33, "La-5FN 战斗机" },
        { 44, "P-40B 战斗机" }, { 52, "P-51D 战斗机" }, { 64, "D.520 战斗机" }, { 103, "P-38F 战斗轰炸机" },
        { 107, "P-47B 战斗轰炸机" }, { 150, "Il-2 攻击机" }, { 151, "Il-2M 攻击机" }, { 154, "Pe-2 攻击机" },
        { 192, "英俊战士 I 鱼雷机" }, { 235, "惠灵顿 I 轰炸机" }, { 249, "Il-4 轰炸机" }, { 293, "灰狗装甲车" },
        { 333, "7TP 轻型坦克" }, { 346, "H35 轻型坦克" }, { 347, "H39 轻型坦克" }, { 376, "M3 格兰特坦克" },
        { 378, "谢尔曼 II 坦克" }, { 383, "萤火虫坦克" }, { 387, "BT-7A 坦克" }, { 391, "T-34/76A 坦克" },
        { 393, "T-34/76C 坦克" }, { 395, "T-34/85 坦克" }, { 397, "KV-1 坦克" }, { 399, "KV-1B 坦克" },
        { 400, "KV-1C 坦克" }, { 401, "KV-1s 坦克" }, { 404, "IS-2m 坦克" }, { 406, "M3 李坦克" },
        { 423, "S35 坦克" }, { 427, "B1bis 坦克" }, { 428, "Char 2C 坦克" }, { 436, "Mk IV A13 II 巡洋坦克" },
        { 438, "十字军 I 坦克" }, { 439, "十字军 II 坦克" }, { 443, "克伦威尔 VII 坦克" }, { 444, "挑战者坦克" },
        { 447, "Mk II A10 坦克" }, { 449, "玛蒂尔达 II 坦克" }, { 450, "瓦伦丁 I 坦克" }, { 457, "丘吉尔 VII 坦克" },
        { 491, "阿基里斯反坦克炮" }, { 493, "M10 反坦克炮" }, { 495, "地狱猫反坦克炮" }, { 496, "M36 反坦克炮" },
        { 507, "KV-8 喷火坦克" }, { 516, "KV-2A 重步兵炮" }, { 518, "SU-152 重步兵炮" }, { 529, "M7 牧师自行火炮" },
        { 533, "喀秋莎火箭炮" }, { 579, "2 磅反坦克炮" }, { 580, "6 磅反坦克炮" }, { 583, "57mm M41 反坦克炮" },
        { 584, "76.2mm M36 反坦克炮" }, { 589, "37mm 博福斯反坦克炮" }, { 591, "25mm SA34 反坦克炮" }, { 592, "75mm M1897 反坦克炮" },
        { 597, "25 磅炮" }, { 598, "5.5 英寸榴弹炮" }, { 600, "122mm 榴弹炮" }, { 601, "152mm 榴弹炮" },
        { 612, "40mm 博福斯高射炮" }, { 614, "94mm 高射炮" }, { 616, "85mm 高射炮" }, { 686, "斯图亚特 I 轻型坦克" },
    };
    char s[96];
    for (size_t i = 0; i < sizeof unit / sizeof *unit; i++) if (unit[i].type == type) {
        snprintf(s, sizeof s, "过关奖励：%s，可以出击", unit[i].name);
        toast(s);
        s_toast_left = 360;
    }
}
void ad_menu_row(int y, uint32_t *row, int width)
{
    int j = y - 60;
    if (s_toast_left <= 0 || j < 0 || j >= 52 || s_toast_w > width) return;
    memcpy(row + (width - s_toast_w) / 2, &s_toast_px[j * s_toast_w], (size_t)s_toast_w * sizeof *row);
}

/* ==== save states ==== */

typedef struct { int used; char line[2][64]; uint32_t *thumb; } Slot;
#define TW 398
#define TH 224
static char s_dir[400];                         /* data folder with its last separator */
static Slot s_slot[SLOTS];

static void slot_path(char *out, size_t n, int slot, const char *ext) { snprintf(out, n, "%squick%d.%s", s_dir, slot + 1, ext); }
static void slot_read(int slot)
{
    Slot *s = &s_slot[slot];
    char path[512];
    slot_path(path, sizeof path, slot, "state");
    FILE *f = fopen(path, "rb");
    s->used = f != NULL;
    if (f) fclose(f);
    s->line[0][0] = s->line[1][0] = 0;
    free(s->thumb);
    s->thumb = NULL;
    if (!s->used) return;
    slot_path(path, sizeof path, slot, "txt");
    if ((f = fopen(path, "r"))) {
        for (int i = 0; i < 2; i++) if (fgets(s->line[i], sizeof s->line[i], f)) s->line[i][strcspn(s->line[i], "\r\n")] = 0;
        fclose(f);
    }
    slot_path(path, sizeof path, slot, "bmp");
    SDL_Surface *b = SDL_LoadBMP(path), *c = b ? SDL_ConvertSurfaceFormat(b, SDL_PIXELFORMAT_ARGB8888, 0) : NULL;
    if (c && c->w == TW && c->h == TH && (s->thumb = malloc(TW * TH * 4)))
        for (int y = 0; y < TH; y++) memcpy(s->thumb + y * TW, (uint8_t *)c->pixels + y * c->pitch, TW * 4);
    SDL_FreeSurface(c);
    SDL_FreeSurface(b);
}
static int slot_save(int slot)
{
    char path[512];
    slot_path(path, sizeof path, slot, "state");
    if (!runner_save_state_file(path)) return 0;
    slot_path(path, sizeof path, slot, "txt");
    FILE *f = fopen(path, "w");
    if (f) {
        time_t now = time(NULL);
        char when[32];
        strftime(when, sizeof when, "%Y-%m-%d %H:%M", localtime(&now));
        fprintf(f, "19%02d.%d.%d\n%s\n", g_ram[0xCC14], g_ram[0xCC15], g_ram[0xCC16], when);
        fclose(f);
    }
    if (g_hd_frame_w >= TW && g_hd_frame_h >= TH) {
        SDL_Surface *b = SDL_CreateRGBSurfaceWithFormat(0, TW, TH, 32, SDL_PIXELFORMAT_ARGB8888);
        if (b) {
            for (int y = 0; y < TH; y++) for (int x = 0; x < TW; x++)
                ((uint32_t *)(void *)((uint8_t *)b->pixels + y * b->pitch))[x] = g_hd_frame[(y * g_hd_frame_h / TH) * GENESIS_HD_STRIDE + x * g_hd_frame_w / TW] | 0xFF000000u;
            slot_path(path, sizeof path, slot, "bmp");
            SDL_SaveBMP(b, path);
            SDL_FreeSurface(b);
        }
    }
    slot_read(slot);
    return 1;
}
static int slot_load(int slot)
{
    char path[512];
    slot_path(path, sizeof path, slot, "state");
    int ok = runner_load_state_file(path);
    if (ok) ad_music_state_loaded();
    return ok;
}

/* The slot of the save and load keys. */
static int slot_now(void)
{
    const char *v = ad_port_setting("quick_slot");
    int n = v ? atoi(v) : 1;
    return n >= 1 && n <= SLOTS ? n - 1 : 0;
}
static void slot_choose(int slot)
{
    char v[8];
    snprintf(v, sizeof v, "%d", slot + 1);
    ad_port_store("quick_slot", v);
}
static void slot_toast(const char *form, int slot)      /* form: one %d */
{
    char s[64];
    snprintf(s, sizeof s, form, slot + 1);
    toast(s);
}

/* ==== switches ==== */

static const char *on_off(int on) { return on ? "开" : "关"; }
static SDL_Window *s_window;
static const char *v_art(void)   { return on_off(ad_hd_on()); }
static void        d_art(int d)  { (void)d; ad_hd_toggle(); }
static const char *v_zoom(void)  { static const char *const n[3] = { "近", "远", "原版" }; return n[ad_mapzoom_size()]; }
static void        d_zoom(int d) { ad_mapzoom_set_size((ad_mapzoom_size() + (d < 0 ? 2 : 1)) % 3); }
static const char *v_mouse(void) { return on_off(ad_mouse_on()); }
static void        d_mouse(int d) { (void)d; ad_mouse_switch(!ad_mouse_on()); }
/* A value on a bar: arrow keys step it, the mouse sets it. */
typedef struct { int n; int (*get)(void); void (*set)(int); } Slider;
#define SPEEDS 10
static const double s_speeds[SPEEDS] = { 1, 2, 3, 4, 6, 8, 12, 16, 32, GAME_FF_UNLIMITED };
static const char *const s_speed_name[SPEEDS] = { "1x", "2x", "3x", "4x", "6x", "8x", "12x", "16x", "32x", "不限速" };
static int s_speed, s_hold = -1;                /* index into s_speeds: always / while the key is held */
static int  speed_get(void)  { return s_speed; }
static void speed_set(int v) { s_speed = v; }
static int  hold_get(void)
{
    if (s_hold < 0) {
        const char *v = ad_port_setting("hold_speed");
        s_hold = 5;
        for (int i = 1; v && i < SPEEDS; i++) if (atoi(v) == i) s_hold = i;
    }
    return s_hold;
}
static void hold_set(int v)
{
    char b[8];
    s_hold = v < 1 ? 1 : v;
    snprintf(b, sizeof b, "%d", s_hold);
    ad_port_store("hold_speed", b);
}
static int  volume_get(void) { return g_app_config.volume / 10; }
static void volume_set(int v) { g_app_config.volume = v * 10; audio_set_master_volume(g_app_config.volume); }
static int  music_get(void)  { return ad_music_volume() / 10; }
static void music_set(int v) { ad_music_set_volume(v * 10); }
static int  effect_get(void)  { return ad_effect_volume() / 10; }
static void effect_set(int v) { ad_effect_set_volume(v * 10); }
static const Slider s_bar_music = { 21, music_get, music_set }, s_bar_effect = { 21, effect_get, effect_set };
static const Slider s_bar_speed = { SPEEDS, speed_get, speed_set }, s_bar_hold = { SPEEDS, hold_get, hold_set },
                    s_bar_turn = { 7, ad_ff_turn_speed, ad_ff_set_turn_speed }, s_bar_battle = { 4, ad_ff_battle, ad_ff_set_battle },
                    s_bar_volume = { 21, volume_get, volume_set };
static void slide(const Slider *b, int v) { b->set(v < 0 ? 0 : v >= b->n ? b->n - 1 : v); }

static const char *v_turn(void)  { static const char *const n[7] = { "关", "2x", "4x", "8x", "16x", "32x", "不限速" }; return n[ad_ff_turn_speed()]; }
static const char *v_battle(void) { static const char *const n[4] = { "1x", "2x", "4x", "不限速" }; return n[ad_ff_battle()]; }
static const char *v_hold(void)  { return s_speed_name[hold_get()]; }
static const char *v_cuts(void)  { return on_off(ad_ff_cuts()); }
static void        d_cuts(int d) { (void)d; ad_ff_set_cuts(!ad_ff_cuts()); }
static const char *v_full(void)  { return on_off((SDL_GetWindowFlags(s_window) & SDL_WINDOW_FULLSCREEN_DESKTOP) != 0); }
static void        d_full(int d)
{
    (void)d;
    int now = (SDL_GetWindowFlags(s_window) & SDL_WINDOW_FULLSCREEN_DESKTOP) != 0;
    SDL_SetWindowFullscreen(s_window, now ? 0 : SDL_WINDOW_FULLSCREEN_DESKTOP);
    g_app_config.fullscreen = !now;
}
static const char *v_volume(void) { static char b[8]; snprintf(b, sizeof b, "%d", g_app_config.volume); return b; }
static const char *v_music(void) { static char b[8]; snprintf(b, sizeof b, "%d", ad_music_volume()); return b; }
static const char *v_effect(void) { static char b[8]; snprintf(b, sizeof b, "%d", ad_effect_volume()); return b; }
static const char *v_ring(void)  { return on_off(ad_extra_on(AD_EXTRA_RING)); }
static void        d_ring(int d) { (void)d; ad_extra_set(AD_EXTRA_RING, !ad_extra_on(AD_EXTRA_RING)); }
static const char *v_hangar(void)  { return on_off(ad_extra_on(AD_EXTRA_HANGAR)); }
static void        d_hangar(int d) { (void)d; ad_extra_set(AD_EXTRA_HANGAR, !ad_extra_on(AD_EXTRA_HANGAR)); }
static const char *v_supply(void)  { return on_off(ad_extra_on(AD_EXTRA_SUPPLY)); }
static void        d_supply(int d) { (void)d; ad_extra_set(AD_EXTRA_SUPPLY, !ad_extra_on(AD_EXTRA_SUPPLY)); }
static const char *v_limit(void)  { return on_off(ad_extra_on(AD_EXTRA_LIMIT)); }
static void        d_limit(int d) { (void)d; ad_extra_set(AD_EXTRA_LIMIT, !ad_extra_on(AD_EXTRA_LIMIT)); }
static const char *v_vehicle(void) { return on_off(ad_extra_on(AD_EXTRA_VEHICLE)); }
static void        d_vehicle(int d) { (void)d; ad_extra_set(AD_EXTRA_VEHICLE, !ad_extra_on(AD_EXTRA_VEHICLE)); }
static const char *v_shop(void)  { return on_off(ad_extra_on(AD_EXTRA_SHOP)); }
static void        d_shop(int d) { (void)d; ad_extra_set(AD_EXTRA_SHOP, !ad_extra_on(AD_EXTRA_SHOP)); }
static const char *v_evolve(void) { return on_off(ad_extra_on(AD_EXTRA_EVOLVE)); }
static void        d_evolve(int d) { (void)d; ad_extra_set(AD_EXTRA_EVOLVE, !ad_extra_on(AD_EXTRA_EVOLVE)); }
static const char *v_gun(void) { return on_off(ad_extra_on(AD_EXTRA_GUN)); }
static void        d_gun(int d) { (void)d; ad_extra_set(AD_EXTRA_GUN, !ad_extra_on(AD_EXTRA_GUN)); }
static const char *v_mobile(void) { return on_off(ad_extra_on(AD_EXTRA_MOBILE)); }
static void        d_mobile(int d) { (void)d; ad_extra_set(AD_EXTRA_MOBILE, !ad_extra_on(AD_EXTRA_MOBILE)); }
static const char *v_minimap(void) { return on_off(ad_minimap_on()); }
static void        d_minimap(int d) { (void)d; ad_minimap_switch(!ad_minimap_on()); }
static const char *v_detail(void) { return ad_ground_low() ? "低" : "高"; }
static void        d_detail(int d) { (void)d; ad_ground_detail(!ad_ground_low()); }
static const char *v_reward(void) { return on_off(ad_extra_on(AD_EXTRA_REWARD)); }
static void        d_reward(int d) { (void)d; ad_extra_set(AD_EXTRA_REWARD, !ad_extra_on(AD_EXTRA_REWARD)); }
static const char *v_airzoc(void) { return on_off(ad_extra_on(AD_EXTRA_AIRZOC)); }
static void        d_airzoc(int d) { (void)d; ad_extra_set(AD_EXTRA_AIRZOC, !ad_extra_on(AD_EXTRA_AIRZOC)); }
static const char *v_scout(void) { return on_off(ad_extra_on(AD_EXTRA_SCOUT)); }
static void        d_scout(int d) { (void)d; ad_extra_set(AD_EXTRA_SCOUT, !ad_extra_on(AD_EXTRA_SCOUT)); }
static const struct { const char *label; const char *(*value)(void); void (*step)(int); const Slider *bar; } s_feature[] = {
    { "高清画面", v_art, d_art, NULL },
    { "地图大小", v_zoom, d_zoom, NULL },
    { "地图细节", v_detail, d_detail, NULL },
    { "小地图", v_minimap, d_minimap, NULL },
    { "鼠标操作", v_mouse, d_mouse, NULL },
    { "敌方回合速度", v_turn, NULL, &s_bar_turn },
    { "敌方回合的战斗速度", v_battle, NULL, &s_bar_battle },
    { "按住加速键的速度", v_hold, NULL, &s_bar_hold },
    { "快速跳过黑屏", v_cuts, d_cuts, NULL },
    { "全屏", v_full, d_full, NULL },
    { "总音量", v_volume, NULL, &s_bar_volume },
    { "音乐音量", v_music, NULL, &s_bar_music },
    { "音效音量", v_effect, NULL, &s_bar_effect },
    { "机场周围补给", v_ring, d_ring, NULL },
    { "格纳库", v_hangar, d_hangar, NULL },
    { "回合开始时自动补给", v_supply, d_supply, NULL },
    { "名额只限出击部队", v_limit, d_limit, NULL },
    { "载具和反坦克炮全部可生产", v_shop, d_shop, NULL },
    { "单位载具", v_vehicle, d_vehicle, NULL },
    { "步兵配反坦克炮", v_gun, d_gun, NULL },
    { "进化后保留经验", v_evolve, d_evolve, NULL },
    { "自走炮移动后攻击", v_mobile, d_mobile, NULL },
    { "侦察单位分段移动", v_scout, d_scout, NULL },
    { "战役过关奖励", v_reward, d_reward, NULL },
    { "飞机不阻挡地面部队", v_airzoc, d_airzoc, NULL },
};
#define FEATURES ((int)(sizeof s_feature / sizeof *s_feature))
#define FEATURES_LEFT 13                        /* picture, speed, sound; the rules stand in the right column */

double ad_menu_speed(void)
{
    static double test = -1;                    /* AD_TEST_SPEED: a speed for the whole launch */
    if (test < 0) { const char *e = getenv("AD_TEST_SPEED"); test = e ? atof(e) : 0; }
    if (test > 0) return test;
    int hold = ad_key_down(AD_KEY_FAST) && !input_gameplay_blocked() ? hold_get() : 0;
    return s_speeds[hold > s_speed ? hold : s_speed];
}

/* ==== the menu ==== */

enum { P_MAIN, P_SAVE, P_LOAD, P_KEYS, P_PAD, P_FEATURES, P_MUSIC, P_RESTART, P_QUIT };
enum { M_CONTINUE, M_SAVE, M_LOAD, M_SPEED, M_KEYS, M_PAD, M_FEATURES, M_MUSIC, M_RESTART, M_QUIT, M_ROWS };
static const char *const s_main[M_ROWS] = { "继续游戏", "即时存档", "即时读档", "游戏速度", "按键设置", "手柄设置", "功能开关", "音乐", "重新启动游戏", "退出游戏" };
static int s_by_pad;                            /* the last input came from the pad: the help names its buttons */
static int s_page, s_row, s_wait_key, s_open, s_changed, s_can_save;
static const char *s_note;
#define PW 1592
#define PH 896
static uint32_t s_px[PW * PH];
typedef struct { int x, y, w, h; } Rect;
static Rect s_hit[40];
static int  s_hits;
static Rect s_bar_at[40];                       /* the bar of a row, w = 0 none */
static const Slider *bar_of(int row)
{
    return s_page == P_FEATURES ? s_feature[row].bar : s_page == P_MAIN && row == M_SPEED ? &s_bar_speed : NULL;
}

/* ==== the music page: what the band plays, and every piece to listen to ==== */

enum { MU_VERSION, MU_GERMAN, MU_LISTEN, MU_STOP, MU_SET };       /* then the pieces */
static int s_listen_original;
static int s_direct;                            /* opened from the title menu: back closes everything */
static const char s_only_band[] = "原版游戏没有这首曲子，只有军乐版";
static const char s_no_band[] = "缺少 music.bin，只能播放原版";
static const char s_not_here[] = "这个版本没有收录这首的军乐版，可以试听原版";
/* The rows in use: a music.bin may lack pieces. What neither the band nor the game can play has no row, nor has a choice of one. */
static int s_mu[MU_SET + AD_TUNES];
static int mu_rows(void)
{
    int n = 0;
    for (int id = 0; id < MU_SET + AD_TUNES; id++) {
        if (id == MU_GERMAN && ad_music_german_next(1) == ad_music_german()) continue;
        if (id >= MU_SET && !ad_music_has(id - MU_SET, 0) && !ad_music_has(id - MU_SET, 1)) continue;
        s_mu[n++] = id;
    }
    return n;
}
static int mu_row(int id)
{
    int n = mu_rows();
    for (int i = 0; i < n; i++) if (s_mu[i] >= id) return i;
    return 0;
}
static const char *v_version(int original) { return original ? "原版" : "军乐版"; }
static const char *v_german(void)
{
    static const char *const n[4] = { "PAX GERMANA", "Erika", "装甲兵之歌", "轮流播放" };
    return n[ad_music_german()];
}
static void music_step(int d)
{
    int id = s_mu[s_row];
    s_note = NULL;
    if (id == MU_VERSION) { if (ad_music_ready()) ad_music_set_band(!ad_music_band()); else s_note = s_no_band; }
    else if (id == MU_GERMAN) ad_music_set_german(ad_music_german_next(d));
    else if (id == MU_LISTEN) {
        int k = ad_music_listening();
        if (!ad_music_ready()) { s_note = s_no_band; return; }
        s_listen_original ^= 1;
        if (k >= 0) { if (ad_music_has(k, s_listen_original)) ad_music_listen(k, s_listen_original); else { ad_music_listen(-1, 0); s_note = s_listen_original ? s_only_band : s_not_here; } }
    }
}
static void music_accept(void)
{
    int id = s_mu[s_row], k = id - MU_SET;
    s_note = NULL;
    if (id < MU_STOP) { music_step(1); return; }
    if (id == MU_STOP || k == ad_music_listening()) ad_music_listen(-1, 0);
    else if (ad_music_has(k, s_listen_original)) ad_music_listen(k, s_listen_original);
    else s_note = s_listen_original ? s_only_band : ad_music_ready() ? s_not_here : s_no_band;
}

static int rows_of(int page)
{
    if (page == P_MUSIC) return mu_rows();
    return page == P_MAIN ? M_ROWS : page == P_SAVE || page == P_LOAD ? SLOTS : page == P_KEYS || page == P_PAD ? KEY_ROWS + 1 : page == P_FEATURES ? FEATURES : 2;
}
static void go(int page, int row)
{
    if (s_page == P_MUSIC && page != P_MUSIC) { ad_music_listen_end(); audio_set_playback_enabled(0); }
    if (page == P_MUSIC) { s_listen_original = !ad_music_ready(); audio_set_playback_enabled(1); ad_music_listen(-1, 0); mu_rows(); }
    s_page = page; s_row = row; s_wait_key = 0; s_note = NULL;
}

static void row(const Page *p, int i, int x, int y, int w, const char *label, const char *value, int dim)
{
    int on = i == s_row;
    if (on) box(p, x, y, w, 46, 0xE9E7C4u, 256);
    uint32_t col = on ? 0x0A0C09u : dim ? 0x77765Cu : 0xF4F2D8u;
    text(p, x + 20, y + 4, label, col, 256);
    if (value) text(p, x + w - 20 - text_width(value), y + 4, value, on ? col : dim ? col : 0xF2CE2Au, 256);
    const Slider *b = bar_of(i);
    s_bar_at[s_hits] = (Rect){ x + w - 400, y, b ? 240 : 0, 46 };
    if (b) {
        int bx = x + w - 400, at = b->get() * 240 / (b->n - 1);
        box(p, bx, y + 20, 240, 6, on ? 0xA9A785u : 0x3A3A28u, 256);
        box(p, bx, y + 20, at, 6, on ? 0x4A4A2Cu : 0xB9B78Au, 256);
        box(p, bx + at - 6, y + 11, 12, 24, on ? 0x0A0C09u : 0xF2CE2Au, 256);
    }
    s_hit[s_hits++] = (Rect){ x, y, w, 46 };
}
static const char *key_name(int code)
{
    if (code <= 0) return "无";
    switch (code) {
    case SDL_SCANCODE_UP: return "↑";
    case SDL_SCANCODE_DOWN: return "↓";
    case SDL_SCANCODE_LEFT: return "←";
    case SDL_SCANCODE_RIGHT: return "→";
    case SDL_SCANCODE_RETURN: return "回车";
    case SDL_SCANCODE_SPACE: return "空格";
    default: break;
    }
    const char *n = SDL_GetScancodeName((SDL_Scancode)code);
    return n && *n ? n : "?";
}
static void paint(void)
{
    static const char *const title[] = { "游戏菜单", "即时存档", "即时读档", "按键设置", "手柄设置", "功能开关", "音乐", "重新启动游戏", "退出游戏" };
    Page p = { s_px, PW, PH };
    for (int i = 0; i < PW * PH; i++) s_px[i] = 0x96000000u;
    s_hits = 0;
    int slots = s_page == P_SAVE || s_page == P_LOAD, keys = s_page == P_KEYS || s_page == P_PAD;
    int w = slots ? 1080 : keys ? 1000 : s_page == P_MUSIC ? 1360 : s_page == P_FEATURES ? 1500 : s_page == P_MAIN ? 860 : 660, n = rows_of(s_page), lines = keys ? 9 : s_page == P_FEATURES ? (FEATURES_LEFT > FEATURES - FEATURES_LEFT ? FEATURES_LEFT : FEATURES - FEATURES_LEFT) : s_page == P_MUSIC ? n - mu_row(MU_SET) : n;
    int h = 176 + lines * 54 + (slots ? 10 : 0), x = (PW - w) / 2, y = (PH - h) / 2;
    panel(&p, x, y, w, h);
    text(&p, x + 44, y + 30, title[s_page], 0xF2CE2Au, 256);
    box(&p, x + 40, y + 78, w - 80, 2, 0x6E6C48u, 256);
    int rx = x + 40, ry = y + 94, rw = w - 80;
    if (s_page == P_MAIN) {
        for (int i = 0; i < n; i++) row(&p, i, rx, ry + i * 54, rw, s_main[i], i == M_SPEED ? s_speed_name[s_speed] : NULL, i == M_SAVE && !s_can_save);
    } else if (slots) {
        for (int i = 0; i < n; i++) {
            char label[32];
            snprintf(label, sizeof label, "%d", i + 1);
            const Slot *s = &s_slot[i];
            row(&p, i, rx, ry + i * 54, rw - TW - 30, label, s->used ? s->line[1] : "空", s_page == P_LOAD && !s->used);
            if (s->used) text(&p, rx + 60, ry + i * 54 + 4, s->line[0], i == s_row ? 0x0A0C09u : 0xF4F2D8u, 256);
        }
        const Slot *s = &s_slot[s_row];
        int tx = rx + rw - TW, ty = ry + 4;
        box(&p, tx - 3, ty - 3, TW + 6, TH + 6, 0x6E6C48u, 256);
        box(&p, tx, ty, TW, TH, 0x14160Fu, 256);
        if (s->thumb) for (int j = 0; j < TH; j++) memcpy(&s_px[(ty + j) * PW + tx], s->thumb + j * TW, TW * 4);
    } else if (keys) {
        int half = (rw - 30) / 2;
        for (int i = 0; i < KEY_ROWS; i++)
            row(&p, i, rx + (i < 8 ? 0 : half + 30), ry + (i < 8 ? i : i - 8) * 54, half, i < 8 ? s_pad_label[i] : s_action[i - 8].label,
                s_wait_key && i == s_row ? "请按键" : s_page == P_PAD ? pad_name(pad_at(i)) : key_name(key_get(i)), 0);
        row(&p, KEY_ROWS, rx, ry + 8 * 54, half, "恢复默认按键", NULL, 0);
    } else if (s_page == P_FEATURES) {
        int half = (rw - 30) / 2;
        for (int i = 0; i < n; i++)
            row(&p, i, rx + (i < FEATURES_LEFT ? 0 : half + 30), ry + (i < FEATURES_LEFT ? i : i - FEATURES_LEFT) * 54, half, s_feature[i].label, s_feature[i].value(), 0);
    } else if (s_page == P_MUSIC) {
        int left = 540, now = ad_music_listening();
        for (int i = 0, at = 0; i < n; i++) {
            int id = s_mu[i], k = id - MU_SET;
            if (id == MU_VERSION) row(&p, i, rx, ry, left, "游戏中的音乐", v_version(!ad_music_band()), !ad_music_ready());
            else if (id == MU_GERMAN) row(&p, i, rx, ry + 54, left, "德军的曲子", v_german(), !ad_music_band());
            else if (id == MU_LISTEN) row(&p, i, rx, ry + 3 * 54, left, "试听版本", v_version(s_listen_original), 0);
            else if (id == MU_STOP) row(&p, i, rx, ry + 4 * 54, left, "停止试听", NULL, now < 0);
            else row(&p, i, rx + left + 30, ry + at++ * 54, rw - left - 30, ad_tune_name[k], k == now ? "播放中" : NULL, !ad_music_has(k, s_listen_original));
        }
    } else {
        row(&p, 0, rx, ry, rw, "取消", NULL, 0);
        row(&p, 1, rx, ry + 54, rw, s_page == P_QUIT ? "退出，未存档的进度会丢失" : "重启，未存档的进度会丢失", NULL, 0);
    }
    const char *help = s_note ? s_note : s_wait_key ? (s_page == P_PAD ? "按下手柄上的新按键，按 SELECT 放弃" : "按下新的按键，按 Esc 放弃") :
                       s_page == P_PAD && !gamepad_player_connected(0) ? "没有检测到手柄" :
                       s_page == P_PAD ? "A 修改，B 返回，SELECT 固定为打开菜单" :
                       s_by_pad ? (s_page == P_MAIN || s_page == P_FEATURES ? "A 确定，B 返回，左右调整" : "A 确定，B 返回") :
                       keys ? "回车键修改，按 Esc 返回" : s_page == P_FEATURES ? "左右键切换，按 Esc 返回" : s_page == P_MUSIC ? "回车键试听或停止，左右键切换，按 Esc 返回" :
                       s_page == P_MAIN ? "左右键或鼠标调整速度" : "按 Esc 返回";
    text(&p, x + 44, y + h - 62, help, s_note ? 0xFF9A5Au : 0x9C9A78u, 256);
}

static void step(int d)
{
    const Slider *b = bar_of(s_row);
    if (b) slide(b, b->get() + d);
    else if (s_page == P_FEATURES) s_feature[s_row].step(d);
    else if (s_page == P_MUSIC) {
        if (s_mu[s_row] < MU_STOP) music_step(d);
        else if (s_mu[s_row] >= MU_SET && d < 0) s_row = mu_row(MU_LISTEN);
        else if (s_mu[s_row] == MU_STOP && d > 0) s_row = mu_row(MU_SET);
    }
    else if (s_page == P_KEYS || s_page == P_PAD) {     /* the other column */
        if (d > 0 && s_row < 8) s_row = 8 + (s_row < AD_KEY_COUNT ? s_row : AD_KEY_COUNT - 1);
        else if (d < 0 && s_row >= 8 && s_row < KEY_ROWS) s_row -= 8;
    }
    s_changed = 1;
}
static void back(void)
{
    static const int from[] = { 0, M_SAVE, M_LOAD, M_KEYS, M_PAD, M_FEATURES, M_MUSIC, M_RESTART, M_QUIT };
    if (s_page == P_MAIN || (s_direct && s_page == P_MUSIC)) s_open = 0; else go(P_MAIN, from[s_page]);
}
static const char s_no_save[] = "只能在己方回合的地图上、没有选中单位时存档";
static void accept(const RunnerHostMenu *m)
{
    s_note = NULL;
    switch (s_page) {
    case P_MAIN:
        switch (s_row) {
        case M_CONTINUE: s_open = 0; break;
        case M_SAVE: if (s_can_save) go(P_SAVE, slot_now()); else s_note = s_no_save; break;
        case M_LOAD: go(P_LOAD, slot_now()); break;
        case M_SPEED: step(1); break;
        case M_KEYS: go(P_KEYS, 0); break;
        case M_PAD: go(P_PAD, 0); break;
        case M_FEATURES: go(P_FEATURES, 0); break;
        case M_MUSIC: go(P_MUSIC, 0); break;
        case M_RESTART: go(P_RESTART, 0); break;
        default: go(P_QUIT, 0); break;
        }
        break;
    case P_SAVE:
        s_note = slot_save(s_row) ? "已存档" : "存档失败";
        slot_choose(s_row);
        break;
    case P_LOAD:
        if (!s_slot[s_row].used) s_note = "这个位置没有存档";
        else if (slot_load(s_row)) { slot_choose(s_row); s_open = 0; toast("已读档"); }
        else s_note = "读档失败，存档可能来自别的版本";
        break;
    case P_KEYS: case P_PAD:
        if (s_row < KEY_ROWS) s_wait_key = 1;
        else {
            for (int i = 0; i < KEY_ROWS; i++) if (s_page == P_PAD) pad_put(i, s_xbox[i]); else key_put(i, i < 8 ? s_pad_standard[i] : s_action[i - 8].standard);
            s_changed = 1;
            s_note = "已恢复默认按键";
        }
        break;
    case P_FEATURES: step(1); break;
    case P_MUSIC: music_accept(); break;
    case P_RESTART:
        if (s_row == 1) {
            audio_discard_playback();
            glue_restart_game_fiber(SOFT_RESET_PC);
            s_open = 0;
        } else back();
        break;
    default:
        if (s_row == 1) { *m->running = 0; s_open = 0; } else back();
        break;
    }
}
static void new_key(int code)
{
    s_wait_key = 0;
    if (code == SDL_SCANCODE_ESCAPE) return;
    if (code == SDL_SCANCODE_F8 || code == SDL_SCANCODE_F11 || code == SDL_SCANCODE_F12) { s_note = "这个键已有固定用途"; return; }
    int old = key_get(s_row);
    for (int i = 0; i < KEY_ROWS; i++)          /* taken: the two change places */
        if (i != s_row && key_get(i) == code) { key_put(i, old); s_note = "与原来使用该键的功能互换"; }
    key_put(s_row, code);
    s_changed = 1;
}

static void new_button(GamepadBind b)
{
    s_wait_key = 0;
    if (b.kind == GP_BIND_BUTTON && b.code == SDL_CONTROLLER_BUTTON_BACK) return;
    GamepadBind old = *pad_at(s_row);
    for (int i = 0; i < KEY_ROWS; i++)
        if (i != s_row && same_bind(pad_at(i), &b)) { pad_put(i, old); s_note = "与原来使用该键的功能互换"; }
    pad_put(s_row, b);
    s_changed = 1;
}
static uint32_t pad_menu(void)                  /* the pad's buttons for this menu, the left stick as arrows */
{
    static const struct { GamepadBind b; uint32_t bit; } stick[4] = { { AXIS(LEFTY, -1), GP_OVERLAY_UP }, { AXIS(LEFTY, 1), GP_OVERLAY_DOWN },
                                                                      { AXIS(LEFTX, -1), GP_OVERLAY_LEFT }, { AXIS(LEFTX, 1), GP_OVERLAY_RIGHT } };
    uint32_t m = gamepad_overlay_mask();
    for (int i = 0; i < 4; i++) if (gamepad_bind_held(&stick[i].b, 60)) m |= stick[i].bit;
    return m;
}

static void present(const RunnerHostMenu *m, SDL_Texture *t)
{
    int lw = 0, lh = 0;
    m->draw_frame(m->renderer);
    SDL_RenderGetLogicalSize(m->renderer, &lw, &lh);
    if (lw <= 0 || lh <= 0) SDL_GetRendererOutputSize(m->renderer, &lw, &lh);
    int w = lh * PW / PH;
    SDL_Rect dst = { (lw - w) / 2, 0, w, lh };
    SDL_UpdateTexture(t, NULL, s_px, PW * 4);
    SDL_RenderCopy(m->renderer, t, NULL, &dst);
    SDL_RenderPresent(m->renderer);
}
static int s_mouse_x;                           /* page pixels, set by row_under */
static int row_under(const RunnerHostMenu *m, int wx, int wy)
{
    int lw = 0, lh = 0;
    float lx, ly;
    SDL_RenderGetLogicalSize(m->renderer, &lw, &lh);
    if (lh <= 0) return -1;
    SDL_RenderWindowToLogical(m->renderer, wx, wy, &lx, &ly);
    int x = (int)((lx - (float)(lw - lh * PW / PH) / 2) * PH / lh), y = (int)(ly * PH / lh);
    s_mouse_x = x;
    for (int i = 0; i < s_hits; i++)
        if (x >= s_hit[i].x && x < s_hit[i].x + s_hit[i].w && y >= s_hit[i].y && y < s_hit[i].y + s_hit[i].h) return i;
    return -1;
}

/* The mouse at s_mouse_x on the bar of row r; 0 = it is beside the bar. */
static int bar_drag(int r, int anywhere)
{
    const Slider *b = bar_of(r);
    const Rect *at = &s_bar_at[r];
    if (!b || (!anywhere && (s_mouse_x < at->x - 12 || s_mouse_x > at->x + at->w + 12))) return 0;
    slide(b, ((s_mouse_x - at->x) * (b->n - 1) * 2 + at->w) / (2 * at->w));
    s_changed = 1;
    return 1;
}

static void dump_page(void)                     /* tests: AD_MENU_SHOT=<file> gets every page shown */
{
    const char *e = getenv("AD_MENU_SHOT");
    static int n;
    if (!e) return;
    char path[512];
    snprintf(path, sizeof path, "%s%02d.bmp", e, n++);
    SDL_Surface *s = SDL_CreateRGBSurfaceWithFormatFrom(s_px, PW, PH, 32, PW * 4, SDL_PIXELFORMAT_ARGB8888);
    if (s) { SDL_SaveBMP(s, path); SDL_FreeSurface(s); }
}

static void run(const RunnerHostMenu *m)
{
    SDL_Texture *t = SDL_CreateTexture(m->renderer, SDL_PIXELFORMAT_ARGB8888, SDL_TEXTUREACCESS_STREAMING, PW, PH);
    if (!t) return;
    SDL_SetTextureBlendMode(t, SDL_BLENDMODE_BLEND);
    SDL_SetTextureScaleMode(t, SDL_ScaleModeLinear);
    s_window = m->window;
    s_open = 1;
    s_changed = 0;
    s_can_save = ad_state_possible();
    for (int i = 0; i < SLOTS; i++) slot_read(i);
    s_page = P_MAIN;
    if (s_direct) go(P_MUSIC, mu_row(MU_SET)); else go(P_MAIN, 0);
    uint32_t pad = pad_menu();
    Uint64 sound_at = SDL_GetPerformanceCounter();
    double sound_due = 0;
    int heard = -2;
    Uint32 repeat_at = 0;
    s_by_pad = (pad & GP_OVERLAY_BACK) != 0;
    int dirty = 1, drag = -1;                   /* row whose bar the mouse holds */
    while (s_open && *m->running) {
        if (dirty) { paint(); dump_page(); dirty = 0; }
        present(m, t);
        if (s_page == P_MUSIC) {                /* the game stands still, its sound chips and the band go on */
            Uint64 c = SDL_GetPerformanceCounter();
            sound_due += (double)(c - sound_at) * 59.922743 / (double)SDL_GetPerformanceFrequency();
            sound_at = c;
            if (sound_due > 6) sound_due = 6;
            for (; sound_due >= 1; sound_due -= 1) ad_music_listen_frame();
            if (heard != ad_music_listening()) { heard = ad_music_listening(); dirty = 1; }
        } else sound_at = SDL_GetPerformanceCounter();
        SDL_Event e;
        if (!SDL_WaitEventTimeout(&e, s_page == P_MUSIC ? 8 : 16)) e.type = SDL_FIRSTEVENT;
        do {
            if (e.type == SDL_FIRSTEVENT) break;
            gamepad_handle_event(&e);
            if (e.type == SDL_QUIT) { *m->running = 0; break; }
            int n = rows_of(s_page);
            if (e.type == SDL_KEYDOWN) {
                int k = e.key.keysym.scancode;
                dirty = 1;
                s_by_pad = 0;
                if (s_wait_key && s_page == P_PAD) { if (k == SDL_SCANCODE_ESCAPE) s_wait_key = 0; continue; }
                if (s_wait_key) { if (!e.key.repeat) new_key(k); continue; }
                if (k == SDL_SCANCODE_UP || k == g_input_map.p[0].key[GB_UP]) { s_row = (s_row + n - 1) % n; s_note = NULL; }
                else if (k == SDL_SCANCODE_DOWN || k == g_input_map.p[0].key[GB_DOWN]) { s_row = (s_row + 1) % n; s_note = NULL; }
                else if (k == SDL_SCANCODE_LEFT || k == g_input_map.p[0].key[GB_LEFT]) step(-1);
                else if (k == SDL_SCANCODE_RIGHT || k == g_input_map.p[0].key[GB_RIGHT]) step(1);
                else if (e.key.repeat) dirty = 0;
                else if (k == SDL_SCANCODE_ESCAPE || k == g_input_map.p[0].key[GB_B]) back();
                else if (k == SDL_SCANCODE_RETURN || k == SDL_SCANCODE_KP_ENTER || k == SDL_SCANCODE_SPACE || k == g_input_map.p[0].key[GB_A]) accept(m);
            } else if (e.type == SDL_MOUSEMOTION && !s_wait_key) {
                int r = row_under(m, e.motion.x, e.motion.y);
                if (drag >= 0 && drag == s_row && (e.motion.state & SDL_BUTTON_LMASK)) dirty = bar_drag(drag, 1);
                else if (r >= 0 && r != s_row) { s_row = r; s_note = NULL; dirty = 1; }
            } else if (e.type == SDL_MOUSEBUTTONDOWN && !s_wait_key) {
                int r = row_under(m, e.button.x, e.button.y);
                drag = -1;
                if (e.button.button == SDL_BUTTON_RIGHT) { back(); dirty = 1; }
                else if (e.button.button == SDL_BUTTON_LEFT && r >= 0) {
                    s_row = r;
                    if (bar_drag(r, 0)) drag = r;
                    else if (!bar_of(r)) accept(m);
                    dirty = 1;
                }
            }
        } while (s_open && *m->running && SDL_PollEvent(&e));
        test_pad();
        uint32_t now = pad_menu(), press = now & ~pad, arrows = GP_OVERLAY_UP | GP_OVERLAY_DOWN | GP_OVERLAY_LEFT | GP_OVERLAY_RIGHT;
        Uint32 t_now = SDL_GetTicks();
        if (press) repeat_at = t_now + 400;
        else if ((now & arrows) && SDL_TICKS_PASSED(t_now, repeat_at)) { press = now & arrows; repeat_at = t_now + 90; }
        pad = now;
        if (!s_open) break;
        if (s_wait_key && s_page == P_PAD) {
            GamepadBind b;
            int held = pad_pressed(&b);
            if (held && s_wait_key == 2) { new_button(b); s_by_pad = 1; dirty = 1; }
            else if (!held) s_wait_key = 2;     /* the button that chose the row has been let go */
        } else if (press) {
            int n = rows_of(s_page);
            dirty = 1;
            s_by_pad = 1;
            if (s_wait_key) { if (press & (GP_OVERLAY_B | GP_OVERLAY_BACK)) s_wait_key = 0; }
            else if (press & GP_OVERLAY_BACK) s_open = 0;
            else if (press & GP_OVERLAY_B) back();
            else if (press & GP_OVERLAY_A) accept(m);
            else if (press & GP_OVERLAY_UP) { s_row = (s_row + n - 1) % n; s_note = NULL; }
            else if (press & GP_OVERLAY_DOWN) { s_row = (s_row + 1) % n; s_note = NULL; }
            else if (press & GP_OVERLAY_LEFT) step(-1);
            else if (press & GP_OVERLAY_RIGHT) step(1);
        }
    }
    if (s_page == P_MUSIC) { ad_music_listen_end(); audio_set_playback_enabled(0); s_page = P_MAIN; }
    s_direct = 0;
    SDL_DestroyTexture(t);
    if (s_changed && !app_config_save(m->settings_path)) fprintf(stderr, "[ADS] cannot write %s\n", m->settings_path);
}

/* Called by the runner between two frames, in its main loop. */
static void host_menu(const RunnerHostMenu *m, int request)
{
    if (!s_dir[0]) {
        const char *a = strrchr(m->settings_path, '/'), *b = strrchr(m->settings_path, '\\');
        if (b > a) a = b;
        snprintf(s_dir, sizeof s_dir, "%.*s", a ? (int)(a - m->settings_path) + 1 : 0, m->settings_path);
    }
    int at = slot_now();
    if (request == HOST_MENU_OPEN) run(m);
    else if (request == HOST_MENU_SAVE) {
        if (!ad_state_possible()) toast(s_no_save);
        else slot_toast(slot_save(at) ? "已存档到位置 %d" : "位置 %d 存档失败", at);
    } else if (request == HOST_MENU_LOAD) {
        slot_read(at);
        slot_toast(!s_slot[at].used ? "位置 %d 没有存档" : slot_load(at) ? "已读取位置 %d" : "位置 %d 读档失败，存档可能来自别的版本", at);
    }
}

/* From the title menu: the music page alone. */
void ad_menu_open_music(void)
{
    if (!g_host_menu) return;
    s_direct = 1;
    g_host_menu_request = HOST_MENU_OPEN;
}

/* Every V-int: the port's keys. */
void ad_menu_vint(void)
{
    static int init, was[AD_KEY_COUNT];
    if (!init) {
        int w, h;
        init = 1;
        if (glyph('A', &w, &h)) g_host_menu = host_menu;
        else fprintf(stderr, "[ADS] No menu: the art file has no letters\n");
    }
    if (s_toast_left > 0) s_toast_left--;
    test_pad();
    for (int i = 0; i < AD_KEY_COUNT; i++) {
        int down = ad_key_down(i) && !input_gameplay_blocked(), press = down && !was[i];
        was[i] = down;
        if (!press || !g_host_menu) continue;
        if (i == AD_KEY_SAVE) g_host_menu_request = HOST_MENU_SAVE;
        else if (i == AD_KEY_LOAD) g_host_menu_request = HOST_MENU_LOAD;
        else if (i == AD_KEY_SLOT) {
            char say[96];
            int n = (slot_now() + 1) % SLOTS;
            slot_choose(n);
            if (s_dir[0]) slot_read(n);
            const Slot *s = &s_slot[n];
            if (!s_dir[0]) snprintf(say, sizeof say, "存档位置 %d", n + 1);
            else if (s->used) snprintf(say, sizeof say, "存档位置 %d  %s  %s", n + 1, s->line[0], s->line[1]);
            else snprintf(say, sizeof say, "存档位置 %d  空", n + 1);
            toast(say);
        }
        else if (i == AD_KEY_AUTO) { if (ad_state_possible()) ad_extra_auto(); else toast("只能在己方回合的地图上、没有选中单位时使用"); }
        else if (i == AD_KEY_ZOOM) d_zoom(1);
        else if (i == AD_KEY_ART) ad_hd_toggle();
        else if (i == AD_KEY_SPEED) {
            static const int stop[] = { 1, 3, 5, SPEEDS - 1 };      /* 2x 4x 8x unlimited, then 1x */
            char say[32];
            int k = 0;
            while (k < 4 && stop[k] <= s_speed) k++;
            s_speed = k < 4 ? stop[k] : 0;
            snprintf(say, sizeof say, "速度 %s", s_speed_name[s_speed]);
            toast(say);
        }
    }
}
