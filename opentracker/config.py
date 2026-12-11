"""User configuration (a JSON file that can also be edited by hand)."""

from __future__ import annotations

import copy
import json
import os
import shutil
from pathlib import Path

from opentracker.i18n import N_


LEGACY_NAME = "Fleur"  # former name of the project, before openTracker


def app_dir() -> Path:
    base = os.environ.get("APPDATA")
    root = Path(base) if base else Path.home() / ".config"
    path = root / "openTracker"
    if not path.exists():
        migrate_legacy_dir(root / LEGACY_NAME, path, {"fleur": "opentracker"})
    path.mkdir(parents=True, exist_ok=True)
    return path


def migrate_legacy_dir(old: Path, new: Path, prefixes: dict[str, str] | None = None) -> bool:
    """Take over the data of the old version (Fleur): the folder is renamed
    (or copied if it is locked) and its "fleur…" files (database, logs,
    backups) get the "opentracker…" prefix."""
    if new.exists() or not old.is_dir():
        return False
    try:
        old.rename(new)
    except OSError:
        try:
            shutil.copytree(old, new)
        except OSError:
            return False
    for prefix_old, prefix_new in (prefixes or {}).items():
        for f in new.iterdir():
            if f.is_file() and f.name.startswith(prefix_old):
                target = f.with_name(prefix_new + f.name[len(prefix_old):])
                if not target.exists():
                    try:
                        f.rename(target)
                    except OSError:
                        pass
    return True


B, G, Y, R = "#0a84ff", "#30d158", "#ffd60a", "#ff453a"  # blue, green, yellow, red

DEFAULT_CONFIG: dict = {
    # Interface language: "auto" (Windows language) or a code such as "en", "fr"
    "language": "auto",
    # Hand history folders; empty = detected automatically
    "history_dirs": [],
    # Database; empty = %APPDATA%/openTracker/opentracker.db
    "database": "",
    # Also show a panel on your own seat
    "show_hero": False,
    # HUD display: only on the table in front, faint until hovered, stat
    # descriptions on hover, "–" for stats seen fewer times than this (0 = off),
    # panels kept inside the screen
    "hud_active_table_only": False,
    "hud_hover_only": False,
    "hud_stat_tooltips": False,
    "hud_min_cases": 0,
    "hud_keep_on_screen": True,
    # The hero sits at the bottom of the table (Winamax client default)
    "hero_at_bottom": True,
    # Panel lines: stat keys (see `python -m opentracker stats --list`)
    "hud_lines": [
        ["vpip", "pfr", "3bet", "af", "hands"],
        ["f3bet", "steal", "fsteal", "cbet", "fcbet"],
        ["wtsd", "wsd", "wwsf", "bb100"],
    ],
    # Detailed stats of the popup (double-click a panel)
    "popup_stats": [
        "hands", "vpip", "pfr", "rfi", "limp", "cc", "3bet", "f3bet", "4bet", "sqz",
        "steal", "fsteal", "3bsteal", "cbet", "fcbet", "rcbet", "cbet_t", "fcbet_t",
        "donk", "xr", "af", "afq", "wtsd", "wsd", "wwsf", "bb100", "net",
    ],
    # Colours: [upper threshold (excluded), colour]; the last one applies above.
    # Blue = tight/passive, green = standard, yellow = loose/aggressive,
    # red = very loose/very aggressive. For fold stats, red = almost never
    # folds, blue = folds a lot.
    "colors": {
        "vpip": [[15, B], [25, G], [35, Y], [999, R]],
        "pfr": [[10, B], [20, G], [28, Y], [999, R]],
        "3bet": [[4, B], [9, G], [13, Y], [999, R]],
        "4bet": [[1.5, B], [4, G], [7, Y], [999, R]],
        "rfi": [[15, B], [28, G], [38, Y], [999, R]],
        "limp": [[3, G], [10, Y], [999, R]],
        "cc": [[5, B], [12, G], [20, Y], [999, R]],
        "sqz": [[3, B], [8, G], [13, Y], [999, R]],
        "steal": [[25, B], [40, G], [55, Y], [999, R]],
        "3bsteal": [[5, B], [10, G], [16, Y], [999, R]],
        "cbet": [[45, B], [65, G], [80, Y], [999, R]],
        "cbet_t": [[35, B], [55, G], [70, Y], [999, R]],
        "rcbet": [[5, B], [12, G], [20, Y], [999, R]],
        "donk": [[5, G], [12, Y], [999, R]],
        "xr": [[5, B], [12, G], [20, Y], [999, R]],
        "af": [[1.5, B], [3, G], [4.5, Y], [999, R]],
        "afq": [[30, B], [45, G], [55, Y], [999, R]],
        "wtsd": [[22, B], [30, G], [36, Y], [999, R]],
        "wwsf": [[40, B], [50, G], [56, Y], [999, R]],
        "f3bet": [[40, R], [60, G], [999, B]],
        "fsteal": [[55, R], [75, G], [999, B]],
        "fcbet": [[35, R], [55, G], [999, B]],
        "fcbet_t": [[35, R], [55, G], [999, B]],
        "wsd": [[45, R], [55, G], [999, B]],
        "bb100": [[0, R], [999, G]],
        "bet_f": [[35, B], [55, G], [70, Y], [999, R]],
        "bet_t": [[30, B], [50, G], [65, Y], [999, R]],
        "bet_r": [[25, B], [45, G], [60, Y], [999, R]],
        "fvb_f": [[35, R], [55, G], [999, B]],
        "fvb_t": [[35, R], [55, G], [999, B]],
        "fvb_r": [[30, R], [50, G], [999, B]],
        "fv_small": [[25, R], [45, G], [999, B]],
        "fv_med": [[35, R], [55, G], [999, B]],
        "fv_big": [[40, R], [65, G], [999, B]],
        "overbet": [[5, G], [12, Y], [999, R]],
    },
    # Tags offered when right-clicking a panel: key -> [text, colour]
    "player_tags": {
        "fish": ["Fish", "#ff453a"],
        "reg": ["Reg", "#0a84ff"],
        "nit": ["Nit", "#8e8e93"],
        "lag": ["LAG", "#ff9f0a"],
        "maniac": ["Maniac", "#bf5af2"],
    },
    # Filters of the displayed stats, depending on the table being played:
    # seats: "all" (every format), "same" (same max number of seats),
    #        "hu_apart" (heads-up separated from tables of 3+ players)
    # stakes: "all" (every stake) or "same" (same big blind; same buy-in at
    #         a tournament table)
    # game: "same" (same game format as the table: cash, Expresso, sit and go
    # or multi-table), "family" (cash games and tournaments kept apart) or "all"
    "stats_filter": {"seats": "all", "stakes": "all", "game": "same"},
    # Automatic profile badge (fish, nit, TAG, LAG, maniac) computed from
    # VPIP, PFR and AF, shown from profile_min_hands hands
    "show_profile": True,
    "profile_min_hands": 50,
    "profiles": {
        "maniac": ["Maniac", "#bf5af2"],
        "lag": ["LAG", "#ff9f0a"],
        "fish": ["Fish", "#ff453a"],
        "nit": ["Nit", "#8e8e93"],
        "tag": ["TAG", "#0a84ff"],
    },
    # Number of hands shown at showdown listed in the popup
    "shown_hands_count": 8,
    # Custom stats (editor in the analysis window):
    # [{"key", "label", "num", "den", "kind": pct|ratio|count, "description"}]
    "custom_stats": [],
    # Tags offered to mark hands in the hand review
    "hand_mark_tags": [N_("to review"), N_("mistake"), N_("well played"), "bluff", "bad beat", "cooler"],
    # Automatic database backup in Documents\openTracker\backups
    "auto_backup": True,
    "backup_interval_hours": 24,
    "backup_keep": 10,
    # Session limits: an alert (never an action on the client) when the session
    # being played reaches one of them. Empty = not watched.
    "session_guard": {"enabled": False, "loss_eur": None, "loss_bb": None, "win_eur": None, "win_bb": None,
                      "drawdown_bb": None, "minutes": None, "hands": None},
    # Results calendar: hour at which a playing day starts (a session after
    # midnight stays on the previous day before this hour)
    "day_start_hour": 5,
    # Automatic notes: rules over the stats (null = the built-in rules)
    "auto_notes": None,
    "show_auto_notes": True,
    # Check once a day whether a new release exists: null = not asked yet,
    # true / false = your answer. Never downloads anything.
    "check_updates": None,
    # Windows program: download a new release from GitHub (checked against its
    # published SHA-256) and install it the next time openTracker starts
    "auto_update": False,
    # Minimum number of hands before stats are coloured
    "min_hands_for_colors": 10,
    "font_size": 9,
    # Appearance: "dark" or "light" for the HUD panels and the analysis window
    "hud_theme": "dark",
    "ui_theme": "dark",
    "opacity": 0.85,
    "poll_interval_ms": 1000,
    # Text to look for in the window title besides the table name
    "window_title_contains": "",
    # Game formats to import: cash (including ESCAPE), expresso, sng (sit and
    # go) and mtt (multi-table tournaments). Tournament results are in chips:
    # the analysis shows one format at a time, so they never mix with euros.
    "game_formats": ["cash", "expresso", "sng", "mtt"],
    # Also import play money tables
    "include_play_money": False,
    # Width/height ratio of the Winamax table window when the table fills it
    # exactly; 0 = positions relative to the whole window
    "table_aspect_ratio": 1.327,
}


