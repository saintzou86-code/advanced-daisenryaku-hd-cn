# Controls of the port

| Input | Effect | Source |
|---|---|---|
| — (automatic) | fast-forward during enemy turns, battles at normal speed | patch 0005 + `ad_spec.c` |
| Esc or Select/Back on the pad | the port's menu, the game stands still ("Esc menu" below) | patches 0018 and 0022, `ad_menu.c` |
| Close window / Cmd+Q | quit normally (save game + evidence are written) | runner |
| Hold Tab * | 8x speed, another one in the Esc menu (`hold_speed`) | `ad_menu.c` |
| F6 * | speed 1x, 2x, 4x, 8x, no limit | `ad_menu.c` |
| F5 / F7 * | save / load the state in the chosen slot | `ad_menu.c`, `saving.md` |
| F4 * | next of the ten slots, after 10 comes 1; shows its dates | `ad_menu.c` |
| F3 * | the game's automation (map menu 全自动, row 开始) with the items switched on there | `ad_extra.c` |
| F9 * | map near, far, the game's own | `ad_mapzoom.c`, `map.md` |
| F10 * | HD graphics / original pixels | patch 0007, `hd-graphics.md` |
| F11, Alt+Enter | full screen | runner |

\* can be changed in the Esc menu.

**Controller** (first pad, Xbox names; every button but Select can be changed on the page "手柄设置"): A confirm, B cancel,
X the game's C, Start; d-pad or left stick. RT held = fast (`hold_speed`), LT speed, LB size of the map, RB next slot,
L3 save, R3 load, Y automation, HD graphics without a button. The game's eight are `pad.*` in `settings.ini`, the port's
`pad_*` in `ad-port.ini` (`button:N`, `axis:N:+`, `none`). The two layouts from before that page (X/A/B and the runner's
B/A/X for A/B/C) are replaced once, `pad_layout` tells. In the menu A, B, d-pad and stick are fixed. With the menu there
is no turbo on Back and no analog fast-forward on the right trigger (patch 0004). Checked with `tools/test_pad.py`: a
virtual pad fed from a file (`AD_TEST_PAD`), real ones switched off by SDL's driver hints.

| Input | Effect | Source |
|---|---|---|
| Left stick click (L3), any pad, only with `AD_REC` set | start/stop a video of the HD frame; red dot top right while recording | `ad_record.c` |
| `0`–`3` (only with `run.sh --ramlog`) | mark the game phase for the RAM recording | `phases.md` |

In-game choices added by the port: title menu rows "CAMPAIGN START 1939" (campaign start year,
`campaign.md`) and "QUIT GAME" (ends the game, `menu.md`), System settings row "HD map" (`menu.md`).

## Esc menu (`recomp/game/ad_menu.c`)

Continue, save / load a state (10 slots with picture and dates, `saving.md`), speed, keys, switches,
restart, quit. Keyboard, mouse and pad work in it. Game keys are written to `settings.ini`
(`key.<button>` of player 1), the port's own keys to `ad-port.ini` (`key_*`). A key that is taken
changes places with the old one. Restart runs the soft reset `$000382`.

- **A new switch** is one line in `s_feature[]`: label, function for the value's text, function that
  steps it.
- **Letters** are images in the art file, one for each character in the source of `ad_menu.c`: after a new
  text run `tools/hd/build_art.py`. Without the art file there is no menu and Esc quits.
- Checked with `tools/test_menu.py` (a real window, keys posted to it).

## Rules of the port (`recomp/game/ad_extra.c`)

Switches in the Esc menu, kept in `ad-port.ini` (room for 64 settings, names up to 31 characters: `AD_PORT_KEYS` in `ad_lang.c`); `AD_FEATURES=ring,hangar,supply,limit,shop,vehicle,evolve,gun,mobile,reward,airzoc,scout` sets them for one launch.
Checked with `tools/test_extras.py`, `tools/test_hangar.py`, `tools/test_scouts.py` and `tools/test_zoc.py`.

- **Airfield ring** (`airfield_ring`, default off), hook `$00E700`: an aircraft beside an airfield of its own
  army or an ally gets fuel and ammunition, no repair (result 2 of `$00E686`). Only for the callers "supply"
  (`$00E39E`) and "supply all" (`$0115D8`, also the computer's); weapon change, evolution and refit ask at the
  same place and keep the game's rule. Hook `$008AD2` (end of the army's turn, `$00899A`): an aircraft without fuel does not crash
  there either; the fuel for staying in the air (half the movement, `$008A72`) is still paid.
