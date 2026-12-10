@echo off
REM Starts the HUD without a console window (everything goes through the tray icon)
cd /d "%~dp0"
set PYW=pythonw
if exist ".venv\Scripts\pythonw.exe" set PYW=.venv\Scripts\pythonw.exe
start "" %PYW% -m opentracker hud
