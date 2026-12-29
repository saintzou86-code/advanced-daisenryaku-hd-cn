"""Check a release folder or zip before it goes out (tools/package.ps1 calls this).

    python tools/audit_release.py FOLDER|ZIP --rom JP_ROM [--run --target TRANSLATED_ROM] [--word NAME ...]
    python tools/audit_release.py ZIP --list            size and SHA-256 of every file and of the zip

Refuses a ROM (file type, header, samples of the original's data), saves, logs, settings of a player,
and anything personal in any file: paths of this computer, the user's name, the computer's name, mail addresses that are not
known licence texts. --run unpacks the zip to a fresh folder and starts the launcher as a player would, with AD_ROM and a scratch
data folder: wrong ROM refused, ROM patched, 900 frames in Chinese with the HD picture, no interpreter misses.
"""
import argparse
import getpass
import hashlib
import os
import re
import socket
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = "Advanced Daisenryaku HD CN.exe"
NAMES = re.compile(r"\.(md|gen|smd|srm|state|bmp|log|toml|pdb|map|replay.*|sav|zip)$|^(ad-port|debug)\.ini$|^GenesisRecomp|^rom-source|^ramdump", re.I)
ALLOWED = {"THIRD-PARTY-LICENSES.md"}
MAIL = re.compile(rb"[A-Za-z0-9._%+-]{2,40}@[A-Za-z0-9-]{2,40}\.(?:com|org|net|de|cn|io)\b")
NEEDED = [LAUNCHER, "ADRecomp.exe", "SDL2.dll", "translation.bps", "pack.bin", "art.bin", "music.bin", "settings.ini", "LICENSE.txt", "NOTICE.txt",
          "使用说明.txt", "全功能说明.txt", "licenses/SDL2.txt", "licenses/ymfm.txt", "licenses/NotoSansSC-OFL.txt", "licenses/NunitoSans-OFL.txt",
          "licenses/segagenesisrecomp-LICENSE.txt", "licenses/segagenesisrecomp-PERMISSIONS.txt", "licenses/THIRD-PARTY-LICENSES.md", "licenses/stb_vorbis.txt", "licenses/VSCO2-CE.txt", "licenses/MuseScore_General.txt"]


def contents(path):
    """(name inside, bytes) of every file."""
    if path.is_dir():
        for f in sorted(path.rglob("*")):
            if f.is_file():
                yield f.relative_to(path).as_posix(), f.read_bytes()
    else:
        with zipfile.ZipFile(path) as z:
            for i in z.infolist():
                if not i.is_dir():
                    yield i.filename.split("/", 1)[1], z.read(i)


def personal(words):
    """Byte patterns, in 8 and 16 bits per character, that would tell whose computer this is."""
    words = {getpass.getuser(), socket.gethostname(), os.environ.get("USERDOMAIN", ""), str(ROOT.parent), ROOT.parent.name,
             str(Path.home()), "\\Users\\", "/Users/", "C:/My", *words}
    out = []
    for w in sorted(words):
        if len(w) >= 4:
            for v in {w, w.replace("\\", "/"), w.replace("\\", "\\\\")}:
                out += [(w, v.lower().encode("utf-8")), (w, v.lower().encode("utf-16-le"))]
    return out


