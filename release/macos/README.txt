Advanced Daisenryaku HD CN for the Mac
======================================

Unofficial, modified version of hexporter's port; not affiliated with him, Matthew Stanley, SEGA or
SystemSoft. Source and issues: https://github.com/saintzou86-code/advanced-daisenryaku-hd-cn

A native port of "Advanced Daisenryaku - Deutsch Dengeki Sakusen" (Sega Mega Drive, 1991) with
HD art and a Chinese translation. Version @VERSION@ (build @BUILD@), Apple silicon, macOS @MIN_MACOS@ or newer.

You need your own ROM
---------------------
The app contains no game data. On the first start it asks for your own dump of the Japanese
cartridge (Japan, Rev A; 1,048,576 bytes, CRC32 E0D5E18A; a plain .md/.bin file, not zipped).
The translation is applied to a copy; your file is not changed.

Start
-----
Move "Advanced Daisenryaku HD CN.app" to Applications and open it. This build is not notarized by
Apple: the first time, right-click the app, choose Open and confirm.

Language
--------
Chinese, English, Deutsch, Français, Español or the original Japanese. The game starts in Chinese.
To change it: System menu → System, last row; that choice is kept.

Keys
----
F9   zoomed-out map          F10  HD text and tiles on/off
Quit: title menu "QUIT GAME", or close the window.
Controller and keyboard layout: settings.ini in the data folder.

Your files
----------
~/Library/Application Support/Advanced Daisenryaku HD CN
    ad-tr.srm       save games (the cartridge's battery memory) - back this up
    settings.ini    controls and display
    run.log         messages of the last start (please attach to bug reports)

Licences
--------
See the files next to this one: LICENSE (PolyForm Noncommercial 1.0.0) with PERMISSIONS.txt,
THIRD-PARTY-LICENSES.md, SDL-LICENSE.txt, FONT-LICENSE.txt and
FONT-LICENSE-NOTO.txt (Nunito Sans, Noto Sans SC, SIL OFL 1.1), NOTICE.txt.
Free, noncommercial use only.
"Advanced Daisenryaku" is a trademark of its owners; this is an unofficial fan project.
