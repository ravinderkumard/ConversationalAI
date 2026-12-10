"""The five mandatory readiness checks (docs/problem_definition.md, section 6).

``evaluate`` is a pure function: records in, result out. It reads no database
and no clock, so every rule can be tested directly. The thresholds are
synthetic demonstration values, not veterinary guidance.
"""
from __future__ import annotations

from datetime import date
from typing import Mapping, Optional, Sequence

from wildlife.contracts import Animal, CheckResult, Readiness

QUARANTINE_DAYS = {"bird": 14, "mammal": 21, "turtle": 30}
WEIGHT_MAX_AGE_DAYS = 7

# The movement test recorded for each group, and the parts it consists of.
MOVEMENT_TEST = {"bird": "flight", "mammal": "mobility", "turtle": "swim_mobility"}
TEST_PARTS = {"bird": ("flight",), "mammal": ("mobility",), "turtle": ("swim", "mobility")}


def latest(observations: Sequence[Mapping], *kinds: str) -> Optional[Mapping]:
    """The newest observation of the given kinds: by date, then recording order."""
    matching = [o for o in observations if o["kind"] in kinds]
    return max(matching, key=lambda o: (o["observed_on"], o["event_seq"]), default=None)


def _quarantine(animal: Animal, today: date) -> CheckResult:
    needed = QUARANTINE_DAYS[animal.animal_group]
    days = (today - date.fromisoformat(animal.intake_date)).days
    return CheckResult("C1", "Quarantine complete", days >= needed, f"{days} of {needed} days")


def _weight(animal: Animal, observations: Sequence[Mapping], today: date) -> CheckResult:
    name = "Target weight"
    record = latest(observations, "weight")
    if record is None:
        return CheckResult("C2", name, False, "no weight recorded")
    weight = float(record["value"])
    age = (today - date.fromisoformat(record["observed_on"])).days
    text = f"{weight:g} g of {animal.target_weight_g:g} g"
    if weight < animal.target_weight_g:
        return CheckResult("C2", name, False, text)
    if age > WEIGHT_MAX_AGE_DAYS:
        return CheckResult("C2", name, False, f"{text}, but the reading is {age} days old")
    return CheckResult("C2", name, True, f"{text}, measured {record['observed_on']}")


def _movement(animal: Animal, observations: Sequence[Mapping]) -> CheckResult:
    """Every part must pass. A turtle needs both swimming and mobility."""
    group = animal.animal_group
    name = {"bird": "Flight test", "mammal": "Mobility test", "turtle": "Swim and mobility test"}[group]
    problems = []
    for part in TEST_PARTS[group]:
        record = latest(observations, part, "swim_mobility") if group == "turtle" else latest(observations, part)
        label = f"{part}: " if len(TEST_PARTS[group]) > 1 else ""
        if record is None:
            problems.append(f"{label}no result")
        elif record["value"] != "pass":
            problems.append(f"{label}failed on {record['observed_on']}")
    return CheckResult("C3", name, not problems, "; ".join(problems) or "latest result is pass")


def _feeding(observations: Sequence[Mapping]) -> CheckResult:
    record = latest(observations, "feeding")
    if record is None:
        return CheckResult("C4", "Independent feeding", False, "no assessment")
    passed = record["value"] == "independent"
    reason = f"{record['value'].replace('_', ' ')} on {record['observed_on']}"
    return CheckResult("C4", "Independent feeding", passed, reason)


def _clearance(observations: Sequence[Mapping], clearances: Sequence[Mapping]) -> CheckResult:
    """Granted, and nothing adverse recorded afterwards (order = event_seq)."""
    name = "Veterinary clearance"
    if not clearances:
        return CheckResult("C5", name, False, "not granted")
    newest = max(clearances, key=lambda c: c["event_seq"])
    if newest["decision"] != "granted":
        return CheckResult("C5", name, False, "refused by the veterinarian")
    if any(o["adverse"] and o["event_seq"] > newest["event_seq"] for o in observations):
        return CheckResult("C5", name, False, "no longer valid: a setback was recorded after it")
    return CheckResult("C5", name, True, "granted")


def evaluate(
    animal: Animal, observations: Sequence[Mapping], clearances: Sequence[Mapping], today: date
) -> Readiness:
    return Readiness(
        animal_id=animal.animal_id,
        checks=[
            _quarantine(animal, today),
            _weight(animal, observations, today),
            _movement(animal, observations),
            _feeding(observations),
            _clearance(observations, clearances),
        ],
    )
