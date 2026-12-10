""""GTO" study material: simplified preflop ranges and postflop guidelines.

These are approximations of equilibrium strategies for 6-max cash games at
100 big blinds, like those found in published study charts: they are for
reviewing AWAY FROM THE TABLES. They don't come from a solver run by
openTracker, and the app refuses to show them while a Winamax table is open
(Winamax rules: no decision help during play).
"""

from __future__ import annotations

import re

from opentracker.i18n import N_, _

RANKS = "AKQJT98765432"
_R = {r: i for i, r in enumerate(RANKS)}  # 0 = As


# --------------------------------------------------------------------------
# Range notation: "22+, A2s+, KTs-K8s, ATo+, AK, T9s:0.5"
# --------------------------------------------------------------------------

def all_classes() -> list[str]:
    out = []
    for i, a in enumerate(RANKS):
        for j, b in enumerate(RANKS):
            out.append(a + b if i == j else (a + b + "s" if j > i else b + a + "o"))
    return out


def _pair_range(lo: str, hi: str) -> list[str]:
    a, b = sorted((_R[lo], _R[hi]))
    return [RANKS[i] * 2 for i in range(a, b + 1)]


def _kicker_range(high: str, k1: str, k2: str, suit: str) -> list[str]:
    a, b = sorted((_R[k1], _R[k2]))
    return [high + RANKS[i] + suit for i in range(a, b + 1) if RANKS[i] != high and _R[high] < i]


def expand(token: str) -> list[str]:
    """One range entry -> list of hand classes (AKs, 77, ATo...)."""
    t = token.strip()
    if not t:
        return []
    m = re.fullmatch(r"([AKQJT2-9])\1(\+)?(?:-([AKQJT2-9])\3)?", t)
    if m:  # paires : 77, 77+, 99-66
        if m[3]:
            return _pair_range(m[1], m[3])
        return _pair_range("A", m[1]) if m[2] else [m[1] * 2]
    m = re.fullmatch(r"([AKQJT2-9])([AKQJT2-9])([so]?)(\+)?(?:-([AKQJT2-9])([AKQJT2-9])([so]?))?", t)
    if not m or _R[m[1]] >= _R[m[2]]:
        raise ValueError(f"range illisible : {token!r}")
    high, kick, suit = m[1], m[2], m[3]
    suits = [suit] if suit else ["s", "o"]
    out = []
    for s in suits:
        if m[5]:  # KTs-K8s
            if m[5] != high:
                raise ValueError(f"range illisible : {token!r}")
            out += _kicker_range(high, kick, m[6], s)
        elif m[4]:  # ATs+: from the given kicker up to the kicker just below the high card
            out += _kicker_range(high, kick, RANKS[_R[high] + 1], s)
        else:
            out.append(high + kick + s)
    return out


def parse_range(text: str) -> dict[str, float]:
    """'AA, AKs, A5s:0.5' -> {'AA': 1.0, 'AKs': 1.0, 'A5s': 0.5}."""
    out: dict[str, float] = {}
    for part in text.split(","):
        part = part.strip()
        if not part:
            continue
        weight = 1.0
        if ":" in part:
            part, w = part.split(":", 1)
            weight = float(w)
        for cls in expand(part):
            out[cls] = max(out.get(cls, 0.0), weight)
    return out


def combos(cls: str) -> int:
    return 6 if len(cls) == 2 else (4 if cls.endswith("s") else 12)


def range_percent(rng: dict[str, float]) -> float:
    return 100 * sum(combos(c) * w for c, w in rng.items()) / 1326


# --------------------------------------------------------------------------
# Preflop spots (6-max, 100 bb)
# --------------------------------------------------------------------------

ACTION_LABELS = {"raise": N_("Open (raise)"), "3bet": "3-bet", "call": N_("Call"), "4bet": "4-bet"}
ACTION_COLOR = {"raise": "#e0566b", "3bet": "#e0566b", "4bet": "#b03a8a", "call": "#3d8bd9"}

