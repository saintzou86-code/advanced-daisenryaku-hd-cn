"""The writes to the sound chips of one of the game's pieces, from its first note, and its sound (docs/notes/music.md).

    python tools/music/record.py COMMAND FOLDER [SECONDS]      COMMAND: 81 title, 82 ending, 83-89 the armies' tunes

-> FOLDER/writes.txt, orig.wav, start.txt. The piece begins about 7 s earlier in writes.txt than the frame in start.txt says (begin.py).
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import test_extras as x                                      # noqa: E402
from hd_battle import write                                  # noqa: E402
from hd_session import session                               # noqa: E402

out = Path(sys.argv[2]).resolve(); out.mkdir(parents=True, exist_ok=True)
with session(start="13", turbo=False, env={"GENESIS_AUDIO_WRITEDUMP": str(out / "writes.txt"), "AD_MUSIC": "none"}) as g:
    g.sock.settimeout(120); g.wait(60)
    for wait in (60, 60, 90): g.press("C", after=wait)
    x.pick(g, 0x011E2C, 120); x.pick(g, 0x011FD8, 90)         # the game's sound menu: music off
    g.call("audio_wav", action="start", path=str(out / "orig.wav").replace("\\", "/")); f = g.frame()
    write(g, 0xA01C0A, bytes([int(sys.argv[1], 16)])); (out / "start.txt").write_text(f"{f} {g.frame()}")
    g.wait(int(float(sys.argv[3] if len(sys.argv) > 3 else 200) * 60)); g.call("audio_wav", action="stop"); print("frames", f, g.frame())
