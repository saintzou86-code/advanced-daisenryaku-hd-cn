"""The band's music, the volumes and the listening page (docs/notes/music.md), without a window or a sound card.

    python tools/test_music.py [boot map volume effects german state listen ...]

Every check records what the program would send to the speakers (audio_wav) and measures it. Needs build/hd/music.bin or
AD_MUSIC=<file>; pieces that it lacks must sound as in the original and, if the game does not have them, be out of the menu.
"""
import os, struct, sys, tempfile, wave
from contextlib import contextmanager
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_extras as x                                      # noqa: E402
from hd_session import session                               # noqa: E402

SOUND, MUSIC = 0x011E2C, 0x011FD8
FILE = Path(os.environ.get("AD_MUSIC") or Path(__file__).resolve().parents[1] / "build/hd/music.bin").resolve(); os.environ["AD_MUSIC"] = str(FILE)
HEAD = FILE.read_bytes()[:8 + 32 * 64]; HAS = {HEAD[8 + 32 * i:20 + 32 * i].rstrip(b"\0").decode() for i in range(struct.unpack("<I", HEAD[4:8])[0])}
SONGS = [s for s in ("erika", "panzerlied") if s in HAS]


@contextmanager
def game(start="1", ini=None, env=None, boot=None):
    folder = Path(tempfile.mkdtemp(prefix="music-"))
    (folder / "ad-port.ini").write_text("".join(f"{k} = {v}\n" for k, v in {"mouse": "off", **(ini or {})}.items()))
    with session(start=start, boot=boot, turbo=False, env={"AD_SND_LOG": "1", **(env or {})}, files=[folder / "ad-port.ini"]) as g:
        g.sock.settimeout(90)
        yield g


def log(g): return g.log.read_text(encoding="utf-8", errors="replace")
def played(g): return [l.split("Music ")[1] for l in log(g).splitlines() if "[ADS] Music" in l]


def record(g, secs, during=None):
    p = Path(tempfile.mkdtemp(prefix="music-")) / "a.wav"
    g.call("audio_wav", action="start", path=str(p).replace("\\", "/")); f = g.frame()
    if during: during()
    g.wait(max(1, int(secs * 60) - (g.frame() - f))); g.call("audio_wav", action="stop"); g.wait(5)
    w = wave.open(str(p)); sr = w.getframerate(); y = np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, 2) / 32768.0
    y = y - np.median(y, 0); n = len(y) // 8 * 8
    return y[:n].reshape(-1, 8, 2).mean(1), sr / 8


def db(y): return 20 * np.log10(np.sqrt((y ** 2).mean()) + 1e-7)


def chroma(y, sr, h=.1):
    n = 1 << 14; f = np.fft.rfftfreq(n, 1 / sr); k = (f > 150) & (f < 2000); pc = np.round(12 * np.log2(f[k] / 440)).astype(int) % 12; m = y.mean(1); w = int(.2 * sr); out = []
    for i in range(0, len(m) - w, int(h * sr)):
        s = np.abs(np.fft.rfft(m[i:i + w] * np.hanning(w), n))[k] ** 2; c = np.bincount(pc, s, 12) ** .5; out.append(c / (np.sqrt((c ** 2).sum()) + 1e-9))
    return np.array(out)


def alike(a, b, sr):
    """The best agreement of the pitch classes of two recordings of the same piece, a little apart in time."""
    A, B = chroma(a, sr), chroma(b, sr); n = min(len(A), len(B)) - 12
    return max(float((A[max(0, s):max(0, s) + n] * B[max(0, -s):max(0, -s) + n]).sum(1).mean()) for s in range(-10, 11))


def check(what, ok, value=""):
    print(("ok   " if ok else "FAIL ") + what, value, flush=True)
    check.bad += not ok


check.bad = 0
VOL = lambda m=100, e=100, **k: {"music_volume": m, "effect_volume": e, **k}


def test_map():
    """Every army's tune by the band and by the chips: the same music, about as loud; nothing of the chips under the band."""
    with game("1") as g:
        g.wait(60); band, sr = record(g, 12)
        check("map: the band plays", played(g)[-1] == "$83: germana", played(g)[-1:])
    with game("1", {"music": "original"}) as g: g.wait(60); chips, sr = record(g, 12); check("map: the chips play", played(g)[-1] == "$83: original")
    a = alike(band, chips, sr); check("the same tune", a > .75, f"{a:.2f}"); check("the band about as loud as its recordings, 6 to 14 dB over the chips", 6 < db(band) - db(chips) < 14, f"{db(band):.1f} {db(chips):.1f} dB")
    with game("1", VOL(0)) as g: g.wait(60); none, sr = record(g, 5); check("band at 0 and the chips' music silent", db(none) < -75, f"{db(none):.1f} dB")
    with game("1", VOL(0, music="original")) as g: g.wait(60); none, sr = record(g, 5); check("chips' music at 0", db(none) < -75, f"{db(none):.1f} dB")