THEME_ALIASES = {"sombre": "dark", "clair": "light"}


def config_path() -> Path:
    return app_dir() / "config.json"


def load_config(path: Path | None = None) -> dict:
    path = path or config_path()
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    if path.exists():
        try:
            user = json.loads(path.read_text(encoding="utf-8"))
            for key, value in user.items():
                # Dictionaries (colours): complete them with the new default
                # keys instead of replacing them entirely.
                if isinstance(value, dict) and isinstance(cfg.get(key), dict):
                    cfg[key].update(value)
                else:
                    cfg[key] = value
        except (OSError, json.JSONDecodeError) as exc:
            print(f"[opentracker] unreadable configuration ({exc}), using defaults")
    else:
        save_config(cfg, path)
    # Values of older versions (French words) -> current values
    for key in ("hud_theme", "ui_theme"):
        cfg[key] = THEME_ALIASES.get(cfg.get(key), cfg.get(key))
        if cfg[key] not in ("dark", "light"):
            cfg[key] = "dark"
    for key in ("player_tags", "profiles"):
        old = cfg.get(key, {}).pop("maniaque", None)
        if old and old[0] != "Maniaque":  # keep a label the user changed
            cfg[key]["maniac"] = old
    from opentracker.i18n import set_language
    set_language(cfg.get("language"))
    # Custom stats: active as soon as the configuration is loaded
    from opentracker.stats import set_custom_stats
    for error in set_custom_stats(cfg.get("custom_stats") or []):
        print(f"[opentracker] custom stat ignored: {error}")
    return cfg


def save_config(cfg: dict, path: Path | None = None) -> None:
    path = path or config_path()
    path.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


def database_path(cfg: dict) -> Path:
    return Path(cfg["database"]) if cfg.get("database") else app_dir() / "opentracker.db"
