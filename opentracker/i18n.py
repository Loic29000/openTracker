"""Translations.

openTracker is written in English. Every other language is a JSON file in
``opentracker/locales/<code>.json`` that maps each English text to its
translation; a missing entry falls back to English.

In Python code, wrap user-facing text in ``_()``. Text defined at import time
(before the language is known) is marked with ``N_()`` and translated with
``_()`` where it is displayed. Placeholders use ``str.format`` names::

    _("{count} new hand(s)", count=3)

The web interface gets the same catalog from ``/api/i18n`` and uses ``t()``.
``python tools/i18n_check.py`` lists the texts missing from each language.
"""

from __future__ import annotations

import json
import locale
import os
import sys
from pathlib import Path

LOCALES_DIR = Path(__file__).resolve().parent / "locales"
DEFAULT_LANGUAGE = "en"

# Code -> name of the language in that language (shown in the language menu)
LANGUAGE_NAMES = {
    "en": "English",
    "fr": "Français",
    "es": "Español",
    "de": "Deutsch",
    "it": "Italiano",
    "pt": "Português",
    "nl": "Nederlands",
    "pl": "Polski",
    "ru": "Русский",
    "tr": "Türkçe",
    "sv": "Svenska",
    "ja": "日本語",
    "zh": "简体中文",
    "ko": "한국어",
}

_catalog: dict[str, str] = {}
_language = DEFAULT_LANGUAGE


def available_languages() -> dict[str, str]:
    """Languages with a catalog (English is always available)."""
    found = {"en": LANGUAGE_NAMES["en"]}
    if LOCALES_DIR.is_dir():
        for path in sorted(LOCALES_DIR.glob("*.json")):
            found[path.stem] = LANGUAGE_NAMES.get(path.stem, path.stem)
    return found


def _system_language() -> str:
    """Two-letter code of the user's language, from Windows or the environment."""
    if sys.platform == "win32":
        try:
            import ctypes
            lcid = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            name = locale.windows_locale.get(lcid, "")
            if name:
                return name.split("_")[0].lower()
        except Exception:
            pass
    for var in ("LC_ALL", "LC_MESSAGES", "LANG", "LANGUAGE"):
        value = os.environ.get(var, "")
        if value and value not in ("C", "POSIX"):
            return value.split("_")[0].split(".")[0].split(":")[0].lower()
    try:
        name = locale.getlocale()[0] or ""
        return name.split("_")[0].lower()
    except Exception:
        return DEFAULT_LANGUAGE


def resolve_language(setting: str | None) -> str:
    """'auto' (or empty) -> system language if translated, else English.

    The OPENTRACKER_LANGUAGE environment variable, when set, wins over the setting."""
    code = (os.environ.get("OPENTRACKER_LANGUAGE") or setting or "auto").lower()
    if code == "auto":
        code = _system_language()
    return code if code in available_languages() else DEFAULT_LANGUAGE


def set_language(setting: str | None) -> str:
    """Load the catalog for `setting` ('auto', 'en', 'fr'...) and return the code used."""
    global _catalog, _language
    code = resolve_language(setting)
    catalog: dict[str, str] = {}
    if code != DEFAULT_LANGUAGE:
        try:
            catalog = json.loads((LOCALES_DIR / f"{code}.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            catalog, code = {}, DEFAULT_LANGUAGE
    _catalog = {k: v for k, v in catalog.items() if isinstance(v, str) and v}
    _language = code
    return code


def current_language() -> str:
    return _language


def catalog() -> dict[str, str]:
    """Translations of the current language (English -> translation)."""
    return dict(_catalog)


def _(text: str, **values) -> str:
    """Translate `text` into the current language, then fill its placeholders."""
    translated = _catalog.get(text, text)
    if values:
        try:
            return translated.format(**values)
        except (KeyError, IndexError, ValueError):
            return text.format(**values)
    return translated


def N_(text: str) -> str:
    """Mark text for translation without translating it yet (import-time constants)."""
    return text
