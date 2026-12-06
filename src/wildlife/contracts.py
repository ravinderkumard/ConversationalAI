"""Shared data contracts across NLU, dialogue, domain, and app modules."""

from dataclasses import dataclass, field
from enum import Enum


class Role(str, Enum):
    """Simulated user roles for Phase I access rules."""

    CARETAKER = "caretaker"
    VETERINARIAN = "veterinarian"
    COORDINATOR = "coordinator"


class ActionStatus(str, Enum):
    """Explicit outcome statuses required on every backend action."""

    SUCCEEDED = "succeeded"
    SIMULATED = "simulated"
    FAILED = "failed"
    PENDING_APPROVAL = "pending_approval"


@dataclass
class ParseResult:
    """Structured output returned by the NLU module."""

    text: str
    intent: str
    confidence: float
    source: str  # "rule", "encoder" or "none"
    entities: dict = field(default_factory=dict)
    errors: list[str] = field(default_factory=list)


@dataclass
class Command:
    """Validated command passed from the dialogue manager to domain services."""

    intent: str
    role: Role
    slots: dict


@dataclass
class ActionResult:
    """Structured action result returned by domain services."""

    status: ActionStatus
    code: str
    data: dict = field(default_factory=dict)


@dataclass
class DialogueOutcome:
    """Outcome produced by the dialogue manager and rendered by responses."""

    kind: str  # "ask", "confirm", "result", "info", "decline"
    code: str
    data: dict = field(default_factory=dict)
    results: list[ActionResult] = field(default_factory=list)
