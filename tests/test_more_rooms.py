"""iPoker, partypoker / PMU, 888poker and WPN hands, and the tournament
results of every room (anonymised test hands written for these tests)."""
import os
import time
from pathlib import Path

import pytest

from opentracker.db import Database
from opentracker.diagnostics import consistency_problems
from opentracker.parser import ROOMS, iter_hands, split_hands
from opentracker.stats import _net_results, positions
from opentracker.tournaments import is_summary_file, parse_summary, results_from_hands, tournament_room
from opentracker.watcher import HistoryWatcher, complete_prefix_length

FIXTURES = Path(__file__).parent / "fixtures"
SUMMARIES = FIXTURES / "summaries"


def hands(name):
    errors = []
    out = list(iter_hands((FIXTURES / name).read_text(encoding="utf-8"), on_error=lambda c, e: errors.append(e)))
    assert not errors
    for h in out:
        assert consistency_problems(h) == [] and not h.unknown_lines, h.hand_id
    return out


def net(hand):
    return {k: round(v, 2) for k, v in _net_results(hand).items() if v}


def test_ipoker_cash():
    first, second = hands("ipoker.xml")
    assert (first.room, first.hand_id, first.format, first.sb, first.bb, first.max_seats) == (
        "ipoker", "IP5100000001", "cash", 0.01, 0.02, 6)
    assert (first.hero, first.hero_cards, first.board, first.button_seat) == ("Hero", "Ah Ks", ["9d", "Tc", "2s", "Kh"], 3)
    # actions come in their "no" order, not the file order; the raise is "raise to"
    assert [(a.player, a.kind) for a in first.actions if a.street == "preflop"][2:4] == [("Hero", "raise"), ("Alpha", "fold")]
    # the uncalled turn bet comes back in the winnings; the rake is what didn't come back
    assert (first.rake, first.total_pot) == (0.01, 0.49)
    assert net(first) == {"Hero": 0.15, "Bravo": -0.14, "Charlie": -0.02}
    assert positions(first)["Hero"] == "CO" and positions(first)["Charlie"] == "BB"
    assert second.shown == {"Alpha": "8s 8h"} and net(second)["Alpha"] == 0.35
    assert second.board == ["5c", "5h", "8d", "Js", "3c"]


def test_ipoker_tournament_and_result():
    (hand,) = hands("ipoker_tournament.xml")
    assert (hand.format, hand.tournament_id, hand.tournament_name, hand.buyin, hand.bb) == (
        "mtt", "IP5550001", "Sunday Turbo", 5.0, 20)
    assert [a.allin for a in hand.actions if a.player == "Hero"][-1] is True
    assert net(hand) == {"Hero": 1500, "Delta": -1500}
    (result,) = results_from_hands([hand])
    assert (result.tournament_id, result.rank, result.prize, result.cost, result.player) == ("IP5550001", 2, 12.6, 5.0, "Hero")


def test_partypoker():
    cash, mtt, bust = hands("partypoker.txt")
    assert (cash.room, cash.hand_id, cash.sb, cash.bb, cash.table, cash.max_seats) == (
        "partypoker", "PP15500000001", 0.05, 0.10, "Juliet", 6)
    # amounts are what each action adds: "raises [ $1.20 USD ]" over a $0.40 bet
    raise_ = next(a for a in cash.actions if a.street == "flop" and a.kind == "raise")
    assert (raise_.to, raise_.amount) == (1.2, 0.8)
    assert (cash.rake, net(cash)["Hero"]) == (0.15, 1.40)
    assert (mtt.hand_id, mtt.format, mtt.tournament_id, mtt.buyin, mtt.bb, mtt.table) == (
        "PP1700000000123abcdef", "mtt", "PP400100200", 3.3, 200, "400100200 #7")
    assert net(mtt) == {"Hero": 1475, "Foxtrot": -25, "Golf": -1225, "Hotel": -225}
    assert bust.shown == {"India": "Ks Th"} and net(bust) == {"Hero": -6000, "India": 6000}
    assert [a.allin for a in bust.actions if a.player == "Hero"][-1] is True
    (result,) = results_from_hands([cash, mtt, bust])
    assert (result.tournament_id, result.rank, result.prize, result.cost) == ("PP400100200", 2, 41.5, 3.3)


