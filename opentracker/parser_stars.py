"""Reading PokerStars, GGPoker and WPN hand histories (English).

Both rooms write the same family of format, close to Winamax's:

    PokerStars Hand #254446563962:  Hold'em No Limit ($0.01/$0.02 USD) - 2026/01/05 14:02:03 CET [2026/01/05 8:02:03 ET]
    PokerStars Hand #254446563963: Tournament #3812345678, $0.98+$0.12 USD Hold'em No Limit - Level I (10/20) - 2026/01/05 ...
    Table 'Achernar II' 6-max Seat #1 is the button
    Seat 1: player ($2 in chips)
    player: raises $0.04 to $0.06

GGPoker (files downloaded from PokerCraft) starts its hands with
"Poker Hand #RC123: ..." and names the hero "Hero". The Winning Poker Network
(WPN: ACR, Americas Cardroom) writes the same lines under its own header:

    Hand #68217077 - Holdem(No Limit) - $0.05/$0.10 - 2019/06/28 02:38:17 UTC
    Game Hand #1296393662 - $5,000 GTD Tournament #27099516 - Holdem(No Limit) - Level 10 (3000.00/6000.00)- 2022/07/11 01:11:44 UTC
    Blitz Poker 6-max Seat #1 is the button

The hands are turned into the same `Hand` objects as Winamax's, so every
analysis works on them. Hand ids get a room prefix ("PS", "GG") so they can
never collide with Winamax ids ("WP" for WPN).
"""

from __future__ import annotations

import re
from datetime import datetime

from opentracker.parser import STREETS, Action, Hand, ParseError, _CARDS_RE, _resolve_name, parse_amount, parse_buyin


def _amt(text: str | None) -> float:
    """'$1,234.50', '2,460', '€0.02' -> float: here the comma only separates thousands."""
    return parse_amount((text or "").replace(",", ""))

