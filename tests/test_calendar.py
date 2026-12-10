from datetime import timezone

from conftest import FIXTURES

from opentracker import analysis
from opentracker.config import DEFAULT_CONFIG
from opentracker.db import Database
from opentracker.parser import iter_hands
from opentracker.web.server import AnalysisApp


def make_app(tmp_path):
    db = Database(tmp_path / "c.db")
    for name in ("cash_6max.txt", "winamax_real.txt"):
        db.add_hands(iter_hands((FIXTURES / name).read_text(encoding="utf-8")))
    db.close()
    return AnalysisApp(tmp_path / "c.db", dict(DEFAULT_CONFIG))


def test_calendar_days_and_hands_filter(tmp_path, monkeypatch):
    monkeypatch.setattr(analysis, "LOCAL_TZ", timezone.utc)
    app = make_app(tmp_path)
    _, cal = app.handle("GET", "/api/calendar", {}, None)
    days = cal["days"]
    assert sum(d["hands"] for d in days) == 11
    _, d = app.handle("GET", "/api/dashboard", {}, None)
    assert sum(x["net"] for x in days) == __import__("pytest").approx(d["kpis"]["net"], abs=0.02)
    first = days[0]
    _, hands = app.handle("GET", "/api/hands", {"day_from": first["day"], "day_to": first["day"]}, None)
    assert hands["total"] == first["hands"]
    _, curve = app.handle("GET", "/api/calendar/curve", {"day_from": first["day"], "day_to": first["day"]}, None)
    assert len(curve["total"]) == first["hands"] + 1


def test_day_start_keeps_late_hands_on_the_previous_day(monkeypatch):
    monkeypatch.setattr(analysis, "LOCAL_TZ", timezone.utc)
    assert analysis._play_day("2026-11-21T03:10:00", 5) == "2026-11-20"
    assert analysis._play_day("2026-11-21T06:10:00", 5) == "2026-11-21"
    start, end = analysis.day_bounds("2026-11-20", "2026-11-20", 5)
    assert start == "2026-11-20T05:00:00" and end == "2026-11-21T05:00:00"
