"""Hold'em hand evaluation and equity calculation.

Only used for analysis after the fact (all-in EV, the calculator away from
the tables): never during a hand.
"""

from __future__ import annotations

import random
from itertools import combinations
from math import comb

from opentracker.i18n import N_, _

RANKS = "23456789TJQKA"
SUITS = "shdc"
FULL_DECK = [r + s for r in RANKS for s in SUITS]
_RANK_VALUE = {r: i + 2 for i, r in enumerate(RANKS)}

# Categories (higher = better)
HIGH, PAIR, TWO_PAIR, TRIPS, STRAIGHT, FLUSH, FULL, QUADS, STRAIGHT_FLUSH = range(9)
CATEGORY_NAMES = [N_("high card"), N_("pair"), N_("two pair"), N_("three of a kind"), N_("straight"), N_("flush"),
                  N_("full house"), N_("four of a kind"), N_("straight flush")]


def parse_cards(text: str) -> list[str]:
    """'Ah Kd', 'AhKd', 'ah,kd' -> ['Ah', 'Kd']; '10h' accepted. Error if invalid."""
    t = text.replace(",", " ").replace("10", "T").strip()
    if not t:
        return []
    tokens = t.split() if " " in t else [t[i:i + 2] for i in range(0, len(t), 2)]
    out = []
    for tok in tokens:
        if len(tok) != 2 or tok[0].upper() not in RANKS or tok[1].lower() not in SUITS:
            raise ValueError(_("invalid card: {card}", card=repr(tok)))
        out.append(tok[0].upper() + tok[1].lower())
    if len(set(out)) != len(out):
        raise ValueError(_("duplicate card"))
    return out


def _straight_high(mask: int) -> int:
    """High card of the best straight in a rank mask (bit r for rank r), 0 if none."""
    if mask & (1 << 14):  # the ace also counts as 1 (A-2-3-4-5 straight)
        mask |= 1 << 1
    for high in range(14, 4, -1):
        need = 0b11111 << (high - 4)
        if mask & need == need:
            return high
    return 0


def evaluate(cards: list[str]) -> tuple:
    """Comparable value of the best 5-card hand out of 5 to 7 cards."""
    ranks = [_RANK_VALUE[c[0]] for c in cards]
    suits = [c[1] for c in cards]
    counts: dict[int, int] = {}
    for r in ranks:
        counts[r] = counts.get(r, 0) + 1
    by_suit: dict[str, list[int]] = {}
    for r, s in zip(ranks, suits):
        by_suit.setdefault(s, []).append(r)
    flush_ranks = next((rs for rs in by_suit.values() if len(rs) >= 5), None)
    if flush_ranks:
        mask = 0
        for r in flush_ranks:
            mask |= 1 << r
        sf = _straight_high(mask)
        if sf:
            return (STRAIGHT_FLUSH, sf)
    groups = sorted(counts.items(), key=lambda kv: (kv[1], kv[0]), reverse=True)
    if groups[0][1] == 4:
        quad = groups[0][0]
        kicker = max(r for r in counts if r != quad)
        return (QUADS, quad, kicker)
    if groups[0][1] == 3 and len(groups) > 1 and groups[1][1] >= 2:
        trips = groups[0][0]
        pair = max(r for r, n in counts.items() if n >= 2 and r != trips)
        return (FULL, trips, pair)
    if flush_ranks:
        return (FLUSH, *sorted(flush_ranks, reverse=True)[:5])
    mask = 0
    for r in counts:
        mask |= 1 << r
    st = _straight_high(mask)
    if st:
        return (STRAIGHT, st)
    if groups[0][1] == 3:
        trips = groups[0][0]
        kickers = sorted((r for r in counts if r != trips), reverse=True)[:2]
        return (TRIPS, trips, *kickers)
    pairs = sorted((r for r, n in counts.items() if n == 2), reverse=True)
    if len(pairs) >= 2:
        kicker = max(r for r in counts if r not in pairs[:2])
        return (TWO_PAIR, pairs[0], pairs[1], kicker)
    if pairs:
        kickers = sorted((r for r in counts if r != pairs[0]), reverse=True)[:3]
        return (PAIR, pairs[0], *kickers)
    return (HIGH, *sorted(counts, reverse=True)[:5])


def describe(cards: list[str]) -> str:
    return _(CATEGORY_NAMES[evaluate(cards)[0]])