HEADER = r"(?:PokerStars (?:Zoom |Home Game )?Hand #|Poker Hand #|(?:Game )?Hand #\d+ - )"
_WPN_HEADER = re.compile(
    r"^(?:Game )?Hand #(?P<id>\d+) - (?:(?P<tname>.*?)\s*Tournament #(?P<tid>\d+) - )?(?P<game>[^-]+?\([^)]*\))"
    r"(?: - (?!Level)(?P<stakes>[^-]+?))?(?:\s*-\s*Level (?P<level>\d+) \((?P<lstakes>[^)]*)\))?\s*-\s*"
    r"(?P<date>\d{4}/\d{1,2}/\d{1,2} \d{1,2}:\d{2}:\d{2})"
)
_HEADER_PARSE = re.compile(
    r"^(?P<site>PokerStars(?: Zoom| Home Game)?|Poker) Hand #(?P<id>\w+):\s+(?P<rest>.+?) - "
    r"(?P<date>\d{4}/\d{1,2}/\d{1,2} \d{1,2}:\d{2}:\d{2})"
)
_TOURNAMENT = re.compile(r"^Tournament #(?P<id>\d+),\s*(?P<what>.*?)\s*(?P<game>(?:Hold'em|Omaha|Razz|Stud|Triple|5 Card|Courchevel|Short Deck).*)$")
_LEVEL = re.compile(r"\s+-\s+Level\s*(?P<level>[IVXLCDM]+|\d+)\s*\((?P<stakes>.*)\)\s*$")
_CASH = re.compile(r"^(?P<game>.+?)\s*\((?P<stakes>[^)]*)\)\s*$")
_TABLE = re.compile(r"^Table '(?P<name>.+)' (?P<max>\d+)-max(?P<rest>.*?)(?:Seat #(?P<button>\d+) is the button)?\s*$")
# WPN cash tables: "Blitz Poker 6-max Seat #1 is the button"
_WPN_TABLE = re.compile(r"^(?P<name>.+?) (?P<max>\d+)-max(?P<rest>.*?)Seat #(?P<button>\d+) is the button\s*$")
_SEAT = re.compile(r"^Seat (?P<seat>\d+): (?P<name>.+?) \((?P<stack>[^)]+?) in chips[^)]*\)")
_WPN_SEAT = re.compile(r"^Seat (?P<seat>\d+): (?P<name>.+?) \((?P<stack>[$€£]?[\d.,]+)\)\s*$")
_DEALT = re.compile(r"^Dealt to (?P<name>.+?) \[(?P<cards>[^\]]+)\]")
_STREET = re.compile(r"^\*\*\* (?P<street>[A-Z /-]+?) \*\*\*(?P<rest>.*)$")
_ACTION = re.compile(
    r"^(?P<name>.+?): (?P<verb>folds|checks|calls|bets|raises|posts small blind|posts big blind|"
    r"posts the ante|posts ante|posts small & big blinds|posts straddle|posts the small blind|posts the big blind|"
    r"posts dead blind|posts dead small blind|posts dead)"
    r"(?: (?P<amt>[^\s]+))?(?: to (?P<to>[^\s]+))?(?P<allin> and is all-in)?\s*$"
)
# WPN writes the same actions without the colon: "Player3 raises $0.22 to $0.22"
_WPN_ACTION = re.compile(_ACTION.pattern.replace(": (?P<verb>", " (?P<verb>", 1))
_WPN_SHOWS = re.compile(r"^(?P<name>.+?) shows \[(?P<cards>[^\]]+)\]")
_COLLECT = re.compile(r"^(?P<name>.+?) collected (?P<amt>[^\s]+) from")
_SHOWS = re.compile(r"^(?P<name>.+?): shows \[(?P<cards>[^\]]+)\]")
_UNCALLED = re.compile(r"^Uncalled bet \((?P<amt>[^)]+)\) returned to (?P<name>.+?)\s*$")
_POT = re.compile(r"^Total pot (?P<pot>[^\s|]+).*?(?:\| Rake (?P<rake>[^\s|]+))?(?:\s|\||$)")
_RAKE = re.compile(r"\| Rake (?P<rake>[^\s|]+)")
_BOARD = re.compile(r"^Board \[([^\]]+)\]")
# Table chatter and seat changes: nothing to count
_NOISE = re.compile(
    r"(?: said, \"| is sitting out| has timed out| is disconnected| is connected| has returned| leaves the table|"
    r" joins the table| will be allowed to play| mucks hand| doesn't show hand| finished the tournament|"
    r" wins the tournament| re-buys| takes the add-on| cashed out| sits out|: sits out|^Dealt to [^\[]+$|"
    r"^Hand was run| wins (?:the )?\$?[\d.,]+ for eliminating| has requested TIME| was removed from the table|"
    r"^(?:Main|Side) pot(?: \d+)? [$€£]?[\d.,]+$|: does not show$| does not show$)"
)
_STREET_NAMES = {"HOLE CARDS": "preflop", "FLOP": "flop", "TURN": "turn", "RIVER": "river",
                 "FIRST FLOP": "flop", "FIRST TURN": "turn", "FIRST RIVER": "river",
                 "SHOW DOWN": "showdown", "SHOWDOWN": "showdown", "FIRST SHOW DOWN": "showdown", "SUMMARY": "summary"}
_ROMAN = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


def _roman(text: str) -> int | None:
    if text.isdigit():
        return int(text)
    total = 0
    for a, b in zip(text, text[1:] + " "):
        v = _ROMAN.get(a, 0)
        total += -v if _ROMAN.get(b, 0) > v else v
    return total or None


def _stakes(text: str) -> tuple[float, float]:
    """'$0.01/$0.02 USD', '10/20', '300/600(75)' -> small and big blind."""
    text = re.sub(r"\(.*?\)", "", text)
    parts = [_amt(p) for p in text.split("/") if p.strip()]
    if len(parts) >= 2:
        return parts[0], parts[1]
    return (parts[0] / 2, parts[0]) if parts else (0.0, 0.0)


def parse_stars_hand(text: str) -> Hand:
    lines = [line.rstrip("\r") for line in text.strip().splitlines()]
    if not lines:
        raise ParseError("empty hand")
    first = lines[0].lstrip("﻿")
    wpn = _WPN_HEADER.match(first)
    if wpn:
        hand = _wpn_header(wpn, text)
    else:
        header = _HEADER_PARSE.match(first)
        if not header:
            raise ParseError(f"unrecognised header: {lines[0][:80]!r}")
        hand = _stars_header(header, text)
    return _body(hand, lines)


