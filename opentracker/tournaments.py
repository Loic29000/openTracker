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
    """Reads a Winamax tournament summary; None if the text isn't one."""
    header = _HEADER.search(text or "")
    if not header:
        return None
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
    return low.endswith(".txt") and "summary" in low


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
