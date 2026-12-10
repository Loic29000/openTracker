import pytest

from opentracker.autonotes import DEFAULT_RULES, clean_rules, describe, matches


def test_rules_need_a_sample():
    rule = clean_rules([{"label": "Folds to 3-bets", "min_sample": 10,
                         "conditions": [{"stat": "f3bet", "op": ">", "value": "70"}]}])
    assert rule[0]["id"] == "folds_to_3_bets" and rule[0]["conditions"][0]["value"] == 70
    assert matches({"fold_3bet": 8, "opp_f3bet": 10}, rule)[0]["label"] == "Folds to 3-bets"
    assert matches({"fold_3bet": 4, "opp_f3bet": 5}, rule) == []  # 5 < 10 opportunities
    assert matches({"fold_3bet": 5, "opp_f3bet": 10}, rule) == []
    assert describe(rule[0]) == "F3B > 70"


def test_all_conditions_must_hold():
    station = next(r for r in DEFAULT_RULES if r["id"] == "station")
    loose = {"wtsd": 20, "saw_flop": 40, "post_br": 10, "post_calls": 40}
    assert matches(loose, [station])
    assert not matches({**loose, "post_br": 80}, [station])
    assert not matches(loose, [{**station, "enabled": False}])


def test_bad_rules_refused():
    for bad in ([{"label": "", "conditions": [{"stat": "vpip", "op": ">", "value": 1}]}],
                [{"label": "x", "conditions": [{"stat": "nope", "op": ">", "value": 1}]}],
                [{"label": "x", "conditions": [{"stat": "vpip", "op": "=", "value": 1}]}],
                [{"label": "x", "conditions": []}]):
        with pytest.raises(ValueError):
            clean_rules(bad)
    assert clean_rules(DEFAULT_RULES) == DEFAULT_RULES
