"""SQLite storage of hands and stat counters."""

from __future__ import annotations

import re
import sqlite3
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable

from opentracker.i18n import _
from opentracker.parser import FORMATS, ROOMS, Hand
from opentracker.stats import ALL_COUNTERS, FLOAT_COUNTERS, hand_counters, positions
from opentracker.summary import ShownHand, shown_hands

# Schema version: data of older databases is completed when they are opened
SCHEMA_VERSION = 6

_SCHEMA = f"""
CREATE TABLE IF NOT EXISTS hands (
    hand_id   TEXT PRIMARY KEY,
    table_name TEXT,
    kind      TEXT,
    game      TEXT,
    played_at TEXT,
    sb        REAL,
    bb        REAL,
    max_seats INTEGER,
    hero      TEXT,
    raw       TEXT
);
CREATE TABLE IF NOT EXISTS player_hands (
    hand_id TEXT NOT NULL,
    player  TEXT NOT NULL,
    seat    INTEGER,
    position TEXT,
    {", ".join(f"{k} {'REAL' if k in FLOAT_COUNTERS else 'INTEGER'} NOT NULL DEFAULT 0" for k in ALL_COUNTERS)},
    PRIMARY KEY (hand_id, player)
);
CREATE INDEX IF NOT EXISTS idx_player_hands_player ON player_hands(player);
CREATE INDEX IF NOT EXISTS idx_hands_format ON hands(max_seats, bb);
CREATE TABLE IF NOT EXISTS player_notes (
    player     TEXT PRIMARY KEY,
    tag        TEXT,
    label      TEXT,
    color      TEXT,
    note       TEXT NOT NULL DEFAULT '',
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS shown_hands (
    hand_id   TEXT NOT NULL,
    player    TEXT NOT NULL,
    played_at TEXT,
    cards     TEXT,
    board     TEXT,
    line      TEXT,
    net       REAL,
    net_bb    REAL,
    bb        REAL,
    PRIMARY KEY (hand_id, player)
);
CREATE INDEX IF NOT EXISTS idx_shown_player ON shown_hands(player, played_at);
CREATE TABLE IF NOT EXISTS hand_marks (
    hand_id    TEXT PRIMARY KEY,
    tags       TEXT NOT NULL DEFAULT '',
    comment    TEXT NOT NULL DEFAULT '',
    updated_at TEXT
);
CREATE TABLE IF NOT EXISTS goals (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    stat       TEXT NOT NULL,
    position   TEXT NOT NULL DEFAULT '',
    low        REAL,
    high       REAL,
    created_at TEXT
);
CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
CREATE TABLE IF NOT EXISTS tournaments (
    tournament_id TEXT NOT NULL,
    player     TEXT NOT NULL DEFAULT '',
    name       TEXT,
    format     TEXT,
    cost       REAL,
    fee        REAL,
    prize      REAL,
    rank       INTEGER,
    entrants   INTEGER,
    prizepool  REAL,
    started_at TEXT,
    duration   INTEGER,
    play_money INTEGER NOT NULL DEFAULT 0,
    ticket     INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (tournament_id, player)
);
CREATE TABLE IF NOT EXISTS files (
    path   TEXT PRIMARY KEY,
    offset INTEGER NOT NULL
);
"""


@dataclass
class PlayerNote:
    player: str
    tag: str | None = None  # tag key (fish, reg, ...) or "perso" (custom)
    label: str | None = None  # displayed tag text
    color: str | None = None
    note: str = ""

    @property
    def empty(self) -> bool:
        return not self.tag and not self.note.strip()


# Columns added to `hands` over the versions (name, type)
_HAND_EXTRA = [("pot", "REAL"), ("rake", "REAL"), ("hero_cards", "TEXT"),
               ("format", "TEXT"), ("tournament_id", "TEXT"), ("buyin", "REAL"), ("room", "TEXT")]

# Tournament history files are named "<date>_<name>(<id>)_real_holdem_..."
_TOURNAMENT_FILE = re.compile(r"\(\d+\)_")


