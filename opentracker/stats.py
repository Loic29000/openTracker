"""PokerTracker 4 style statistics.

For every hand and every player we produce *counters* (opportunities and
occurrences). The displayed stats are ratios of counter sums over all the
stored hands.
"""

from __future__ import annotations

from dataclasses import dataclass

from opentracker.i18n import N_, _
from opentracker.parser import Hand

# Integer counters stored per (hand, player)
INT_COUNTERS = [
    "hands",
    "vpip",
    "pfr",
    "opp_unopened", "did_rfi", "did_limp",
    "opp_3bet", "did_3bet", "did_cold_call",
    "opp_squeeze", "did_squeeze",
    "opp_f3bet", "fold_3bet", "call_3bet",
    "opp_4bet", "did_4bet",
    "opp_steal", "did_steal",
    "opp_fsteal", "fold_steal", "threebet_steal",
    "opp_cbet_f", "did_cbet_f",
    "opp_fcbet_f", "fold_cbet_f", "raise_cbet_f",
    "opp_cbet_t", "did_cbet_t",
    "opp_fcbet_t", "fold_cbet_t",
    "opp_donk_f", "did_donk_f",
    "opp_xr_f", "did_xr_f",
    "post_br", "post_calls", "post_folds",
    "saw_flop", "wtsd", "wsd", "wwsf",
    # By street (f = flop, t = turn, r = river): betting when nobody has bet,
    # and reaction to a bet
    *(f"{k}_{s}" for s in "ftr" for k in ("opp_bet", "did_bet", "opp_vs_bet", "fold_vs_bet",
                                           "call_vs_bet", "raise_vs_bet")),
    # Bet size (as a share of the pot): reaction to a small / medium / big bet
    "opp_vs_small", "fold_vs_small", "opp_vs_med", "fold_vs_med", "opp_vs_big", "fold_vs_big",
    "n_bets", "n_overbets",
]
FLOAT_COUNTERS = ["net", "net_bb"]
SMALL_BET = 0.5  # less than half the pot
BIG_BET = 1.0  # more than the pot: overbet
ALL_COUNTERS = INT_COUNTERS + FLOAT_COUNTERS


@dataclass(frozen=True)
class StatDef:
    key: str
    label: str
    num: str
    den: str
    kind: str = "pct"  # pct | ratio | count | bb100
    description: str = ""


