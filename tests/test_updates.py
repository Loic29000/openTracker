import io
import json
import os
import sys
from pathlib import Path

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


# -- automatic updates -------------------------------------------------------

import hashlib
import zipfile

import pytest

ASSET_URL = updates.DOWNLOAD_PREFIX + "v9.0.0/openTracker-v9.0.0-windows.zip"


def release_zip(tmp_path, entries=None):
    path = tmp_path / "release.zip"
    with zipfile.ZipFile(path, "w") as z:
        for name, data in (entries or {"openTracker/openTracker.exe": b"MZ", "openTracker/_internal/x.dll": b"1"}).items():
            z.writestr(name, data)
    data = path.read_bytes()
    return data, {"url": ASSET_URL, "size": len(data), "sha256": hashlib.sha256(data).hexdigest()}


def serving(data, calls=None):
    def opener(req, timeout):
        if calls is not None:
            calls.append(req.full_url)
        return FakeResponse(data)
    return opener


def test_latest_release_asset_needs_a_github_checksum():
    release = {"tag_name": "v9.0.0", "html_url": "https://example.invalid/r", "assets": [
        {"name": "notes.txt", "browser_download_url": updates.DOWNLOAD_PREFIX + "v9.0.0/notes.txt",
         "digest": "sha256:" + "0" * 64},
        {"name": "openTracker-v9.0.0-windows.zip", "browser_download_url": ASSET_URL, "size": 12,
         "digest": "sha256:" + "a" * 64}]}
    got = updates.fetch_latest(serving(json.dumps(release).encode()))
    assert got["asset"] == {"url": ASSET_URL, "size": 12, "sha256": "a" * 64}
    release["assets"][1]["digest"] = None  # no published checksum: no automatic update
    assert updates.fetch_latest(serving(json.dumps(release).encode()))["asset"] is None
    release["assets"][1].update(digest="sha256:" + "a" * 64, browser_download_url="https://evil.invalid/x.zip")
    assert updates.fetch_latest(serving(json.dumps(release).encode()))["asset"] is None


def test_download_checks_the_fingerprint_and_stages_the_program(tmp_path, monkeypatch):
    data, asset = release_zip(tmp_path)
    root, calls = tmp_path / "updates", []
    program = updates.download("v9.0.0", asset, root=root, opener=serving(data, calls))
    assert calls == [ASSET_URL] and (program / "openTracker.exe").read_bytes() == b"MZ"
    info = updates.pending(root)
    assert info["version"] == "v9.0.0" and info["dir"] == str(program)
    assert not list(root.glob("*.part"))
    # once the running version is that one, the leftover is cleaned up
    monkeypatch.setattr(updates, "__version__", "9.0.0")
    assert updates.pending(root) is None and not (root / "ready.json").exists() and not (root / "v9.0.0").exists()


def test_download_refuses_a_wrong_file_or_address(tmp_path):
    data, asset = release_zip(tmp_path)
    root = tmp_path / "updates"
    with pytest.raises(ValueError, match="checksum"):
        updates.download("v9.0.0", dict(asset, sha256="b" * 64), root=root, opener=serving(data))
    assert updates.pending(root) is None and not list(root.iterdir())
    with pytest.raises(ValueError, match="address"):
        updates.download("v9.0.0", dict(asset, url="https://evil.invalid/x.zip"), root=root, opener=serving(data))
    evil, evil_asset = release_zip(tmp_path, {"../../outside.exe": b"x", "openTracker/openTracker.exe": b"MZ"})
    with pytest.raises(ValueError, match="unsafe"):
        updates.download("v9.0.0", evil_asset, root=root, opener=serving(evil))
    assert not (tmp_path / "outside.exe").exists()


def test_downloader_runs_in_the_background(tmp_path, monkeypatch):
    monkeypatch.setattr(updates, "updates_dir", lambda: tmp_path / "updates")
    data, asset = release_zip(tmp_path)
    done = []
    d = updates.Downloader()
    assert d.start("v9.0.0", asset, on_done=done.append, opener=serving(data))
    d._thread.join(5)
    assert done == [{"status": "ready", "version": "v9.0.0"}] and d.status()["status"] == "ready"
    assert not d.start("v9.0.0", None)


