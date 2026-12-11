"""Push/fold equilibrium and trainer (study material, locked during play)."""

import random

import pytest

from opentracker import pushfold as pf


@pytest.fixture(autouse=True)
def no_disk_cache(monkeypatch, tmp_path):
    monkeypatch.setattr(pf, "_cache_file", lambda p, s, a, extra="": tmp_path / f"{p}_{s:g}_{a:g}{extra}.json")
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


def test_icm_winner_takes_all_is_chip_ev():
    # with a single prize, ICM equity is the share of the chips: same ranges as chip EV
    chips = pf.solve(3, 8, 0.1)
    icm = pf.solve(3, 8, 0.1, payouts=[100])
    for p in range(2):
        assert pf.share(icm.push[p]) == pytest.approx(pf.share(chips.push[p]), abs=0.01)
    assert pf.share(icm.call[0][2]) == pytest.approx(pf.share(chips.call[0][2]), abs=0.01)


def test_icm_bubble_calls_tighter():
    stacks, prizes = [10, 10, 10, 10], [50, 30, 20]  # 4 left, 3 paid
    chips, icm = pf.solve(4, 10, 0.125, stacks), pf.solve(4, 10, 0.125, stacks, prizes)
    assert icm.payouts and chips.payouts is None
    for j in (1, 2, 3):
        assert pf.share(icm.call[0][j]) < pf.share(chips.call[0][j]) - 0.05
    c = pf.chart(4, 10, 0.125, 3, against=0, stacks=stacks, payouts=prizes)
    assert c["unit"] == "icm" and sum(c["equities"]) == pytest.approx(100, abs=0.1)
    assert pf.chart(4, 10, 0.125, 0)["unit"] == "bb"


def test_unequal_stacks():
    # the short stack covers nobody: whoever calls it risks only its stack
    spot = pf.solve(3, 10, 0, stacks=[20, 4, 20])
    assert spot.stacks == [20, 4, 20] and spot.pot(0, 1) == 4 + 4 + 1
    assert pf.share(spot.call[1][2]) > pf.share(spot.call[0][2])  # calling the short stack costs less
    with pytest.raises(ValueError):
        pf.solve(3, 10, 0, stacks=[10, 10])
    with pytest.raises(ValueError):
        pf.solve(3, 10, 0, payouts=[50, 30, 20, 10])


def test_icm_route(tmp_path):
    from opentracker.config import DEFAULT_CONFIG
    from opentracker.db import Database
    from opentracker.web import routes
    from opentracker.web.server import AnalysisApp, ApiError

    Database(tmp_path / "x.db").close()
    app = AnalysisApp(tmp_path / "x.db", dict(DEFAULT_CONFIG), table_open=lambda: False)
    routes.install(app)
    q = {"players": "3", "ante": "0", "seat": "2", "against": "0", "stacks": "12, 6, 9", "payouts": "65; 35"}
    _, c = app.handle("GET", "/api/equity/pushfold", q, None)
    assert c["unit"] == "icm" and c["stacks"] == [12, 6, 9] and len(c["equities"]) == 3
    for bad in ({"stacks": "12, 6"}, {"stacks": "12, 6, 90"}, {"payouts": "50, 30, 20, 10"}, {"payouts": "-5"}):
        with pytest.raises(ApiError) as err:
            app.handle("GET", "/api/equity/pushfold", {**q, **bad}, None)
        assert err.value.status == 400


def test_icm_trainer_spots():
    rng = random.Random(7)
    assert pf.icm_table("sng", 3) == pf.icm_table("sng", 3)  # a fixed set of tables, solved once
    for game in pf.ICM_GAMES:
        players, stacks, prizes, _ = pf.icm_table(game, 0)
        assert len(stacks) == players and len(prizes) <= players
    s = pf.trainer_spot("sng", "easy", "both", rng, model="icm")
    assert s["unit"] == "icm" and len(s["stacks"]) == s["players"] and sum(s["prizes"]) == pytest.approx(100, abs=0.1)
    assert 0 < s["equity"] < 100 and abs(s["ev"]) >= 100 * pf.ICM_LEVELS["easy"] or s["best"] in ("push", "call", "fold")
    assert s["best"] == (("push" if s["kind"] == "push" else "call") if s["ev"] > 0 else "fold")
    with pytest.raises(ValueError):
        pf.trainer_spot("hu", "easy", "push", rng, model="icm")  # heads-up: ICM changes nothing
    with pytest.raises(ValueError):
        pf.trainer_spot("sng", "easy", "push", rng, model="cash")


