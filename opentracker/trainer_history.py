"""History of the push/fold trainer, kept between sessions.

Only counters are stored (no hands, no names): for each mode, situation,
seat and situation-seat pair, the number of answers, the right ones and the
EV given away, in big blinds (chips, bounties) or in % of the prize pool (ICM).
"""
from __future__ import annotations

import json
import threading
from pathlib import Path

from opentracker.config import app_dir
from opentracker.pushfold import LATE

MODELS = ("chips", "icm", "bounty", "icm_bounty")
KINDS = ("push", "call")
SEATS = tuple(LATE) + ("BTN", "SB", "BB")
MAX_COST = 100.0
_lock = threading.Lock()


def _path() -> Path:
    return app_dir() / "trainer_history.json"


def _load() -> dict:
    try:
        data = json.loads(_path().read_text(encoding="utf-8"))
        return data if isinstance(data.get("groups"), dict) else {"groups": {}}
    except (OSError, ValueError, AttributeError):
        return {"groups": {}}


def record(model: str, kind: str, seat: str, right: bool, cost: float) -> None:
    """Count one answer. Raises ValueError on an unknown setting."""
    if model not in MODELS or kind not in KINDS or seat not in SEATS:
        raise ValueError("unknown trainer answer")
    cost = float(cost)
    if not 0 <= cost <= MAX_COST:
        raise ValueError("unknown trainer answer")
    unit = "icm" if model.startswith("icm") else "bb"
    with _lock:
        data = _load()
        for key in (f"model:{model}", f"kind:{kind}", f"seat:{seat}", f"spot:{kind}:{seat}"):
            g = data["groups"].setdefault(key, {"n": 0, "right": 0, "bb": 0.0, "icm": 0.0})
            g["n"] += 1
            g["right"] += 1 if right else 0
            g[unit] = round(g[unit] + cost, 4)
        path = _path()
        tmp = path.with_suffix(".tmp")
        tmp.write_text(json.dumps(data), encoding="utf-8")
        tmp.replace(path)


def summary(least: int = 10) -> dict:
    """Rows per mode, situation and seat, and the weakest situation-seat pair
    among those answered at least `least` times."""
    groups = _load()["groups"]

    def rows(prefix: str, order) -> list[dict]:
        out = []
        for name in order:
            g = groups.get(f"{prefix}:{name}")
            if g and g.get("n"):
                out.append({"name": name, "n": g["n"], "right": g["right"],
                            "pct": round(100 * g["right"] / g["n"], 1),
                            "bb": round(g.get("bb", 0.0), 2), "icm": round(g.get("icm", 0.0), 2)})
        return out

    spots = [r for r in rows("spot", [f"{k}:{s}" for k in KINDS for s in SEATS]) if r["n"] >= least]
    weakest = min(spots, key=lambda r: (r["pct"], -r["n"])) if spots else None
    if weakest:
        kind, seat = weakest["name"].split(":")
        weakest = {**weakest, "kind": kind, "seat": seat}
    total = sum(r["n"] for r in rows("model", MODELS))
    return {"total": total, "models": rows("model", MODELS), "kinds": rows("kind", KINDS),
            "seats": rows("seat", SEATS), "weakest": weakest}


def reset() -> None:
    with _lock:
        try:
            _path().unlink()
        except FileNotFoundError:
            pass
