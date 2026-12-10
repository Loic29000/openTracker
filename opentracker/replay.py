"""Replay data of a hand (hand review), step by step.

Each step gives the pot, and each player's remaining stack and current bet
after the action, so the review page can draw them.
"""

from __future__ import annotations

import re

from opentracker.i18n import N_, _
from opentracker.parser import Hand
from opentracker.stats import hand_counters, positions

_BOARD_AT = {"preflop": 0, "flop": 3, "turn": 4, "river": 5}


_LABELS = {
    "fold": N_("Fold"), "check": N_("Check"), "call": N_("Call"), "bet": N_("Bet"), "raise": N_("Raise"),
    "post_sb": N_("Small blind"), "post_bb": N_("Big blind"), "post_ante": N_("Ante"),
    "post_other": N_("Blind"), "post_dead": N_("Dead blind"),
}
_STREET_NAMES = {"preflop": N_("Preflop"), "flop": N_("Flop"), "turn": N_("Turn"), "river": N_("River")}


def _spr(stacks: dict[str, float], active: list[str], hero: str | None, pot: float) -> float | None:
    """Stack-to-pot ratio: the effective stack (what can still be bet against
    the hero, or between the two biggest stacks) divided by the pot."""
    if pot <= 0 or len(active) < 2:
        return None
    left = {p: stacks.get(p, 0.0) for p in active}
    if hero in left:
        others = [v for p, v in left.items() if p != hero]
        effective = min(left[hero], max(others))
    else:
        effective = sorted(left.values())[-2]
    return round(effective / pot, 1)


def decision_metrics(kind: str, pot_total: float, to_call: float, put: float, raise_by: float) -> dict:
    """Figures of one finished action: pot odds of a call or fold, size of a bet
    or raise as a share of the pot, and the minimum defence it asks of the others."""
    out: dict = {}
    if kind in ("call", "fold") and to_call > 0:
        out["pot_odds"] = round(100 * to_call / (pot_total + to_call))
    if kind == "bet" and pot_total > 0 and put > 0:
        out["size_pct"] = round(100 * put / pot_total)
        out["mdf"] = round(100 * pot_total / (pot_total + put))
    if kind == "raise" and raise_by > 0:
        base = pot_total + to_call
        out["size_pct"] = round(100 * raise_by / base) if base > 0 else None
        out["mdf"] = round(100 * base / (base + raise_by))
    return out


