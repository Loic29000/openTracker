"""Tournament results, read from the summary files Winamax writes.

When a tournament (Expresso, sit and go or multi-table) ends, the Winamax
client writes a small `..._summary.txt` file next to the hand histories:
buy-in, number of players, finishing place and prize. Hand histories alone
only tell chips, so these files are what gives ROI and ITM.

Example (shortened)::

    Winamax Poker - Tournament summary : MYSTERY KO(669464094) - Late Registration
    Player : Hero
    Buy-In : 0.60€ + 0.30€ + 0.10€
    Registered players : 160
    Mode : tt
    Type : knockout
    Prizepool : 198.70€
    Tournament started 2023/07/08 11:30:00 UTC
    You played 20min 52s
    You finished in 145th place
    You won 1.00€

The other rooms (see `parse_summary`): PokerStars and GGPoker write their own
summary files, 888poker a "Tournament Summary" file; iPoker keeps the place
and prize in the session file and partypoker at the end of the hands (see
`results_from_hands`). Tournament ids get the hand ids' room prefix.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

from opentracker.parser import parse_amount

_HEADER = re.compile(r"^(?:﻿)?Winamax Poker - Tournament summary : (?P<name>.*)\((?P<id>\d+)\)", re.M)
_FIELD = re.compile(r"^(?P<key>[A-Za-z][A-Za-z -]*?)\s*:\s*(?P<value>.*?)\s*$", re.M)
_STARTED = re.compile(r"^Tournament started (\d{4})/(\d\d)/(\d\d) (\d\d):(\d\d):(\d\d)", re.M)
_PLAYED = re.compile(r"^You played (.*?)\s*$", re.M)
_FINISHED = re.compile(r"^You finished in (\d+)\D*place", re.M)
_WON = re.compile(r"^You won (.*?)\s*$", re.M)
_MONEY = re.compile(r"(\d[\d,.]*)\s*€")


@dataclass
class TournamentResult:
    tournament_id: str
    name: str
    player: str | None
    format: str  # expresso, sng or mtt
    cost: float  # everything paid to enter: prize pool share, fee and bounty
    fee: float
    prize: float  # money won (bounties included); tickets are not counted
    rank: int | None  # None while the tournament is not over
    entrants: int | None
    prizepool: float | None
    started_at: str | None  # ISO, UTC
    duration: int | None  # seconds
    play_money: bool = False
    ticket: bool = False  # the prize includes a ticket (its value is unknown)

    @property
    def net(self) -> float:
        return round(self.prize - self.cost, 2)


def _money(text: str) -> float:
    m = _MONEY.search(text or "")
    return parse_amount(m.group(1)) if m else 0.0


def _duration(text: str) -> int | None:
    units = {"h": 3600, "min": 60, "s": 1}
    total, found = 0, False
    for value, unit in re.findall(r"(\d+)\s*(h|min|s)\b", text or ""):
        total += int(value) * units[unit]
        found = True
    return total if found else None


def summary_format(name: str, mode: str) -> str:
    """'expresso', 'sng' or 'mtt' from the tournament name and its Mode line."""
    if "expresso" in name.lower():
        return "expresso"
    if mode.strip().lower().startswith("sng") or "sit" in mode.lower():
        return "sng"
    return "mtt"


def parse_summary(text: str, filename: str = "") -> TournamentResult | None:
    """Reads a tournament summary (Winamax, PokerStars, GGPoker, 888poker);
    None if the text isn't one."""
    header = _HEADER.search(text or "")
    if not header:
        return _stars_summary(text or "") or _888_summary(text or "")
    fields: dict[str, str] = {}
    for m in _FIELD.finditer(text):
        fields.setdefault(m.group("key").strip().lower(), m.group("value"))
    parts = [p for p in re.split(r"\s*\+\s*", fields.get("buy-in", "")) if p.strip()]
    amounts = [_money(p) if "€" in p else parse_amount(p) for p in parts]
    cost = round(sum(amounts), 2)
    # The fee is the second part ("prize pool + fee"); with three parts the
    # bounty comes second and the fee last.
    fee = amounts[-1] if len(amounts) >= 2 else 0.0
    started = None
    if m := _STARTED.search(text):
        started = datetime(*map(int, m.groups())).isoformat()
    won = _WON.search(text)
    finished = _FINISHED.search(text)
    entrants = re.search(r"\d+", fields.get("registered players", ""))
    prizepool = fields.get("prizepool")
    play = "_play_" in filename.lower() or ("€" not in fields.get("buy-in", "€") and cost > 0)
    return TournamentResult(
        tournament_id=header.group("id"),
        name=header.group("name").strip(),
        player=fields.get("player") or None,
        format=summary_format(header.group("name"), fields.get("mode", "")),
        cost=cost,
        fee=round(fee, 2),
        prize=_money(won.group(1)) if won else 0.0,
        rank=int(finished.group(1)) if finished else None,
        entrants=int(entrants.group()) if entrants else None,
        prizepool=_money(prizepool) if prizepool else None,
        started_at=started,
        duration=_duration(_PLAYED.search(text).group(1)) if _PLAYED.search(text) else None,
        play_money=play,
        ticket=bool(won and "ticket" in won.group(1).lower()),
    )


