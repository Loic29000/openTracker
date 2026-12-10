"""Raccourcis Windows (bureau, menu Démarrer) et lancement au démarrage de Windows.

Les raccourcis .lnk sont créés par l'objet COM WScript.Shell via PowerShell,
présent sur tous les Windows récents (aucune dépendance supplémentaire).
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

APP_NAME = "openTracker"
# Raccourcis des anciennes versions (projet nommé « Fleur », puis fusion en une
# seule application) : remplacés automatiquement au lancement
OLD_SHORTCUTS = ("Fleur.lnk", "Fleur HUD.lnk", "Fleur Analyse.lnk")
OLD_AUTOSTART = ("Fleur.lnk", "Fleur HUD.lnk")
LEGACY_MENU = "Fleur"


def _appdata() -> Path:
    return Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")


def start_menu_dir() -> Path:
    return _appdata() / "Microsoft" / "Windows" / "Start Menu" / "Programs" / APP_NAME


def startup_dir() -> Path:
    return _appdata() / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup"


def desktop_dir() -> Path:
    return Path.home() / "Desktop"


def program_path() -> Path:
    """Chemin de openTracker.exe (l'exe en cours, ou dist\\openTracker\\openTracker.exe en développement)."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable)
    return Path(__file__).resolve().parents[1] / "dist" / "openTracker" / "openTracker.exe"


def _ps_quote(text: str) -> str:
    return "'" + str(text).replace("'", "''") + "'"


def make_shortcut(link: Path, target: Path, arguments: str = "", description: str = "",
                  runner=subprocess.run) -> Path:
    link.parent.mkdir(parents=True, exist_ok=True)
    script = (
        "$s = (New-Object -ComObject WScript.Shell).CreateShortcut(" + _ps_quote(link) + "); "
        "$s.TargetPath = " + _ps_quote(target) + "; "
        "$s.Arguments = " + _ps_quote(arguments) + "; "
        "$s.WorkingDirectory = " + _ps_quote(target.parent) + "; "
        "$s.IconLocation = " + _ps_quote(f"{target},0") + "; "
        "$s.Description = " + _ps_quote(description) + "; "
        "$s.Save()"
    )
    runner(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], check=True,
           capture_output=True, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    return link


def create_shortcuts(desktop: bool = True, runner=subprocess.run) -> list[Path]:
    """Raccourci « openTracker » dans le menu Démarrer (et sur le bureau)."""
    target = program_path()
    if not target.is_file():
        raise FileNotFoundError(f"{target} introuvable : construis d'abord openTracker avec build_exe.bat")
    remove_old_shortcuts()
    desc = "openTracker : HUD, tableau de bord et analyse de tes mains Winamax"
    made = [make_shortcut(start_menu_dir() / "openTracker.lnk", target, "", desc, runner)]
    if desktop:
        made.append(make_shortcut(desktop_dir() / "openTracker.lnk", target, "", desc, runner))
    return made


def legacy_menu_dir() -> Path:
    return start_menu_dir().parent / LEGACY_MENU


def remove_old_shortcuts() -> list[Path]:
    removed = []
    for folder in (desktop_dir(), start_menu_dir(), legacy_menu_dir()):
        for name in OLD_SHORTCUTS:
            link = folder / name
            if link.is_file():
                link.unlink()
                removed.append(link)
    try:
        legacy_menu_dir().rmdir()  # seulement s'il est vide
    except OSError:
        pass
    return removed


def _old_autostart_links() -> list[Path]:
    return [startup_dir() / n for n in OLD_AUTOSTART if (startup_dir() / n).is_file()]


def migrate_shortcuts(runner=subprocess.run) -> bool:
    """Remplace les raccourcis des anciennes versions (« Fleur », « Fleur HUD »,
    « Fleur Analyse ») par « openTracker », lancement au démarrage compris."""
    had_desktop = any((desktop_dir() / n).is_file() for n in OLD_SHORTCUTS)
    had_menu = any((folder / n).is_file() for folder in (start_menu_dir(), legacy_menu_dir())
                   for n in OLD_SHORTCUTS)
    old_autostart = _old_autostart_links()
    if not (had_desktop or had_menu or old_autostart) or not program_path().is_file():
        return False
    if had_desktop or had_menu:
        create_shortcuts(desktop=had_desktop, runner=runner)
    if old_autostart:
        for link in old_autostart:
            link.unlink()
        set_autostart(True, runner)
    return True


def autostart_link() -> Path:
    return startup_dir() / "openTracker.lnk"


def autostart_enabled() -> bool:
    return autostart_link().is_file() or bool(_old_autostart_links())


def set_autostart(enabled: bool, runner=subprocess.run) -> bool:
    """Lance (ou non) openTracker à l'ouverture de la session Windows, icône seule."""
    link = autostart_link()
    for old in _old_autostart_links():
        old.unlink(missing_ok=True)
    if not enabled:
        link.unlink(missing_ok=True)
        return False
    target = program_path()
    if not target.is_file():
        raise FileNotFoundError(f"{target} introuvable : construis d'abord openTracker avec build_exe.bat")
    make_shortcut(link, target, "hud --sans-fenetre", "openTracker (HUD de poker)", runner)
    return True
