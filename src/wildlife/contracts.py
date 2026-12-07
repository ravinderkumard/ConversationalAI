"""Shared data types: the contract between the four modules.

Defined in docs/architecture.md, section 10.1. Change only by group agreement.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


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
