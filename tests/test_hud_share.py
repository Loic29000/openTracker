import json

import pytest

from opentracker import config as config_mod
from opentracker.config import DEFAULT_CONFIG
from opentracker.hud_share import PRESETS, export, validate
from opentracker.web.server import AnalysisApp, ApiError


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setattr(config_mod, "app_dir", lambda: tmp_path)
    return AnalysisApp(tmp_path / "s.db", config_mod.load_config())


def test_export_holds_no_player_data():
    pkg = export(dict(DEFAULT_CONFIG), "mine")
    assert pkg["format"] == "opentracker-hud" and pkg["settings"]["hud_lines"] == DEFAULT_CONFIG["hud_lines"]
    assert "database" not in pkg["settings"] and "history_dirs" not in pkg["settings"]


def test_import_with_custom_stat_in_the_lines(app, tmp_path):
    pkg = {"format": "opentracker-hud", "version": 1, "settings": {
        "custom_stats": [{"key": "f_river", "label": "FvR", "num": "fold_vs_bet_r", "den": "opp_vs_bet_r", "kind": "pct"}],
        "hud_lines": [["vpip", "f_river", "nope"]], "font_size": 99, "database": "C:/evil.db"}}
    _, r = app.handle("POST", "/api/hud_share/import", {}, {"package": pkg})
    assert r["saved"] == ["custom_stats", "font_size", "hud_lines"]
    saved = json.loads((tmp_path / "config.json").read_text(encoding="utf-8"))
    assert saved["hud_lines"] == [["vpip", "f_river"]] and saved["font_size"] == 20 and saved["database"] == ""
    assert (tmp_path / "config.before-import.json").exists()


def test_presets_and_bad_files(app):
    _, r = app.handle("POST", "/api/hud_share/import", {}, {"preset": "basic"})
    assert app.cfg["hud_lines"] == PRESETS["basic"]["settings"]["hud_lines"]
    for bad in ({"format": "other"}, {"format": "opentracker-hud", "version": 99, "settings": {}}, None):
        with pytest.raises(ApiError):
            app.handle("POST", "/api/hud_share/import", {}, {"package": bad})
    with pytest.raises(ValueError):
        validate({"format": "opentracker-hud", "settings": {"auto_notes": [{"label": "x", "conditions": []}]}})