def _wpn_header(m: re.Match, text: str) -> Hand:
    hand = Hand(hand_id="WP" + m["id"], raw=text.strip())
    hand.room = "wpn"
    hand.game = m["game"].strip()
    if m["tid"]:
        hand.kind = "Tournament"
        hand.tournament_id = "WP" + m["tid"]
        hand.tournament_name = (m["tname"] or "").strip(" -") or None
        hand.level = int(m["level"]) if m["level"] else None
        hand.sb, hand.bb = _stakes(m["lstakes"] or "")
    else:
        hand.kind = "CashGame"
        hand.sb, hand.bb = _stakes(m["stakes"] or "")
        hand.play_money = not re.search(r"[$€£]", m["stakes"] or "")
    try:
        hand.played_at = datetime.strptime(m["date"], "%Y/%m/%d %H:%M:%S")
    except ValueError:
        hand.played_at = None
    return hand


def _stars_header(header: re.Match, text: str) -> Hand:
    gg = header["site"] == "Poker"
    room = "ggpoker" if gg else "pokerstars"
    hand = Hand(hand_id=("GG" if gg else "PS") + header["id"], raw=text.strip())
    hand.room = room
    rest = header["rest"]
    tour = _TOURNAMENT.match(rest)
    if tour:
        level = _LEVEL.search(tour["game"])
        game = tour["game"][:level.start()] if level else tour["game"]
        hand.kind = "Tournament"
        hand.game = game.strip()
        hand.tournament_id = ("GG" if gg else "PS") + tour["id"]
        what = tour["what"]
        money = re.findall(r"[$€£]?\d[\d.,]*(?:\s*\+\s*[$€£]?\d[\d.,]*)*", what)
        name = what.replace(money[-1], "") if money else what
        hand.tournament_name = re.sub(r"\s+", " ", re.sub(r"\b(?:USD|EUR|GBP)\b", "", name)).strip(" ,") or None
        hand.buyin = parse_buyin(money[-1].replace(",", "")) if money and "freeroll" not in what.lower() else 0.0
        if level:
            hand.level = _roman(level["level"])
            hand.sb, hand.bb = _stakes(level["stakes"])
    else:
        cash = _CASH.match(rest)
        if not cash:
            raise ParseError(f"hand {hand.hand_id}: game not recognised")
        hand.kind = "CashGame"
        hand.game = cash["game"].strip()
        hand.sb, hand.bb = _stakes(cash["stakes"])
        hand.play_money = not re.search(r"[$€£]|USD|EUR|GBP", cash["stakes"])
    try:
        hand.played_at = datetime.strptime(header["date"], "%Y/%m/%d %H:%M:%S")
    except ValueError:
        hand.played_at = None
    return hand


