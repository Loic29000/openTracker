import zipfile

import pytest
from conftest import FIXTURES

from opentracker.parser import iter_hands


@pytest.fixture
def diag(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path))
    from opentracker.diagnostics import Diagnostics
    return Diagnostics(tmp_path / "openTracker" / "diagnostic")


def fixture_text():
    return (FIXTURES / "cash_6max.txt").read_text(encoding="utf-8")


def test_fixture_hands_are_clean(diag):
    from opentracker.diagnostics import consistency_problems
    for hand in iter_hands(fixture_text()):
        assert hand.unknown_lines == []
        assert consistency_problems(hand) == [], hand.hand_id
        diag.check_hand(hand)
    assert diag.problem_count == 0
    assert list(iter_hands(fixture_text()))[2].rake == pytest.approx(0.20)


def test_unknown_lines_and_inconsistencies_are_recorded(diag):
    text = fixture_text()
    # an action in an unexpected format -> unknown line + wrong winnings
    text = text.replace("Bob bets 0.08€", "Bob leads 0.08€", 1)
    hands = list(iter_hands(text))
    for hand in hands:
        diag.check_hand(hand)
    assert hands[0].unknown_lines == ["Bob leads 0.08€"]
    assert diag.inconsistent == 1
    report = (diag.dir / "unknown_lines.txt").read_text(encoding="utf-8")
    assert "Bob leads #" in report
    assert "18334871-1001" in (diag.dir / "inconsistent_hands.txt").read_text(encoding="utf-8")


def test_parse_errors_and_report(diag, tmp_path):
    broken = "Winamax Poker - CashGame - HandId: #1-2-3 - format bizarre\nblabla\n"
    hands = list(iter_hands(broken + "\n\n" + fixture_text(), on_error=diag.parse_error))
    assert len(hands) == 3
    assert diag.parse_errors == 1
    assert "format bizarre" in (diag.dir / "unreadable_hands.txt").read_text(encoding="utf-8")

    from opentracker.diagnostics import make_report
    out = make_report(tmp_path, {"test": True})
    names = zipfile.ZipFile(out).namelist()
    assert "info.json" in names and "diagnostic/unreadable_hands.txt" in names


def test_report_is_anonymized_by_default(tmp_path, monkeypatch):
    monkeypatch.setenv("APPDATA", str(tmp_path / "appdata"))
    monkeypatch.setenv("USERNAME", "lolo_win")
    from opentracker.config import app_dir
    from opentracker.diagnostics import Diagnostics, make_report
    d = Diagnostics(app_dir() / "diagnostic")
    text = fixture_text().replace("Hero", "MonPseudo").replace("Bob", "Le Gros Bob")
    broken = "Winamax Poker - CashGame - HandId: #1-2-3 - format bizarre\n"
    d.parse_error(broken + text.split("\n\n\n")[0], ValueError("test"))
    (app_dir() / "opentracker.log").write_text(
        "historiques : C:\\Users\\lolo_win\\Documents\\Winamax Poker\\accounts\\MonPseudo\\history\n"
        "session de lolo_win ; Le Gros Bob relance\n", encoding="utf-8")

    def contents(out):
        zf = zipfile.ZipFile(out)
        return "\n".join(zf.read(n).decode("utf-8") for n in zf.namelist())

    anon = contents(make_report(tmp_path))
    for secret in ("MonPseudo", "Le Gros Bob", "lolo_win", "Alice", "Charlie"):
        assert secret not in anon, secret
    assert "Dealt to Hero [" in anon and "Player" in anon
    assert "<utilisateur>" in anon

    (tmp_path / "brut").mkdir()
    raw = contents(make_report(tmp_path / "brut", anonymize=False))
    assert "MonPseudo" in raw and "Le Gros Bob" in raw
