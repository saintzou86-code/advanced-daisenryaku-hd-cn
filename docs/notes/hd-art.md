# Full-colour HD art (map, battles, strategic map) and Chinese names

`recomp/game/ad_hd.c` lays full-colour art over the finished HD rows (framework patch
`0016-hd-full-colour-row-and-text-hooks`). It reads the game's RAM, ROM and VRAM and writes
pixels only; rules, AI and results stay the game's. **F10** (changeable, Esc menu) switches the art (`hd_art` in
`ad-port.ini`), **F9** steps near map -> far map -> the game's own map (`hd_zoom`, `hd_map`).

## What has art

| Part | Covered | Otherwise |
|---|---|---|
| terrain | all 69 codes in all 6 seasons / weathers (`ad_ground.c`) | – |
| units | see "Units" | the game's tiles / sprites |
| battle backdrops | every kind of terrain, left and right half by the two units' terrain, with season and weather; the sea calm, rough or frozen | – (units without art stand as original sprites on an HD ground) |


## Data

- Art file `build/hd/art.bin`, made by `tools/hd/build_art.py` (needs Pillow and NumPy) from
  `art/hd/*.png` and `tools/hd/vehicles.py`. No ROM data in it. Path: `AD_HD_ART`, else
  `art.bin` next to the HD pack.
- Format: `tools/hd/pack.py`. Vehicles' pictures are packed without loss (clear pixels and what equals step 0 of the track are left
  out) and unpacked when first asked for: 402 MB became 239.
- Terrain: "Terrain" below. Fog and movement range: `$FF7000` bit 6 per hex.
- Battle objects (`$FFD100` / `$FFD380`, `$40` bytes): +0 handler, +4 word = rank (bits 0-1) and
  frame (from bit 2), +`$10` x + 128 (16.16), +`$14` y + 128 = foot line. Handlers seen in recorded
  battles: `$017018` / `$016C78` driving in, `$016C16` halting, `$017564` waiting, `$0168B6`-`$01692E`
  tank explosion, `$016AC2` / `$016AD6` a rider falls. A unit is gone when no sprite stands on its
  object any more (sprite table).

## Style (`tools/hd/style*.py`)

`build_art.py --sea` renews only ships, sea and smoke in a finished file.
`build_art.py` makes the pictures and hands them to `style.apply`; `--legacy` leaves that out.
`try_style.py --parts ... --out FILE` applies single parts to an art file that exists. The rules are at the top of `style.py`.

- **Map icons** (`style_icons.py`): real paint from the unit's battle picture in the outline of its icon, a faint dark rim, German
  ground vehicles in panzer grey, head-dress in its nation's tones. The program multiplies them with the army's scheme
  (`s_army_tint` = `style.SCHEME`; 256 = unchanged): blue-grey, red-brown, dark green, sand. What every nation may own
  (`style.COMMON`: supply and engineer vehicles, howitzers, ...) has a grey icon and a stronger tint of its own (`icon_tint`), so it
  looks like the other vehicles of its army. Aircraft of the red army get half the red (`style.RED_AIR`).
- **Battle units** (`style_battle.py`): historical paint, need not match the map. Every detail stays, only the broad light and
  its hue change. Covenanter (437) and Matilda I (448) are khaki green: neither fought in the desert.
- **Map terrain** (`style_map.py`): calmer, warm light and cold shade; hex lines, flags and puddles in `ad_ground.c`.
- **Backdrops** (`style_fields.py`): plain, forest, rough and road have versions `_1` to `_3`; `backdrop` picks one by the
  defender's hex, so a place always looks the same. The sky is equal in all of them. The mountains keep the painted rock
  (`art/hd/mountain.png`): rock computed from flat faces fell out of the style.
- **Vehicles in the field's perspective:** 180 armoured vehicles have battle pictures seen by the field's camera (16 degrees from
  above in front, 5 in the last rank), one for each side (`u`, `l`: light from the upper left on both), four steps of the track. They
  are solids of our own, built after measures of the real shape, wearing the side paintings. Vehicles without a reference, trucks and
  towed guns keep the side view.
- **Crews** (`crew.py`, `ad_crew.h`, `draw_crew` in `ad_hd.c`): three men at each of the 45 towed guns, as in the original. The men are the painted
  infantry taken apart at the joints and laid anew, rifle out, round in; 7 uniforms, 4 poses, by the army that uses the gun, so captured guns
  have the captor's men. The loader's round is gone for 80 V-ints after a shot; when the gun is hit its men fall. `AD_CREW=0` leaves them out.
