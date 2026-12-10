from __future__ import annotations

from datetime import date, timedelta

from wildlife.contracts import CheckResult, Readiness
from wildlife.domain.repository import Repository

MIN_DAYS = {"bird": 14, "mammal": 21, "turtle": 30}


def evaluate(repo: Repository, animal_id: str, today: date) -> Readiness:
    row = repo.fetch_one("SELECT * FROM animals WHERE animal_id=?", (animal_id,))
    if row is None:
        from wildlife.contracts import UnknownAnimal
        raise UnknownAnimal(animal_id)

    intake = date.fromisoformat(row["intake_date"])
    quarantine_days = (today - intake).days
    required = MIN_DAYS[row["animal_group"]]
    c1 = CheckResult("C1", "Quarantine complete", quarantine_days >= required,
                     f"{quarantine_days} days since intake; {required} required")

    weight = repo.fetch_one(
        "SELECT observed_on,value,event_seq FROM observations WHERE animal_id=? AND kind='weight' ORDER BY observed_on DESC,event_seq DESC LIMIT 1",
        (animal_id,))
    if weight:
        observed = date.fromisoformat(weight["observed_on"])
        age = (today - observed).days
        value = float(weight["value"])
        passed = age <= 7 and value >= float(row["target_weight_g"])
        reason = f"latest weight {value:g} g of {row['target_weight_g']:g} g target, {age} days old"
    else:
        passed = False
        reason = "no weight assessment recorded"
    c2 = CheckResult("C2", "Target weight", passed, reason)

    expected = {"bird": "flight", "mammal": "mobility", "turtle": "swim_mobility"}[row["animal_group"]]
    test = repo.fetch_one(
        "SELECT observed_on,value,event_seq FROM observations WHERE animal_id=? AND kind=? ORDER BY observed_on DESC,event_seq DESC LIMIT 1",
        (animal_id, expected))
    if test:
        passed = test["value"] == "pass"
        reason = f"latest {expected.replace('_', ' ')} test: {test['value']}"
    else:
        passed = False
        reason = f"no {expected.replace('_', ' ')} test recorded"
    c3 = CheckResult("C3", "Movement test", passed, reason)

    feeding = repo.fetch_one(
        "SELECT observed_on,value,event_seq FROM observations WHERE animal_id=? AND kind='feeding' ORDER BY observed_on DESC,event_seq DESC LIMIT 1",
        (animal_id,))
    if feeding:
        passed = feeding["value"] == "independent"
        reason = f"latest feeding assessment: {feeding['value'].replace('_', ' ')}"
    else:
        passed = False
        reason = "no feeding assessment recorded"
    c4 = CheckResult("C4", "Independent feeding", passed, reason)

    clearance = repo.fetch_one(
        "SELECT event_seq,decision,created_at FROM clearances WHERE animal_id=? ORDER BY event_seq DESC LIMIT 1",
        (animal_id,))
    clearance_valid = bool(clearance and clearance["decision"] == "granted")
    if clearance_valid:
        adverse = repo.fetch_one(
            "SELECT event_seq FROM observations WHERE animal_id=? AND adverse=1 AND event_seq>? LIMIT 1",
            (animal_id, clearance["event_seq"]))
        if adverse:
            clearance_valid = False
    c5 = CheckResult("C5", "Veterinary clearance", clearance_valid,
                     "veterinarian granted clearance" if clearance_valid else "no valid veterinary clearance")
    return Readiness(animal_id, [c1, c2, c3, c4, c5])
