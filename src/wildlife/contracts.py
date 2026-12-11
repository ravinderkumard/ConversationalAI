"""Shared data types: the contract between the four modules.

Defined in docs/architecture.md, section 10.1. Change only by group agreement.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import Enum
from typing import Protocol


class Role(str, Enum):
    CARETAKER = "caretaker"
    VETERINARIAN = "veterinarian"
    COORDINATOR = "coordinator"


class ActionStatus(str, Enum):
    SUCCEEDED = "succeeded"
    SIMULATED = "simulated"
    FAILED = "failed"
    PENDING_APPROVAL = "pending_approval"


@dataclass
class ParseResult:
    text: str
    intent: str
    confidence: float
    source: str  # "rule", "encoder" or "none"
    entities: dict = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)


@dataclass
class Command:
    intent: str
    role: Role
    slots: dict


@dataclass
class ActionResult:
    status: ActionStatus
    code: str  # e.g. "release_blocked"
    data: dict = field(default_factory=dict)


@dataclass
class DialogueOutcome:
    kind: str  # "ask", "confirm", "result", "info", "decline"
    code: str  # selects the reply template
    data: dict = field(default_factory=dict)
    results: list[ActionResult] = field(default_factory=list)


# ---------------------------------------------------------------------------
# Additions for integration (docs/architecture.md, section 10). The types above are unchanged.
# ---------------------------------------------------------------------------

# Intents that change data, and who may use them (docs/architecture.md, section 7).
ALLOWED_ROLES: dict[str, frozenset[Role]] = {
    "register_intake": frozenset({Role.CARETAKER, Role.VETERINARIAN}),
    "record_observation": frozenset({Role.CARETAKER, Role.VETERINARIAN}),
    "grant_clearance": frozenset({Role.VETERINARIAN}),
    "refuse_clearance": frozenset({Role.VETERINARIAN}),
    "request_release": frozenset({Role.COORDINATOR, Role.VETERINARIAN}),
    "approve_release": frozenset({Role.VETERINARIAN}),
    "reject_release": frozenset({Role.VETERINARIAN}),
}


@dataclass
class Animal:
    animal_id: str  # "BRD-0007"
    species: str  # "barn owl"
    animal_group: str  # "bird", "mammal" or "turtle"
    intake_date: str  # ISO date
    intake_weight_g: float
    target_weight_g: float
    rescue_reason: str


@dataclass
class CheckResult:
    id: str  # "C1" to "C5"
    name: str
    passed: bool
    reason: str


@dataclass
class Readiness:
    animal_id: str
    checks: list[CheckResult]

    @property
    def ready(self) -> bool:
        return bool(self.checks) and all(c.passed for c in self.checks)

    @property
    def open_checks(self) -> list[CheckResult]:
        return [c for c in self.checks if not c.passed]


@dataclass
class HistoryEntry:
    seq: int
    date: str  # ISO date
    kind: str  # "weight", "flight", "feeding", "note", "clearance", ...
    value: str
    role: str
    adverse: bool = False


@dataclass
class TurnResult:
    """What one conversational turn returns to the API."""

    reply: str
    results: list[ActionResult] = field(default_factory=list)
    current_animal_id: str | None = None


class UnknownAnimal(LookupError):
    """No animal has the requested ID."""


class StorageUnavailable(RuntimeError):
    """The database could not be read or written."""


class DomainPort(Protocol):
    """Everything the dialogue and app layers may ask of the domain layer."""

    def execute(self, command: Command, today: date) -> list[ActionResult]: ...

    def evaluate_readiness(self, animal_id: str, today: date) -> Readiness: ...

    def find_animals(self, species: str | None = None, group: str | None = None) -> list[Animal]: ...

    def get_animal(self, animal_id: str) -> Animal: ...

    def get_history(self, animal_id: str) -> list[HistoryEntry]: ...

    def latest_weight(self, animal_id: str) -> float | None: ...

    def recommendation_state(self, animal_id: str) -> str | None: ...

    def pending_recommendations(self) -> list[str]: ...

    def validate_value(self, field_name: str, value: object, today: date) -> str | None: ...


class SessionBackend(Protocol):
    """Where conversation state is persisted (implemented by the repository)."""

    def load_session(self, session_id: str) -> str | None: ...

    def save_session(self, session_id: str, state_json: str) -> None: ...
