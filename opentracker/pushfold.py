"""Push or fold: Nash equilibrium of short-stack all-in play, and a trainer.

Study material for tournaments (Expresso, sit and go, the end of a multi-table
tournament): refused while a Winamax table is open, like the other study tools.

The game: everyone has the same stack (the effective stack, in big blinds),
or each seat its own stack.
When the action is folded to a player, they either go all-in or fold; the
players behind either call or fold. The first caller plays the all-in alone,
the others fold (the usual simplification of push/fold charts). Results are in
chips (chip EV), or, given the prizes, in ICM equity: what each final stack
is worth in prizes (Malmuth-Harville). Seats can then have different stacks.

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
    """Every push range and call range of one table, and the EVs behind them.

    `stacks`: each seat's chips in big blinds, blinds and ante included.
    `payouts`: None for chip EV; otherwise the prizes (shares of the prize
    pool) and every result is valued by ICM instead of chips.
    `bounties`: knockout tournaments: what busting each seat pays, in big
    blinds worth of chips, or with ICM in shares of the prize pool (money,
    added to the ICM equity). Only a player who covers the other (as many
    chips or more) can bust them and collect it.
    `progressive`: progressive knockout (PKO): the share of a bounty paid in
    cash (0.5 on Winamax); the rest is added to the winner's own bounty."""

    def __init__(self, players: int, stack: float, ante: float,
                 stacks: list[float] | None = None, payouts: list[float] | None = None,
                 bounties: list[float] | None = None, progressive: float | None = None):
        self.players, self.stack, self.ante = players, stack, ante
        self.stacks = list(stacks) if stacks else [stack] * players
        self.payouts = list(payouts) if payouts else None
        self.bounties = list(bounties) if bounties else None
        self.progressive = progressive if bounties else None  # PKO: share of a bounty paid in cash
        n = players
        self.posts = [min(c, s) for c, s in zip(posts(players, ante), self.stacks)]
        # push[p][h]: frequency of pushing h when folded to seat p (the BB never opens)
        self.push = [[0.5] * 169 for _ in range(n - 1)]
        # call[p][j][h]: frequency of seat j calling with h a push from p, the seats between having folded
        self.call = {p: {j: [0.5] * 169 for j in range(p + 1, n)} for p in range(n - 1)}
        self.push_ev: list[list[float]] = []
        self.call_ev: dict[int, dict[int, list[float]]] = {}
        self.fold_equity: list[float] = []
        self._outcomes()

    # Every way the hand can end, and what each seat ends up with ---------
    def _value(self, final: list[float]) -> list[float]:
        """What each seat's final stack is worth: chips, or ICM equity."""
        if self.payouts is None:
            return list(final)
        from opentracker.icm import icm_raw
        return icm_raw(final, self.payouts)

    def _bounty(self, bounty: float, final: list[float], winner: int) -> float:
        """What busting a player with this bounty is worth to the winner.
        Fixed bounty: all of it, right away. Progressive (PKO): the cash
        share right away; the rest goes on the winner's own head, which they
        collect only by winning the tournament: with ICM, their chance of
        finishing first is their share of the chips; without prizes the
        tournament is far from over and that part is not counted."""
        if self.progressive is None:
            return bounty
        head = (1 - self.progressive) * bounty
        chance = final[winner] / sum(final) if self.payouts else 0.0
        return self.progressive * bounty + head * chance

    def _outcomes(self) -> None:
        n, s, c = self.players, self.stacks, self.posts
        base = [s[i] - c[i] for i in range(n)]
        total = sum(c)
        self.steal = []  # steal[p]: everyone folds to p's push (p = n-1: a walk for the BB)
        for p in range(n):
            final = list(base)
            final[p] += total
            self.steal.append(self._value(final))
        self.win, self.lose = {}, {}  # (p, j): the pusher p wins / loses the all-in against j
        for p in range(n - 1):
            for j in range(p + 1, n):
                e = min(s[p], s[j])
                pot = 2 * e + total - c[p] - c[j]
                won_s, lost_s = list(base), list(base)
                won_s[p], won_s[j] = s[p] - e + pot, s[j] - e
                lost_s[p], lost_s[j] = s[p] - e, s[j] - e + pot
                won, lost = self._value(won_s), self._value(lost_s)
                if self.bounties:
                    if s[j] <= s[p]:  # p covers j: j is out when losing
                        won[p] += self._bounty(self.bounties[j], won_s, p)
                    if s[p] <= s[j]:
                        lost[j] += self._bounty(self.bounties[p], lost_s, j)
                self.win[p, j], self.lose[p, j] = won, lost
        self.now = self._value(self.stacks) if self.payouts else None

    def pot(self, p: int, j: int) -> float:
        """Pot of an all-in between p and j: the effective stack of each and what the others left in."""
        e = min(self.stacks[p], self.stacks[j])
        return 2 * e + sum(v for i, v in enumerate(self.posts) if i not in (p, j))

    def evaluate(self) -> None:
        """EV of pushing (or calling) each hand, compared with folding, against
        the current ranges of the others. Folding is valued by what happens
        next: the players behind still play, which matters under ICM."""
        n = self.players
        push_share = [share(r) for r in self.push]
        eq_push = [equity_vs(r) if push_share[p] > 0 else [0.5] * 169 for p, r in enumerate(self.push)]
        call_share = {p: {j: share(r) for j, r in row.items()} for p, row in self.call.items()}
        # eq_push[p][h]: equity of a caller's hand h against p's push range
        # caller_wins: chance the caller j wins when calling p, over both ranges
        caller_wins = {}
        for p in range(n - 1):
            for j in range(p + 1, n):
                r, q = self.call[p][j], call_share[p][j]
                caller_wins[p, j] = (sum(COMBOS[h] * r[h] * eq_push[p][h] for h in range(169))
                                     / (1326 * q) if q > 0 else 0.5)
        # facing[p][j]: what each seat gets when p has pushed and it is j's turn
        facing = {}
        for p in range(n - 1):
            row = {n: self.steal[p]}
            for j in range(n - 1, p, -1):
                q, w = call_share[p][j], caller_wins[p, j]
                row[j] = [q * (w * lo + (1 - w) * wi) + (1 - q) * nx
                          for lo, wi, nx in zip(self.lose[p, j], self.win[p, j], row[j + 1])]
            facing[p] = row
        # folded[p]: what each seat gets when the action is folded to p
        folded = {n - 1: self.steal[n - 1]}
        for p in range(n - 2, -1, -1):
            a = push_share[p]
            folded[p] = [a * x + (1 - a) * y for x, y in zip(facing[p][p + 1], folded[p + 1])]

        self.push_ev, self.call_ev, self.fold_equity = [], {}, []
        for p in range(n - 1):
            fold = folded[p + 1][p]
            ev = [0.0] * 169
            reach = 1.0
            for j in range(p + 1, n):
                q = call_share[p][j]
                if q > 0:
                    eq = equity_vs(self.call[p][j])
                    wi, lo = self.win[p, j][p], self.lose[p, j][p]
                    for h in range(169):
                        ev[h] += reach * q * (eq[h] * wi + (1 - eq[h]) * lo)
                reach *= 1 - q
            self.fold_equity.append(reach)
            self.push_ev.append([v + reach * self.steal[p][p] - fold for v in ev])
            self.call_ev[p] = {}
            for j in range(p + 1, n):
                wi, lo, fold_j = self.lose[p, j][j], self.win[p, j][j], facing[p][j + 1][j]
                self.call_ev[p][j] = [e * wi + (1 - e) * lo - fold_j for e in eq_push[p]]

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
MAX_SEAT_STACK = 50.0  # when every seat has its own stack
MAX_BOUNTY = 100.0  # bb
PKO_CASH_SHARE = 0.5  # progressive knockouts on Winamax: half in cash, half on your own bounty
_lock = threading.Lock()
_memory: dict[tuple, Spot] = {}


