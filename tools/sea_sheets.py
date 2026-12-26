"""Contact sheets of sea battles: every ship, every weather, distant fights, aircraft, coast and harbour.

    python tools/sea_sheets.py --out DIR [--build FOLDER --art FILE] [--jobs N] [FIGHT ...]

FIGHT is a name of FIGHTS, or attacker-defender[-terrain[-weapon]] with the terrain codes of tools/battle.py. For every fight DIR/<name> gets
the game's own picture (NNN.png), the HD picture (NNN.hd.png), the objects and shots in RAM (rec.json) and DIR/<name>.png, a
sheet with both. --build: a folder with another ADRecomp.exe, to compare (hd_session.py uses build/recomp-tr otherwise).
"""
import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from PIL import Image

import battle
import hd_battle
from hd_session import session

SEA, PORT, PLAIN = 34, 35, 1
# name: attacker, defender, terrain, the defender's terrain, (weather, ground), number of the weapon
FIGHTS = {
    "destroyer-battleship": (671, 674, SEA, SEA, (0, 0), 0), "light-heavy": (672, 673, SEA, SEA, (0, 0), 0), "heavy-light": (673, 672, SEA, SEA, (0, 0), 0),
    "battleship-battlecruiser": (674, 675, SEA, SEA, (0, 0), 0), "battlecruiser-carrier": (675, 676, SEA, SEA, (0, 0), 0),
    "carrier-landing": (676, 677, SEA, SEA, (0, 0), 0), "landing-supply": (677, 678, SEA, SEA, (0, 0), 0), "submarine-gun": (679, 671, SEA, SEA, (0, 0), 1),
    "submarine-torpedo": (679, 676, SEA, SEA, (0, 0), 0), "depth-charges": (671, 679, SEA, SEA, (0, 0), 2), "torpedoes": (671, 673, SEA, SEA, (0, 0), 1),
    "distant": (674, 673, SEA, SEA, (0, 0), 2), "rockets": (677, 671, SEA, SEA, (0, 0), 1), "coast": (620, 674, PLAIN, SEA, (0, 0), 1), "tanks": (674, 358, SEA, PLAIN, (0, 0), 0),
    "dive-bombers": (184, 674, SEA, SEA, (0, 0), 1), "torpedo-bombers": (195, 674, SEA, SEA, (0, 0), 1), "strafing": (44, 676, SEA, SEA, (0, 0), 0),
    "harbour": (673, 672, PORT, PORT, (0, 0), 0), "rain": (672, 675, SEA, SEA, (2, 0), 0), "storm": (674, 673, SEA, SEA, (3, 0), 0),
    "snow": (671, 674, SEA, SEA, (4, 3), 0), "blizzard": (675, 671, SEA, SEA, (5, 3), 0), "ice": (672, 673, SEA, SEA, (4, 5), 0), "coast-snow": (620, 672, PLAIN, SEA, (4, 3), 1),
}


def fight(out, name, build, art, every):
    a, d, terrain, terrain2, weather, weapon = FIGHTS.get(name) or parsed(name)
    folder = out / name
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.iterdir():
        old.unlink()

    def setup(g):
        storm = weather[0] in (3, 5)                    # no ship may attack in a storm: it breaks out with the last key
        hd_battle.write(g, 0xFFCDAA, bytes((0 if storm else weather[0], weather[1])))
        press, count = g.press, [0]

        def late(button, **kw):
            count[0] += button == "A"
            if storm and button == "A" and count[0] == 4:
                hd_battle.write(g, 0xFFCDAA, bytes(weather))
            return press(button, **kw)
        g.press = late
    problem = None
    for shift in (0, 5, 10, 15, 20):
        try:
            with session(turbo=False, env={"AD_HD_ART": str(art)} if art else None, **({"build": build} if build else {})) as g:
                hd_battle.begin(g, a, d, terrain, battle.catalog()[a].weapons[weapon], terrain2, setup, shift)
                start, rows, away = g.frame(), [], 0
                while away < 3 and len(rows) < 120:
                    on = hd_battle.in_battle(g)
                    away = 0 if on else away + 1
                    now = g.frame()
                    rows.append((now - start, g.mem(0xFFD100, 0x500).hex(), g.mem(0xFFD600, 0x800).hex()))
                    g.shot(folder / f"{len(rows) - 1:03}.png")
                    while on and g.frame() < now + every:
                        pass
                log = g.log.read_text(encoding="utf-8", errors="replace")
            (folder / "rec.json").write_text(json.dumps(rows))
            strange = [line for line in log[log.rfind("HD battle: unit"):].splitlines() if "original sprite" in line]
            sheet(folder, len(rows)).save(out / f"{name}.png")
            return name, f"{len(rows)} pictures", strange or "clean"
        except (RuntimeError, TimeoutError, ConnectionError) as e:
            problem = str(e)
    return name, problem


def parsed(name):
    a, d, *more = map(int, name.split("-"))
    terrain, weapon = (more + [SEA, 0][len(more):])[:2]
    return a, d, terrain, terrain, (0, 0), weapon


def field(path):
    """The battle field of a screenshot, without margins and panel."""
    im = Image.open(path).convert("RGB")
    k = im.width // 320 if im.width <= 320 else 4
    return im.crop(((im.width - 320 * k) // 2, 0, (im.width + 320 * k) // 2, 182 * k))


def sheet(folder, n, pictures=6, width=480):
    out = Image.new("RGB", (width * 2, pictures * (width * 182 // 320)))
    for i in range(pictures):
        at = round(2 + i * (n * .72) / pictures)
        for j, end in enumerate((".png", ".hd.png")):
            im = field(folder / f"{min(at, n - 1):03}{end}").resize((width, width * 182 // 320), Image.Resampling.LANCZOS)
            out.paste(im, (j * width, i * im.height))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("fights", nargs="*")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--build", type=Path)
    ap.add_argument("--art", type=Path)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--every", type=int, default=6, help="frames between two pictures")
    args = ap.parse_args()
    with ThreadPoolExecutor(args.jobs) as pool:
        for result in pool.map(lambda name: fight(args.out.resolve(), name, args.build and args.build.resolve(), args.art and args.art.resolve(), args.every), args.fights or FIGHTS):
            print(*result, flush=True)


if __name__ == "__main__":
    main()