# Same stats as the default PokerTracker 4 HUD (+ the most common popup stats).
# Labels and descriptions are English source strings, translated on display with _().
STAT_DEFS: list[StatDef] = [
    StatDef("hands", N_("Hands"), "hands", "", "count", N_("Number of hands")),
    StatDef("vpip", "VPIP", "vpip", "hands", "pct", N_("Voluntarily puts money in the pot preflop")),
    StatDef("pfr", "PFR", "pfr", "hands", "pct", N_("Preflop raise")),
    StatDef("3bet", "3Bet", "did_3bet", "opp_3bet", "pct", N_("Preflop 3-bet")),
    StatDef("f3bet", "F3B", "fold_3bet", "opp_f3bet", "pct", N_("Folds to a 3-bet after opening")),
    StatDef("4bet", "4Bet", "did_4bet", "opp_4bet", "pct", N_("Preflop 4-bet")),
    StatDef("rfi", "RFI", "did_rfi", "opp_unopened", "pct", N_("Raise first in")),
    StatDef("limp", "Limp", "did_limp", "opp_unopened", "pct", N_("Open limp")),
    StatDef("cc", "CC", "did_cold_call", "opp_3bet", "pct", N_("Cold calls a raise")),
    StatDef("sqz", "Sqz", "did_squeeze", "opp_squeeze", "pct", N_("Squeeze")),
    StatDef("steal", "ATS", "did_steal", "opp_steal", "pct", N_("Steal attempt (CO/BTN/SB)")),
    StatDef("fsteal", "FvS", "fold_steal", "opp_fsteal", "pct", N_("Folds in the blinds to a steal")),
    StatDef("3bsteal", "3BvS", "threebet_steal", "opp_fsteal", "pct", N_("3-bets in the blinds against a steal")),
    StatDef("cbet", "CB", "did_cbet_f", "opp_cbet_f", "pct", N_("Flop continuation bet")),
    StatDef("fcbet", "FCB", "fold_cbet_f", "opp_fcbet_f", "pct", N_("Folds to a flop c-bet")),
    StatDef("rcbet", "RCB", "raise_cbet_f", "opp_fcbet_f", "pct", N_("Raises a flop c-bet")),
    StatDef("cbet_t", "CB T", "did_cbet_t", "opp_cbet_t", "pct", N_("Turn continuation bet")),
    StatDef("fcbet_t", "FCB T", "fold_cbet_t", "opp_fcbet_t", "pct", N_("Folds to a turn c-bet")),
    StatDef("donk", "Donk", "did_donk_f", "opp_donk_f", "pct", N_("Flop donk bet")),
    StatDef("xr", "XR", "did_xr_f", "opp_xr_f", "pct", N_("Flop check-raise")),
    StatDef("af", "AF", "post_br", "post_calls", "ratio", N_("Postflop aggression factor (bets+raises)/calls")),
    StatDef("afq", "AFq", "post_br", "post_br+post_calls+post_folds", "pct", N_("Postflop aggression frequency")),
    StatDef("wtsd", "WTSD", "wtsd", "saw_flop", "pct", N_("Goes to showdown after seeing the flop")),
    StatDef("wsd", "W$SD", "wsd", "wtsd", "pct", N_("Wins at showdown")),
    StatDef("wwsf", "WWSF", "wwsf", "saw_flop", "pct", N_("Wins the hand after seeing the flop")),
    StatDef("bet_f", N_("Bet F"), "did_bet_f", "opp_bet_f", "pct", N_("Bets the flop when nobody has bet yet")),
    StatDef("bet_t", N_("Bet T"), "did_bet_t", "opp_bet_t", "pct", N_("Bets the turn when nobody has bet yet")),
    StatDef("bet_r", N_("Bet R"), "did_bet_r", "opp_bet_r", "pct", N_("Bets the river when nobody has bet yet")),
    StatDef("fvb_f", N_("FvB F"), "fold_vs_bet_f", "opp_vs_bet_f", "pct", N_("Folds to a flop bet")),
    StatDef("fvb_t", N_("FvB T"), "fold_vs_bet_t", "opp_vs_bet_t", "pct", N_("Folds to a turn bet")),
    StatDef("fvb_r", N_("FvB R"), "fold_vs_bet_r", "opp_vs_bet_r", "pct", N_("Folds to a river bet")),
    StatDef("rvb_f", N_("RvB F"), "raise_vs_bet_f", "opp_vs_bet_f", "pct", N_("Raises a flop bet")),
    StatDef("rvb_t", N_("RvB T"), "raise_vs_bet_t", "opp_vs_bet_t", "pct", N_("Raises a turn bet")),
    StatDef("rvb_r", N_("RvB R"), "raise_vs_bet_r", "opp_vs_bet_r", "pct", N_("Raises a river bet")),
    StatDef("fv_small", N_("Fv small"), "fold_vs_small", "opp_vs_small", "pct",
            N_("Folds to a small bet (less than half pot)")),
    StatDef("fv_med", N_("Fv medium"), "fold_vs_med", "opp_vs_med", "pct",
            N_("Folds to a bet of half pot to pot")),
    StatDef("fv_big", N_("Fv overbet"), "fold_vs_big", "opp_vs_big", "pct", N_("Folds to a bet bigger than the pot")),
    StatDef("overbet", "Overbet", "n_overbets", "n_bets", "pct", N_("Share of postflop bets bigger than the pot")),
    StatDef("bb100", "BB/100", "net_bb", "hands", "bb100", N_("Winnings in big blinds per 100 hands")),
    StatDef("net", N_("Won"), "net", "", "money", N_("Net winnings")),
]
STAT_BY_KEY = {s.key: s for s in STAT_DEFS}


@dataclass
class StatValue:
    value: float | None
    num: float
    den: float

    def format(self, kind: str) -> str:
        if kind == "count":
            return str(int(self.num))
        if kind == "money":
            return f"{self.num:+.2f}"
        if self.value is None:
            return "∞" if kind == "ratio" and self.num > 0 else "-"
        if kind == "ratio":
            return f"{self.value:.1f}"
        return f"{self.value:.0f}"


