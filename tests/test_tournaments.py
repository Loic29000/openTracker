"""Tournament results read from the summary files Winamax writes."""

import os
import time

from conftest import FIXTURES

from opentracker.db import Database
from opentracker.parser import iter_hands
from opentracker.tournaments import is_summary_file, parse_summary, summarize
from opentracker.watcher import HistoryWatcher

SUMMARIES = FIXTURES / "summaries"


def _read(name_part):
    path = next(p for p in SUMMARIES.iterdir() if name_part in p.name)
    return parse_summary(path.read_text(encoding="utf-8"), path.name)


def test_summary_fields():
    exp = _read("Expresso")
    assert (exp.tournament_id, exp.name, exp.player, exp.format) == ("910000001", "Expresso", "Hero", "expresso")
    assert (exp.cost, exp.fee, exp.prize, exp.rank, exp.entrants) == (5.0, 0.25, 20.0, 1, 3)
    assert exp.started_at == "2026-03-01T20:00:00" and exp.duration == 400 and exp.net == 15.0
    ko = _read("MYSTERY")
    assert ko.name == "MYSTERY KO" and ko.format == "mtt" and ko.cost == 1.0 and ko.fee == 0.1
    assert ko.prize == 1.0 and ko.rank == 145 and ko.duration == 4852 and ko.prizepool == 198.7
    out = _read("Hold_em")
    assert out.prize == 0.0 and out.rank == 28 and out.net == -3.0


def test_not_a_summary():
    assert parse_summary("Winamax Poker - Tournament \"x\" buyIn: 1€ HandId: #1") is None
    assert is_summary_file("20260301_Expresso(1)_real_holdem_no-limit_summary.txt")
    assert not is_summary_file("20260301_Expresso(1)_real_holdem_no-limit.txt")


def test_unfinished_tournament_is_left_out():
    text = next(p for p in SUMMARIES.iterdir() if "Expresso" in p.name).read_text(encoding="utf-8")
    running = "\n".join(l for l in text.splitlines() if not l.startswith(("You finished", "You won")))
    db = Database(":memory:")
    db.save_tournament(parse_summary(running))
    assert db.tournament_rows("Hero") == []


def test_watcher_stores_results_and_summary(tmp_path):
    for p in (p for p in SUMMARIES.iterdir() if "_real_" in p.name):
        (tmp_path / p.name).write_bytes(p.read_bytes())
        old = time.time() - 60
        os.utime(tmp_path / p.name, (old, old))
    db = Database(":memory:")
    watcher = HistoryWatcher(db, [tmp_path])
    assert watcher.poll() == []  # summaries hold no hands
    rows = db.tournament_rows("Hero")
    assert [r["id"] for r in rows] == ["910000003", "910000002", "910000001"]
    s = summarize(rows)
    assert (s["count"], s["cost"], s["prize"], s["net"]) == (3, 9.0, 21.0, 12.0)
    assert s["roi"] == round(100 * 12 / 9, 1) and s["itm"] == 66.7 and s["wins"] == 1
    assert s["curve"] == [15.0, 15.0, 12.0]
    assert [g["buyin"] for g in s["by_buyin"]] == [1.0, 3.0, 5.0]
    # a second pass reads nothing again
    db.conn.execute("DELETE FROM tournaments")
    watcher.poll()
    assert db.tournament_rows("Hero") == []
    # format filter: only Expresso kept
    db2 = Database(":memory:")
    HistoryWatcher(db2, [tmp_path], formats=["expresso"]).poll()
    assert [r["format"] for r in db2.tournament_rows("Hero")] == ["expresso"]
    assert [r["format"] for r in db2.tournament_rows("Hero", formats=["mtt"])] == []


def test_format_comes_from_the_hands():
    db = Database(":memory:")
    db.add_hands(iter_hands((FIXTURES / "tournaments.txt").read_text(encoding="utf-8")))
    text = _read("Hold_em")
    text.tournament_id = "900000002"  # a sit and go in the hand fixture
    db.save_tournament(text)
    assert db.tournament_rows("Hero")[0]["format"] == "sng"


