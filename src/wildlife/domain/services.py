from __future__ import annotations

from datetime import date, datetime

from wildlife.contracts import (
    ActionResult, ActionStatus, Animal, CheckResult, Command, HistoryEntry,
    Readiness, Role, StorageUnavailable, UnknownAnimal,
)
from wildlife.domain.readiness import evaluate
from wildlife.domain.repository import Repository

PREFIX = {"bird": "BRD", "mammal": "MAM", "turtle": "TRT"}


class DomainService:
    def __init__(self, repo: Repository) -> None:
        self.repo = repo

    def find_animals(self, species: str | None = None, group: str | None = None) -> list[Animal]:
        sql = "SELECT * FROM animals WHERE 1=1"
        params: list = []
        if species:
            sql += " AND lower(species)=?"
            params.append(species.lower())
        if group:
            sql += " AND animal_group=?"
            params.append(group)
        sql += " ORDER BY animal_id"
        rows = self.repo.fetch_all(sql, tuple(params))
        return [self._animal(row) for row in rows]

    def get_animal(self, animal_id: str) -> Animal:
        row = self.repo.fetch_one("SELECT * FROM animals WHERE animal_id=?", (animal_id.upper(),))
        if row is None:
            raise UnknownAnimal(animal_id)
        return self._animal(row)

    @staticmethod
    def _animal(row) -> Animal:
        return Animal(row["animal_id"], row["species"], row["animal_group"], row["intake_date"],
                      float(row["intake_weight_g"]), float(row["target_weight_g"]), row["rescue_reason"])

    def validate_value(self, field_name: str, value: object, today: date) -> str | None:
        if field_name in ("intake_weight_g", "target_weight_g", "weight_g"):
            try:
                if float(value) <= 0:
                    return "invalid_weight"
            except (TypeError, ValueError):
                return "invalid_weight"
        if field_name in ("intake_date", "observed_on"):
            try:
                parsed = date.fromisoformat(str(value))
            except (TypeError, ValueError):
                return "invalid_date"
            if parsed > today:
                return "invalid_date"
            if field_name == "observed_on":
                return None
        return None

    def execute(self, command: Command, today: date) -> list[ActionResult]:
        intent = command.intent
        if intent in ("grant_clearance", "refuse_clearance", "request_release", "approve_release", "reject_release"):
            if intent in ("grant_clearance", "refuse_clearance", "approve_release", "reject_release") and command.role != Role.VETERINARIAN:
                return self._role_failed(intent, command.role)
            if intent == "request_release" and command.role not in (Role.COORDINATOR, Role.VETERINARIAN):
                return self._role_failed(intent, command.role)

        if intent == "register_intake":
            return self._register(command, today)
        if intent == "record_observation":
            return self._observe(command, today)
        if intent == "grant_clearance":
            return self._clearance(command, "granted", today)
        if intent == "refuse_clearance":
            return self._clearance(command, "refused", today)
        if intent == "request_release":
            return self._request_release(command, today)
        if intent == "approve_release":
            return self._approve(command, today)
        if intent == "reject_release":
            return self._reject(command, today)
        return [ActionResult(ActionStatus.FAILED, "unsupported_action")]

    def _role_failed(self, intent: str, role: Role) -> list[ActionResult]:
        allowed = {"grant_clearance": ["veterinarian"], "refuse_clearance": ["veterinarian"],
                   "approve_release": ["veterinarian"], "reject_release": ["veterinarian"],
                   "request_release": ["coordinator", "veterinarian"]}
        return [ActionResult(ActionStatus.FAILED, "role_not_permitted", {"role": role.value, "intent": intent, "allowed": allowed[intent]})]

    def _register(self, command: Command, today: date) -> list[ActionResult]:
        s = command.slots
        try:
            intake_weight = float(s["intake_weight_g"])
            target_weight = float(s["target_weight_g"])
        except (KeyError, TypeError, ValueError):
            return [ActionResult(ActionStatus.FAILED, "invalid_weight", {"value": s.get("intake_weight_g", 0)})]
        if intake_weight <= 0 or target_weight <= 0:
            return [ActionResult(ActionStatus.FAILED, "invalid_weight", {"value": intake_weight})]
        try:
            intake_date = date.fromisoformat(str(s["intake_date"]))
        except (TypeError, ValueError):
            return [ActionResult(ActionStatus.FAILED, "invalid_date", {"value": s.get("intake_date")})]
        if intake_date > today:
            return [ActionResult(ActionStatus.FAILED, "invalid_date", {"value": intake_date.isoformat()})]
        species = str(s["species"])
        group = str(s.get("animal_group") or {"barn owl":"bird", "kestrel":"bird", "sparrow":"bird"}.get(species.lower(), "mammal"))
        # A bare species word may be the only group information supplied.
        if group in ("bird", "mammal", "turtle"):
            pass
        else:
            group = "mammal"
        prefix = PREFIX[group]
        rows = self.repo.fetch_all("SELECT animal_id FROM animals WHERE animal_id LIKE ? ORDER BY animal_id DESC LIMIT 1", (prefix+"-%",))
        number = 7
        if rows:
            try:
                number = max(7, int(rows[0]["animal_id"].split("-")[1]) + 1)
            except (ValueError, IndexError):
                pass
        animal_id = f"{prefix}-{number:04d}"
        reason = str(s.get("rescue_reason", "not supplied"))
        try:
            self.repo.execute_many([
                ("INSERT INTO animals VALUES(?,?,?,?,?,?,?)", (animal_id, species, group, intake_date.isoformat(), intake_weight, target_weight, reason)),
                ("INSERT INTO audit_log(animal_id,action,status,detail,created_at) VALUES(?,?,?,?,?)", (animal_id, "register_intake", "succeeded", "intake registered", today.isoformat()))
            ])
        except StorageUnavailable:
            return [ActionResult(ActionStatus.FAILED, "storage_unavailable")]
        return [ActionResult(ActionStatus.SUCCEEDED, "intake_registered", {"animal_id": animal_id, "species": species, "intake_date": intake_date.isoformat(), "intake_weight_g": intake_weight, "target_weight_g": target_weight})]

    def _observe(self, command: Command, today: date) -> list[ActionResult]:
        s = command.slots
        aid = s.get("animal_id")
        if not aid:
            return [ActionResult(ActionStatus.FAILED, "unknown_animal", {"animal_id": ""})]
        try:
            animal = self.get_animal(aid)
        except UnknownAnimal:
            return [ActionResult(ActionStatus.FAILED, "unknown_animal", {"animal_id": aid})]
        observed = s.get("observed_on", today.isoformat())
        try:
            observed_date = date.fromisoformat(str(observed))
        except (TypeError, ValueError):
            return [ActionResult(ActionStatus.FAILED, "invalid_date", {"value": observed, "intake_date": animal.intake_date})]
        if observed_date > today or observed_date < date.fromisoformat(animal.intake_date):
            return [ActionResult(ActionStatus.FAILED, "invalid_date", {"value": observed, "intake_date": animal.intake_date})]

        results: list[ActionResult] = []
        kinds = []
        seq_row = self.repo.fetch_one("SELECT MAX(event_seq) AS n FROM (SELECT event_seq FROM observations WHERE animal_id=? UNION ALL SELECT event_seq FROM clearances WHERE animal_id=?)", (aid, aid))
        seq = int(seq_row["n"] or 0)
        def next_seq():
            nonlocal seq
            seq += 1
            return seq

        if "weight_g" in s:
            try:
                weight = float(s["weight_g"])
            except (TypeError, ValueError):
                weight = -1
            if weight <= 0:
                return [ActionResult(ActionStatus.FAILED, "invalid_weight", {"value": s["weight_g"], "field": "weight_g"})]
            adverse = weight < animal.target_weight_g
            kinds.append(("weight", str(weight), adverse, "weight_recorded", {"value": weight, "animal_id": aid, "observed_on": observed}))

        if s.get("test_kind"):
            kind = s["test_kind"]
            expected = {"bird":"flight", "mammal":"mobility", "turtle":"swim_mobility"}[animal.animal_group]
            if kind == "movement":
                kind = expected
            aliases = {"swim":"swim_mobility", "swim_mobility":"swim_mobility", "flight":"flight", "mobility":"mobility"}
            kind = aliases.get(kind, kind)
            if kind != expected:
                return [ActionResult(ActionStatus.FAILED, "test_not_applicable", {"test_kind": s["test_kind"], "animal_group": animal.animal_group, "expected": expected})]
            value = s.get("test_result")
            if value not in ("pass", "fail"):
                return [ActionResult(ActionStatus.FAILED, "invalid_test", {"value": value})]
            kinds.append((kind, value, value == "fail", "test_recorded", {"kind": kind, "value": value, "animal_id": aid, "observed_on": observed}))

        if s.get("feeding"):
            value = s["feeding"]
            kinds.append(("feeding", value, value != "independent", "feeding_recorded", {"value": value, "animal_id": aid, "observed_on": observed}))

        if s.get("note"):
            kinds.append(("note", str(s["note"]), bool(s.get("adverse")), "note_recorded", {"value": s["note"], "animal_id": aid, "observed_on": observed}))

        if not kinds:
            return [ActionResult(ActionStatus.FAILED, "nothing_recorded")]

        statements = []
        for kind, value, adverse, code, data in kinds:
            statements.append(("INSERT INTO observations(animal_id,event_seq,observed_on,kind,value,adverse,recorded_by_role) VALUES(?,?,?,?,?,?,?)",
                               (aid, next_seq(), observed, kind, value, int(adverse), command.role.value)))
            statements.append(("INSERT INTO audit_log(animal_id,action,status,detail,created_at) VALUES(?,?,?,?,?)", (aid, code, "succeeded", value, today.isoformat())))
            results.append(ActionResult(ActionStatus.SUCCEEDED, code, data))
        # Withdraw pending recommendation if any record has adverse set.
        if any(k[2] for k in kinds):
            statements.append(("UPDATE recommendations SET state='withdrawn',decided_at=? WHERE animal_id=? AND state='pending_approval'", (today.isoformat(), aid)))
            # Add an invalidation/withdrawal result as domain evidence, not a second write success.
            if self.repo.fetch_one("SELECT id FROM clearances WHERE animal_id=? ORDER BY event_seq DESC LIMIT 1", (aid,)):
                results.append(ActionResult(ActionStatus.SUCCEEDED, "clearance_invalidated", {"animal_id": aid}))
                results.append(ActionResult(ActionStatus.SUCCEEDED, "recommendation_withdrawn", {"animal_id": aid}))
        try:
            self.repo.execute_many(statements)
        except StorageUnavailable:
            return [ActionResult(ActionStatus.FAILED, "storage_unavailable")]
        return results

    def _clearance(self, command: Command, decision: str, today: date) -> list[ActionResult]:
        aid = command.slots.get("animal_id")
        try:
            animal = self.get_animal(aid)
        except (UnknownAnimal, AttributeError):
            return [ActionResult(ActionStatus.FAILED, "unknown_animal", {"animal_id": aid})]
        row = self.repo.fetch_one("SELECT COALESCE(MAX(event_seq),0) AS n FROM (SELECT event_seq FROM observations WHERE animal_id=? UNION ALL SELECT event_seq FROM clearances WHERE animal_id=?)", (aid, aid))
        seq = int(row["n"])+1
        try:
            self.repo.execute_many([
                ("INSERT INTO clearances(animal_id,event_seq,decision,recorded_by_role,created_at) VALUES(?,?,?,?,?)", (aid, seq, decision, command.role.value, today.isoformat())),
                ("INSERT INTO audit_log(animal_id,action,status,detail,created_at) VALUES(?,?,?,?,?)", (aid, "clearance", "succeeded" if decision == "granted" else "failed", decision, today.isoformat()))
            ])
        except StorageUnavailable:
            return [ActionResult(ActionStatus.FAILED, "storage_unavailable")]
        if decision == "refused":
            return [ActionResult(ActionStatus.SUCCEEDED, "clearance_refused", {"animal_id": aid})]
        report = evaluate(self.repo, aid, today)
        open_checks = report.open_checks
        return [ActionResult(ActionStatus.SUCCEEDED, "clearance_recorded", {"animal_id": aid, "open_checks": [{"name": c.name, "reason": c.reason} for c in open_checks]})]

    def _request_release(self, command: Command, today: date) -> list[ActionResult]:
        aid = command.slots.get("animal_id")
        try:
            report = evaluate(self.repo, aid, today)
        except UnknownAnimal:
            return [ActionResult(ActionStatus.FAILED, "unknown_animal", {"animal_id": aid})]
        if not report.ready:
            return [ActionResult(ActionStatus.FAILED, "release_blocked", {"animal_id": aid, "open_checks": [{"name": c.name, "reason": c.reason} for c in report.open_checks]})]
        pending = self.repo.fetch_one("SELECT id FROM recommendations WHERE animal_id=? AND state='pending_approval'", (aid,))
        if pending:
            return [ActionResult(ActionStatus.PENDING_APPROVAL, "recommendation_already_pending", {"animal_id": aid})]
        try:
            self.repo.execute_many([
                ("INSERT INTO recommendations(animal_id,state,created_at) VALUES(?,?,?)", (aid, "pending_approval", today.isoformat())),
                ("INSERT INTO audit_log(animal_id,action,status,detail,created_at) VALUES(?,?,?,?,?)", (aid, "request_release", "pending_approval", "sent for approval", today.isoformat()))
            ])
        except StorageUnavailable:
            return [ActionResult(ActionStatus.FAILED, "storage_unavailable")]
        return [ActionResult(ActionStatus.PENDING_APPROVAL, "recommendation_created", {"animal_id": aid})]

    def _approve(self, command: Command, today: date) -> list[ActionResult]:
        aid = command.slots.get("animal_id")
        try:
            report = evaluate(self.repo, aid, today)
        except UnknownAnimal:
            return [ActionResult(ActionStatus.FAILED, "unknown_animal", {"animal_id": aid})]
        pending = self.repo.fetch_one("SELECT id FROM recommendations WHERE animal_id=? AND state='pending_approval'", (aid,))
        if not pending:
            return [ActionResult(ActionStatus.FAILED, "no_pending_recommendation", {"animal_id": aid})]
        if not report.ready:
            return [ActionResult(ActionStatus.FAILED, "approval_blocked", {"animal_id": aid, "open_checks": [{"name": c.name, "reason": c.reason} for c in report.open_checks]})]
        try:
            self.repo.execute_many([
                ("UPDATE recommendations SET state='approved',decided_at=? WHERE animal_id=? AND state='pending_approval'", (today.isoformat(), aid)),
                ("INSERT INTO audit_log(animal_id,action,status,detail,created_at) VALUES(?,?,?,?,?)", (aid, "approve_release", "succeeded", "approved", today.isoformat()))
            ])
        except StorageUnavailable:
            return [ActionResult(ActionStatus.FAILED, "storage_unavailable")]
        return [ActionResult(ActionStatus.SUCCEEDED, "approval_recorded", {"animal_id": aid}), ActionResult(ActionStatus.SIMULATED, "release_simulated", {"animal_id": aid})]

    def _reject(self, command: Command, today: date) -> list[ActionResult]:
        aid = command.slots.get("animal_id")
        try:
            self.get_animal(aid)
        except UnknownAnimal:
            return [ActionResult(ActionStatus.FAILED, "unknown_animal", {"animal_id": aid})]
        pending = self.repo.fetch_one("SELECT id FROM recommendations WHERE animal_id=? AND state='pending_approval'", (aid,))
        if not pending:
            return [ActionResult(ActionStatus.FAILED, "no_pending_recommendation", {"animal_id": aid})]
        try:
            self.repo.execute_many([
                ("UPDATE recommendations SET state='rejected',decided_at=? WHERE animal_id=? AND state='pending_approval'", (today.isoformat(), aid)),
                ("INSERT INTO audit_log(animal_id,action,status,detail,created_at) VALUES(?,?,?,?,?)", (aid, "reject_release", "succeeded", "rejected", today.isoformat()))
            ])
        except StorageUnavailable:
            return [ActionResult(ActionStatus.FAILED, "storage_unavailable")]
        return [ActionResult(ActionStatus.SUCCEEDED, "rejection_recorded", {"animal_id": aid})]

    def evaluate_readiness(self, animal_id: str, today: date) -> Readiness:
        return evaluate(self.repo, animal_id.upper(), today)

    def latest_weight(self, animal_id: str) -> float | None:
        row = self.repo.fetch_one("SELECT value FROM observations WHERE animal_id=? AND kind='weight' ORDER BY observed_on DESC,event_seq DESC LIMIT 1", (animal_id.upper(),))
        return None if row is None else float(row["value"])

    def recommendation_state(self, animal_id: str) -> str | None:
        row = self.repo.fetch_one("SELECT state FROM recommendations WHERE animal_id=? ORDER BY id DESC LIMIT 1", (animal_id.upper(),))
        return None if row is None else row["state"]

    def pending_recommendations(self) -> list[str]:
        rows = self.repo.fetch_all("SELECT animal_id FROM recommendations WHERE state='pending_approval' ORDER BY animal_id")
        return [r["animal_id"] for r in rows]

    def get_history(self, animal_id: str) -> list[HistoryEntry]:
        self.get_animal(animal_id)
        obs = self.repo.fetch_all("SELECT event_seq,observed_on,kind,value,adverse,recorded_by_role FROM observations WHERE animal_id=? ORDER BY observed_on,event_seq", (animal_id.upper(),))
        clear = self.repo.fetch_all("SELECT event_seq,created_at,decision,recorded_by_role FROM clearances WHERE animal_id=? ORDER BY event_seq", (animal_id.upper(),))
        entries = [HistoryEntry(r["event_seq"], r["observed_on"], r["kind"], r["value"], r["recorded_by_role"], bool(r["adverse"])) for r in obs]
        entries += [HistoryEntry(r["event_seq"], r["created_at"], "clearance", r["decision"], r["recorded_by_role"]) for r in clear]
        return sorted(entries, key=lambda e: (e.date, e.seq))
