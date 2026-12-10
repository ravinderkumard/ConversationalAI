"""Domain actions: the only code that changes animal records.

``execute(command, today)`` always returns a list of ``ActionResult`` and each
result has exactly one status:

    SUCCEEDED         written to the database and committed
    PENDING_APPROVAL  saved, waiting for a veterinarian
    SIMULATED         stands in for a real-world step (the physical release)
    FAILED            the requested change was not made; ``data`` says why

Each action runs in one transaction. A result is only returned after the
commit, so a success can never be reported for a change that was rolled back.
"""
from __future__ import annotations

import logging
import math
import sqlite3
from datetime import date
from typing import Callable, Optional

from wildlife.contracts import (
    ALLOWED_ROLES,
    ActionResult,
    ActionStatus,
    Animal,
    Command,
    HistoryEntry,
    Readiness,
    StorageUnavailable,
    UnknownAnimal,
)
from wildlife.domain import readiness
from wildlife.domain.repository import Repository

logger = logging.getLogger(__name__)

PREFIXES = {"bird": "BRD", "mammal": "MAM", "turtle": "TRT"}
MAX_WEIGHT_G = 500_000.0
MAX_TEXT = 300

_WEIGHT_FIELDS = {"weight_g", "intake_weight_g", "target_weight_g"}
_DATE_FIELDS = {"intake_date", "observed_on"}


class _Rejected(Exception):
    """Raised inside a transaction so that it rolls back."""

    def __init__(self, code: str, **data: object) -> None:
        super().__init__(code)
        self.code = code
        self.data = data


def _ok(code: str, **data: object) -> ActionResult:
    return ActionResult(ActionStatus.SUCCEEDED, code, data)


def _failed(code: str, **data: object) -> ActionResult:
    return ActionResult(ActionStatus.FAILED, code, data)