- **Allies:** army record `$FFC800 + $20·n`, byte `+$B`: bit m set = army m is no enemy of n (own bit included).
- **Supply at the start of the turn** (`turn_supply`, default off), hook `$008674` after a turn screen (`$0093FC`):
  the loop of the game's "supply all" (`$01159C`) for the player's army, without its tour of the map. Same
  conditions, prices and repairs (`$00E686`, `$00E3C2`), once per unit and turn (`+4` bit 6). Not after a load.
- **Automation key**, from the map loop `$008828`: calls `$011428`, the row 开始 of the game's menu. Army byte
  `+$18`: bit 0 march, 1 supply, 2 capture, 3 fourth item; none set = a message.
- **Quick march** (always on), hook `$00A8A0`: Move, then A on a hex out of range opens "March / Cancel". March
  stores the goal like the game's own march: unit `+$10` bit 4, goal 64·Y + X in the low 12 bits of `+$10/+$11`.
  Whether the goal can be reached is asked with the march's own flood (`$0193E2`, limit = the unit's fuel);
  `$FF4000`-`$FF7FFF` is put back afterwards, so Cancel returns to the same choice.
- **Hangar** (`hangar`, default off; needs the 3 MiB image): the last row of the unit's command menu,
  "格纳", before or after moving, takes the unit off the map and frees its slot, so it does not count against the unit limit. The game's
  own Deploy (`$010502`) sends it out again from the next day on: it costs nothing, needs a free slot, and the
  unit has then acted. Nothing is repaired or refuelled, also not at a map change.
  - **When the row appears:** the hex can produce the unit's kind (`$0101A8`; type byte `+$18` bits 0-1: 0/1
    ground, 2 aircraft, 3 ships), the unit has not acted (`+4` bit 7), carries nothing (bit 5, `+$A`-`+$D`), is
    not carried (bit 4), and fewer than 250 units are stored. Supply (bit 6) does not count as acting. After moving, the new hex
    counts; the row is missing on the hex of a transport the unit could board. An aircraft that has flown pays the least fuel
    of a turn (`$00C9C2`), as with "wait".
  - **Sending out:** the menu of an empty production hex (`$00F76C`) always has the row "出击" (the game's Deploy
    under another word) while the switch is on: `$00F73A` sets its condition bit, `$00F75A` swaps the table. With
    nothing to send, `$010502` shows a message with the reason instead of an empty list.
  - **Hooks:** `$00A7E8` (after moving `$00A90E`) appends the row to `$FFE420`, `$00A7FC` (`$00A922`) stores, `$0105FC` appends the units to the
    game's list `$FFEC00`, `$01051E` moves the chosen one into the first free slot; `$006088` / `$0060EA` (new
    game) and `$00B616` (army beaten) empty the store. These three work with the switch off too, and write
    only when units are stored.
  - **For the list** the stored units are written as unit records to unused ROM space (`$2F8000`), with Y = `$FE`
    like the game's own stored units. Layout of the store: `saving.md`.
  - **Long lists:** the game's list engine has bytes for rows and offsets, its rows at `$FFE420` (14 bytes) run into the
    entries at `$FFEC00`, and `$FFF000` on is its drawing buffer. Above 64 units the list is therefore a window of 64
    entries, sorted by class and type as `$01087E` does, that moves along under the cursor (hooks `$007E56`, `$007E74`):
    only the entries at `$FFEC04` change. It goes round at both ends; left and right turn a page; "No" counts the rows. The game has room for two digits;
    `$010964` writes the third over the frame and puts the frame back when a shorter number follows.
  - **Text:** 16x16 glyphs of its own (from 30000, `$2FA600`, two per word) at the size of the other rows (`ad_words.h`,
    made by `tools/hdpack.py words`); the HD pack has their 4x drawings.
- **Unit limit** (`limit_field_only`, default off): the limit is the army's number of unit records (`+8` of the army
  record), and the campaign keeps units not sent out as records with Y = `$FE`, so they count. With the switch on
  they move to the hangar's store (250 units; more stay in their records and count) when the player's menus count the
  free records (`$0125EE`) and at a map change (`$006988`), and are sent out by the hangar's row "出击". At a map change
  the stored units are refuelled and repaired like the game's own (`$00E3C2`, D0 = 3).
