"""A save game dropped on the launcher: every form emulators write, what must be refused, and the game loads it.

    python tools/test_import.py FOLDER --rom JP_ROM      FOLDER: the unpacked package (tools/package.ps1); needs the build of tools/build.ps1
"""
import argparse
import os
import subprocess
import tempfile
from pathlib import Path

import srm_convert as sc
import test_launcher as tl
from hd_session import ROM, session
from test_hangar import BOTH, fill_store, load, place, save, stored
from test_extras import ARMIES


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("folder", type=Path)
    ap.add_argument("--rom", type=Path, required=True)
    args = ap.parse_args()
    exe = next(args.folder.resolve().glob("Advanced*.exe"))
    tr, jp = ROM.read_bytes(), args.rom.read_bytes()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
        folder = Path(folder)
        with session(start="campaign", env=dict(BOTH, AD_LANG="en")) as g:
            units = fill_store(g, place(g), 30)
            scenario, armies = g.mem(0xFFCC04, 8), g.mem(ARMIES, 0x100)
            save(g)
            g.wait(200)
            own = (g.folder / "ad-tr.srm").read_bytes()
        # as the original writes it: Japanese names, nothing on the even bytes
        back = {b: {new: old for old, new in m.items()} for b, m in sc.name_maps(jp, tr).items()}
        data, _, counts, _ = sc.convert_names(own[1::2], bytes(sc.DATA), back)
        assert counts, "no name became Japanese"
        end = max(sc.slots(data)) + 0x2A80                    # a fresh battery RAM is $FF: emulators cut that off
        data = data[:end] + b"\xff" * (sc.DATA - end)
        full, zero, swapped = bytearray(b"\xff" * sc.SIZE), bytearray(sc.SIZE), bytearray(b"\xff" * sc.SIZE)
        full[1::2] = zero[1::2] = swapped[0::2] = data
        want = bytes(zero)
        good = {"32 KiB": data, "64 KiB, FF": full, "64 KiB, FF cut off": bytes(full).rstrip(b"\xff"), "64 KiB, 00": zero,
                "even bytes": swapped, "32 KiB, FF cut off": data.rstrip(b"\xff"), "own": own}
        assert len(good["64 KiB, FF cut off"]) < sc.SIZE and len(good["32 KiB, FF cut off"]) < sc.DATA
        damaged = bytearray(data)
        for base in sc.slots(data):
            damaged[base + 0x300] ^= 1
        bad = {"empty": b"\xff" * sc.SIZE, "too big": bytes(1 << 20), "damaged": damaged, "nothing": b"", "text": b"hello" * 100}
        env = {k: v for k, v in os.environ.items() if not k.startswith(("AD_", "GENESIS_"))}
        env.update(AD_ROM=str(args.rom.resolve()), SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", SDL_RENDER_DRIVER="software")
        user = folder / "数据"
        user.mkdir()
        env["AD_USER_DIR"] = str(user)
        slot = user / "ad-tr.srm"

        def drop(name, content, frames=30):
            file = folder / f"存档 {name}.srm"
            file.write_bytes(content)
            return tl.run(exe, file, "--max-frames", frames, env=env)
        olds, before = set(), None
        for n, (name, content) in enumerate(good.items()):
            before = slot.read_bytes() if slot.exists() else None
            if n == 1:
                (user / "ad-mapstart.bin").write_bytes(b"start")
            done = drop(name, content)
            assert not done.returncode and b"[DONE]" in done.stdout + done.stderr, (name, done.stderr[-800:])
            assert b"loaded 65536/65536" in done.stdout + done.stderr, name
            assert slot.read_bytes() == (own if name == "own" else want), name
            new = set(user.glob("导入前的存档-*")) - olds
            assert len(new) == (before is not None), (name, new)
            for d in new:
                assert (d / "ad-tr.srm").read_bytes() == before, name
                assert (d / "ad-mapstart.bin").exists() == (user / "ad-mapstart.bin").exists()
            olds |= new
            print(f"import: {name} ({len(content)} bytes) ok")
        for name, content in bad.items():
            done = drop(name, content)
            assert b"[DONE]" not in done.stdout + done.stderr and slot.read_bytes() == own and set(user.glob("导入前的存档-*")) == olds, name
            print(f"import: {name}: refused, nothing changed ok")
        done = tl.run(exe, slot, "--max-frames", 30, env=env)
        assert b"[DONE]" not in done.stdout + done.stderr and slot.read_bytes() == own
        print("import: the save in use: refused ok")
        # the launcher refuses while any game runs (game_runs): its question would never come
        if "ADRecomp.exe" in subprocess.run(["tasklist", "/FI", "IMAGENAME eq ADRecomp.exe"], capture_output=True, text=True).stdout:
            raise SystemExit("import: a game is running, the dialogs cannot be tested; close it and start again")
        # as the player sees it: the question, no, then yes
        desktop = tl.U.CreateDesktopW(tl.NAME, None, None, 0, 0x10000000, None)
        assert desktop and tl.U.SetThreadDesktop(desktop)
        seen, file = {k: v for k, v in env.items() if k != "AD_ROM"}, folder / "原版 存档.srm"
        file.write_bytes(data)
        for answer in (tl.IDCANCEL, tl.IDOK):
            proc = tl.start(exe, f'"{file}" --max-frames 30', seen, folder)
            try:
                box, said = tl.dialog(desktop, "找到 1 个存档，在位置 1")
                tl.U.PostMessageW(box, tl.WM_COMMAND, answer, 0)
                if answer == tl.IDOK:
                    box, done = tl.dialog(desktop, "导入完成")
                    assert "导入前的存档-" in done, done
                    tl.U.PostMessageW(box, tl.WM_COMMAND, tl.IDCANCEL, 0)          # the number of the only button of an OK box
                assert tl.K.WaitForSingleObject(proc.process, 60000) == 0, "did not end"
            finally:
                tl.K.TerminateProcess(proc.process, 1)
            assert slot.read_bytes() == (want if answer == tl.IDOK else own), answer
            print("dialog:", "yes: imported" if answer == tl.IDOK else "no: nothing changed", "ok")
        print(said.replace("\n", " | "), "||", done.replace("\n", " | "))
        for label, content in (("the original's", want), ("own", own)):
            (folder / "ad-tr.srm").write_bytes(content)
            with session(start="0", env=dict(BOTH, AD_LANG="en"), files=[folder / "ad-tr.srm"]) as g:
                load(g)
                g.wait(130)
                assert g.mem(0xFFCC04, 8) == scenario and g.mem(ARMIES, 0x100) == armies, f"{label}: names"
                here = sorted(stored(g))
                assert here == (sorted(units) if label == "own" else here[:24]) and len(here) == (30 if label == "own" else 24), (label, len(here))
            print(f"game: {label} save loads, names in the player's language, {len(here)} hangar units ok")
    print("OK")


if __name__ == "__main__":
    main()