BUILTIN_KEYS = frozenset(STAT_BY_KEY)
_KNOWN_COUNTERS = frozenset(ALL_COUNTERS)
CUSTOM_KEYS: set[str] = set()


def _value(expr: str, totals: dict[str, float]) -> float:
    if expr in totals or expr in _KNOWN_COUNTERS:  # common case: a single counter
        return totals.get(expr, 0.0)
    from opentracker.formulas import evaluate
    return evaluate(expr, totals, _KNOWN_COUNTERS)


def make_custom_stat(spec: dict) -> StatDef:
    """Validates and creates a custom stat: {key, label, num, den, kind, description}."""
    import re
    from opentracker.formulas import FormulaError, compile_formula
    key = str(spec.get("key", "")).strip()
    if not re.fullmatch(r"[a-z][a-z0-9_]{0,23}", key):
        raise FormulaError(_("invalid key: lowercase letters, digits and _ (24 characters at most)"))
    if key in BUILTIN_KEYS:
        raise FormulaError(_("the key \"{key}\" is already a built-in stat", key=key))
    kind = spec.get("kind", "pct")
    if kind not in ("pct", "ratio", "count"):
        raise FormulaError(_("invalid type (pct, ratio or count)"))
    num, den = str(spec.get("num", "")).strip(), str(spec.get("den", "") or "").strip()
    compile_formula(num, _KNOWN_COUNTERS)
    if den:
        compile_formula(den, _KNOWN_COUNTERS)
    elif kind != "count":
        raise FormulaError(_("a percentage or a ratio needs a denominator"))
    label = str(spec.get("label") or key)[:12]
    return StatDef(key, label, num, den, kind, str(spec.get("description", ""))[:200])


def set_custom_stats(specs: list[dict]) -> list[str]:
    """Replaces the active custom stats. Returns the errors (skipped stats)."""
    errors = []
    for key in list(CUSTOM_KEYS):
        STAT_BY_KEY.pop(key, None)
    STAT_DEFS[:] = [s for s in STAT_DEFS if s.key not in CUSTOM_KEYS]
    CUSTOM_KEYS.clear()
    for spec in specs or []:
        try:
            sd = make_custom_stat(spec)
        except ValueError as exc:
            errors.append(f"{spec.get('key', '?')} : {exc}")
            continue
        STAT_DEFS.append(sd)
        STAT_BY_KEY[sd.key] = sd
        CUSTOM_KEYS.add(sd.key)
    return errors


def compute_stat(totals: dict[str, float], stat: StatDef) -> StatValue:
    try:
        num = _value(stat.num, totals)
        den = _value(stat.den, totals) if stat.den else 0.0
    except ValueError:
        return StatValue(None, 0.0, 0.0)
    if stat.kind in ("count", "money"):
        return StatValue(num, num, den)
    if not den:
        return StatValue(None, num, den)
    if stat.kind == "ratio":
        return StatValue(num / den, num, den)
    return StatValue(100.0 * num / den, num, den)


def compute_all(totals: dict[str, float]) -> dict[str, StatValue]:
    return {s.key: compute_stat(totals, s) for s in STAT_DEFS}


# --------------------------------------------------------------------------
# Positions
# --------------------------------------------------------------------------