- **Fire and smoke** (`blasts.py`, `ad_fx.c`): small fluid simulations (heat, fuel, soot, dust; light of a glowing black body in lit smoke), run once
  (needs SciPy) and kept as sheets in `art/hd/fx`: tank, aircraft, earth thrown up, bomb, muzzle, a jet of burning oil. A frame shows the step
  `s_step` of its simulation. Size and time follow the original's bursts (7 stages, 25 V-ints); the smoke stays a little longer and moves with the
  camera. Flash, splinters and light on the ground are drawn. What is destroyed fades behind the fire; men sink down where they are.
- **Bodies in flight** (`ordnance.py`, `ad_fx_body`): bombs by nation and weight, rockets, shells, torpedo, V-2 at the scale of the units (23.5 pixels a
  metre in front). Shells are tracers; `recoil`: the game moves a firing unit by one pixel for one V-int, here it is thrown back for 20.
- **Distant fights**: the game scrolls both planes by 7 pixels a V-int for two screens while the rounds fly (hscroll table, one entry for eight
  lines). `rush_row` does it with the ground, laid down mirrored every other time and blurred by its speed; beyond the ground's edge a sixth of it.
  Sprites that leave at the right come round at the left: `draw_hits` leaves out what is off the field. `tools/test_effects.py`.
- **Effects follow weapon and unit** (`read_arm`, `ground_burst` in `ad_hd.c`; `ad_weapons.h`): during a battle `$CD82` / `$CD8E` point to the
  attacker's and the defender's weapon in the table `$030D96`; its first byte is the number of its name, from which the bore or the bomb's
  weight follows, byte 1 its class. Flash, kick, size of the shell, bursts and misses grow with them; bullets and cannon kick up spurts
  (`ad_fx_strikes`), aircraft strafe in two lines a machine (`ad_fx_run`); a gun has no fuel, a truck has; men are only thrown down by bullets.
- **Flame-throwers**: the game's flames cross from row to row, so each tank gets a jet of its own (`start_jets`), an arc after photographs of the
  Flammpanzer III; the first tank of a row reaches over to the last enemy, the last tank burns the nearest.
- **Ground of a distant fight** (`s_split`): 1 a gun on the shore at a ship, water all the way; 2 the shooter's ground at first, the target's from
  half way (`s_home`, `s_back` between them, `s_beyond`). A flak tower or a train as target comes into sight late: `read_whole` knows it by its tiles.
- **Worn** (`worn.py`, the last step of `build_art.py`; `--plain` leaves it out for tools that put more pictures in first): vehicles, guns and
  trains get dirt, chips and rust that stay in place through all poses, aircraft depth by size and haze, scenes 15 % less colour.
- **"地图细节"** (`calm` in `ad_ground.c`, setting `map_detail`): low, the standard, works out calmer versions of the ground's pictures when they
  are loaded and gives the units on the map 12 % more light. `tools/test_detail.py`.
- **Turrets on the map** (`turrets.py`): 25 icons whose painting has the turret in a wrong place get it moved or scaled; the others are
  as painted.
- **Turrets** stand where scale side views have them, in parts of the hull's length: Tiger I (369)
  <https://commons.wikimedia.org/wiki/File:Tiger_Side_View_Left.png>, Tiger II (370), Panther (365), Panzer III E and G
  (352, 353), Panzer IV E (359), IS-2 (403), T-34/85 (395), S35 (423), B1 (426), H35 (346). Tanks without such a view
  were only looked at.

## Units

- **Pictures:** sheets in `art/hd/units` (`tools/hd/units.py`: what stands on them, in reading order, with
  the length in metres), `tools/hd/drawn*.py` (drawn in code; `*-preview.png` shows them), men as pose sheets
  `inf-*`. All 690 units have a picture; variants of a type share one. A unit has art when `icon<n>_4` and `u<n>_r0_0` (men: `_8`) are in the art file.
- The code-drawn pictures are kept in `build/hd/drawn` until a drawing module changes; `units.py` draws the
  modules in parallel processes and starts again when somebody edits one meanwhile.
