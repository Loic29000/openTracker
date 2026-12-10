"""Automatic notes: short labels given to a player by rules you write over
their stats ("folds to 3-bets a lot", "rarely folds to a c-bet"...).

Like the HUD stats, they only describe what the player did in the hands
already imported. A rule matches once each of its conditions has a large
enough sample.
"""

from __future__ import annotations

import re

from opentracker.i18n import N_, _
from opentracker.stats import STAT_BY_KEY, compute_stat

OPS = (">", "<")
MAX_RULES = 40

DEFAULT_RULES: list[dict] = [
    {"id": "folds_3bet", "label": N_("Folds to 3-bets"), "color": "#30d158", "enabled": True, "min_sample": 15,
     "conditions": [{"stat": "f3bet", "op": ">", "value": 70}]},
    {"id": "never_folds_3bet", "label": N_("Rarely folds to 3-bets"), "color": "#ff453a", "enabled": True,
     "min_sample": 15, "conditions": [{"stat": "f3bet", "op": "<", "value": 35}]},
    {"id": "sticky_cbet", "label": N_("Rarely folds to c-bets"), "color": "#ff453a", "enabled": True,
     "min_sample": 20, "conditions": [{"stat": "fcbet", "op": "<", "value": 30}]},
    {"id": "folds_cbet", "label": N_("Folds to c-bets"), "color": "#30d158", "enabled": True, "min_sample": 20,
     "conditions": [{"stat": "fcbet", "op": ">", "value": 65}]},
    {"id": "limper", "label": N_("Open-limps"), "color": "#ff9f0a", "enabled": True, "min_sample": 30,
     "conditions": [{"stat": "limp", "op": ">", "value": 15}]},
    {"id": "station", "label": N_("Calling station"), "color": "#ff9f0a", "enabled": True, "min_sample": 30,
     "conditions": [{"stat": "wtsd", "op": ">", "value": 35}, {"stat": "af", "op": "<", "value": 1.5}]},
    {"id": "overbettor", "label": N_("Overbets often"), "color": "#bf5af2", "enabled": True, "min_sample": 20,
     "conditions": [{"stat": "overbet", "op": ">", "value": 15}]},
    {"id": "river_folder", "label": N_("Folds a lot on the river"), "color": "#30d158", "enabled": True,
     "min_sample": 15, "conditions": [{"stat": "fvb_r", "op": ">", "value": 60}]},
    {"id": "check_raiser", "label": N_("Check-raises the flop often"), "color": "#bf5af2", "enabled": True,
     "min_sample": 20, "conditions": [{"stat": "xr", "op": ">", "value": 15}]},
]


def rules(cfg: dict) -> list[dict]:
    value = cfg.get("auto_notes")
    return DEFAULT_RULES if value is None else value


def clean_rules(value) -> list[dict]:
    """Checks rules sent by the page or a shared HUD file."""
    if not isinstance(value, list):
        raise ValueError(_("the rules must be a list"))
    out, seen = [], set()
    for rule in value[:MAX_RULES]:
        if not isinstance(rule, dict):
            continue
        label = str(rule.get("label", "")).strip()[:28]
        if not label:
            raise ValueError(_("every rule needs a label"))
        rid = re.sub(r"[^a-z0-9_]", "_", str(rule.get("id") or label).lower())[:32] or "rule"
        while rid in seen:
            rid += "_"
        seen.add(rid)
        color = str(rule.get("color", "#ffd60a"))
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            color = "#ffd60a"
        conditions = []
        for c in rule.get("conditions") or []:
            stat, op = c.get("stat"), c.get("op")
            if stat not in STAT_BY_KEY or STAT_BY_KEY[stat].kind not in ("pct", "ratio") or op not in OPS:
                raise ValueError(_("invalid condition in \"{label}\"", label=label))
            try:
                number = float(c.get("value"))
            except (TypeError, ValueError):
                raise ValueError(_("invalid condition in \"{label}\"", label=label))
            conditions.append({"stat": stat, "op": op, "value": number})
        if not conditions:
            raise ValueError(_("\"{label}\" has no condition", label=label))
        try:
            min_sample = max(1, min(10000, int(rule.get("min_sample", 20))))
        except (TypeError, ValueError):
            min_sample = 20
        out.append({"id": rid, "label": label, "color": color, "enabled": bool(rule.get("enabled", True)),
                    "min_sample": min_sample, "conditions": conditions[:4]})
    return out


def matches(totals: dict[str, float], rule_list: list[dict]) -> list[dict]:
    """The rules a player matches: [{id, label, color}]. A condition needs at
    least `min_sample` opportunities (the denominator of its stat)."""
    out = []
    for rule in rule_list:
        if not rule.get("enabled", True):
            continue
        ok = True
        for c in rule["conditions"]:
            sd = STAT_BY_KEY.get(c["stat"])
            if sd is None:
                ok = False
                break
            sv = compute_stat(totals, sd)
            if sv.value is None or sv.den < rule.get("min_sample", 20):
                ok = False
                break
            if not (sv.value > c["value"] if c["op"] == ">" else sv.value < c["value"]):
                ok = False
                break
        if ok:
            out.append({"id": rule["id"], "label": _(rule["label"]), "color": rule["color"]})
    return out


def describe(rule: dict) -> str:
    """Readable form of a rule's conditions: "F3B > 70 and AF < 1.5"."""
    def label(stat: str) -> str:
        return _(STAT_BY_KEY[stat].label) if stat in STAT_BY_KEY else stat
    return f" {_('and')} ".join(f"{label(c['stat'])} {c['op']} {c['value']:g}" for c in rule["conditions"])
