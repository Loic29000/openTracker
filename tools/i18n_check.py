"""List the translatable strings of openTracker and check the language catalogs.

    python tools/i18n_check.py            # summary per language
    python tools/i18n_check.py fr         # strings missing from fr.json
    python tools/i18n_check.py fr --json  # same, as a JSON object to fill in

Strings are the English literals passed to _() or N_() in the Python code, and
the strings marked in the web interface (t("...") calls and static text).
"""

from __future__ import annotations

import ast
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = ROOT / "opentracker"
LOCALES = PACKAGE / "locales"
WEB = PACKAGE / "web" / "static" / "index.html"


def python_strings() -> set[str]:
    found: set[str] = set()
    for path in PACKAGE.rglob("*.py"):
        tree = ast.parse(path.read_text(encoding="utf-8"), str(path))
        for node in ast.walk(tree):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in ("_", "N_")
                    and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                found.add(node.args[0].value)
    return found


def web_strings() -> set[str]:
    if not WEB.exists():
        return set()
    sys.path.insert(0, str(ROOT))
    from opentracker.web.i18n_html import extract_strings
    return extract_strings(WEB.read_text(encoding="utf-8"))


def all_strings() -> set[str]:
    return python_strings() | web_strings()


def missing(code: str) -> list[str]:
    catalog = json.loads((LOCALES / f"{code}.json").read_text(encoding="utf-8"))
    return sorted(s for s in all_strings() if s not in catalog)


def unused(code: str) -> list[str]:
    catalog = json.loads((LOCALES / f"{code}.json").read_text(encoding="utf-8"))
    strings = all_strings()
    return sorted(k for k in catalog if k not in strings)


def main(argv: list[str]) -> int:
    if argv and not argv[0].startswith("-"):
        miss = missing(argv[0])
        if "--json" in argv:
            print(json.dumps({s: "" for s in miss}, ensure_ascii=False, indent=1))
        else:
            for s in miss:
                print(repr(s))
            print(f"{len(miss)} missing", file=sys.stderr)
        return 0
    total = len(all_strings())
    print(f"{total} translatable strings")
    for path in sorted(LOCALES.glob("*.json")):
        code = path.stem
        print(f"  {code}: {total - len(missing(code))}/{total} translated, {len(unused(code))} unused")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