class Database:
    def __init__(self, path: str | Path, on_progress=None):
        self.path = str(path)
        self.on_progress = on_progress  # callback(text) during a long migration
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        # timeout: waits if the other program (HUD or analysis) is writing at the same time
        self.conn = sqlite3.connect(self.path, check_same_thread=False, timeout=30)
        self.conn.execute("PRAGMA journal_mode=WAL")
        self.conn.executescript(_SCHEMA)
        self._ensure_columns()
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_player_hands_pos ON player_hands(player, position)")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_hands_hero ON hands(hero, played_at)")
        self.conn.execute("CREATE INDEX IF NOT EXISTS idx_hands_fmt ON hands(format)")
        self.scope: tuple[str, ...] | None = None
        self.rooms: tuple[str, ...] | None = None
        self._migrate()

    def _ensure_columns(self) -> None:
        """Adds the columns introduced since the database was created."""
        ph = {r[1] for r in self.conn.execute("PRAGMA table_info(player_hands)")}
        if "position" not in ph:
            self.conn.execute("ALTER TABLE player_hands ADD COLUMN position TEXT")
        for k in ALL_COUNTERS:
            if k not in ph:
                kind = "REAL" if k in FLOAT_COUNTERS else "INTEGER"
                self.conn.execute(f"ALTER TABLE player_hands ADD COLUMN {k} {kind} NOT NULL DEFAULT 0")
        hc = {r[1] for r in self.conn.execute("PRAGMA table_info(hands)")}
        for name, kind in _HAND_EXTRA:
            if name not in hc:
                self.conn.execute(f"ALTER TABLE hands ADD COLUMN {name} {kind}")
        self.conn.commit()

    def _migrate(self) -> None:
        row = self.conn.execute("SELECT value FROM meta WHERE key='schema_version'").fetchone()
        version = int(row[0]) if row else 1
        if version < SCHEMA_VERSION and self.hand_count():
            self.rebuild_derived()
        if version < 6:
            # Tournaments used to be skipped at import: their files are read
            # again (hands already stored are ignored).
            paths = [r[0] for r in self.conn.execute("SELECT path FROM files")]
            with self.conn:
                self.conn.executemany("DELETE FROM files WHERE path = ?",
                                      [(p,) for p in paths if _TOURNAMENT_FILE.search(Path(p).name)])
        if version != SCHEMA_VERSION:
            with self.conn:
                self.conn.execute("INSERT OR REPLACE INTO meta VALUES('schema_version', ?)", (str(SCHEMA_VERSION),))
        # Tag key of older (French) versions
        with self.conn:
            self.conn.execute("UPDATE player_notes SET tag='maniac' WHERE tag='maniaque'")

    def rebuild_derived(self) -> int:
        """Recomputes everything derived from the hand text (counters, positions,
        shown hands, pot...). Used when a new version adds stats."""
        from opentracker.parser import parse_hand
        total = self.hand_count()
        done = 0
        rows = self.conn.execute("SELECT raw FROM main.hands").fetchall()
        with self.conn:
            self.conn.execute("DELETE FROM main.shown_hands")
            for (raw,) in rows:
                try:
                    hand = parse_hand(raw)
                except Exception:  # an odd hand doesn't block the migration
                    continue
                self._write_derived(hand)
                done += 1
                if self.on_progress and done % 5000 == 0:
                    self.on_progress(_("updating the database: {done}/{total} hands", done=done, total=total))
        return done

    def _write_derived(self, hand: Hand) -> None:
        cols = ", ".join(["hand_id", "player", "seat", "position", *ALL_COUNTERS])
        marks = ", ".join("?" * (4 + len(ALL_COUNTERS)))
        self.conn.execute("UPDATE main.hands SET pot=?, rake=?, hero_cards=?, format=?, tournament_id=?, buyin=?, "
                          "room=? WHERE hand_id=?", (hand.total_pot, hand.rake, hand.hero_cards, hand.format,
                                                     hand.tournament_id, hand.buyin, hand.room, hand.hand_id))
        pos = positions(hand)
        self.conn.executemany(
            f"INSERT OR REPLACE INTO main.player_hands ({cols}) VALUES ({marks})",
            [(hand.hand_id, player, hand.seat_of(player), pos.get(player), *(c[k] for k in ALL_COUNTERS))
             for player, c in hand_counters(hand).items()],
        )
        self._insert_shown(hand)

    def _insert_shown(self, hand: Hand) -> int:
        rows = shown_hands(hand)
        for sh in rows:
            self.conn.execute(
                "INSERT OR REPLACE INTO main.shown_hands VALUES (?,?,?,?,?,?,?,?,?)",
                (sh.hand_id, sh.player, sh.played_at, sh.cards, sh.board, sh.line, sh.net, sh.net_bb, sh.bb),
            )
        return len(rows)

    def close(self) -> None:
        self.conn.close()

    def checkpoint(self) -> None:
        """Checkpoints the WAL journal into the database and empties it (called periodically)."""
        try:
            self.conn.execute("PRAGMA wal_checkpoint(TRUNCATE)")
        except sqlite3.Error:
            pass  # database busy in the other program: we'll try again

    # -- hands ---------------------------------------------------------------
    def has_hand(self, hand_id: str) -> bool:
        return self.conn.execute("SELECT 1 FROM hands WHERE hand_id=?", (hand_id,)).fetchone() is not None

    def raw_hand(self, hand_id: str) -> str | None:
        row = self.conn.execute("SELECT raw FROM hands WHERE hand_id=?", (hand_id,)).fetchone()
        return row[0] if row else None

    def add_hands(self, hands: Iterable[Hand]) -> list[Hand]:
        """Adds the new hands and returns the ones actually inserted."""
        inserted = []
        with self.conn:
            for hand in hands:
                cur = self.conn.execute(
                    "INSERT OR IGNORE INTO main.hands (hand_id, table_name, kind, game, played_at, sb, bb, "
                    "max_seats, hero, raw) VALUES (?,?,?,?,?,?,?,?,?,?)",
                    (
                        hand.hand_id, hand.table, hand.kind, hand.game,
                        hand.played_at.isoformat() if hand.played_at else None,
                        hand.sb, hand.bb, hand.max_seats, hand.hero, hand.raw,
                    ),
                )
                if cur.rowcount == 0:
                    continue
                self._write_derived(hand)
                inserted.append(hand)
        return inserted

    def last_shown(self, player: str, limit: int = 8) -> list[ShownHand]:
        rows = self.conn.execute(
            "SELECT s.hand_id, s.player, s.played_at, s.cards, s.board, s.line, s.net, s.net_bb, s.bb, "
            "COALESCE(h.format, 'cash') FROM shown_hands s LEFT JOIN main.hands h ON h.hand_id = s.hand_id "
            "WHERE s.player=? ORDER BY s.played_at DESC, s.hand_id DESC LIMIT ?", (player, limit),
        ).fetchall()
        return [ShownHand(*r) for r in rows]

    def hand_count(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM hands").fetchone()[0]

    def format_counts(self, room: str | None = None) -> dict[str, int]:
        """Number of stored hands per game format (whatever the scope), in one
        room or in all of them."""
        where, args = ("WHERE COALESCE(room, 'winamax') = ?", (room,)) if room else ("", ())
        return {fmt or "cash": n for fmt, n in self.conn.execute(
            f"SELECT format, COUNT(*) FROM main.hands {where} GROUP BY format", args)}

    def room_counts(self) -> dict[str, int]:
        """Number of stored hands per poker room (whatever the scope)."""
        return {room or "winamax": n for room, n in self.conn.execute(
            "SELECT room, COUNT(*) FROM main.hands GROUP BY room")}

    def set_scope(self, formats, room: str | None = None) -> None:
        """Restricts every later read on this connection to some game formats.

        Temporary views named like the tables hide them (SQLite looks in the
        temp schema first), so every query of the analysis sees only these
        formats, without each one having to filter. Writes name `main.`
        explicitly. None removes the restriction. `room` also keeps a single
        poker room: each room has its own hero and its own money."""
        scope = tuple(f for f in FORMATS if f in formats) if formats is not None else None
        rooms = (room,) if room in ROOMS else None
        if (scope, rooms) == (self.scope, self.rooms):
            return
        self.rooms = rooms
        with self.conn:
            for view in ("hands", "player_hands", "shown_hands"):
                self.conn.execute(f"DROP VIEW IF EXISTS temp.{view}")
            if scope is not None or rooms is not None:
                parts = []
                if scope is not None:
                    parts.append(f"COALESCE(format, 'cash') IN ({', '.join(repr(f) for f in scope) or 'NULL'})")
                if rooms is not None:
                    parts.append(f"COALESCE(room, 'winamax') IN ({', '.join(repr(r) for r in rooms)})")
                cond = " AND ".join(parts)
                self.conn.execute(f"CREATE TEMP VIEW hands AS SELECT * FROM main.hands WHERE {cond}")
                for table in ("player_hands", "shown_hands"):
                    self.conn.execute(
                        f"CREATE TEMP VIEW {table} AS SELECT * FROM main.{table} WHERE hand_id IN "
                        f"(SELECT hand_id FROM main.hands WHERE {cond})")
        self.scope = scope

    # -- stats ---------------------------------------------------------------
    def totals(self, players: Iterable[str], max_seats: int | None = None, bb: float | None = None,
               seats_mode: str = "all", stakes_mode: str = "all", game_format: str | None = None,
               buyin: float | None = None, game_mode: str = "all") -> dict[str, dict[str, float]]:
        """Counter sums per player.

        Filters (context = the current table):
        - seats_mode "all": all formats; "same": same number of seats as
          `max_seats`; "hu_apart": heads-up on one side, 3+ handed on the other;
        - stakes_mode "all": all stakes; "same": same big blind as `bb` (same
          `buyin` when `game_format` is a tournament);
        - game_mode "all": every game format; "same": the same format as
          `game_format`; "family": cash games or tournaments, as `game_format`.
        """
        players = list(players)
        if not players:
            return {}
        rows = self._grouped(players, "ph.player", max_seats, bb, seats_mode, stakes_mode,
                             game_format, buyin, game_mode)
        result = {p: {k: 0.0 for k in ALL_COUNTERS} for p in players}
        for row in rows:
            result[row[0]] = dict(zip(ALL_COUNTERS, (v or 0 for v in row[1:])))
        return result

    def position_totals(self, player: str, max_seats: int | None = None, bb: float | None = None,
                        seats_mode: str = "all", stakes_mode: str = "all", game_format: str | None = None,
                        buyin: float | None = None, game_mode: str = "all") -> dict[str, dict[str, float]]:
        """A player's counters by position (UTG, HJ, CO, BTN, SB, BB...)."""
        rows = self._grouped([player], "ph.position", max_seats, bb, seats_mode, stakes_mode,
                             game_format, buyin, game_mode)
        return {r[0]: dict(zip(ALL_COUNTERS, (v or 0 for v in r[1:]))) for r in rows if r[0]}

    def _grouped(self, players: list[str], group: str, max_seats, bb, seats_mode, stakes_mode,
                 game_format=None, buyin=None, game_mode="all") -> list:
        sums = ", ".join(f"SUM(ph.{k})" for k in ALL_COUNTERS)
        marks = ", ".join("?" * len(players))
        where, params = [f"ph.player IN ({marks})"], list(players)
        if seats_mode == "same" and max_seats:
            where.append("h.max_seats = ?")
            params.append(max_seats)
        elif seats_mode == "hu_apart" and max_seats:
            where.append("h.max_seats <= 2" if max_seats <= 2 else "h.max_seats > 2")
        tournament = bool(game_format) and game_format != "cash"
        if stakes_mode == "same" and tournament:
            where.append("ABS(COALESCE(h.buyin, 0) - ?) < 1e-6")
            params.append(buyin or 0)
        elif stakes_mode == "same" and bb:
            where.append("ABS(h.bb - ?) < 1e-6")
            params.append(bb)
        if game_mode == "same" and game_format:
            where.append("COALESCE(h.format, 'cash') = ?")
            params.append(game_format)
        elif game_mode == "family" and game_format:
            where.append("COALESCE(h.format, 'cash') " + ("!= 'cash'" if tournament else "= 'cash'"))
        join = " JOIN hands h ON h.hand_id = ph.hand_id" if len(where) > 1 else ""
        return self.conn.execute(
            f"SELECT {group}, {sums} FROM player_hands ph{join} WHERE {' AND '.join(where)} GROUP BY {group}",
            params,
        ).fetchall()

    def period_totals(self, player: str, start: str | None = None, end: str | None = None,
                      position: str = "") -> dict[str, float]:
        """A player's counters between two dates (ISO, UTC; `end` excluded)."""
        where, params = ["ph.player = ?"], [player]
        if start:
            where.append("h.played_at >= ?")
            params.append(start)
        if end:
            where.append("h.played_at < ?")
            params.append(end)
        if position:
            where.append("ph.position = ?")
            params.append(position)
        sums = ", ".join(f"SUM(ph.{k})" for k in ALL_COUNTERS)
        row = self.conn.execute(f"SELECT {sums} FROM player_hands ph JOIN hands h ON h.hand_id = ph.hand_id "
                                f"WHERE {' AND '.join(where)}", params).fetchone()
        return dict(zip(ALL_COUNTERS, (v or 0 for v in row)))

    def weekly_totals(self, player: str, position: str = "") -> list[tuple[str, dict[str, float]]]:
        """A player's counters week by week: [(week start, counters)]."""
        where, params = ["ph.player = ?", "h.played_at IS NOT NULL"], [player]
        if position:
            where.append("ph.position = ?")
            params.append(position)
        sums = ", ".join(f"SUM(ph.{k})" for k in ALL_COUNTERS)
        # Monday of the hand's week
        week = "date(h.played_at, '-' || ((CAST(strftime('%w', h.played_at) AS INTEGER) + 6) % 7) || ' days')"
        rows = self.conn.execute(
            f"SELECT {week} w, {sums} FROM player_hands ph JOIN hands h ON h.hand_id = ph.hand_id "
            f"WHERE {' AND '.join(where)} GROUP BY w ORDER BY w", params).fetchall()
        return [(r[0], dict(zip(ALL_COUNTERS, (v or 0 for v in r[1:])))) for r in rows]

    # -- goals ----------------------------------------------------------------
    def goals(self) -> list[dict]:
        rows = self.conn.execute("SELECT id, stat, position, low, high, created_at FROM goals ORDER BY id").fetchall()
        return [{"id": r[0], "stat": r[1], "position": r[2], "low": r[3], "high": r[4], "created_at": r[5]}
                for r in rows]

    def add_goal(self, stat: str, low: float | None, high: float | None, position: str = "") -> int:
        with self.conn:
            existing = self.conn.execute("SELECT id FROM goals WHERE stat=? AND position=?", (stat, position)).fetchone()
            if existing:
                self.conn.execute("UPDATE goals SET low=?, high=? WHERE id=?", (low, high, existing[0]))
                return existing[0]
            cur = self.conn.execute("INSERT INTO goals (stat, position, low, high, created_at) VALUES (?,?,?,?,?)",
                                    (stat, position, low, high, datetime.now().isoformat(timespec="seconds")))
            return cur.lastrowid

    def delete_goal(self, goal_id: int) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM goals WHERE id=?", (goal_id,))

    def top_players(self, limit: int = 20) -> list[tuple[str, int]]:
        return self.conn.execute(
            "SELECT player, COUNT(*) n FROM player_hands GROUP BY player ORDER BY n DESC LIMIT ?",
            (limit,),
        ).fetchall()

    def heroes(self) -> list[str]:
        return [r[0] for r in self.conn.execute(
            "SELECT DISTINCT hero FROM hands WHERE hero IS NOT NULL").fetchall()]

    # -- notes and tags ------------------------------------------------------
    def notes(self, players: Iterable[str]) -> dict[str, PlayerNote]:
        players = list(players)
        if not players:
            return {}
        marks = ", ".join("?" * len(players))
        rows = self.conn.execute(
            f"SELECT player, tag, label, color, note FROM player_notes WHERE player IN ({marks})", players
        ).fetchall()
        return {r[0]: PlayerNote(r[0], r[1], r[2], r[3], r[4] or "") for r in rows}

    def note(self, player: str) -> PlayerNote:
        return self.notes([player]).get(player) or PlayerNote(player)

    def save_note(self, note: PlayerNote) -> None:
        with self.conn:
            if note.empty:
                self.conn.execute("DELETE FROM player_notes WHERE player=?", (note.player,))
                return
            self.conn.execute(
                "INSERT INTO player_notes(player, tag, label, color, note, updated_at) VALUES(?,?,?,?,?,?) "
                "ON CONFLICT(player) DO UPDATE SET tag=excluded.tag, label=excluded.label, "
                "color=excluded.color, note=excluded.note, updated_at=excluded.updated_at",
                (note.player, note.tag, note.label, note.color, note.note,
                 datetime.now().isoformat(timespec="seconds")),
            )

    # -- marked hands (review) ----------------------------------------------
    def mark(self, hand_id: str) -> dict:
        row = self.conn.execute("SELECT tags, comment, updated_at FROM hand_marks WHERE hand_id=?",
                                (hand_id,)).fetchone()
        if not row:
            return {"hand_id": hand_id, "tags": [], "comment": "", "updated_at": None}
        return {"hand_id": hand_id, "tags": [t for t in row[0].split(",") if t], "comment": row[1],
                "updated_at": row[2]}

    def save_mark(self, hand_id: str, tags: list[str], comment: str) -> dict:
        tags = sorted({t.strip()[:30] for t in tags if t and t.strip() and "," not in t})
        comment = (comment or "").strip()[:2000]
        with self.conn:
            if not tags and not comment:
                self.conn.execute("DELETE FROM hand_marks WHERE hand_id=?", (hand_id,))
            else:
                self.conn.execute(
                    "INSERT INTO hand_marks VALUES (?,?,?,?) ON CONFLICT(hand_id) DO UPDATE SET "
                    "tags=excluded.tags, comment=excluded.comment, updated_at=excluded.updated_at",
                    (hand_id, ",".join(tags), comment, datetime.now().isoformat(timespec="seconds")))
        return self.mark(hand_id)

    def mark_tags(self) -> dict[str, int]:
        """Tags in use and the number of hands for each."""
        counts: dict[str, int] = {}
        for (tags,) in self.conn.execute("SELECT tags FROM hand_marks"):
            for t in tags.split(","):
                if t:
                    counts[t] = counts.get(t, 0) + 1
        return counts

    # -- file tracking ---------------------------------------------------------
    # -- tournament results (summary files) ----------------------------------
    def save_tournament(self, t) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT OR REPLACE INTO main.tournaments VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (t.tournament_id, t.player or "", t.name, t.format, t.cost, t.fee, t.prize, t.rank, t.entrants,
                 t.prizepool, t.started_at, t.duration, int(t.play_money), int(t.ticket)))

    def tournament_rows(self, player: str | None = None, formats=None) -> list[dict]:
        """Finished real-money tournaments, most recent first. The format comes
        from the hands when they were imported (more reliable than the name)."""
        formats = tuple(formats) if formats is not None else self.scope
        sql = ("SELECT t.tournament_id, t.name, COALESCE((SELECT h.format FROM main.hands h "
               "WHERE h.tournament_id = t.tournament_id LIMIT 1), t.format) AS fmt, t.cost, t.prize, t.rank, "
               "t.entrants, t.started_at, t.duration, t.ticket FROM main.tournaments t "
               "WHERE t.rank IS NOT NULL AND t.play_money = 0")
        args: list = []
        if player:
            sql += " AND t.player = ?"
            args.append(player)
        sql += " ORDER BY t.started_at DESC, t.tournament_id DESC"
        keys = ("id", "name", "format", "cost", "prize", "rank", "entrants", "started_at", "duration", "ticket")
        rows = [dict(zip(keys, r)) for r in self.conn.execute(sql, args)]
        if self.rooms:
            from opentracker.tournaments import tournament_room
            rows = [r for r in rows if tournament_room(r["id"]) in self.rooms]
        if formats is not None:
            rows = [r for r in rows if r["format"] in formats]
        for r in rows:
            r["net"] = round((r["prize"] or 0) - (r["cost"] or 0), 2)
            r["ticket"] = bool(r["ticket"])
        return rows

    def file_offset(self, path: str) -> int:
        row = self.conn.execute("SELECT offset FROM files WHERE path=?", (path,)).fetchone()
        return row[0] if row else 0

    def set_file_offset(self, path: str, offset: int) -> None:
        with self.conn:
            self.conn.execute(
                "INSERT INTO files(path, offset) VALUES(?, ?) "
                "ON CONFLICT(path) DO UPDATE SET offset=excluded.offset",
                (path, offset),
            )