def _cache_file(players: int, stack: float, ante: float, extra: str = "") -> Path | None:
    try:
        from opentracker.config import app_dir
        return app_dir() / "pushfold" / f"v{SOLVER_VERSION}_{players}_{stack:g}_{ante:g}{extra}.json"
    except Exception:
        return None


def normalise_payouts(payouts: list[float] | None, players: int) -> tuple[float, ...] | None:
    """Prizes as shares of the prize pool (any unit in, fractions out)."""
    if not payouts:
        return None
    if len(payouts) > players or any(p < 0 for p in payouts) or sum(payouts) <= 0:
        raise ValueError("prizes")
    total = sum(payouts)
    return tuple(round(p / total, 6) for p in payouts)


def solve(players: int, stack: float, ante: float,
          stacks: list[float] | None = None, payouts: list[float] | None = None,
          bounties: list[float] | None = None, progressive: bool = False) -> Spot:
    """Equilibrium of a table. A spot is solved once (a few seconds at 9
    players), then kept in memory and in the openTracker folder.

    Without `stacks`, every seat has `stack`; without `payouts`, results are
    in chips. With payouts, every result is valued by ICM. With bounties
    (one per seat, in bb, or with payouts in the unit of the payouts),
    busting a player also wins their bounty."""
    if not 2 <= players <= MAX_PLAYERS:
        raise ValueError(f"2 to {MAX_PLAYERS} players")
    if not 0 <= ante <= 0.5:
        raise ValueError("ante from 0 to 50 % of the big blind")
    ante = round(ante, 3)
    if stacks:
        if len(stacks) != players or not all(1 <= x <= MAX_SEAT_STACK for x in stacks):
            raise ValueError(f"one stack per seat, from 1 to {MAX_SEAT_STACK:g} big blinds")
        stacks = tuple(round(x * 10) / 10 for x in stacks)
        if len(set(stacks)) == 1:
            stack, stacks = stacks[0], None
    if not stacks:
        if not 1 <= stack <= MAX_STACK:
            raise ValueError(f"1 to {MAX_STACK:g} big blinds")
        stack = round(stack * 2) / 2
    else:
        stack = min(stacks)
    prizes = normalise_payouts(payouts, players)
    if bounties:
        if len(bounties) != players or any(b < 0 for b in bounties):
            raise ValueError("one bounty per seat")
        if prizes:
            # in the unit of the prizes: as a share of the prize pool, like the ICM equities
            total = sum(payouts)
            if any(b > total for b in bounties):
                raise ValueError("a bounty bigger than the prize pool")
            bounties = tuple(round(b / total, 6) for b in bounties)
        else:
            if any(b > MAX_BOUNTY for b in bounties):
                raise ValueError(f"bounties from 0 to {MAX_BOUNTY:g} big blinds")
            bounties = tuple(round(b * 10) / 10 for b in bounties)
        if not any(bounties):
            bounties = None
    pko = PKO_CASH_SHARE if progressive and bounties else None
    key = (players, stack, ante, stacks, prizes) + ((bounties, pko) if bounties else ())
    extra = ""
    if stacks or prizes or bounties:
        import hashlib
        tail = ((bounties,) + ((pko,) if pko else ())) if bounties else ()
        extra = "_" + hashlib.sha1(repr((stacks, prizes) + tail).encode()).hexdigest()[:16]
    with _lock:
        if key in _memory:
            return _memory[key]
        spot = Spot(players, stack, ante, stacks, prizes, bounties, pko)
        path = _cache_file(players, stack, ante, extra) if extra else _cache_file(players, stack, ante)
        try:
            saved = json.loads(path.read_text(encoding="utf-8")) if path else None
            spot.push = saved["push"]
            spot.call = {int(p): {int(j): v for j, v in row.items()} for p, row in saved["call"].items()}
            spot.evaluate()
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            spot = Spot(players, stack, ante, stacks, prizes, bounties, pko).solve(rounds_for(players))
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


