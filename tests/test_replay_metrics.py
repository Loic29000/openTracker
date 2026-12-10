from conftest import FIXTURES

from opentracker.parser import iter_hands
from opentracker.replay import _spr, decision_metrics, replay


def test_metrics_formulas():
    assert decision_metrics("bet", 10, 0, 5, 0) == {"size_pct": 50, "mdf": 67}
    assert decision_metrics("call", 15, 5, 5, 0) == {"pot_odds": 25}
    assert decision_metrics("raise", 15, 5, 20, 15) == {"size_pct": 75, "mdf": 57}
    assert decision_metrics("check", 10, 0, 0, 0) == {}
    assert _spr({"A": 100, "B": 40, "C": 300}, ["A", "C"], "A", 20) == 5.0
    assert _spr({"A": 100, "B": 40, "C": 300}, ["B", "C"], "A", 20) == 2.0


def test_replay_steps_carry_metrics():
    hand = next(iter_hands((FIXTURES / "cash_6max.txt").read_text(encoding="utf-8")))
    steps = replay(hand)["steps"]
    flop_bet = next(s for s in steps if s["street"] == "flop" and s.get("action") == "bet")
    # Bob bets 0.08 into 0.15 (0.06 + 0.06 + 0.01 + 0.02)
    assert flop_bet["metrics"] == {"size_pct": 53, "mdf": 65}
    call = next(s for s in steps if s["street"] == "flop" and s.get("action") == "call")
    assert call["metrics"]["pot_odds"] == 26  # 0.08 to win 0.23
    flop = next(s for s in steps if s["kind"] == "street" and s["street"] == "flop")
    assert flop["metrics"]["spr"] > 0
    assert all("metrics" not in s for s in replay(hand, metrics=False)["steps"])
