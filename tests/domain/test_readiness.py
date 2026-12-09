"""The five checks as pure functions, including their boundaries."""
from datetime import date, timedelta

import pytest

from wildlife.contracts import Animal
from wildlife.domain.readiness import evaluate

TODAY = date(2026, 12, 8)


def ago(days):
    return (TODAY - timedelta(days=days)).isoformat()


def animal(group="bird", days=30):
    return Animal("X-0001", "x", group, ago(days), 100, 200, "test")


def obs(kind, value, seq, days=0, adverse=False):
    return {"kind": kind, "value": value, "event_seq": seq, "observed_on": ago(days), "adverse": adverse}


def check(report, check_id):
    return next(c for c in report.checks if c.id == check_id)


def passing_bird():
    return [obs("weight", "210", 1), obs("flight", "pass", 2), obs("feeding", "independent", 3)]


CLEARED = [{"event_seq": 4, "decision": "granted"}]


def test_all_five_pass():
    assert evaluate(animal(), passing_bird(), CLEARED, TODAY).ready


@pytest.mark.parametrize("group,days", [("bird", 14), ("mammal", 21), ("turtle", 30)])
def test_quarantine_boundary(group, days):
    assert check(evaluate(animal(group, days), [], [], TODAY), "C1").passed
    assert not check(evaluate(animal(group, days - 1), [], [], TODAY), "C1").passed


@pytest.mark.parametrize("value,age,passed", [("200", 7, True), ("199", 0, False), ("250", 8, False)])
def test_weight_needs_target_and_recent_reading(value, age, passed):
    report = evaluate(animal(), [obs("weight", value, 1, days=age)], [], TODAY)
    assert check(report, "C2").passed is passed


def test_latest_result_is_chosen_by_date_then_sequence():
    records = [obs("flight", "pass", 5, days=3), obs("flight", "fail", 2, days=0)]
    assert not check(evaluate(animal(), records, [], TODAY), "C3").passed


def test_turtle_needs_both_swim_and_mobility():
    turtle = animal("turtle", 40)
    only_swim = [obs("swim", "pass", 1)]
    assert not check(evaluate(turtle, only_swim, [], TODAY), "C3").passed
    both = only_swim + [obs("mobility", "pass", 2)]
    assert check(evaluate(turtle, both, [], TODAY), "C3").passed
    combined = [obs("swim_mobility", "pass", 3)]
    assert check(evaluate(turtle, combined, [], TODAY), "C3").passed


def test_adverse_record_after_clearance_invalidates_it():
    later = passing_bird() + [obs("note", "limping", 5, adverse=True)]
    assert not check(evaluate(animal(), later, CLEARED, TODAY), "C5").passed
    earlier = passing_bird() + [obs("note", "limping", 0, adverse=True)]
    assert check(evaluate(animal(), earlier, CLEARED, TODAY), "C5").passed


def test_refusal_overrides_an_earlier_grant():
    decisions = CLEARED + [{"event_seq": 9, "decision": "refused"}]
    assert not check(evaluate(animal(), passing_bird(), decisions, TODAY), "C5").passed
