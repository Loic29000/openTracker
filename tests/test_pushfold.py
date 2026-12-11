"""Push/fold equilibrium and trainer (study material, locked during play)."""

import random

import pytest

from opentracker import pushfold as pf


@pytest.fixture(autouse=True)
def no_disk_cache(monkeypatch, tmp_path):
    monkeypatch.setattr(pf, "_cache_file", lambda p, s, a: tmp_path / f"{p}_{s:g}_{a:g}.json")
    pf._memory.clear()
    yield
    pf._memory.clear()


def test_hand_classes_and_seats():
    assert pf.CLASSES[0] == "AA" and pf.CLASSES[1] == "AKs" and pf.CLASSES[13] == "AKo" and pf.CLASSES[168] == "22"
    assert sum(pf.COMBOS) == 1326
    assert pf.positions(2) == ["SB", "BB"] and pf.positions(3) == ["BTN", "SB", "BB"]
    assert pf.positions(9) == ["UTG", "UTG+1", "UTG+2", "LJ", "HJ", "CO", "BTN", "SB", "BB"]
    assert pf.posts(3, 0.1) == [0.1, 0.6, 1.1]


def test_equity_table():
    eq = pf.equity_vs([1.0 if n == "KK" else 0.0 for n in pf.CLASSES])
    assert 0.80 < eq[pf.INDEX["AA"]] < 0.84
    assert 0.10 < eq[pf.INDEX["72o"]] < 0.15
    everything = pf.equity_vs([1.0] * 169)
    assert 0.84 < everything[pf.INDEX["AA"]] < 0.86 and everything[pf.INDEX["72o"]] < 0.36


def test_heads_up_equilibrium_matches_known_charts():
    spot = pf.solve(2, 10, 0)
    push, call = pf.share(spot.push[0]), pf.share(spot.call[0][1])
    assert 0.54 < push < 0.62 and 0.34 < call < 0.42  # about 58 % and 38 % at 10 bb
    assert spot.push[0][pf.INDEX["AA"]] == pytest.approx(1, abs=0.01)
    assert spot.call[0][1][pf.INDEX["72o"]] == pytest.approx(0, abs=0.01)
    # shorter stacks push more
    assert pf.share(pf.solve(2, 4, 0).push[0]) > push


def test_chart_and_cache(monkeypatch):
    c = pf.chart(3, 8, 0, 0)
    assert c["seat"] == "BTN" and c["against"] is None and len(c["cells"]) == 169
    assert 0 < c["range"] < 100 and 0 < c["fold_equity"] < 100
    aa = next(x for x in c["cells"] if x["hand"] == "AA")
    assert aa["freq"] > 0.99 and aa["ev"] > 0
    call = pf.chart(3, 8, 0, 2, against=1)
    assert call["seat"] == "BB" and call["against"] == "SB" and call["fold_equity"] is None
    with pytest.raises(ValueError):
        pf.chart(3, 8, 0, 2)  # the BB never opens
    with pytest.raises(ValueError):
        pf.chart(3, 8, 0, 0, against=1)
    # saved on disk, read back without solving again
    pf._memory.clear()

    def no_solving(self, rounds):
        raise AssertionError("solved again")

    monkeypatch.setattr(pf.Spot, "solve", no_solving)
    again = pf.chart(3, 8, 0, 0)
    assert [x["hand"] for x in again["cells"]] == [x["hand"] for x in c["cells"]]
    assert all(abs(a["freq"] - b["freq"]) <= 0.0015 for a, b in zip(again["cells"], c["cells"]))


def test_trainer_spots():
    rng = random.Random(4)
    for game in ("hu", "expresso"):
        for situation in ("push", "call", "both"):
            s = pf.trainer_spot(game, "easy", situation, rng)
            assert s["kind"] in ("push", "call") and (situation == "both" or s["kind"] == situation)
            assert abs(s["ev"]) >= 1.0 and s["best"] in ("push", "call", "fold")
            assert (s["best"] == "fold") == (s["ev"] <= 0)
            assert len(s["cards"].split()) == 2 and s["seat"] in s["positions"]
    with pytest.raises(ValueError):
        pf.trainer_spot("cash", "easy", "push")


def test_routes_refused_while_playing(tmp_path):
    from opentracker.config import DEFAULT_CONFIG
    from opentracker.db import Database
    from opentracker.web import routes
    from opentracker.web.server import AnalysisApp, ApiError

    Database(tmp_path / "x.db").close()
    free = AnalysisApp(tmp_path / "x.db", dict(DEFAULT_CONFIG), table_open=lambda: False)
    routes.install(free)
    _, c = free.handle("GET", "/api/equity/pushfold", {"players": "2", "stack": "10", "ante": "0", "seat": "0"}, None)
    assert c["seat"] == "SB"
    _, s = free.handle("GET", "/api/equity/trainer", {"game": "hu", "level": "hard", "situation": "call"}, None)
    assert s["kind"] == "call"
    with pytest.raises(ApiError):
        free.handle("GET", "/api/equity/pushfold", {"players": "12"}, None)
    playing = AnalysisApp(tmp_path / "x.db", dict(DEFAULT_CONFIG), table_open=lambda: True)
    routes.install(playing)
    for path in ("/api/equity/pushfold", "/api/equity/trainer"):
        with pytest.raises(ApiError) as err:
            playing.handle("GET", path, {}, None)
        assert err.value.status == 423
