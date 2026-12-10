import json

from opentracker.config import DEFAULT_CONFIG, load_config
from opentracker.stats import compute_all


def test_old_config_gets_new_color_rules(tmp_path):
    path = tmp_path / "config.json"
    old = {"colors": {"vpip": [[50, "#000000"]]}, "show_hero": True}
    path.write_text(json.dumps(old), encoding="utf-8")
    cfg = load_config(path)
    assert cfg["colors"]["vpip"] == [[50, "#000000"]]  # custom setting kept
    assert cfg["colors"]["cbet"] == DEFAULT_CONFIG["colors"]["cbet"]  # new rule added
    assert cfg["show_hero"] is True and cfg["include_play_money"] is False


def test_every_hud_and_popup_stat_has_a_color():
    keys = {k for line in DEFAULT_CONFIG["hud_lines"] for k in line} | set(DEFAULT_CONFIG["popup_stats"])
    missing = keys - set(DEFAULT_CONFIG["colors"]) - {"hands", "net"}
    assert missing == set()


def test_color_for_thresholds():
    import copy
    from opentracker.hud.overlay import color_for
    cfg = copy.deepcopy(DEFAULT_CONFIG)
    stats = compute_all({"hands": 20, "vpip": 10, "pfr": 4})
    assert color_for("vpip", stats["vpip"], 20, cfg) == "#ff453a"  # 50 %: very loose
    assert color_for("pfr", stats["pfr"], 20, cfg) == "#ffd60a"  # 20 %: threshold excluded -> yellow
    assert color_for("vpip", stats["vpip"], 5, cfg) == "#f2f2f7"  # too few hands: neutral


def test_legacy_fleur_data_is_migrated(tmp_path, monkeypatch):
    """Data from the old version (Fleur folder) is picked up."""
    monkeypatch.setenv("APPDATA", str(tmp_path))
    old = tmp_path / "Fleur"
    (old / "diagnostic").mkdir(parents=True)
    (old / "fleur.db").write_text("base")
    (old / "fleur.db-wal").write_text("wal")
    (old / "fleur.log").write_text("log")
    (old / "config.json").write_text("{}")
    from opentracker.config import app_dir, database_path, load_config
    path = app_dir()
    assert path == tmp_path / "openTracker" and not old.exists()
    assert (path / "opentracker.db").read_text() == "base"
    assert (path / "opentracker.db-wal").read_text() == "wal"
    assert (path / "opentracker.log").read_text() == "log"
    assert (path / "diagnostic").is_dir()
    assert database_path(load_config()) == path / "opentracker.db"


def test_legacy_backups_are_migrated(tmp_path, monkeypatch):
    monkeypatch.setattr("pathlib.Path.home", lambda: tmp_path)
    old = tmp_path / "Documents" / "Fleur" / "sauvegardes"
    old.mkdir(parents=True)
    (old / "fleur_20261201_100000.db").write_text("x")
    from opentracker.backup import backup_dir, list_backups
    dest = backup_dir()
    assert dest == tmp_path / "Documents" / "openTracker" / "backups"
    assert [b["name"] for b in list_backups(dest)] == ["opentracker_20261201_100000.db"]
