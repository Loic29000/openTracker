"""Every Winamax game format: cash games, Expresso, sit and go, multi-table
tournaments, at every table size."""

import sqlite3
from datetime import datetime, timezone

import pytest
from conftest import FIXTURES

from opentracker.db import Database
from opentracker.parser import game_format, iter_hands, parse_buyin

TEXT = (FIXTURES / "tournaments.txt").read_text(encoding="utf-8")


@pytest.fixture
def hands():
    return {"-".join(h.hand_id.split("-")[:2]): h for h in iter_hands(TEXT)}


@pytest.fixture
def db():
    db = Database(":memory:")
    db.add_hands(iter_hands(TEXT))
    db.add_hands(iter_hands((FIXTURES / "cash_6max.txt").read_text(encoding="utf-8")))
    return db


def test_formats_read_from_the_header(hands):
    expresso, sng, mtt, gofast = hands["900000001-1"], hands["900000002-7"], hands["900000003-120"], hands["900000004-5"]
    assert (expresso.format, sng.format, mtt.format, gofast.format) == ("expresso", "sng", "mtt", "cash")
    assert expresso.max_seats == 3 and sng.max_seats == 6 and mtt.max_seats == 9 and gofast.max_seats == 2
    assert expresso.tournament_id == "900000001" and expresso.tournament_name == "Expresso"
    assert expresso.buyin == 1.0 and expresso.level == 1 and (expresso.sb, expresso.bb) == (10, 20)
    assert mtt.buyin == 20.0 and (mtt.sb, mtt.bb) == (300, 600)  # ante first: (60/300/600)
    assert gofast.is_cash and not gofast.is_tournament and gofast.tournament_id is None
    assert not any(h.unknown_lines for h in hands.values())


def test_buyin_and_format_rules():
    assert parse_buyin("0.92€ + 0.08€") == parse_buyin("0.92-0.08") == parse_buyin("0,90€ + 0,10€") == 1.0
    assert parse_buyin("22.5€ + 22.5€ + 5€") == 50.0 and parse_buyin("Ticket only") == parse_buyin("Free") == 0
    assert game_format("CashGame") == game_format('ESCAPE "Colorado"') == game_format('Go Fast "X"') == "cash"
    assert game_format('Tournament "Expresso Nitro" buyIn: 5€ level: 1', "Expresso Nitro(1)#0") == "expresso"
    assert game_format('Tournament "Quitte ou Double" buyIn: 1€', "Quitte ou Double(2)#0") == "sng"
    assert game_format('Tournament "TEA TIME" buyIn: 18€ + 2€', "TEA TIME(3)#0037") == "mtt"


def test_stats_in_tournaments(hands):
    from opentracker.stats import hand_counters, positions
    assert positions(hands["900000001-1"]) == {"Alpha": "SB", "Bravo": "BB", "Hero": "BTN"}
    assert positions(hands["900000001-2"]) == {"Bravo": "SB", "Hero": "BB", "Alpha": "BTN"}
    c = hand_counters(hands["900000002-7"])
    # antes are neither voluntary money nor a raise
    assert c["Hero"]["vpip"] == c["Hero"]["pfr"] == 1 and c["Charlie"]["vpip"] == 0
    assert c["Hero"]["net"] == pytest.approx(100)  # 155 won - 55 put in (ante, open minus uncalled)
    shove = hand_counters(hands["900000001-2"])  # Alpha shoves the button, Hero calls from the BB
    assert shove["Alpha"]["pfr"] == 1 and shove["Hero"]["vpip"] == 1 and shove["Hero"]["wtsd"] == 1


def test_database_keeps_the_format(db):
    rows = dict(db.conn.execute("SELECT hand_id, format FROM hands WHERE hand_id LIKE '9000%'").fetchall())
    assert sorted(rows.values()) == ["cash", "expresso", "expresso", "mtt", "sng"]
    assert db.format_counts() == {"cash": 4, "expresso": 2, "mtt": 1, "sng": 1}
    assert db.conn.execute("SELECT buyin, tournament_id FROM hands WHERE format = 'mtt'").fetchone() == (20.0, "900000003")


def test_hud_filter_by_game_format(db):
    def hands(**kw):
        return db.totals(["Hero"], **kw)["Hero"]["hands"]
    assert hands() == 8
    assert hands(game_format="expresso", game_mode="same") == 2
    assert hands(game_format="sng", game_mode="family") == 4  # every tournament
    assert hands(game_format="cash", game_mode="family") == 4
    # same stakes at a tournament table = same buy-in
    assert hands(game_format="mtt", buyin=20.0, stakes_mode="same") == 1
    assert hands(game_format="expresso", buyin=1.0, stakes_mode="same", game_mode="all") == 2
    pos = db.position_totals("Hero", game_format="expresso", game_mode="same")
    assert set(pos) == {"BTN", "BB"}


def test_scope_hides_other_formats_and_never_blocks_writes(db):
    db.set_scope(["expresso"])
    assert db.hand_count() == 2
    assert db.conn.execute("SELECT COUNT(*) FROM player_hands WHERE player = 'Hero'").fetchone()[0] == 2
    assert db.totals(["Hero"])["Hero"]["hands"] == 2
    # importing while a scope is set still works and stores the other formats
    gofast = [h for h in iter_hands(TEXT) if h.format == "cash"][0]
    gofast.hand_id = "900000004-99-1"
    assert len(db.add_hands([gofast])) == 1
    assert db.hand_count() == 2
    db.set_scope(None)
    assert db.hand_count() == 9