class DomainService:
    """Implements ``DomainPort``."""

    def __init__(self, repository: Repository) -> None:
        self.repo = repository

    # ------------------------------------------------------------- queries

    def get_animal(self, animal_id: str) -> Animal:
        with self.repo.read() as conn:
            return self._require(conn, animal_id)

    def find_animals(self, species: Optional[str] = None, group: Optional[str] = None) -> list[Animal]:
        """Filter by species word and/or group. "owl" also matches "barn owl"."""
        with self.repo.read() as conn:
            animals = self.repo.list_animals(conn)
        if group:
            animals = [a for a in animals if a.animal_group == group]
        if species:
            animals = [a for a in animals if a.species == species or a.species.endswith(" " + species)]
        return animals

    def evaluate_readiness(self, animal_id: str, today: date) -> Readiness:
        with self.repo.read() as conn:
            return self._readiness(conn, self._require(conn, animal_id), today)

    def get_history(self, animal_id: str) -> list[HistoryEntry]:
        with self.repo.read() as conn:
            self._require(conn, animal_id)
            entries = [
                HistoryEntry(o["event_seq"], o["observed_on"], o["kind"], o["value"],
                             o["recorded_by_role"], bool(o["adverse"]))
                for o in self.repo.observations(conn, animal_id)
            ]
            entries += [
                HistoryEntry(c["event_seq"], c["created_at"][:10], "clearance", c["decision"],
                             c["recorded_by_role"])
                for c in self.repo.clearances(conn, animal_id)
            ]
        return sorted(entries, key=lambda e: e.seq)

    def latest_weight(self, animal_id: str) -> Optional[float]:
        with self.repo.read() as conn:
            record = readiness.latest(self.repo.observations(conn, animal_id), "weight")
        return float(record["value"]) if record else None

    def recommendation_state(self, animal_id: str) -> Optional[str]:
        with self.repo.read() as conn:
            return self.repo.latest_recommendation(conn, animal_id)

    def pending_recommendations(self) -> list[str]:
        with self.repo.read() as conn:
            return self.repo.pending_recommendations(conn)

    def validate_value(self, field_name: str, value: object, today: date) -> Optional[str]:
        """Return an error code for an unacceptable value, else None."""
        if field_name in _WEIGHT_FIELDS:
            ok = isinstance(value, (int, float)) and math.isfinite(value) and 0 < value <= MAX_WEIGHT_G
            return None if ok else "invalid_weight"
        if field_name in _DATE_FIELDS:
            try:
                parsed = date.fromisoformat(str(value))
            except ValueError:
                return "invalid_date"
            return "invalid_date" if parsed > today else None
        return None

    # ------------------------------------------------------------- actions

    def execute(self, command: Command, today: date) -> list[ActionResult]:
        handlers: dict[str, Callable] = {
            "register_intake": self._register,
            "record_observation": self._record,
            "grant_clearance": self._grant,
            "refuse_clearance": self._refuse,
            "request_release": self._request_release,
            "approve_release": self._approve,
            "reject_release": self._reject,
        }
        handler = handlers.get(command.intent)
        if handler is None:
            return [_failed("unsupported_action", intent=command.intent)]

        animal_id = command.slots.get("animal_id")
        try:
            allowed = ALLOWED_ROLES[command.intent]
            if command.role not in allowed:
                rejected = _failed(
                    "role_not_permitted", intent=command.intent, role=command.role.value,
                    allowed=sorted(r.value for r in allowed),
                )
                self._audit_failure(animal_id, command.intent, rejected)
                return [rejected]
            try:
                with self.repo.write() as conn:
                    results = handler(conn, command, today)
                    for result in results:
                        self.repo.add_audit(
                            conn, result.data.get("animal_id", animal_id), command.intent,
                            result.status.value, result.code,
                        )
                return results
            except _Rejected as exc:
                rejected = _failed(exc.code, **{"animal_id": animal_id, **exc.data})
                self._audit_failure(animal_id, command.intent, rejected)
                return [rejected]
        except StorageUnavailable as exc:
            logger.error("Storage unavailable during %s: %s", command.intent, exc)
            return [_failed("storage_unavailable", intent=command.intent, animal_id=animal_id)]

    # ------------------------------------------------------------- helpers

    def _audit_failure(self, animal_id: Optional[str], action: str, result: ActionResult) -> None:
        try:
            with self.repo.write() as conn:
                self.repo.add_audit(conn, animal_id, action, result.status.value, result.code)
        except StorageUnavailable:
            logger.warning("Could not write the audit entry for a failed %s", action)

    def _require(self, conn: sqlite3.Connection, animal_id: str) -> Animal:
        animal = self.repo.get_animal(conn, animal_id)
        if animal is None:
            raise UnknownAnimal(animal_id)
        return animal

    def _target(self, conn: sqlite3.Connection, command: Command) -> Animal:
        animal_id = command.slots.get("animal_id")
        if not animal_id:
            raise _Rejected("missing_field", field="animal_id")
        animal = self.repo.get_animal(conn, animal_id)
        if animal is None:
            raise _Rejected("unknown_animal")
        return animal

    def _readiness(self, conn: sqlite3.Connection, animal: Animal, today: date) -> Readiness:
        return readiness.evaluate(
            animal,
            self.repo.observations(conn, animal.animal_id),
            self.repo.clearances(conn, animal.animal_id),
            today,
        )

    def _check(self, field_name: str, value: object, today: date) -> None:
        error = self.validate_value(field_name, value, today)
        if error:
            raise _Rejected(error, field=field_name, value=value)

    def _withdraw_if_not_ready(
        self, conn: sqlite3.Connection, animal: Animal, today: date
    ) -> list[ActionResult]:
        if self.repo.latest_recommendation(conn, animal.animal_id) != "pending_approval":
            return []
        report = self._readiness(conn, animal, today)
        if report.ready:
            return []
        self.repo.close_recommendation(conn, animal.animal_id, "withdrawn")
        return [_ok("recommendation_withdrawn", animal_id=animal.animal_id,
                    open_checks=[c.name for c in report.open_checks])]

    @staticmethod
    def _open(report: Readiness) -> list[dict]:
        return [{"id": c.id, "name": c.name, "reason": c.reason} for c in report.open_checks]

    # ------------------------------------------------------------- handlers

    def _register(self, conn: sqlite3.Connection, command: Command, today: date) -> list[ActionResult]:
        slots = command.slots
        for name in ("species", "animal_group", "intake_date", "intake_weight_g",
                     "rescue_reason", "target_weight_g"):
            if slots.get(name) in (None, ""):
                raise _Rejected("missing_field", field=name)
        if slots["animal_group"] not in PREFIXES:
            raise _Rejected("invalid_group", value=slots["animal_group"])
        for name in ("intake_date", "intake_weight_g", "target_weight_g"):
            self._check(name, slots[name], today)

        animal = Animal(
            animal_id=self.repo.next_animal_id(conn, PREFIXES[slots["animal_group"]]),
            species=slots["species"],
            animal_group=slots["animal_group"],
            intake_date=slots["intake_date"],
            intake_weight_g=float(slots["intake_weight_g"]),
            target_weight_g=float(slots["target_weight_g"]),
            rescue_reason=str(slots["rescue_reason"]).strip()[:MAX_TEXT],
        )
        self.repo.add_animal(conn, animal)
        # The intake weight is also the first weight reading.
        self.repo.add_observation(
            conn, animal.animal_id, animal.intake_date, "weight", f"{animal.intake_weight_g:g}",
            animal.intake_weight_g < animal.target_weight_g, command.role.value,
        )
        return [_ok("intake_registered", animal_id=animal.animal_id, species=animal.species,
                    intake_date=animal.intake_date, intake_weight_g=animal.intake_weight_g,
                    target_weight_g=animal.target_weight_g)]

    def _record(self, conn: sqlite3.Connection, command: Command, today: date) -> list[ActionResult]:
        animal = self._target(conn, command)
        slots = command.slots
        observed_on = slots.get("observed_on") or today.isoformat()
        self._check("observed_on", observed_on, today)
        if observed_on < animal.intake_date:
            raise _Rejected("invalid_date", field="observed_on", value=observed_on,
                            intake_date=animal.intake_date)

        # (kind, value, adverse, result code). Validate everything before writing.
        rows: list[tuple[str, str, bool, str]] = []
        weight = slots.get("weight_g")
        if weight is not None:
            self._check("weight_g", weight, today)
            rows.append(("weight", f"{weight:g}", weight < animal.target_weight_g, "weight_recorded"))

        outcome = slots.get("test_result")
        if outcome is not None:
            if outcome not in ("pass", "fail"):
                raise _Rejected("invalid_value", field="test_result", value=outcome)
            rows.append((self._test_kind(animal, slots.get("test_kind")), outcome,
                         outcome == "fail", "test_recorded"))

        feeding = slots.get("feeding")
        if feeding is not None:
            if feeding not in ("independent", "not_independent"):
                raise _Rejected("invalid_value", field="feeding", value=feeding)
            rows.append(("feeding", feeding, feeding == "not_independent", "feeding_recorded"))

        note = str(slots.get("note") or "").strip()[:MAX_TEXT]
        if note:
            rows.append(("note", note, bool(slots.get("adverse")), "note_recorded"))
        if not rows:
            raise _Rejected("missing_field", field="observation")

        before = self._readiness(conn, animal, today)
        results = []
        for kind, value, adverse, code in rows:
            self.repo.add_observation(conn, animal.animal_id, observed_on, kind, value, adverse,
                                      command.role.value)
            results.append(_ok(code, animal_id=animal.animal_id, kind=kind, value=value,
                               observed_on=observed_on))

        after = self._readiness(conn, animal, today)
        if before.checks[4].passed and not after.checks[4].passed:
            results.append(_ok("clearance_invalidated", animal_id=animal.animal_id))
        results += self._withdraw_if_not_ready(conn, animal, today)
        return results

    @staticmethod
    def _test_kind(animal: Animal, said: Optional[str]) -> str:
        """Map what the user said to a test that applies to this animal group."""
        group = animal.animal_group
        if said in (None, "movement"):
            return readiness.MOVEMENT_TEST[group]
        allowed = set(readiness.TEST_PARTS[group]) | {readiness.MOVEMENT_TEST[group]}
        if said not in allowed:
            raise _Rejected("test_not_applicable", test_kind=said, animal_group=group,
                            expected=readiness.MOVEMENT_TEST[group])
        return said

    def _not_released(self, conn: sqlite3.Connection, animal: Animal) -> None:
        if self.repo.latest_recommendation(conn, animal.animal_id) == "approved":
            raise _Rejected("already_released")

    def _grant(self, conn: sqlite3.Connection, command: Command, today: date) -> list[ActionResult]:
        animal = self._target(conn, command)
        self._not_released(conn, animal)
        self.repo.add_clearance(conn, animal.animal_id, "granted", command.role.value)
        report = self._readiness(conn, animal, today)
        return [_ok("clearance_recorded", animal_id=animal.animal_id, open_checks=self._open(report))]

    def _refuse(self, conn: sqlite3.Connection, command: Command, today: date) -> list[ActionResult]:
        animal = self._target(conn, command)
        self._not_released(conn, animal)
        self.repo.add_clearance(conn, animal.animal_id, "refused", command.role.value)
        return [_ok("clearance_refused", animal_id=animal.animal_id)] + self._withdraw_if_not_ready(
            conn, animal, today
        )

    def _request_release(
        self, conn: sqlite3.Connection, command: Command, today: date
    ) -> list[ActionResult]:
        animal = self._target(conn, command)
        self._not_released(conn, animal)
        report = self._readiness(conn, animal, today)
        if not report.ready:
            blocked = _failed("release_blocked", animal_id=animal.animal_id,
                              open_checks=self._open(report))
            return [blocked] + self._withdraw_if_not_ready(conn, animal, today)
        if self.repo.latest_recommendation(conn, animal.animal_id) == "pending_approval":
            return [_failed("recommendation_already_pending", animal_id=animal.animal_id)]
        self.repo.add_recommendation(conn, animal.animal_id)
        return [ActionResult(ActionStatus.PENDING_APPROVAL, "recommendation_created",
                             {"animal_id": animal.animal_id})]

    def _require_pending(self, conn: sqlite3.Connection, animal: Animal) -> None:
        if self.repo.latest_recommendation(conn, animal.animal_id) != "pending_approval":
            raise _Rejected("no_pending_recommendation")

    def _approve(self, conn: sqlite3.Connection, command: Command, today: date) -> list[ActionResult]:
        animal = self._target(conn, command)
        self._require_pending(conn, animal)
        # Evaluated again: a weight reading may have become too old.
        report = self._readiness(conn, animal, today)
        if not report.ready:
            blocked = _failed("approval_blocked", animal_id=animal.animal_id,
                              open_checks=self._open(report))
            return [blocked] + self._withdraw_if_not_ready(conn, animal, today)
        self.repo.close_recommendation(conn, animal.animal_id, "approved")
        return [
            _ok("approval_recorded", animal_id=animal.animal_id),
            ActionResult(ActionStatus.SIMULATED, "release_simulated", {"animal_id": animal.animal_id}),
        ]

    def _reject(self, conn: sqlite3.Connection, command: Command, today: date) -> list[ActionResult]:
        animal = self._target(conn, command)
        self._require_pending(conn, animal)
        self.repo.close_recommendation(conn, animal.animal_id, "rejected")
        return [_ok("rejection_recorded", animal_id=animal.animal_id)]