def replay(hand: Hand, metrics: bool = True) -> dict:
    """Replay steps. At each step:
    - `pot`: the central pot (bets from previous streets, gathered);
    - `bets`: what each player has bet on the current street (in front of them);
    - `stacks`: remaining stacks; `folded`: players who folded;
    - `revealed`: players whose cards are visible (always the hero, the
      others at showdown); `winners`: winnings at the last step."""
    from opentracker.equity import describe_full as describe
    pos = positions(hand)
    counters = hand_counters(hand)
    stacks = {name: stack for _seat, (name, stack) in hand.seats.items()}
    players = []
    for seat, (name, stack) in sorted(hand.seats.items()):
        cards = hand.shown.get(name) or (hand.hero_cards if name == hand.hero else None)
        players.append({
            "seat": seat, "name": name, "stack": stack, "position": pos.get(name, ""),
            "cards": cards.split() if cards else [], "hero": name == hand.hero,
            "button": seat == hand.button_seat, "net": round(counters.get(name, {}).get("net", 0.0), 2),
            "sitting_out": name not in counters,
        })

    pot = hand.added_money
    bets: dict[str, float] = {}
    folded: list[str] = []
    revealed = [hand.hero] if hand.hero else []
    steps: list[dict] = []

    def add(kind: str, street: str, text: str, player: str | None = None, label: str = "",
            amount: float = 0.0, board: int = 0, **extra) -> None:
        steps.append({
            "kind": kind, "street": street, "text": text, "player": player, "label": label,
            "amount": round(amount, 2), "pot": round(pot, 2),
            "bets": {k: round(v, 2) for k, v in bets.items() if v > 0},
            "stacks": {k: round(v, 2) for k, v in stacks.items()},
            "folded": list(folded), "revealed": list(revealed), "board": board, **extra,
        })

    add("start", "preflop", _("Start of the hand — {table}, {stakes} €", table=hand.table,
                                stakes=f"{hand.sb:g}/{hand.bb:g}"))
    board_n = 0
    for street in ("preflop", "flop", "turn", "river"):
        acts = [a for a in hand.actions if a.street == street]
        if street != "preflop":
            if len(hand.board) < _BOARD_AT[street]:
                break
            # the previous street's bets join the central pot
            pot += sum(bets.values())
            bets = {}
            board_n = _BOARD_AT[street]
            new_cards = hand.board[_BOARD_AT[street] - (3 if street == "flop" else 1):board_n]
            extra = {}
            if metrics:
                active = [p["name"] for p in players if not p["sitting_out"] and p["name"] not in folded]
                spr = _spr(stacks, active, hand.hero, pot)
                if spr is not None:
                    extra["metrics"] = {"spr": spr}
            add("street", street, f"{_(_STREET_NAMES[street])}: {' '.join(new_cards)}", board=board_n, **extra)
        for a in acts:
            before = bets.get(a.player, 0.0)
            if a.kind == "raise":
                put = max(a.to - before, 0.0)
            elif a.kind in ("call", "bet", "post_sb", "post_bb", "post_other", "post_ante", "post_dead"):
                put = a.amount
            else:
                put = 0.0
            pot_total = pot + sum(bets.values())
            top = max(bets.values(), default=0.0)
            to_call = max(top - before, 0.0)
            figures = decision_metrics(a.kind, pot_total, to_call, put,
                                       max(a.to - top, 0.0) if a.kind == "raise" else 0.0) \
                if metrics and not a.is_post else {}
            if a.kind in ("post_ante", "post_dead"):
                pot += put  # dead money: straight into the pot
            else:
                bets[a.player] = before + put
            stacks[a.player] = stacks.get(a.player, 0.0) - put
            if a.kind == "fold":
                folded.append(a.player)
            label = _(_LABELS[a.kind]) if a.kind in _LABELS else a.kind
            shown_amount = a.to if a.kind == "raise" else a.amount
            if a.kind == "raise":
                label = _("Raise to {amount} €", amount=f"{shown_amount:.2f}")
            elif shown_amount and a.kind not in ("fold", "check"):
                label = f"{label} {shown_amount:.2f} €"
            if a.allin:
                label += " " + _("(all-in)")
            add("post" if a.is_post else "action", street, f"{a.player}: {label}", a.player, label,
                put, board_n, action=a.kind, allin=a.allin, **({"metrics": figures} if figures else {}))

    pot += sum(bets.values())
    bets = {}
    remaining = [p["name"] for p in players if not p["sitting_out"] and p["name"] not in folded]
    showdown = [n for n in remaining if n in hand.shown]
    if len(showdown) >= 2:
        revealed = sorted(set(revealed) | set(showdown))
        full = hand.board if len(hand.board) == 5 else None
        hands_desc = {n: describe(hand.shown[n].split() + full) for n in showdown} if full else {}
        add("showdown", "showdown", _("Showdown: {hands}", hands=", ".join(
            _("{player} shows {cards}", player=n, cards=hand.shown[n])
            + (f" ({hands_desc[n]})" if n in hands_desc else "") for n in showdown)),
            board=len(hand.board), descriptions=hands_desc)
    winners = {n: round(v, 2) for n, v in hand.collected.items()}
    final = dict(stacks)
    for name, amount in winners.items():
        final[name] = final.get(name, 0.0) + amount
    pot_before = pot
    pot = 0.0
    stacks = final
    text = ", ".join(_("{player} wins {amount} €", player=n, amount=f"{v:.2f}")
                     for n, v in winners.items()) or _("End of the hand")
    if hand.rake:
        text += f" (rake {hand.rake:.2f} €)"
    add("win", "end", text, board=len(hand.board), winners=winners, pot_won=round(pot_before, 2))
    return {
        "hand_id": hand.hand_id, "table": hand.table, "max_seats": hand.max_seats,
        "stakes": f"{hand.sb:g}/{hand.bb:g} €", "bb": hand.bb,
        "played_at": hand.played_at.isoformat() if hand.played_at else None,
        "board": hand.board, "players": players, "steps": steps,
        "total_pot": hand.total_pot, "rake": hand.rake, "hero": hand.hero,
    }


def anonymize(hand: Hand) -> str:
    """Hand text with the nicknames replaced (Hero, Player1, Player2...)."""
    names = [name for _seat, (name, _stack) in sorted(hand.seats.items())]
    mapping, k = {}, 1
    for name in names:
        if name == hand.hero:
            mapping[name] = "Hero"
        else:
            mapping[name] = f"Player{k}"
            k += 1
    text = hand.raw
    for name in sorted(names, key=len, reverse=True):
        text = re.sub(rf"(?<![\w.]){re.escape(name)}(?![\w])", mapping[name], text)
    return text
