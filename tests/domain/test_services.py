"""Domain actions: statuses, roles, validation and transactions.

Every action must return exactly one honest status (objective O2), and a
release recommendation must never be created while a check is open (O1).
"""
from datetime import date

import pytest

from wildlife.contracts import ActionStatus, Command, Role
from wildlife.domain import DomainService, Repository
from wildlife.domain.seed import seed

TODAY = date(2026, 12, 7)
C, V, K = Role.CARETAKER, Role.VETERINARIAN, Role.COORDINATOR


@pytest.fixture
def db(tmp_path):
    path = tmp_path / "domain.db"
    seed(Repository(path), TODAY)
    return path


@pytest.fixture
def domain(db):
    return DomainService(Repository(db))


def run(domain, intent, role, **slots):
    return [(r.status, r.code) for r in domain.execute(Command(intent, role, slots), TODAY)]


def audit(domain):
    with domain.repo.read() as conn:
        return [tuple(r) for r in conn.execute("SELECT animal_id, action, status, detail FROM audit_log")]


def test_seed_is_idempotent(db):
    assert seed(Repository(db), TODAY) == 0
    assert [a.animal_id for a in DomainService(Repository(db)).find_animals()] == [
        "BRD-0005", "BRD-0006", "MAM-0003", "TRT-0001", "TRT-0002"
    ]


def test_register_assigns_the_next_id_by_group(domain):
    slots = dict(species="barn owl", animal_group="bird", intake_date="2026-12-01",
                 intake_weight_g=310.0, target_weight_g=420.0, rescue_reason="hit by a car")
    assert run(domain, "register_intake", C, **slots) == [(ActionStatus.SUCCEEDED, "intake_registered")]
    assert domain.get_animal("BRD-0007").species == "barn owl"
    assert domain.latest_weight("BRD-0007") == 310.0  # intake weight is the first reading


@pytest.mark.parametrize("field, value, code", [
    ("intake_weight_g", -20.0, "invalid_weight"),
    ("target_weight_g", 0.0, "invalid_weight"),
    ("intake_date", "2027-01-01", "invalid_date"),
])
def test_register_rejects_invalid_values_and_saves_nothing(domain, field, value, code):
    slots = dict(species="barn owl", animal_group="bird", intake_date="2026-12-01",
                 intake_weight_g=310.0, target_weight_g=420.0, rescue_reason="hit by a car")
    slots[field] = value
    assert run(domain, "register_intake", C, **slots) == [(ActionStatus.FAILED, code)]
    assert len(domain.find_animals()) == 5


def test_observation_before_intake_is_rejected(domain):
    result = run(domain, "record_observation", C, animal_id="MAM-0003", weight_g=150.0, observed_on="2020-01-01")
    assert result == [(ActionStatus.FAILED, "invalid_date")]


def test_wrong_test_for_the_group_is_rejected(domain):
    result = run(domain, "record_observation", C, animal_id="MAM-0003", test_kind="flight", test_result="pass")
    assert result == [(ActionStatus.FAILED, "test_not_applicable")]


def test_unknown_animal_fails_and_is_audited(domain):
    assert run(domain, "record_observation", C, animal_id="BRD-9999", weight_g=100.0) == [
        (ActionStatus.FAILED, "unknown_animal")
    ]
    assert ("BRD-9999", "record_observation", "failed", "unknown_animal") in audit(domain)


@pytest.mark.parametrize("intent, role", [
    ("grant_clearance", C), ("grant_clearance", K), ("approve_release", C),
    ("approve_release", K), ("reject_release", K), ("request_release", C),
])
def test_role_rules_are_enforced_in_the_domain(domain, intent, role):
    assert run(domain, intent, role, animal_id="MAM-0003") == [(ActionStatus.FAILED, "role_not_permitted")]
    assert domain.evaluate_readiness("MAM-0003", TODAY).checks[4].reason == "not granted"