def positions(hand: Hand) -> dict[str, str]:
    """Assigns BTN/SB/BB/CO/HJ/... to the players of the hand."""
    players = hand.players
    result: dict[str, str] = {}
    if not players:
        return result
    sb = next((a.player for a in hand.actions if a.kind == "post_sb"), None)
    bb = next((a.player for a in hand.actions if a.kind == "post_bb"), None)

    seat_order = sorted((hand.seat_of(p) or 0, p) for p in players)
    ordered = [p for _seat, p in seat_order]
    btn = None
    if hand.button_seat is not None:
        # the button, or the first active player before it (dead button)
        before = [p for s, p in seat_order if s <= hand.button_seat]
        btn = before[-1] if before else ordered[-1]

    if len(players) == 2:
        if btn:
            result[btn] = "BTN"
        for p in players:
            if p != btn:
                result[p] = "BB"
        if sb and sb not in result:
            result[sb] = "SB"
        return result

    if sb:
        result[sb] = "SB"
    if bb:
        result[bb] = "BB"
    if btn and btn not in result:
        result[btn] = "BTN"
    if btn:
        i = ordered.index(btn)
        rotated = ordered[i + 1:] + ordered[: i + 1]  # starts after the button
    else:
        rotated = ordered
    middle = [p for p in rotated if p not in result]
    labels = ["CO", "HJ", "LJ", "MP", "UTG+2", "UTG+1"]
    for idx, p in enumerate(reversed(middle)):
        result[p] = labels[idx] if idx < len(labels) else "UTG"
    if middle and len(middle) > 1:
        result[middle[0]] = "UTG"
    return result


STEAL_POSITIONS = {"CO", "BTN", "SB"}


# --------------------------------------------------------------------------
# Counters per hand
# --------------------------------------------------------------------------

def hand_counters(hand: Hand) -> dict[str, dict[str, float]]:
    players = hand.players
    c: dict[str, dict[str, float]] = {p: {k: 0 for k in ALL_COUNTERS} for p in players}
    if not players:
        return c
    pos = positions(hand)
    for p in players:
        c[p]["hands"] = 1

    pfa = _preflop(hand, c, pos)
    folded_pre = {a.player for a in hand.actions if a.street == "preflop" and a.kind == "fold"}
    flop_players = [p for p in players if p not in folded_pre] if len(hand.board) >= 3 else []
    for p in flop_players:
        c[p]["saw_flop"] = 1

    _postflop(hand, c, pfa, flop_players)
    _street_bets(hand, c)

    folded = {a.player for a in hand.actions if a.kind == "fold"}
    remaining = [p for p in players if p not in folded]
    showdown = len(remaining) >= 2
    for p in players:
        won = hand.collected.get(p, 0.0) > 0
        if showdown and p in remaining and c[p]["saw_flop"]:
            c[p]["wtsd"] = 1
            if won:
                c[p]["wsd"] = 1
        if c[p]["saw_flop"] and won:
            c[p]["wwsf"] = 1

    for p, net in _net_results(hand).items():
        c[p]["net"] = round(net, 4)
        c[p]["net_bb"] = round(net / hand.bb, 4) if hand.bb else 0.0
    return c


def _street_bets(hand: Hand, c) -> None:
    """Counters by street and by bet size (as a share of the pot)."""
    pot = hand.added_money
    for street in ("preflop", "flop", "turn", "river"):
        put: dict[str, float] = {}
        bet_size: float | None = None  # size (share of the pot) of the bet being faced
        bet_made = False
        seen_bet_opp: set[str] = set()
        faced: set[str] = set()
        suffix = {"flop": "f", "turn": "t", "river": "r"}.get(street)
        for a in hand.actions:
            if a.street != street:
                continue
            p = a.player
            before = put.get(p, 0.0)
            if a.kind == "raise":
                amount = max(a.to - before, 0.0)
            elif a.kind in ("call", "bet", "post_sb", "post_bb", "post_other", "post_ante", "post_dead"):
                amount = a.amount
            else:
                amount = 0.0
            if suffix and p in c and not a.is_post:
                if not bet_made and p not in seen_bet_opp:
                    seen_bet_opp.add(p)
                    c[p][f"opp_bet_{suffix}"] = 1
                    if a.kind == "bet":
                        c[p][f"did_bet_{suffix}"] = 1
                elif bet_made and p not in faced:
                    faced.add(p)
                    c[p][f"opp_vs_bet_{suffix}"] = 1
                    key = {"fold": "fold_vs_bet", "call": "call_vs_bet", "raise": "raise_vs_bet"}.get(a.kind)
                    if key:
                        c[p][f"{key}_{suffix}"] = 1
                    if bet_size is not None:
                        bucket = "small" if bet_size < SMALL_BET else "big" if bet_size > BIG_BET else "med"
                        c[p][f"opp_vs_{bucket}"] += 1
                        if a.kind == "fold":
                            c[p][f"fold_vs_{bucket}"] += 1
                if a.kind in ("bet", "raise"):
                    pot_before = pot + sum(put.values())
                    # size = what is added beyond the amount to call, relative to the pot after calling
                    to_call = max(put.values(), default=0.0) - before
                    size_amount = amount - max(to_call, 0.0)
                    base = pot_before + max(to_call, 0.0)
                    bet_size = size_amount / base if base > 0 else None
                    if a.kind == "bet":
                        c[p]["n_bets"] += 1
                        if bet_size is not None and bet_size > BIG_BET:
                            c[p]["n_overbets"] += 1
            if a.kind not in ("post_ante", "post_dead"):
                put[p] = before + amount
            else:
                pot += amount
            if a.kind in ("bet", "raise"):
                bet_made = True
        pot += sum(put.values())