def test_volume():
    with game("1", VOL(50, music="original")) as g: g.wait(60); half, sr = record(g, 6)
    level = {}
    for kind in ("band", "original"):
        for v in (200, 150, 100, 50, 20):
            with game("1", VOL(v, v, music=kind)) as g: g.wait(60); y, sr = record(g, 6); level[kind, v] = db(y); top = float(np.abs(y).max()) if v == 200 else top
        want = [40 * np.log10(v / 100) for v in (50, 20)]; got = [level[kind, v] - level[kind, 100] for v in (50, 20)]
        if kind == "original": d = db(half) - level["original", 100]; check("original: music at 50, effects at 100 (by the chips themselves)", -14 < d < -8, f"{d:.1f} dB")
        check(f"{kind}: volume 50 and 20", all(abs(a - b) < 2.5 for a, b in zip(want, got)), f"{got[0]:.1f} {got[1]:.1f} dB, wanted {want[0]:.1f} {want[1]:.1f}")
        up = [level[kind, v] - level[kind, 100] for v in (150, 200)]; check(f"{kind}: volume 150 and 200 louder, peaks bent and not cut", 2 < up[0] < 4.3 and 3.5 < up[1] < 6.8 and up[1] > up[0] + .8 and top < .9999, f"{up[0]:.1f} {up[1]:.1f} dB, peak {top:.3f}")


def test_effects():
    """Menu clicks: untouched by the music's volume and by the band, silent at effect volume 0."""
    def clicks(g):
        for _ in range(12): g.press("DOWN", hold=4, after=26)
    level = {}
    for name, ini in (("original", VOL(0, 100, music="original")), ("band", VOL(0, 100)), ("half", VOL(0, 50)), ("off", VOL(0, 0)), ("off, original", VOL(0, 0, music="original"))):
        with game("1", ini) as g: g.wait(60); g.press("C", after=60); g.press("C", after=60); g.press("C", after=90); y, sr = record(g, 7, lambda: clicks(g)); level[name] = db(y)
    print("    ", {k: round(v, 1) for k, v in level.items()})
    check("clicks beside the band 6 dB over the original's", abs(level["band"] - level["original"] - 6) < 1 and level["band"] > -55); check("effects at half", 8 < level["band"] - level["half"] < 16); check("effects off", level["off"] < -80 and level["off, original"] < -80)


def test_german():
    for v, name in enumerate(("germana", "erika", "panzerlied", "in turn")):
        with game("1", {"german_music": v}) as g: g.wait(30); check(f"German tune {v}", played(g)[-1] == f"$83: {name if name in HAS else 'germana'}", played(g)[-1:])
    with game("1", {"german_music": 1}) as g:
        g.wait(30); before = len(played(g))
        for wait in (60, 60, 90): g.press("C", after=wait)
        x.pick(g, SOUND, 120); x.pick(g, MUSIC, 60); y, sr = record(g, 2); check("the game's own switch stops the band", db(y) < -60, f"{db(y):.1f} dB")
        x.pick(g, MUSIC, 60); y, sr = record(g, 4); check("and starts it", db(y) > -45 and played(g)[-1] == f"$83: {'erika' if SONGS else 'germana'}", f"{db(y):.1f} dB")


def test_title():
    """Without a key: the opening, the title with its music, then the next round of the opening."""
    with game(boot=[]) as g:
        until = g.frame() + 60 * 75
        while not played(g) and g.frame() < until: g.wait(30)
        check("the title has the band", played(g)[:1] == ["$81: title"], played(g)[:2])
        y, sr = record(g, 14); check("it sounds", db(y[:int(6 * sr)]) > -45, f"{db(y[:int(6 * sr)]):.1f} dB")
        g.press("START", after=240); y, sr = record(g, 2); check("the title menu is quiet", db(y) < -60, f"{db(y):.1f} dB")


