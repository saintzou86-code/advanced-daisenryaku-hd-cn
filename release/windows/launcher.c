/* Launcher of the Windows build ("Advanced Daisenryaku HD CN.exe" next to ADRecomp.exe); built by
 * recomp/CMakeLists.txt (target ADLauncher, Windows only) and packaged by tools/package.ps1.
 *
 * Same job as the Mac launcher (release/macos/launcher.c): the folder ships without a ROM. On the
 * first start the player picks their own dump of the Japanese cartridge; the launcher applies
 * translation.bps (next to the exe) and keeps the result in the data folder. Then it starts
 * ADRecomp.exe with that folder as the place for save games and settings, waits for it and
 * returns its exit code.
 *
 *   data folder  %APPDATA%\Advanced Daisenryaku HD CN   (AD_USER_DIR overrides); upstream's version has a
 *                folder of its own name, so both can be installed side by side
 *   language     Chinese until the player chooses another one in the game (AD_LANG_DEFAULT)
 *   AD_ROM       path of the JP ROM, instead of the file dialog (tests)
 *   arguments    are passed on to the game (e.g. --max-frames 600); but a file first, as Windows gives it when the
 *                player drops one on the program, is a save game to be imported (import_save)
 *
 * Paths are UTF-8 throughout: the executables carry a manifest with the UTF-8 code page
 * (release/windows/utf8.manifest), so the A functions and fopen take UTF-8. What the player reads goes
 * through the UTF-16 functions, so it is right without the manifest too.
 * A GUI program (no console window). Without a console the output of launcher and game goes to
 * run.log in the data folder.
 *
 * Docs: docs/notes/windows.md
 */
#include "../common/rompatch.h"
#include "../common/savefile.h"

#include <commdlg.h>
#include <direct.h>
#include <errno.h>
#include <io.h>
#include <sys/stat.h>
#include <time.h>
#include <tlhelp32.h>

#define APP_NAME   "Advanced Daisenryaku HD CN"
#define APP_TITLE  L"大战略 非官方高清重制版"
#define ROM_NAME   "ad-tr.md"          /* the save game is named after it: ad-tr.srm */
#define ROM_WANTED "Advanced Daisenryaku - Deutsch Dengeki Sakusen (Japan) (Rev A)"

/* ---- Dialogs -------------------------------------------------------------------------------- */

/* OK/Cancel box; returns 1 for OK. Button labels are Windows' own (确定, 取消). */
static int alert(const char *message, int with_cancel)
{
    static WCHAR text[2048];
    fprintf(stderr, "[launcher] %s\n", message);
    fflush(stderr);
    if (getenv("AD_ROM")) return 0;                     /* tests: never wait for a click */
    if (!MultiByteToWideChar(CP_UTF8, 0, message, -1, text, sizeof text / sizeof *text)) return 0;
    UINT type = (with_cancel ? MB_OKCANCEL : MB_OK) | MB_ICONINFORMATION | MB_SETFOREGROUND;
    return MessageBoxW(NULL, text, APP_TITLE, type) == IDOK;
}

static int pick_rom(char *out, size_t max)
{
    static WCHAR path[RP_PATH_MAX];
    OPENFILENAMEW ofn;
    memset(&ofn, 0, sizeof ofn);
    out[0] = 0;
    path[0] = 0;
    ofn.lStructSize = sizeof ofn;
    ofn.lpstrFilter = L"Mega Drive ROM (*.md;*.bin;*.gen)\0*.md;*.bin;*.gen\0所有文件\0*.*\0";
    ofn.lpstrFile = path;
    ofn.nMaxFile = RP_PATH_MAX;
    ofn.lpstrTitle = L"选择日版 Rev A 的 ROM 文件";
    ofn.Flags = OFN_FILEMUSTEXIST | OFN_PATHMUSTEXIST | OFN_NOCHANGEDIR;
    return GetOpenFileNameW(&ofn) && WideCharToMultiByte(CP_UTF8, 0, path, -1, out, (int)max, NULL, NULL) > 1;
}