def equity(hands: list[list[str] | None], board: list[str] | None = None, dead: list[str] | None = None,
           trials: int = 20000, exact_limit: int = 60000, seed: int | None = None) -> dict:
    """Equity of each hand. `None` in `hands` = a random hand.

    Exact enumeration if the number of boards to deal is reasonable and no
    hand is random, otherwise a simulation of `trials` deals.
    """
    board = list(board or [])
    if not 2 <= len(hands) <= 9:
        raise ValueError(_("2 to 9 players are needed"))
    if len(board) > 5:
        raise ValueError(_("the board has at most 5 cards"))
    known = [c for h in hands if h for c in h] + board + list(dead or [])
    if len(set(known)) != len(known):
        raise ValueError(_("a card appears twice"))
    for h in hands:
        if h is not None and len(h) != 2:
            raise ValueError(_("each hand must have 2 cards"))
    deck = [c for c in FULL_DECK if c not in set(known)]
    missing = 5 - len(board)
    n = len(hands)
    wins = [0.0] * n
    ties = [0.0] * n
    shares = [0.0] * n

    def score(full_hands: list[list[str]], full_board: list[str]) -> None:
        values = [evaluate(h + full_board) for h in full_hands]
        best = max(values)
        winners = [i for i, v in enumerate(values) if v == best]
        for i in winners:
            if len(winners) == 1:
                wins[i] += 1
            else:
                ties[i] += 1
            shares[i] += 1 / len(winners)

    randoms = [i for i, h in enumerate(hands) if h is None]
    if not randoms and comb(len(deck), missing) <= exact_limit:
        boards = 0
        for extra in combinations(deck, missing):
            score(hands, board + list(extra))  # type: ignore[arg-type]
            boards += 1
        method = "exact"
    else:
        rng = random.Random(seed)
        need = missing + 2 * len(randoms)
        for _trial in range(trials):
            drawn = rng.sample(deck, need)
            full = [list(h) if h else None for h in hands]
            for k, i in enumerate(randoms):
                full[i] = drawn[missing + 2 * k: missing + 2 * k + 2]
            score(full, board + drawn[:missing])  # type: ignore[arg-type]
        boards = trials
        method = "simulation"
    return {
        "method": method, "boards": boards, "trials": boards,
        "players": [{"win": wins[i] / boards, "tie": ties[i] / boards, "equity": shares[i] / boards}
                    for i in range(n)],
    }


# Rank names: plural ("of aces" form for pairs, trips, quads) and singular ("ace high")
_OF_RANKS = {14: N_("of aces"), 13: N_("of kings"), 12: N_("of queens"), 11: N_("of jacks"), 10: N_("of tens"),
             9: N_("of nines"), 8: N_("of eights"), 7: N_("of sevens"), 6: N_("of sixes"), 5: N_("of fives"),
             4: N_("of fours"), 3: N_("of threes"), 2: N_("of twos")}
_RANKS = {14: N_("aces"), 13: N_("kings"), 12: N_("queens"), 11: N_("jacks"), 10: N_("tens"), 9: N_("nines"),
          8: N_("eights"), 7: N_("sevens"), 6: N_("sixes"), 5: N_("fives"), 4: N_("fours"), 3: N_("threes"),
          2: N_("twos")}
_HIGH = {14: N_("ace"), 13: N_("king"), 12: N_("queen"), 11: N_("jack"), 10: N_("ten"), 9: N_("nine"),
         8: N_("eight"), 7: N_("seven"), 6: N_("six"), 5: N_("five"), 4: N_("four"), 3: N_("three"), 2: N_("two")}


def describe_full(cards: list[str]) -> str:
    """'pair of queens', 'full house, kings over nines', 'flush, ace high'..."""
    v = evaluate(cards)
    cat = v[0]
    if cat == STRAIGHT_FLUSH:
        return _("royal flush") if v[1] == 14 else _("straight flush, {rank} high", rank=_(_HIGH[v[1]]))
    if cat == QUADS:
        return _("four of a kind, {ranks}", ranks=_(_RANKS[v[1]]), of_ranks=_(_OF_RANKS[v[1]]))
    if cat == FULL:
        return _("full house, {ranks} over {ranks2}", ranks=_(_RANKS[v[1]]), ranks2=_(_RANKS[v[2]]))
    if cat == FLUSH:
        return _("flush, {rank} high", rank=_(_HIGH[v[1]]))
    if cat == STRAIGHT:
        return _("straight, {rank} high", rank=_(_HIGH[v[1]]))
    if cat == TRIPS:
        return _("three of a kind, {ranks}", ranks=_(_RANKS[v[1]]), of_ranks=_(_OF_RANKS[v[1]]))
    if cat == TWO_PAIR:
        return _("two pair, {ranks} and {ranks2}", ranks=_(_RANKS[v[1]]), ranks2=_(_RANKS[v[2]]))
    if cat == PAIR:
        return _("pair {of_ranks}", ranks=_(_RANKS[v[1]]), of_ranks=_(_OF_RANKS[v[1]]))
    return _("{rank} high", rank=_(_HIGH[v[1]]))