def test_888poker():
    cash, mtt = hands("888poker.txt")
    assert (cash.room, cash.hand_id, cash.sb, cash.bb, cash.max_seats, cash.played_at.isoformat()) == (
        "888poker", "8P7000000001", 0.05, 0.10, 6, "2022-06-05T23:06:24")
    # 888poker's "collected" leaves the uncalled bet out: it is added back
    assert (cash.rake, cash.collected) == (0.16, {"November": 5.34})
    assert net(cash) == {"Hero": -0.05, "Oscar": -0.10, "Papa": -1.55, "November": 1.54}
    assert (mtt.format, mtt.tournament_id, mtt.buyin, mtt.sb, mtt.bb, mtt.max_seats, mtt.seats[1]) == (
        "mtt", "8P250000123", 11.0, 50, 100, 9, ("Quebec", 4500))
    assert net(mtt) == {"Quebec": -110, "Romeo": -3200, "Hero": 3310}


def test_wpn():
    cash, mtt = hands("wpn.txt")
    assert (cash.room, cash.hand_id, cash.table, cash.max_seats, cash.button_seat, cash.rake) == (
        "wpn", "WP90000001", "Pegasus", 6, 1, 0.07)
    assert net(cash) == {"Tango": -0.05, "Hero": 0.68, "Uniform": -0.70}
    assert (mtt.format, mtt.tournament_id, mtt.tournament_name, mtt.level, mtt.sb, mtt.bb) == (
        "mtt", "WP31000222", "Weekly Turbo", 3, 50, 100)
    assert net(mtt) == {"Victor": -10, "Hero": 320, "Whiskey": -310}


def test_room_summaries():
    def read(part):
        path = next(p for p in SUMMARIES.iterdir() if part in p.name)
        return parse_summary(path.read_text(encoding="utf-8"), path.name)

    ps = read("TS2026")
    assert (ps.tournament_id, ps.player, ps.rank, ps.prize, ps.cost, ps.fee, ps.entrants, ps.prizepool) == (
        "PS3900000001", "Hero", 2, 23.76, 5.0, 0.6, 18, 79.2)
    gg = read("GG2026")
    assert (gg.tournament_id, gg.name, gg.format, gg.rank, gg.prize, gg.cost) == (
        "GG250000777", "Spin&Gold #7", "expresso", 1, 0.75, 0.25)
    e8 = read("888poker")
    assert (e8.tournament_id, e8.rank, e8.entrants, e8.prize, e8.cost, e8.fee) == ("8P250000123", 2, 45, 88.0, 11.0, 1.0)
    assert is_summary_file("TS20260105 T3900000001 No Limit Hold'em 4.40 + 0.60.txt")
    assert [tournament_room(t) for t in ("910000001", "PS1", "GG2", "8P3", "IP4", "PP5", "WP6")] == [
        "winamax", "pokerstars", "ggpoker", "888poker", "ipoker", "partypoker", "wpn"]


def _copy(tmp_path, *names):
    for name in names:
        src = FIXTURES / name
        (tmp_path / src.name).write_bytes(src.read_bytes())
    old = time.time() - 60
    for p in tmp_path.rglob("*"):
        os.utime(p, (old, old))