SPOTS: dict[str, dict] = {
    "rfi_utg": {"title": N_("UTG open (folded to you)"), "group": N_("Open"), "position": "UTG",
                "actions": {"raise": "66+, A2s+, KTs+, QTs+, JTs, T9s, 98s:0.5, 87s:0.5, ATo+, KJo+, QJo:0.5"},
                "note": N_("Tight range: 5 players are left to act. Raise to 2.5 bb.")},
    "rfi_hj": {"title": N_("HJ open"), "group": N_("Open"), "position": "HJ",
               "actions": {"raise": "44+, A2s+, K8s+, Q9s+, J9s+, T8s+, 97s+, 86s+, 76s, 65s:0.5, ATo+, KTo+, "
                                    "QTo+, JTo:0.5"},
               "note": N_("In 5-max, the first position (UTG) plays roughly this range. Raise to 2.5 bb.")},
    "rfi_co": {"title": N_("CO open"), "group": N_("Open"), "position": "CO",
               "actions": {"raise": "22+, A2s+, K5s+, Q7s+, J7s+, T7s+, 96s+, 85s+, 75s+, 64s+, 54s, A8o+, "
                                    "A5o:0.5, KTo+, QTo+, JTo, T9o:0.5"},
               "note": N_("Wider: only BTN, SB and BB are left. Raise to 2.5 bb.")},
    "rfi_btn": {"title": N_("BTN open"), "group": N_("Open"), "position": "BTN",
                "actions": {"raise": "22+, A2s+, K2s+, Q2s+, J5s+, T6s+, 96s+, 85s+, 74s+, 64s+, 53s+, 43s:0.5, A2o+, "
                                     "K8o+, Q9o+, J9o+, T8o+, 98o, 87o:0.5"},
                "note": N_("Widest range: position is guaranteed after the flop. Raise to 2.5 bb.")},
    "rfi_sb": {"title": N_("SB open (raise-or-fold version)"), "group": N_("Open"), "position": "SB",
               "actions": {"raise": "22+, A2s+, K2s+, Q4s+, J6s+, T6s+, 96s+, 85s+, 75s+, 64s+, 54s, A2o+, K8o+, "
                                    "Q9o+, J9o+, T9o, 98o:0.5"},
               "note": N_("Raise to 3 bb out of position against the BB. Advanced strategies also limp part of the range.")},
    "bb_vs_btn": {"title": N_("BB vs BTN open"), "group": N_("Defend"), "position": "BB",
                  "actions": {"3bet": "TT+, AJs+, KQs, A5s-A2s, K9s:0.5, Q9s:0.5, J9s:0.5, 76s:0.5, 65s:0.5, AQo+, "
                                      "KJo:0.5",
                              "call": "22-99, A6s-ATs, K2s-KJs, Q5s-QJs, J7s-JTs, T7s+, 96s+, 85s+, 74s+, 64s+, "
                                      "53s+, 43s, A2o-AJo, K8o-KQo, Q9o+, J9o+, T8o+, 98o, 87o"},
                  "note": N_("The BB defends very wide: it already has 1 bb in the pot and gets a good price.")},
    "bb_vs_co": {"title": N_("BB vs CO open"), "group": N_("Defend"), "position": "BB",
                 "actions": {"3bet": "JJ+, AQs+, KQs:0.5, A5s-A4s, AKo, AQo:0.5",
                             "call": "22-TT, A2s-AJs, K6s-KJs, Q8s+, J8s+, T8s+, 97s+, 86s+, 75s+, 65s, 54s, A8o-AQo, "
                                     "KTo+, QTo+, JTo"},
                 "note": N_("A little tighter than against the BTN.")},
    "bb_vs_utg": {"title": N_("BB vs UTG open"), "group": N_("Defend"), "position": "BB",
                  "actions": {"3bet": "QQ+, AKs, A5s:0.5, AKo:0.5",
                              "call": "22-JJ, A2s-AQs, K9s+, QTs+, JTs, T9s, 98s, 87s, 76s, 65s, AJo+, KQo"},
                  "note": N_("The UTG range is strong: defend mostly with hands that play well after the flop.")},
    "sb_vs_btn": {"title": N_("SB vs BTN open (3-bet or fold)"), "group": N_("Defend"), "position": "SB",
                  "actions": {"3bet": "66+, A2s+, K9s+, Q9s+, J9s+, T9s, 98s, 87s:0.5, ATo+, KJo+, QJo:0.5"},
                  "note": N_("Out of position with the BB behind: avoid calling and 3-bet to 11-12 bb.")},
    "btn_vs_co": {"title": N_("BTN vs CO open"), "group": N_("Defend"), "position": "BTN",
                  "actions": {"3bet": "TT+, AJs+, KQs, A5s-A3s, K9s:0.5, 76s:0.5, AQo+",
                              "call": "22-99, A6s-ATs, KTs-KJs, QTs+, JTs, T9s, 98s, 87s, 76s:0.5, AJo, KQo"},
                  "note": N_("In position: you can call with part of the range. 3-bet to about 8 bb.")},
    "btn_vs_utg": {"title": N_("BTN vs UTG open"), "group": N_("Defend"), "position": "BTN",
                   "actions": {"3bet": "QQ+, AKs, A5s:0.5, AKo",
                               "call": "22-JJ, ATs-AQs, KTs+, QTs+, JTs, T9s, 98s, AQo, KQo:0.5"},
                   "note": N_("Against a strong range, call with hands that hit hard (pairs, suited hands).")},
    "co_vs_hj": {"title": N_("CO vs HJ open"), "group": N_("Defend"), "position": "CO",
                 "actions": {"3bet": "TT+, AJs+, KQs, A5s-A4s, AQo+",
                             "call": "77-99:0.5, ATs:0.5, KJs:0.5, QJs:0.5, JTs:0.5"},
                 "note": N_("The BTN and the blinds are still behind: 3-bet more than you call.")},
    "btn_vs_bb3b": {"title": N_("BTN open, facing a BB 3-bet"), "group": N_("Facing a 3-bet"), "position": "BTN",
                    "actions": {"4bet": "QQ+, AKs, A5s-A4s:0.5, AKo",
                                "call": "22-JJ, A2s-AQs, K9s+, QTs+, J9s+, T9s, 98s, 87s, 76s, 65s, AJo+, KQo"},
                    "note": N_("In position with a wide opening range: call a lot. 4-bet to about 22 bb.")},
    "co_vs_btn3b": {"title": N_("CO open, facing a BTN 3-bet"), "group": N_("Facing a 3-bet"), "position": "CO",
                    "actions": {"4bet": "QQ+, AKs, A5s:0.5, AKo",
                                "call": "66-JJ, ATs-AQs, KTs+, QTs+, JTs, T9s, 98s, AQo"},
                    "note": N_("Out of position: fold more than from the BTN.")},
    "utg_vs_3b": {"title": N_("UTG open, facing a 3-bet"), "group": N_("Facing a 3-bet"), "position": "UTG",
                  "actions": {"4bet": "KK+, AKs, AKo:0.5", "call": "88-QQ, AQs, AJs:0.5, KQs, AKo:0.5"},
                  "note": N_("The UTG range is strong: continue often, but 4-bet mostly for value.")},
}