/* A path of this process's code page in the encoding of the texts here. */
static const char *shown(const char *path)
{
    static char out[RP_PATH_MAX * 3];
    WCHAR w[RP_PATH_MAX];
    if (!MultiByteToWideChar(CP_UTF8, MB_ERR_INVALID_CHARS, path, -1, w, RP_PATH_MAX) && !MultiByteToWideChar(CP_ACP, 0, path, -1, w, RP_PATH_MAX)) return "?";
    return WideCharToMultiByte(CP_UTF8, 0, w, -1, out, (int)sizeof out, NULL, NULL) ? out : "?";
}

/* What was picked and what is needed: size and CRC32 of both. A file that cannot be opened may well be the right one. */
static void wrong_rom(char *msg, size_t max, const char *path, const Bps *b)
{
    size_t len = 0;
    uint8_t *rom = read_file(path, &len, 64u << 20);
    char is[160] = "选择的文件是空的，或者太大，不是这个游戏的 ROM。";
    if (rom) snprintf(is, sizeof is, "选择的文件：%u 字节，CRC32 %08X", (unsigned)len, (unsigned)crc32_of(rom, len));
    else {
        SetLastError(0);
        FILE *f = open_file(path, "rb");
        DWORD why = GetLastError();
        if (f) fclose(f);
        else {
            snprintf(msg, max, "打不开这个文件（错误 %lu）：\n%.600s\n\n文件本身可能没有问题。请把它复制到路径简单的文件夹，例如 C:\\ROM，文件名改成 rom.md，再选一次。",
                     (unsigned long)why, shown(path));
            return;
        }
    }
    free(rom);
    snprintf(msg, max,
        "这不是所需的 ROM。\n\n"
        "需要：" ROM_WANTED "\n%u 字节，CRC32 %08X\n\n%s\n\n"
        "请使用未压缩的 .md 或 .bin 文件。压缩包要先解压；其他版本或已经打过补丁的 ROM 不能使用。",
        (unsigned)b->source_size, (unsigned)b->source_crc, is);
}

/* ---- Files ---------------------------------------------------------------------------------- */

static int exists(const char *path) { struct _stat st; return _stat(path, &st) == 0; }

static int mkdirs(const char *path)
{
    char tmp[RP_PATH_MAX];
    snprintf(tmp, sizeof tmp, "%s", path);
    for (char *p = tmp + 3; *p; p++)                    /* after "C:\" */
        if (*p == '\\' || *p == '/') { char c = *p; *p = 0; _mkdir(tmp); *p = c; }
    return _mkdir(tmp) == 0 || errno == EEXIST;
}

static int is_absolute(const char *p)
{
    return p && ((((p[0] | 0x20) >= 'a' && (p[0] | 0x20) <= 'z') && p[1] == ':' &&
                  (p[2] == '\\' || p[2] == '/')) || (p[0] == '\\' && p[1] == '\\'));
}

/* ---- Import of a save game ------------------------------------------------------------------ */

static int game_runs(void)
{
    PROCESSENTRY32W e;
    HANDLE all = CreateToolhelp32Snapshot(TH32CS_SNAPPROCESS, 0);
    int found = 0;
    e.dwSize = sizeof e;
    if (all == INVALID_HANDLE_VALUE) return 0;
    for (BOOL more = Process32FirstW(all, &e); more && !found; more = Process32NextW(all, &e)) found = !_wcsicmp(e.szExeFile, L"ADRecomp.exe");
    CloseHandle(all);
    return found;
}

/* 1: goes on to the game. The three places are replaced as a whole; what was there is copied first, and without that copy nothing
 * is touched. ad-mapstart.bin may stay: its records belong to the old saves' checksums and fit no other save. */
