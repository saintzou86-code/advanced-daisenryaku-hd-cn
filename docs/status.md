# Status

What the port does as of 25.12.2026. Details are in `notes/` (index: `notes/README.md`).

This is **大战略 非官方高清重制版** (files, folders and the English name: **Advanced Daisenryaku HD CN**), an independently maintained version based on hexporter's advanced-daisenryaku (0.1.2, commit `a27203d`) with its own
name, version (0.1.3), data folder and issues. It does not follow upstream's releases (`../DEVELOPMENT.md`, "Relation to upstream"). Only the Windows version is built and published.

The [HD design principles](../design/hd-design-principles.md) define review criteria for map and battle graphics, not implemented features.
The [battle art skill](../skill/battle-art/SKILL.md) covers vehicle references, composition, lighting and revision checks for HD studies.

## What exists

- **Simplified Chinese** (`translation/zh`): all 16x16 texts, briefings and result texts in the ROM, names and labels of
  the 8x8 font drawn by the program in the HD picture (`translation-rom.md`, "Chinese"; `hd-art.md`). `tools/zh_screens.py` shows every screen.
- **Title card:** a label of our own above the title menu: name, terms, credits, version (`notes/menu.md`, "Title card").
- **One command on Windows:** `tools\build.ps1` makes the ROM, the HD pack, the art file and the program from the Japanese ROM (`windows.md`).
- **Full-colour HD art** (`play-hd.bat`, F10): all terrain, menus, the strategic map and
  battles with every backdrop, all 690 units in one painted style (`notes/hd-art.md`). Sea battles have ships seen from the bow quarter that train
  their turrets, a sea for fair weather, storm and ice, coast and harbour ("Ships" there).
- [Windows battle preview](../tools/README.md#battlepy--standalone-windows-battle-preview):
  all 690 JP unit records, terrain and weather, using scenario 0 for initialization; `battle-hd.bat` is the
  same with the HD art.

- **Native Mac port** (arm64) of Advanced Daisenryaku via segagenesisrecomp, pin `76490c6`
  with patches 0002–0023. Everything is playable: intro, campaign to its endings, standard
  mode, battles, fog of war, saving/loading, music and effects.
- **Fully native in play:** 1666 functions (tr); a play session interprets nothing. The
  interpreter stays on as the safety net; the fold cycle `build.sh → run.sh → fold.sh` picks up
  anything new (`recompiler-runs.md`).
- **ROM variants** jp / en (Nebelwurfer patch) / tr (our translation), identical code; tr is
  generated from jp (`translation-rom.md`). Development happens in tr.
- **English translation complete:** menus, commands, errors, names (8 characters), campaign
  briefings and result texts, intro captions and graphics, epilogue. Not translated: the 大戦略
  logo and the magazine logos.
- **Language switch** (tr): System menu → System → "Language" steps through English, Deutsch,
  Français, Español, 中文 and the original Japanese, at once and without a restart; the choice is kept between
  launches. Until one is chosen, the system language decides (else English)
  (`translation-rom.md`, "Language block").
- **German, French and Spanish translations complete** (`translation/de`, `fr`, `es`, from the
  English): menus, commands, errors, names, intro captions, briefings and result texts,
  epilogue; the Spanish glossary is reviewed by a native reader, German and French are not
  (`translation/glossary-<code>.md` list the choices).
  The tr ROM is 3 MiB for that (`translation-rom.md`, "Layout").
- **HD presentation** (F10): every line rendered again at 4x; all text set with Nunito Sans;
  art pipeline ready, no redrawn art (`hd-graphics.md`).
- **Zoomed-out HD map** (on by default, kept between launches; F9 or System menu → System → "HD map"): half-size
  hexes, own camera, **16:9** frame with the map across the full width (`map.md`).
- **Camouflage frame** in the 16:9 margins of every other screen: the pattern of the country
  in play, in battles the two countries fighting; `AD_FRAME=0` = black margins (`frame.md`).
- **Minimap beside the status bar** (on by default, Esc menu): `frame.md`, "Minimap".
- **Comfort:** fast-forward on the right trigger, automatic fast-forward during enemy turns
  (System menu → System: "Fast enemy turn" on/off, "Enemy battles" 1x/2x/4x/MAX, kept between launches),
  video recording with per-frame data (L3), save converter for emulator saves (`controls.md`,
  `saving.md`).
- **Rules of the port** (Esc menu → 功能开关, in Chinese in every language): switches for supply, a hangar of 250 units, vehicles,
  guns and more. On by default are only the campaign rewards and that aircraft do not stop units on the ground
  (`controls.md`, "Rules of the port"). No settings file is shipped: a new player has the defaults of the code.
- **Saves of other builds:** `tools/srm_convert.py names` replaces the names an older build left in a save (`saving.md`).
- **Campaign extras (tr):** "GREAT <date>" line on the turn screen (last day for a great
  victory); title menu row "CAMPAIGN START 1939" to begin the campaign in a later year with later units
  (kept between launches);
  Record menu row "Restart" begins the map in play again from its start, without a save slot
  (`campaign.md`).
- **Music by a military band** (`music.md`): the game's nine pieces and two German marching songs, played from `build/hd/music.bin` (made by
  `tools/music`), the original sound at any time; page "音乐" of the Esc menu and "BGM TEST" in the title menu to listen; volumes of music and
  effects apart. `tools/test_music.py` measures all of it.
- **Windows port (x64):** MSVC; `tools\build.ps1`, or `tools\win build|run --rom tr` in Git Bash. Plays on Windows 11.
- **Windows package:** `tools\package.ps1` makes `AD-HD-CN-v0.1.3-windows-x64.zip` (211 MB) with the launcher
  `Advanced Daisenryaku HD CN.exe`: messages in Chinese, the ROM patched on the player's PC, data in `%APPDATA%\Advanced Daisenryaku
  HD CN`, first start in Chinese, 16:9 and HD. It checks itself (`windows.md`, "Windows version for players"). Not signed.
- **Mac app:** upstream's scripts under this version's name (`release.md`); not built or tried here.

## Known flaws

- German System settings: "Daten der Feindeinheiten" is followed by a thin stroke in the HD text. The HD drawing of a 16x16 cell is found
  by its 1x picture, and cells that look the same at 1x share one drawing (`hd-graphics.md`).
- Kept as they are in every language: the Esc menu and the port's own menu words are Chinese.

## Not checked

- The package on a second PC, with the download mark and SmartScreen.
- `tools/test_menu.py` with this version (it opens a real window).
- German and French by a native reader (upstream); Chinese by a second reader.

## Next steps and open questions

Tracked as GitHub issues of this repository; what concerns the port itself without our changes belongs to upstream.
