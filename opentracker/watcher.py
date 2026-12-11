"""Watching the hand history folders (Winamax, PokerStars, GGPoker files).

The folder is polled at regular intervals (more reliable than system
notifications for files that keep growing) and only the new bytes of each
file are read. The read position is stored in the database: a restart picks
up where it left off.
"""

from __future__ import annotations

import os
import re
import time
from typing import TYPE_CHECKING
from pathlib import Path

from opentracker.db import Database
from opentracker.parser import Hand, iter_hands
from opentracker.tournaments import is_summary_file, parse_summary

if TYPE_CHECKING:
    from opentracker.diagnostics import Diagnostics

# Delay after the last write after which a file's last hand is considered
# complete even without a final blank line.
SETTLE_SECONDS = 2.0


def import_dir() -> Path:
    """Folder where the hand histories of other rooms can be dropped, for
    example the GGPoker files downloaded from PokerCraft."""
    from opentracker.config import app_dir
    path = app_dir() / "import"
    path.mkdir(parents=True, exist_ok=True)
    return path


def find_room_dirs() -> list[Path]:
    """Hand history folders of the other rooms: PokerStars (every country
    client, in English) and the import folder."""
    found: list[Path] = []
    roots = [os.environ.get(k) for k in ("LOCALAPPDATA", "ProgramFiles(x86)", "ProgramFiles")]
    for root in filter(None, roots):
        try:
            clients = sorted(Path(root).glob("PokerStars*"))
        except OSError:
            continue
        for client in clients:
            hist = client / "HandHistory"
            if hist.is_dir() and hist not in found:
                found.append(hist)
    try:
        found.append(import_dir())
    except OSError:
        pass
    return found


def find_history_dirs() -> list[Path]:
    """Hand history folders found on this computer: Winamax, then the other rooms."""
    return find_winamax_dirs() + [d for d in find_room_dirs()]


def find_winamax_dirs() -> list[Path]:
    """Dossiers d'historiques Winamax probables sous Windows."""
    candidates: list[Path] = []
    home = Path.home()
    roots = [home / "Documents", home / "OneDrive" / "Documents", home / "OneDrive" / "Documenten"]
    userprofile = os.environ.get("USERPROFILE")
    if userprofile:
        roots.append(Path(userprofile) / "Documents")
    # Anciennes versions : Documents\Winamax Poker\accounts ; client actuel :
    # %APPDATA%\winamax\documents\accounts (no "Winamax Poker" subfolder).
    account_roots = [root / "Winamax Poker" / "accounts" for root in roots]
    appdata = os.environ.get("APPDATA")
    if appdata:
        wina = Path(appdata) / "winamax" / "documents"
        account_roots += [wina / "accounts", wina / "Winamax Poker" / "accounts"]
    for accounts in account_roots:
        if accounts.is_dir():
            for acc in accounts.iterdir():
                hist = acc / "history"
                if hist.is_dir() and hist not in candidates:
                    candidates.append(hist)
    return candidates


def _is_history_file(path: Path) -> bool:
    name = path.name.lower()
    return path.suffix.lower() == ".txt" and "summary" not in name


class HistoryWatcher:
    def __init__(self, db: Database, directories: list[Path], diagnostics: "Diagnostics | None" = None,
                 formats=None, include_play_money: bool = False):
        self.db = db
        self.directories = [Path(d) for d in directories]
        self.diagnostics = diagnostics
        # Game formats to import (cash, expresso, sng, mtt); None = all
        self.formats = set(formats) if formats is not None else None
        # Same for play money
        self.include_play_money = include_play_money
        self._done_sizes: dict[str, int] = {}  # size already fully read, per file

    def files(self) -> list[Path]:
        out = []
        for d in self.directories:
            if d.is_dir():
                out.extend(p for p in d.rglob("*.txt") if _is_history_file(p))
        return sorted(out)

    def summary_files(self) -> list[Path]:
        out = []
        for d in self.directories:
            if d.is_dir():
                out.extend(p for p in d.rglob("*.txt") if is_summary_file(p.name))
        return sorted(out)

    def poll(self) -> list[Hand]:
        """Reads the new hands of every file; returns the inserted ones.
        Tournament summaries are stored on the way."""
        new_hands: list[Hand] = []
        for path in self.files():
            new_hands.extend(self.read_file(path))
        for path in self.summary_files():
            self.read_summary(path)
        return new_hands

    def read_summary(self, path: Path) -> bool:
        """Stores the result of a tournament summary file once it is written."""
        key = str(path)
        try:
            stat = path.stat()
        except OSError:
            return False
        if self._done_sizes.get(key) == stat.st_size:
            return False
        if self.db.file_offset(key) == stat.st_size or time.time() - stat.st_mtime < SETTLE_SECONDS:
            return False
        try:
            text = path.read_bytes().decode("utf-8-sig", errors="replace")
        except OSError:
            return False
        result = parse_summary(text, path.name)
        keep = result is not None and (self.include_play_money or not result.play_money)
        if keep and self.formats is not None:
            fmt = self.db.conn.execute("SELECT format FROM main.hands WHERE tournament_id = ? LIMIT 1",
                                       (result.tournament_id,)).fetchone()
            keep = (fmt[0] if fmt else result.format) in self.formats
        if keep:
            self.db.save_tournament(result)
        self.db.set_file_offset(key, stat.st_size)
        self._done_sizes[key] = stat.st_size
        return keep

    def read_file(self, path: Path) -> list[Hand]:
        key = str(path)
        try:
            stat = path.stat()
        except OSError:
            return []
        if self._done_sizes.get(key) == stat.st_size:
            return []  # nothing new: avoids one query per file on every pass
        offset = self.db.file_offset(key)
        if stat.st_size < offset:  # file rewritten / truncated
            offset = 0
        if stat.st_size == offset:
            return []
        try:
            with open(path, "rb") as f:
                f.seek(offset)
                data = f.read()
        except OSError:
            return []

        settled = (time.time() - stat.st_mtime) >= SETTLE_SECONDS
        consumed = complete_prefix_length(data, settled)
        if consumed == 0:
            return []
        text = data[:consumed].decode("utf-8-sig", errors="replace")
        on_error = self.diagnostics.parse_error if self.diagnostics else None
        hands = iter_hands(text, on_error=on_error)
        if self.formats is not None:
            hands = (h for h in hands if h.format in self.formats)
        if not self.include_play_money:
            hands = (h for h in hands if not h.play_money)
        inserted = self.db.add_hands(hands)
        self.db.set_file_offset(key, offset + consumed)
        if offset + consumed == stat.st_size:
            self._done_sizes[key] = stat.st_size
        if self.diagnostics:
            for hand in inserted:
                self.diagnostics.check_hand(hand)
        return inserted


_HEADER_BYTES = re.compile(rb"^(?:\xef\xbb\xbf)?(?:Winamax Poker - .*HandId: #|PokerStars (?:Zoom |Home Game )?Hand #"
                           rb"|Poker Hand #)", re.MULTILINE)


def complete_prefix_length(data: bytes, settled: bool) -> int:
    """Number of bytes of `data` that hold only complete hands."""
    starts = [m.start() for m in _HEADER_BYTES.finditer(data)]
    if not starts:
        return 0
    last = starts[-1]
    tail = data[last:]
    last_complete = b"*** SUMMARY ***" in tail and (
        settled or tail.endswith(b"\n\n") or tail.endswith(b"\r\n\r\n")
    )
    return len(data) if last_complete else last
