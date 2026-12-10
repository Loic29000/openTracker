from datetime import datetime, timedelta, timezone

import pytest

from opentracker.db import Database
from opentracker.session_guard import Guard, clean_limits, current_session, reached

NOW = datetime(2026, 12, 1, 22, 0, tzinfo=timezone.utc)


def add(db, minutes_ago, net_bb, n=[0]):
    n[0] += 1
    when = (NOW - timedelta(minutes=minutes_ago)).replace(tzinfo=None).isoformat()
    hid = f"h{n[0]}"
    db.conn.execute("INSERT INTO hands (hand_id, table_name, played_at, sb, bb, max_seats, hero) VALUES (?,?,?,?,?,?,?)",
                    (hid, "T1", when, 0.01, 0.02, 6, "Hero"))
    db.conn.execute("INSERT INTO player_hands (hand_id, player, hands, net, net_bb) VALUES (?,?,?,?,?)",
                    (hid, "Hero", 1, net_bb * 0.02, net_bb))


@pytest.fixture
def db(tmp_path):
    d = Database(tmp_path / "g.db")
    add(d, 300, 50)  # older session: not counted
    for i, v in enumerate([20, 30, -100, -150, 10]):  # running session, 5 hands
        add(d, 50 - 10 * i, v)
    d.conn.commit()
    return d


def test_current_session_and_drawdown(db):
    s = current_session(db, "Hero", now=NOW)
    assert s.hands == 5 and s.net_bb == pytest.approx(-190)
    assert s.peak_bb == 50 and s.drawdown_bb == pytest.approx(250)
    assert round(s.minutes) == 40
    assert current_session(db, "Hero", now=NOW + timedelta(hours=2)) is None  # session over


def test_limits_and_alerts_fire_once(db):
    s = current_session(db, "Hero", now=NOW)
    limits = clean_limits({"enabled": True, "loss_bb": 150, "drawdown_bb": "300", "hands": 5, "win_bb": ""})
    assert limits["drawdown_bb"] == 300 and limits["win_bb"] is None and limits["hands"] == 5
    assert {r["key"] for r in reached(s, limits)} == {"loss_bb", "hands"}
    assert "limit 150 bb" in reached(s, limits)[0]["text"]
    assert reached(s, {**limits, "enabled": False}) == []
    g = Guard()
    assert len(g.check(s, limits)) == 2
    assert g.check(s, limits) == []  # already given


def test_bad_limits_refused():
    with pytest.raises(ValueError):
        clean_limits({"loss_bb": -5})
    with pytest.raises(ValueError):
        clean_limits({"loss_bb": "lots"})
