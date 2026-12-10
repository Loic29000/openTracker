"""Optional check for a new release (off until you turn it on).

At most once a day it asks GitHub for the number of the latest openTracker
release. It sends nothing about you, your hands or your computer, and it never
downloads or installs anything: it only shows that a new version exists.
"""

from __future__ import annotations

import json
import re
import time
import urllib.request
from pathlib import Path

from opentracker import __version__

REPO = "Loic29000/openTracker"
LATEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"
INTERVAL = 24 * 3600
TIMEOUT = 8


def parse_version(text: str) -> tuple[int, ...]:
    """"v1.2.10" -> (1, 2, 10). Pre-release suffixes are ignored."""
    m = re.match(r"v?(\d+(?:\.\d+)*)", (text or "").strip())
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def is_newer(latest: str, current: str = __version__) -> bool:
    a, b = parse_version(latest), parse_version(current)
    return bool(a) and a > b


def _state_path() -> Path:
    from opentracker.config import app_dir
    return app_dir() / "update_check.json"


def load_state(path: Path | None = None) -> dict:
    try:
        return json.loads((path or _state_path()).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def save_state(state: dict, path: Path | None = None) -> None:
    try:
        (path or _state_path()).write_text(json.dumps(state), encoding="utf-8")
    except OSError:
        pass


def fetch_latest(opener=urllib.request.urlopen) -> dict:
    """One anonymous request, no cookie, no identifier."""
    req = urllib.request.Request(LATEST_URL, headers={
        "Accept": "application/vnd.github+json", "User-Agent": "openTracker-update-check"})
    with opener(req, timeout=TIMEOUT) as r:
        data = json.loads(r.read().decode("utf-8"))
    if data.get("draft") or data.get("prerelease"):
        return {}
    return {"version": str(data.get("tag_name", "")), "url": str(data.get("html_url") or RELEASES_PAGE)}


def check(cfg: dict, force: bool = False, path: Path | None = None, opener=urllib.request.urlopen,
          now: float | None = None) -> dict:
    """The update status: {enabled, checked_at, latest, url, newer, error}.

    Asks GitHub only if the check is on (or `force`, from a button) and the last
    check is more than a day old."""
    now = now or time.time()
    state = load_state(path)
    enabled = cfg.get("check_updates") is True
    if (enabled or force) and (force or now - state.get("checked_at", 0) >= INTERVAL):
        state["checked_at"] = now
        try:
            latest = fetch_latest(opener)
            if latest.get("version"):
                state.update(latest)
            state.pop("error", None)
        except Exception as exc:  # offline, proxy, rate limit: nothing to show
            state["error"] = type(exc).__name__
        save_state(state, path)
    latest = state.get("version", "")
    return {"enabled": enabled, "asked": cfg.get("check_updates") is not None, "current": __version__,
            "checked_at": state.get("checked_at"), "latest": latest, "url": state.get("url", RELEASES_PAGE),
            "newer": is_newer(latest), "error": state.get("error")}
