"""Share a HUD setup: export it to a file, import someone else's, or start
from a built-in preset. A file only holds display settings (stats, colours,
custom stats, automatic note rules), never hands or player names."""

from __future__ import annotations

import copy

from opentracker.i18n import N_, _

FORMAT = "opentracker-hud"
VERSION = 1
SHARE_KEYS = ("hud_lines", "popup_stats", "colors", "font_size", "opacity", "hud_theme", "min_hands_for_colors",
              "profile_min_hands", "show_profile", "shown_hands_count", "custom_stats", "auto_notes")

PRESETS = {
    "basic": {
        "name": N_("Basic"),
        "description": N_("Few numbers, easy to read on many tables: VPIP, PFR, 3-bet, aggression and hands."),
        "settings": {"hud_lines": [["vpip", "pfr", "3bet", "hands"], ["af", "cbet", "fcbet"]]},
    },
    "standard": {
        "name": N_("Standard"),
        "description": N_("The default panel: preflop, steals, c-bets and showdown."),
        "settings": {"hud_lines": [["vpip", "pfr", "3bet", "af", "hands"], ["f3bet", "steal", "fsteal", "cbet", "fcbet"],
                                   ["wtsd", "wsd", "wwsf", "bb100"]]},
    },
    "detailed": {
        "name": N_("Detailed"),
        "description": N_("For one or two tables: adds 4-bet, squeeze, turn play and the reaction to bets by street."),
        "settings": {"hud_lines": [["vpip", "pfr", "3bet", "4bet", "hands"], ["rfi", "f3bet", "sqz", "steal", "fsteal"],
                                   ["cbet", "fcbet", "cbet_t", "fcbet_t", "xr"], ["fvb_f", "fvb_t", "fvb_r", "af", "wtsd"],
                                   ["wsd", "wwsf", "bb100"]]},
    },
}


def export(cfg: dict, name: str = "") -> dict:
    return {"format": FORMAT, "version": VERSION, "name": str(name)[:60],
            "settings": {k: copy.deepcopy(cfg.get(k)) for k in SHARE_KEYS if cfg.get(k) is not None}}


def validate(package: dict) -> dict:
    """The settings of a shared file, checked. Raises ValueError if it isn't one."""
    from opentracker.autonotes import clean_rules
    from opentracker.stats import CUSTOM_KEYS, STAT_BY_KEY, make_custom_stat, set_custom_stats
    from opentracker.web.routes import validate_settings
    if not isinstance(package, dict) or package.get("format") != FORMAT:
        raise ValueError(_("this is not an openTracker HUD file"))
    if int(package.get("version") or 0) > VERSION:
        raise ValueError(_("this HUD file comes from a newer openTracker: update first"))
    settings = package.get("settings")
    if not isinstance(settings, dict):
        raise ValueError(_("this is not an openTracker HUD file"))
    out: dict = {}
    if "custom_stats" in settings:
        specs = settings["custom_stats"] or []
        if not isinstance(specs, list):
            raise ValueError(_("invalid custom stats"))
        out["custom_stats"] = []
        for spec in specs[:40]:
            sd = make_custom_stat(spec if isinstance(spec, dict) else {})
            out["custom_stats"].append({"key": sd.key, "label": sd.label, "num": sd.num, "den": sd.den,
                                        "kind": sd.kind, "description": sd.description})
    if "auto_notes" in settings:
        out["auto_notes"] = clean_rules(settings["auto_notes"])
    # The panel lines may use the file's custom stats: make them known while checking
    previous = [{"key": k, "label": STAT_BY_KEY[k].label, "num": STAT_BY_KEY[k].num, "den": STAT_BY_KEY[k].den,
                 "kind": STAT_BY_KEY[k].kind, "description": STAT_BY_KEY[k].description} for k in CUSTOM_KEYS]
    if "custom_stats" in out:
        set_custom_stats(previous + [s for s in out["custom_stats"] if s["key"] not in CUSTOM_KEYS])
    try:
        out.update(validate_settings({k: v for k, v in settings.items()
                                      if k in SHARE_KEYS and k not in ("custom_stats", "auto_notes")}))
    finally:
        set_custom_stats(previous)
    return out


def apply(cfg: dict, changes: dict) -> list[str]:
    """Writes the changes to the configuration file and activates them."""
    from opentracker.config import config_path, load_config, save_config
    from opentracker.stats import set_custom_stats
    current = load_config()
    try:  # the setup being replaced is kept next to the configuration
        save_config(current, config_path().with_name("config.before-import.json"))
    except OSError:
        pass
    current.update(changes)
    save_config(current)
    cfg.update(changes)
    if "custom_stats" in changes:
        set_custom_stats(changes["custom_stats"])
    return sorted(changes)