def is_summary_file(name: str) -> bool:
    low = name.lower()
    # PokerStars names its summaries "TS20260105 T3812345678 ...txt"
    return low.endswith(".txt") and ("summary" in low or bool(re.match(r"ts\d{8} t\d+", low)))


# -- PokerStars, GGPoker and 888poker summaries ------------------------------------

_ANY_MONEY = re.compile(r"[$€£]\s*\d[\d,]*(?:\.\d+)?|\d[\d,]*(?:\.\d+)?\s*[$€£]")
_STARS_HEAD = re.compile(r"^(?:﻿)?(?P<site>PokerStars )?Tournament #(?P<id>\d+),\s*(?P<rest>.*)$", re.M)
_ORDINAL = re.compile(r"You finished in (\d+)(?:st|nd|rd|th)? place", re.I)


def _cash(text: str) -> float:
    """'$1,234.50', '€0.25', '1,20 €' -> float."""
    m = re.search(r"\d[\d.,]*", text or "")
    if not m:
        return 0.0
    raw = m.group().rstrip(".,")
    if "," in raw and "." not in raw and re.search(r",\d{1,2}$", raw):
        raw = raw.replace(",", ".")
    return parse_amount(raw.replace(",", ""))


def _parts(text: str) -> list[float]:
    """'$9.04/$0.96 EUR', '$5 + $0.50', '$250/$250/$30' -> amounts."""
    return [_cash(p) for p in re.split(r"\s*[/+]\s*", text) if re.search(r"\d", p)]


