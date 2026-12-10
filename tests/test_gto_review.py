import pytest
from conftest import FIXTURES

from opentracker.config import DEFAULT_CONFIG
from opentracker.db import Database
from opentracker.gto_review import build_reviews, review_hand, summary
from opentracker.parser import iter_hands
from opentracker.web.server import AnalysisApp, ApiError


@pytest.fixture(scope="module")
def hands():
    return {h.hand_id.split("-")[1]: h
            for name in ("cash_6max.txt", "winamax_real.txt")
            for h in iter_hands((FIXTURES / name).read_text(encoding="utf-8"))}


def verdicts(r):
    return [(d["spot"], d["action"], d["verdict"]) for d in r["decisions"]]


def test_preflop_verdicts(hands):
    # SB calling A5o vs a steal: the reference 3-bets or folds -> too loose
    r = review_hand(hands["1046"], "Hero")
    assert verdicts(r) == [("sb_vs_btn", "call", "too loose")] and r["status"] == "too loose"
    # BB defending KJo against the button: ok
    assert verdicts(review_hand(hands["858"], "Hero"))[0] == ("bb_vs_btn", "call", "ok")
    # fold de 72o UTG : conforme ; situations non couvertes (3-bet devant soi) : rien
    assert verdicts(review_hand(hands["1001"], "Hero")) == [("rfi_utg", "fold", "ok")]
    assert review_hand(hands["1002"], "Hero")["decisions"] == []


def test_cbet_review(hands):
    r = review_hand(hands["874"], "Hero")
    assert r["decisions"][0]["verdict"] == "ok"  # 3-bet AKo from the SB
    cbet = r["decisions"][1]
    assert cbet["spot"] == "cbet" and cbet["texture"] == "high dry" and cbet["action"] == "bet 50 %"
    assert cbet["verdict"] == "ok"


def test_too_tight_open():
    text = (FIXTURES / "cash_6max.txt").read_text(encoding="utf-8").split("\n\n\n")[0]
    hand = next(iter_hands(text.replace("Dealt to Hero [7h 2d]", "Dealt to Hero [Ah Ad]")))
    r = review_hand(hand, "Hero")
    assert r["decisions"][0]["verdict"] == "too tight" and r["decisions"][0]["reference"]["raise"] == 100


def test_summary_and_filters(tmp_path):
    db = Database(tmp_path / "f.db")
    for name in ("cash_6max.txt", "winamax_real.txt"):
        db.add_hands(iter_hands((FIXTURES / name).read_text(encoding="utf-8")))
    assert build_reviews(db, "Hero") == 11 and build_reviews(db, "Hero") == 0  # en cache
    s = summary(db, "Hero")
    assert s["totals"]["decisions"] >= 7 and s["totals"]["too loose"] == 1
    sb = next(x for x in s["spots"] if x["title"].startswith("SB vs"))
    assert sb["top_deviations"][0] == {"hand": "A5o", "count": 1, "verdict": "too loose"}
    db.close()
    app = AnalysisApp(tmp_path / "f.db", dict(DEFAULT_CONFIG))
    _, h = app.handle("GET", "/api/hands", {"gto": "deviation"}, None)
    assert [x["hand_id"].split("-")[1] for x in h["items"]] == ["1046"] and h["items"][0]["gto"] == "too loose"
    _, all_ = app.handle("GET", "/api/hands", {}, None)
    assert any(x["gto"] == "ok" for x in all_["items"])
    blocked = AnalysisApp(tmp_path / "f.db", dict(DEFAULT_CONFIG), table_open=lambda: True)
    _, during = blocked.handle("GET", "/api/hands", {}, None)
    assert all(x["gto"] is None for x in during["items"])  # no verdict during play
    for path, q in (("/api/hands", {"gto": "deviation"}), ("/api/gto/review_summary", {})):
        with pytest.raises(ApiError):
            blocked.handle("GET", path, q, None)
