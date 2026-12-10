"""Translatable strings of the web interface (index.html), for tools/i18n_check.py.

The page is written in English. In the browser, translateStatic() translates:
- text nodes (whitespace collapsed),
- the inner HTML of elements marked with data-i18n (for sentences with markup),
- placeholder, title and optgroup label attributes;
and the script translates its own strings with t("...") (N_("...") marks a string
that is translated later).
"""

from __future__ import annotations

import json
import re
from html.parser import HTMLParser

_SKIP = {"script", "style", "title"}
_VOID = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta", "source", "track", "wbr"}
_SCRIPT_RE = re.compile(r'\b(?:t|N_)\("((?:[^"\\]|\\.)*)"')
_I18N_RE = re.compile(r"<(\w+)\b[^>]*\bdata-i18n\b[^>]*>(.*?)</\1>", re.S)


def norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _wordy(text: str) -> bool:
    return bool(re.search(r"[A-Za-z]{2}", text))


class _Collector(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.found: set[str] = set()
        self.stack: list[tuple[str, bool]] = []  # (tag, marked data-i18n)

    def _skipped(self) -> bool:
        return any(tag in _SKIP or marked for tag, marked in self.stack)

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if not self._skipped():
            for name in ("placeholder", "title") + (("label",) if tag == "optgroup" else ()):
                value = attrs.get(name)
                if value and _wordy(value):
                    self.found.add(norm(value))
        if tag not in _VOID:
            self.stack.append((tag, "data-i18n" in attrs))

    def handle_endtag(self, tag):
        for i in range(len(self.stack) - 1, -1, -1):
            if self.stack[i][0] == tag:
                del self.stack[i:]
                break

    def handle_data(self, data):
        text = norm(data)
        if text and _wordy(text) and not self._skipped():
            self.found.add(text)


def extract_strings(html: str) -> set[str]:
    cut = html.find("<script>")
    markup, script = (html[:cut], html[cut:]) if cut >= 0 else (html, "")
    collector = _Collector()
    collector.feed(markup)
    found = set(collector.found)
    found |= {norm(m.group(2)) for m in _I18N_RE.finditer(markup)}
    found |= {json.loads(f'"{m.group(1)}"') for m in _SCRIPT_RE.finditer(script)}
    return found