static int import_save(const char *file, const char *data)
{
    char msg[1600], dir[RP_PATH_MAX + 64], from[RP_PATH_MAX + 64], to[RP_PATH_MAX + 128], stamp[32];
    size_t len = 0;
    int slots = 0, n = 0, tests = getenv("AD_ROM") != NULL;
    uint8_t *raw = read_file(file, &len, SAVE_SIZE), *save = save_import(raw, len, &slots);
    free(raw);
    if (!save) {
        alert("这个文件里没有本游戏的存档，什么都没有改动。\n\n"
              "可以导入：日版原版在模拟器里的电池存档（一般是 .srm 或 .sav），或本程序的 ad-tr.srm。\n"
              "不能导入：模拟器的即时存档（save state）、压缩包和 ROM。请先在模拟器里读出即时存档，"
              "用游戏自己的菜单保存，再导入 .srm 文件。", 0);
        return 0;
    }
    if (!tests && game_runs()) {
        free(save);
        alert("游戏正在运行。请先退出游戏，再导入存档。", 0);
        return 0;
    }
    snprintf(from, sizeof from, "%s\\ad-tr.srm", data);
    if (GetFullPathNameA(file, sizeof to, to, NULL) && !_stricmp(to, from)) {
        free(save);
        alert("这就是正在使用的存档，不需要导入。", 0);
        return 0;
    }
    char which[64] = "";
    for (int k = 0; k < 3; k++) if (slots >> k & 1) { snprintf(which + strlen(which), sizeof which - strlen(which), "%s%d", n ? "、" : "", k + 1); n++; }
    snprintf(msg, sizeof msg, "找到 %d 个存档，在位置 %s。\n\n"
        "导入后，游戏内的 3 个存档位置会全部换成这个文件的内容。现在的存档会先备份。快速存档不受影响。\n\n导入吗？", n, which);
    if (!alert(msg, 1) && !tests) { free(save); return 0; }

    time_t now = time(NULL);
    strftime(stamp, sizeof stamp, "%Y%m%d-%H%M%S", localtime(&now));
    char kept[96] = "";                                 /* the folder's name in the process's code page, as `data` is */
    if (!WideCharToMultiByte(CP_ACP, 0, L"导入前的存档", -1, kept, sizeof kept, NULL, NULL) || strchr(kept, '?')) snprintf(kept, sizeof kept, "saves-before-import");
    snprintf(dir, sizeof dir, "%s\\%s-%s", data, kept, stamp);
    int ok = 1;
    if (exists(from)) {
        ok = mkdirs(dir);
        snprintf(to, sizeof to, "%s\\ad-tr.srm", dir);
        ok = ok && copy_file(from, to);
        snprintf(from, sizeof from, "%s\\ad-mapstart.bin", data);
        snprintf(to, sizeof to, "%s\\ad-mapstart.bin", dir);
        if (exists(from)) ok = ok && copy_file(from, to);
        snprintf(from, sizeof from, "%s\\ad-tr.srm", data);
    } else dir[0] = 0;
    ok = ok && write_file(from, save, SAVE_SIZE);
    free(save);
    if (!ok) {
        alert("导入失败，原来的存档没有改动。请检查磁盘空间，以及数据文件夹能否写入。", 0);
        return 0;
    }
    snprintf(msg, sizeof msg, "导入完成。游戏启动后，在标题菜单选“继续游戏”，或在地图里打开存档菜单读取。%s%s",
        dir[0] ? "\n\n原来的存档备份在：\n" : "", dir[0] ? shown(dir) : "");
    alert(msg, 0);
    return 1;
}

/* ---- Process -------------------------------------------------------------------------------- */

/* Append one argument to a command line, quoted the way the MSVC runtime splits it again. */
static void append_arg(char *cmd, size_t max, const char *arg)
{
    size_t n = strlen(cmd);
#define PUT(c) do { if (n + 2 < max) cmd[n++] = (c); } while (0)
    if (n) PUT(' ');
    PUT('"');
    for (const char *p = arg;; p++) {
        size_t slashes = 0;
        while (*p == '\\') { slashes++; p++; }
        if (!*p) {                                      /* double them before the closing quote */
            for (size_t i = 0; i < 2 * slashes; i++) PUT('\\');
            break;
        }
        if (*p == '"') {                                /* double them, then an escaped quote */
            for (size_t i = 0; i < 2 * slashes + 1; i++) PUT('\\');
        } else {
            for (size_t i = 0; i < slashes; i++) PUT('\\');
        }
        PUT(*p);
    }
    PUT('"');
#undef PUT
    cmd[n] = 0;
}

static int has_console_output(void)
{
    HANDLE h = GetStdHandle(STD_ERROR_HANDLE);
    return h != NULL && h != INVALID_HANDLE_VALUE;
}

