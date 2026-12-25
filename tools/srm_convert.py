#!/usr/bin/env python3
"""Convert save games between the port and emulators (docs/notes/saving.md).

The game's SRAM sits on the odd bytes of $200001–$20FFFF (32 KiB of data). The port writes the whole
64 KiB address range raw (`build/recomp-<variant>/<ROM name>.srm`, even bytes 0). Emulators store
either the 32 KiB of odd bytes alone or the 64 KiB range. Genesis Plus GX fills the range with $FF
(even bytes stay $FF) and cuts trailing $FF bytes off the file, so it can be shorter than 64 KiB.

    srm_convert.py to-emu PORT.srm OUT.srm [--full]   32 KiB odd bytes (--full: 64 KiB like the port)
    srm_convert.py to-port EMU.srm OUT.srm            32 KiB, or up to 64 KiB (trimmed) in, 64 KiB port layout out
    srm_convert.py names IN.srm OUT.srm --from OLD_ROM --to ROM [--mapstart IN.bin OUT.bin]
                                                      a save made with another ROM: replace the scenario
                                                      and army names the game copied into it (those of
                                                      OLD_ROM and of every language in it) by the names
                                                      of ROM (build/rom/ad-tr.md) at the same table
                                                      index; layout, hangar and checksums are kept right.
                                                      --mapstart: its ad-mapstart.bin ("Restart") too

The tool warns when the file holds no data at all. Back up the target first: OUT is overwritten.
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from adtext import TEXT_TABLES, load_charmap  # noqa: E402

SIZE = 0x10000                                          # of the range, twice DATA
DATA = SIZE // 2


def unused(lane):
    return all(b == 0 for b in lane) or all(b == 0xFF for b in lane)


def odd_bytes(raw):
    """The 32 KiB of game data from a 32 KiB file or a (possibly trimmed) 64 KiB file."""
    if len(raw) == DATA:
        return raw
    if len(raw) > SIZE:
        sys.exit(f"unexpected size {len(raw)} (expected {DATA} or up to {SIZE} bytes)")
    if len(raw) < SIZE:
        print(f"note: {len(raw)} bytes, padding with $FF to {SIZE} (trimmed emulator file)", file=sys.stderr)
        raw = raw + b"\xff" * (SIZE - len(raw))
    odd, even = raw[1::2], raw[0::2]
    if unused(even) or hangars(odd, even):
        return odd
    if unused(odd):
        return even          # data on the even offsets (byte-swapped writer)
    sys.exit("both byte lanes contain data – not an odd-byte SRAM file")


def put_back(raw, data):
    """The file raw with its SRAM data replaced, same size and byte lane as odd_bytes() read it."""
    if len(raw) == DATA:
        return data
    full = bytearray(raw + b"\xff" * (SIZE - len(raw)))
    lane = 0 if unused(full[1::2]) and not unused(full[0::2]) else 1
    full[lane::2] = data
    return bytes(full[:len(raw)])


def decode(record, chars):
    return "".join(" " if c == 0x14 else chars.get(c, "?") for c in record)


def check(data):
    if unused(data):
        print("warning: the SRAM holds no data (all $00 or all $FF)", file=sys.stderr)


def language_names(rom):
    """[(kind, address, name)] of the language block (docs/notes/translation-rom.md): kind 1 scenario, 2 army."""
    word = lambda a, n: int.from_bytes(rom[a:a + n], "big")
    at, out = word(0x101FF8, 4) if len(rom) > 0x102000 else 0, []
    if not 0x102000 <= at < len(rom) - 8 or not 2 <= word(at, 2) <= 16:
        return out
    n = word(at, 2)
    at += 8 + 8 * n
    for _ in range(n - 1):
        while word(at, 4):
            size, kind = word(at + 4, 2), word(at + 6, 2)
            if at + 8 + size > len(rom):
                sys.exit("the language block of the ROM is damaged")
            if kind in (1, 2) and size == 8:
                out.append((kind, word(at, 4), bytes(rom[at + 8:at + 16])))
            at += 8 + size + (size & 1)
        at += 4
    return out


def name_maps(src, dst):
    """Names of src and of its languages -> the name of dst in the same place: {block of a slot: {old: new}}. The
    scenario's name is in block 0 ($FFCC00), the armies' are in block 3 ($FFC800). A name with two meanings is left out."""
    maps = {}
    for kind, section, block in ((1, "scenarios", 0), (2, "armies", 3)):
        _, base, count, stride, fmt = next(t for t in TEXT_TABLES if t[0] == section)
        places = {base + (fmt == "len") + i * stride for i in range(count)}
        found = [(a, bytes(src[a:a + 8])) for a in sorted(places)]
        found += [(a, name) for k, a, name in language_names(src) if k == kind and a in places]
        new = {}
        for a, name in found:
            new.setdefault(name, set()).add(bytes(dst[a:a + 8]))
        maps[block] = {old: next(iter(to)) for old, to in new.items() if len(to) == 1 and old not in to}
    return maps


# Save slots (load routine $0119AA, docs/notes/saving.md): six blocks copied to RAM back to back,
# then at +$2A00 the signature (compared by $011BE8 with $011C1A) and one big-endian long per block,
# the 32-bit sum of its bytes. Offsets in the 32 KiB of data.
SIGNATURE = b"SEGA MEGA DRIVE (C)SEGA 1990.AUGSUPER DAISENRYAK      BACKUP RAM"
BLOCKS = (0x100, 0x1000, 0x1400, 0x200, 0x200, 0x100)   # $FFCC00, $FFA000, $FFB000, $FFC800, $FF4000, $FFCA00
SUMS = 0x2A00 + len(SIGNATURE)
KEY = 4 * len(BLOCKS)                                   # the even bytes of a slot: its sums as a key, then the hangar's units 25 on
MAPSTART = {b"ADMAPST2": 28 + 0x2E00 + 8 + 8 * 226, b"ADMAPST1": 28 + 0x2E00}     # bytes per record, one for each slot


def start_of(block, sizes=BLOCKS):
    return sum(sizes[:block])


def hangars(data, even):
    """Slots whose even bytes hold the port's hangar units."""
    return [b for b in slots(data) if bytes(even[b + KEY:b + KEY + 4]) == b"ADH1"]


