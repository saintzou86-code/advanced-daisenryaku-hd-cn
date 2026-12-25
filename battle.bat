@echo off
cd /d "%~dp0"
python tools\battle.py
if errorlevel 1 pause