- `battle.hd_units()` lists what is in the art file. The 176 units of the first ten maps (on the map at the
  start, or to be produced until 30 days after the scenario's date) are complete.
- **Kind** (`unit_kind`) comes from the class in the type table `$02B1F2` + 22: aircraft fly 26 px above their
  object, vehicles and guns stand, men march, 656 and 669 ride, ships / trains / 632 / the flak tower are *whole* units: the game
  shows one picture for all ten objects, so `draw_whole` draws one (ships: "Ships" below).
- Aircraft (and the V-1) against aircraft: the game shows sky only (`bg_sky`).
- Sizes: vehicles and guns to scale (28 px per metre), guns under 4.5 m enlarged because the men are larger than
  life; big pieces and forts have fixed widths (`WHOLE`, `FORTS` in `build_art.py`).
- Map icons of vehicles go by the hull (`units.for_map`): 40 px + 5.6 px per metre, so a King Tiger is larger than a
  Sherman and a small tank stays readable; guns beyond the hull are drawn at less than half their length. A few reach
  over the hex (at most 106 px). Head-dress is 60 px wide and so about as high as a Panzer IV; `armed_icon` in `ad_hd.c`
  knows an icon with a weapon by its width.
- Map icons of aircraft (`units.air_icon`): 34.5 px * cube root of the length in metres, times (.195 / f) ^ .6 where the
  picture is fuller than f = .195 (f = painted area / width^2). By length alone a P.11 or an I-16 still looks larger than a
  Bf 109. With the rim (6 px): P.11 61 px, Bf 109E 77, Bf 110 85, He 111 95, B-17 105, B-29 115, a Panzer III 78. The length is
  that of the battle picture, guns included; 144 types compared with published lengths, from memory: within 9 %, which
  is 3 % of the icon. Me 163C and Me 263 share a shorter one's picture and have their own length (`LENGTH`).
- The Buffalo (682) is not in `build_art.AIRCRAFT`: its battle picture is scaled like a vehicle's (227 px wide, by the
  rule for aircraft it would be 185).
- **Nothing of the original may show through:** `ad_hd_hides_sprite` logs "original sprite" when both sides have
  art; `tools/sweep_battles.py` fights with every class and lists these lines.
- 636, 638, 640 use the painting of 634. 59, 60, 126, 171 share a picture with another air force and
  carry its markings.
- **Unverified:** some units (e.g. 522, 546, 527, 524, 478, 479, 498, 623) are drawn without a side view; not every unit was compared with photographs.

### Ships (`tools/hd/ships.py`, `render3d.py`, `recomp/game/ad_sea.c`)

The type table has nine, the same for every nation: 671 destroyer, 672 light cruiser, 673 heavy cruiser, 674 battleship, 675 battle
cruiser, 676 carrier, 677 landing ship, 678 supply ship, 679 submarine.

**What the game does** (RAM and sprites of 24 kinds of battle, `tools/sea_sheets.py`):
- Each is one picture from the bow quarter, the bow away from the enemy, mirrored for the other side. The ten objects are places on it:
  shots start and strike there; small ships use the first five, the rest lie at the upper edge. +4 of the first object is the pose: `$FFFF` / 0 turrets ahead and astern, 1 half way, 2 on the enemy
  (`$016DA4` -> `$016DBA` -> `$016E30` -> `$016F2E` -> `$017564`). +7 is the picture: the submarine has `$0D` (bow quarter, gun) and `$0E` (side on, torpedoes and
  depth charges).
- A distant fight (`$FFCDC5` = 1) begins at the firing ship; the camera then follows the shells two screens on: both sides' objects
  move by 640 pixels, and x modulo 320 is a ship's place at rest.
- A shot's object (+0, while +8 = `$0D`): `$0165B8` shell, `$01656A` tracer, `$0164DE` torpedo falling, `$01653A` torpedo running, `$016444` / `$01644A` thrown in a curve,
  `$0168B6` to `$01692E` in steps of `$14` the seven stages of a burst, `$0167D8` water thrown up (+7: 4 a torpedo at the hull, `$3D` beside the ship).
- Slots 0-19 of the shots are the attacker's, 20-31 the defender's (24 battles). A big ship fires ten rounds at a small one's five places: the rest fly to
  unused objects at the upper edge, some backwards, and burst there. The HD picture leaves those out.
- No ship sinks on screen: the loss is entered when the picture is already dark.
- With `$FFCDAA` = 3 or 5 no ship can begin an attack; those pictures appear only when both are written with the last key.

