"""Reading Winamax hand histories (PokerStars, GGPoker and WPN: see parser_stars;
iPoker, partypoker / PMU and 888poker: see parser_rooms).

A Winamax history file contains a series of hands, each starting with a line
like:

    Winamax Poker - CashGame - HandId: #123-45-678 - Holdem no limit (0.01€/0.02€) - 2026/11/23 20:30:45 UTC

Tournaments (Expresso, sit and go, multi-table) have their own header and a
table name that carries the tournament id and table number:

    Winamax Poker - Tournament "Expresso" buyIn: 0.92€ + 0.08€ level: 1 - HandId: #... - Holdem no limit (10/20) - ...
    Table: 'Expresso(123456789)#0' 3-max (real money) Seat #1 is the button

The parser is deliberately lenient (currency symbols, commas, names with
spaces) to cope with small format variations.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import datetime
from typing import Callable, Iterator

# The first line of a hand: Winamax, PokerStars, GGPoker, WPN (see parser_stars),
# partypoker / PMU or 888poker (see parser_rooms)
HEADER_RE = re.compile(r"^(?:Winamax Poker - .*HandId: #|PokerStars (?:Zoom |Home Game )?Hand #|Poker Hand #"
                       r"|(?:Game )?Hand #\d+ - |(?:#Game No : \d+\s*\n)?\*{5} [^\n]*?Hand History [Ff]or Game \w+)",
                       re.MULTILINE)
ROOMS = ("winamax", "pokerstars", "ggpoker", "ipoker", "partypoker", "888poker", "wpn")

_HEADER_PARSE = re.compile(
    r"^Winamax Poker - (?P<kind>.+?) - HandId: #(?P<id>[\w-]+) - "
    r"(?P<game>.+?) \((?P<stakes>[^)]*)\) - (?P<date>\d{4}/\d{2}/\d{2} \d{2}:\d{2}:\d{2})"
)
_TABLE_RE = re.compile(
    r"^Table: '(?P<name>.+)' (?P<max>\d+)-max.*?(?:Seat #(?P<button>\d+) is the button)?\s*$"
)
_SEAT_RE = re.compile(r"^Seat (?P<seat>\d+): (?P<name>.+) \((?P<stack>[^,)]+)[^)]*\)\s*$")
_DEALT_RE = re.compile(r"^Dealt to (?P<name>.+?) \[(?P<cards>[^\]]+)\]")
_STREET_RE = re.compile(r"^\*\*\* (?P<street>[A-Z /-]+?) \*\*\*(?P<rest>.*)$")
_ACTION_RE = re.compile(
    r"^(?P<name>.+?) (?P<verb>folds|checks|calls|bets|raises|"
    r"posts small blind|posts big blind|posts ante|posts straddle|posts dead blind)"
    r"(?: (?P<amt>[^\s]+))?(?: to (?P<to>[^\s]+))?(?P<allin> and is all-in)?"
    r"(?P<oop> out of position)?\s*$"
)
# ESCAPE: money added to the pot by Winamax before the hand
_ADDED_RE = re.compile(r"^Escape to Pot: total (?P<amt>\S+)\s*$")
_COLLECT_RE = re.compile(r"^(?P<name>.+?) collected (?P<amt>[^\s]+) from")
_SHOWS_RE = re.compile(r"^(?P<name>.+?) shows \[(?P<cards>[^\]]+)\]")
_UNCALLED_RE = re.compile(r"^Uncalled bet \((?P<amt>[^)]+)\) returned to (?P<name>.+?)\s*$")
_SUMMARY_WON_RE = re.compile(r"^Seat \d+: (?P<name>.+?)(?: \([^)]*\))? (?:showed \[[^\]]*\] and )?won (?P<amt>[^\s]+)")
_CARDS_RE = re.compile(r"\[([^\]]+)\]")
_TOURNAMENT_RE = re.compile(
    r'^Tournament "(?P<name>.*)" buyIn: (?P<buyin>.*?)(?: level: (?P<level>\d+))?\s*$'
)
_TABLE_TOURNAMENT_RE = re.compile(r"\((?P<id>\d+)\)#(?P<table>\d+)\s*$")
_POT_RE = re.compile(r"^Total pot (?P<pot>\S+)(?: \| (?:Rake (?P<rake>\S+)|No rake))?")
# Sections whose unrecognised lines don't matter for the stats
_IGNORED_SECTIONS = {"summary", "showdown"}

# Game formats, in display order
FORMATS = ("cash", "expresso", "sng", "mtt")
TOURNAMENT_FORMATS = ("expresso", "sng", "mtt")

STREETS = ("preflop", "flop", "turn", "river")
_STREET_NAMES = {
    "PRE-FLOP": "preflop",
    "PREFLOP": "preflop",
    "FLOP": "flop",
    "TURN": "turn",
    "RIVER": "river",
    "SHOW DOWN": "showdown",
    "SHOWDOWN": "showdown",
    "SUMMARY": "summary",
    "ANTE/BLINDS": "blinds",
}


def parse_amount(text: str | None) -> float:
    """Converts '1,234.50€', '€0.02', '0,02 €' or '2€' to a float."""
    if not text:
        return 0.0
    cleaned = re.sub(r"[^\d.,]", "", text)
    if not cleaned:
        return 0.0
    if "," in cleaned and "." in cleaned:
        cleaned = cleaned.replace(",", "")  # thousands separator
    elif "," in cleaned:
        cleaned = cleaned.replace(",", ".")
    try:
        return float(cleaned)
    except ValueError:
        return 0.0


def parse_buyin(text: str) -> float:
    """Total buy-in of a tournament header: '0.92€ + 0.08€', '0.92-0.08',
    '22.5€ + 22.5€ + 5€' (bounty) -> 1.0, 50.0; 'Free', 'Ticket only' -> 0."""
    total = 0.0
    for part in re.split(r"\s*\+\s*|(?<=\d)-(?=\d)", text or ""):
        total += parse_amount(part)
    return round(total, 2)


def game_format(kind: str, table: str = "") -> str:
    """'cash', 'expresso', 'sng' or 'mtt' from the header and table name.

    Cash games include ESCAPE and the older Go Fast (fast fold). Among
    tournaments, Expresso is named as such; a sit and go is played on a single
    table, numbered #0 by Winamax, while multi-table tournaments number their
    tables from 1."""
    low = kind.lower()
    if not low.startswith("tournament"):
        return "cash"
    if "expresso" in low:
        return "expresso"
    m = _TABLE_TOURNAMENT_RE.search(table)
    if m and int(m["table"]) == 0:
        return "sng"
    return "mtt"


@dataclass
class Action:
    street: str  # preflop, flop, turn, river
    player: str
    # fold, check, call, bet, raise, post_sb, post_bb, post_ante,
    # post_other (blinde vivante hors position, straddle), post_dead (blinde morte)
    kind: str
    amount: float = 0.0  # amount added (call/bet) or raise (raise "X to Y" -> X)
    to: float = 0.0  # for raise: total bet on the street
    allin: bool = False

    @property
    def is_post(self) -> bool:
        return self.kind.startswith("post_")


@dataclass
class Hand:
    hand_id: str
    kind: str = ""
    game: str = ""
    table: str = ""
    max_seats: int = 6
    button_seat: int | None = None
    sb: float = 0.0
    bb: float = 0.0
    played_at: datetime | None = None
    seats: dict[int, tuple[str, float]] = field(default_factory=dict)
    hero: str | None = None
    hero_cards: str | None = None
    actions: list[Action] = field(default_factory=list)
    board: list[str] = field(default_factory=list)
    collected: dict[str, float] = field(default_factory=dict)
    shown: dict[str, str] = field(default_factory=dict)
    uncalled: dict[str, float] = field(default_factory=dict)
    # On Winamax, "Total pot" is net of rake and includes uncalled bets
    total_pot: float | None = None
    rake: float = 0.0
    added_money: float = 0.0  # "Escape to Pot" (ESCAPE)
    play_money: bool = False  # "Table: '...' 5-max (play money)"
    # Tournaments
    tournament_id: str | None = None
    tournament_name: str | None = None
    buyin: float = 0.0  # total, rake and bounty included
    level: int | None = None
    unknown_lines: list[str] = field(default_factory=list)
    raw: str = ""
    room: str = "winamax"  # winamax, pokerstars, ggpoker
    fmt: str | None = None  # game format, when the room's own rules set it

    @property
    def is_cash(self) -> bool:
        """Regular cash game, ESCAPE or Go Fast (Winamax's fast fold cash games)."""
        return not self.is_tournament

    @property
    def is_tournament(self) -> bool:
        return self.kind.lower().startswith("tournament")

    @property
    def format(self) -> str:
        """'cash', 'expresso', 'sng' or 'mtt'."""
        return self.fmt or game_format(self.kind, self.table)

    @property
    def players(self) -> list[str]:
        """Players who took part in the hand, in seat order."""
        acting = {a.player for a in self.actions}
        return [name for _seat, (name, _stack) in sorted(self.seats.items()) if name in acting]

    def seat_of(self, player: str) -> int | None:
        for seat, (name, _stack) in self.seats.items():
            if name == player:
                return seat
        return None

    def streets_seen(self) -> set[str]:
        streets = {"preflop"}
        if len(self.board) >= 3:
            streets.add("flop")
        if len(self.board) >= 4:
            streets.add("turn")
        if len(self.board) >= 5:
            streets.add("river")
        return streets


class ParseError(ValueError):
    pass


def split_hands(text: str) -> list[str]:
    """Splits a file's content into text blocks, one per hand."""
    text = text.replace("\ufeff", "")
    if "<game gamecode=" in text:
        from opentracker.parser_rooms import split_ipoker
        return split_ipoker(text)
    starts = [m.start() for m in HEADER_RE.finditer(text)]
    chunks = []
    for i, start in enumerate(starts):
        end = starts[i + 1] if i + 1 < len(starts) else len(text)
        chunks.append(text[start:end].strip())
    return [c for c in chunks if c]


def _resolve_name(raw_name: str, known: list[str]) -> str:
    return raw_name if raw_name in known or not known else _closest(raw_name, known)


def _closest(raw_name: str, known: list[str]) -> str:
    # Names appear unchanged in the actions; this safety net handles any
    # extra spaces.
    stripped = raw_name.strip()
    for name in known:
        if name.strip() == stripped:
            return name
    return raw_name


def parse_hand(text: str) -> Hand:
    lines = [line.rstrip("\r") for line in text.strip().splitlines()]
    if not lines:
        raise ParseError("empty hand")
    first = lines[0].lstrip("\ufeff")
    if first.startswith("<ipoker>"):
        from opentracker.parser_rooms import parse_ipoker_hand
        return parse_ipoker_hand(text)
    if first.startswith(("#Game No", "*****")):
        from opentracker.parser_rooms import parse_party_hand
        return parse_party_hand(text)
    if not first.startswith("Winamax"):
        from opentracker.parser_stars import parse_stars_hand
        return parse_stars_hand(text)
    header = _HEADER_PARSE.match(lines[0].lstrip("﻿"))
    if not header:
        raise ParseError(f"unrecognised header: {lines[0][:80]!r}")

    hand = Hand(hand_id=header["id"], kind=header["kind"], game=header["game"], raw=text.strip())
    tour = _TOURNAMENT_RE.match(header["kind"])
    if tour:
        hand.tournament_name = tour["name"]
        hand.buyin = parse_buyin(tour["buyin"])
        hand.level = int(tour["level"]) if tour["level"] else None
    stakes = [parse_amount(s) for s in header["stakes"].split("/") if s.strip()]
    if len(stakes) >= 2:
        hand.sb, hand.bb = stakes[-2], stakes[-1]
    elif stakes:
        hand.bb = stakes[0]
        hand.sb = stakes[0] / 2
    try:
        hand.played_at = datetime.strptime(header["date"], "%Y/%m/%d %H:%M:%S")
    except ValueError:
        hand.played_at = None

    section = "header"
    known: list[str] = []
    summary_won: dict[str, float] = {}

    for line in lines[1:]:
        if not line.strip():
            continue
        street_m = _STREET_RE.match(line)
        if street_m:
            section = _STREET_NAMES.get(street_m["street"].strip(), street_m["street"].strip().lower())
            if section in ("flop", "turn", "river"):
                groups = _CARDS_RE.findall(street_m["rest"])
                cards = " ".join(groups).split()
                if len(cards) > len(hand.board):
                    hand.board = cards
            continue

        if section == "header":
            table_m = _TABLE_RE.match(line)
            if table_m:
                hand.table = table_m["name"]
                tour_m = _TABLE_TOURNAMENT_RE.search(hand.table)
                if tour_m and hand.is_tournament:
                    hand.tournament_id = tour_m["id"]
                hand.max_seats = int(table_m["max"])
                hand.play_money = "(play money)" in line
                if table_m["button"]:
                    hand.button_seat = int(table_m["button"])
                continue
            seat_m = _SEAT_RE.match(line)
            if seat_m:
                name = seat_m["name"]
                hand.seats[int(seat_m["seat"])] = (name, parse_amount(seat_m["stack"]))
                known.append(name)
                continue
            added_m = _ADDED_RE.match(line)
            if added_m:
                hand.added_money += parse_amount(added_m["amt"])
                continue

        if section == "summary":
            won_m = _SUMMARY_WON_RE.match(line)
            if won_m:
                name = _resolve_name(won_m["name"], known)
                summary_won[name] = summary_won.get(name, 0.0) + parse_amount(won_m["amt"])
            board_m = re.match(r"^Board: \[([^\]]+)\]", line)
            if board_m and not hand.board:
                hand.board = board_m.group(1).split()
            pot_m = _POT_RE.match(line)
            if pot_m:
                hand.total_pot = parse_amount(pot_m["pot"])
                hand.rake = parse_amount(pot_m["rake"])
            continue

        dealt_m = _DEALT_RE.match(line)
        if dealt_m:
            hand.hero = _resolve_name(dealt_m["name"], known)
            hand.hero_cards = dealt_m["cards"]
            continue

        collect_m = _COLLECT_RE.match(line)
        if collect_m:
            name = _resolve_name(collect_m["name"], known)
            hand.collected[name] = hand.collected.get(name, 0.0) + parse_amount(collect_m["amt"])
            continue

        shows_m = _SHOWS_RE.match(line)
        if shows_m:
            hand.shown[_resolve_name(shows_m["name"], known)] = shows_m["cards"]
            continue

        uncalled_m = _UNCALLED_RE.match(line)
        if uncalled_m:
            name = _resolve_name(uncalled_m["name"], known)
            hand.uncalled[name] = hand.uncalled.get(name, 0.0) + parse_amount(uncalled_m["amt"])
            continue

        action_m = _ACTION_RE.match(line)
        if action_m:
            street = section if section in STREETS else "preflop"
            hand.actions.append(_make_action(street, action_m, known))
            continue

        if section not in _IGNORED_SECTIONS:
            hand.unknown_lines.append(line)

    if not hand.collected and summary_won:
        hand.collected = summary_won
    if not hand.table:
        raise ParseError(f"hand {hand.hand_id}: 'Table:' line not found")
    return hand


def _make_action(street: str, m: re.Match, known: list[str]) -> Action:
    verb = m["verb"]
    player = _resolve_name(m["name"], known)
    amount = parse_amount(m["amt"])
    to = parse_amount(m["to"])
    kind = {
        "folds": "fold",
        "checks": "check",
        "calls": "call",
        "bets": "bet",
        "raises": "raise",
        "posts small blind": "post_sb",
        "posts big blind": "post_bb",
        "posts ante": "post_ante",
        "posts straddle": "post_other",
        "posts dead blind": "post_other",
    }[verb]
    if m["oop"]:
        # Blinds posted when joining the table ("out of position"). Winamax
        # counts both in the player's "raises X to Y" total, so they are
        # added to the player's street bet, like a live blind.
        kind = "post_other"
    if kind == "raise" and not to:
        to = amount
    return Action(street=street, player=player, kind=kind, amount=amount, to=to, allin=bool(m["allin"]))


def iter_hands(text: str, on_error: Callable[[str, Exception], None] | None = None) -> Iterator[Hand]:
    """Parses every hand in a text. Unreadable hands are skipped and reported
    to `on_error(text, error)`."""
    for chunk in split_hands(text):
        try:
            yield parse_hand(chunk)
        except Exception as exc:  # a corrupted hand must not block anything
            if on_error:
                on_error(chunk, exc)
