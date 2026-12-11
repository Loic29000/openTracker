"""ICM and risk premium, for studying sit and go and tournament spots away from
the tables (the calculator is refused while a Winamax table is open).

ICM (Malmuth-Harville): each player's chance of finishing first is their share
of the chips; once a player is placed, the next place is shared the same way
among the others. A player's ICM equity is their expected prize.

Risk premium: in an all-in between two players with nothing else in the pot,
chips alone say you need 50 % equity to call. With prizes at stake, losing
costs more than winning gains, so you need more: needed equity
= (equity now - equity if you lose) / (equity if you win - equity if you lose).
The risk premium is what you need on top of 50 %.
"""

from __future__ import annotations

from functools import lru_cache

MAX_PLAYERS = 9


def icm_equities(stacks: list[float], payouts: list[float]) -> list[float]:
    """Expected prize of each player (players with no chips get nothing more
    than the places left once everyone else is placed)."""
    return [round(v, 4) for v in icm_raw(stacks, payouts)]


def icm_raw(stacks: list[float], payouts: list[float]) -> list[float]:
    """icm_equities without rounding."""
    n = len(stacks)
    if not 1 <= n <= MAX_PLAYERS:
        raise ValueError(f"1 to {MAX_PLAYERS} players")
    if any(s < 0 for s in stacks) or any(p < 0 for p in payouts):
        raise ValueError("stacks and prizes cannot be negative")
    prizes = (list(payouts) + [0.0] * n)[:n]
    alive = tuple(i for i in range(n) if stacks[i] > 0)
    busted = [i for i in range(n) if stacks[i] <= 0]

    @lru_cache(maxsize=None)
    def share(remaining: tuple[int, ...]) -> tuple[float, ...]:
        """Equity of each player from the places still to give to `remaining`."""
        out = [0.0] * n
        if not remaining:
            return tuple(out)
        place = len(alive) - len(remaining)
        total = sum(stacks[i] for i in remaining)
        for i in remaining:
            p = stacks[i] / total
            rest = share(tuple(j for j in remaining if j != i))
            out[i] += p * prizes[place]
            for j in range(n):
                out[j] += p * rest[j]
        return tuple(out)

    result = list(share(alive))
    # Players without chips share the last places evenly
    if busted:
        left = prizes[len(alive):len(alive) + len(busted)]
        for i in busted:
            result[i] = sum(left) / len(busted)
    return result


def needed_equity(stacks: list[float], payouts: list[float], hero: int, villain: int) -> float | None:
    """Equity the hero needs to call an all-in from the villain (no dead money),
    as a fraction; None if one of them has no chips."""
    if hero == villain or stacks[hero] <= 0 or stacks[villain] <= 0:
        return None
    at_risk = min(stacks[hero], stacks[villain])
    win, lose = list(stacks), list(stacks)
    win[hero] += at_risk
    win[villain] -= at_risk
    lose[hero] -= at_risk
    lose[villain] += at_risk
    now = icm_equities(stacks, payouts)[hero]
    if_win = icm_equities(win, payouts)[hero]
    if_lose = icm_equities(lose, payouts)[hero]
    if if_win - if_lose <= 1e-12:
        return None
    return (now - if_lose) / (if_win - if_lose)


def risk_premiums(stacks: list[float], payouts: list[float]) -> dict:
    """ICM equity of each player and, for each pair, the equity needed to call."""
    equities = icm_equities(stacks, payouts)
    n = len(stacks)
    needed = [[None if i == j else needed_equity(stacks, payouts, i, j) for j in range(n)] for i in range(n)]
    return {
        "equities": equities,
        "needed": [[None if v is None else round(100 * v, 2) for v in row] for row in needed],
        "premium": [[None if v is None else round(100 * v - 50, 2) for v in row] for row in needed],
    }
