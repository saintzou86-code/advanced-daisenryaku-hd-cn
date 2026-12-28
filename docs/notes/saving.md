# Saving (battery SRAM)

Evidence: disassembly, byte search, save files checked against the layout below.

- Header: `RA $F8 $20`, `$200001–$20FFFF` (odd bytes), ROM end `$0FFFFF` (`roms.md`). The game
  uses the whole range and never touches `$A130F1`/`$A130F0`, so the runner must provide 64 KiB
  and map SRAM whenever its base lies above the ROM end (framework patch 0002 for the buffer;
  the mapping is upstream). The tr ROM (3 MiB) lies over that range; there the runner shows the
  RAM only while bit 0 of `$A130F1` is set, so the port writes 1 to it before the game starts
  (`ad_call_entry_point`). Evidence: tr boots with the cursor on CONTINUE and writes its `.srm`.
- `$20FFF9`/`$20FFFB` hold the **button layout**, not a signature: `$005F0A` sets `$FFCDE7` = 1
  for 'A','C'; `$005FDA` toggles it and writes 'C','A' or 'A','C'; `$00600E` then shows
  `$0EF15E` Ａ―ＳＵＢ　Ｃ―ＭＡＩＮ instead of `$0EF150` Ａ―ＭＡＩＮ　Ｃ―ＳＵＢ. `$FF` = default.
- `gbus_init`: version register `$A10000` = `$80` (overseas, NTSC); the Japan-only game starts
  anyway, no region check seen.

## Save file

- `build/recomp-<variant>/<ROM basename>.srm`, 65,536 bytes raw (even bytes unused).
  `build.sh --clean` keeps `*.srm` and `native_save_*.bin`.
- Emulators store either the 32 KiB of odd bytes or the 64 KiB range; a Genesis Plus GX style
  file has the data on the odd bytes, `$FF` on the even ones and the trailing `$FF` cut off.
- `tools/srm_convert.py`: `to-emu` (32 KiB odd bytes, `--full` 64 KiB), `to-port` (32 KiB or up
  to 64 KiB, also trimmed files), `names` (below). An emulator save converted with `to-port`
  loads in the port; `to-emu --full` gives the original bytes back.

### Import by the launcher

A file dropped on `Advanced Daisenryaku HD CN.exe` is a save to import (`release/windows/launcher.c`, `release/common/savefile.h`): the same
forms as `to-port`, also with the `$FF` cut off; at least one slot must have its signature and right sums. The old `ad-tr.srm` and
`ad-mapstart.bin` are copied to `导入前的存档-<time>` in the data folder first. No names are converted: a save of the Japanese cartridge
holds Japanese names, all of them are in the language block, and the port renames them when the save is loaded (`ad_lang.c`,
`rename_ram_names`). Checked by `tools/test_import.py`; a file from a real emulator was not at hand.

## Slot format and checksums

Offsets in the 32 KiB of data (odd bytes). Three slots at `$0001 + k × $2A80`.

- Load: `$0118F2` → `$011DC6` (slot choice, a0 = slot) → `$011BE8` compares 64 bytes at
  a0 + `$5400` (bus; data `+$2A00`) with the signature at `$011C1A` (`SEGA MEGA DRIVE (C)SEGA
  1990.AUGSUPER DAISENRYAK      BACKUP RAM`) → `$0119AA` copies six blocks back to back and
  compares each block's 32-bit byte sum with a big-endian long read by `$011BB4` (after the
  signature, data `+$2A40`).
- Blocks: `$100` → `$FFCC00`, `$1000` → `$FFA000`, `$1400` → `$FFB000` (256 × 18 + 2 bytes,
  4 RAM bytes skipped per record), `$200` → `$FFC800`, `$200` → `$FF4000`, `$100` → `$FFCA00`.
- A sum mismatch shows "Save data is corrupted. / Please press the reset button." (`$0EFF68`,
  `$0EFF7F`, drawn at `$011972`) and stops.

**Names in the save:** saving copies 8-character names into the slot – the scenario name at
slot `+$04` (block `$FFCC00`) and the army names (slot `+$2510`, `+$2530`, `+$2590`, `+$25B0`,
…). In the tr build the port renames these copies in RAM to the language chosen (`translation-rom.md`, "Language block"), so a save
follows the language it is loaded in. It knows only the names of its own ROM.

### A save from another build

A save made with another ROM (the EN patch, an older build with another translation) keeps that ROM's names, which this one shows as
wrong letters. Convert it while the game is closed:

```sh
python tools/srm_convert.py names OLD.srm ad-tr.srm --from OLD_ROM.md --to build/rom/ad-tr.md --mapstart OLD-mapstart.bin ad-mapstart.bin
```

