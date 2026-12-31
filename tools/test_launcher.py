"""The launcher's dialogs, on a desktop of their own that nobody sees: first question, file dialog, wrong ROM, right ROM.

    python tools/test_launcher.py FOLDER --rom JP_ROM      FOLDER: the unpacked package (tools/package.ps1)
"""
import argparse
import ctypes
import os
import subprocess
import tempfile
import time
from ctypes import wintypes
from pathlib import Path

U, K = ctypes.WinDLL("user32", use_last_error=True), ctypes.WinDLL("kernel32", use_last_error=True)
U.CreateDesktopW.restype = wintypes.HANDLE
U.CreateDesktopW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR, ctypes.c_void_p, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p]
U.EnumDesktopWindows.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.LPARAM]
U.SetThreadDesktop.argtypes = [wintypes.HANDLE]
U.SendMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, ctypes.c_void_p]
U.PostMessageW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]
EACH = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)
WM_SETTEXT, WM_COMMAND, IDOK, IDCANCEL, FILE_NAME = 0x0C, 0x111, 1, 2, 1148
NAME = "ad-launcher-test"


def text(hwnd):
    b = ctypes.create_unicode_buffer(4096)
    U.SendMessageW(hwnd, 0x0D, 4096, b)
    return b.value


def children(hwnd):
    found = []
    U.EnumChildWindows(hwnd, EACH(lambda h, _: found.append(h) or True), 0)
    return found


def dialog(desktop, want, limit=20):
    """(window, all its text) of the dialog that contains `want`."""
    end = time.time() + limit
    while time.time() < end:
        found = []
        U.EnumDesktopWindows(desktop, EACH(lambda h, _: found.append(h) or True), 0)
        for h in found:
            kind = ctypes.create_unicode_buffer(64)
            U.GetClassNameW(h, kind, 64)
            if kind.value == "#32770" and U.IsWindowVisible(h):
                said = "\n".join([text(h)] + [text(c) for c in children(h)])
                if want in said:
                    return h, said
        time.sleep(.1)
    raise AssertionError(f"no dialog with {want!r}")


class Info(ctypes.Structure):
    _fields_ = [("cb", wintypes.DWORD), ("r", wintypes.LPWSTR), ("desktop", wintypes.LPWSTR), ("title", wintypes.LPWSTR)] + \
        [(n, wintypes.DWORD) for n in ("x", "y", "w", "h", "cw", "ch", "fill", "flags")] + \
        [("show", wintypes.WORD), ("c2", wintypes.WORD), ("r2", ctypes.c_void_p)] + [(n, wintypes.HANDLE) for n in ("i", "o", "e")]


class Process(ctypes.Structure):
    _fields_ = [("process", wintypes.HANDLE), ("thread", wintypes.HANDLE), ("pid", wintypes.DWORD), ("tid", wintypes.DWORD)]


def start(exe, arguments, env, folder):
    """The launcher on the desktop that nobody sees."""
    info, proc = Info(cb=ctypes.sizeof(Info), desktop=NAME), Process()
    block = ctypes.create_unicode_buffer("\0".join(f"{k}={v}" for k, v in env.items()) + "\0\0")
    ok = K.CreateProcessW(str(exe), ctypes.create_unicode_buffer(f'"{exe}" {arguments}'), None, None, False, 0x400, block,
                          str(folder), ctypes.byref(info), ctypes.byref(proc))
    assert ok, ctypes.get_last_error()
    return proc


