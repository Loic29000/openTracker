@echo off
REM Construit openTracker (necessite : pip install -r requirements-dev.txt)
REM   dist\openTracker\openTracker.exe : HUD + tableau de bord + analyse, sans console, avec icone
cd /d "%~dp0"
set PYI=pyinstaller
if exist ".venv\Scripts\pyinstaller.exe" set PYI=.venv\Scripts\pyinstaller.exe
REM Qt WebEngine est volumineux : un dossier demarre bien plus vite qu'un exe unique
%PYI% --noconfirm --onedir --windowed --name openTracker --icon opentracker\assets\opentracker.ico ^
  --add-data "opentracker\web\static;opentracker\web\static" --add-data "opentracker\assets;opentracker\assets" ^
  opentracker\__main__.py || exit /b 1
REM Anciennes versions (projet nomme Fleur) : on les retire pour eviter la confusion
if exist "dist\Fleur.exe" del /q "dist\Fleur.exe"
if exist "dist\FleurAnalyse" rmdir /s /q "dist\FleurAnalyse"
if exist "dist\Fleur" rmdir /s /q "dist\Fleur"
echo.
echo Programme : dist\openTracker\openTracker.exe
