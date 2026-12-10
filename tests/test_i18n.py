import json
import re
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import i18n_check  # noqa: E402
from opentracker import i18n  # noqa: E402

LOCALES = sorted((ROOT / "opentracker" / "locales").glob("*.json"))


@pytest.mark.parametrize("path", LOCALES, ids=lambda p: p.stem)
def test_catalog_is_complete_and_consistent(path):
    catalog = json.loads(path.read_text(encoding="utf-8"))
    assert i18n_check.missing(path.stem) == [], "run: python tools/i18n_check.py " + path.stem
    for source, translated in catalog.items():
        # same {placeholders} (a translation may use another of the values passed)
        assert set(re.findall(r"{(\w+)}", translated)) <= set(re.findall(r"{(\w+)}", source)) | {"of_ranks", "ranks"}, source


def test_translation_and_fallback(monkeypatch):
    monkeypatch.delenv("OPENTRACKER_LANGUAGE")
    try:
        assert i18n.set_language("fr") == "fr"
        assert i18n._("Show the HUD") == "Afficher le HUD"
        assert i18n._("{count} hands", count=3) == "3 mains"
        assert i18n._("text that is not in the catalog") == "text that is not in the catalog"
        assert i18n.set_language("xx") == "en"
        assert i18n._("Show the HUD") == "Show the HUD"
    finally:
        i18n.set_language("en")


def test_web_strings_are_extracted():
    strings = i18n_check.web_strings()
    assert {"Hand review", "Save the settings", "Equity"} <= strings
    assert any(s.startswith("Every hand played is compared") for s in strings)  # data-i18n paragraph


def test_settings_accept_language_and_old_theme_names():
    from opentracker.web.routes import validate_settings
    assert validate_settings({"language": "fr"}) == {"language": "fr"}
    assert validate_settings({"ui_theme": "clair"}) == {"ui_theme": "light"}
    with pytest.raises(ValueError):
        validate_settings({"language": "klingon"})
