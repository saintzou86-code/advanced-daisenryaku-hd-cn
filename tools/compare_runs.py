"""Fixed-frame runs that can be compared (docs/notes/hd-art.md, "Build and check").

    python tools/compare_runs.py threads      1 thread and 8 threads draw the same pictures
    python tools/compare_runs.py art          HD art on and off: the game's RAM stays the same

The buttons come from an input script, so both runs press them in the same frames.
"""
import hashlib
import sys
import tempfile
import time
from pathlib import Path

import battle
from hd_session import session

START = 1500                                    # frames the quick start may take


def battle_script(attacker=296, defender=669, terrain=(1, 1), dump=None, shots=(), scroll=True):
    """Scenario 0: look around, open menus, then attack from (27,34)."""
    out = [f"WAIT {START}"]
    n = 0

    def step(line, wait=0):
        nonlocal n
        out.append(line)
        if wait:
            out.append(f"WAIT {wait}")
        n += 1
        if dump and n % 2 == 0:
            out.append(f"{dump} {n:03}.{'png' if dump == 'SCREENSHOT' else 'ram'}")
            out.append("WAIT 2")

    if scroll:
        for b in ("RIGHT", "DOWN", "LEFT", "UP"):
            step(f"PRESS {b} 60", 65)
        step("PRESS C 6", 90)
        step("PRESS B 6", 60)
    a, d = battle.catalog()[attacker], battle.catalog()[defender]
    far = a.weapons[0].distance
    for base, data in ((0xFFB002, a.record), (0xFFB109, bytes([27 + far]) + d.record), (0xFFB118, b"\0"),
                       (0xFFA000 + 34 * 64 + 27, bytes([terrain[0]]) * far + bytes([terrain[1]])),
                       (0xFFCD1E, bytes([27 - 23, 34 - 29])), (0xFFCD20, bytes([23, 29]))):
        out += [f"WRITE_RAM8 {base + i:X} {v:X}" for i, v in enumerate(data)]
    out.append("WAIT 60")
    # unit menu, Move, stay in place, Attack, weapon, target
    for wait in (180, 200, 200, 200, 200, 200, 10):
        step("PRESS A 6", wait)
    for _ in range(60):
        step("WAIT 1", 12)
    out.append("EXIT 0")
    return "\n".join(out) + "\n"


def run(script, env=None, start="0"):
    """Runs the script to its end; {file name: bytes} of everything it wrote."""
    full = dict(env or {}, AD_START=start)
    with tempfile.TemporaryDirectory(prefix="ad-run-") as folder:
        path = Path(folder) / "test.input"
        path.write_text(script, encoding="ascii")
        with session(boot=[], env=full, script=path) as g:
            t = time.time()
            while g.proc.poll() is None:
                if time.time() - t > 600:
                    raise RuntimeError("script did not finish")
                time.sleep(.05)
            return ({p.name: p.read_bytes() for p in sorted(g.folder.iterdir())
                     if p.suffix in (".png", ".ram")}, g.log.read_text(errors="replace"))


def same(a, b):
    names = sorted(set(a) | set(b))
    bad = [n for n in names if a.get(n) != b.get(n)]
    print(f"{len(names)} files, {len({hashlib.md5(v).digest() for v in a.values()})} different contents,"
          f" not the same in both runs: {bad or 'none'}")
    return bool(names) and not bad


def main():
    what = sys.argv[1] if len(sys.argv) > 1 else "threads"
    if what == "threads":
        script = battle_script(dump="SCREENSHOT")
        ok = same(run(script, {"AD_THREADS": "1"})[0], run(script, {"AD_THREADS": "8"})[0])
    else:
        script = battle_script(dump="DUMP_RAM")
        ok = same(run(script)[0], run(script, {"AD_HD_ART": "none"})[0])
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
