"""Push or fold: Nash equilibrium of short-stack all-in play, and a trainer.

Study material for tournaments (Expresso, sit and go, the end of a multi-table
tournament): refused while a Winamax table is open, like the other study tools.

The game: everyone has the same stack (the effective stack, in big blinds).
When the action is folded to a player, they either go all-in or fold; the
players behind either call or fold. The first caller plays the all-in alone,
the others fold (the usual simplification of push/fold charts). Results are in
chips (chip EV), without ICM.

The equilibrium is found by fictitious play: every player in turn plays the
best answer to what the others have done on average so far, and the average
converges to the equilibrium. Equities come from a precomputed table of every
starting hand against every other (tools/preflop_equity), with card removal
between the two hands.
"""

from __future__ import annotations

import json
import random
import threading
from functools import lru_cache
from operator import mul
from pathlib import Path

RANKS = "AKQJT98765432"
TABLE = Path(__file__).resolve().parent / "assets" / "preflop_equity.json"
MAX_PLAYERS = 9
MAX_STACK = 25.0
LATE = ["UTG", "UTG+1", "UTG+2", "LJ", "HJ", "CO"]


def class_name(i: int) -> str:
    row, col = divmod(i, 13)
    if row == col:
        return RANKS[row] * 2
    return RANKS[row] + RANKS[col] + "s" if row < col else RANKS[col] + RANKS[row] + "o"


CLASSES = [class_name(i) for i in range(169)]
INDEX = {name: i for i, name in enumerate(CLASSES)}
COMBOS = [6 if r == c else 4 if r < c else 12 for r, c in (divmod(i, 13) for i in range(169))]


def positions(players: int) -> list[str]:
    """Seat names in order of action preflop."""
    if players == 2:
        return ["SB", "BB"]
    return LATE[len(LATE) - (players - 3):] + ["BTN", "SB", "BB"] if players > 3 else ["BTN", "SB", "BB"]


def posts(players: int, ante: float) -> list[float]:
    """What each seat has put in before the action: ante and blinds, in bb."""
    out = [ante] * players
    out[-2] += 0.5
    out[-1] += 1.0
    return out


@lru_cache(maxsize=1)
def _tables() -> tuple[list[list[float]], list[list[float]]]:
    """(equity x compatible combos, compatible combos) per pair of classes."""
    data = json.loads(TABLE.read_text(encoding="utf-8"))
    eq, pairs = data["equity"], data["pairs"]
    weights = [[pairs[h][r] / COMBOS[h] for r in range(169)] for h in range(169)]
    weighted = [[eq[h][r] / 10000 * weights[h][r] for r in range(169)] for h in range(169)]
    return weighted, weights


def equity_vs(frequencies: list[float]) -> list[float]:
    """Equity of each hand class against a range (frequency of each class)."""
    weighted, weights = _tables()
    out = []
    for wrow, row in zip(weighted, weights):
        den = sum(map(mul, row, frequencies))
        out.append(sum(map(mul, wrow, frequencies)) / den if den > 1e-12 else 0.5)
    return out


def share(frequencies: list[float]) -> float:
    """Probability that a random hand is in the range."""
    return sum(map(mul, COMBOS, frequencies)) / 1326


