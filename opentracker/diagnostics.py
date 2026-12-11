"""Log and diagnostic report.

Anything that may point to a reading problem is recorded in
%APPDATA%\\openTracker\\diagnostic:

- unreadable_hands.txt   : hands the parser could not interpret;
- unknown_lines.txt      : unrecognised lines (one per pattern, with an example);
- inconsistent_hands.txt : hands whose winnings don't add up
                           (a sign that an action was misread);
- windows.txt            : window titles seen while looking for tables.

`make_report()` gathers all of it (with the opentracker.log journal and the
config) into a zip to send for analysis.
"""

from __future__ import annotations

import json
import os
import logging
import platform
import re
import sys
import time
import zipfile
from logging.handlers import RotatingFileHandler
from pathlib import Path

from opentracker import __version__
from opentracker.config import app_dir
from opentracker.parser import Hand

log = logging.getLogger("opentracker")

MAX_FILE_BYTES = 2_000_000
MAX_EXAMPLES_PER_PATTERN = 3


def setup_logging(console: bool = True) -> Path:
    path = app_dir() / "opentracker.log"
    log.setLevel(logging.INFO)
    if not any(isinstance(h, RotatingFileHandler) for h in log.handlers):
        fh = RotatingFileHandler(path, maxBytes=1_000_000, backupCount=2, encoding="utf-8")
        fh.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        log.addHandler(fh)
    if console and sys.stderr and not any(type(h) is logging.StreamHandler for h in log.handlers):
        sh = logging.StreamHandler()
        sh.setFormatter(logging.Formatter("[opentracker] %(message)s"))
        log.addHandler(sh)
    return path


def _pattern(line: str) -> str:
    """Pattern of a line: amounts and cards replaced, to group similar lines."""
    line = re.sub(r"\[[^\]]*\]", "[cartes]", line)
    line = re.sub(r"[\d.,]+\s*[€$£]?", "#", line)
    return line


class Diagnostics:
    def __init__(self, directory: Path | None = None):
        self.dir = directory or (app_dir() / "diagnostic")
        self.dir.mkdir(parents=True, exist_ok=True)
        self.parse_errors = 0
        self.inconsistent = 0
        self.unknown_patterns: dict[str, dict] = {}
        self._windows_logged: set[str] = set()
        self._load_patterns()

    # -- files -----------------------------------------------------------
    def _append(self, name: str, text: str) -> None:
        path = self.dir / name
        try:
            if path.exists() and path.stat().st_size > MAX_FILE_BYTES:
                return
            with open(path, "a", encoding="utf-8") as f:
                f.write(text)
        except OSError as exc:
            log.warning("could not write diagnostic file (%s): %s", name, exc)

    def _load_patterns(self) -> None:
        path = self.dir / "unknown_lines.json"
        if path.exists():
            try:
                self.unknown_patterns = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                self.unknown_patterns = {}

    def _save_patterns(self) -> None:
        data = sorted(self.unknown_patterns.items(), key=lambda kv: -kv[1]["count"])
        try:
            (self.dir / "unknown_lines.json").write_text(
                json.dumps(dict(data), indent=1, ensure_ascii=False), encoding="utf-8")
            lines = [f"{v['count']:>6}x  {k}\n" + "".join(f"         ex. {e}\n" for e in v["examples"])
                     for k, v in data]
            (self.dir / "unknown_lines.txt").write_text("".join(lines), encoding="utf-8")
        except OSError:
            pass

    # -- events ------------------------------------------------------------
    def parse_error(self, chunk: str, error: Exception) -> None:
        self.parse_errors += 1
        first = chunk.splitlines()[0][:120] if chunk else ""
        log.warning("unreadable hand (%s): %s", error, first)
        self._append("unreadable_hands.txt", f"### {type(error).__name__}: {error}\n{chunk}\n\n")

    def check_hand(self, hand: Hand) -> None:
        """Consistency checks on a hand read without errors."""
        if hand.unknown_lines:
            for line in hand.unknown_lines:
                pat = _pattern(line)
                entry = self.unknown_patterns.setdefault(pat, {"count": 0, "examples": []})
                entry["count"] += 1
                if len(entry["examples"]) < MAX_EXAMPLES_PER_PATTERN:
                    entry["examples"].append(f"{line}   (main {hand.hand_id})")
                    if entry["count"] == 1:
                        log.info("unrecognised line: %s", line)
            self._save_patterns()

        problems = consistency_problems(hand)
        if problems:
            self.inconsistent += 1
            log.warning("inconsistent hand %s: %s", hand.hand_id, "; ".join(problems))
            self._append("inconsistent_hands.txt", f"### {hand.hand_id} : {'; '.join(problems)}\n{hand.raw}\n\n")

    def window_search(self, table: str, matched: str | None, titles: list[str]) -> None:
        key = f"{table}|{matched}"
        if key in self._windows_logged:
            return
        self._windows_logged.add(key)
        if matched:
            log.info("table '%s' -> window '%s'", table, matched)
        else:
            log.warning("no window found for table '%s'", table)
        listing = "".join(f"    {t}\n" for t in titles)
        self._append("windows.txt", f"[{time.strftime('%H:%M:%S')}] table '{table}' -> "
                                     f"{matched or 'INTROUVABLE'}\n{listing}\n")

    @property
    def problem_count(self) -> int:
        return self.parse_errors + self.inconsistent