`--from` is the ROM the save was made with: the old build's translated ROM (its data folder has it), not the Japanese one. The names of its tables and
of every language in its language block are replaced by the English names of `--to` at the same table index; the port then shows them
in the player's language. The scenario's name is looked for only in block `$FFCC00`, the armies' in `$FFC800`. The slots' sums are made
new, and with them the keys of the hangar's units 25 on (even bytes) and of `ad-mapstart.bin`; without `--mapstart` such a save has no "Restart"
until the next map. Put the result into the data folder under the name `ad-tr.srm`; keep the old file. `ad-port.ini` and `settings.ini` can
be copied as they are, save states (`quick*.state`) cannot. Checked with `tools/test_save_names.py`.

## Map start (tr build)

`ad-mapstart.bin` in the data folder (`GENESIS_USER_DIR`, else the working directory = the
build folder): magic `ADMAPST2`, then three records, one per slot, of `$2E1C` + 1816 bytes – valid,
map number, 2 bytes padding, the slot's 24 checksum bytes (`$5480`, odd bytes) as key, and the
six save blocks as they were when that map began. Written on every Save, read on Load
(`campaign.md`, "Restart"). Not part of the save file: a converted or copied `.srm` has no
map start.

## Hangar store (`recomp/game/ad_extra.c`)

`$FFCC3A`-`$FFCCFF`, unused by the game and part of save block `$FFCC00`, so the game's saves, the map-start
copy and save states carry it. A map change leaves it alone.

| Offset | Content |
|---|---|
| 0 | signature `$484E` |
| 2 | date of the last storing, (year·12 + month)·31 + day |
| 4 | sum of all bytes after the signature but these two: s = 31·s + byte + 1, 16 bits |
| 6 | the first 24 units of 8 bytes, without gaps; strength 0 ends the list |

A unit, from the highest bit: type 10, strength 4, weapon load 2 (record `+$10` bits 5-6), fuel 8,
experience 8, ammunition 4 x 6 (highest value in the ROM: 60), army 3, lock 1, 4 unused. A locked unit cannot be
sent out while the date is still the store's date. Wrong signature, sum or type = empty store, which is how a
save without a hangar loads.

**Units 25 to 250** have no place in the game's RAM; the port keeps them itself (`s_more`) as a block of `AD_HANGAR_BLOCK`
bytes: `ADH1`, number (2), sum (2), 226 units.

- **Game's save:** on the even bytes of the slot in the battery RAM, which the game never uses, from `$200002 + $5500·k`: the
  slot's 24 checksum bytes as key, then the block. Another key = the save was made by something else: only the first 24
  count. The `.srm` keeps its 64 KiB; the 32 KiB format of `srm_convert.py to-emu` loses these units.
- **Map start:** at the end of each record of `ad-mapstart.bin` (magic `ADMAPST2`; `ADMAPST1` without it is still read).
- **Save state:** the map loop writes the block to `$FF5000` (movement costs, filled again by the next flood) while there are
  more than 24 units; `ad_hangar_state_loaded` takes it from there.
- A build that knows 24 units only drops the others when it saves.
 An empty store is all zeros. The original game loads such a save and ignores the
bytes (**Hypothesis**, not tried).

## System menu and Record menu

- System menu (Record, Sound, Control, Fog, Weather, System): table `$01016A`, routine
  `$0100CA`, handlers called by `jsr (a0)` at `$01014A`. During the computer's turn A/B/C opens
  it (`$00C6CE`, back at `$00C6FA`). The game looks at the held buttons once per unit; the port wants them
  released once since the computer began (hook `$00C6D4`), or the A that ended the turn opens the menu.
- The automatic fast-forward is off while it is open (hooks `$0100CA` / `$00C6FA`): at 128× the
  menu is unusable. Framework patch 0006 makes the interpreter guard count per frame, so code
  that waits for V-ints in a capsule cannot trip it.
- Record menu `$0117AA`–`$011E2C`: `menu.md`. Save `$011AAE`, yes/no `$011DC6`, row callback
  `$011D22`; all native. Load and Quit end in stack-reset jumps (`recompiler-runs.md`).
- Test routes through the Record menu can write the save file (`work-environment.md`).

## Save states (Esc menu, F5 / F7)

`quick1..10.state` in the data folder, with `.txt` (game date, time saved) and `.bmp` (picture). The keys use
the slot `quick_slot` of `ad-port.ini`. States need not fit other versions of the port; the game's own saves must.

- A state holds the machine but not the host's call chain; loaded without a place to go on from, the
  picture was garbled (note of 11/2026). `resume_main_loop_pc` is now `$00863E`, the map loop where the
  game's own Load ends (A7 from `$FFCDA6`), and a state can only be made there: map loop running, the
  player's turn, no unit selected (`ad_state_possible`). It can be loaded from any screen, also
  right after the program starts.
- **The battery RAM is left alone** when a state is loaded (`state_keeps_sram`, patch 0018): a normal save
  made after the state stays.
- The file is a raw image of the program's structures: another build of the program may not read it. The
  game's own saves have no such limit.
- Checked: state, battle, load; the whole RAM equals the saved one except 10 bytes of counters, random
  numbers and stack.
