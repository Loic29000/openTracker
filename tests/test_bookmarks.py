import json
import re
import urllib.error
from pathlib import Path

import pytest

from opentracker import bookmarks

ITEM = {"name": "Sessions · Winamax · Cash games", "view": "sessions", "room": "winamax", "fmt": "cash"}


@pytest.fixture
def appdata(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    return tmp_path


def test_clean_keeps_valid_items():
    assert bookmarks.clean([ITEM, {"name": " Home ", "view": "dashboard"}]) == [
        ITEM, {"name": "Home", "view": "dashboard", "room": "", "fmt": ""}]


@pytest.mark.parametrize("items", [
    "nope", [1], [{"name": "", "view": "sessions"}], [{"name": "x", "view": ""}],
    [{"name": "x", "view": "../etc"}], [{"name": "x", "view": "a", "room": "<b>"}],
    [ITEM] * (bookmarks.MAX_BOOKMARKS + 1),
])
def test_clean_rejects_bad_items(items):
    with pytest.raises(ValueError):
        bookmarks.clean(items)


def test_save_and_load(appdata):
    assert bookmarks.load() == []
    assert bookmarks.save([ITEM]) == [ITEM]
    assert bookmarks.load() == [ITEM]
    (appdata / "openTracker" / "bookmarks.json").write_text("{broken", encoding="utf-8")
    assert bookmarks.load() == []


def test_api(appdata, tmp_path):
    from test_web import get, post

    from opentracker.config import DEFAULT_CONFIG
    from opentracker.db import Database
    from opentracker.web.server import AnalysisServer
    db_path = tmp_path / "ot.db"
    Database(db_path).close()
    srv = AnalysisServer(db_path, dict(DEFAULT_CONFIG)).start()
    try:
        assert get(srv, "/api/bookmarks") == []
        assert post(srv, "/api/bookmarks", {"items": [ITEM]}) == [ITEM]
        assert get(srv, "/api/bookmarks") == [ITEM]
        with pytest.raises(urllib.error.HTTPError) as err:
            post(srv, "/api/bookmarks", {"items": [{"name": "x", "view": "a b"}]})
        assert err.value.code == 400
        assert json.loads((appdata / "openTracker" / "bookmarks.json").read_text(encoding="utf-8")) == [ITEM]
    finally:
        srv.stop()


def test_page_navigation_markup():
    """The menu, history buttons, bookmarks and the Go to palette are in the page,
    and every view of the menu has a section."""
    html = (Path(__file__).resolve().parents[1] / "opentracker/web/static/index.html").read_text(encoding="utf-8")
    for needle in ('id="nav"', 'id="bookmarks"', 'id="nav-back"', 'id="nav-fwd"',
                   'id="bm-add"', 'id="goto"', 'id="d-quick"', 'id="crumbs"'):
        assert needle in html
    groups = re.search(r"const GROUPS = \{(.*?)\n\};", html, re.S)
    assert groups
    views = re.findall(r'\["([a-z]+)", N_\(', groups.group(1))
    assert len(views) >= 15
    for view in views:
        assert f'id="tab-{view}"' in html, view
