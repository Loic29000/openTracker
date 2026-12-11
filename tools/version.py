"""Prints the version in opentracker/__init__.py (its default value), without
importing the package: used by the release workflow.

    python tools/version.py        -> 1.2.0
"""

from __future__ import annotations

import re
from pathlib import Path

INIT = Path(__file__).resolve().parents[1] / "opentracker" / "__init__.py"


def source_version(text: str | None = None) -> str:
    text = INIT.read_text(encoding="utf-8") if text is None else text
    m = re.search(r'^\s*__version__ = "(\d+\.\d+\.\d+)"', text, re.MULTILINE)
    if not m:
        raise SystemExit("no __version__ = \"X.Y.Z\" in opentracker/__init__.py")
    return m.group(1)


if __name__ == "__main__":
    print(source_version())