- **Rewards** (`campaign_rewards`, default on), hook `$00B712`, `tools/test_rewards.py`: a campaign map won gives one captured
  unit at full strength, fuel and ammunition, another one for a great victory than for a normal one, none for a draw
  (`s_reward`). It goes to the hangar, unlocked; with `hangar` and `limit_field_only` both off it becomes a unit in the
  game's own store (Y = `$FE`). A message names it when the player gets the next map (`ad_menu_say_reward`).
  - No unit is on offer (`$0280EC` + 4) later than the map's date in the table; the campaign's date is never earlier than
    that. Nearly all fight on the enemy's side on their map. Maps 0-3, 5, 12 and 42 give nothing.
  - Decided when the map is won, so a save from before the rule gets the reward of the map it stands on.
- **Transports and towed anti-tank guns** (`all_transports`, default off), hook `$00FA14`: the game keeps up to four
  types per class at `$FF9E00` and sells the first. The switch lists every type of classes 26 and 29 that is developed
  (`$FFCA00`, two bits per type, 1) and belongs to the nation (`$0280EC + 12·n + 6`, masks `$0099AA`). A class that
  the map or the nation does not have stays away. `$FF9E00`, evolution and the computer's purchases are unchanged.
- **Experience after evolution** (`evolve_keeps_experience`, default off), hook `$00F06E`: the game asks for 250 and
  clears it; with the switch infantry (class 36) keeps 200, every other unit 150. Also for the computer's units.
  A refit shares the routine and restores the unit's own experience afterwards, as before.
- **Vehicles of units** (`unit_vehicles`, default off), `tools/test_vehicles.py`: infantry (633-670) and towed guns
  (575-618, 685) buy a vehicle (560-570) where the hex produces ground units, row "载具"; it takes no unit slot.
  "上车" / "下车", before or after moving, change the unit's type on the spot and end its turn. Buying does not: as after the
  game's weapon change (`$00E258`) the unit's menu opens again (`$00A638`), also when nothing was bought.
  - **Record:** `+$17` (unused by the game, in its saves): 0 none, 1-11 on foot with vehicle 559 + n, `$80` + n riding
    (n = its own type, `foot_type`). Fuel and ammunition of the other half: 28 spare bits of `+$A`-`+$D`, whose bit 7
    stays set = no passenger. Strength and experience are common. A replaced loss costs the price of both
    halves (`$00E4DC`).
  - **Riding**, the unit is its vehicle for every rule and in battle. No merging, evolution or refit; nobody else can
    board (`$019564`). Mounting and dismounting need terrain the other half can stand on (cost table `$0238FA`).
  - Supply (`$00E50E`) fills the other half free of charge. A map change (`$006930`) and the hangar dismount. With the
    switch off "下车" stays, so that nobody is stuck. The computer does not use vehicles.
  - **Map icon** (`draw_group`): in front and largest is what the unit is at the moment. On foot the head-dress lower left
    (its weapon to the left of it), vehicle and gun behind it; riding the vehicle, the gun behind its rear, a small
    head-dress without weapon upper left. A vehicle nobody rides in has its normal icon.
  - **Getting rid of them:** "Disband" (`$00E7E8`) first asks a unit that owns something: "载具", "火炮" or "全部" (`disband_part`), then the game's
    Cancel / Exec. Nothing is paid back. The unit has not acted, unless it gave up the vehicle it was riding (as "下车").
  - **Vehicle or gun of its own:** only a landing ship (class 39) takes it aboard, as one unit of its present kind (`$019564`); it is put ashore where all
    it owns can stand (`$00C17E`). It only enters hexes that everything it
    owns can enter (`$0193F0`, on foot as well as riding). The cost of a hex stays the one of its present form.
- **Self-propelled guns after moving** (`destroyers_fire_after_moving`, default off), `tools/test_extras.py mobile`: the
  game takes the row "attack" from class 18 (assault guns, tank destroyers) after moving (`$00A8EC`). With the switch it
  stays. The initiative of an attack after moving is at most 1, that of the German infantry of 1939 (634), for them and
  for the near weapons of classes 21-23 and 25. Without moving and when attacked they keep their values. Weapons of range 2 and more stay refused after moving (`$00D436`), so
  21-23 have only those near weapons. Class 19 could always attack and is unchanged. The computer does not use it.