**The pictures:** solids built in code after a class each (674 Bismarck, 675 Scharnhorst, 673 Admiral Graf Spee, 672 Dido, 671 a destroyer with two funnels, 676 a
fleet carrier with its island to starboard, 677 a tank landing ship, 678 an armed liner, 679 a boat of about 750 t), hulls at about four fifths of their length,
everything 1.14 times higher than to scale. No photo or drawing was traced and no image model used. `render3d.py` draws them with a z-buffer, one sun with a shadow map
and dark corners, three times too large; paint, seams, rust and windows are functions of the place on the ship. All ships share one camera with the sea
(`HORIZON` = row 330).
- Every ship is drawn for both sides, because the light always comes from the upper left, and in the three poses.
- `ship<n>_<side>` in the art file (`ship679t_` = side on) is no picture but a packed block (`blob`, `pack`): runs of pixels of the pose at rest, what differs in the
  other two, reflection with shadow and foam at half size, the camera, and places on the field: muzzles, flak, tubes, funnels, water line, where hits
  show, the lowest dry row of every column. `ad_sea_ship` unpacks it at the start of a battle. `u<n>_r0_0` is a small copy that says the unit has art.
- They are drawn after `style.apply` and are not styled again. The map icons are the painted ones of `ships1` / `ships3` as before.
- **At run time** (`ad_sea.c`): the hull rises with the swell behind a fixed water line; foam is a pattern in metres that runs aft; each round
  leaves a barrel of its own (`ship_gun`); a shot flies straight from there to the place its object will strike (`aim`); bursts, water and
  what goes on burning start when the shot's object changes (`sea_hits`).

### Raised barrels (`tools/hd/raised.py`, `raised` and `mouth` in `ad_hd.c`)

Before a distant shot (`$FFCDC5` = 1) the game raises the barrel by about 9 and then 18 degrees. `$0170BA` ->
`$0170E6` -> `$0170FA` -> `$016C16` -> `$017564`: animation frame 0 of the object for 90 V-ints, 1 for 10, 2 for 50, then
the shot; frame 2 stays to the end (RAM traces of 520, 548, 594, 595, 610, 624).
- **Who:** `$087254` + 14 * word, word = type table `$02B1F2` + 34 * unit + `$14`: three pairs (first picture, number of
  pictures) from +2 for near fights, three from +8 for distant ones. Three distant pictures: 520, 521, 523, 525-530, 548,
  554-559, 594-607, 610-618, 620, 622-624. All of them have raised pictures but 622: its barrels are stubs
  foreshortened inside the embrasures. The railway guns 630-632 are laid by code of their own ($016D52 -> $016D68 ->
  $016D7E): +4 of the object is 1 for 90 V-ints, 2 for 10, then 3 (`laid_whole`; the original shows the barrel level, half, raised).
- In a distant fight the firing side stands on the right, the computer's too; the target never fires back. Distant flak only
  aims at aircraft, 620 and 624 only at ships.
- **Pictures:** `u<n>_r<rank>_4` half raised, `_5` raised. No rotation at run time. Guns drawn in code are drawn again with
  `vehicles.LAY` (degrees, canvas above), painted ones are cut along a polygon (`PAINTED`). All poses have the resting
  picture's width and lower edge, only the top grows; what stands still has the same pixels. Resting barrels lie low
  so that the raise shows.
- `place` takes contact shadow and grass from the resting height. The flash starts at the mouth, found as the foremost
  pixels the resting picture leaves empty.
- **Flak in near fights with aircraft** (`aims_up` in `ad_hd.c`): the original has a second picture for 535-547, 549-553 and 684 with the guns
  up, from the first moment on; HD shows `_5` (and `l<n>_r<rank>_5` on the left), the running gear below it from the driving picture
  (`rolling`). 548 and 612 stay level there in the original and are raised too. The Moebelwagen 538 lets its sides down. Against ground targets
  the barrels lie level; the flash sits at the mouth both ways (level: what the picture with raised guns has not). The map icons of 542, 543, 546
  and 547 keep their guns up (`raised.ICON`).
- Towed guns of infantry are anti-tank guns: none raises its barrel.
- **Open compartments** (44 vehicles, among them all open self-propelled guns): floor, inner walls and the gun's mount are seen; no lid.
- `tools/test_raise.py` checks poses and flash in real battles.

## Terrain (`recomp/game/ad_ground.c`)