def _stars_summary(text: str) -> TournamentResult | None:
    head = _STARS_HEAD.search(text)
    if not head:
        return None
    prefix = "PS" if head["site"] else "GG"
    rest = head["rest"].strip()
    game = re.search(r"(?:No Limit|Pot Limit|Limit|Hold'em|Omaha).*$", rest)
    name = rest[:game.start()].strip(" ,") if game and prefix == "GG" else f"{rest} #{head['id']}"
    buyin = re.search(r"^Buy-?[Ii]n:\s*(.+?)\s*$", text, re.M)
    free = bool(buyin and re.search(r"freeroll|free", buyin.group(1), re.I))
    amounts = [] if free or not buyin else _parts(re.sub(r"\b(?:USD|EUR|GBP|CAD)\b", "", buyin.group(1)))
    cost = round(sum(amounts), 2)
    fee = amounts[-1] if len(amounts) >= 2 else 0.0
    entrants = re.search(r"^(\d+) [Pp]layers", text, re.M)
    pool = re.search(r"^Total Prize Pool:\s*(.+?)\s*$", text, re.M)
    started = re.search(r"Tournament started (\d{4})/(\d{1,2})/(\d{1,2}) (\d{1,2}):(\d{2}):(\d{2})", text)
    finished = _ORDINAL.search(text)
    rank = int(finished.group(1)) if finished else None
    player, prize = None, 0.0
    if rank is not None:
        # PokerStars: "  8: name (country), $1.20 (12%)"; GGPoker: "2nd : Hero, $0"
        row = re.search(rf"^\s*{rank}(?:st|nd|rd|th)?\s*:\s*(?P<name>.+?)(?: \([^)]*\))?,\s*(?P<won>[^(\n]*)", text, re.M)
        if row:
            player = row["name"].strip()
            won = _ANY_MONEY.search(row["won"])
            prize = _cash(won.group()) if won else 0.0
        received = re.search(r"You received a total of (.+?)\.?\s*$", text, re.M)
        if received and _ANY_MONEY.search(received.group(1)):
            prize = _cash(_ANY_MONEY.search(received.group(1)).group())
    play = bool(buyin) and not free and not re.search(r"[$€£]|USD|EUR|GBP", buyin.group(1))
    low = (name + " " + rest).lower()
    entrants_n = int(entrants.group(1)) if entrants else None
    fmt = ("expresso" if entrants_n == 3 and re.search(r"spin|jackpot", low) else
           "sng" if re.search(r"sit|sng|\b\d+-max\b", low) or (entrants_n is not None and entrants_n <= 10) else "mtt")
    return TournamentResult(
        tournament_id=prefix + head["id"], name=name or f"#{head['id']}", player=player, format=fmt,
        cost=cost, fee=round(fee, 2), prize=round(prize, 2), rank=rank, entrants=entrants_n,
        prizepool=_cash(pool.group(1)) if pool else None,
        started_at=datetime(*map(int, started.groups())).isoformat() if started else None, duration=None,
        play_money=play, ticket=bool(re.search(r"ticket|token|seat", text[finished.end():] if finished else "", re.I)),
    )


def _888_summary(text: str) -> TournamentResult | None:
    if not re.search(r"^\*{5} .*Tournament Summary \*{5}", text, re.M):
        return None
    tid = re.search(r"^Tournament ID:\s*(\d+)", text, re.M)
    if not tid:
        return None
    buyin = re.search(r"^Buy-In:\s*(.+?)\s*$", text, re.M)
    amounts = _parts(buyin.group(1)) if buyin and not re.search(r"free", buyin.group(1), re.I) else []
    extra = sum(_cash(m.group(1)) * int(n.group(1) if n else 1)
                for m, n in [(re.search(rf"^{k}:\s*(.+)$", text, re.M),
                              re.search(rf"performed (\d+) {k.lower()}s", text, re.I)) for k in ("Rebuy", "Add-On")]
                if m)
    finish = re.search(r"^(?P<name>.+?) finished (?P<rank>\d+)/(?P<n>\d+)(?: and won (?P<won>.+?))?\s*$", text, re.M)
    play = bool(buyin) and bool(amounts) and not re.search(r"[$€£]|USD|EUR|GBP", buyin.group(1))
    return TournamentResult(
        tournament_id="8P" + tid.group(1), name=f"888poker #{tid.group(1)}",
        player=finish["name"].strip() if finish else None, format="mtt",
        cost=round(sum(amounts) + extra, 2), fee=round(amounts[-1], 2) if len(amounts) >= 2 else 0.0,
        prize=_cash(finish["won"]) if finish and finish["won"] else 0.0,
        rank=int(finish["rank"]) if finish else None, entrants=int(finish["n"]) if finish else None,
        prizepool=None, started_at=None, duration=None, play_money=play,
        ticket=bool(finish and finish["won"] and re.search(r"ticket", finish["won"], re.I)),
    )


# -- iPoker and partypoker: results written with the hands ------------------------

