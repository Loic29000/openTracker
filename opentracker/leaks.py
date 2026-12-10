"""Leak detection: compares the hero's stats with 6-max cash-game reference
ranges and produces prioritised alerts.

Analyses the history after the fact (away from play): no recommendation is
made during a hand.
"""

from __future__ import annotations

from dataclasses import dataclass

from opentracker.i18n import N_, _
from opentracker.stats import STAT_BY_KEY, compute_all


@dataclass(frozen=True)
class Reference:
    stat: str
    low: float
    high: float
    weight: float  # weight of the stat when ranking alerts
    position: str | None = None  # None = all positions
    min_sample: int = 50  # minimum opportunities to judge


# Indicative ranges for 6-max cash games at micro/low stakes.
REFERENCES: list[Reference] = [
    Reference("vpip", 21, 28, 2.0, min_sample=200),
    Reference("pfr", 17, 23, 2.0, min_sample=200),
    Reference("3bet", 6, 10, 2.0),
    Reference("f3bet", 45, 55, 3.0),
    Reference("4bet", 3, 8, 1.0),
    Reference("limp", 0, 3, 1.5),
    Reference("cc", 4, 10, 1.0),
    Reference("steal", 35, 45, 1.5),
    Reference("fsteal", 30, 45, 3.0, position="BB"),
    Reference("fsteal", 65, 80, 1.5, position="SB"),
    Reference("rfi", 13, 18, 1.5, position="UTG"),
    Reference("rfi", 17, 23, 1.5, position="HJ"),
    Reference("rfi", 25, 32, 2.0, position="CO"),
    Reference("rfi", 40, 52, 2.5, position="BTN"),
    Reference("rfi", 30, 45, 1.5, position="SB"),
    Reference("cbet", 50, 65, 2.0),
    Reference("fcbet", 40, 55, 2.0),
    Reference("cbet_t", 45, 60, 1.0),
    Reference("af", 2.0, 3.5, 1.5, min_sample=100),
    Reference("wtsd", 25, 31, 1.5, min_sample=200),
    Reference("wsd", 50, 57, 1.5, min_sample=100),
    Reference("wwsf", 45, 52, 1.5, min_sample=200),
]

_NAMES = {
    "vpip": "VPIP", "pfr": "PFR", "3bet": "3-bet", "f3bet": N_("fold to 3-bet"), "4bet": "4-bet",
    "limp": "open limp", "cc": "cold call", "steal": N_("steal attempt"), "fsteal": N_("fold to steal"),
    "rfi": N_("open raise (RFI)"), "cbet": N_("flop c-bet"), "fcbet": N_("fold to flop c-bet"),
    "cbet_t": N_("turn c-bet"), "af": N_("aggression factor"), "wtsd": N_("WTSD (went to showdown)"),
    "wsd": N_("W$SD (won at showdown)"), "wwsf": N_("WWSF (won when saw flop)"),
}


@dataclass
class Leak:
    ref: Reference
    value: float
    sample: int
    score: float

    @property
    def direction(self) -> str:
        return N_("too high") if self.value > self.ref.high else N_("too low")

    @property
    def severity(self) -> str:
        return N_("high") if self.score >= 3 else N_("medium") if self.score >= 1.5 else N_("low")

    @property
    def message(self) -> str:
        name = _(_NAMES.get(self.ref.stat, self.ref.stat))
        fmt = (lambda v: f"{v:.2f}") if STAT_BY_KEY[self.ref.stat].kind == "ratio" else (lambda v: f"{v:.0f} %")
        rng = f"{fmt(self.ref.low)}–{fmt(self.ref.high)}".replace(" %–", "–")
        values = {"stat": f"{name[0].upper()}{name[1:]}", "position": self.ref.position, "value": fmt(self.value),
                  "range": rng, "sample": self.sample}
        if self.ref.position:
            return (_("{stat} at {position} too high: {value} vs {range} ({sample} spots)", **values)
                    if self.direction == "too high" else
                    _("{stat} at {position} too low: {value} vs {range} ({sample} spots)", **values))
        return (_("{stat} too high: {value} vs {range} ({sample} spots)", **values) if self.direction == "too high"
                else _("{stat} too low: {value} vs {range} ({sample} spots)", **values))


def find_leaks(totals: dict[str, float], by_position: dict[str, dict[str, float]] | None = None,
               references: list[Reference] | None = None) -> list[Leak]:
    """Alerts sorted from the most to the least important."""
    by_position = by_position or {}
    leaks: list[Leak] = []
    for ref in references or REFERENCES:
        source = by_position.get(ref.position) if ref.position else totals
        if not source:
            continue
        sv = compute_all(source)[ref.stat]
        sample = int(sv.den)
        if sv.value is None or sample < ref.min_sample:
            continue
        if ref.low <= sv.value <= ref.high:
            continue
        width = max(ref.high - ref.low, 1e-9)
        distance = (sv.value - ref.high) if sv.value > ref.high else (ref.low - sv.value)
        # the gap counts in range widths; large samples weigh a little more
        confidence = min(1.0, sample / (4 * ref.min_sample)) * 0.5 + 0.5
        leaks.append(Leak(ref, sv.value, sample, ref.weight * distance / width * confidence))
    return sorted(leaks, key=lambda leak: leak.score, reverse=True)
