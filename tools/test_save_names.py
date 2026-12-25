"""A save of an older build with other names comes into this one: srm_convert.py names.

    python tools/test_save_names.py         needs the build of tools/build.ps1 (AD_TEST_BUILD=folder in build/)

The older build is made up here: this ROM with the names of its language "de" replaced by others. A campaign save with 30
hangar units gets those names, as that build would have written them. Converted, it must hold this ROM's names, load with all its
units and keep its map start; not converted, the foreign names stay.
"""
import subprocess
import sys
import tempfile
from pathlib import Path

import battle
import srm_convert as sc
from hd_session import ROM, session
from test_extras import ARMIES
from test_hangar import BOTH, fill_store, load, place, save, stored

UNITS = 30


def foreign(name):
    """Eight codes no table of this ROM has."""
    return bytes(0xE0 | c & 15 for c in name)


def old_rom(rom):
    """The ROM of the older build, and {this ROM's name: its name}."""
    out, names = bytearray(rom), {}
    tables = [(1, 0x07EEB8, 45, 0x70), (2, 0x0233F1, 82, 9)]
    at = {k: {base + i * step for i in range(n)} for k, base, n, step in tables}
    for kind, address, name in sc.language_names(rom):
        if address in at[kind]:
            here = out.find(address.to_bytes(4, "big") + b"\0\x08" + bytes((0, kind)) + name)
            assert here > 0
            new = foreign(bytes((len(names) >> 4, len(names) & 15)) + name[2:])
            out[here + 8:here + 16] = new
            names.setdefault(bytes(rom[address:address + 8]), new)
    return bytes(out), names


def main():
    rom = ROM.read_bytes()
    old, names = old_rom(rom)
    assert len(names) > 60
    with tempfile.TemporaryDirectory() as folder:
        folder = Path(folder)
        with session(start="campaign", env=dict(BOTH, AD_LANG="en")) as g:
            units = fill_store(g, place(g), UNITS)
            scenario, armies = g.mem(0xFFCC04, 8), g.mem(ARMIES, 0x100)
            save(g)
            g.wait(200)
            for name in ("ad-tr.srm", "ad-mapstart.bin"):
                (folder / name).write_bytes((g.folder / name).read_bytes())
        # as the older build would have written them
        raw, start = (folder / "ad-tr.srm").read_bytes(), (folder / "ad-mapstart.bin").read_bytes()
        maps, counts = {0: names, 3: names}, {}
        data, even, counts, keys = sc.convert_names(raw[1::2], raw[0::2], maps)
        assert len(counts) > 2 and len(keys) == 1, (counts, keys)
        was = bytearray(raw)
        was[1::2], was[0::2] = data, even
        paths = {n: folder / n for n in ("old.md", "old.srm", "old.bin", "new")}
        paths["old.md"].write_bytes(old)
        paths["old.srm"].write_bytes(was)
        paths["old.bin"].write_bytes(sc.convert_mapstart(start, maps, keys, {}))
        paths["new"].mkdir()
        new = [paths["new"] / n for n in ("ad-tr.srm", "ad-mapstart.bin")]
        done = subprocess.run([sys.executable, sc.__file__, "names", paths["old.srm"], new[0], "--from", paths["old.md"], "--to", ROM,
                               "--mapstart", paths["old.bin"], new[1]], capture_output=True, text=True, encoding="utf-8")
        assert not done.returncode, done.stdout + done.stderr
        assert new[0].read_bytes() == raw and new[1].read_bytes() == start, "not the save it was"
        print("names: replaced", len(counts), "of the save and back, every other byte the same ok")
        plain = folder / "plain"
        plain.mkdir()
        (plain / "ad-tr.srm").write_bytes(was)
        for label, files in (("not converted", [plain / "ad-tr.srm"]), ("converted", new)):
            with session(start="0", env=BOTH, files=files) as g:
                load(g)
                here = g.mem(0xFFCC04, 8) == scenario and g.mem(ARMIES, 0x100)[16:24] == armies[16:24]
                assert here == (label == "converted"), label
                assert sorted(stored(g)) == sorted(units), (label, len(stored(g)))
                kept = b"has its map start" in g.log.read_bytes()
                assert kept == (label == "converted"), "map start"
            print(f"names: {label}: {'this' if here else 'the other'} build's names, {UNITS} hangar units ok")
    print("OK")


if __name__ == "__main__":
    main()