Painted per 64x64 map pixel chunk from `$FFA000`, repainted where it changes or the season does.
- **Kind and state:** table `$02AB3A` has 6 pairs (class, name) per code, one per `$FFCDAB`. The first name
  gives the kind (`ad_ground_name`, 99 names at `$02AE76`), the current one mud, snow or ice: 0 dry, 1-2
  mud, 3-5 snow, from 5 on also frozen sea. Towns, rivers and the like keep their name and lie in
  the season's ground.
- **Joins:** six directions in the ROM's order (`s_dir`). Roads, rails and rivers run from the centre to
  the edges they share. A bridge follows the rule of `$012EDA` step 5 (`bridge_axis`).
- Objects are pictures of the art file: painted ones from `art/hd`, the rest from `tools/hd/places.py`;
  `_s` = under snow, made by `places.snowy`.
- `tools/show_terrain.py --out DIR` draws a test map with every kind in all seasons.

## Strategic map (`overview_up` in `ad_hd.c`, `ad_ground_overview` in `ad_ground.c`)

The small map of the enemy's turn. The game draws a bitmap of 34 x 24 tiles on plane B (tile `$081` on,
column by column); hex (X, Y) is 4 x 3 pixels at (8 + 4X, 8 + 3Y), odd rows 2 px to the right. The art shows
the painted terrain reduced, neutral countries dark (black in the game), towns in their owner's colour.
It is used only when the bitmap agrees with `$FFA000` hex by hex, so other screens stay untouched.

## Battle backdrops (`tools/hd/grounds.py`, `dress` in `ad_hd.c`)

- Painted with the forest picture (`bg-forest.png`) as the only style reference: city, capital, airfield, port, river,
  fort, swamp, bocage. Built from their parts: rough, desert, road, autobahn, rails, bridges, sea,
  mountains. Buildings must grow out of the ground; a town pasted onto the meadow does not look right.
- The game lets units stand from line 88 on: the open ground's far edge has to lie at about HD row 340-400.
- Alpha of a backdrop = what the pixel is (255 sky, 254 far things, 253 ground, 252 water). `dress` lays
  mud, snow, ice and the weather's light over it once, at the start of a battle. Mud (`muddy`) begins in patches on the
  meadow behind the open ground, and puddles lie in perspective: a straight line between wet and dry ground looks cut.
- **Sea** (`tools/hd/seas.py`): five lengths of waves as a height field, seen by the ships' camera, mirroring the sky; computed, no painting. `bg_sea` fair,
  `sea_rough` for storm and heavy snow, `sea_ice` for frozen sea, `sea_harbour` under a ship in port: the far shore of the painted port, a quay
  wall, still water. The last three are kept as the rows that differ, three bytes a pixel (`ad_sea_backdrop`). In bad weather `dress` lets the water end in the
  sky's grey. Sea bridges keep the water they had.
- Between a ship and land the game shows a coast: `coast_at` lets the hills run down to a beach with surf. Tanks and guns stand on the land.
- **Smoke, fire, thrown-up water** (`tools/hd/smoke.py`): `puff0-7` are lumps of noise lit from the upper left; the program colours them as powder smoke, black
  smoke or fire. `column0-9` is a plume from rising to falling back.
- `$FFCDAA` is the weather of a battle: 0-1 fair, 2 rain, 3 storm (driving rain in the original; the HD picture has it at sea only), 4 snow, 5 heavy snow; `$FFCDAB` the
  ground as on the map. Seen by writing both before an attack; `$FFCC27` alone changes nothing.

## Shadows: nothing may hover

Light comes from the upper left. `place()` (units) and `settle()` (stones, peaks, trees, towns)
project the sprite's **own outline** to the right and behind it, starting at the contact line. An
ellipse below a sprite shows under its lower edge and makes it hover. Gaps under raised edges are
dark, the lowest rows sink into the ground's own pixels. A sprite made of separate stones is
handled stone by stone. On the map the helmet and the horse's head are symbols: `draw_icon` lays them
over the hex without shadow or grass. All icons are centred on the hex by their picture.

## March of men and riders

The game moves them in steps: 8 pixels (less in the ranks behind) every 8th V-int, standing still in
between (`$016C78`, step at object +`$18`); a round is 3 steps for men, 4 for riders. The port spreads
each step over its 8 V-ints and picks the pose from the way covered; "x changed in this frame" is no
test for moving. The poses are the paintings `cavalry.png` / `infantry.png` as they are,
ordered and laid over each other by the body (`tools/hd/figures.py`). Do not redraw them.

## "E", fades, fog during a battle