def run(exe, *arguments, env, timeout=120):
    """As a double click does it: no output handles, so the launcher writes run.log and gives the game no console. With its output caught
    a terminal window would open, on the user's desktop whatever desktop is asked for, and take the focus. Needs AD_USER_DIR."""
    log = Path(env["AD_USER_DIR"]) / "run.log"
    log.unlink(missing_ok=True)
    desktop = U.CreateDesktopW(NAME, None, None, 0, 0x10000000, None)
    assert desktop, ctypes.get_last_error()
    info, proc = Info(cb=ctypes.sizeof(Info), desktop=NAME, flags=0x100), Process()            # STARTF_USESTDHANDLES, and none given
    block = ctypes.create_unicode_buffer("\0".join(f"{k}={v}" for k, v in env.items()) + "\0\0")
    ok = K.CreateProcessW(str(exe), ctypes.create_unicode_buffer(subprocess.list2cmdline([str(a) for a in (exe, *arguments)])), None, None, False,
                          0x400, block, None, ctypes.byref(info), ctypes.byref(proc))
    assert ok, ctypes.get_last_error()
    try:
        assert K.WaitForSingleObject(proc.process, timeout * 1000) == 0, "did not end"
        code = wintypes.DWORD()
        K.GetExitCodeProcess(proc.process, ctypes.byref(code))
    finally:
        K.TerminateProcess(proc.process, 1)
        U.CloseDesktop(desktop)
    return subprocess.CompletedProcess([exe, *arguments], code.value, log.read_bytes() if log.exists() else b"", b"")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path)
    ap.add_argument("--rom", type=Path, required=True)
    args = ap.parse_args()
    desktop = U.CreateDesktopW(NAME, None, None, 0, 0x10000000, None)
    assert desktop and U.SetThreadDesktop(desktop), ctypes.get_last_error()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        folder = Path(folder)
        wrong, user = folder / "错误.md", folder / "数据"
        wrong.write_bytes(bytes(1234))
        env = {k: v for k, v in os.environ.items() if not k.startswith(("AD_", "GENESIS_"))}
        env.update(AD_USER_DIR=str(user), SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", SDL_RENDER_DRIVER="software")
        exe = next(args.folder.resolve().glob("Advanced*.exe"))
        proc = start(exe, "--max-frames 120", env, folder)
        try:
            box, said = dialog(desktop, "E0D5E18A")
            assert "大战略 非官方高清重制版" in said and "自备日版卡带的 ROM" in said, said
            print("first question ok:", said.replace("\n", " | "))
            U.PostMessageW(box, WM_COMMAND, IDOK, 0)
            for file, again in ((wrong, True), (args.rom.resolve(), False)):
                box, _ = dialog(desktop, "选择日版 Rev A 的 ROM 文件")
                time.sleep(1)
                field = [c for c in children(box) if U.GetDlgCtrlID(c) == FILE_NAME]
                edit = [c for c in field for c in [c, *children(c)]][-1]
                U.SendMessageW(edit, WM_SETTEXT, 0, ctypes.c_wchar_p(str(file)))
                U.PostMessageW(box, WM_COMMAND, IDOK, 0)
                if again:
                    box, said = dialog(desktop, "这不是所需的 ROM")
                    assert "1234 字节" in said and "1048576 字节，CRC32 E0D5E18A" in said, said
                    print("wrong ROM ok:", said.replace("\n", " | "))
                    U.PostMessageW(box, WM_COMMAND, IDOK, 0)
            assert K.WaitForSingleObject(proc.process, 60000) == 0, "the game did not end"
        finally:
            K.TerminateProcess(proc.process, 1)
        log = (user / "run.log").read_text(encoding="utf-8", errors="replace")
        assert (user / "ad-tr.md").stat().st_size == 0x300000 and "[DONE] 120 frames" in log and "Language: zh" in log, log[-2000:]
        print("right ROM: patched, the game ran, run.log written ok")
        # an update: the data folder holds an older version's ROM and a save; no question, the ROM is made anew
        rom, slot = user / "ad-tr.md", user / "ad-tr.srm"
        new, save = rom.read_bytes(), slot.read_bytes() if slot.exists() else None
        rom.write_bytes(new[:0x15AD8A] + bytes(256) + new[0x15AD8A + 256:])
        done = run(exe, "--max-frames", 60, env=env)
        assert not done.returncode and b"ROM prepared" in done.stdout and rom.read_bytes() == new, done.stdout[-1500:]
        assert save is None or slot.read_bytes() == save, "the save changed"
        print("update: the ROM of an older version is made anew without a question ok")
    print("OK")


if __name__ == "__main__":
    main()