def _preflop(hand: Hand, c, pos) -> str | None:
    raisers: list[str] = []
    callers_since_raise: list[str] = []
    limpers: list[str] = []
    acted: set[str] = set()
    steal_attempt = False  # last raise = a steal from CO/BTN/SB with no caller
    flags: dict[str, set[str]] = {p: set() for p in c}

    def once(p: str, key: str):
        if key not in flags[p]:
            flags[p].add(key)
            c[p][key] = 1

    for a in hand.actions:
        if a.street != "preflop" or a.is_post:
            continue
        p = a.player
        if p not in c:
            continue
        rc = len(raisers)
        first_action = p not in acted
        acted.add(p)

        if rc == 0 and not limpers and first_action:
            once(p, "opp_unopened")
            if pos.get(p) in STEAL_POSITIONS:
                once(p, "opp_steal")
                if a.kind == "raise":
                    once(p, "did_steal")
            if a.kind == "raise":
                once(p, "did_rfi")
            elif a.kind == "call":
                once(p, "did_limp")
        elif rc == 0 and a.kind == "call" and first_action:
            once(p, "did_limp")

        if rc == 1 and p != raisers[0] and p not in raisers:
            if "opp_3bet" not in flags[p]:
                once(p, "opp_3bet")
                if a.kind == "raise":
                    once(p, "did_3bet")
                elif a.kind == "call" and p not in limpers:
                    once(p, "did_cold_call")
            if callers_since_raise and "opp_squeeze" not in flags[p] and p not in callers_since_raise:
                once(p, "opp_squeeze")
                if a.kind == "raise":
                    once(p, "did_squeeze")
            if steal_attempt and pos.get(p) in ("SB", "BB") and "opp_fsteal" not in flags[p]:
                once(p, "opp_fsteal")
                if a.kind == "fold":
                    once(p, "fold_steal")
                elif a.kind == "raise":
                    once(p, "threebet_steal")

        if rc == 2 and "opp_4bet" not in flags[p] and raisers[-1] != p:
            once(p, "opp_4bet")
            if a.kind == "raise":
                once(p, "did_4bet")
            if p == raisers[0]:
                once(p, "opp_f3bet")
                if a.kind == "fold":
                    once(p, "fold_3bet")
                elif a.kind == "call":
                    once(p, "call_3bet")

        if a.kind in ("call", "raise", "bet"):
            c[p]["vpip"] = 1
        if a.kind in ("raise", "bet"):
            c[p]["pfr"] = 1
            steal_attempt = (rc == 0 and not limpers and pos.get(p) in STEAL_POSITIONS)
            raisers.append(p)
            callers_since_raise = []
        elif a.kind == "call":
            if rc == 0:
                limpers.append(p)
            else:
                callers_since_raise.append(p)
                steal_attempt = False
    return raisers[-1] if raisers else None