def spot_grid(spot_id: str) -> dict:
    """13×13 grid: for each hand, the frequency of each action."""
    spot = SPOTS[spot_id]
    ranges = {action: parse_range(text) for action, text in spot["actions"].items()}
    cells = {}
    for cls in all_classes():
        freqs = {a: r[cls] for a, r in ranges.items() if cls in r}
        total = sum(freqs.values())
        if total > 1:  # hands listed in two actions: split between them
            freqs = {a: f / total for a, f in freqs.items()}
        if freqs:
            cells[cls] = freqs
    return {
        "id": spot_id, "title": _(spot["title"]), "position": spot["position"], "note": _(spot["note"]),
        "cells": cells,
        "percent": {a: round(range_percent(r), 1) for a, r in ranges.items()},
        "actions": [{"key": a, "label": _(ACTION_LABELS[a]), "color": ACTION_COLOR[a]} for a in spot["actions"]],
    }


def compare_rfi(spot_id: str, hero_cells: dict[str, dict]) -> dict:
    """Gaps between the hero's opens and the reference range (opening spots)."""
    grid = spot_grid(spot_id)
    too_loose, too_tight = [], []
    for cls in all_classes():
        ref = grid["cells"].get(cls, {}).get("raise", 0.0)
        h = hero_cells.get(cls)
        if not h or h["opp"] < 3:
            continue
        freq = h["rfi"] / h["opp"]
        gap = freq - ref
        item = {"hand": cls, "hero": round(100 * freq), "ref": round(100 * ref), "sample": h["opp"]}
        if gap >= 0.35:
            too_loose.append(item)
        elif gap <= -0.35:
            too_tight.append(item)
    key = lambda i: -abs(i["hero"] - i["ref"]) * min(i["sample"], 30)
    return {"too_loose": sorted(too_loose, key=key)[:25], "too_tight": sorted(too_tight, key=key)[:25]}


# --------------------------------------------------------------------------
# Postflop: board texture and guidelines
# --------------------------------------------------------------------------

def board_texture(cards: list[str]) -> dict:
    """Classifies a flop (3 cards): height, pair, suits, connectedness."""
    if len(cards) < 3:
        raise ValueError(_("at least 3 cards are needed (the flop)"))
    flop = cards[:3]
    ranks = sorted((_R[c[0].upper()] for c in flop))  # 0 = As
    suits = [c[1].lower() for c in flop]
    values = sorted((14 - r for r in ranks), reverse=True)  # As = 14
    paired = len(set(ranks)) < 3
    suited = len(set(suits))
    span = values[0] - values[-1]
    connected = not paired and span <= 4
    # Ace with two small cards (A-2-3, A-4-5...): a "high" board but with wheel draws
    wheel = not paired and values[0] == 14 and values[1] <= 5
    high = values[0]
    tags = []
    if paired:
        kind = "paired"
    elif suited == 1:
        kind = "monotone"
    elif high >= 13 and not connected:
        kind = "high dry"  # A or K high, few draws
    elif high <= 9 and connected:
        kind = "low connected"
    elif connected:
        kind = "high connected"
    else:
        kind = "medium dry"
    if suited == 2:
        tags.append("flush draw possible")
    if connected:
        tags.append("straight draws")
    elif wheel:
        tags.append("straight draws (wheel)")
    return {"kind": kind, "tags": tags, "high": high, "paired": paired, "suits": suited,
            "connected": connected, "flop": flop}


