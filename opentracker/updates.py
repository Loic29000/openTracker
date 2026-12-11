"""New versions: an optional check, and optional automatic updates.

The check (off until you turn it on) asks GitHub at most once a day for the
number of the latest openTracker release. It sends nothing about you, your
hands or your computer.

Automatic updates (off unless you turn them on) go one step further for the
Windows program: the new release's zip is downloaded from the project's GitHub
releases, checked against the SHA-256 that GitHub publishes for it, unpacked in
%APPDATA%\\openTracker\\updates and installed the next time openTracker starts
(or right away from the Tools tab when no table is open). Your data lives in
%APPDATA%\\openTracker and is never touched.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import urllib.request
import zipfile
from pathlib import Path

from opentracker import __version__

REPO = "Loic29000/openTracker"
LATEST_URL = f"https://api.github.com/repos/{REPO}/releases/latest"
RELEASES_PAGE = f"https://github.com/{REPO}/releases/latest"
DOWNLOAD_PREFIX = f"https://github.com/{REPO}/releases/download/"
ASSET_RE = re.compile(r"^openTracker-v[\w.-]+-windows\.zip$")
EXE_NAME = "openTracker.exe"
INTERVAL = 24 * 3600
TIMEOUT = 8
DOWNLOAD_TIMEOUT = 60
USER_AGENT = "openTracker-update-check"


def parse_version(text: str) -> tuple[int, ...]:
    """"v1.2.10" -> (1, 2, 10). Pre-release suffixes are ignored."""
    m = re.match(r"v?(\d+(?:\.\d+)*)", (text or "").strip())
    return tuple(int(x) for x in m.group(1).split(".")) if m else ()


def is_newer(latest: str, current: str | None = None) -> bool:
    a, b = parse_version(latest), parse_version(current or __version__)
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
        "Accept": "application/vnd.github+json", "User-Agent": USER_AGENT})
    with opener(req, timeout=TIMEOUT) as r:
        data = json.loads(r.read().decode("utf-8"))
    if data.get("draft") or data.get("prerelease"):
        return {}
    out = {"version": str(data.get("tag_name", "")), "url": str(data.get("html_url") or RELEASES_PAGE),
           "asset": None}
    for asset in data.get("assets") or []:
        url, digest = str(asset.get("browser_download_url") or ""), str(asset.get("digest") or "")
        if ASSET_RE.match(str(asset.get("name", ""))) and url.startswith(DOWNLOAD_PREFIX) \
                and re.fullmatch(r"sha256:[0-9a-f]{64}", digest):
            out["asset"] = {"url": url, "size": int(asset.get("size") or 0), "sha256": digest[7:]}
            break
    return out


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
            "newer": is_newer(latest), "error": state.get("error"),
            "auto": cfg.get("auto_update") is True, "can_install": can_self_update(),
            "download": DOWNLOADER.status()}


# ---------------------------------------------------------------------------
# Automatic updates (Windows program only)
# ---------------------------------------------------------------------------

def install_dir() -> Path:
    return Path(sys.executable).resolve().parent


def can_self_update() -> str:
    """"" when this copy can update itself, otherwise why not (a code)."""
    if not getattr(sys, "frozen", False):
        return "source"  # run from the source code: git pull instead
    if sys.platform != "win32":
        return "platform"
    if not os.access(install_dir(), os.W_OK):
        return "read_only"  # e.g. installed in Program Files
    return ""


def updates_dir() -> Path:
    from opentracker.config import app_dir
    return app_dir() / "updates"


def _safe_extract(archive: Path, dest: Path) -> None:
    """Unzips without letting any entry escape `dest`."""
    dest = dest.resolve()
    with zipfile.ZipFile(archive) as z:
        for info in z.infolist():
            target = (dest / info.filename).resolve()
            if target != dest and dest not in target.parents:
                raise ValueError(f"unsafe path in the archive: {info.filename!r}")
        z.extractall(dest)


def _find_program(root: Path) -> Path | None:
    hits = sorted(root.rglob(EXE_NAME), key=lambda p: len(p.parts))
    return hits[0].parent if hits else None


def download(version: str, asset: dict, root: Path | None = None, opener=urllib.request.urlopen,
             progress=None) -> Path:
    """Downloads and unpacks a release; returns the folder holding openTracker.exe.

    Refuses any address outside the project's GitHub releases and any file
    whose SHA-256 differs from the one GitHub published."""
    url, expected = asset.get("url", ""), asset.get("sha256", "")
    if not url.startswith(DOWNLOAD_PREFIX) or not re.fullmatch(r"[0-9a-f]{64}", expected):
        raise ValueError("unexpected download address or checksum")
    root = root or updates_dir()
    root.mkdir(parents=True, exist_ok=True)
    clean_version = re.sub(r"[^\w.-]", "", version)
    part, stage = root / f"{clean_version}.zip.part", root / clean_version
    digest, done = hashlib.sha256(), 0
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with opener(req, timeout=DOWNLOAD_TIMEOUT) as r, open(part, "wb") as f:
        while chunk := r.read(1 << 20):
            f.write(chunk)
            digest.update(chunk)
            done += len(chunk)
            if progress:
                progress(done)
    if digest.hexdigest() != expected:
        part.unlink(missing_ok=True)
        raise ValueError("checksum mismatch: the download is not the published file")
    shutil.rmtree(stage, ignore_errors=True)
    try:
        _safe_extract(part, stage)
    finally:
        part.unlink(missing_ok=True)
    program = _find_program(stage)
    if program is None:
        shutil.rmtree(stage, ignore_errors=True)
        raise ValueError(f"{EXE_NAME} missing from the archive")
    (root / "ready.json").write_text(json.dumps({"version": version, "dir": str(program),
                                                 "stage": str(stage)}), encoding="utf-8")
    return program


def pending(root: Path | None = None) -> dict | None:
    """The downloaded update waiting to be installed, if any (and still newer)."""
    root = root or updates_dir()
    try:
        info = json.loads((root / "ready.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not is_newer(info.get("version", "")) or not (Path(info.get("dir", "")) / EXE_NAME).is_file():
        discard(root)
        return None
    return info


def discard(root: Path | None = None) -> None:
    root = root or updates_dir()
    try:
        info = json.loads((root / "ready.json").read_text(encoding="utf-8"))
        shutil.rmtree(info.get("stage", ""), ignore_errors=True)
    except (OSError, ValueError):
        pass
    (root / "ready.json").unlink(missing_ok=True)


# The batch text stays ASCII: paths (often with accents, e.g. in the Windows
# user name) are passed as arguments, which cmd reads as Unicode.
# %1 new program folder, %2 program folder to update, %3 download folder to
# remove afterwards, %4 process id of the running openTracker.
INSTALL_SCRIPT = "\r\n".join([
    "@echo off",
    ":wait",
    'tasklist /FI "PID eq %~4" 2>NUL | find "%~4" >NUL',
    "if not errorlevel 1 (timeout /t 1 /nobreak >NUL & goto wait)",
    'robocopy "%~1" "%~2" /E /R:10 /W:1 /NFL /NDL /NJH /NJS /NP > install.log',
    'if errorlevel 8 (echo update failed >> install.log) else (rmdir /S /Q "%~3" & del ready.json)',
    'start "" "%~2\\' + EXE_NAME + '"',
    '(goto) 2>NUL & del "%~f0"',
    "",
])


def install_command(info: dict, root: Path, target: Path, pid: int) -> list[str]:
    """Run from `root`: the script is named alone, because cmd /c mangles a
    command line that starts with a quoted path when other quotes follow
    (as soon as the user name holds a space)."""
    return ["cmd", "/d", "/c", "install.cmd", str(info["dir"]), str(target), str(info["stage"]), str(pid)]


def launch_install(info: dict, root: Path | None = None) -> bool:
    """Starts the installer in the background; the caller must then quit."""
    if can_self_update():
        return False
    root = root or updates_dir()
    (root / "install.cmd").write_text(INSTALL_SCRIPT, encoding="ascii")
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen(install_command(info, root, install_dir(), os.getpid()), creationflags=flags,
                     close_fds=True, cwd=str(root))
    return True


class Downloader:
    """One background download at a time, shared by the HUD and the analysis app."""

    def __init__(self):
        self._lock = threading.Lock()
        self._state: dict = {"status": "idle"}
        self._thread: threading.Thread | None = None

    def status(self) -> dict:
        with self._lock:
            state = dict(self._state)
        ready = pending()
        if ready and state.get("status") != "downloading":
            state = {"status": "ready", "version": ready["version"]}
        return state

    def start(self, version: str, asset: dict | None, on_done=None, **kwargs) -> bool:
        """Starts downloading `version` unless it is already ready or running."""
        if not asset:
            return False
        with self._lock:
            if self._state.get("status") == "downloading":
                return False
            self._state = {"status": "downloading", "version": version, "done": 0, "total": asset.get("size", 0)}

        def progress(done):
            with self._lock:
                self._state["done"] = done

        def work():
            try:
                download(version, asset, progress=progress, **kwargs)
                result = {"status": "ready", "version": version}
            except Exception as exc:
                result = {"status": "error", "version": version, "error": type(exc).__name__}
            with self._lock:
                self._state = result
            if on_done:
                on_done(result)

        self._thread = threading.Thread(target=work, daemon=True)
        self._thread.start()
        return True


DOWNLOADER = Downloader()


def latest_asset(path: Path | None = None) -> tuple[str, dict | None]:
    """(version, asset) of the latest release seen by the last check."""
    state = load_state(path)
    return state.get("version", ""), state.get("asset")
