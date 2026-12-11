"""Reading iPoker, partypoker / PMU and 888poker hand histories.

These rooms don't write the "raises X to Y" lines of Winamax and PokerStars:

* partypoker (and PMU, on the same software) and 888poker give each action
  the amount it adds to the pot::

      ***** Hand History for Game 15492724092 *****
      $10 USD NL Texas Hold'em - Wednesday,August 31, 01:41:34 MESZ 2016
      Player4 raises [ $0.20 USD ]

      ***** 888poker Hand History for Game 6551093 *****
      $0.12/$0.25 Blinds No Limit Holdem - *** 05 06 2022 23:06:24
      ABHISHEK4995 raises [$0.62]

* iPoker (Betclic, Unibet's old client, Everest, TurboPoker...) writes XML:
  a <session> holding <game> elements, each action with a numeric type.

Nor do they give the rake or the uncalled bets: both are worked out from what
each player put in and what the winners took, so every hand ends up like a
Winamax one (see `_finish`). Hand ids get a room prefix ("IP", "PP", "8P").
"""

from __future__ import annotations

import re
import xml.etree.ElementTree as ET
from datetime import datetime

from opentracker.parser import Action, Hand, ParseError

IPOKER_START = re.compile(r"<game\s+gamecode=")

_MONTHS = {m: i for i, m in enumerate(
    ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"], 1)}


def _num(text: str | None) -> float:
    """'$48,47 USD', '1,500', '222,75$', '£0.05' -> float. A comma followed by
    exactly two digits is a decimal comma, otherwise a thousands separator."""
    m = re.search(r"\d[\d.,]*", text or "")
    if not m:
        return 0.0
    raw = m.group().rstrip(".,")
    if "," in raw and "." in raw:
        raw = raw.replace(",", "")
    elif "," in raw:
        raw = raw.replace(",", ".") if re.search(r",\d{2}$", raw) and raw.count(",") == 1 else raw.replace(",", "")
    try:
        return float(raw)
    except ValueError:
        return 0.0


def _card(code: str) -> str | None:
    """iPoker 'S9', 'C10', 'DK' or party '10h', 'Td' -> 'Ts' style; None if hidden."""
    code = code.strip().strip(",")
    if not code or code.upper() == "X" or code.startswith("["):
        return None
    if code[0].upper() in "SHDC" and len(code) >= 2 and code[1:].upper() in (
            "2", "3", "4", "5", "6", "7", "8", "9", "10", "T", "J", "Q", "K", "A"):
        suit, rank = code[0].lower(), code[1:].upper()
    else:
        rank, suit = code[:-1].upper(), code[-1].lower()
    rank = "T" if rank == "10" else rank
    return rank + suit if rank in "23456789TJQKA" and len(rank) == 1 and suit in "shdc" else None


def _cards(text: str) -> list[str]:
    return [c for c in (_card(part) for part in re.split(r"[\s,]+", text or "")) if c]


class _Actions:
    """Turns "amount added" actions into the hand's Action objects."""

    def __init__(self, hand: Hand):
        self.hand = hand
        self.street = ""
        self.put: dict[str, float] = {}
        self.top = 0.0

    def go(self, street: str) -> None:
        if street != self.street:
            self.street, self.put, self.top = street, {}, 0.0

    def post(self, player: str, kind: str, amount: float) -> None:
        self.hand.actions.append(Action(street=self.street, player=player, kind=kind, amount=amount))
        if kind in ("post_sb", "post_bb", "post_other"):
            self.put[player] = round(self.put.get(player, 0.0) + amount, 2)
            self.top = max(self.top, self.put[player])

    def simple(self, player: str, kind: str) -> None:
        self.hand.actions.append(Action(street=self.street, player=player, kind=kind))

    def add(self, player: str, verb: str, amount: float, allin: bool = False) -> None:
        """verb: call, bet, raise or allin; `amount` is what the action adds."""
        before = self.put.get(player, 0.0)
        after = round(before + amount, 2)
        if verb == "allin":
            verb = "raise" if after > self.top + 0.001 else "call"
            allin = True
        if verb in ("raise", "bet"):
            verb = "bet" if self.top <= 0.001 else "raise"
        if verb == "raise" and after <= self.top + 0.001:
            verb = "call"  # an all-in "raise" that doesn't reach the bet
        if verb == "raise":
            action = Action(street=self.street, player=player, kind="raise", amount=round(after - self.top, 2),
                            to=after, allin=allin)
        else:
            action = Action(street=self.street, player=player, kind=verb, amount=round(amount, 2), allin=allin)
        self.hand.actions.append(action)
        self.put[player] = after
        self.top = max(self.top, after)

    def raise_to(self, player: str, to: float, allin: bool = False) -> None:
        self.add(player, "raise", round(to - self.put.get(player, 0.0), 2), allin)

    def raise_by(self, player: str, by: float, allin: bool = False) -> None:
        self.raise_to(player, round(self.top + by, 2), allin)


def _finish(hand: Hand, wins: dict[str, float], includes_uncalled: bool | None) -> None:
    """Sets collected, total pot and rake the Winamax way: what a winner gets
    back from an uncalled bet counts in "collected", the rake is what went in
    and didn't come out. `includes_uncalled`: whether the room's winnings
    already hold the uncalled bet (None: worked out from the amounts)."""
    from opentracker.stats import invested  # local import: avoids a cycle

    put = invested(hand)
    total = round(sum(put.values()), 2)
    ranked = sorted(put.items(), key=lambda kv: kv[1], reverse=True)
    top_player, uncalled = None, 0.0
    if len(ranked) >= 2 and ranked[0][1] - ranked[1][1] > 0.004:
        top_player, uncalled = ranked[0][0], round(ranked[0][1] - ranked[1][1], 2)
    won = round(sum(wins.values()), 2)
    if includes_uncalled is None:
        includes_uncalled = won > total - uncalled + 0.005
    collected = dict(wins)
    if top_player and not includes_uncalled:
        collected[top_player] = collected.get(top_player, 0.0) + uncalled
    hand.collected = {p: round(v, 2) for p, v in collected.items() if v > 0.0001}
    hand.total_pot = round(sum(hand.collected.values()), 2)
    hand.rake = max(0.0, round(total - hand.total_pot, 2))


def _tournament_format(hand: Hand, name: str) -> None:
    if not hand.is_tournament:
        return
    if hand.max_seats == 3 and re.search(r"spin|twister|jackpot|blast|expresso|lottery", name, re.I):
        hand.fmt = "expresso"
    elif re.search(r"sit\s*(?:&|and|'?n'?)\s*go|\bsng\b|\bstt\b|sit & go", name, re.I):
        hand.fmt = "sng"
    else:
        hand.fmt = "expresso" if hand.max_seats == 3 else "mtt"


def _game_name(text: str) -> str:
    low = text.lower()
    limit = "Pot Limit" if "pot limit" in low or re.search(r"\bpl\b", low) else (
        "Limit" if re.search(r"fix|\blimit\b|\bfl\b", low) and "no limit" not in low and not re.search(r"\bnl\b", low)
        else "No Limit")
    game = "Omaha" if "omaha" in low or "plo" in low else "Hold'em"
    return f"{game} {limit}"


# -- iPoker ---------------------------------------------------------------------

_IPOKER_DATES = ("%Y-%m-%d %H:%M:%S", "%d-%m-%Y %H:%M:%S", "%m/%d/%Y %H:%M:%S", "%d/%m/%Y %H:%M:%S",
                 "%Y/%m/%d %H:%M:%S", "%d.%m.%Y %H:%M:%S")


def _ipoker_date(text: str | None) -> datetime | None:
    text = re.sub(r"\s+(?:AM|PM)$", "", (text or "").strip())
    for fmt in _IPOKER_DATES:
        try:
            return datetime.strptime(text, fmt)
        except ValueError:
            continue
    return None


def split_ipoker(text: str) -> list[str]:
    """One chunk per <game> of an iPoker session file, each carrying the
    session's <general> block (stakes, hero, tournament)."""
    head_end = IPOKER_START.search(text)
    if not head_end:
        return []
    general = re.search(r"<general>.*?</general>", text[:head_end.start()], re.S)
    header = general.group() if general else ""
    games = re.findall(r"<game\s+gamecode=.*?</game>", text, re.S)
    return [f"<ipoker>{header}{g}</ipoker>" for g in games]


def parse_ipoker_hand(chunk: str) -> Hand:
    try:
        root = ET.fromstring(re.sub(r"&(?!amp;|lt;|gt;|quot;|apos;|#)", "&amp;", chunk))
    except ET.ParseError as exc:
        raise ParseError(f"iPoker XML: {exc}") from None
    session = root.find("general")
    game = root.find("game")
    if game is None:
        raise ParseError("iPoker: <game> not found")

    def info(tag: str) -> str:
        el = session.find(tag) if session is not None else None
        return (el.text or "").strip() if el is not None and el.text else ""

    hand = Hand(hand_id="IP" + game.get("gamecode", ""), raw=chunk)
    hand.room = "ipoker"
    gametype = info("gametype")
    hand.game = _game_name(gametype)
    hand.table = info("tablename")
    hand.hero = info("nickname") or None
    tour_name = info("tournamentname")
    tour_code = info("tournamentcode") or (re.search(r"#(\d+)", tour_name or hand.table) or [None, None])[1]
    if tour_name or info("buyin") or info("totalbuyin"):
        hand.kind = "Tournament"
        hand.tournament_id = "IP" + (tour_code or hand.table)
        hand.tournament_name = re.sub(r"\s*\(#\d+\)\s*$", "", tour_name or hand.table) or None
        buyin = info("totalbuyin") or info("buyin")
        hand.buyin = round(sum(_num(p) for p in buyin.split("+")), 2) if buyin else 0.0
        table_no = re.search(r"table\s*#?(\d+)", info("tablename"), re.I)
        if table_no:
            hand.table = f"{hand.tournament_name} #{table_no.group(1)}"
    else:
        hand.kind = "CashGame"
        stakes = re.search(r"([^\s/]*\d[\d.,]*[^\s/]*)\s*/\s*([^\s/]*\d[\d.,]*[^\s/]*)", gametype)
        if stakes:
            hand.sb, hand.bb = _num(stakes.group(1)), _num(stakes.group(2))
    hand.play_money = info("mode").lower() not in ("", "real")
    general = game.find("general")
    hand.played_at = _ipoker_date(general.findtext("startdate") if general is not None else info("startdate"))

    players = game.findall("./general/players/player") or game.findall(".//player")
    wins: dict[str, float] = {}
    for p in players:
        name = p.get("name", "")
        if not name:
            continue
        seat = int(p.get("seat", "0") or 0)
        hand.seats[seat] = (name, _num(p.get("chips")))
        if p.get("dealer") == "1":
            hand.button_seat = seat
        win = _num(p.get("win"))
        if win:
            wins[name] = wins.get(name, 0.0) + win
    size = info("tablesize") or info("maxplayers")
    top_seat = max(hand.seats, default=0)
    hand.max_seats = int(size) if size.isdigit() else (2 if len(hand.seats) == 2 and top_seat <= 2 else
                                                        6 if top_seat <= 6 else 9 if top_seat <= 9 else 10)

    acts = _Actions(hand)
    streets = {0: "preflop", 1: "preflop", 2: "flop", 3: "turn", 4: "river"}
    for rnd in sorted(game.findall("round"), key=lambda r: int(r.get("no", "0") or 0)):
        no = int(rnd.get("no", "0") or 0)
        acts.go(streets.get(no, "river"))
        for cards in rnd.findall("cards"):
            kind = (cards.get("type") or "").lower()
            found = _cards(cards.text or "")
            if kind == "pocket":
                if cards.get("player") == hand.hero and found:
                    hand.hero_cards = " ".join(found)
                elif found and cards.get("player"):
                    hand.shown[cards.get("player")] = " ".join(found)
            elif kind in ("flop", "turn", "river") and found:
                hand.board.extend(found)
        for a in sorted(rnd.findall("action"), key=lambda a: int(a.get("no", "0") or 0)):
            player, kind, amount = a.get("player", ""), a.get("type", ""), _num(a.get("sum"))
            if kind == "1":
                hand.sb = hand.sb or amount
                acts.post(player, "post_sb", amount)
            elif kind == "2":
                hand.bb = hand.bb or amount
                acts.post(player, "post_bb", amount)
            elif kind == "15":
                acts.post(player, "post_ante", amount)
            elif kind in ("0", "9"):
                acts.simple(player, "fold")
            elif kind == "4":
                acts.simple(player, "check")
            elif kind == "3":
                acts.add(player, "call", amount)
            elif kind == "5":
                acts.add(player, "bet", amount)
            elif kind == "23":
                acts.raise_to(player, amount)
            elif kind == "6":
                acts.raise_by(player, amount)
            elif kind == "7":
                acts.add(player, "allin", amount)
            elif kind in ("8",):
                continue
            else:
                hand.unknown_lines.append(f"{player}: action type {kind} ({a.get('sum', '')})")
    if hand.hero and hand.hero not in {n for n, _s in hand.seats.values()}:
        hand.hero = None
    # A player's shown cards aren't the hero's "shown" ones
    if hand.hero:
        hand.shown.pop(hand.hero, None)
    _finish(hand, wins, includes_uncalled=True)
    _tournament_format(hand, info("tournamentname") + " " + info("tablename"))
    return hand


# -- partypoker / PMU and 888poker ------------------------------------------------

_P_ACTION = re.compile(
    r"^(?P<name>.+?) (?P<verb>folds|checks|calls|bets|raises|is all-In|posts small blind|posts big blind|"
    r"posts ante|posts dead blind|posts big blind \+ dead|posts the small blind|posts the big blind)"
    r"\s*(?:[\[(]\s*(?P<amt>[^\])]*?)\s*[\])])?(?:\s*(?P<amt2>[\d.,]+) to (?P<to>[\d.,]+))?\s*\.?\s*$")
_P_STREET = re.compile(r"^\*\* Dealing (?P<street>down cards|flop|turn|river) \*\*(?P<cards>.*)$", re.I)
_P_SEAT = re.compile(r"^[Ss]eat (?P<seat>\d+): (?P<name>.+?) \(\s*(?P<stack>[^)]*?)\s*\)\s*(?:is sitting out)?\s*$")
_P_DEALT = re.compile(r"^Dealt to (?P<name>.+?) \[(?P<cards>[^\]]*)\]")
_P_SHOWS = re.compile(r"^(?P<name>.+?) (?:shows|mucks) \[(?P<cards>[^\]]*)\]")
_P_TABLE = re.compile(r"(?:Table #?|^Tournament #\d+ )(?P<name>[^()]*?)\s*\(\s*(?P<money>Real Money|Play Money|Practice Play)\s*\)", re.I)
_P_DATE_888 = re.compile(r"\*\*\* (\d{1,2}) (\d{1,2}) (\d{4}) (\d{1,2}):(\d{2}):(\d{2})")
_P_DATE_PARTY = re.compile(r"(?P<month>[A-Za-z]{3,}),? (?P<day>\d{1,2}),? (?P<time>\d{1,2}:\d{2}:\d{2}) \S+ (?P<year>\d{4})")


def parse_party_hand(text: str) -> Hand:
    lines = [line.rstrip("\r").rstrip() for line in text.strip().splitlines()]
    while lines and not lines[0].startswith("*****"):
        lines.pop(0)
    if not lines:
        raise ParseError("empty hand")
    head = re.match(r"^\*{5} (?P<site>.*?)\s*Hand History [Ff]or Game (?P<id>\w+)", lines[0])
    if not head:
        raise ParseError(f"unrecognised header: {lines[0][:80]!r}")
    is_888 = bool(re.search(r"888|cassava|pacific", head["site"], re.I))
    hand = Hand(hand_id=("8P" if is_888 else "PP") + head["id"], raw=text.strip())
    hand.room = "888poker" if is_888 else "partypoker"

    header: list[str] = []
    body_start = 1
    for i, line in enumerate(lines[1:], 1):
        if _P_SEAT.match(line):
            body_start = i
            break
        header.append(line)
    head_text = "\n".join(header)

    # 888: "Tournament #123 $1 + $0.10 - Table #4"; partypoker: "(MTT Tournament #302466038) (Buyin $3.0 + $0.3)",
    # older partypoker files: "Trny:67521159"
    tour = re.search(r"^Tournament #(?P<id>\d+)\s*(?P<buyin>[^-]*?)\s*-\s*Table #(?P<table>\d+)", head_text, re.M) or \
        re.search(r"\((?P<name>[^()]*?)\s*Tournament #(?P<id>\d+)\)(?:\s*\(Buyin (?P<buyin>[^)]*)\))?", head_text) or \
        re.search(r"Trny:\s*(?P<id>\d+)", head_text)
    hand.game = _game_name(head_text)
    if tour:
        hand.kind = "Tournament"
        hand.tournament_id = hand.hand_id[:2] + tour["id"]
        buyin = tour.groupdict().get("buyin") or ""
        party_buyin = re.search(r"([$€£]?\s*[\d.,]+)\s*(?:USD|EUR|GBP)?\s*Buy-in", head_text)
        if buyin and re.search(r"\d", buyin):
            hand.buyin = round(sum(_num(p) for p in buyin.split("+")), 2)
        elif party_buyin:
            hand.buyin = _num(party_buyin.group(1))
        level = re.search(r"Level:?\s*(\d+)", head_text)
        hand.level = int(level.group(1)) if level else None
        blinds = re.search(r"Blinds(?:-Antes)?\s*\(?\s*([^)/\s]+)\s*/\s*([^)\s]+)", head_text) or \
            re.search(r"([$€£]?[\d.,]+[$€£]?)\s*/\s*([$€£]?[\d.,]+[$€£]?)\s+(?:Blinds|Tourney)", head_text)
        if blinds:
            hand.sb, hand.bb = _num(blinds.group(1)), _num(blinds.group(2))
        name = tour.groupdict().get("name") or re.sub(r"\s*-\s*Table #\d+.*$", "",
                                                      re.sub(r"^Tournament #\d+\s*", "", tour.group()))
        name = name.strip()
        hand.tournament_name = (f"{name} #{tour['id']}" if name and "#" not in name else name) or None
    else:
        hand.kind = "CashGame"
        blinds = re.search(r"([$€£]?\s*[\d.,]+\s*[$€£]?)\s*/\s*([$€£]?\s*[\d.,]+\s*[$€£]?)(?:\s*(?:USD|EUR|GBP))?\s+"
                           r"(?:Blinds|Texas|Omaha|Holdem|NL|PL|FL)", head_text)
        if blinds:
            hand.sb, hand.bb = _num(blinds.group(1)), _num(blinds.group(2))
    table = next((m for m in map(_P_TABLE.search, header) if m), None)
    if table:
        hand.table = table["name"].strip()
        hand.play_money = table["money"].lower() != "real money"
    if tour and table:
        number = re.search(r"#(\d+)", hand.table) or re.fullmatch(r"(\d+)", hand.table)
        hand.table = f"{hand.tournament_id[2:]} #{number.group(1)}" if number else f"{hand.tournament_id[2:]} {hand.table}"
    button = re.search(r"Seat (\d+) is the button", head_text)
    hand.button_seat = int(button.group(1)) if button else None
    if m := _P_DATE_888.search(head_text):
        day, month, year, hh, mm, ss = map(int, m.groups())
        try:
            hand.played_at = datetime(year, month, day, hh, mm, ss)
        except ValueError:
            hand.played_at = None
    elif m := _P_DATE_PARTY.search(head_text):
        month = _MONTHS.get(m["month"][:3].lower())
        try:
            hand.played_at = datetime.strptime(f"{m['year']}-{month}-{m['day']} {m['time']}", "%Y-%m-%d %H:%M:%S")
        except (TypeError, ValueError):
            hand.played_at = None

    known: list[str] = []
    acts = _Actions(hand)
    acts.go("preflop")
    wins: dict[str, float] = {}
    balance_wins: dict[str, float] = {}  # "P balance 654, bet 327, collected 654, net +327"
    section = "preflop"
    for line in lines[body_start:]:
        if not line.strip():
            continue
        seat_m = _P_SEAT.match(line)
        if seat_m and section == "preflop" and not hand.actions:
            hand.seats[int(seat_m["seat"])] = (seat_m["name"], _num(seat_m["stack"]))
            known.append(seat_m["name"])
            continue
        street_m = _P_STREET.match(line)
        if street_m:
            if section == "preflop" and hand.is_tournament:
                _implicit_blinds(hand, acts)
            section = {"down cards": "preflop"}.get(street_m["street"].lower(), street_m["street"].lower())
            acts.go(section)
            if section != "preflop":
                hand.board.extend(c for c in _cards(street_m["cards"].strip(" []")) if c not in hand.board)
            continue
        if re.match(r"^\*\* Summary \*\*", line, re.I):
            section = "summary"
            continue
        # Winnings: "P wins $1.10 USD", "P wins 3,000 chips", "P collected [ $4.36 ]"
        # (sometimes glued to "P does not show cards.")
        won = False
        for name in sorted(known, key=len, reverse=True):
            balance = re.match(re.escape(name) + r" balance [^,]*,.*?\bcollected ([$€£]?\s*[\d.,]+)", line)
            if balance:
                balance_wins[name] = round(balance_wins.get(name, 0.0) + _num(balance.group(1)), 2)
                won = True
                break
            m = re.search(r"(?:^|\.)\s*" + re.escape(name) + r" (?:wins|collected)\s*\[?\s*([$€£]?\s*[\d.,]+\s*[$€£]?)", line)
            if m:
                wins[name] = round(wins.get(name, 0.0) + _num(m.group(1)), 2)
                won = True
                break
        if won or re.match(r"^\S.* balance [\d.,$€£]+, ", line):
            continue
        dealt = _P_DEALT.match(line)
        if dealt:
            if hand.hero is None and dealt["name"] in known:
                hand.hero = dealt["name"]
                hand.hero_cards = " ".join(_cards(dealt["cards"]))
            elif dealt["name"] in known and _cards(dealt["cards"]):
                hand.shown[dealt["name"]] = " ".join(_cards(dealt["cards"]))
            continue
        shows = _P_SHOWS.match(line)
        if shows and _cards(shows["cards"]):
            hand.shown[shows["name"]] = " ".join(_cards(shows["cards"]))
            continue
        action = _P_ACTION.match(line)
        if action and section != "summary":
            _party_action(acts, action, hand)
            continue
        if any(line.startswith(name + " ") for name in known) and re.search(
                r" (?:raises|calls|bets|checks|folds)\b", line):
            hand.unknown_lines.append(line)
    if hand.hero:
        hand.shown.pop(hand.hero, None)
    seated = sorted(hand.seats)
    named_max = re.search(r"(\d+)\s*Max\b", hand.table, re.I) or re.search(r"Total number of players\s*:\s*\d+/(\d+)",
                                                                          head_text)
    hand.max_seats = int(named_max.group(1)) if named_max else (
        2 if len(seated) == 2 else 6 if len(seated) <= 6 and (not seated or seated[-1] <= 6) else
        9 if len(seated) <= 9 and seated[-1] <= 9 else 10)
    if not hand.bb:
        posts = {a.kind: a.amount for a in hand.actions if a.kind in ("post_sb", "post_bb")}
        hand.bb = posts.get("post_bb", 0.0)
        hand.sb = posts.get("post_sb", hand.bb / 2)
    _finish(hand, balance_wins or wins, includes_uncalled=None)
    _tournament_format(hand, head_text)
    if not hand.table:
        raise ParseError(f"hand {hand.hand_id}: 'Table' line not found")
    return hand


def _implicit_blinds(hand: Hand, acts: _Actions) -> None:
    """Older partypoker tournament files give the blinds in the header only:
    the two players after the button (the button itself heads-up) post them."""
    if not hand.bb or hand.button_seat is None or any(a.kind in ("post_sb", "post_bb") for a in hand.actions):
        return
    seats = sorted(hand.seats)
    if len(seats) < 2 or hand.button_seat not in seats:
        return
    i = seats.index(hand.button_seat)
    order = seats[i:] + seats[:i]
    sb_seat, bb_seat = (order[0], order[1]) if len(seats) == 2 else (order[1], order[2 % len(order)])
    antes = {a.player: a.amount for a in hand.actions if a.kind == "post_ante"}
    for seat, kind, blind in ((sb_seat, "post_sb", hand.sb), (bb_seat, "post_bb", hand.bb)):
        name, stack = hand.seats[seat]
        amount = min(blind, max(stack - antes.get(name, 0.0), 0.0)) if stack else blind
        if amount > 0:
            acts.post(name, kind, round(amount, 2))


def _party_action(acts: _Actions, m: re.Match, hand: Hand) -> None:
    player, verb = m["name"], m["verb"]
    amount = _num(m["amt"] or m["amt2"])
    if verb in ("posts small blind", "posts the small blind"):
        hand.sb = hand.sb or amount
        acts.post(player, "post_sb", amount)
    elif verb in ("posts big blind", "posts the big blind"):
        acts.post(player, "post_bb", amount)
    elif verb == "posts ante":
        acts.post(player, "post_ante", amount)
    elif verb in ("posts dead blind", "posts big blind + dead"):
        acts.post(player, "post_other", amount)
    elif verb == "folds":
        acts.simple(player, "fold")
    elif verb == "checks":
        acts.simple(player, "check")
    elif verb == "calls":
        acts.add(player, "call", amount)
    elif verb == "bets":
        acts.add(player, "bet", amount)
    elif verb == "is all-In":
        if m["amt"] is None and m["amt2"] is None:
            # "Player1 is all-In." after the action that put the chips in
            for action in reversed(hand.actions):
                if action.player == player:
                    action.allin = True
                    break
        else:
            acts.add(player, "allin", amount)
    elif m["to"]:
        acts.raise_to(player, _num(m["to"]))
    else:
        acts.add(player, "raise", amount)
