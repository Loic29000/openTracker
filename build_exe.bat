@echo off
REM Builds openTracker (requires: pip install -r requirements-dev.txt)
REM   dist\openTracker\openTracker.exe: HUD + dashboard + analysis, no console, with icon
cd /d "%~dp0"
set PYI=pyinstaller
if exist ".venv\Scripts\pyinstaller.exe" set PYI=.venv\Scripts\pyinstaller.exe
REM Qt WebEngine is large: a folder starts much faster than a single exe
%PYI% --noconfirm --onedir --windowed --name openTracker --icon opentracker\assets\opentracker.ico ^
  --add-data "opentracker\web\static;opentracker\web\static" --add-data "opentracker\assets;opentracker\assets" ^
  --add-data "opentracker\locales;opentracker\locales" ^
  opentracker\__main__.py || exit /b 1
REM Older builds (when the project was called Fleur): removed to avoid confusion
if exist "dist\Fleur.exe" del /q "dist\Fleur.exe"
if exist "dist\FleurAnalyse" rmdir /s /q "dist\FleurAnalyse"
if exist "dist\Fleur" rmdir /s /q "dist\Fleur"
echo.
echo Program: dist\openTracker\openTracker.exe