def test_watcher_reads_every_room(tmp_path):
    _copy(tmp_path, "ipoker.xml", "ipoker_tournament.xml", "partypoker.txt", "888poker.txt", "wpn.txt",
          "summaries/TS20260105 T3900000001 No Limit Hold'em 4.40 + 0.60.txt",
          "summaries/GG20260106 - Tournament #250000777 - Spin&Gold 7.txt", "summaries/888poker-250000123-Summary.txt")
    db = Database(":memory:")
    watcher = HistoryWatcher(db, [tmp_path])
    new = watcher.poll()
    assert sorted({h.room for h in new}) == ["888poker", "ipoker", "partypoker", "wpn"] and len(new) == 10
    assert watcher.poll() == []  # nothing read twice
    assert dict(db.room_counts()) == {"ipoker": 3, "partypoker": 3, "888poker": 2, "wpn": 2}
    ids = {r["id"] for r in db.tournament_rows("Hero")}
    assert ids == {"IP5550001", "PP400100200", "8P250000123", "PS3900000001", "GG250000777"}
    # each room only shows its own tournaments
    db.set_scope(["cash", "expresso", "sng", "mtt"], "888poker")
    assert [r["id"] for r in db.tournament_rows("Hero")] == ["8P250000123"]


def test_ipoker_session_rewritten(tmp_path):
    """iPoker rewrites its session file: hands already stored are skipped."""
    _copy(tmp_path, "ipoker.xml")
    db = Database(":memory:")
    watcher = HistoryWatcher(db, [tmp_path])
    assert len(watcher.poll()) == 2
    path = tmp_path / "ipoker.xml"
    path.write_text(path.read_text(encoding="utf-8") + "\n", encoding="utf-8")
    old = time.time() - 60
    os.utime(path, (old, old))
    assert watcher.poll() == []


def test_party_and_888_hands_complete_once_settled():
    text = (FIXTURES / "partypoker.txt").read_bytes()
    first_end = text.index(b"***** Hand History For Game 1700000000123")
    # the last hand of the cash block has no summary: taken once the file settled
    assert complete_prefix_length(text[:first_end].rstrip(), settled=False) == 0
    assert complete_prefix_length(text[:first_end].rstrip(), settled=True) == len(text[:first_end].rstrip())
    assert len(split_hands(text.decode())) == 3


def test_rooms_list():
    assert ROOMS == ("winamax", "pokerstars", "ggpoker", "ipoker", "partypoker", "888poker", "wpn")


def test_hud_finds_other_rooms_windows():
    from opentracker.hud.win32 import WindowInfo, pick_table_window, room_program

    windows = [WindowInfo(1, "Alesia - NL Hold'em €0.01/€0.02"), WindowInfo(2, "Oslo - $0.05/$0.10 Blinds"),
               WindowInfo(3, "Tournament 400100200 Table 7 - 100/200"), WindowInfo(4, "Tournament 400100200 Table 1"),
               WindowInfo(5, "Pegasus - $0.05/$0.10")]
    pick = lambda *a, **k: (pick_table_window(*a, **k) or WindowInfo(0, "")).hwnd
    assert pick("Alesia, 700000001", windows) == 1
    assert pick("Oslo 6 Max", windows) == 2
    assert pick("400100200 #7", windows, tournament_id="PP400100200") == 3
    assert pick("Pegasus", windows) == 5
    assert pick("Nowhere", windows) == 0
    # the clients of the other rooms lock the study tools while they run
    assert all(map(room_program, ("partypoker.exe", "888poker.exe", "AmericasCardroom.exe", "ggnet.exe")))
    assert not room_program("chrome.exe")


def test_hud_layouts_are_kept_per_room(tmp_path):
    from opentracker.hud.layouts import Layouts

    layouts = Layouts(tmp_path / "layouts.json")
    winamax = layouts.position(6, 1)
    assert layouts.position(6, 1, "888poker") == winamax  # until moved, the generic layout
    layouts.set_position(6, 1, 0.1, 0.2, "888poker")
    assert layouts.position(6, 1, "888poker") == (0.1, 0.2)
    assert layouts.position(6, 1) == winamax
    assert Layouts(tmp_path / "layouts.json").position(6, 1, "888poker") == (0.1, 0.2)