class Spot:
    """Every push range and call range of one table, and the EVs behind them."""

    def __init__(self, players: int, stack: float, ante: float):
        self.players, self.stack, self.ante = players, stack, ante
        self.posts = posts(players, ante)
        n = players
        # push[p][h]: frequency of pushing h when folded to seat p (the BB never opens)
        self.push = [[0.5] * 169 for _ in range(n - 1)]
        # call[p][j][h]: frequency of seat j calling with h a push from p, the seats between having folded
        self.call = {p: {j: [0.5] * 169 for j in range(p + 1, n)} for p in range(n - 1)}
        self.push_ev: list[list[float]] = []
        self.call_ev: dict[int, dict[int, list[float]]] = {}
        self.fold_equity: list[float] = []

    def pot(self, p: int, j: int) -> float:
        """Pot of an all-in between p and j: both stacks and what the others left in."""
        return 2 * self.stack + sum(v for i, v in enumerate(self.posts) if i not in (p, j))

    def evaluate(self) -> None:
        """EV of pushing (or calling) each hand, compared with folding, against
        the current ranges of the others."""
        n, s = self.players, self.stack
        self.push_ev, self.call_ev, self.fold_equity = [], {}, []
        for p in range(n - 1):
            dead = sum(v for i, v in enumerate(self.posts) if i != p)
            ev = [0.0] * 169
            reach = 1.0
            for j in range(p + 1, n):
                q = share(self.call[p][j])
                if q > 0:
                    eq = equity_vs(self.call[p][j])
                    win = reach * q
                    pot = self.pot(p, j)
                    for h in range(169):
                        ev[h] += win * (eq[h] * pot - s)
                reach *= 1 - q
            self.fold_equity.append(reach)
            self.push_ev.append([v + reach * dead + self.posts[p] for v in ev])
            eq_push = equity_vs(self.push[p]) if share(self.push[p]) > 0 else [0.5] * 169
            self.call_ev[p] = {j: [e * self.pot(p, j) - s + self.posts[j] for e in eq_push] for j in range(p + 1, n)}

    def solve(self, rounds: int) -> "Spot":
        for t in range(rounds):
            self.evaluate()
            step = 1 / (t + 2)
            for p in range(self.players - 1):
                self.push[p] = [f + ((1.0 if e > 0 else 0.0) - f) * step for f, e in zip(self.push[p], self.push_ev[p])]
                for j, ev in self.call_ev[p].items():
                    self.call[p][j] = [f + ((1.0 if e > 0 else 0.0) - f) * step for f, e in zip(self.call[p][j], ev)]
        self.evaluate()
        return self


def rounds_for(players: int) -> int:
    """Enough rounds for the ranges to settle: what a player would gain by
    deviating stays around 0.05 bb at 9 players and well below heads-up."""
    return {2: 500, 3: 300, 4: 220, 5: 180}.get(players, 130)


SOLVER_VERSION = 1  # bump when the model changes: solutions saved on disk are then recomputed
_lock = threading.Lock()
_memory: dict[tuple, Spot] = {}


def _cache_file(players: int, stack: float, ante: float) -> Path | None:
    try:
        from opentracker.config import app_dir
        return app_dir() / "pushfold" / f"v{SOLVER_VERSION}_{players}_{stack:g}_{ante:g}.json"
    except Exception:
        return None


def solve(players: int, stack: float, ante: float) -> Spot:
    """Equilibrium of a table. A spot is solved once (a few seconds at 9
    players), then kept in memory and in the openTracker folder."""
    if not 2 <= players <= MAX_PLAYERS:
        raise ValueError(f"2 to {MAX_PLAYERS} players")
    if not 1 <= stack <= MAX_STACK:
        raise ValueError(f"1 to {MAX_STACK:g} big blinds")
    if not 0 <= ante <= 0.5:
        raise ValueError("ante from 0 to 50 % of the big blind")
    stack, ante = round(stack * 2) / 2, round(ante, 3)
    key = (players, stack, ante)
    with _lock:
        if key in _memory:
            return _memory[key]
        spot = Spot(players, stack, ante)
        path = _cache_file(*key)
        try:
            saved = json.loads(path.read_text(encoding="utf-8")) if path else None
            spot.push = saved["push"]
            spot.call = {int(p): {int(j): v for j, v in row.items()} for p, row in saved["call"].items()}
            spot.evaluate()
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            spot = Spot(players, stack, ante).solve(rounds_for(players))
            if path:
                try:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_text(json.dumps({"push": [[round(f, 4) for f in r] for r in spot.push],
                                                "call": {p: {j: [round(f, 4) for f in r] for j, r in row.items()}
                                                         for p, row in spot.call.items()}}), encoding="utf-8")
                except OSError:
                    pass
        if len(_memory) > 64:
            _memory.pop(next(iter(_memory)))
        _memory[key] = spot
        return spot


