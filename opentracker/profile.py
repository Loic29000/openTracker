"""Automatic player profiles (fish, nit, TAG, LAG, maniac).

Computed only from past stats (VPIP, PFR, AF, number of hands): a
descriptive label, not playing advice.
"""

from __future__ import annotations

from dataclasses import dataclass

from opentracker.i18n import N_, _
from opentracker.stats import compute_all

# Default badge colours (can be changed with the "profiles" config key)
DEFAULT_PROFILES = {
    "maniac": [N_("Maniac"), "#bf5af2"],
    "lag": ["LAG", "#ff9f0a"],
    "fish": ["Fish", "#ff453a"],
    "nit": ["Nit", "#8e8e93"],
    "tag": ["TAG", "#0a84ff"],
}


@dataclass(frozen=True)
class Profile:
    key: str
    label: str
    color: str


def classify_values(vpip: float, pfr: float, af: float | None) -> str:
    """Simple rules for 6-max cash games (percentages, AF as a ratio)."""
    ratio = pfr / vpip if vpip else 0.0
    if vpip >= 45 and pfr >= 30 or vpip >= 35 and pfr >= 25 and af is not None and af >= 5:
        return "maniac"
    if vpip >= 28 and pfr >= 20 and ratio >= 0.6:
        return "lag"
    if vpip >= 28 and ratio < 0.6 or vpip >= 40:
        return "fish"
    if vpip < 15:
        return "nit"
    if ratio < 0.5:
        # 15-28 % VPIP but very few raises: passive. Fairly loose means a fish;
        # rather tight, a nit.
        return "fish" if vpip >= 22 else "nit"
    return "tag"


def classify(totals: dict[str, float], cfg: dict) -> Profile | None:
    """The player's profile, or None if the sample is too small."""
    hands = totals.get("hands", 0)
    if hands < cfg.get("profile_min_hands", 50):
        return None
    stats = compute_all(totals)
    vpip = stats["vpip"].value or 0.0
    pfr = stats["pfr"].value or 0.0
    af = stats["af"].value if stats["af"].den else None
    key = classify_values(vpip, pfr, af)
    custom = cfg.get("profiles") or {}
    label, color = custom.get(key) or (key == "maniac" and custom.get("maniaque")) or DEFAULT_PROFILES[key]
    return Profile(key, _(label), color)