def _body(hand: Hand, lines: list[str]) -> Hand:
    section = "header"
    pots = [0.0, 0.0]  # WPN: "Main pot $79.20 | Rake $0.80", one line per pot
    known: list[str] = []
    summary_won: dict[str, float] = {}
    for line in lines[1:]:
        if not line.strip():
            continue
        street_m = _STREET.match(line)
        if street_m:
            name = street_m["street"].strip()
            section = _STREET_NAMES.get(name, name.lower())
            if section in ("flop", "turn", "river"):
                cards = " ".join(_CARDS_RE.findall(street_m["rest"])).split()
                if len(cards) > len(hand.board):
                    hand.board = cards
            continue
        if section == "header":
            table_m = _TABLE.match(line)
            if table_m:
                hand.table = table_m["name"]
                hand.max_seats = int(table_m["max"])
                if "play money" in line.lower():
                    hand.play_money = True
                if table_m["button"]:
                    hand.button_seat = int(table_m["button"])
                continue
            wpn_table = _WPN_TABLE.match(line) if hand.room == "wpn" and not hand.table else None
            if wpn_table:
                hand.table = wpn_table["name"]
                hand.max_seats = int(wpn_table["max"])
                hand.button_seat = int(wpn_table["button"])
                continue
            seat_m = _SEAT.match(line) or _WPN_SEAT.match(line)
            if seat_m:
                hand.seats[int(seat_m["seat"])] = (seat_m["name"], _amt(seat_m["stack"]))
                known.append(seat_m["name"])
                continue
        pot_rake = re.match(r"^(?:Main|Side) pot(?: \d+)? ([$€£]?[\d.,]+) \| Rake ([$€£]?[\d.,]+)", line)
        if pot_rake:
            pots[0] += _amt(pot_rake[1])
            pots[1] += _amt(pot_rake[2])
            continue
        if section == "summary":
            pot_m = _POT.match(line)
            if pot_m:
                hand.total_pot = _amt(pot_m["pot"])
                rake_m = _RAKE.search(line)
                hand.rake = _amt(rake_m["rake"]) if rake_m else 0.0
                continue
            board_m = _BOARD.match(line)
            if board_m and not hand.board:
                hand.board = board_m.group(1).split()
            won = re.match(r"^Seat \d+: (?P<name>.+?)(?: \([^)]*\))* (?:showed \[[^\]]*\] and |did not show and )?"
                           r"(?:won|collected) \(?(?P<amt>[$€£]?[\d.,]+)", line)
            if won:
                name = _resolve_name(won["name"], known)
                summary_won[name] = summary_won.get(name, 0.0) + _amt(won["amt"])
            continue
        dealt_m = _DEALT.match(line)
        if dealt_m:
            hand.hero = _resolve_name(dealt_m["name"], known)
            hand.hero_cards = dealt_m["cards"]
            continue
        action_m = _ACTION.match(line) or (_WPN_ACTION.match(line) if hand.room == "wpn" else None)
        if action_m:
            street = section if section in STREETS else "preflop"
            hand.actions.extend(_actions(street, action_m, known, hand.sb))
            continue
        collect_m = _COLLECT.match(line)
        if collect_m:
            name = _resolve_name(collect_m["name"], known)
            hand.collected[name] = hand.collected.get(name, 0.0) + _amt(collect_m["amt"])
            continue
        shows_m = _SHOWS.match(line) or (_WPN_SHOWS.match(line) if hand.room == "wpn" else None)
        if shows_m:
            hand.shown[_resolve_name(shows_m["name"], known)] = shows_m["cards"]
            continue
        uncalled_m = _UNCALLED.match(line)
        if uncalled_m:
            name = _resolve_name(uncalled_m["name"], known)
            hand.uncalled[name] = hand.uncalled.get(name, 0.0) + _amt(uncalled_m["amt"])
            continue
        if _NOISE.search(line) or section in ("summary", "showdown"):
            continue
        hand.unknown_lines.append(line)

    if hand.total_pot is None and pots[0]:
        hand.total_pot, hand.rake = round(pots[0] + pots[1], 2), round(pots[1], 2)
    elif pots[1] and not hand.rake:
        hand.rake = round(pots[1], 2)
    if not hand.collected and summary_won:
        hand.collected = summary_won
    if not hand.table:
        raise ParseError(f"hand {hand.hand_id}: 'Table' line not found")
    if hand.total_pot is not None:
        # Like Winamax's "Total pot": rake deducted, uncalled bets included
        hand.total_pot = round(hand.total_pot - hand.rake + sum(hand.uncalled.values()), 2)
    if hand.is_tournament:
        hand.fmt = "expresso" if hand.max_seats == 3 else "mtt"
    if hand.room == "wpn" and hand.hero is None and any(n == "Hero" for n, _s in hand.seats.values()):
        hand.hero = "Hero"
    return hand


def _actions(street: str, m: re.Match, known: list[str], sb: float) -> list[Action]:
    player = _resolve_name(m["name"], known)
    amount = _amt(m["amt"])
    to = _amt(m["to"])
    verb = m["verb"]
    if verb == "posts small & big blinds":
        # the small blind part is dead money, the big blind part a live bet
        dead = min(sb, amount)
        return [Action(street=street, player=player, kind="post_dead", amount=dead),
                Action(street=street, player=player, kind="post_other", amount=round(amount - dead, 2))]
    kind = {"folds": "fold", "checks": "check", "calls": "call", "bets": "bet", "raises": "raise",
            "posts small blind": "post_sb", "posts big blind": "post_bb", "posts the ante": "post_ante",
            "posts ante": "post_ante", "posts the small blind": "post_sb", "posts the big blind": "post_bb",
            "posts straddle": "post_other", "posts dead blind": "post_other", "posts dead small blind": "post_dead", "posts dead": "post_dead"}[verb]
    if kind == "raise" and not to:
        to = amount
    return [Action(street=street, player=player, kind=kind, amount=amount, to=to, allin=bool(m["allin"]))]