def test_listen(out=None):
    """Title menu -> BGM TEST -> every piece, by the band and by the chips; then back, and the menu is quiet."""
    import time
    from test_pad import Pad, VIRTUAL
    out = Path(out or tempfile.mkdtemp(prefix="music-")).resolve(); out.mkdir(parents=True, exist_ok=True); [f.unlink() for f in out.glob("page*.bmp")]; pad = Pad(out / "pad.txt")
    with game(boot=[], env={"AD_TEST_PAD": str(pad.path), "AD_MENU_SHOT": str(out / "page"), **VIRTUAL}) as g:
        while not played(g): g.wait(30)
        g.wait(120); g.press("START", after=300); g.shot(out / "title.png")
        for _ in range(5): g.press("DOWN", hold=4, after=20)
        g.shot(out / "title2.png"); wav = out / "listen.wav"; g.call("audio_wav", action="start", path=str(wav).replace("\\", "/")); g.call("set_input", keys="%x" % (1 << g_bits()["A"]))
        time.sleep(1.2); g.sock.settimeout(200); t0 = time.time(); marks = []
        for part, version in enumerate(("band", "original")):
            for k in range(9 + len(SONGS)): marks.append((version, k, time.time() - t0)); pad("A", hold=.12, after=3.4); pad("DOWN", hold=.1, after=.1)
            if not part:                        # from the first row, where Down has come round to: "试听版本" -> the original, then the first piece
                for b in (*["DOWN"] * (2 if SONGS else 1), "A", "DOWN", "DOWN"): pad(b, hold=.1, after=.2)
        pad("B", hold=.12, after=.6); g.call("set_input", keys="0"); g.wait(60); g.call("audio_wav", action="stop"); y, sr = record(g, 2); check("the title menu is quiet again", db(y) < -60, f"{db(y):.1f} dB"); g.shot(out / "title3.png")
    print("     pages", len(list(out.glob("page*.bmp"))), out, [round(m[2], 1) for m in marks][:4])
    w = wave.open(str(wav)); sr = w.getframerate(); y = np.frombuffer(w.readframes(w.getnframes()), "<i2").reshape(-1, 2) / 32768.0; y = y - np.median(y, 0); n = len(y) // 8 * 8; y = y[:n].reshape(-1, 8, 2).mean(1); sr /= 8; total = len(y) / sr
    heard = lambda v: [db(y[int((m[2] + 1.0) * sr):int((m[2] + 3.3) * sr)]) for m in marks if m[0] == v]          # the marks are about .3 s apart from the sound
    b, o = heard("band"), heard("original"); print("     band", [round(v) for v in b], "original", [round(v) for v in o]); check("every piece is heard by the band", min(b) > -45); check("every piece of the game is heard by the chips (for the two songs of ours the last one goes on)", min(o) > -45)
    print("     sound", round(total, 1), "s, level per 1.9 s", [round(db(q)) for q in np.array_split(y, int(total / 1.9))])


def test_ending(out=None):
    """A campaign won for the third time in great style: epilogue and credits. The chips begin, the band takes over, the chips come back."""
    with game("campaign", env={"AD_CHEAT": "1"}) as g:
        g.wait(60); g.call("write_memory", addr="0xFFCC39", hex="02"); g.call("write_memory", addr="0xFFCC37", hex="0b"); (g.folder / "win").write_text("g"); until = g.frame() + 60 * 240
        k = 0
        if "ending" not in HAS: return plain_ending(g, until)
        while "$82: ending" not in played(g) and g.frame() < until: g.press("A" if k % 2 else "START", hold=5, after=50); k += 1
        check("the ending has the band", played(g)[-1:] == ["$82: ending"], played(g)[-2:])
        y, sr = record(g, 74)
    part = lambda a, b: db(y[int(a * sr):int(b * sr)]); v = [part(2, 20), part(35, 46), part(53, 60)]; print("     level per 4 s", [round(db(q)) for q in np.array_split(y, int(len(y) / sr / 4))])
    check("chips, band and close about as loud", max(v) - min(v) < 9 and min(v) > -32, [round(x, 1) for x in v])
    if out: import shutil; w = wave.open(str(Path(out) / "ending.wav"), "wb"); w.setnchannels(2); w.setsampwidth(2); w.setframerate(int(sr)); w.writeframes((np.clip(y, -1, 1) * 32767).astype("<i2").tobytes()); w.close()


def plain_ending(g, until):
    """The recording lacks it: the cartridge's own ending, heard, and no band."""
    k = 0
    while "$82" not in " ".join(played(g)[-1:]) and g.frame() < until: g.press("A" if k % 2 else "START", hold=5, after=50); k += 1
    y, sr = record(g, 40); v = [db(q) for q in np.array_split(y[:int(39 * sr)], 13)]; print("     level per 3 s", [round(q) for q in v])
    check("the ending is the cartridge's own", played(g)[-1].startswith("$82") and "ending" not in played(g)[-1], played(g)[-2:]); check("and about as loud as the band", -26 < np.median(v) < -14, f"{np.median(v):.1f} dB")


def g_bits():
    from drive import BITS
    return BITS


def main():
    for name in sys.argv[1:] or [k[5:] for k in list(globals()) if k.startswith("test_")]: print("==", name); (globals()["test_" + name](*([os.environ["AD_TEST_OUT"]] if name in ("listen", "ending") and "AD_TEST_OUT" in os.environ else [])))
    print("all ok" if not check.bad else f"{check.bad} failed"); sys.exit(bool(check.bad))


if __name__ == "__main__": main()
