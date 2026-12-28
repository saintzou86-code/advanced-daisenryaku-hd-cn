# Music by a military band

Evidence: disassembly, the writes to the sound chips (`GENESIS_AUDIO_WRITEDUMP`), recordings of what the program sends to the speakers
(`tools/test_music.py`).

## The game's music

Nine pieces, by command to the driver (`sound.md`); every other screen is silent.

| Command | Piece | Where |
|---|---|---|
| `$81` | title | "Advanced Daisenryaku" over the map of Europe; `$000B8C` writes the command itself |
| `$82` | ending = *Lili Marleen* | epilogue and credits; `$001A4A` writes it itself |
| `$83` `$84` `$85` `$86` `$87` `$89` `$88` | PAX GERMANA, HIGHLAND LADDIE, PAX RUSSIANA, US ARTILLERY MARCH, LA MARSEILLAISE, PAX ITALIANA, GLORIOUS DAY | an army's turn: tune number at `+$A` of its record, table `$00855C`, names `$0236D2`; number 7 = none |
| `$8A` | three notes | only the program at `$0FA000` (out of reach) can send it |

## How the band plays in the game (`ad_music.c`)

- The driver goes on as in the original and decides when a piece begins, ends or starts again. While the band plays, the driver's music
  channels get no key-on and PSG volume 15 (`g_audio_write_filter`, framework patch 0024); the recording is added where the chips' sound is
  finished (`audio_set_extra_source`), before the master volume. Effects, saves, fast-forward and the game's own music switch need nothing else. It runs
  224,000 times a second, so the filter is written with SSE: 0.4 ms a picture instead of 2.3 (0.1.2 and 0.1.3), which had cost a sixth of the
  fast-forward's speed; the samples differ by 1 at most.
- **Whose write is it?** The driver keeps the channel it works on in IX: music `$1C40`-`$1E7F`, effects `$1E80`-`$1F9F`.
- **Volumes:** what music and effects have in common is taken off the finished sound; only the difference goes through the chips (total level of
  the operators that are heard, .75 dB a step; PSG 2 dB). The YM2612 is coarse at small levels: at music 20 beside effects 100 the original
  music falls by about 15 dB instead of 28. The setting's square is the amplitude.
- **Ending:** chips and band together, the chips raised to the band's height; `s_ending` lowers them from 29 s to 33.5 s and brings them back at 50 s.
- **Listening page** (Esc -> 音乐, title menu -> BGM 试听): the game stands still; `machine_run_sound_frame` runs the Z80 alone.
- **To the sound card:** 48 kHz -> 223.7 kHz with a 32-tap windowed sinc with a small high shelf, then the framework's bridge. Against the
  recording: within .3 dB to 12 kHz, 1 dB to 16 kHz. Loudness at 100: 2 dB under the recordings (-16 LUFS), about 10 dB over the chips' music; the
  effects are raised by 6 dB beside the band.
- Settings in `ad-port.ini`: `music` (`band`, `original`), `german_music` (0 PAX GERMANA; 1 and 2 other songs, 3 in turn, if `music.bin` has them), `music_volume`,
  `effect_volume` (0-200; above 100 the gain is v / 100, below its square; peaks are bent above -2 dB, also behind the master volume, patch 0025). Without `music.bin` the original plays.

## How the recordings are made (`tools/music`)

The tunes are not taken by ear: pitch, start, length and loudness of every note come from the writes to the chips.

1. `record.py`: a piece from its first note -> `writes.txt`. **The time of the writes runs about 7 s behind the debug server's
   frame count**: the beginning is the first note after the silence of the stop command (`begin.py`).
   `orig.wav` runs on the clock of the writes (both stop together in a fast-forward), but the piece starts up to 2 s into it: search the
   place over several seconds with the notes of the whole piece. A search too narrow finds another beat and looks like lost sound.
2. `extract.py` -> `notes.json`; `survey.py`: length of a round, parts. `forms.json` holds the results. These files are the game's data and stay
   out of the repository.
3. `<piece>_band.py`: who plays what; `engine.py`: players (several samples of each note, a little apart in time and pitch), drums, room, balance;
   `bank.py`: the samples, their real pitch measured.
4. `loop.py`: opening and rounds that join without a seam, because a round begins with what still rings of the one before. `check2.py` compares
   pitch classes with the original's own sound (.82-.90 against .63-.78 at a wrong place).
5. `build_music.py` -> `build/hd/music.bin` (Ogg Vorbis, 21 MB).

**A `music.bin` may lack pieces** (`--without`): a piece of the game then sounds as in the original, a tune the game does not have gets no row in the
menu. The one made from this repository has the title and the seven armies; the ending stays the cartridge's own.

Samples: VSCO 2 Community Edition (CC0), the bagpipe of MuseScore_General / FluidR3 (MIT).