- **Scouts move in several steps** (`scouts_move_on`, default off), `tools/test_scouts.py`: armoured cars (class 13) and aircraft whose
  scouting value (type `+$12`, high four bits) is 5 or more (23 types: 84-90, 109-114, ...; the game has no class of reconnaissance aircraft).
  - "Wait" after a move (`$00C6AC`) with movement and fuel left does not mark the unit as done (`$00C718`): it can be chosen again, also after
    others have moved. Any other command ends its turn. `+$17` of the record, free for these types, is the movement spent; the range (`$00AB12`), the
    march (`$011782`) and the panel (`$00C8E2`) subtract it. Cleared at the end of the turn (`$008A84`) and at a map change.
  - **Zone of control:** the game frees the start hex of a move (`$01940A`), so a second move would slip through a front. A move that ends
    in a zone (bits 3, 7 of `$FF7000`) ends the turn.
  - **Fuel** is the cost of the way. The least fuel of an aircraft in one turn (half the movement) is counted once, for all steps together: when it is
    done (`$00C9C2`, `$00C9E0`) or at the end of the turn (`$008A7A`, not on an airfield).
  - Bit 6 is set after the first step and supply, arms, evolution and refit leave its menu: none of them is possible after a move in the game.
- **Anti-tank guns of infantry** (`infantry_guns`, default off), `tools/test_guns.py`: infantry buys a towed anti-tank
  gun (class 29, developed, of its nation) where the hex produces ground units, row "配炮"; as with a vehicle, buying does not end its turn. Another
  type can be bought later and replaces it. Strength, experience and speed are the infantry's.
  - **Record:** `+$17` bits 4-6 = number of the gun within the nation (`gun_type`), while riding bits 25-27 of the spare
    bits; in the hangar the unused upper bits of the first two ammunition counts.
  - **Weapon:** the game finds weapons through the type, so the gun's weapon number is written into the type table in the
    ROM image while such a unit is dealt with (`gun_ready`), and taken out again (`gun_clear`). It takes the third slot, or
    the second when the load (mortar) uses the third; the fourth only answers attacks. A new load moves it (`$00E240`).
  - **Rules:** no shot after moving (`$00D42A`) and none while riding. Armour (kind 1) is answered with the gun if it can
    hurt it (`$00DE40`), everything else with the strongest weapon, the game's rule. Supply loads the gun; a replaced loss
    costs its price too. A merger keeps vehicle and gun when only one side has them.
  - **Battle picture** (`$014E5C`): the side that fires its gun is drawn as the gun, else as itself. The computer buys none.
  - **Map icon:** `draw_group`, as with a vehicle.
- **Aircraft do not stop units below them** (`air_no_zoc`, default **on**), hooks `$019752`, `$00AD6E`, `tools/test_zoc.py`:
  enemy aircraft (kind 2) have no zone of control against ground units, trains and ships (kinds 0, 1, 3). These also pass
  through the aircraft's hex and cannot end a move there. Aircraft against aircraft, ground against ground and ground
  against aircraft are the game's. Reach, move, march and the computer share the flood `$0193E2`, so they agree.
  - **The game's rule:** `$019710` asks `$00DD7E` for each enemy whether it can hurt the unit about to move (weapons of
    range 1 with ammunition, weather); if so, its hex and the six around it can be entered but not left: bit 3 of `$FF7000`,
    or bit 7 when the enemy is hidden (unit `+$10` bit 7). An enemy that cannot hurt the unit has no zone and
    its hex can be crossed; the port gives aircraft this answer. In bad weather (`$FFCDAA` not 0) the game does so itself
    (`$00DE4A`).
  - **No move ends on an enemy:** `$019654` clears bits 0 and 6 of a visible enemy's hex after the flood.
  - **Fog:** the flood ignores bit 7 and `$0196E0` leaves bit 6 on a hidden enemy's hex, so the reach shows neither. The move
    (`$00AB34`) stops at the first hex with bit 7, and the strongest hidden enemy beside it attacks (`$00AD0C`-`$00AD80`);
    aircraft are left out of both. A move onto a hidden aircraft's hex ends one hex before it with the game's message
    (`$00D176`), without a battle.
  - The unit record has no state "landed": an aircraft on an airfield or in a town is treated like any other.

