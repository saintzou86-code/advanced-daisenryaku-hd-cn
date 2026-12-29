"""A ROM in a folder with Chinese letters on a Windows from before 1903: there the manifest's UTF-8 code page counts for nothing. The launcher of
the package gets that line of its manifest blanked, the file is picked in the real dialog, on a desktop that nobody sees.

    python tools/test_old_windows.py FOLDER --rom JP_ROM      FOLDER: the unpacked package (tools/package.ps1)
"""
import argparse
import ctypes
import os
import re
import shutil
import tempfile
import time
from pathlib import Path

import test_launcher as t


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path)
    ap.add_argument("--rom", type=Path, required=True)
    args = ap.parse_args()
    desktop = t.U.CreateDesktopW(t.NAME, None, None, 0, 0x10000000, None)
    assert desktop and t.U.SetThreadDesktop(desktop)
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        folder = Path(folder)
        (folder / "下载").mkdir()
        rom, game, user = folder / "下载" / "日版大战略.md", folder / "game", folder / "user"
        shutil.copy(args.rom, rom)
        shutil.copytree(args.folder, game)
        for exe in game.glob("*.exe"):
            data = exe.read_bytes()
            line = re.search(rb"<activeCodePage.*?</activeCodePage>", data, re.S)[0]
            exe.write_bytes(data.replace(line, b" " * len(line)))
        env = {k: v for k, v in os.environ.items() if not k.startswith(("AD_", "GENESIS_"))}
        env.update(AD_USER_DIR=str(user), SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", SDL_RENDER_DRIVER="software")
        proc = t.start(next(game.glob("Advanced*.exe")), "--max-frames 60", env, folder)
        try:
            box, _ = t.dialog(desktop, "E0D5E18A")
            t.U.PostMessageW(box, t.WM_COMMAND, t.IDOK, 0)
            box, _ = t.dialog(desktop, "选择日版 Rev A 的 ROM 文件")
            time.sleep(1)
            field = [c for c in t.children(box) if t.U.GetDlgCtrlID(c) == t.FILE_NAME]
            edit = [c for c in field for c in [c, *t.children(c)]][-1]
            t.U.SendMessageW(edit, t.WM_SETTEXT, 0, ctypes.c_wchar_p(str(rom)))
            t.U.PostMessageW(box, t.WM_COMMAND, t.IDOK, 0)
            assert t.K.WaitForSingleObject(proc.process, 60000) == 0, "the ROM was not taken"
        finally:
            t.K.TerminateProcess(proc.process, 1)
        log = (user / "run.log").read_text(encoding="utf-8", errors="replace")
        assert "ROM prepared" in log and "[DONE]" in log, log[-1500:]
    print("OK: a ROM with Chinese letters in its path, without the UTF-8 code page")


if __name__ == "__main__":
    main()