def results_from_hands(hands) -> list[TournamentResult]:
    """Tournament results found in the hands themselves: the <place> and <win>
    of an iPoker session, "Player Hero finished in 3 place and received $5 USD"
    on partypoker."""
    out: dict[str, TournamentResult] = {}
    for hand in hands:
        if not hand.tournament_id or hand.room not in ("ipoker", "partypoker"):
            continue
        rank, prize = None, 0.0
        if hand.room == "ipoker":
            place = re.search(r"<place>\s*(\d+)\s*</place>", hand.raw)
            if place and int(place.group(1)) > 0:
                rank = int(place.group(1))
                win = re.search(r"<win>\s*([^<]*)</win>", hand.raw)
                prize = _cash(win.group(1)) if win else 0.0
        elif hand.hero:
            m = re.search(rf"^Player {re.escape(hand.hero)} finished in (\d+)\D*?(?:place)?"
                          rf"(?: and received (.+?))?\.?\s*$", hand.raw, re.M)
            if m:
                rank = int(m.group(1))
                prize = _cash(m.group(2)) if m.group(2) and _ANY_MONEY.search(m.group(2)) else 0.0
        if rank is None:
            continue
        out[hand.tournament_id] = TournamentResult(
            tournament_id=hand.tournament_id, name=hand.tournament_name or hand.tournament_id, player=hand.hero,
            format=hand.format, cost=hand.buyin, fee=0.0, prize=round(prize, 2), rank=rank, entrants=None,
            prizepool=None, started_at=hand.played_at.isoformat() if hand.played_at else None, duration=None,
            play_money=hand.play_money)
    return list(out.values())


def tournament_room(tournament_id: str) -> str:
    """The room of a stored tournament, from its id prefix."""
    return {"PS": "pokerstars", "GG": "ggpoker", "8P": "888poker", "IP": "ipoker", "PP": "partypoker",
            "WP": "wpn"}.get((tournament_id or "")[:2], "winamax")


def summarize(rows: list[dict], recent: int = 50) -> dict:
    """Key figures of finished tournaments (rows from Database.tournament_rows,
    most recent first): ROI, ITM, results by buy-in and the cumulative net."""
    count = len(rows)
    cost = round(sum(r["cost"] or 0 for r in rows), 2)
    prize = round(sum(r["prize"] or 0 for r in rows), 2)
    itm = sum(1 for r in rows if (r["prize"] or 0) > 0 or r["ticket"])
    wins = sum(1 for r in rows if r["rank"] == 1)
    places = [r["rank"] / r["entrants"] for r in rows if r["rank"] and r["entrants"]]
    by_buyin: dict[float, dict] = {}
    for r in rows:
        g = by_buyin.setdefault(round(r["cost"] or 0, 2), {"buyin": round(r["cost"] or 0, 2), "count": 0,
                                                          "cost": 0.0, "prize": 0.0, "itm": 0})
        g["count"] += 1
        g["cost"] += r["cost"] or 0
        g["prize"] += r["prize"] or 0
        g["itm"] += (r["prize"] or 0) > 0 or r["ticket"]
    groups = []
    for g in sorted(by_buyin.values(), key=lambda g: g["buyin"]):
        net = g["prize"] - g["cost"]
        groups.append({"buyin": g["buyin"], "count": g["count"], "net": round(net, 2),
                       "roi": round(100 * net / g["cost"], 1) if g["cost"] else None,
                       "itm": round(100 * g["itm"] / g["count"], 1)})
    curve, total = [], 0.0
    for r in reversed(rows):
        total += r["net"]
        curve.append(round(total, 2))
    net = round(prize - cost, 2)
    return {
        "count": count, "cost": cost, "prize": prize, "net": net,
        "roi": round(100 * net / cost, 1) if cost else None,
        "itm": round(100 * itm / count, 1) if count else None,
        "wins": wins,
        "avg_finish": round(100 * sum(places) / len(places), 1) if places else None,
        "by_buyin": groups, "curve": curve, "recent": rows[:recent],
    }