int main(int argc, char **argv)
{
    char exe[RP_PATH_MAX], dir[RP_PATH_MAX], data[RP_PATH_MAX];
    char path[RP_PATH_MAX + 64], rom[RP_PATH_MAX + 64], source_note[RP_PATH_MAX + 64];
    DWORD got = GetModuleFileNameA(NULL, exe, sizeof exe);
    if (got == 0 || got >= sizeof exe) return 1;
    snprintf(dir, sizeof dir, "%s", exe);
    char *slash = strrchr(dir, '\\');
    if (!slash) return 1;
    *slash = 0;

    const char *override = getenv("AD_USER_DIR"), *appdata = getenv("APPDATA");
    if (is_absolute(override)) snprintf(data, sizeof data, "%s", override);
    else if (is_absolute(appdata)) snprintf(data, sizeof data, "%s\\" APP_NAME, appdata);
    else return 1;
    if (!mkdirs(data)) {
        alert("无法创建数据文件夹：%APPDATA%\\" APP_NAME, 0);
        return 1;
    }

    /* Console output of launcher and game goes to run.log when there is no console (Explorer). */
    int to_log = !has_console_output();
    if (to_log) {
        char prev[RP_PATH_MAX + 64];
        snprintf(path, sizeof path, "%s\\run.log", data);
        snprintf(prev, sizeof prev, "%s\\run.prev.log", data);
        replace_file(path, prev);
        if (!freopen(path, "w", stderr)) to_log = 0;
        else setvbuf(stderr, NULL, _IONBF, 0);
    }

    snprintf(path, sizeof path, "%s\\translation.bps", dir);
    size_t patch_len = 0;
    uint8_t *patch = read_file(path, &patch_len, 16u << 20);
    Bps b;
    if (!patch || !bps_open(&b, patch, patch_len)) {
        alert("游戏文件夹不完整：缺少 translation.bps，或文件已损坏。请重新解压整个压缩包。", 0);
        return 1;
    }

    snprintf(rom, sizeof rom, "%s\\" ROM_NAME, data);
    snprintf(source_note, sizeof source_note, "%s\\rom-source.txt", data);
    if (!rom_is_current(rom, &b)) {
        /* After an update the patch is a new one: try the ROM picked last time first. */
        char source[RP_PATH_MAX] = "";
        int done = 0;
        const char *env_rom = getenv("AD_ROM");
        if (env_rom && *env_rom) {
            done = patch_from(env_rom, patch, patch_len, rom);
            if (done != 1) {
                char msg[2400];
                wrong_rom(msg, sizeof msg, env_rom, &b);
                alert(done < 0 ? "AD_ROM: the ROM could not be prepared" : msg, 0);
                return 1;
            }
            snprintf(source, sizeof source, "%s", env_rom);
        } else {
            FILE *f = open_file(source_note, "r");
            if (f) {
                if (fgets(source, sizeof source, f)) source[strcspn(source, "\r\n")] = 0;
                else source[0] = 0;
                fclose(f);
                if (source[0]) done = patch_from(source, patch, patch_len, rom) == 1;
            }
            if (!done && !alert(
                    "本程序不含游戏 ROM，需要你自备日版卡带的 ROM 文件：\n"
                    ROM_WANTED "\n1,048,576 字节，CRC32 E0D5E18A，未压缩的 .md 或 .bin\n\n"
                    "只需选择一次。程序会在数据文件夹里生成一份打好补丁的副本，不会修改你的文件。\n\n"
                    "点击“确定”（OK）选择 ROM 文件。", 1))
                return 0;
            while (!done) {
                if (!pick_rom(source, sizeof source)) return 0;      /* cancelled */
                int rc = patch_from(source, patch, patch_len, rom);
                if (rc == 1) { done = 1; break; }
                if (rc < 0) {
                    alert("无法生成打好补丁的 ROM。请检查磁盘空间，以及数据文件夹能否写入。", 0);
                    return 1;
                }
                char msg[2400];
                wrong_rom(msg, sizeof msg, source, &b);
                strncat(msg, "\n\n点击“确定”（OK）重新选择。", sizeof msg - strlen(msg) - 1);
                if (!alert(msg, 1)) return 0;
            }
        }
        FILE *f = open_file(source_note, "w");
        if (f) { fprintf(f, "%s\n", source); fclose(f); }
        fprintf(stderr, "[launcher] ROM prepared: %s (CRC32 %08X)\n", rom, (unsigned)b.target_crc);
    }
    free(patch);

    /* Controller layout etc.: seeded once, afterwards the player's file. */
    snprintf(path, sizeof path, "%s\\settings.ini", data);
    if (!exists(path)) {
        char from[RP_PATH_MAX + 64];
        snprintf(from, sizeof from, "%s\\settings.ini", dir);
        if (exists(from)) copy_file(from, path);
    }

    int first = 1;
    if (argc > 1 && argv[1][0] != '-') {
        if (argc > 2 && argv[2][0] != '-') { alert("一次只能导入一个存档文件。", 0); return 0; }
        if (!import_save(argv[1], data)) return 0;
        first = 2;
    }

    SetEnvironmentVariableA("GENESIS_USER_DIR", data);
    SetEnvironmentVariableA("GENESIS_NO_LAUNCHER", "1");
    snprintf(path, sizeof path, "%s\\pack.bin", dir);
    int hd = getenv("GENESIS_HD_PACK") != NULL;
    if (!hd && exists(path)) { SetEnvironmentVariableA("GENESIS_HD_PACK", path); hd = 1; }
    /* 16:9 as tools/run.sh: side margins of 39 screen px with the HD frame (docs/notes/map.md).
     * Without the HD pack the picture stays 4:3. GENESIS_HD_MARGIN set by the user wins. */
    if (hd && !getenv("GENESIS_HD_MARGIN")) SetEnvironmentVariableA("GENESIS_HD_MARGIN", "39");
    if (!getenv("AD_LANG_DEFAULT")) SetEnvironmentVariableA("AD_LANG_DEFAULT", "zh");
    if (!SetCurrentDirectoryA(data)) return 1;

    char game[RP_PATH_MAX + 64];
    snprintf(game, sizeof game, "%s\\ADRecomp.exe", dir);
    static char cmd[32768];
    cmd[0] = 0;
    append_arg(cmd, sizeof cmd, game);
    for (int i = first; i < argc; i++) append_arg(cmd, sizeof cmd, argv[i]);
    append_arg(cmd, sizeof cmd, rom);

    STARTUPINFOA si;
    PROCESS_INFORMATION pi;
    memset(&si, 0, sizeof si);
    memset(&pi, 0, sizeof pi);
    si.cb = sizeof si;
    /* The game gets the launcher's output: run.log without a console, else the console or
     * whatever the caller redirected to (tools/package.ps1's smoke test). */
    HANDLE log = to_log ? (HANDLE)_get_osfhandle(_fileno(stderr)) : INVALID_HANDLE_VALUE;
    HANDLE std[3] = { GetStdHandle(STD_INPUT_HANDLE),
                      to_log ? log : GetStdHandle(STD_OUTPUT_HANDLE),
                      to_log ? log : GetStdHandle(STD_ERROR_HANDLE) };
    for (int i = 0; i < 3; i++) {
        if (std[i] == INVALID_HANDLE_VALUE) std[i] = NULL;
        if (std[i]) SetHandleInformation(std[i], HANDLE_FLAG_INHERIT, HANDLE_FLAG_INHERIT);
    }
    si.dwFlags = STARTF_USESTDHANDLES;
    si.hStdInput = std[0];
    si.hStdOutput = std[1];
    si.hStdError = std[2];
    DWORD flags = to_log ? CREATE_NO_WINDOW : 0;        /* the game is a console program */
    fflush(NULL);
    if (!CreateProcessA(game, cmd, NULL, NULL, TRUE, flags, NULL, data, &si, &pi)) {
        fprintf(stderr, "[launcher] CreateProcess failed (%lu): %s\n", (unsigned long)GetLastError(), game);
        alert("无法启动游戏：缺少 ADRecomp.exe，或者它被安全软件拦截。请重新解压整个压缩包。", 0);
        return 1;
    }
    WaitForSingleObject(pi.hProcess, INFINITE);
    DWORD rc = 1;
    GetExitCodeProcess(pi.hProcess, &rc);
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    return (int)rc;
}
