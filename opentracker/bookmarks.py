"""Bookmarks of the analysis pages: shortcuts to a view, in a room and a
game format, kept between sessions (only names and view ids, no hands)."""
from __future__ import annotations

import json
import re
import threading
from pathlib import Path

from opentracker.config import app_dir

MAX_BOOKMARKS = 40
_lock = threading.Lock()
_ID = re.compile(r"^[a-z0-9_]{0,40}$")


def _path() -> Path:
    return app_dir() / "bookmarks.json"


def clean(items) -> list[dict]:
    """Keeps the well-formed bookmarks only. Raises ValueError on anything else."""
    if not isinstance(items, list) or len(items) > MAX_BOOKMARKS:
        raise ValueError("bookmarks: a list is expected")
    out = []
    for item in items:
        if not isinstance(item, dict):
            raise ValueError("bookmarks: an object is expected")
        name = str(item.get("name", "")).strip()[:80]
        view, room, fmt = (str(item.get(k, "") or "") for k in ("view", "room", "fmt"))
        if not name or not view or not all(_ID.match(v) for v in (view, room, fmt)):
            raise ValueError("bookmarks: bad bookmark")
        out.append({"name": name, "view": view, "room": room, "fmt": fmt})
    return out


def load() -> list[dict]:
    try:
        return clean(json.loads(_path().read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return []


def save(items) -> list[dict]:
    items = clean(items)
    with _lock:
        path = _path()
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(items, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(path)
    return items
