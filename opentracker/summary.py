"""Readable summary of a hand for one player (hands shown at showdown).

Example: "3-bet preflop, c-bet flop, check-call turn, check river".
Historical information only: nothing here advises an action.
"""

from __future__ import annotations

from dataclasses import dataclass

from opentracker.i18n import N_, _
from opentracker.parser import Hand
from opentracker.stats import hand_counters

_STREET_NAMES = {"preflop": N_("preflop"), "flop": N_("flop"), "turn": N_("turn"), "river": N_("river")}


def _preflop_words(hand: Hand, player: str) -> list[str]:
    raises = 0
    limpers = False
    words: list[str] = []
    for a in hand.actions:
        if a.street != "preflop" or a.is_post:
            continue
        if a.player == player:
            if a.kind == "raise":
                if raises == 0:
                    words.append("iso" if limpers else "open")
                else:
                    words.append(f"{raises + 2}-bet" if raises < 3 else "5-bet+")
            elif a.kind == "call":
                if raises == 0:
                    words.append("limp")
                elif raises == 1:
                    words.append("call")
                else:
                    words.append(f"call {raises + 1}-bet")
            elif a.kind in ("check", "fold"):
                words.append(a.kind)
            if a.allin and words:
                words[-1] += " " + _("(all-in)")
        if a.kind == "raise":
            raises += 1
        elif a.kind == "call" and raises == 0:
            limpers = True
    return words


def _last_aggressor(hand: Hand, street: str) -> str | None:
    last = None
    for a in hand.actions:
        if a.street == street and a.kind in ("bet", "raise"):
            last = a.player
    return last


def _street_words(hand: Hand, player: str, street: str, cbettor: str | None) -> list[str]:
    """`cbettor`: the player who can c-bet on this street (the preflop
    aggressor, still the aggressor on the previous streets)."""
    words: list[str] = []
    bet_made = False
    for a in hand.actions:
        if a.street != street:
            continue
        if a.player == player:
            word = None
            if a.kind == "bet":
                word = "c-bet" if player == cbettor and not bet_made else "bet"
            elif a.kind == "raise":
                if words and words[-1] == "check":
                    words.pop()
                    word = "check-raise"
                else:
                    word = "raise"
            elif a.kind in ("call", "check", "fold"):
                word = a.kind
            if word:
                words.append(word + (" " + _("(all-in)") if a.allin else ""))
        if a.kind in ("bet", "raise"):
            bet_made = True
    return words


def action_line(hand: Hand, player: str) -> str:
    """A player's summarised line over the whole hand."""
    parts: list[str] = []
    cbettor = None
    for street in ("preflop", "flop", "turn", "river"):
        words = _preflop_words(hand, player) if street == "preflop" else \
            _street_words(hand, player, street, cbettor)
        if words:
            parts.append(f"{'-'.join(words)} {_(_STREET_NAMES[street])}")
        # a c-bet stays possible while the preflop aggressor leads the action
        last = _last_aggressor(hand, street)
        cbettor = last if street == "preflop" else (cbettor if last == cbettor else None)
    return ", ".join(parts)


@dataclass
class ShownHand:
    hand_id: str
    player: str
    played_at: str | None
    cards: str
    board: str
    line: str
    net: float
    net_bb: float
    bb: float
    format: str = "cash"  # tournaments: net is in chips


def shown_hands(hand: Hand) -> list[ShownHand]:
    """One entry per player who showed their cards in the hand."""
    if not hand.shown:
        return []
    counters = hand_counters(hand)
    out = []
    for player, cards in hand.shown.items():
        c = counters.get(player, {})
        out.append(ShownHand(
            hand_id=hand.hand_id,
            player=player,
            played_at=hand.played_at.isoformat() if hand.played_at else None,
            cards=cards,
            board=" ".join(hand.board),
            line=action_line(hand, player),
            net=float(c.get("net", 0.0)),
            net_bb=float(c.get("net_bb", 0.0)),
            bb=hand.bb,
        ))
    return out