def test_migration_reads_tournament_files_again(tmp_path):
    path = tmp_path / "old.db"
    db = Database(path)
    db.add_hands(iter_hands((FIXTURES / "cash_6max.txt").read_text(encoding="utf-8")))
    db.set_file_offset(r"C:\h\20261201_Expresso(900000001)_real_holdem_no-limit.txt", 500)
    db.set_file_offset(r"C:\h\20261201_Nice 05_real_holdem_no-limit.txt", 900)
    db.close()
    conn = sqlite3.connect(path)
    conn.execute("UPDATE meta SET value = '5' WHERE key = 'schema_version'")
    conn.execute("UPDATE hands SET format = NULL")
    conn.commit()
    conn.close()
    db = Database(path)
    assert db.file_offset(r"C:\h\20261201_Expresso(900000001)_real_holdem_no-limit.txt") == 0
    assert db.file_offset(r"C:\h\20261201_Nice 05_real_holdem_no-limit.txt") == 900
    assert db.format_counts() == {"cash": 3}


def test_tournament_window_found_by_id():
    from opentracker.hud.win32 import WindowInfo, pick_table_window
    windows = [WindowInfo(1, "Winamax Nice 05"), WindowInfo(2, "Winamax Expresso 1€ - 900000001"),
               WindowInfo(3, "Winamax Sunday Test - 900000003 - Table #12"),
               WindowInfo(4, "Winamax Sunday Test - 900000003 - Table #3"),
               WindowInfo(5, "Winamax Expresso(900000777)#0"), WindowInfo(6, "openTracker - Expresso(900000777)#0")]
    pick = lambda name: (pick_table_window(name, windows) or WindowInfo(0, "")).hwnd
    assert pick("Nice 05") == 1
    assert pick("Expresso(900000001)#0") == 2
    assert pick("Sunday Test(900000003)#12") == 3
    assert pick("Expresso(900000777)#0") == 5
    assert pick("Expresso(9000)#0") == 0  # an id is never matched inside a longer number


def test_hud_follows_table_moves_and_format(tmp_path, monkeypatch):
    import os
    monkeypatch.setenv("APPDATA", str(tmp_path))
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from opentracker.config import load_config
    from opentracker.hud.overlay import HudManager
    from opentracker.watcher import HistoryWatcher
    db = Database(":memory:")
    folder = tmp_path / "history"
    folder.mkdir()
    watcher = HistoryWatcher(db, [folder])
    manager = HudManager(db, watcher, load_config(), tmp_path / "layouts.json")
    mtt = [h for h in TEXT.split("\n\n") if "Sunday Test" in h][0]
    (folder / "20261201_Sunday Test(900000003)_real_holdem_no-limit.txt").write_text(mtt + "\n\n", encoding="utf-8")
    manager.poll()
    assert list(manager.tables) == ["Sunday Test(900000003)#12"]
    hud = manager.tables["Sunday Test(900000003)#12"]
    assert hud.max_seats == 9 and len(hud.panels) == 5  # every seat but the hero's
    moved = mtt.replace("#900000003-120-", "#900000003-121-").replace(")#12'", ")#3'")
    with open(folder / "20261201_Sunday Test(900000003)_real_holdem_no-limit.txt", "a", encoding="utf-8") as f:
        f.write(moved + "\n\n")
    manager.poll()
    assert list(manager.tables) == ["Sunday Test(900000003)#3"]
    for hud in manager.tables.values():
        hud.close()


def test_session_limits_ignore_chips():
    from opentracker.session_guard import current_session
    db = Database(":memory:")
    db.add_hands(iter_hands(TEXT))
    now = datetime(2026, 12, 1, 21, 40, tzinfo=timezone.utc)
    state = current_session(db, "Hero", now=now)
    # last session: the multi-table hand (21:00) and the Go Fast one (21:30)
    assert state.hands == 2 and state.tables == 2
    assert state.net == pytest.approx(0.02) and state.net_bb == pytest.approx(1.0)  # chips never count


def test_web_shows_one_format_at_a_time(tmp_path):
    from opentracker.config import DEFAULT_CONFIG
    from opentracker.web.routes import validate_settings
    from opentracker.web.server import AnalysisApp
    path = tmp_path / "w.db"
    d = Database(path)
    d.add_hands(iter_hands(TEXT))
    d.close()
    app = AnalysisApp(path, dict(DEFAULT_CONFIG))
    _, meta = app.handle("GET", "/api/meta", {}, None)
    assert meta["format"] == "cash" and meta["hands"] == 1
    assert meta["formats"] == {"cash": 1, "expresso": 2, "sng": 1, "mtt": 1}
    _, meta = app.handle("GET", "/api/meta", {"fmt": "expresso"}, None)
    assert meta["format"] == "expresso" and meta["hands"] == 2
    _, hands = app.handle("GET", "/api/hands", {"fmt": "mtt"}, None)
    assert [h["hand_id"] for h in hands["items"]] == ["900000003-120-1765402000"]
    _, meta = app.handle("GET", "/api/meta", {"fmt": "bogus"}, None)
    assert meta["format"] == "cash"
    assert validate_settings({"game_formats": ["mtt", "cash"]}) == {"game_formats": ["cash", "mtt"]}
    assert validate_settings({"stats_filter": {"game": "family"}})["stats_filter"] == \
        {"game": "family", "seats": "all", "stakes": "all"}
    for bad in ({"game_formats": []}, {"game_formats": ["poker"]}, {"stats_filter": {"game": "x"}}):
        with pytest.raises(ValueError):
            validate_settings(bad)