def test_install_script_is_ascii_and_takes_paths_as_arguments(tmp_path):
    updates.INSTALL_SCRIPT.encode("ascii")
    info = {"dir": r"C:\Users\Loïc\AppData\Roaming\openTracker\updates\v9\openTracker",
            "stage": r"C:\Users\Loïc\AppData\Roaming\openTracker\updates\v9"}
    cmd = updates.install_command(info, tmp_path, tmp_path / "Program", 4242)
    assert cmd[:4] == ["cmd", "/d", "/c", "install.cmd"] and cmd[4:] == [
        info["dir"], str(tmp_path / "Program"), info["stage"], "4242"]
    assert "robocopy" in updates.INSTALL_SCRIPT and "openTracker.exe" in updates.INSTALL_SCRIPT


def test_source_copies_never_install(tmp_path):
    assert updates.can_self_update() == "source"
    assert updates.launch_install({"dir": str(tmp_path), "stage": str(tmp_path), "version": "v9"}) is False


def test_update_routes(tmp_path, monkeypatch):
    from opentracker.config import DEFAULT_CONFIG
    from opentracker.db import Database
    from opentracker.web.server import AnalysisApp, ApiError
    monkeypatch.setattr(updates, "_state_path", lambda: tmp_path / "u.json")
    monkeypatch.setattr(updates, "updates_dir", lambda: tmp_path / "updates")
    Database(tmp_path / "w.db").close()
    app = AnalysisApp(tmp_path / "w.db", dict(DEFAULT_CONFIG))
    _, u = app.handle("GET", "/api/updates", {}, None)
    assert u["auto"] is False and u["can_install"] == "source" and u["download"] == {"status": "idle"}
    with pytest.raises(ApiError):  # a copy run from the source code never updates itself
        app.handle("POST", "/api/updates/download", {}, {})
    # a downloaded update, while a table is open: refused
    data, asset = release_zip(tmp_path)
    updates.download("v9.0.0", asset, root=tmp_path / "updates", opener=serving(data))
    monkeypatch.setattr(updates, "can_self_update", lambda: "")
    installed = []
    app.on_install = installed.append
    app.table_open = lambda: True
    with pytest.raises(ApiError) as err:
        app.handle("POST", "/api/updates/install", {}, {})
    assert err.value.status == 423 and installed == []
    app.table_open = lambda: False
    assert app.handle("POST", "/api/updates/install", {}, {})[1] == {"installing": "v9.0.0"}
    assert installed[0]["version"] == "v9.0.0"


@pytest.mark.skipif(sys.platform != "win32", reason="the installer is a Windows batch")
def test_install_script_really_installs_on_windows(tmp_path):
    import shutil
    import subprocess
    base = tmp_path / "Loïc ü"  # accents as in many Windows user names
    root, target = base / "updates", base / "Program Files openTracker"
    stage = root / "v9.0.0"
    program = stage / "openTracker"
    (program / "_internal").mkdir(parents=True)
    target.mkdir(parents=True)
    # a harmless real program under the expected name, started at the end
    shutil.copy(Path(os.environ["SystemRoot"]) / "System32" / "whoami.exe", program / "openTracker.exe")
    (program / "_internal" / "new.txt").write_text("new")
    (target / "old.txt").write_text("old")
    (root / "ready.json").write_text("{}")
    (root / "install.cmd").write_text(updates.INSTALL_SCRIPT, encoding="ascii")
    gone = subprocess.Popen(["cmd", "/c", "exit 0"])
    gone.wait()
    cmd = updates.install_command({"dir": str(program), "stage": str(stage)}, root, target, gone.pid)
    subprocess.run(cmd, cwd=root, timeout=120, check=False)
    assert (target / "_internal" / "new.txt").read_text() == "new"
    assert (target / "openTracker.exe").is_file() and (target / "old.txt").exists()
    assert not stage.exists() and not (root / "ready.json").exists()
    assert not (root / "install.cmd").exists()  # the script removes itself


def test_release_notes_and_version():
    import re
    import opentracker
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
    from version import source_version
    assert source_version() == opentracker.__version__ or Path(opentracker.__file__).with_name("_build.py").exists()
    assert source_version('try:\n    from x import y\nexcept ImportError:\n    __version__ = "4.5.6"\n') == "4.5.6"
    notes = sorted((Path(__file__).resolve().parents[1] / "docs" / "releases").glob("*.md"))
    assert notes, "release notes live in docs/releases"
    for path in notes:
        assert re.fullmatch(r"v\d+\.\d+\.\d+\.md", path.name), path.name
        text = path.read_text(encoding="utf-8")
        assert "\n---\n" in text and "## " in text, f"{path.name}: English, then French after ---"