def test_release_is_blocked_while_any_check_is_open(domain):
    # MAM-0003 passes C1 to C4 but has no clearance.
    assert run(domain, "request_release", K, animal_id="MAM-0003") == [(ActionStatus.FAILED, "release_blocked")]
    assert domain.recommendation_state("MAM-0003") is None


def test_full_release_flow_statuses(domain):
    assert run(domain, "grant_clearance", V, animal_id="MAM-0003") == [
        (ActionStatus.SUCCEEDED, "clearance_recorded")
    ]
    assert run(domain, "request_release", K, animal_id="MAM-0003") == [
        (ActionStatus.PENDING_APPROVAL, "recommendation_created")
    ]
    assert run(domain, "request_release", K, animal_id="MAM-0003") == [
        (ActionStatus.FAILED, "recommendation_already_pending")
    ]
    assert run(domain, "approve_release", V, animal_id="MAM-0003") == [
        (ActionStatus.SUCCEEDED, "approval_recorded"), (ActionStatus.SIMULATED, "release_simulated")
    ]
    assert domain.recommendation_state("MAM-0003") == "approved"
    # Nothing further can happen to an animal that has been released.
    assert run(domain, "grant_clearance", V, animal_id="MAM-0003") == [(ActionStatus.FAILED, "already_released")]


def test_setback_after_clearance_withdraws_the_recommendation(domain):
    run(domain, "grant_clearance", V, animal_id="MAM-0003")
    run(domain, "request_release", K, animal_id="MAM-0003")
    result = run(domain, "record_observation", C, animal_id="MAM-0003", test_kind="mobility",
                 test_result="fail", adverse=True)
    assert result == [
        (ActionStatus.SUCCEEDED, "test_recorded"),
        (ActionStatus.SUCCEEDED, "clearance_invalidated"),
        (ActionStatus.SUCCEEDED, "recommendation_withdrawn"),
    ]
    assert domain.recommendation_state("MAM-0003") == "withdrawn"
    assert run(domain, "approve_release", V, animal_id="MAM-0003") == [
        (ActionStatus.FAILED, "no_pending_recommendation")
    ]


def test_reject_closes_the_recommendation(domain):
    run(domain, "grant_clearance", V, animal_id="MAM-0003")
    run(domain, "request_release", K, animal_id="MAM-0003")
    assert run(domain, "reject_release", V, animal_id="MAM-0003") == [
        (ActionStatus.SUCCEEDED, "rejection_recorded")
    ]
    assert domain.pending_recommendations() == []


def test_read_only_database_fails_honestly(db):
    locked = DomainService(Repository(db, read_only=True))
    assert run(locked, "record_observation", C, animal_id="BRD-0006", weight_g=190.0) == [
        (ActionStatus.FAILED, "storage_unavailable")
    ]
    # Reading still works, and nothing was written.
    assert locked.latest_weight("BRD-0006") == 185.0


def test_a_failure_inside_the_transaction_rolls_everything_back(domain, monkeypatch):
    """Two observations in one message: if the second write fails, neither is kept."""
    before = len(domain.get_history("MAM-0003"))
    original = domain.repo.add_observation
    calls = {"n": 0}

    def fail_second(*args, **kwargs):
        calls["n"] += 1
        if calls["n"] == 2:
            import sqlite3
            raise sqlite3.OperationalError("disk I/O error")
        return original(*args, **kwargs)

    monkeypatch.setattr(domain.repo, "add_observation", fail_second)
    result = run(domain, "record_observation", C, animal_id="MAM-0003", weight_g=150.0, feeding="independent")
    assert result == [(ActionStatus.FAILED, "storage_unavailable")]
    monkeypatch.undo()
    assert len(domain.get_history("MAM-0003")) == before


def test_history_is_append_only_corrections_are_new_entries(domain):
    run(domain, "record_observation", C, animal_id="MAM-0003", weight_g=150.0)
    run(domain, "record_observation", C, animal_id="MAM-0003", weight_g=148.0)
    weights = [e.value for e in domain.get_history("MAM-0003") if e.kind == "weight"]
    assert weights[-2:] == ["150", "148"] and domain.latest_weight("MAM-0003") == 148.0