## Video recording (`recomp/game/ad_record.c`)

With `AD_REC` set (0 = wait) L3 starts and stops (`AD_REC=1 tools/run.sh` starts with the first HD frame, for tests); needs
the HD frame on and ffmpeg (encoder `h264_videotoolbox` on the Mac, `libx264` on Windows,
`AD_REC_CODEC=…` chooses another); stops by itself after 10 minutes. Files in `build/video/` (not in
the repo); in the Mac app and the Windows release (`GENESIS_USER_DIR` set) in `video/` of the
data folder.

Each frame goes to ffmpeg's pipe as one packed write (5.7 MB at 1592x896, the pipe
unbuffered). Row by row through the C runtime's 4 KiB buffer it was ~1400 pipe writes per
frame, and on Windows the game ran at ~32 fps while recording; now 900 frames take 18.0 s
recording, 17.8 s without (Ryzen 7600X3D; `libx264 -preset veryfast` alone encodes this frame
size at ~600 fps). **Hypothesis** (not tried): without ffmpeg a start ends at once with
"[REC] ffmpeg stopped accepting frames".

- `rec-<time>.mp4` – the HD frame (1592x896 with the 16:9 margins, else 1280x896), only
  presented frames, ~225 MB/min;
- `.csv` – per video frame: `$CD14`–`$CD21`, cursor object x, what the zoomed map used for
  that frame, pad, view used for the sprites, number of the game's frame;
- `.bin` – per video frame `$1BC0` bytes: units `$FFB000` `$1800`, sprite table `$280` (only
  while the zoomed map is active), `$FFCD00` `$100`, `$FFD1C0` `$40`.

Video frame n is csv line n+2 and bin record n, so a bug seen in the video can be read off
exactly.

## Controller layout (Xbox pad)

| Xbox | Genesis | Runner default |
|---|---|---|
| A | B | B |
| X | **A** | C |
| B | **C** | A |
| Y | X (6-button only) | X |

X and B are swapped against the runner default. The runner reads the bindings from
`settings.ini` next to `ADRecomp` (`runner/app_config.c`, section `[input.p1]`,
`pad.<Genesis> = button:<SDL number>`). Project file `recomp/game/settings.ini`;
`tools/build.sh` copies it into the build folder only when none is there, and `--clean` keeps
it, so a layout changed in the launcher or in-game menu stays. Deleting the `pad.` lines in
`build/recomp-<variant>/settings.ini` restores the runner default.

## Fast-forward (patch 0004)

- Every game frame is still computed; only every n-th is displayed. Frame pacing keeps 60
  displayed frames/s, so the game runs n times as fast.
- Sound plays at normal speed (patch 0020): Z80, YM timers and mixer stand still (`g_sound_hold`) in all frames
  but one per 1/60 s of real time.
- Normal speed while a held direction moves the map cursor, a list's cursor or the overview map (`cursor_moves` in
  `ad_spec.c`): the game repeats a direction every 4 (map) or 6 (lists) of its own frames. Not with the right trigger.
- Dead zone ~6 % of trigger travel. Maximum 128× (8× is too slow for the computer's thinking
  late in a game); `GENESIS_FF_MAX=16 tools/run.sh` lowers it. The real limit is CPU power.
- No effect in netplay and with `--measure-runtime`.
- The turbo (Tab/Back) is limited by VSync and hardly faster than normal; fast-forward avoids
  that by skipping frames.

## Automatic fast-forward during enemy turns (patch 0005 + `ad_spec.c`)

On by default: enemy turns run at 128×, battle animations at normal speed. System menu →
System: "Fast enemy turn" ON/OFF switches it, "Enemy battles" sets the speed of the battle
animations during the computer's turn – 1x, 2x, 4x or MAX (= the fast-forward factor); the
player's own battles stay at normal speed. Above 1× there is no sound (patch 0004), so faster
enemy battles run silent. Both choices are kept in `ad-port.ini` (`fast_enemy_turn = on|off`,
`enemy_battles = 1x|2x|4x|max`, `menu.md`). A lower speed takes effect at once, a higher one
after it has been asked for 8 V-ints in a row (the battle state leaves its values for single
frames, `frame.md`). `AD_AUTO_FF=0` switches it off for one launch without touching the stored
choice, `AD_AUTO_FF=32` selects 32×; `AD_FF_LOG=1` logs every change of speed. The right
trigger still works (the faster of the two wins). Off while the system menu is open
(`saving.md`). Detection: `phases.md`.