def chart(players: int, stack: float, ante: float, seat: int, against: int | None = None,
          stacks: list[float] | None = None, payouts: list[float] | None = None,
          bounties: list[float] | None = None, progressive: bool = False) -> dict:
    """The 13 x 13 chart of one seat: pushing when folded to it, or calling a
    push from `against`. Each class: equilibrium frequency and EV compared
    with folding, in bb (chips) or in % of the prize pool (ICM)."""
    spot = solve(players, stack, ante, stacks, payouts, bounties, progressive)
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
    icm = spot.payouts is not None
    scale, digits = (100, 3) if icm else (1, 3)
    return {
        "players": players, "stack": spot.stack, "ante": ante, "positions": names,
        "stacks": spot.stacks, "unit": "icm" if icm else "bb",
        "bounties": None if not spot.bounties else [round(100 * b, 2) for b in spot.bounties] if icm else spot.bounties,
        "equities": [round(100 * v, 2) for v in spot.now] if icm else None,
        "progressive": spot.progressive is not None,
        "seat": names[seat], "against": names[against] if against is not None else None,
        "cells": [{"hand": CLASSES[h], "freq": round(freq[h], 3), "ev": round(scale * ev[h], digits)} for h in range(169)],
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
# ICM spots: how many players can be left, the prizes of the places still to
# play for, the stacks drawn and the ante. A fixed set of tables per game, so
# that each is solved once and then comes back instantly.
ICM_GAMES = {
    "sng": ((3, 4, 5, 6), (65, 35), (3, 20), 0.125),
    "mtt": ((4, 5, 6, 7, 8, 9), (30, 20, 14, 10, 8, 6, 5, 4, 3), (3, 25), 0.125),
}
ICM_TABLES = 12
# ICM with bounties (progressive knockout, late): each player's bounty is
# drawn from 1 to 5 % of the prize pool still to play for, a little more for big stacks.
ICM_KO_GAMES = ICM_GAMES
# the same, in shares of the prize pool
ICM_LEVELS = {"easy": 0.005, "medium": 0.0015, "hard": 0.0}


# Knockout spots: players, stacks drawn, ante. Each player has a bounty drawn
# from 1 to 6 bb (what busting them pays right away), a little more for big
# stacks, who have usually collected bounties already.
KO_GAMES = {
    "sng": (6, (3, 25), 0.125),
    "mtt": (9, (3, 25), 0.125),
}
KO_TABLES = 12


def ko_table(game: str, number: int) -> tuple[int, list[float], list[float], float]:
    """Table `number` of a knockout trainer game: players, stacks, bounties, ante."""
    players, (low, high), ante = KO_GAMES[game]
    rng = random.Random(f"opentracker-ko-{game}-{number}")
    stacks = [rng.randrange(2 * low, 2 * high + 1) / 2 for _ in range(players)]
    bounties = [rng.randrange(2, 13) / 2 + (1 if x > 20 else 0) for x in stacks]
    return players, stacks, bounties, ante


def icm_ko_table(game: str, number: int) -> tuple[int, list[float], list[float], list[float], float]:
    """Table `number` of an ICM knockout game: players, stacks, prizes, bounties (same unit as the prizes), ante."""
    players, stacks, prizes, ante = icm_table(game, number)
    rng = random.Random(f"opentracker-icm-ko-{game}-{number}")
    total = sum(prizes)
    bounties = [round(total * (rng.randrange(2, 11) / 200 + (0.01 if x > 15 else 0)), 2) for x in stacks]
    return players, stacks, prizes, bounties, ante


def icm_table(game: str, number: int) -> tuple[int, list[float], list[float], float]:
    """Table `number` of an ICM trainer game: players, stacks, prizes, ante."""
    counts, prizes, (low, high), ante = ICM_GAMES[game]
    rng = random.Random(f"opentracker-icm-{game}-{number}")
    players = rng.choice(counts)
    stacks = [rng.randrange(2 * low, 2 * high + 1) / 2 for _ in range(players)]
    return players, stacks, list(prizes[:players]), ante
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


def trainer_spot(game: str, level: str, situation: str, rng: random.Random | None = None,
                 model: str = "chips", progressive: bool | str = False) -> dict:
    """A random push/fold question and its answer (EV of each choice).
    model "chips": equal stacks, EV in bb; "icm": a sit and go or final table
    with a stack per player, EV in % of the prize pool; "bounty": a knockout
    table with a stack and a bounty per player, EV in bb; "icm_bounty": both.
    `progressive`: the bounties are progressive (PKO) instead of fixed;
    "mixed": each spot draws fixed or progressive at random."""
    rng = rng or random.Random()
    if progressive == "mixed":
        progressive = rng.random() < 0.5
    elif progressive not in (True, False):
        raise ValueError("unknown trainer setting")
    icm, ko = model in ("icm", "icm_bounty"), model == "bounty"
    games = ICM_GAMES if icm else KO_GAMES if ko else GAMES
    if (model not in ("chips", "icm", "bounty", "icm_bounty") or game not in games
            or level not in LEVELS or situation not in ("push", "call", "both")):
        raise ValueError("unknown trainer setting")
    if model == "icm_bounty":
        players, stacks, prizes, bounties, ante = icm_ko_table(game, rng.randrange(ICM_TABLES))
        spot = solve(players, min(stacks), ante, stacks, prizes, bounties, progressive)
        stack = None
    elif icm:
        players, stacks, prizes, ante = icm_table(game, rng.randrange(ICM_TABLES))
        spot = solve(players, min(stacks), ante, stacks, prizes)
        stack = None
    elif ko:
        players, stacks, bounties, ante = ko_table(game, rng.randrange(KO_TABLES))
        spot = solve(players, min(stacks), ante, stacks, bounties=bounties, progressive=progressive)
        stack, prizes = None, None
    else:
        players, offered, ante = GAMES[game]
        stack = float(rng.choice(list(offered)))
        spot = solve(players, stack, ante)
        prizes = None
    names = positions(players)
    kind = situation if situation != "both" else rng.choice(["push", "call"])
    if kind == "push":
        seat, against = rng.randrange(players - 1), None
        ev = spot.push_ev[seat]
    else:
        against = rng.randrange(players - 1)
        seat = rng.randrange(against + 1, players)
        ev = spot.call_ev[against][seat]
    least = (ICM_LEVELS if icm else LEVELS)[level]
    pool = [h for h in range(169) if abs(ev[h]) >= least] or list(range(169))
    cls = rng.choices(pool, weights=[COMBOS[h] for h in pool])[0]
    return {
        "game": game, "model": model, "unit": "icm" if icm else "bb",
        "players": players, "stack": stack if stack is not None else spot.stacks[seat], "ante": ante, "kind": kind,
        "stacks": spot.stacks, "prizes": [round(100 * p, 2) for p in spot.payouts] if icm else None,
        "bounties": None if not spot.bounties else [round(100 * b, 2) for b in spot.bounties] if icm else spot.bounties,
        "equity": round(100 * spot.now[seat], 2) if icm else None,
        "progressive": spot.progressive is not None,
        "positions": names, "seat": names[seat], "against": names[against] if against is not None else None,
        "hand": CLASSES[cls], "cards": deal(cls, rng),
        # gain of pushing / calling over folding, in bb or in % of the prize pool
        "ev": round(100 * ev[cls] if icm else ev[cls], 3),
        "best": ("push" if kind == "push" else "call") if ev[cls] > 0 else "fold",
    }