- Turn finished: a 6x7 box at (18, 8) of the 24x16 hex, bottom right (overlay `$039A1E`, v = 1).
- Fades: the game lowers the palette colour by colour, red, then green, then blue. CRAM words are
  `0000BBB0GGG0RRR0`. `ad_fade_tables` takes the highest level of each colour (every screen has pure
  white) and applies the same loss to art, panels and side margins.
- In V-int mode 4 the game uses `$FF7000` (fog flags) as a buffer while the map is still fading out:
  the map keeps the flags from before.

## Chinese names and labels (`text_row`, `big_name` in `ad_hd.c`, `tools/hd/hantext.py`)

The 8x8 font has no Chinese, so the ROM shows English names (8 characters, padded with blanks) and Latin labels. The program
reads plane A and the sprites tile by tile: a tile with two colours whose pattern is a glyph of the font (`$03850E`, 169 glyphs)
is that character, wherever the copy of the font lies (the blue rows of the lists have one of their own, `$0106B6`).
- **Names:** 8 cells that equal an English name of `translation/zh/names.toml` are covered with the Chinese one, in the cells'
  ink and paper. The same English name must mean the same in every table; only a scenario may differ (Maginot), told by the
  list's head "SCENARIO".
- **Labels:** `translation/zh/labels.toml`, the longest first, only as whole words. In the battle's panel two characters are
  spread over the field. The INITIATIVE plate has tiles of its own (`$6BA`).
- **Names in 16x16 cells:** `$00B7EA`, `$0021FA`, `$00CD04`, `$00E1A6` draw an 8-byte name field with the 16x16 font, one glyph per
  byte; those runs are found by their glyphs and replaced.
- **Data:** `zh_names`, `zh_labels`, `zh_small` (32 px), `zh_big` (64 px) of the art file; `build_art.py --text` renews them in seconds.
- Stay Latin: type names that are Latin in Chinese too, the letters of the unit classes, X, Y, N, L, R, H, u, titles of the music.

The intro's lettering is art: `intro_scene` draws the title (sprites with tiles `$3B7-$4D0`) and the two magazines of the credits
from `title0-2` / `credit0-1` in Chinese; with the art off (F10) the originals show.

## Units against the ground

The ground is 14 % less colourful and 5 % darker than painted, done once when a chunk is made (`AD_CALM_GROUND`, `ad_ground.h`); units, minimap,
battles and the game's own picture stay as they are. The user chose this from samples. Stronger steps (80/90 %, 70/84 %) make the map grey without
parting the dark blue-grey German units from it any better. Built but off (`AD_UNIT_RIM`): a dark rim of 2 HD pixels (1 in the far view) round every
unit picture (`rim_of`, worked out once per picture) and 8 % more light on the units (`icon_tint`). Also tried: a light halo, the army's colour round
the units or in their hex.

## Speed

`tools/perf_hd.py` prints the time per frame; it has to stay below 16.7 ms. What keeps it there:

- **Rows on several threads** (framework patch 0017, `ad_pool.c`): the rows after the first are kept
  back while the VDP's state stays the same and drawn together. Row, text, sprite and margin hooks may
  only read shared state after line 0. `AD_THREADS=1` turns it off; the pictures are the same
  (`tools/compare_runs.py threads`).
- **Terrain chunks ahead of need:** one takes ~10 ms, so three background threads paint the whole map,
  nearest first. A chunk begun for the map before is thrown away (`s_map_no`).
- **The map scene is kept:** units are drawn again only when the unit records, effects, view or fog
  change; otherwise only the pulsing cursor.
- **One clock:** on a display of about 60 Hz the vblank paces the game; the game's own 59.94 Hz timer on
  top made the two beat. A slower display (29 Hz) gets no vsync, else it slows the game down.

## Quick start

`play-hd.bat 0` (or `AD_START=0`) goes past logos and menus into scenario 0, `campaign` into the
first campaign map (`recomp/game/ad_quick.c`). It walks the game's own menus fast-forwarded, so the
map is set up as by hand. `tools/hd_session.py` uses it by default (`start=`).

## Build and check

`tools/build.ps1`, then `play-hd.bat` (it starts the development build `build/recomp-tr`; packages: `windows.md`). `tools/hd_session.py` runs an isolated copy
without a window. Checked with an input script (the same
buttons at the same frames), art on and off: the whole 64 KiB RAM is identical in every one of 2944
frames including a battle. Presses sent over TCP land on slightly different frames; the game's random
numbers then differ, so such runs cannot be compared.
