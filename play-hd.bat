@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
if not exist "build\recomp-tr\ADRecomp.exe" (
  echo 尚未编译，正在从日版 ROM 编译（第一次约 15 分钟）……
  powershell -NoProfile -ExecutionPolicy Bypass -File tools\build.ps1 || (pause & exit /b 1)
)
rem  play-hd.bat          normal start
rem  play-hd.bat 0        straight into scenario 0 (0 = first of the list)
rem  play-hd.bat campaign straight into the first campaign map
if not "%~1"=="" set "AD_START=%~1"
rem  until another language is chosen in the game (System menu, System)
set "AD_LANG_DEFAULT=zh"
set "GENESIS_HD_PACK=%~dp0build\hd\pack.bin"
set "GENESIS_HD_MARGIN=39"
set "GENESIS_NO_LAUNCHER=1"
set "AD_HD_ART=%~dp0build\hd\art.bin"
set "GENESIS_USER_DIR=%~dp0build\play"
if not exist "%GENESIS_USER_DIR%" mkdir "%GENESIS_USER_DIR%"
if not exist "%GENESIS_USER_DIR%\settings.ini" copy /y "recomp\game\settings.ini" "%GENESIS_USER_DIR%" >nul
cd /d "%GENESIS_USER_DIR%"
start "" "%~dp0build\recomp-tr\ADRecomp.exe" "%~dp0build\rom\ad-tr.md"
