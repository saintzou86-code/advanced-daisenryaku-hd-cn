@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "PY=%LOCALAPPDATA%\ad-hd-venv\Scripts\python.exe"
if not exist "%PY%" set "PY=python"
if not exist "build\recomp-tr\ADRecomp.exe" (
  echo 尚未编译，请先运行 play-hd.bat
  pause & exit /b 1
)
"%PY%" tools\battle.py --hd
if errorlevel 1 pause