### Thinking (patch 0023)

Fast-forward only runs more frames; each has its fixed cost and the console's 7.6 MHz of work, 60,000-70,000
frames for a turn with 250 units. At the highest turn speed the 68000 therefore does 64 frames' work in one
(`ad_cpu_divisor`) while the computer thinks, not in battles or the system menu. `AD_THINK_X=1` keeps the
console's clock, 256 was no faster. The log has a line "Computer's turn: … s thinking" for each turn.

- The computer's rules are the same; a few moves differ, as many as when the turn is ended at another moment
  (random numbers hang on the time). Checked with `tools/test_thinking.py`.
- A/B/C in the computer's turn opens the system menu and so stops the fast-forward.
- What is left is mostly path finding (`$019894`, `$0198E4`, `$019420`, `$01F78C`).

## Mouse (`recomp/game/ad_mouse.c`)

On by default; `AD_MOUSE=0` switches it off for one launch. Works only while the game window has
the keyboard focus; the keyboard and pad keep working, a real d-pad press cancels a mouse target.

| Input | Map (`$0086BE` loop) | Lists (`$007D64` engine) | Other screens |
|---|---|---|---|
| move | the cursor follows the hex under the mouse | the row under the mouse is selected | – |
| left click | cursor to the hex, then A | the row, then A (beside the rows: nothing) | A |
| right click | B | B | B |
| middle click | C (map menu) | C | C |
| wheel | – | one row up / down | – |

**Two units merge** (`$00EC28`): a click left or right of the middle moves one vehicle to that side, a click on the panel below (from line
168) is A; a line of text says so. Before, any click was A and ended the turn of both units with nothing moved. `tools/test_merge.py` goes
through it with the mouse, the pad and real key messages.

**Input method:** the window has none (patch 0026). With a Chinese one switched on, SDL got only Esc of Z X C J Enter Esc.

How (no 68000 code changed, no framework patch): both direction tables map the d-pad value 3
(up + down, impossible on a pad) to `rts` (`$008958`, `$007F2C`). A mouse request turns the held
d-pad value into 3 at `$008828` / `$007E56`, and at `$00883E` / `$007E74` the moved cursor
(d1/d2) is replaced by the target before the game stores it – its bounds check, cursor sprite,
status bar, view scroll and list redraw run as for a pad. A target outside the 12 x 10 view is
held at the view's edge, where the scroll routines (`$915E` …, `map.md`) move the view, and the
next pass goes on. Buttons are OR-ed into `$FF0140` (held, 4 V-ints) and `$FF0141` (newly
pressed, first V-int) at `$005222`, right after the V-int's joypad read `$0050F0`.

Screen → hex: the renderer's logical canvas is 224 lines high, 320 px plus both margins wide;
in the game's view map = screen + (24·`$CD20` − 10, 16·`$CD21` − 8) + 8·fine scroll, in the
zoomed map `ad_mapzoom_screen_to_map`; hex (X, Y) covers map x 24X (+12 on odd Y) … +24,
y 16Y … +16. The cursor reaches X `$CC20` … `$CC22`−1, Y `$CC21` … `$CC23`−1.

**Choosing a unit on the map** (target of an attack, partner of a merger) is a list too, but its window
shows one row at a time (`$CD37` = 1) and the map cursor jumps to that unit. Its records draw with
`$00D5D8`; the text pointer leads to an entry with the unit's record at +4. The mouse finds the row whose
unit stands on the hex under it and steps there with up / down; a click then presses A. A click on a hex
without a candidate does nothing. `tools/test_mouse_target.py`.

List rows: record bytes 0/1 = tile offset from the first visible record, origin `$CD34`/`$CD35`;
plane A at screen (0, 0), or with `$CD35` bit 7 the window buffer `$FFE200`, shown as object
`$FFD140` (+`$10` x, +`$14` y, screen + 128; `$00F78E`), moved sideways like the other menu
sprites in the zoomed map. Checked (jp build, real mouse through Win32, cursor RAM read back):
hover on five hexes, title menu rows, unit command menu rows, wheel, right click, and a unit
moved by clicks alone (select, Move, destination). Not checked yet: the zoomed HD map, battles,
campaign briefings.