def consistency_problems(hand: Hand) -> list[str]:
    from opentracker.stats import _net_results  # local import: avoids a cycle

    problems = []
    acting = {a.player for a in hand.actions}
    seated = {name for name, _stack in hand.seats.values()}
    strangers = acting - seated
    if strangers:
        problems.append(f"players missing from the seats: {sorted(strangers)}")
    if hand.seats and not any(a.kind == "post_bb" for a in hand.actions) and hand.is_cash:
        problems.append("no big blind found")
    if hand.button_seat is None:
        problems.append("button not found")
    if not hand.collected:
        problems.append("no winner found")
    else:
        # Sum of winnings = money added (ESCAPE) - rake
        total = sum(_net_results(hand).values())
        tolerance = max(0.011, (hand.bb or 0) * 0.01)
        if abs(total + hand.rake - hand.added_money) > tolerance:
            problems.append(f"inconsistent winnings (sum {total:+.2f}, rake {hand.rake:.2f})")
        elif hand.total_pot is not None:
            # Winamax "Total pot" = everything bet + added, rake deducted
            invested = sum(hand.collected.values()) - total + sum(hand.uncalled.values())
            pot = invested + hand.added_money - hand.rake
            if abs(pot - hand.total_pot) > tolerance:
                problems.append(f"recomputed pot {pot:.2f} instead of {hand.total_pot:.2f}")
    return problems


_NAME_PATTERNS = [
    re.compile(r"^Seat \d+: (.+?) \((?:[\d.,$€£]|button|small|big)", re.MULTILINE),
    # partypoker / 888poker "seat 1: name ( $10 USD )", iPoker XML
    re.compile(r"^[Ss]eat \d+: (.+?) \(\s*[\d.,$€£]", re.MULTILINE),
    re.compile(r"<player [^>]*?\bname=\"([^\"]+)\""),
    re.compile(r"<nickname>([^<]+)</nickname>"),
    re.compile(r"^Dealt to (.+?) \[", re.MULTILINE),
]
_HERO_PATTERN = re.compile(r"^Dealt to (.+?) \[", re.MULTILINE)
# Account folders: Winamax "accounts\\<name>\\", PokerStars "HandHistory\\<name>\\"
_ACCOUNT_PATTERN = re.compile(r"(?:accounts|HandHistory)[\\/]+([^\\/\"']+)[\\/]")


