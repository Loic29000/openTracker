"""Turns the output of preflop_equity.c into opentracker/assets/preflop_equity.json.

    gcc -O2 -o preflop_equity preflop_equity.c
    ./preflop_equity 250000 > table.txt
    python build_table.py table.txt

The JSON holds, for the 169 hand classes of the 13 x 13 grid (aces first,
pairs on the diagonal, suited above, offsuit below):
- "equity": all-in preflop equity of the row hand against the column hand,
  in hundredths of a percent;
- "pairs": number of (row combo, column combo) pairs that share no card.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[2] / "opentracker" / "assets" / "preflop_equity.json"


def combo_count(cls: int) -> int:
    row, col = divmod(cls, 13)
    return 6 if row == col else 4 if row < col else 12


def main(path: str) -> None:
    equity = [[5000] * 169 for _ in range(169)]
    pairs = [[0] * 169 for _ in range(169)]
    for line in Path(path).read_text().split("\n"):
        if not line.strip():
            continue
        i, j, eq, per_combo = line.split()
        i, j, eq = int(i), int(j), int(eq)
        total = round(float(per_combo) * combo_count(i))
        pairs[i][j] = pairs[j][i] = total
        if i == j:
            continue  # a hand against itself: 50 % by symmetry
        equity[i][j] = round(eq / 100)
        equity[j][i] = 10000 - equity[i][j]
    data = {"about": "Preflop all-in equity, hand class against hand class (Monte Carlo, "
                     "tools/preflop_equity). equity: hundredths of a percent; pairs: combos sharing no card.",
            "equity": equity, "pairs": pairs}
    OUT.write_text(json.dumps(data, separators=(",", ":")) + "\n", encoding="utf-8")
    print(f"{OUT} written ({OUT.stat().st_size // 1024} KB)")


if __name__ == "__main__":
    main(sys.argv[1])