# Texture names (internal keys, translated on display)
TEXTURE_LABELS = {"high dry": N_("high dry"), "medium dry": N_("medium dry"), "high connected": N_("high connected"),
                  "low connected": N_("low connected"), "paired": N_("paired"), "monotone": N_("monotone")}
TAG_LABELS = {"flush draw possible": N_("flush draw possible"), "straight draws": N_("straight draws"),
              "straight draws (wheel)": N_("straight draws (wheel)")}

# Simplified guidelines, by texture, for the preflop aggressor in a single-raised pot
CBET_GUIDE = {
    "high dry": {"ip": (75, "25-33 %"), "oop": (55, "33 %"),
                 "why": N_("The raiser has many more strong hands (aces, kings): bet often and small.")},
    "medium dry": {"ip": (60, "33 %"), "oop": (40, "33-50 %"),
                   "why": N_("Smaller advantage: medium bet with pairs, draws and a few bluffs.")},
    "high connected": {"ip": (50, "50-66 %"), "oop": (35, "50-66 %"),
                       "why": N_("Many draws on both sides: bet less often, but bigger.")},
    "low connected": {"ip": (40, "66-75 %"), "oop": (25, "66 %"),
                      "why": N_("Board that favours the defender: check often, bet big with value and draws.")},
    "paired": {"ip": (70, "25-33 %"), "oop": (50, "33 %"),
               "why": N_("Few combinations hit: very frequent small bet.")},
    "monotone": {"ip": (45, "25-33 %"), "oop": (30, "33 %"),
                 "why": N_("A flush is already possible: small bets, check many medium pairs.")},
}

GENERAL_RULES = [
    {"theme": N_("3-bet pot"), "rule": N_("Stronger ranges and a bigger pot: frequent and smaller c-bet (20-33 %).")},
    {"theme": N_("Turn"), "rule": N_("Keep firing (2nd barrel) when the card favours your range (high card, flush "
                                     "card for you); size 50-75 %. Check medium hands.")},
    {"theme": N_("River"), "rule": N_("Polarised play: bets of 66-125 % with very strong hands and selected bluffs "
                                      "(missed draws with blockers); check medium hands.")},
    {"theme": N_("Defending against a c-bet"), "rule": N_("Defend (call or raise) at least 1 − bet/(pot + bet): "
                                                          "75 % vs 33 % pot, 67 % vs 50 %, 57 % vs 75 %.")},
    {"theme": N_("Check-raise"), "rule": N_("Mostly on low connected boards, with two pairs, sets "
                                            "and big draws: about 10-15 % of the time, to 3 times the bet.")},
    {"theme": N_("Overbet"), "rule": N_("For spots where your range has the nuts and the opponent's does not "
                                        "(turn or river), with a very polarised range.")},
]


def mdf(bet_fraction: float) -> float:
    """Minimum defence frequency against a bet of `bet_fraction` of the pot."""
    return 1 - bet_fraction / (1 + bet_fraction)


def postflop_advice(cards: list[str]) -> dict:
    tex = board_texture(cards)
    guide = CBET_GUIDE[tex["kind"]]
    return {
        "texture": {**tex, "kind_label": _(TEXTURE_LABELS[tex["kind"]]),
                    "tag_labels": [_(TAG_LABELS[t]) for t in tex["tags"]]},
        "cbet": [
            {"spot": _("Preflop raiser, in position (e.g. BTN vs BB)"), "frequency": guide["ip"][0],
             "sizing": guide["ip"][1]},
            {"spot": _("Preflop raiser, out of position (e.g. UTG vs BTN)"), "frequency": guide["oop"][0],
             "sizing": guide["oop"][1]},
        ],
        "why": _(guide["why"]),
        "defense": [{"bet": _("{percent} % of the pot", percent=p), "mdf": round(100 * mdf(p / 100))} for p in (25, 33, 50, 75, 100, 150)],
        "rules": [{"theme": _(r["theme"]), "rule": _(r["rule"])} for r in GENERAL_RULES],
    }
