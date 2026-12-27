"""build/hd/music.bin: the band's recordings for the program (recomp/game/ad_music.c, docs/notes/music.md).

    python tools/music/build_music.py WORK [--out FILE] [--quality 6] [--without NAME ...]

WORK is the folder in which loop.py has rendered the pieces (<piece>/out/intro.wav + loop.wav, or once.wav; <piece>/form.json).
A piece that is left out sounds as in the original (ad_music.c). A piece that repeats becomes: opening, one round, and the first seconds of the next round, in which the last one still rings; from
its end the program goes back to the same place one round earlier, where nothing rings any more. Needs ffmpeg with libvorbis.
"""
import argparse, json, struct, subprocess, tempfile
from pathlib import Path

import numpy as np
import soundfile as sf

ROOT = Path(__file__).resolve().parents[2]
SR, RING, LEAD = 48000, 6.0, .23                # LEAD: silence before the first note that is cut off
PIECES = {"title": "hidden1", "germana": "germana", "erika": "erika", "panzerlied": "panzerlied", "glorious": "glorious", "marseillaise": "marseillaise",
          "highland": "highland", "italiana": "italiana", "russiana": "russiana", "artillery": "artillery", "ending": "ending"}


def ffmpeg():
    import shutil
    found = shutil.which("ffmpeg")
    if found: return found
    return str(next(Path.home().glob("AppData/Local/ad-hd-venv/Lib/site-packages/imageio_ffmpeg/binaries/ffmpeg*.exe")))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("work", type=Path); ap.add_argument("--out", type=Path, default=ROOT / "build/hd/music.bin"); ap.add_argument("--quality", default="6")
    ap.add_argument("--without", nargs="*", default=[], choices=list(PIECES)); args = ap.parse_args(); pieces = {k: v for k, v in PIECES.items() if k not in args.without}
    head, blobs, at = b"", [], 8 + 32 * len(pieces)
    with tempfile.TemporaryDirectory(dir=args.out.parent) as tmp:
        for name, folder in pieces.items():
            d = args.work / folder; form = json.loads((d / "form.json").read_text(encoding="utf-8")); cut = int((form.get("begin", form["start"] + .2) - form["start"] - .02) * SR); cut = max(0, min(cut, int(LEAD * SR)))
            if form.get("once"): y, start, end = sf.read(d / "out/once.wav")[0][cut:], 0, 0
            else:
                first, loop = sf.read(d / "out/intro.wav")[0], sf.read(d / "out/loop.wav")[0]; ring = int(RING * SR); y = np.vstack([first, loop[:ring]])[cut:]; end = len(y); start = end - len(loop)
                a, b = y[start - 2400:start], loop[ring - 2400:ring]; apart = 20 * np.log10(np.sqrt(((a - b) ** 2).mean()) / np.sqrt((b ** 2).mean()) + 1e-9)
                assert apart < -30, (name, "the two rounds differ where they are joined", apart)
            w, o = Path(tmp) / "a.wav", Path(tmp) / "a.ogg"; sf.write(w, y, SR, subtype="PCM_16"); subprocess.run([ffmpeg(), "-v", "error", "-y", "-i", str(w), "-map_metadata", "-1", "-fflags", "+bitexact", "-c:a", "libvorbis", "-q:a", args.quality, str(o)], check=True)
            data = o.read_bytes(); head += struct.pack("<12sIIIII", name.encode(), at, len(data), start, end, 0); at += len(data); blobs.append(data)
            print(f"{name:13} {len(y) / SR:6.1f} s {len(data) / 1e6:5.2f} MB" + (f", repeats from {start / SR:.2f}, rounds alike to {apart:.0f} dB" if end else ", once"), flush=True)
    args.out.write_bytes(b"ADMU" + struct.pack("<I", len(pieces)) + head + b"".join(blobs)); print(args.out, f"{at / 1e6:.1f} MB")


if __name__ == "__main__": main()