class Anonymizer:
    """Replaces player names and the Windows user name with stable aliases,
    so a report can be attached to a public issue without exposing anyone."""

    def __init__(self, texts: list[str]):
        heroes: set[str] = set()
        others: set[str] = set()
        for text in texts:
            heroes.update(m.strip() for m in _HERO_PATTERN.findall(text))
            heroes.update(m.strip() for m in _ACCOUNT_PATTERN.findall(text))
            for pattern in _NAME_PATTERNS:
                others.update(m.strip() for m in pattern.findall(text))
        others -= heroes
        # summary lines like "Seat 2: Hero won ($0.74)" (GGPoker) are not names
        others = {n for n in others if not re.search(r" (?:won|collected|showed|lost|mucked)$", n)}
        self.aliases: dict[str, str] = {}
        for name in sorted(heroes):
            if name and name != "Hero":
                self.aliases[name] = "Hero"
        for i, name in enumerate(sorted(n for n in others if n and not n.startswith(("Player", "Joueur"))), 1):
            self.aliases[name] = f"Player{i}"
        self.home_parts = {p for p in (str(Path.home()), os.environ.get("USERPROFILE", ""),
                                       os.environ.get("USERNAME", ""), os.environ.get("USER", ""))
                           if p and len(p) > 2}
        names = sorted(self.aliases, key=len, reverse=True)
        self._regex = (re.compile("|".join(rf"(?<![\w]){re.escape(n)}(?![\w])" for n in names))
                       if names else None)

    def __call__(self, text: str) -> str:
        for part in sorted(self.home_parts, key=len, reverse=True):
            if "\\" in part or "/" in part:
                text = text.replace(part, "%USERPROFILE%")
            else:
                text = re.sub(rf"(?<![\w]){re.escape(part)}(?![\w])", "<utilisateur>", text)
        if self._regex:
            text = self._regex.sub(lambda m: self.aliases[m.group(0)], text)
        return text


def make_report(destination: Path, extra: dict | None = None, anonymize: bool = True) -> Path:
    """Creates a zip with the log, diagnostic files, config and system info.

    By default the content is anonymised (player names, the hero's name,
    Windows user name) so it can be attached to a public issue."""
    root = app_dir()
    stamp = time.strftime("%Y%m%d_%H%M%S")
    out = destination / f"opentracker_diagnostic_{stamp}.zip"
    info = {
        "version": __version__,
        "python": sys.version,
        "system": platform.platform(),
        "anonymised": anonymize,
        **(extra or {}),
    }
    try:
        from PySide6 import __version__ as qt_version
        info["pyside6"] = qt_version
    except Exception:
        pass
    try:
        from opentracker.hud import win32
        info["visible_windows"] = [w.title for w in win32.list_windows()]
    except Exception as exc:
        info["visible_windows"] = f"error: {exc}"

    files: dict[str, str] = {"info.json": json.dumps(info, indent=2, ensure_ascii=False, default=str)}
    for name in ("opentracker.log", "opentracker.log.1", "config.json", "layouts.json"):
        p = root / name
        if p.exists():
            files[name] = p.read_text(encoding="utf-8", errors="replace")
    diag = root / "diagnostic"
    if diag.is_dir():
        for p in sorted(diag.iterdir()):
            if p.is_file():
                files[f"diagnostic/{p.name}"] = p.read_text(encoding="utf-8", errors="replace")

    if anonymize:
        anon = Anonymizer(list(files.values()))
        files = {name: anon(text) for name, text in files.items()}

    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for name, text in files.items():
            zf.writestr(name, text)
    log.info("diagnostic report created: %s (anonymised: %s)", out, anonymize)
    return out


def default_report_dir() -> Path:
    desktop = Path.home() / "Desktop"
    if desktop.is_dir():
        return desktop
    return app_dir()


_instance: Diagnostics | None = None


def get() -> Diagnostics:
    global _instance
    if _instance is None:
        _instance = Diagnostics()
    return _instance