def chart(players: int, stack: float, ante: float, seat: int, against: int | None = None) -> dict:
    """The 13 x 13 chart of one seat: pushing when folded to it, or calling a
    push from `against`. Each class: equilibrium frequency and EV in bb
    compared with folding."""
    spot = solve(players, stack, ante)
    names = positions(players)
    if against is None:
        if not 0 <= seat < players - 1:
            raise ValueError("this seat never opens")
        freq, ev = spot.push[seat], spot.push_ev[seat]
        fold_equity = spot.fold_equity[seat]
    else:
        if not 0 <= against < seat < players:
            raise ValueError("the caller sits after the pusher")
        freq, ev = spot.call[against][seat], spot.call_ev[against][seat]
        fold_equity = None
    return {
        "players": players, "stack": stack, "ante": ante, "positions": names,
        "seat": names[seat], "against": names[against] if against is not None else None,
        "cells": [{"hand": CLASSES[h], "freq": round(freq[h], 3), "ev": round(ev[h], 3)} for h in range(169)],
        "range": round(100 * share(freq), 1),
        "fold_equity": None if fold_equity is None else round(100 * fold_equity, 1),
    }


# ---------------------------------------------------------------------------
# Trainer
# ---------------------------------------------------------------------------

GAMES = {  # players, stacks offered, ante (share of the big blind)
    "hu": (2, range(3, 16), 0.0),
    "expresso": (3, range(3, 16), 0.0),
    "sng": (6, range(4, 16), 0.125),
    "mtt": (9, range(5, 21), 0.125),
}
# A hand counts as a trainer question if choosing wrong costs at least this many bb
LEVELS = {"easy": 1.0, "medium": 0.3, "hard": 0.0}
SUITS = "shdc"


def deal(cls: int, rng: random.Random) -> str:
    """Two real cards of a hand class, for display."""
    name = CLASSES[cls]
    if len(name) == 2:
        a, b = rng.sample(SUITS, 2)
        return f"{name[0]}{a} {name[1]}{b}"
    if name[2] == "s":
        s = rng.choice(SUITS)
        return f"{name[0]}{s} {name[1]}{s}"
    a, b = rng.sample(SUITS, 2)
    return f"{name[0]}{a} {name[1]}{b}"


def trainer_spot(game: str, level: str, situation: str, rng: random.Random | None = None) -> dict:
    """A random push/fold question and its answer (EV of each choice)."""
    rng = rng or random.Random()
    if game not in GAMES or level not in LEVELS or situation not in ("push", "call", "both"):
        raise ValueError("unknown trainer setting")
    players, stacks, ante = GAMES[game]
    stack = float(rng.choice(list(stacks)))
    spot = solve(players, stack, ante)
    names = positions(players)
    kind = situation if situation != "both" else rng.choice(["push", "call"])
    if kind == "push":
        seat, against = rng.randrange(players - 1), None
        ev = spot.push_ev[seat]
    else:
        against = rng.randrange(players - 1)
        seat = rng.randrange(against + 1, players)
        ev = spot.call_ev[against][seat]
    least = LEVELS[level]
    pool = [h for h in range(169) if abs(ev[h]) >= least] or list(range(169))
    cls = rng.choices(pool, weights=[COMBOS[h] for h in pool])[0]
    return {
        "game": game, "players": players, "stack": stack, "ante": ante, "kind": kind,
        "positions": names, "seat": names[seat], "against": names[against] if against is not None else None,
        "hand": CLASSES[cls], "cards": deal(cls, rng),
        "ev": round(ev[cls], 3),  # gain of pushing / calling over folding, in bb
        "best": ("push" if kind == "push" else "call") if ev[cls] > 0 else "fold",
    }
