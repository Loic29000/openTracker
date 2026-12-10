"""What openTracker does while you play, held in place by tests (see docs/fair-play.md).

- Study material (reference ranges, GTO review, postflop guidelines, equity) is
  refused while a Winamax table is open; so are the replayer's decision figures.
- No module sends input to another program, captures the screen or reads
  another process's memory.
- Only the optional update check (updates.py) talks to the internet.
"""

import re
from pathlib import Path

import pytest
from conftest import FIXTURES

from opentracker.config import DEFAULT_CONFIG
from opentracker.db import Database
from opentracker.parser import iter_hands
from opentracker.web.server import AnalysisApp, ApiError

SOURCE = Path(__file__).resolve().parents[1] / "opentracker"
STUDY_ROUTES = re.compile(r"/api/(gto|equity)")


@pytest.fixture
def playing(tmp_path):
    db = Database(tmp_path / "p.db")
    db.add_hands(iter_hands((FIXTURES / "cash_6max.txt").read_text(encoding="utf-8")))
    db.close()
    return AnalysisApp(tmp_path / "p.db", dict(DEFAULT_CONFIG), table_open=lambda: True)


def test_every_study_route_is_locked_during_play(playing):
    from opentracker.web import routes
    routes.install(playing)
    study = [key for key in playing.routes if STUDY_ROUTES.search(key)]
    assert len(study) >= 6
    for key in study:
        method, path = key.split(" ", 1)
        with pytest.raises(ApiError) as err:
            playing.handle(method, path.replace("*", "x"), {"id": "rfi_utg", "board": "AhKd2c"},
                           {"hands": ["AhAs", "KdKc"], "board": ""})
        assert err.value.status == 423, key


def test_no_decision_figures_or_verdicts_during_play(playing):
    _, hands = playing.handle("GET", "/api/hands", {}, None)
    assert hands["items"] and all(h["gto"] is None for h in hands["items"])
    with pytest.raises(ApiError):
        playing.handle("GET", "/api/hands", {"gto": "deviation"}, None)
    _, hand = playing.handle("GET", f"/api/hand/{hands['items'][0]['hand_id']}", {}, None)
    assert all("metrics" not in s for s in hand["steps"])


def _sources():
    return [(p, p.read_text(encoding="utf-8")) for p in SOURCE.rglob("*.py")]


def test_no_input_capture_or_memory_access():
    banned = re.compile(r"SendInput|keybd_event|mouse_event|PostMessage|SendMessage|SetForegroundWindow|"
                        r"BitBlt|grabWindow|ImageGrab|ReadProcessMemory|pyautogui|pywinauto|uiautomation")
    found = [f"{p.name}: {m.group(0)}" for p, text in _sources() for m in banned.finditer(text)]
    assert found == []


def test_only_the_update_check_goes_online():
    network = re.compile(r"urlopen|http\.client|import requests|import socket|from socket|aiohttp|httpx")
    users = sorted({p.name for p, text in _sources() if network.search(text)})
    assert users == ["updates.py"]
