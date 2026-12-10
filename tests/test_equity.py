import pytest
from conftest import FIXTURES

from opentracker.equity import describe, equity, evaluate, parse_cards


def p(text):
    return parse_cards(text)


@pytest.mark.parametrize("cards, name", [
    ("Ah 2d 3c 4s 5h 9d Kc", "straight"),
    ("Ah Kh Qh Jh Th 2c 3d", "straight flush"),
    ("As Ad Ah Kd Kc 2c 2d", "full house"),
    ("As Ad Ah Ac Kc 2c 2d", "four of a kind"),
    ("2h 5h 9h Jh Kh Ac Ad", "flush"),
    ("Ah Ad Kc Kd 2s 7c 9d", "two pair"),
    ("Ah Kd 7c 5s 2h", "high card"),
])
def test_categories(cards, name):
    assert describe(p(cards)) == name


def test_ordering():
    assert evaluate(p("Ah 2d 3c 4s 5h")) < evaluate(p("2h 3d 4c 5s 6h"))  # the wheel is the lowest straight
    assert evaluate(p("Ah Ad Kc Kd 2s")) > evaluate(p("Ah Ad Qc Qd Ks"))
    assert evaluate(p("Ah Ad Kc Qd Js")) > evaluate(p("Ah Ad Kc Qd Ts"))  # kicker
    assert evaluate(p("Ah Kh Qh Jh 9h")) == evaluate(p("As Ks Qs Js 9s"))  # couleurs identiques


def test_parse_cards():
    assert p("AhKd") == ["Ah", "Kd"] and p("ah, kd") == ["Ah", "Kd"] and p("10h 9c") == ["Th", "9c"]
    with pytest.raises(ValueError):
        p("Ah Ah")
    with pytest.raises(ValueError):
        p("Zz")


def test_equity_known_values():
    r = equity([p("Ah As"), p("Kd Kc")], trials=20000, seed=1)
    assert r["method"] == "simulation" and r["players"][0]["equity"] == pytest.approx(0.82, abs=0.012)
    r = equity([p("Ah As"), p("Kd Kc")], board=p("2c 7d 9s"))
    assert r["method"] == "exact" and r["boards"] == 990
    # KK wins with a king and no ace (2 x 43 + 1 K-K case) out of 990 boards
    assert r["players"][1]["win"] == pytest.approx(83 / 990)
    r = equity([p("Ah Kh"), p("Ad Kd")], board=p("2c 7s 9c"))
    assert r["players"][0]["tie"] > 0.9 and r["players"][0]["equity"] == pytest.approx(0.5, abs=0.03)
    with pytest.raises(ValueError):
        equity([p("Ah As")])
    with pytest.raises(ValueError):
        equity([p("Ah As"), p("Ah Kd")])


def test_allin_ev_on_real_hands():
    from opentracker.allin import allin_ev, allin_situation
    from opentracker.parser import iter_hands
    hands = {h.hand_id.split("-")[1]: h
             for name in ("cash_6max.txt", "winamax_real.txt")
             for h in iter_hands((FIXTURES / name).read_text(encoding="utf-8"))}
    # AK against trips on the turn: no chance, EV = real result
    r = allin_ev(hands["874"], "Hero")
    assert r["equity"] == 0 and r["ev"] == pytest.approx(-2.0) and r["opponents"] == ["9s 9d"]
    # trips against AK on the turn, seen from the winner: EV = real win, rake pro rata
    r = allin_ev(hands["1003"], "Dave")
    assert r["equity"] == 1 and r["ev"] == pytest.approx(1.93, abs=0.01)
    # all-in on the river or unknown cards: no all-in EV
    assert allin_situation(hands["962"], "Joueur3") is None
    assert allin_situation(hands["1001"], "Bob") is None


def test_report_curves():
    from opentracker.allin import hero_allin_report
    from opentracker.db import Database
    from opentracker.parser import iter_hands
    db = Database(":memory:")
    for name in ("cash_6max.txt", "winamax_real.txt"):
        db.add_hands(iter_hands((FIXTURES / name).read_text(encoding="utf-8")))
    r = hero_allin_report(db, "Hero")
    assert len(r["curve_actual"]) == len(r["curve_ev"]) == 12
    assert r["actual"] == pytest.approx(r["curve_actual"][-1])
    assert [a["hand_id"].split("-")[1] for a in r["allins"]] == ["874"]
    assert hero_allin_report(db, "Hero") == r  # second call served from the cache