def slots(data):
    """Start offsets of the slots with a signature."""
    out, i = [], data.find(SIGNATURE)
    while i >= 0:
        out.append(i - 0x2A00)
        i = data.find(SIGNATURE, i + 1)
    return [b for b in out if b >= 0]


def block_sums(data, base):
    sums, pos = [], base
    for n in BLOCKS:
        sums.append(sum(data[pos:pos + n]) & 0xFFFFFFFF)
        pos += n
    return sums


def stored_sums(data, base):
    return [int.from_bytes(data[base + SUMS + 4 * i:base + SUMS + 4 * i + 4], "big") for i in range(len(BLOCKS))]


def rename(data, base, sizes, maps, counts):
    """Replace the names in the six blocks that start at data[base] (bytearray); counts per name in counts."""
    for block, names in maps.items():
        at, end = base + start_of(block, sizes), base + start_of(block + 1, sizes)
        while at + 8 <= end:
            old = bytes(data[at:at + 8])
            if old in names:
                data[at:at + 8] = names[old]
                counts[old, names[old]] = counts.get((old, names[old]), 0) + 1
            at += 8 if old in names else 1


def convert_names(data, even, maps):
    """The SRAM data with the names replaced and right sums, the even bytes with the keys that belong to them, the
    count per name, and {old key: new key} of the slots."""
    new, lane, counts, keys = bytearray(data), bytearray(even), {}, {}
    with_hangar = hangars(data, even)
    for base in slots(data):
        if stored_sums(data, base) != block_sums(data, base):
            print(f"note: slot at ${base:04X} is corrupt, left as it is", file=sys.stderr)
            continue
        rename(new, base, BLOCKS, maps, counts)
        old = bytes(data[base + SUMS:base + SUMS + KEY])
        key = b"".join(x.to_bytes(4, "big") for x in block_sums(new, base))
        new[base + SUMS:base + SUMS + KEY] = key
        keys[old] = key
        if base in with_hangar and bytes(even[base:base + KEY]) == old:
            lane[base:base + KEY] = key
    return bytes(new), bytes(lane), counts, keys


def convert_mapstart(raw, maps, keys, counts):
    """ad-mapstart.bin with the names replaced; a record belongs to the slot whose sums are its key."""
    size, out = MAPSTART.get(raw[:8]), bytearray(raw)
    if not size or len(raw) != 8 + 3 * size:
        sys.exit("--mapstart: not an ad-mapstart.bin")
    sizes = (0x100, 0x1000, 0x1800, 0x200, 0x200, 0x100)            # as in RAM: whole unit records
    for at in range(8, len(raw), size):
        key = bytes(raw[at + 4:at + 28])
        if raw[at] and key in keys:
            rename(out, at + 28, sizes, maps, counts)
            out[at + 4:at + 28] = keys[key]
    return bytes(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("direction", choices=("to-emu", "to-port", "names"))
    ap.add_argument("inp")
    ap.add_argument("out")
    ap.add_argument("--full", action="store_true", help="to-emu: write 64 KiB (even bytes $FF, like Genesis Plus GX)")
    ap.add_argument("--from", dest="src", help="names: ROM whose names the save holds")
    ap.add_argument("--to", dest="dst", help="names: ROM whose names it should hold")
    ap.add_argument("--mapstart", nargs=2, metavar=("IN", "OUT"), help="names: the save's ad-mapstart.bin")
    args = ap.parse_args()
    raw = open(args.inp, "rb").read()
    data = odd_bytes(raw)
    check(data)
    if args.direction == "names":
        if not (args.src and args.dst):
            sys.exit("names needs --from ROM and --to ROM")
        chars = load_charmap()
        maps = name_maps(open(args.src, "rb").read(), open(args.dst, "rb").read())
        even = bytes(raw[0::2]) + b"\xff" * DATA if len(raw) > DATA else bytes(DATA)
        data, even, counts, keys = convert_names(data, even[:DATA], maps)
        out = bytearray(put_back(raw, data))
        for base in hangars(data, even) if len(raw) == SIZE else ():
            out[2 * base:2 * (base + KEY):2] = even[base:base + KEY]
        with open(args.out, "wb") as f:
            f.write(out)
        if args.mapstart:
            with open(args.mapstart[0], "rb") as f:
                start = convert_mapstart(f.read(), maps, keys, counts)
            with open(args.mapstart[1], "wb") as f:
                f.write(start)
        for (old, new), n in sorted(counts.items(), key=lambda i: -i[1]):
            print(f"{n:3}x {decode(old, chars).rstrip()!r} -> {decode(new, chars).rstrip()!r}")
        if not counts:
            print("no other names found in the save")
        print(f"{args.out}: {len(raw)} bytes, {len(keys)} slots, same layout as {args.inp}")
        return
    if args.direction == "to-emu" and not args.full:
        out = data
    else:
        out = bytearray(b"\xff" * SIZE if args.direction == "to-emu" else SIZE)   # even bytes: emulator $FF, port 0
        out[1::2] = data
    with open(args.out, "wb") as f:
        f.write(out)
    print(f"{args.out}: {len(out)} bytes")


if __name__ == "__main__":
    main()
