"""You against the field: your frequencies next to those of the players you
actually meet, in the same hands.

Each stat is computed twice from the same hands: once for you, once for all
your opponents together. The biggest gaps form a review list. A gap is not a
mistake in itself (the field isn't a model to copy): it says where to look.
"""

from __future__ import annotations

import math

from opentracker.db import Database
from opentracker.i18n import _
from opentracker.stats import ALL_COUNTERS, STAT_BY_KEY, STAT_DEFS, compute_stat

MIN_SAMPLE = 20  # opportunities needed on your side before a stat is compared
PREFLOP = {"vpip", "pfr", "3bet", "f3bet", "4bet", "rfi", "limp", "cc", "sqz", "steal", "fsteal", "3bsteal"}


def _sums(db: Database, hero: str, group: str, bb: float = 0) -> dict[tuple[str, str], dict[str, float]]:
    """Counters summed per (side, group): side "hero" or "field"."""
    sums = ", ".join(f"SUM(ph.{k})" for k in ALL_COUNTERS)
    where, params = ["ph.hand_id IN (SELECT hand_id FROM player_hands WHERE player = ?)"], [hero, hero]
    if bb:
        where.append("ph.hand_id IN (SELECT hand_id FROM hands WHERE ABS(bb - ?) < 1e-6)")
        params.append(bb)
    rows = db.conn.execute(
        f"SELECT CASE WHEN ph.player = ? THEN 'hero' ELSE 'field' END side, {group}, {sums} "
        f"FROM player_hands ph WHERE {' AND '.join(where)} GROUP BY side, {group}", params).fetchall()
    return {(r[0], r[1] or ""): dict(zip(ALL_COUNTERS, (v or 0 for v in r[2:]))) for r in rows}


def _z(p1: float, n1: float, p2: float, n2: float) -> float:
    """Two-proportion z score (how unlikely the gap is to be noise)."""
    pooled = (p1 * n1 + p2 * n2) / (n1 + n2)
    var = pooled * (1 - pooled) * (1 / n1 + 1 / n2)
    return (p1 - p2) / math.sqrt(var) if var > 0 else 0.0


def _confidence(z: float) -> str:
    z = abs(z)
    return "strong" if z >= 3 else "moderate" if z >= 2 else "weak"


def compare(db: Database, hero: str, bb: float = 0, min_sample: int = MIN_SAMPLE) -> dict:
    """The gaps between you and the field, overall and by position, largest first."""
    overall = _sums(db, hero, "''", bb)
    by_pos = _sums(db, hero, "ph.position", bb)
    hands = int(overall.get(("hero", ""), {}).get("hands", 0))
    rows = []

    def add(stat, position, mine, theirs):
        sd = STAT_BY_KEY[stat]
        a, b = compute_stat(mine, sd), compute_stat(theirs, sd)
        if a.value is None or b.value is None or a.den < min_sample or b.den < min_sample:
            return
        z = _z(a.value / 100, a.den, b.value / 100, b.den)
        rows.append({"stat": stat, "label": _(sd.label), "description": _(sd.description), "position": position,
                     "hero": round(a.value, 1), "hero_num": int(a.num), "hero_den": int(a.den),
                     "field": round(b.value, 1), "field_num": int(b.num), "field_den": int(b.den),
                     "gap": round(a.value - b.value, 1), "z": round(z, 2), "confidence": _confidence(z),
                     "opportunity": sd.den if sd.den in ALL_COUNTERS else ""})

    pct_stats = [s.key for s in STAT_DEFS if s.kind == "pct"]
    for stat in pct_stats:
        add(stat, "", overall.get(("hero", ""), {}), overall.get(("field", ""), {}))
    positions = sorted({p for (side, p) in by_pos if side == "hero" and p})
    for stat in pct_stats:
        if stat not in PREFLOP:
            continue
        for p in positions:
            add(stat, p, by_pos.get(("hero", p), {}), by_pos.get(("field", p), {}))
    rows.sort(key=lambda r: -abs(r["z"]))
    field_totals = overall.get(("field", ""), {})
    return {"hands": hands, "field_hands": int(field_totals.get("hands", 0)), "min_sample": min_sample,
            "rows": rows}
