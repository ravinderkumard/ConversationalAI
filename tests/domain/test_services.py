"""Domain actions: statuses, roles, validation, transactions."""
from datetime import timedelta

import pytest

from wildlife.contracts import ActionStatus, Command, Role, UnknownAnimal
from wildlife.domain import DomainService, Repository

S, F = ActionStatus.SUCCEEDED, ActionStatus.FAILED


def run(domain, today, intent, role=Role.VETERINARIAN, **slots):
    return domain.execute(Command(intent, role, slots), today)


def codes(results):
    return [r.code for r in results]


def make_ready(domain, today):
    run(domain, today, "grant_clearance", animal_id="MAM-0003")
    return run(domain, today, "request_release", Role.COORDINATOR, animal_id="MAM-0003")


@pytest.mark.parametrize("intent,role", [
    ("grant_clearance", Role.CARETAKER), ("approve_release", Role.COORDINATOR),
    ("request_release", Role.CARETAKER), ("register_intake", Role.COORDINATOR),
])
def test_role_not_permitted(domain, today, intent, role):
    results = run(domain, today, intent, role, animal_id="MAM-0003")
    assert (results[0].status, results[0].code) == (F, "role_not_permitted")


@pytest.mark.parametrize("weight", [-20, 0, 1e9, float("nan")])
def test_invalid_weight_saves_nothing(domain, today, weight):
    before = domain.get_history("BRD-0006")
    results = run(domain, today, "record_observation", animal_id="BRD-0006",
                  weight_g=weight, feeding="independent")
    assert codes(results) == ["invalid_weight"]
    assert domain.get_history("BRD-0006") == before  # the feeding value was not saved either


@pytest.mark.parametrize("days", [1, -400])
def test_future_or_pre_intake_date_rejected(domain, today, days):
    observed = (today + timedelta(days=days)).isoformat()
    results = run(domain, today, "record_observation", animal_id="BRD-0006",
                  weight_g=190, observed_on=observed)
    assert codes(results) == ["invalid_date"]


def test_wrong_test_for_group(domain, today):
    results = run(domain, today, "record_observation", animal_id="MAM-0003",
                  test_kind="flight", test_result="pass")
    assert codes(results) == ["test_not_applicable"]


def test_release_blocked_lists_open_checks_and_creates_nothing(domain, today):
    results = run(domain, today, "request_release", animal_id="TRT-0001")
    assert results[0].status == F
    assert [c["id"] for c in results[0].data["open_checks"]] == ["C1", "C2", "C3", "C5"]
    assert domain.recommendation_state("TRT-0001") is None


def test_recommend_then_approve(domain, today):
    assert make_ready(domain, today)[0].status == ActionStatus.PENDING_APPROVAL
    assert codes(run(domain, today, "request_release", animal_id="MAM-0003")) == [
        "recommendation_already_pending"]
    results = run(domain, today, "approve_release", animal_id="MAM-0003")
    assert [r.status for r in results] == [S, ActionStatus.SIMULATED]
    assert domain.recommendation_state("MAM-0003") == "approved"
    assert codes(run(domain, today, "request_release", animal_id="MAM-0003")) == ["already_released"]


def test_approval_rechecks_readiness(domain, today):
    make_ready(domain, today)
    later = today + timedelta(days=10)  # the weight reading is now too old
    results = run(domain, later, "approve_release", animal_id="MAM-0003")
    assert codes(results) == ["approval_blocked", "recommendation_withdrawn"]
    assert domain.recommendation_state("MAM-0003") == "withdrawn"


def test_reject(domain, today):
    make_ready(domain, today)
    assert codes(run(domain, today, "reject_release", animal_id="MAM-0003")) == ["rejection_recorded"]


def test_unknown_animal(domain, today):
    assert codes(run(domain, today, "grant_clearance", animal_id="BRD-9999")) == ["unknown_animal"]
    with pytest.raises(UnknownAnimal):
        domain.evaluate_readiness("BRD-9999", today)


def test_read_only_database_reports_failure(context, db_path, today):
    locked = DomainService(Repository(db_path, read_only=True))
    results = run(locked, today, "record_observation", animal_id="BRD-0006", weight_g=190)
    assert (results[0].status, results[0].code) == (F, "storage_unavailable")
    assert context.domain.latest_weight("BRD-0006") == 185


def test_error_midway_rolls_back(domain, today, monkeypatch):
    from wildlife.contracts import StorageUnavailable
    real = domain.repo.add_observation
    calls = []

    def fail_second(*args, **kwargs):
        calls.append(1)
        if len(calls) == 2:
            raise StorageUnavailable("disk full")
        return real(*args, **kwargs)

    before = domain.get_history("BRD-0006")
    monkeypatch.setattr(domain.repo, "add_observation", fail_second)
    results = run(domain, today, "record_observation", animal_id="BRD-0006",
                  weight_g=190, feeding="independent")
    assert codes(results) == ["storage_unavailable"]
    assert domain.get_history("BRD-0006") == before