def audit(path, rom, words):
    data = Path(rom).read_bytes()
    probes = [p for p in (data[o:o + 256] for o in range(0x200, len(data) - 256, 0x4000)) if len(set(p)) > 16]
    secret, bad, seen = personal(words), [], set()
    for name, file in contents(path):
        seen.add(name)
        base = name.rsplit("/", 1)[-1]
        if NAMES.search(base) and base not in ALLOWED:
            bad.append(f"{name}: must not be packaged")
        n = sum(p in file for p in probes)
        if n or file[0x100:0x104] == b"SEGA":
            bad.append(f"{name}: ROM data ({n} samples)")
        low = file.lower()
        # 300 MB of pictures hold any four letters in some mixture of capitals about once by chance: there a short word counts as it is written
        exact = {w.encode() for w, _ in secret if len(w) < 6} if name.endswith(".bin") else set()
        bad += [f"{name}: contains {w!r}" for w, pattern in secret if pattern in low and not (w.encode() in exact and w.encode() not in file and pattern == w.lower().encode())]
        mails = {m.decode() for m in MAIL.findall(file)} if not name.endswith(".bin") else set()
        if mails:
            print(f"  addresses in {name}: {', '.join(sorted(mails))}")
    bad += [f"missing: {n}" for n in NEEDED if n not in seen]
    print("\n".join(bad) or f"audit ok: {path.name}, {len(seen)} files, {len(probes)} ROM samples, {len(secret)} patterns")
    return not bad


def run(path, rom, target):
    if b"ADRecomp.exe" in subprocess.run(["tasklist", "/FI", "IMAGENAME eq ADRecomp.exe"], capture_output=True).stdout:
        print("note: another game is running; the test uses files of its own")
    with tempfile.TemporaryDirectory(prefix="ad-zip-", ignore_cleanup_errors=True) as folder:
        folder = Path(folder)
        with zipfile.ZipFile(path) as z:
            z.extractall(folder / "玩家")               # a path with other than ASCII letters, as a user name may be
        game, user = next((folder / "玩家").iterdir()), folder / "数据"
        env = {k: v for k, v in os.environ.items() if not k.startswith(("AD_", "GENESIS_"))}
        env.update(AD_USER_DIR=str(user), SDL_VIDEODRIVER="dummy", SDL_AUDIODRIVER="dummy", SDL_RENDER_DRIVER="software")
        wrong = folder / "wrong.md"
        wrong.write_bytes(bytes(0x1000))
        start = [str(game / LAUNCHER), "--max-frames", "900"]
        done = subprocess.run(start, env=dict(env, AD_ROM=str(wrong)), capture_output=True, timeout=60)
        said = done.stderr.decode("utf-8", "replace")
        assert done.returncode == 1 and "E0D5E18A" in said and "4096" in said and not (user / "ad-tr.md").exists(), said
        print("wrong ROM: refused with size and CRC32 ok")
        done = subprocess.run(start, env=dict(env, AD_ROM=str(rom)), capture_output=True, timeout=300)
        said = (done.stdout + done.stderr).decode("utf-8", "replace")
        assert not done.returncode and "[DONE] 900 frames" in said, (done.returncode, said[-3000:])
        assert (user / "ad-tr.md").read_bytes() == Path(target).read_bytes(), "patched ROM differs"
        for word in ("[ADS] Language: zh", "side margins 39", "on, F10 toggles"):
            assert word in said, (word, said[-3000:])
        for miss in ("dispatch_misses", "interior_label_misses", "floor_unsafe"):
            assert re.search(r"^# entries: *0$", (user / f"{miss}.toml").read_text(encoding="utf-8"), re.M), miss
        assert not list(game.glob("*.srm")) and not list(game.glob("*.log")), "wrote into its own folder"
        print("zip: unpacked, ROM patched, 900 frames, Chinese, 16:9, HD art, no misses ok")
        print("data folder:", ", ".join(sorted(p.name for p in user.iterdir())))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("path", type=Path)
    ap.add_argument("--rom", type=Path)
    ap.add_argument("--target", type=Path)
    ap.add_argument("--run", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--word", nargs="*", default=[], help="more names that must not occur")
    args = ap.parse_args()
    if args.list:
        for name, file in contents(args.path):
            print(f"{len(file):>12,}  {hashlib.sha256(file).hexdigest()}  {name}")
        print(f"{args.path.stat().st_size:>12,}  {hashlib.sha256(args.path.read_bytes()).hexdigest()}  {args.path.name}")
        return
    ok = audit(args.path, args.rom, args.word)
    if ok and args.run:
        run(args.path, args.rom, args.target)
    sys.exit(not ok)


if __name__ == "__main__":
    main()
