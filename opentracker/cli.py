"""Command line: python -m opentracker [hud|import|stats|analysis|dashboard|leaks|backup|windows|config|install|diagnostic].

The former French command names (analyse, fuites, sauvegarde, installer...) still work.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from opentracker.config import app_dir, config_path, database_path, load_config
from opentracker import diagnostics
from opentracker.db import Database
from opentracker.i18n import _
from opentracker.stats import STAT_BY_KEY, STAT_DEFS, compute_all
from opentracker.watcher import HistoryWatcher, find_history_dirs, find_room_dirs, import_dir


def _history_dirs(cfg: dict, override: list[str] | None) -> list[Path]:
    if override:
        return [Path(p) for p in override]
    if cfg.get("history_dirs"):
        # the folders set by hand, and those of the other rooms found here
        dirs = [Path(p) for p in cfg["history_dirs"]]
        return dirs + [d for d in find_room_dirs() if d not in dirs]
    return find_history_dirs()


def make_watcher(db: Database, dirs: list[Path], diag, cfg: dict) -> HistoryWatcher:
    return HistoryWatcher(db, dirs, diag,
                          formats=cfg.get("game_formats"),
                          include_play_money=cfg.get("include_play_money", False))


def cmd_import(db: Database, dirs: list[Path], cfg: dict | None = None) -> int:
    if not dirs:
        print(_("No hand history folder found. Set it with --history "
                "or in the configuration (history_dirs)."))
        return 1
    diag = diagnostics.get()
    watcher = make_watcher(db, dirs, diag, cfg or {})
    files = watcher.files()
    print(_("Importing {count} file(s) from: {dirs}", count=len(files), dirs=", ".join(map(str, dirs))))
    total = 0
    for i, path in enumerate(files, 1):
        n = len(watcher.read_file(path))
        total += n
        if n:
            print("  " + _("[{i}/{total}] {name}: {count} hand(s)", i=i, total=len(files), name=path.name, count=n))
    print(_("{count} new hand(s) imported. Total in database: {total}", count=total, total=db.hand_count()))
    if diag.problem_count or diag.unknown_patterns:
        print(_("Warning: {errors} unreadable hand(s), {inconsistent} inconsistent hand(s), "
                "{unknown} unrecognised line type(s).\n"
                "Details in {dir} — `python -m opentracker diagnostic` creates a report you can share.",
                errors=diag.parse_errors, inconsistent=diag.inconsistent,
                unknown=len(diag.unknown_patterns), dir=diag.dir))
    return 0


def cmd_stats(db: Database, players: list[str], list_keys: bool,
              seats: int | None = None, bb: float | None = None) -> int:
    if list_keys:
        for s in STAT_DEFS:
            print(f"{s.key:8} {_(s.label):7} {_(s.description)}")
        return 0
    if not players:
        print(_("Most frequent opponents:"))
        for name, n in db.top_players(25):
            print(f"  {name:24} " + _("{count} hands", count=n))
        return 0
    filters = {"max_seats": seats, "bb": bb, "seats_mode": "same" if seats else "all",
               "stakes_mode": "same" if bb else "all"}
    for name, totals in db.totals(players, **filters).items():
        stats = compute_all(totals)
        print(f"\n== {name} ==")
        for key, sv in stats.items():
            sd = STAT_BY_KEY[key]
            sample = "" if sd.kind in ("count", "money", "bb100") else f"  ({int(sv.num)}/{int(sv.den)})"
            print(f"  {_(sd.label):7} {sv.format(sd.kind):>8}{sample}")
    return 0


def cmd_dashboard(db: Database, hero: str | None, open_it: bool) -> int:
    from opentracker.dashboard import write_dashboard
    out = write_dashboard(db, app_dir() / "dashboard.html", hero)
    print(_("Dashboard: {path}", path=out))
    if open_it:
        import webbrowser
        webbrowser.open(out.as_uri())
    return 0


def cmd_leaks(db: Database, hero: str | None) -> int:
    from opentracker.dashboard import main_hero
    from opentracker.leaks import find_leaks
    hero = hero or main_hero(db)
    if not hero:
        print(_("No hand of the hero in the database."))
        return 1
    leaks = find_leaks(db.totals([hero])[hero], db.position_totals(hero))
    print(_("Possible leaks for {hero} (indicative 6-max cash game ranges):", hero=hero))
    for leak in leaks:
        print(f"  [{_(leak.severity):8}] {leak.message}")
    if not leaks:
        print("  " + _("no stat outside the reference ranges"))
    return 0


def cmd_analysis(db: Database, cfg: dict, dirs: list[Path], browser: bool = False, no_import: bool = False,
                 tab: str = "") -> int:
    from opentracker.hud import win32
    if not browser:
        # Dedicated window, which also imports new hands
        from opentracker.gui.analysis_window import run_analysis_app
        path = db.path
        db.close()
        return run_analysis_app(path, cfg, [] if no_import else dirs, table_open=win32.poker_table_open, tab=tab)
    from opentracker.web.server import AnalysisServer
    server = AnalysisServer(db.path, cfg, table_open=win32.poker_table_open).start()
    if sys.stdout is not None:
        print(_("Analysis app: {url}", url=server.url))
        print(_("Ctrl+C to stop."))
    server.open(tab)
    try:
        server.thread.join()
    except KeyboardInterrupt:
        server.stop()
    return 0


def cmd_backup(db: Database) -> int:
    from opentracker.backup import backup_database
    print(_("Database backed up: {path}", path=backup_database(db)))
    return 0


def cmd_windows() -> int:
    from opentracker.hud import win32
    if not win32.IS_WINDOWS:
        print(_("Only available on Windows."))
        return 1
    for w in win32.list_windows():
        print(f"{w.hwnd:>10}  {w.title}")
    return 0


# Former French command and tab names, still accepted.
ALIASES = {"analyse": "analysis", "sauvegarde": "backup", "fuites": "leaks", "installer": "install"}
TAB_ALIASES = {"bord": "dashboard", "mains": "hands", "reglages": "settings"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="opentracker", description=_("Poker HUD for Winamax"))
    parser.add_argument("--history", action="append", help=_("hand history folder (repeatable)"))
    parser.add_argument("--db", help=_("path of the SQLite database"))
    sub = parser.add_subparsers(dest="command")
    hud = sub.add_parser("hud", help=_("start the HUD (default)"))
    hud.add_argument("--no-import", action="store_true", help=_("do not import the existing history at startup"))
    hud.add_argument("--no-window", "--sans-fenetre", dest="no_window", action="store_true",
                     help=_("do not open the window at startup (tray icon only, e.g. when starting with Windows)"))
    sub.add_parser("import", help=_("import the whole history into the database"))
    st = sub.add_parser("stats", help=_("show the stats of one or more players"))
    st.add_argument("players", nargs="*")
    st.add_argument("--list", action="store_true", help=_("list the available stats"))
    st.add_argument("--seats", type=int, help=_("only tables with N seats max (e.g. 6)"))
    st.add_argument("--bb", type=float, help=_("only this big blind (e.g. 0.05)"))
    sub.add_parser("windows", help=_("list the open windows (diagnostic)"))
    dash = sub.add_parser("dashboard", help=_("hero dashboard (local HTML page)"))
    dash.add_argument("--hero", help=_("hero nickname (default: the most frequent)"))
    dash.add_argument("--no-open", action="store_true", help=_("do not open the browser"))
    an = sub.add_parser("analysis", aliases=["analyse"],
                        help=_("analysis app: dashboard, hand review, ranges..."))
    an.add_argument("--browser", "--navigateur", dest="browser", action="store_true",
                    help=_("open in the browser instead of a window"))
    an.add_argument("--no-import", "--sans-import", dest="no_import", action="store_true",
                    help=_("do not import hands (the HUD does it)"))
    an.add_argument("--tab", "--onglet", dest="tab", default="",
                    help=_("tab to open (dashboard, hands, settings...)"))
    sub.add_parser("backup", aliases=["sauvegarde"],
                   help=_(r"back up the database to Documents\openTracker\backups"))
    lk = sub.add_parser("leaks", aliases=["fuites"], help=_("list the hero's possible leaks"))
    lk.add_argument("--hero", help=_("hero nickname (default: the most frequent)"))
    sub.add_parser("config", help=_("show where the configuration is stored"))
    ins = sub.add_parser("install", aliases=["installer"], help=_("create the shortcuts (desktop, Start menu)"))
    ins.add_argument("--startup", "--demarrage", dest="startup", choices=["on", "off", "oui", "non"],
                     help=_("start the HUD with Windows"))
    dg = sub.add_parser("diagnostic", help=_("create an anonymised diagnostic report (zip) on the desktop"))
    dg.add_argument("--raw", "--brut", dest="raw", action="store_true",
                    help=_("do not anonymise (nicknames visible): only share it privately"))
    args = parser.parse_args(argv)

    cfg = load_config()
    command = ALIASES.get(args.command, args.command) or "hud"
    diagnostics.setup_logging(console=command == "hud")
    diagnostics.log.info("startup: command %s", command)
    if command == "hud":
        # openTracker is already running: ask it to open its window and stop here
        from PySide6.QtWidgets import QApplication
        QApplication.instance() or QApplication([])
        from opentracker.hud.overlay import notify_running_instance
        if notify_running_instance():
            return 0
    if command == "windows":
        return cmd_windows()
    if command == "install":
        from opentracker import install
        for link in install.create_shortcuts():
            print(_("Shortcut: {path}", path=link))
        if args.startup:
            on = install.set_autostart(args.startup in ("on", "oui"))
            print(_("Start with Windows: on") if on else _("Start with Windows: off"))
        return 0
    if command == "config":
        print(_("Configuration: {path}", path=config_path()))
        print(_("HUD positions: {path}", path=app_dir() / "layouts.json"))
        print(_("Database:      {path}", path=database_path(cfg)))
        print(_("Histories:     {dirs}",
                dirs=", ".join(map(str, _history_dirs(cfg, args.history))) or _("not found")))
        return 0

    splash = None
    if sys.stdout is None:
        # No console (openTracker.exe, pythonw): small window while the
        # database is upgraded, which can take a minute.
        try:
            from PySide6.QtCore import Qt
            from PySide6.QtWidgets import QApplication, QLabel
            _app = QApplication.instance() or QApplication([])
            splash = QLabel(_("openTracker: opening the database…"))
            splash.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
            splash.setStyleSheet("background:#1c1c1e; color:#f2f2f7; padding:18px 26px; font-size:14px;"
                                 "border:1px solid #21b5a0;")
        except Exception:
            splash = None

    def progress(text: str) -> None:
        diagnostics.log.info(text)
        if sys.stdout is not None:
            print(text, flush=True)
        elif splash is not None:
            from PySide6.QtWidgets import QApplication
            splash.setText(_("openTracker: {step}\n(only once, after an update)", step=text))
            splash.adjustSize()
            splash.show()
            QApplication.processEvents()

    db = Database(args.db or database_path(cfg), on_progress=progress)
    if splash is not None:
        splash.close()
    dirs = _history_dirs(cfg, args.history)
    try:
        if command == "diagnostic":
            out = diagnostics.make_report(diagnostics.default_report_dir(), {
                "history_dirs": [str(d) for d in dirs],
                "hands_in_database": db.hand_count(),
            }, anonymize=not getattr(args, "raw", False))
            print(_("Report created: {path}", path=out))
            return 0
        if command == "import":
            return cmd_import(db, dirs, cfg)
        if command == "dashboard":
            return cmd_dashboard(db, args.hero, not args.no_open)
        if command == "analysis":
            return cmd_analysis(db, cfg, dirs, args.browser, args.no_import, TAB_ALIASES.get(args.tab, args.tab))
        if command == "backup":
            return cmd_backup(db)
        if command == "leaks":
            return cmd_leaks(db, args.hero)
        if command == "stats":
            return cmd_stats(db, args.players, args.list, args.seats, args.bb)
        # hud
        if not [d for d in dirs if d != import_dir()]:
            message = _("No Winamax hand history folder found.\n"
                        "Check that hand history saving is enabled in the Winamax client,\n"
                        "then set the folder with --history \"C:\\...\\history\" "
                        "or in history_dirs in the configuration.")
            diagnostics.log.error(message.replace("\n", " "))
            if sys.stdout is None:  # started without a console (pythonw / windowed exe)
                from PySide6.QtWidgets import QApplication, QMessageBox
                _app = QApplication.instance() or QApplication([])
                QMessageBox.warning(None, "openTracker", message)
            else:
                print(message)
            return 1
        if not getattr(args, "no_import", False):
            start = None
            if sys.stdout is None:  # no console: small window while reading
                from PySide6.QtCore import Qt
                from PySide6.QtWidgets import QApplication, QLabel
                start = QLabel(_("openTracker is starting: reading new hands…"))
                start.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint)
                start.setStyleSheet("background:#1c1c1e; color:#f2f2f7; padding:18px 26px; font-size:14px;"
                                    "border:1px solid #21b5a0;")
                start.show()
                QApplication.processEvents()
            try:
                cmd_import(db, dirs, cfg)
            finally:
                if start is not None:
                    start.close()
        from opentracker.hud.overlay import run_hud
        return run_hud(db, make_watcher(db, dirs, diagnostics.get(), cfg), cfg,
                       app_dir() / "layouts.json", dirs,
                       open_window=not getattr(args, "no_window", False))
    finally:
        db.close()
