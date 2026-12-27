# Notices

大战略 非官方高清重制版 (Advanced Daisenryaku HD CN) is an unofficial, modified version of
[advanced-daisenryaku](https://github.com/hexporter/advanced-daisenryaku) by hexporter. The original game is
copyright of SEGA and SystemSoft ("The game" below).

## Licence

Required Notice: Copyright (c) 2026 hexporter (Advanced Daisenryaku port and translation)

Required Notice: Copyright (c) 2026 saintzou (HD art, Simplified Chinese translation, rules)

The code, tools, patches, translations, art and documentation in this repository are licensed under the PolyForm Noncommercial
License 1.0.0 (`LICENSE`; `LICENSE.txt` in a release). Upstream's part is licensed by hexporter, the changes by saintzou (GitHub: saintzou86-code).
Builds of the game may be given away free of charge; selling them or charging for access is not permitted. This does not cover the
components below, which keep their own licences, nor any right in the original game.

Source: <https://github.com/saintzou86-code/advanced-daisenryaku-hd-cn>

## Changes made in this version

Full-colour HD art and its renderer, Simplified Chinese translation (translated and proofread by Claude Opus 5.6 from the Japanese
original) and fonts, the card on the title menu, minimap, mouse, Esc menu, save states, the optional
rules, the music of a military band, framework patches 0016 to 0024, build and packaging on Windows.

## segagenesisrecomp

The port is built with [segagenesisrecomp](https://github.com/mstan/segagenesisrecomp)
(Copyright (c) 2026 Matthew Stanley), PolyForm Noncommercial 1.0.0, with the additional
permissions in its `PERMISSIONS.md` (donations and advertising allowed, the game must stay free).
The framework patches in `recomp/patches/` are changes to it under the same terms.

## Components in a release

The full texts are in the folder `licenses` of the release.

| Component | Copyright | Licence | File |
|---|---|---|---|
| segagenesisrecomp | Matthew Stanley | PolyForm Noncommercial 1.0.0, additional permissions | `segagenesisrecomp-LICENSE.txt`, `segagenesisrecomp-PERMISSIONS.txt`, `THIRD-PARTY-LICENSES.md` |
| SDL 2.28.5 (`SDL2.dll`) | Sam Lantinga | zlib | `SDL2.txt` |
| ymfm | Aaron Giles | BSD-3-Clause | `ymfm.txt` |
| z80 | Nicolas Allemand (superzazu) | MIT | `superzazu-z80.txt` |
| clowncommon | Clownacy | ISC | `clowncommon.txt` |
| minicoro | Eduardo Bart | Unlicense or MIT-0 | `minicoro.txt` |
| LuaCoco (in minicoro) | Mike Pall | MIT | `LuaCoco.txt` |
| xxHash | Yann Collet | BSD-2-Clause | `xxHash.txt` |
| rbengine | retcomm-rbengine contributors | MIT | `rbengine.txt` |
| gba-recomp (audio check, colour core) | Jrickey | MIT or Apache-2.0, used under MIT | `gba-recomp.txt` |
| stb_vorbis | Sean Barrett | public domain or MIT | `stb_vorbis.txt` |

## Typefaces

The program, the ROM patch and the art hold pictures of letters, not the font files.

- **Nunito Sans**, Copyright 2016 The Nunito Sans Project Authors, SIL Open Font License 1.1
  (`tools/hd/fonts/OFL.txt`; in a release `licenses/NunitoSans-OFL.txt`): Latin text.
- **Noto Sans SC**, Copyright 2014-2021 Adobe, with Reserved Font Name 'Source', SIL Open Font License 1.1
  (`art/hd/OFL-NotoSansSC.txt`; in a release `licenses/NotoSansSC-OFL.txt`): Chinese text.

## Music

`music.bin` holds recordings made for this version with the scripts in `tools/music`: the title and the tunes of the seven armies (rights: see "The
game"). The instruments:

- **VSCO 2 Community Edition**, Versilian Studios, CC0 1.0 (`licenses/VSCO2-CE.txt`): brass, reeds, drums.
- **MuseScore_General / FluidR3**, Copyright (c) 2000-2002, 2008 Frank Wen, 2014-17 Michael Cowgill, 2018-19 S. Christian Collins, MIT
  (`licenses/MuseScore_General.txt`): the bagpipe.

## Art

The battle backdrops, the terrain and part of the units and figures were drafted with an image model (OpenAI, through GitHub Copilot),
adjusted by hand many times and processed by the tools in `tools/hd`. The other units are drawn by code (`tools/hd/drawn*.py`), after historical photographs and side
views. None of those photographs or drawings is included.

## The game

*Advanced Daisenryaku: Deutsch Dengeki Sakusen* (アドバンスド大戦略 ドイツ電撃作戦) is a
trademark and copyright of its owners (© SystemSoft 1988, © SEGA 1991). The repository and the releases contain no ROM: players
supply their own dump of the Japanese cartridge, which the release patches on their machine. The program in a release contains a machine
translation of the game's code, and the patch contains changed data of the game; the licences above grant no rights in these.

## Credits

- hexporter – the native port, HD text, 16:9 picture, English, German, French and Spanish translations.
- Matthew Stanley – segagenesisrecomp.
- Nebelwurfer HQ – the 2002 English menu patch, the first English version of the game and a
  reference for the English translation (not included here).
