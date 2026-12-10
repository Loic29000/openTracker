import pytest
from conftest import FIXTURES

from opentracker.db import Database
from opentracker.field import _z, compare
from opentracker.parser import iter_hands


@pytest.fixture
def db(tmp_path):
    d = Database(tmp_path / "f.db")
    for name in ("cash_6max.txt", "winamax_real.txt"):
        d.add_hands(iter_hands((FIXTURES / name).read_text(encoding="utf-8")))
    return d


def test_hero_against_the_field(db):
    r = compare(db, "Hero", min_sample=1)
    assert r["hands"] == 11 and r["field_hands"] > 11
    vpip = next(x for x in r["rows"] if x["stat"] == "vpip" and not x["position"])
    hero = db.totals(["Hero"])["Hero"]
    assert vpip["hero_den"] == hero["hands"] and vpip["hero_num"] == hero["vpip"]
    assert vpip["gap"] == pytest.approx(vpip["hero"] - vpip["field"], abs=0.11)
    assert vpip["opportunity"] == "hands"
    zs = [abs(x["z"]) for x in r["rows"]]
    assert zs == sorted(zs, reverse=True)
    assert compare(db, "Hero")["rows"] == []  # 20 opportunities needed by default


def test_z_score():
    assert _z(0.5, 100, 0.5, 100) == 0
    assert _z(0.6, 400, 0.4, 400) > 5