def test_bounties():
    stacks = [10] * 6
    plain, ko = pf.solve(6, 10, 0.125, stacks), pf.solve(6, 10, 0.125, stacks, bounties=[3] * 6)
    assert ko.bounties and plain.bounties is None
    assert pf.share(ko.call[0][5]) > pf.share(plain.call[0][5]) + 0.1  # a bounty to win: call wider
    # only a player who covers the other collects the bounty
    spot = pf.Spot(3, 10, 0, [20, 6, 20], bounties=[3, 4, 5])
    base = pf.Spot(3, 10, 0, [20, 6, 20])
    assert spot.win[0, 1][0] == base.win[0, 1][0] + 4      # seat 0 busts seat 1
    assert spot.lose[0, 1][1] == base.lose[0, 1][1]        # seat 1 cannot bust seat 0
    assert spot.win[0, 2][0] == base.win[0, 2][0] + 5 and spot.lose[0, 2][2] == base.lose[0, 2][2] + 3  # equal stacks
    with pytest.raises(ValueError):
        pf.solve(3, 10, 0, payouts=[65, 35], bounties=[1, 1, 200])  # more than the prize pool
    with pytest.raises(ValueError):
        pf.solve(3, 10, 0, bounties=[1, 1])


def test_bounty_trainer_spots():
    rng = random.Random(3)
    assert pf.ko_table("mtt", 2) == pf.ko_table("mtt", 2)
    s = pf.trainer_spot("sng", "easy", "both", rng, model="bounty")
    assert s["unit"] == "bb" and len(s["bounties"]) == len(s["stacks"]) == s["players"] == 6
    assert s["best"] == (("push" if s["kind"] == "push" else "call") if s["ev"] > 0 else "fold")
    with pytest.raises(ValueError):
        pf.trainer_spot("expresso", "easy", "push", rng, model="bounty")


def test_bounty_chart_route(tmp_path):
    from opentracker.config import DEFAULT_CONFIG
    from opentracker.db import Database
    from opentracker.web import routes
    from opentracker.web.server import AnalysisApp, ApiError

    Database(tmp_path / "x.db").close()
    app = AnalysisApp(tmp_path / "x.db", dict(DEFAULT_CONFIG), table_open=lambda: False)
    routes.install(app)
    q = {"players": "3", "ante": "0", "seat": "2", "against": "1", "stacks": "20, 6, 20", "bounties": "3, 3, 3"}
    _, c = app.handle("GET", "/api/equity/pushfold", q, None)
    assert c["bounties"] == [3, 3, 3] and c["unit"] == "bb"
    _, plain = app.handle("GET", "/api/equity/pushfold", {**q, "bounties": ""}, None)
    assert plain["bounties"] is None and c["range"] > plain["range"]  # the BB covers the short stack: calls wider
    for bad in ({"bounties": "3, 3"}, {"bounties": "3, 3, 300"}, {"payouts": "65, 35", "bounties": "5, 5, 150"}):
        with pytest.raises(ApiError) as err:
            app.handle("GET", "/api/equity/pushfold", {**q, **bad}, None)
        assert err.value.status == 400


def test_icm_with_bounties():
    stacks, prizes = [12, 6, 9], [65, 35]
    icm = pf.solve(3, 10, 0, stacks, prizes)
    ko = pf.solve(3, 10, 0, stacks, prizes, bounties=[10, 10, 10])  # each bounty: 10 % of the prize pool
    assert ko.bounties == (0.1, 0.1, 0.1) or list(ko.bounties) == [0.1, 0.1, 0.1]
    assert ko.win[0, 1][0] == pytest.approx(icm.win[0, 1][0] + 0.1)  # seat 0 covers seat 1
    assert ko.lose[0, 1][1] == pytest.approx(icm.lose[0, 1][1])      # seat 1 does not cover seat 0
    assert pf.share(ko.call[1][2]) > pf.share(icm.call[1][2])          # the BB covers the short stack
    c = pf.chart(3, 10, 0, 2, against=1, stacks=stacks, payouts=prizes, bounties=[10, 10, 10])
    assert c["unit"] == "icm" and c["bounties"] == [10, 10, 10]
    s = pf.trainer_spot("sng", "easy", "both", random.Random(5), model="icm_bounty")
    assert s["unit"] == "icm" and len(s["bounties"]) == s["players"] and all(0 < b < 20 for b in s["bounties"])


