"""Icon and menu in the Windows taskbar (notification area)."""

from __future__ import annotations

import logging
import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QTimer, QUrl, Signal
from PySide6.QtGui import QAction, QActionGroup, QDesktopServices, QIcon, QPixmap
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from opentracker import __version__
from opentracker.config import app_dir, load_config, save_config
from opentracker.i18n import N_, _, available_languages, current_language

SEATS_CHOICES = [("all", N_("All table formats")), ("same", N_("Same format as the table")),
                 ("hu_apart", N_("Heads-up kept apart"))]
STAKES_CHOICES = [("all", N_("All stakes")), ("same", N_("Same stakes or buy-in as the table"))]
GAME_CHOICES = [("same", N_("Same game format as the table")),
                ("family", N_("Cash games and tournaments kept apart")), ("all", N_("All game formats"))]
FILTER_DEFAULTS = {"seats": "all", "stakes": "all", "game": "same"}

log = logging.getLogger("opentracker")


class _UpdateBridge(QObject):
    """Brings update events from background threads back to the Qt thread."""
    downloaded = Signal(dict)
    install = Signal(dict)


def asset_path(name: str) -> Path:
    """File from opentracker/assets (also inside the PyInstaller build)."""
    return Path(__file__).resolve().parents[1] / "assets" / name


def app_icon() -> QIcon:
    path = asset_path("opentracker.ico")
    return QIcon(str(path)) if path.is_file() else drawn_icon()


def drawn_icon(paused: bool = False) -> QIcon:
    from opentracker.hud.icon import draw_icon
    return QIcon(QPixmap.fromImage(draw_icon(64, paused)))


def open_folder(path: Path) -> None:
    if sys.platform == "win32":
        os.startfile(str(path))  # type: ignore[attr-defined]
    elif sys.platform == "darwin":
        subprocess.Popen(["open", str(path)])
    else:
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


