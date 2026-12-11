"""The five readiness checks (docs/problem_definition.md, section 6).

``readiness.evaluate`` is pure, so each rule is tested with hand-built records.
"""
from datetime import date, timedelta

from wildlife.contracts import Animal
from wildlife.domain import readiness

TODAY = date(2026, 12, 7)


def ago(days: int) -> str:
    return (TODAY - timedelta(days=days)).isoformat()


def animal(group="bird", days_in_care=30, target=200.0) -> Animal:
    return Animal("X-0001", "test animal", group, ago(days_in_care), 150.0, target, "synthetic")


def obs(seq, kind, value, days_ago=1, adverse=False) -> dict:
    return {"event_seq": seq, "kind": kind, "value": value, "observed_on": ago(days_ago), "adverse": adverse}


def clearance(seq, decision="granted") -> dict:
    return {"event_seq": seq, "decision": decision}


READY_BIRD = [obs(1, "weight", "210"), obs(2, "flight", "pass"), obs(3, "feeding", "independent")]


def checks(a, observations, clearances=()):
    return {c.id: c for c in readiness.evaluate(a, observations, list(clearances), TODAY).checks}


def test_all_five_pass_means_ready():
    report = readiness.evaluate(animal(), READY_BIRD, [clearance(4)], TODAY)
    assert report.ready and report.open_checks == []


def test_quarantine_depends_on_group():
    assert not checks(animal("bird", 13), READY_BIRD)["C1"].passed
    assert checks(animal("bird", 14), READY_BIRD)["C1"].passed
    assert not checks(animal("mammal", 20), [])["C1"].passed
    assert not checks(animal("turtle", 29), [])["C1"].passed
    assert checks(animal("turtle", 30), [])["C1"].reason == "30 of 30 days"


def test_weight_below_target_fails():
    c = checks(animal(target=200), [obs(1, "weight", "199")])["C2"]
    assert not c.passed and c.reason == "199 g of 200 g"


def test_weight_reading_older_than_seven_days_fails():
    c = checks(animal(), [obs(1, "weight", "250", days_ago=8)])["C2"]
    assert not c.passed and "8 days old" in c.reason


def test_latest_weight_wins_even_if_an_earlier_one_passed():
    c = checks(animal(), [obs(1, "weight", "250", days_ago=3), obs(2, "weight", "180", days_ago=1)])["C2"]
    assert not c.passed


def test_no_weight_recorded():
    assert checks(animal(), [])["C2"].reason == "no weight recorded"


def test_latest_movement_result_decides():
    assert not checks(animal(), [obs(1, "flight", "pass", 3), obs(2, "flight", "fail", 1)])["C3"].passed
    assert checks(animal(), [obs(1, "flight", "fail", 3), obs(2, "flight", "pass", 1)])["C3"].passed


def test_turtle_needs_both_swim_and_mobility():
    t = animal("turtle", 40)
    c = checks(t, [obs(1, "swim", "pass")])["C3"]
    assert not c.passed and "mobility: no result" in c.reason
    assert checks(t, [obs(1, "swim", "pass"), obs(2, "mobility", "pass")])["C3"].passed
    assert checks(t, [obs(1, "swim_mobility", "pass")])["C3"].passed


def test_feeding_must_be_independent():
    assert not checks(animal(), [obs(1, "feeding", "not_independent")])["C4"].passed
    assert checks(animal(), [obs(1, "feeding", "independent")])["C4"].passed
    assert checks(animal(), [])["C4"].reason == "no assessment"


def test_clearance_missing_refused_or_invalidated():
    assert checks(animal(), READY_BIRD)["C5"].reason == "not granted"
    assert not checks(animal(), READY_BIRD, [clearance(4), clearance(5, "refused")])["C5"].passed
    # Scenario N6: a setback after the clearance makes it no longer valid.
    after = READY_BIRD + [obs(6, "flight", "fail", 0, adverse=True)]
    c = checks(animal(), after, [clearance(5)])["C5"]
    assert not c.passed and "no longer valid" in c.reason


def test_adverse_record_before_clearance_does_not_invalidate_it():
    before = [obs(1, "weight", "120", 5, adverse=True)] + [
        obs(2, "weight", "210"), obs(3, "flight", "pass"), obs(4, "feeding", "independent")
    ]
    assert readiness.evaluate(animal(), before, [clearance(5)], TODAY).ready
