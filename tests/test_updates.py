import io
import json

from opentracker import updates


class FakeResponse(io.BytesIO):
    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False


def opener_for(tag, calls):
    def opener(req, timeout):
        calls.append(req)
        return FakeResponse(json.dumps({"tag_name": tag, "html_url": "https://example.invalid/r"}).encode())
    return opener


def test_versions():
    assert updates.is_newer("v1.0.1", "1.0.0") and updates.is_newer("1.10.0", "1.9.9")
    assert not updates.is_newer("v1.0.0", "1.0.0") and not updates.is_newer("", "1.0.0")


def test_off_until_asked_and_once_a_day(tmp_path):
    path, calls = tmp_path / "u.json", []
    opener = opener_for("v9.0.0", calls)
    r = updates.check({"check_updates": None}, path=path, opener=opener, now=1_000_000)
    assert calls == [] and not r["asked"] and not r["newer"]
    r = updates.check({"check_updates": True}, path=path, opener=opener, now=2_000_000)
    assert len(calls) == 1 and r["newer"] and r["latest"] == "v9.0.0"
    req = calls[0]
    assert req.full_url == updates.LATEST_URL and set(req.headers) == {"Accept", "User-agent"}
    updates.check({"check_updates": True}, path=path, opener=opener, now=2_001_000)
    assert len(calls) == 1  # less than a day later
    updates.check({"check_updates": False}, path=path, opener=opener, now=2_001_000, force=True)
    assert len(calls) == 2  # the "check now" button


def test_offline_shows_nothing(tmp_path):
    def broken(req, timeout):
        raise OSError("offline")
    r = updates.check({"check_updates": True}, path=tmp_path / "u.json", opener=broken, now=1_000_000)
    assert r["error"] == "OSError" and not r["newer"]
