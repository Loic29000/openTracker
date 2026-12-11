"""HUD display options: small samples, stat tooltips, panels kept on screen."""

import pytest

pytest.importorskip("PySide6")

from opentracker.config import DEFAULT_CONFIG  # noqa: E402
from opentracker.hud.overlay import clamp_rect, render_lines, stat_tooltip, too_few_cases  # noqa: E402
from opentracker.stats import StatValue  # noqa: E402


def cfg(**extra):
    c = dict(DEFAULT_CONFIG)
    c.update(extra)
    return c


def test_small_samples_hidden_only_when_asked():
    tiny = StatValue(100.0, 2, 2)
    assert not too_few_cases("pct", tiny, cfg())
    assert too_few_cases("pct", tiny, cfg(hud_min_cases=5))
    assert not too_few_cases("pct", StatValue(37.5, 3, 8), cfg(hud_min_cases=5))
    assert not too_few_cases("count", tiny, cfg(hud_min_cases=5))
    totals = {"hands": 3, "vpip": 3}
    c = cfg(hud_lines=[["vpip", "hands"]], hud_min_cases=5)
    text = render_lines("Villain", totals, c)
    assert "100" not in text and "–" in text and "(3)" in text
    assert "100" in render_lines("Villain", totals, cfg(hud_lines=[["vpip", "hands"]]))


def test_stat_tooltip_lists_each_stat_once():
    totals = {"hands": 40, "vpip": 10}
    lines = stat_tooltip("Villain", totals, cfg(hud_lines=[["vpip", "hands"], ["vpip"]]))
    assert len(lines) == 2 and lines[0].startswith("VPIP: 25") and "(10/40)" in lines[0]


def test_clamp_rect_keeps_the_panel_inside():
    screen = (0, 0, 1920, 1040)
    assert clamp_rect(100, 100, 120, 60, screen) == (100, 100)
    assert clamp_rect(1900, 1030, 120, 60, screen) == (1800, 980)
    assert clamp_rect(-50, -20, 120, 60, screen) == (0, 0)
    assert clamp_rect(-1900, 10, 120, 60, (-1920, 0, 1920, 1080)) == (-1900, 10)
