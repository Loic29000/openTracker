"""Session limits: an alert when the session being played reaches a limit you set.

Informational only. It reads the hands already imported and never touches the
Winamax client: it doesn't close a table, sit out or click anything. It gives
no advice either: the limits are yours.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from opentracker.db import Database
from opentracker.i18n import N_, _

SESSION_GAP = timedelta(minutes=30)

# key -> (label, unit). Every limit is a positive number; empty = not watched.
LIMITS = {
    "loss_eur": (N_("Loss"), "€"),
    "loss_bb": (N_("Loss"), "bb"),
    "win_eur": (N_("Win"), "€"),
    "win_bb": (N_("Win"), "bb"),
    "drawdown_bb": (N_("Drop from the session's best point"), "bb"),
    "minutes": (N_("Duration"), "min"),
    "hands": (N_("Hands"), ""),
}

DEFAULT_GUARD = {"enabled": False, **{k: None for k in LIMITS}}


@dataclass
class SessionState:
    start: datetime
    end: datetime
    hands: int = 0
    net: float = 0.0
    net_bb: float = 0.0
    peak_bb: float = 0.0
    drawdown_bb: float = 0.0
    tables: int = 0

    @property
    def minutes(self) -> float:
        return (self.end - self.start).total_seconds() / 60

    def as_dict(self) -> dict:
        return {"start": self.start.astimezone().isoformat(timespec="minutes"),
                "end": self.end.astimezone().isoformat(timespec="minutes"),
                "hands": self.hands, "net": round(self.net, 2), "net_bb": round(self.net_bb, 1),
                "peak_bb": round(self.peak_bb, 1), "drawdown_bb": round(self.drawdown_bb, 1),
                "minutes": round(self.minutes), "tables": self.tables}


def current_session(db: Database, hero: str, now: datetime | None = None,
                    gap: timedelta = SESSION_GAP) -> SessionState | None:
    """The hero's session still running (last hand less than `gap` ago), or None."""
    now = now or datetime.now(timezone.utc)
    since = (now - timedelta(hours=24)).astimezone(timezone.utc).replace(tzinfo=None).isoformat()
    rows = db.conn.execute(
        "SELECT h.played_at, h.table_name, ph.net, ph.net_bb, COALESCE(h.format, 'cash') FROM player_hands ph "
        "JOIN hands h ON h.hand_id = ph.hand_id WHERE ph.player = ? AND h.played_at >= ? "
        "ORDER BY h.played_at, h.hand_id", (hero, since)).fetchall()
    if not rows:
        return None
    # walk back to the start of the last session
    times = [datetime.fromisoformat(r[0]).replace(tzinfo=timezone.utc) for r in rows]
    first = len(rows) - 1
    while first > 0 and times[first] - times[first - 1] <= gap:
        first -= 1
    if now - times[-1] > gap:
        return None
    s = SessionState(times[first], times[-1])
    tables = set()
    for (_when, table, net, net_bb, fmt) in rows[first:]:
        s.hands += 1
        tables.add(table)
        if fmt != "cash":
            # tournament chips are not money: hands and time count, results don't
            continue
        s.net += net or 0.0
        s.net_bb += net_bb or 0.0
        s.peak_bb = max(s.peak_bb, s.net_bb)
        s.drawdown_bb = max(s.drawdown_bb, s.peak_bb - s.net_bb)
    s.tables = len(tables)
    return s


def clean_limits(value: dict | None) -> dict:
    """Checks the limits sent by the settings page."""
    out = dict(DEFAULT_GUARD)
    for key, v in (value or {}).items():
        if key == "enabled":
            out["enabled"] = bool(v)
        elif key in LIMITS:
            if v in (None, ""):
                out[key] = None
                continue
            try:
                number = float(v)
            except (TypeError, ValueError):
                raise ValueError(_("invalid limit: {name}", name=key))
            if number <= 0:
                raise ValueError(_("a limit must be above zero"))
            out[key] = int(number) if key in ("minutes", "hands") else round(number, 2)
    return out


def _value(state: SessionState, key: str) -> float:
    return {"loss_eur": -state.net, "loss_bb": -state.net_bb, "win_eur": state.net, "win_bb": state.net_bb,
            "drawdown_bb": state.drawdown_bb, "minutes": state.minutes, "hands": state.hands}[key]


def reached(state: SessionState | None, limits: dict) -> list[dict]:
    """The limits reached by the session: [{key, label, value, limit, text}]."""
    if state is None or not limits.get("enabled"):
        return []
    out = []
    for key, (label, unit) in LIMITS.items():
        limit = limits.get(key)
        if not limit:
            continue
        value = _value(state, key)
        if value >= limit:
            shown = f"{value:.0f}" if unit in ("min", "") else f"{value:.1f}" if unit == "bb" else f"{value:.2f}"
            text = _("{label}: {value} (limit {limit})", label=_(label), value=f"{shown} {unit}".strip(),
                     limit=f"{limit:g} {unit}".strip())
            out.append({"key": key, "label": _(label), "value": round(value, 2), "limit": limit, "text": text})
    return out


class Guard:
    """Remembers which alerts were already given, so each limit warns once per
    session (and again only after the value went back under the limit)."""

    def __init__(self):
        self.session_start: datetime | None = None
        self.active: set[str] = set()

    def check(self, state: SessionState | None, limits: dict) -> list[dict]:
        if state is None:
            self.session_start, self.active = None, set()
            return []
        if state.start != self.session_start:
            self.session_start, self.active = state.start, set()
        hits = reached(state, limits)
        keys = {h["key"] for h in hits}
        new = [h for h in hits if h["key"] not in self.active]
        self.active = keys
        return new
