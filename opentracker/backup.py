"""Backup of the SQLite database (consistent copy even while the HUD writes)."""

from __future__ import annotations

import sqlite3
import time
from datetime import datetime
from pathlib import Path

from opentracker.db import Database

KEEP = 10  # number of backups kept


def backup_dir() -> Path:
    """Documents\\openTracker\\backups (outside AppData, easy to find and copy)."""
    docs = Path.home() / "Documents"
    base = docs if docs.is_dir() else Path.home()
    root = base / "openTracker"
    if not root.exists():
        from opentracker.config import LEGACY_NAME, migrate_legacy_dir
        migrate_legacy_dir(base / LEGACY_NAME, root)
    path = root / "backups"
    old = root / "sauvegardes"  # folder name of the French versions
    if old.is_dir() and not path.exists():
        old.rename(path)
    path.mkdir(parents=True, exist_ok=True)
    for f in path.glob("fleur_*.db"):
        target = f.with_name("opentracker_" + f.name[len("fleur_"):])
        if not target.exists():
            f.rename(target)
    return path


def backup_database(db: Database, dest: Path | None = None, keep: int = KEEP) -> Path:
    dest = dest or backup_dir()
    dest.mkdir(parents=True, exist_ok=True)
    out = dest / f"opentracker_{time.strftime('%Y%m%d_%H%M%S')}.db"
    target = sqlite3.connect(out)
    try:
        db.conn.backup(target)  # SQLite backup API: consistent copy
    finally:
        target.close()
    for old in list_backups(dest)[keep:]:
        try:
            Path(old["path"]).unlink()
        except OSError:
            pass
    return out


def list_backups(dest: Path | None = None) -> list[dict]:
    dest = dest or backup_dir()
    # fleur_*.db: backups from the old version, if renaming them failed
    found = [*dest.glob("opentracker_*.db"), *dest.glob("fleur_*.db")]
    files = sorted(found, key=lambda p: p.stat().st_mtime, reverse=True)
    return [{"name": p.name, "path": str(p), "size": p.stat().st_size,
             "date": datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec="minutes")} for p in files]


def backup_file(db_path: str | Path, dest: Path | None = None, keep: int = KEEP) -> Path:
    """Backup from the database path, with its own connection
    (usable from a background thread)."""
    db = Database(db_path)
    try:
        return backup_database(db, dest, keep)
    finally:
        db.close()


def last_backup_age_hours(dest: Path | None = None) -> float | None:
    items = list_backups(dest)
    if not items:
        return None
    return (time.time() - Path(items[0]["path"]).stat().st_mtime) / 3600


def auto_backup_due(cfg: dict, dest: Path | None = None) -> bool:
    if not cfg.get("auto_backup", True):
        return False
    age = last_backup_age_hours(dest)
    return age is None or age >= cfg.get("backup_interval_hours", 24)


def start_auto_backup(db_path: str | Path, cfg: dict, on_done=None, dest: Path | None = None):
    """Starts a background backup if the last one is older than
    `backup_interval_hours`. Returns the started thread, or None if there's nothing to do."""
    import logging
    import threading
    log = logging.getLogger("opentracker")
    if not auto_backup_due(cfg, dest):
        return None

    def run():
        try:
            out = backup_file(db_path, dest, cfg.get("backup_keep", KEEP))
            log.info("automatic backup: %s", out)
            if on_done:
                on_done(out, None)
        except Exception as exc:
            log.exception("automatic backup failed")
            if on_done:
                on_done(None, exc)

    thread = threading.Thread(target=run, name="opentracker-backup", daemon=True)
    thread.start()
    return thread