def test_dashboard_includes_tournaments(tmp_path):
    from opentracker.web.routes import _dashboard

    class App:
        cfg = {}

        def __init__(self, db):
            self._db = db

        def db(self):
            return self._db

    db = Database(":memory:")
    db.add_hands(iter_hands((FIXTURES / "cash_6max.txt").read_text(encoding="utf-8")))
    hero = db.heroes()[0]
    for p in (p for p in SUMMARIES.iterdir() if "_real_" in p.name):
        t = parse_summary(p.read_text(encoding="utf-8"), p.name)
        t.player = hero
        db.save_tournament(t)
    from opentracker.config import DEFAULT_CONFIG
    App.cfg = dict(DEFAULT_CONFIG)
    assert _dashboard(App(db), hero)["tournaments"]["count"] == 3
    db.set_scope(["cash"])
    assert _dashboard(App(db), hero)["tournaments"] is None


def test_money_between_players():
    from opentracker.analysis import money_between

    db = Database(":memory:")
    rows = [  # hand, player, net, net_bb
        ("h1", "Hero", -2.0, -4.0), ("h1", "A", 1.9, 3.8),  # heads-up, 0.1 rake
        ("h2", "Hero", 3.0, 6.0), ("h2", "A", -1.0, -2.0), ("h2", "B", -2.0, -4.0),  # hero takes from two
        ("h3", "Hero", -3.0, -6.0), ("h3", "A", 2.0, 4.0), ("h3", "B", 1.0, 2.0),  # split between two
        ("h4", "A", 5.0, 10.0), ("h4", "B", -5.0, -10.0),  # hero not involved
    ]
    db.conn.executemany("INSERT INTO player_hands (hand_id, player, net, net_bb) VALUES (?,?,?,?)", rows)
    out = money_between(db, "Hero")
    # the hero's own net is shared out: the rake of h1 counts as paid to A
    assert out["A"] == (-2.0 + 1.0 - 2.0, -4.0 + 2.0 - 4.0)
    assert out["B"] == (2.0 - 1.0, 4.0 - 2.0)
    assert round(sum(v[0] for v in out.values()), 2) == -2.0 + 3.0 - 3.0
    assert money_between(db, "Hero", ["B"]).keys() == {"B"}


def test_live_session_only_while_playing():
    from datetime import datetime, timedelta, timezone

    from opentracker.dashboard import hero_hands, sessions
    from opentracker.web.routes import live_session

    db = Database(":memory:")
    db.add_hands(iter_hands((FIXTURES / "cash_6max.txt").read_text(encoding="utf-8")))
    hero = db.heroes()[0]
    hands, sess = hero_hands(db, hero), sessions(db, hero)
    last = sess[-1]
    live = live_session(hands, last, now=last.end + timedelta(minutes=5))
    assert live["hands"] == sum(1 for h in hands if h.played_at >= last.start)
    assert round(live["sd"] + live["nsd"], 2) == live["net"]
    assert live_session(hands, last, now=last.end + timedelta(hours=2)) is None
    assert live_session(hands, None, now=datetime.now(timezone.utc)) is None


def test_icm_and_risk_premium():
    from opentracker.icm import icm_equities, needed_equity, risk_premiums

    assert icm_equities([1000, 700], [60, 40]) == [51.7647, 48.2353]
    assert sum(icm_equities([5000, 3000, 2000], [50, 30, 20])) == 100
    assert icm_equities([10, 0], [70, 30]) == [70, 30]
    assert abs(needed_equity([1000, 700], [60, 40], 0, 1) - 0.5) < 1e-9  # heads-up: chips are prizes
    r = risk_premiums([1000, 700, 500], [50, 30, 20])
    assert r["needed"][0][0] is None and all(v > 50 for row in r["needed"] for v in row if v is not None)
    assert r["premium"][1][0] == round(r["needed"][1][0] - 50, 2)


def test_icm_route_refused_while_playing(tmp_path):
    import pytest

    from opentracker.config import DEFAULT_CONFIG
    from opentracker.web import routes
    from opentracker.web.server import AnalysisApp, ApiError

    Database(tmp_path / "x.db").close()
    for open_table in (False, True):
        app = AnalysisApp(tmp_path / "x.db", dict(DEFAULT_CONFIG), table_open=lambda v=open_table: v)
        routes.install(app)
        if open_table:
            with pytest.raises(ApiError) as err:
                app.handle("POST", "/api/equity/icm", {}, {"stacks": [1, 2], "payouts": [1]})
            assert err.value.status == 423
        else:
            _, out = app.handle("POST", "/api/equity/icm", {}, {"stacks": [1000, 700, 500], "payouts": [50, 30, 20]})
            assert len(out["equities"]) == 3
            with pytest.raises(ApiError):
                app.handle("POST", "/api/equity/icm", {}, {"stacks": [1000], "payouts": [50]})