class Tray:
    def __init__(self, app: QApplication, manager, history_dirs: list[Path]):
        self.app = app
        self.manager = manager
        self.history_dirs = history_dirs
        self._warned_problems = 0
        self._warned_windows: set[str] = set()

        self.icon = QSystemTrayIcon(app_icon(), app)
        self.menu = QMenu()
        self.status = QAction("", self.menu)
        self.status.setEnabled(False)
        self.menu.addAction(self.status)
        self.session_status = QAction("", self.menu)
        self.session_status.setEnabled(False)
        self.session_status.setVisible(False)
        self.menu.addAction(self.session_status)
        self.menu.addSeparator()

        self.toggle = QAction(_("Hide the HUD"), self.menu)
        self.toggle.triggered.connect(self.toggle_hidden)
        self.menu.addAction(self.toggle)
        self._add(_("Reload the configuration"), self.reload_config)
        self._add(_("HUD settings (stats, colours, appearance)…"), self.open_settings)
        self._build_appearance_menu()
        self._build_language_menu()
        self._add(_("Reset panel positions"), self.manager.reset_layouts)
        self._build_filter_menu()
        self.menu.addSeparator()
        open_action = self._add(_("Open openTracker (dashboard, hands, study…)"), self.open_analysis)
        font = open_action.font()
        font.setBold(True)
        open_action.setFont(font)
        self._add(_("Hero dashboard"), self.open_dashboard)
        self._add(_("Session limits…"), lambda: self.open_analysis(tab="sessions"))
        self._add(_("Back up the database"), self.backup)
        self.menu.addSeparator()
        install = self.menu.addMenu(_("Installation"))
        self.autostart = QAction(_("Start openTracker with Windows"), install, checkable=True)
        self.autostart.triggered.connect(self.toggle_autostart)
        install.addAction(self.autostart)
        act = QAction(_("Create shortcuts (desktop and Start menu)"), install)
        act.triggered.connect(self.create_shortcuts)
        install.addAction(act)
        install.aboutToShow.connect(self._sync_install_menu)
        self._add(_("Open the configuration folder"), lambda: open_folder(app_dir()))
        self._add(_("Open the hand history folder"), self.open_history)
        self._add(_("Create a diagnostic report"), self.create_report)
        self.install_action = self._add("", lambda: self.install_update(None))
        self.install_action.setVisible(False)
        self.menu.addSeparator()
        self._add(_("Quit openTracker"), self.quit)

        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self._on_activated)
        self.menu.aboutToShow.connect(self.refresh_status)
        self.menu.aboutToShow.connect(self._sync_filter_menu)  # settings changed in the analysis app
        self.refresh_status()

        self.available = QSystemTrayIcon.isSystemTrayAvailable()
        if self.available:
            self.icon.show()
            self.notify(_("openTracker is running"),
                        _("Open a Winamax table: the HUD appears after the first hand."))
        else:
            log.info("no notification area: running without a tray icon")

        self.timer = QTimer()
        self.timer.timeout.connect(self.check_problems)
        self.timer.start(5000)

        QTimer.singleShot(5000, self._migrate_shortcuts)

        # Automatic backup: shortly after start, then checked every hour
        self.backup_timer = QTimer()
        self.backup_timer.timeout.connect(self.auto_backup)
        self.backup_timer.start(3600 * 1000)
        QTimer.singleShot(60 * 1000, self.auto_backup)  # let the HUD start first

        # Session limits: checked after new hands (informational alerts only)
        from opentracker.session_guard import Guard
        self.guard = Guard()
        self.session_timer = QTimer()
        self.session_timer.timeout.connect(self.check_session)
        self.session_timer.start(15 * 1000)

        # Optional update check (off until the user says yes in the app)
        self._update_result: dict | None = None
        self._update_notified = ""
        self._updates = _UpdateBridge()
        self._updates.downloaded.connect(self._update_downloaded)
        self._updates.install.connect(self.install_update)
        self.update_timer = QTimer()
        self.update_timer.timeout.connect(self.check_updates)
        self.update_timer.start(6 * 3600 * 1000)
        QTimer.singleShot(2 * 60 * 1000, self.check_updates)

    def _build_appearance_menu(self) -> None:
        sub = self.menu.addMenu(_("Appearance"))
        for label, changes in (
            (_("Dark theme"), {"hud_theme": "dark", "ui_theme": "dark"}),
            (_("Light theme"), {"hud_theme": "light", "ui_theme": "light"}),
        ):
            act = QAction(label, sub)
            act.triggered.connect(lambda _checked=False, c=changes: self.set_options(c))
            sub.addAction(act)
        sub.addSeparator()
        for label, delta in ((_("Larger font"), 1), (_("Smaller font"), -1)):
            act = QAction(label, sub)
            act.triggered.connect(lambda _checked=False, d=delta: self.set_options(
                {"font_size": max(6, min(20, int(self.manager.cfg.get("font_size", 9)) + d))}))
            sub.addAction(act)
        sub.addSeparator()
        for opacity in (0.6, 0.75, 0.85, 1.0):
            act = QAction(_("Opacity {percent} %", percent=int(opacity * 100)), sub)
            act.triggered.connect(lambda _checked=False, o=opacity: self.set_options({"opacity": o}))
            sub.addAction(act)

    def _build_language_menu(self) -> None:
        sub = self.menu.addMenu(_("Language"))
        group = QActionGroup(sub)
        group.setExclusive(True)
        setting = (self.manager.cfg.get("language") or "auto").lower()
        choices = [("auto", _("Automatic (Windows language)"))] + list(available_languages().items())
        for code, name in choices:
            action = QAction(name, sub, checkable=True)
            action.setChecked(code == setting)
            action.triggered.connect(lambda _checked=False, c=code: self.set_language(c))
            group.addAction(action)
            sub.addAction(action)

    def set_language(self, code: str) -> None:
        cfg = load_config()
        cfg["language"] = code
        try:
            save_config(cfg)
        except OSError as exc:
            log.warning("configuration not saved: %s", exc)
        self.manager.cfg["language"] = code
        log.info("language set to %s (current: %s)", code, current_language())
        self.notify("openTracker", _("Restart openTracker to apply the new language."))

    def set_options(self, changes: dict) -> None:
        """Change settings, save them and redraw the panels."""
        cfg = load_config()
        cfg.update(changes)
        try:
            save_config(cfg)
        except OSError as exc:
            log.warning("configuration not saved: %s", exc)
        self.manager.cfg.update(changes)
        self.manager._config_mtime = self.manager._read_config_mtime()
        self.manager.refresh_all()
        log.info("settings changed: %s", changes)

    def _migrate_shortcuts(self) -> None:
        """Shortcuts of the old version (Fleur) -> "openTracker"."""
        if not getattr(sys, "frozen", False):
            return
        from opentracker import install
        try:
            if install.migrate_shortcuts():
                log.info("old shortcuts replaced by openTracker ones")
        except Exception:
            log.exception("could not migrate the shortcuts")

    def _sync_install_menu(self) -> None:
        from opentracker import install
        self.autostart.setChecked(install.autostart_enabled())

    def toggle_autostart(self, checked: bool) -> None:
        from opentracker import install
        try:
            on = install.set_autostart(checked)
        except Exception as exc:
            log.exception("could not change autostart")
            self.notify("openTracker", _("Not possible: {error}", error=exc), warning=True)
            self._sync_install_menu()
            return
        self.notify("openTracker", _("openTracker will start with Windows.") if on
                    else _("openTracker will no longer start with Windows."))

    def create_shortcuts(self) -> None:
        from opentracker import install
        try:
            made = install.create_shortcuts()
        except Exception as exc:
            log.exception("could not create shortcuts")
            self.notify("openTracker", _("Could not create the shortcuts: {error}", error=exc), warning=True)
            return
        self.notify(_("Shortcuts created"),
                    _("openTracker shortcut created ({count} location(s)).", count=len(made)))

    def open_settings(self) -> None:
        self.open_analysis(tab="settings")

    def _build_filter_menu(self) -> None:
        sub = self.menu.addMenu(_("Stats filter"))
        self.filter_actions: dict[tuple[str, str], QAction] = {}
        for field, choices in (("game", GAME_CHOICES), ("seats", SEATS_CHOICES), ("stakes", STAKES_CHOICES)):
            group = QActionGroup(sub)
            group.setExclusive(True)
            for value, label in choices:
                action = QAction(_(label), sub, checkable=True)
                action.triggered.connect(lambda _checked=False, f=field, v=value: self.set_filter(f, v))
                group.addAction(action)
                sub.addAction(action)
                self.filter_actions[(field, value)] = action
            sub.addSeparator()
        self._sync_filter_menu()

    def _sync_filter_menu(self) -> None:
        filt = self.manager.cfg.get("stats_filter") or {}
        for (field, value), action in self.filter_actions.items():
            action.setChecked(filt.get(field, FILTER_DEFAULTS[field]) == value)

    def set_filter(self, field: str, value: str) -> None:
        """Change a filter, save it in the configuration and refresh the panels."""
        cfg = load_config()
        filt = dict(cfg.get("stats_filter") or {})
        filt[field] = value
        cfg["stats_filter"] = filt
        try:
            save_config(cfg)
        except OSError as exc:
            log.warning("configuration not saved: %s", exc)
        self.manager.cfg["stats_filter"] = filt
        self.manager.refresh_all()
        self._sync_filter_menu()
        log.info("stats filter: %s", filt)

    def _add(self, label: str, slot) -> QAction:
        action = QAction(label, self.menu)
        action.triggered.connect(slot)
        self.menu.addAction(action)
        return action

    def notify(self, title: str, message: str, warning: bool = False) -> None:
        if self.available:
            icon = QSystemTrayIcon.MessageIcon.Warning if warning else QSystemTrayIcon.MessageIcon.Information
            self.icon.showMessage(title, message, icon, 6000)

    # -- status ---------------------------------------------------------------
    def status_text(self) -> str:
        m = self.manager
        text = _("openTracker {version} — {tables} table(s), {hands} hand(s) this session",
                 version=__version__, tables=len(m.tables), hands=m.session_hands)
        if m.hidden:
            text += " — " + _("HUD hidden")
        problems = m.diagnostics.problem_count
        if problems:
            text += " — " + _("{count} reading problem(s)", count=problems)
        return text

    def refresh_status(self) -> None:
        text = self.status_text()
        self.status.setText(text)
        self.icon.setToolTip(text[:120])

    def check_problems(self) -> None:
        self.refresh_status()
        d = self.manager.diagnostics
        if d.problem_count > self._warned_problems:
            if self._warned_problems == 0:
                self.notify(_("openTracker: hands misread"),
                            _("Some hands could not be understood. Right-click the icon → "
                              "\"Create a diagnostic report\" and attach it to a bug report."),
                            warning=True)
            self._warned_problems = d.problem_count
        for table, hud in self.manager.tables.items():
            if hud.window_missing_since and table not in self._warned_windows:
                self._warned_windows.add(table)
                self.notify(_("openTracker: table not found"),
                            _("Cannot find the window of table \"{table}\". The HUD stays floating; "
                              "a diagnostic report will help fix it.", table=table),
                            warning=True)

    # -- session limits ----------------------------------------------------------
    def check_session(self) -> None:
        from opentracker.dashboard import main_hero
        from opentracker.session_guard import current_session
        try:
            hero = main_hero(self.manager.db)
            state = current_session(self.manager.db, hero) if hero else None
        except Exception:
            log.exception("session limits")
            return
        if state is None:
            self.session_status.setVisible(False)
        else:
            self.session_status.setText(_("Session: {net} € ({bb} bb) · {minutes} min · {hands} hands",
                                          net=f"{state.net:+.2f}", bb=f"{state.net_bb:+.1f}",
                                          minutes=round(state.minutes), hands=state.hands))
            self.session_status.setVisible(True)
        for hit in self.guard.check(state, self.manager.cfg.get("session_guard") or {}):
            log.info("session limit reached: %s", hit["key"])
            self.notify(_("Session limit reached"), hit["text"], warning=True)

    # -- updates -------------------------------------------------------------------
    def check_updates(self) -> None:
        """Runs the (optional) check in the background, never blocking the HUD."""
        import threading
        from opentracker.updates import check
        from opentracker import updates
        cfg = self.manager.cfg
        if cfg.get("check_updates") is not True and cfg.get("auto_update") is not True:
            return
        self._show_install_action(updates.pending())

        def work():
            try:
                self._update_result = r = check(dict(cfg, check_updates=True))
                if r.get("newer") and cfg.get("auto_update") is True and not r.get("can_install") \
                        and updates.pending() is None:
                    version, asset = updates.latest_asset()
                    updates.DOWNLOADER.start(version, asset, on_done=self._updates.downloaded.emit)
            except Exception:
                log.exception("update check")
        threading.Thread(target=work, daemon=True).start()
        QTimer.singleShot(15 * 1000, self._announce_update)

    def _show_install_action(self, info: dict | None) -> None:
        self.install_action.setVisible(bool(info))
        if info:
            self.install_action.setText(_("Install openTracker {version} and restart",
                                          version=info["version"].lstrip("v")))

    def _update_downloaded(self, result: dict) -> None:
        from opentracker import updates
        if result.get("status") != "ready":
            log.warning("update download failed: %s", result.get("error"))
            return
        self._update_notified = result["version"]
        self._show_install_action(updates.pending())
        self.notify(_("openTracker {version} is ready", version=result["version"].lstrip("v")),
                    _("It installs the next time openTracker starts. To install it now, use the icon menu "
                      "or Settings › Tools."))

    def install_update(self, info: dict | None) -> None:
        """Closes openTracker, installs the downloaded version and starts it again."""
        from opentracker import updates
        from opentracker.hud import win32
        info = info or updates.pending()
        if not info:
            return
        if self.manager.tables or win32.winamax_table_open():
            self.notify(_("Update not installed"), _("Close your Winamax tables first: the HUD would disappear mid-hand."),
                        warning=True)
            return
        try:
            started = updates.launch_install(info)
        except Exception:
            log.exception("could not start the update")
            started = False
        if started:
            log.info("installing openTracker %s", info["version"])
            self.quit()

    def _announce_update(self) -> None:
        r = self._update_result
        if self.manager.cfg.get("auto_update") is True and r and not r.get("can_install"):
            return  # the download notifies by itself
        if r and r.get("newer") and r.get("latest") != self._update_notified:
            self._update_notified = r["latest"]
            self.notify(_("openTracker {version} is available", version=r["latest"].lstrip("v")),
                        _("Download it from the GitHub releases page (link in Settings › Tools)."))

    # -- actions ----------------------------------------------------------------
    def toggle_hidden(self) -> None:
        hidden = not self.manager.hidden
        self.manager.set_hidden(hidden)
        self.toggle.setText(_("Show the HUD") if hidden else _("Hide the HUD"))
        self.icon.setIcon(drawn_icon(paused=True) if hidden else app_icon())
        self.refresh_status()

    def reload_config(self) -> None:
        self.manager.reload_config(load_config())
        self._sync_filter_menu()
        self.notify("openTracker", _("Configuration reloaded."))

    def open_analysis(self, tab: str = "") -> None:
        """Open the openTracker main window (inside this same program)."""
        try:
            if getattr(self, "_analysis", None) is None:
                from opentracker.hud import win32
                from opentracker.web.server import AnalysisServer
                self._analysis = AnalysisServer(
                    self.manager.db.path, self.manager.cfg,
                    table_open=lambda: bool(self.manager.tables) or win32.winamax_table_open(),
                ).start()
                self._analysis.app.on_install = self._updates.install.emit
            from opentracker.gui.analysis_window import open_window
            window = getattr(self, "_analysis_window", None)
            if window is not None:
                if tab:
                    window.show_tab(tab)
                window.showNormal()
                window.raise_()
                window.activateWindow()
            else:
                self._analysis_window = open_window(self._analysis, tab, hide_on_close=True)
        except Exception as exc:
            log.exception("could not open the analysis window")
            self.notify("openTracker", _("Could not open the analysis: {error}", error=exc), warning=True)

    def auto_backup(self) -> None:
        from opentracker.backup import start_auto_backup
        try:
            start_auto_backup(self.manager.db.path, self.manager.cfg)
        except Exception:
            log.exception("automatic backup failed")

    def backup(self) -> None:
        from opentracker.backup import backup_database
        try:
            out = backup_database(self.manager.db)
        except Exception as exc:
            log.exception("backup failed")
            self.notify("openTracker", _("Backup failed: {error}", error=exc), warning=True)
            return
        self.notify(_("Database backed up"), str(out))

    def open_dashboard(self) -> None:
        from opentracker.dashboard import write_dashboard
        try:
            out = write_dashboard(self.manager.db, app_dir() / "dashboard.html")
        except Exception as exc:
            log.exception("could not build the dashboard")
            self.notify("openTracker", _("Could not build the dashboard: {error}", error=exc), warning=True)
            return
        # os.startfile opens the default Windows browser; opening through Qt
        # silently failed from the packaged exe.
        try:
            open_folder(out)
        except OSError:
            import webbrowser
            if not webbrowser.open(out.as_uri()):
                self.notify("openTracker", _("Open this file in your browser: {path}", path=out), warning=True)
                return
        log.info("dashboard opened: %s", out)
        self.notify(_("Dashboard"), _("Opened in your browser."))

    def open_history(self) -> None:
        for d in self.history_dirs:
            if d.is_dir():
                open_folder(d)
                return
        self.notify("openTracker", _("No hand history folder found."), warning=True)

    def create_report(self) -> None:
        from opentracker.diagnostics import default_report_dir, make_report
        try:
            out = make_report(default_report_dir(), self.report_extra())
        except Exception as exc:
            log.exception("could not create the diagnostic report")
            self.notify("openTracker", _("Could not create the report: {error}", error=exc), warning=True)
            return
        self.notify(_("Diagnostic report created"), str(out))
        open_folder(out.parent)

    def report_extra(self) -> dict:
        m = self.manager
        return {
            "history_dirs": [str(d) for d in self.history_dirs],
            "hands_in_database": m.db.hand_count(),
            "hands_this_session": m.session_hands,
            "tables": {t: {"max": h.max_seats, "window_found": bool(h.hwnd)} for t, h in m.tables.items()},
            "unreadable_hands": m.diagnostics.parse_errors,
            "inconsistent_hands": m.diagnostics.inconsistent,
        }

    def _on_activated(self, reason) -> None:
        if reason in (QSystemTrayIcon.ActivationReason.DoubleClick, QSystemTrayIcon.ActivationReason.Trigger):
            self.open_analysis()

    def quit(self) -> None:
        log.info("quit requested from the menu")
        if getattr(self, "_analysis", None) is not None:
            self._analysis.stop()
        self.icon.hide()
        self.app.quit()