def test_progressive_bounties():
    stacks = [20, 6, 20]
    fixed = pf.solve(3, 10, 0, stacks, bounties=[6, 6, 6])
    pko = pf.solve(3, 10, 0, stacks, bounties=[6, 6, 6], progressive=True)
    plain = pf.solve(3, 10, 0, stacks)
    assert pko.progressive == pf.PKO_CASH_SHARE and fixed.progressive is None
    # in chips, only the cash half counts: between no bounty and a fixed bounty
    assert pko.win[0, 1][0] == pytest.approx(plain.win[0, 1][0] + 3)
    assert pf.share(plain.call[1][2]) < pf.share(pko.call[1][2]) < pf.share(fixed.call[1][2])
    # with ICM, the half on your own head counts for your chance of winning (share of the chips)
    icm = pf.Spot(3, 10, 0, [12, 6, 9], payouts=[0.65, 0.35], bounties=[0.1, 0.1, 0.1], progressive=0.5)
    base = pf.Spot(3, 10, 0, [12, 6, 9], payouts=[0.65, 0.35])
    # the BTN (12) busts the SB (6): BTN 12 - 6 + pot 13 = 19, SB 0, BB 9 - 1 = 8
    gain = icm.win[0, 1][0] - base.win[0, 1][0]
    assert gain == pytest.approx(0.05 + 0.05 * 19 / 27)  # half in cash, half on the head times the chance to win
    c = pf.chart(3, 10, 0, 2, against=1, stacks=stacks, bounties=[6, 6, 6], progressive=True)
    assert c["progressive"] is True


def test_pko_trainer_spots():
    rng = random.Random(9)
    for model in ("bounty", "icm_bounty"):
        s = pf.trainer_spot("sng", "easy", "both", rng, model=model, progressive=True)
        assert s["progressive"] is True and s["bounties"]
        assert s["best"] == (("push" if s["kind"] == "push" else "call") if s["ev"] > 0 else "fold")
    s = pf.trainer_spot("sng", "easy", "both", rng, model="bounty")
    assert s["progressive"] is False
    assert pf.trainer_spot("hu", "easy", "push", rng, progressive=True)["progressive"] is False  # no bounties: nothing to change


def test_mixed_bounty_spots():
    rng = random.Random(11)
    kinds = {pf.trainer_spot("sng", "easy", "both", rng, model="bounty", progressive="mixed")["progressive"] for _ in range(12)}
    assert kinds == {True, False}  # both kinds come up
    with pytest.raises(ValueError):
        pf.trainer_spot("sng", "easy", "both", rng, model="bounty", progressive="sometimes")


def test_trainer_history(tmp_path, monkeypatch):
    from opentracker import trainer_history as th
    from opentracker.config import DEFAULT_CONFIG
    from opentracker.db import Database
    from opentracker.web import routes
    from opentracker.web.server import AnalysisApp, ApiError

    monkeypatch.setattr(th, "_path", lambda: tmp_path / "history.json")
    assert th.summary() == {"total": 0, "models": [], "kinds": [], "seats": [], "weakest": None}
    for k in range(12):
        th.record("chips", "push", "SB", k % 3 == 0, 0 if k % 3 == 0 else 0.5)
        th.record("icm_bounty", "call", "BB", True, 0)
    th.record("icm", "call", "BB", False, 0.25)
    s = th.summary()
    assert s["total"] == 25
    assert [r["name"] for r in s["models"]] == ["chips", "icm", "icm_bounty"]
    sb = next(r for r in s["seats"] if r["name"] == "SB")
    assert (sb["n"], sb["right"], sb["bb"], sb["icm"]) == (12, 4, 4.0, 0)
    bb = next(r for r in s["seats"] if r["name"] == "BB")
    assert (bb["n"], bb["icm"]) == (13, 0.25)
    assert s["weakest"]["kind"] == "push" and s["weakest"]["seat"] == "SB"
    for bad in (("cash", "push", "SB"), ("chips", "raise", "SB"), ("chips", "push", "UTG+9")):
        with pytest.raises(ValueError):
            th.record(*bad, True, 0)
    with pytest.raises(ValueError):
        th.record("chips", "push", "SB", False, -1)

    Database(tmp_path / "x.db").close()
    app = AnalysisApp(tmp_path / "x.db", dict(DEFAULT_CONFIG), table_open=lambda: False)
    routes.install(app)
    app.handle("POST", "/api/equity/trainer/result", {}, {"model": "bounty", "kind": "call", "seat": "CO", "right": False, "cost": 1.5})
    _, h = app.handle("GET", "/api/equity/trainer/history", {}, None)
    assert h["total"] == 26
    with pytest.raises(ApiError):
        app.handle("POST", "/api/equity/trainer/result", {}, {"model": "bounty", "kind": "call", "seat": "XX"})
    _, h = app.handle("POST", "/api/equity/trainer/history/reset", {}, None)
    assert h["total"] == 0
    playing = AnalysisApp(tmp_path / "x.db", dict(DEFAULT_CONFIG), table_open=lambda: True)
    routes.install(playing)
    with pytest.raises(ApiError) as err:
        playing.handle("GET", "/api/equity/trainer/history", {}, None)
    assert err.value.status == 423