def _postflop(hand: Hand, c, pfa: str | None, flop_players: list[str]) -> str | None:
    cbet_flop = False
    for street in ("flop", "turn", "river"):
        actions = [a for a in hand.actions if a.street == street and not a.is_post and a.player in c]
        bet_made = False
        cbet_active = False
        pfa_acted = False
        checked: set[str] = set()
        faced_cbet: set[str] = set()
        xr_opp: set[str] = set()
        cbet_this_street = False
        for a in actions:
            p = a.player
            # agression
            if a.kind in ("bet", "raise"):
                c[p]["post_br"] += 1
            elif a.kind == "call":
                c[p]["post_calls"] += 1
            elif a.kind == "fold":
                c[p]["post_folds"] += 1

            if street == "flop":
                if pfa and p == pfa and not pfa_acted:
                    pfa_acted = True
                    if not bet_made:
                        c[p]["opp_cbet_f"] = 1
                        if a.kind == "bet":
                            c[p]["did_cbet_f"] = 1
                            cbet_active = True
                            cbet_this_street = True
                elif pfa and p != pfa and not pfa_acted and not bet_made and pfa in flop_players:
                    if not c[p]["opp_donk_f"]:
                        c[p]["opp_donk_f"] = 1
                        if a.kind == "bet":
                            c[p]["did_donk_f"] = 1
                elif cbet_active and p != pfa and p not in faced_cbet:
                    faced_cbet.add(p)
                    c[p]["opp_fcbet_f"] = 1
                    if a.kind == "fold":
                        c[p]["fold_cbet_f"] = 1
                    elif a.kind == "raise":
                        c[p]["raise_cbet_f"] = 1
                # check-raise
                if p in checked and bet_made and p not in xr_opp:
                    xr_opp.add(p)
                    c[p]["opp_xr_f"] = 1
                    if a.kind == "raise":
                        c[p]["did_xr_f"] = 1

            elif street == "turn" and cbet_flop:
                if p == pfa and not pfa_acted:
                    pfa_acted = True
                    if not bet_made:
                        c[p]["opp_cbet_t"] = 1
                        if a.kind == "bet":
                            c[p]["did_cbet_t"] = 1
                            cbet_active = True
                elif cbet_active and p != pfa and p not in faced_cbet:
                    faced_cbet.add(p)
                    c[p]["opp_fcbet_t"] = 1
                    if a.kind == "fold":
                        c[p]["fold_cbet_t"] = 1

            if a.kind == "check":
                checked.add(p)
            if a.kind in ("bet", "raise"):
                if a.kind == "raise":
                    cbet_active = False
                bet_made = True
        if street == "flop":
            cbet_flop = cbet_this_street
    return pfa if cbet_flop else None


def invested(hand: Hand, until_street: str | None = None) -> dict[str, float]:
    """Money put in the pot by each player (up to the end of `until_street` included)."""
    out: dict[str, float] = {p: 0.0 for p in hand.players}
    for street in ("preflop", "flop", "turn", "river"):
        street_put: dict[str, float] = {}
        for a in hand.actions:
            if a.street != street or a.player not in out:
                continue
            if a.kind in ("post_ante", "post_dead"):
                out[a.player] += a.amount
            elif a.kind in ("post_sb", "post_bb", "post_other", "call", "bet"):
                street_put[a.player] = street_put.get(a.player, 0.0) + a.amount
            elif a.kind == "raise":
                street_put[a.player] = max(street_put.get(a.player, 0.0), a.to)
        for p, v in street_put.items():
            out[p] += v
        if street == until_street:
            break
    return out


def _net_results(hand: Hand) -> dict[str, float]:
    """Net result of each player: collected + returned bets - invested."""
    invested_: dict[str, float] = {p: 0.0 for p in hand.players}
    for street in ("preflop", "flop", "turn", "river"):
        street_put: dict[str, float] = {}
        for a in hand.actions:
            if a.street != street or a.player not in invested_:
                continue
            if a.kind in ("post_ante", "post_dead"):
                invested_[a.player] += a.amount
            elif a.kind in ("post_sb", "post_bb", "post_other", "call", "bet"):
                street_put[a.player] = street_put.get(a.player, 0.0) + a.amount
            elif a.kind == "raise":
                street_put[a.player] = max(street_put.get(a.player, 0.0), a.to)
        for p, v in street_put.items():
            invested_[p] += v

    # Winamax writes no "Uncalled bet" line: the uncalled bet is included in
    # "collected" (checked on real hands, with and without rake). So only
    # what an "Uncalled bet" line announces is refunded.
    refund = hand.uncalled
    return {
        p: hand.collected.get(p, 0.0) + refund.get(p, 0.0) - invested_[p]
        for p in invested_
    }
