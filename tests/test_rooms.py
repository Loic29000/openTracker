"""PokerStars and GGPoker hand histories (anonymised test hands)."""
from pathlib import Path

import pytest

from opentracker.db import Database
from opentracker.diagnostics import consistency_problems
from opentracker.parser import iter_hands, parse_hand
from opentracker.stats import _net_results, positions

FIXTURES = Path(__file__).parent / "fixtures"


def hands(name):
    errors = []
    out = list(iter_hands((FIXTURES / name).read_text(encoding="utf-8"), on_error=lambda c, e: errors.append(e)))
    assert not errors
    return out


def test_pokerstars_hands():
    cash, dead, spin, mtt = hands("pokerstars.txt")
    for h in (cash, dead, spin, mtt):
        assert h.room == "pokerstars" and h.hero == "Hero" and not h.unknown_lines
        assert consistency_problems(h) == []
    assert (cash.hand_id, cash.format, cash.sb, cash.bb, cash.rake) == ("PS200000000001", "cash", 0.01, 0.02, 0.02)
    assert {k: round(v, 2) for k, v in _net_results(cash).items() if v} == {
        "Player1": -0.06, "Player2": -0.01, "Hero": 0.29, "Player4": -0.24}
    assert positions(cash)["Player4"] == "UTG" and positions(cash)["Hero"] == "BB"
    # "posts small & big blinds": the small blind is dead money, the big blind a live bet
    assert round(_net_results(dead)["Player5"], 2) == -0.03
    assert [a.kind for a in dead.actions if a.player == "Player5"] == ["post_dead", "post_other", "fold"]
    assert dead.shown == {"Player4": "Qd Qc", "Hero": "As Ah"}
    assert (spin.format, spin.tournament_id, spin.buyin, spin.level, spin.bb) == ("expresso", "PS3000000001", 5.0, 1, 20)
    assert (mtt.format, mtt.buyin, mtt.level, mtt.sb, mtt.bb) == ("mtt", 11.0, 5, 50, 100)
    assert _net_results(mtt)["Hero"] == 680
    # stored hands are read again from their text
    assert parse_hand(cash.raw).hand_id == cash.hand_id


def test_ggpoker_hands():
    cash, ko = hands("ggpoker.txt")
    for h in (cash, ko):
        assert h.room == "ggpoker" and h.hero == "Hero" and not h.unknown_lines
        assert consistency_problems(h) == []
    assert (cash.hand_id, cash.format, cash.bb, cash.rake, cash.board) == (
        "GGRC1000000001", "cash", 0.05, 0.03, ["8h", "6c", "2d", "Kd", "3s"])
    assert round(_net_results(cash)["Hero"], 2) == 0.39
    # thousands separators, antes and the level written "Level3(25/50(10))"
    assert (ko.format, ko.tournament_name, ko.buyin, ko.level, ko.sb, ko.bb) == ("mtt", "Bounty Hunters", 5.4, 3, 25, 50)
    assert ko.seats[1] == ("aa11bb22", 2000)
    assert _net_results(ko) == {"aa11bb22": -60, "Hero": -1200, "cc33dd44": 1260}


def test_rooms_are_analysed_apart(tmp_path):
    from opentracker.config import DEFAULT_CONFIG
    from opentracker.web import routes
    from opentracker.web.server import AnalysisApp

    db = Database(tmp_path / "x.db")
    db.add_hands(iter_hands((FIXTURES / "cash_6max.txt").read_text(encoding="utf-8")))
    db.add_hands(hands("pokerstars.txt") + hands("ggpoker.txt"))
    winamax = db.room_counts()["winamax"]
    assert db.room_counts() == {"winamax": winamax, "pokerstars": 4, "ggpoker": 2}
    assert db.format_counts("pokerstars") == {"cash": 2, "expresso": 1, "mtt": 1}
    db.close()
    app = AnalysisApp(tmp_path / "x.db", dict(DEFAULT_CONFIG), table_open=lambda: False)
    routes.install(app)
    _, meta = app.handle("GET", "/api/meta", {"room": "pokerstars"}, None)
    assert (meta["room"], meta["hero"], meta["hands"], meta["currency"]) == ("pokerstars", "Hero", 2, "$")
    assert meta["rooms"]["ggpoker"] == 2 and meta["formats"] == {"cash": 2, "expresso": 1, "mtt": 1}
    _, meta = app.handle("GET", "/api/meta", {"room": "winamax"}, None)
    assert meta["room"] == "winamax" and meta["currency"] == "€" and meta["hands"] == winamax
    _, meta = app.handle("GET", "/api/meta", {"room": "nowhere"}, None)
    counts = meta["rooms"]
    assert meta["room"] == max(counts, key=counts.get)  # the room with the most hands


def test_room_folders(tmp_path, monkeypatch):
    from opentracker import watcher
    hist = tmp_path / "local" / "PokerStars.FR" / "HandHistory"
    (hist / "SomeNick").mkdir(parents=True)
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "local"))
    monkeypatch.delenv("ProgramFiles", raising=False)
    monkeypatch.delenv("ProgramFiles(x86)", raising=False)
    monkeypatch.setenv("APPDATA", str(tmp_path / "roaming"))
    found = watcher.find_room_dirs()
    assert hist in found and watcher.import_dir() in found
    # a GGPoker file dropped in the import folder is read like the others
    (watcher.import_dir() / "GG20260106.txt").write_text((FIXTURES / "ggpoker.txt").read_text(encoding="utf-8"),
                                                        encoding="utf-8")
    db = Database(tmp_path / "x.db")
    w = watcher.HistoryWatcher(db, found)
    monkeypatch.setattr(watcher, "SETTLE_SECONDS", -1)
    assert {h.hand_id for h in w.poll()} == {"GGRC1000000001", "GGTM1000000002"}


@pytest.mark.parametrize("line", ["Player1: shows [Ah Kd]", "Hero: posts the ante 10"])
def test_winamax_parser_untouched(line):
    # a Winamax hand still goes through the Winamax parser
    h = hands("cash_6max.txt")[0]
    assert h.room == "winamax" and h.hand_id[0].isdigit()
