"""One conversational turn, and the wiring of the four modules (Member 4).

    message --parse--> ParseResult --handle--> DialogueOutcome --render--> reply

``build_app_context`` is the only place where concrete classes are connected.
Settings (environment variables):
    WILDLIFE_DB_PATH      default data/wildlife.db
    WILDLIFE_DB_READONLY  "1" opens the database read-only (demonstrates N5)
    WILDLIFE_SEED         "0" starts without the synthetic animals
    WILDLIFE_USE_ENCODER  "0" runs on rules only (see wildlife.nlu.parser)
"""
from __future__ import annotations

import logging
import os
from dataclasses import dataclass
from datetime import date
from typing import Optional

from wildlife.contracts import (
    ActionResult,
    ActionStatus,
    Role,
    StorageUnavailable,
    TurnResult,
)
from wildlife.app.responses import render
from wildlife.dialogue import DialogueManager, SessionStore
from wildlife.domain import DomainService, Repository
from wildlife.domain.seed import DEFAULT_DB_PATH, seed
from wildlife.nlu import Parser, build_parser

logger = logging.getLogger(__name__)


class Pipeline:
    def __init__(self, parser: Parser, manager: DialogueManager) -> None:
        self.parser = parser
        self.manager = manager

    def run_turn(
        self, session_id: str, role: Role, message: str, today: Optional[date] = None
    ) -> TurnResult:
        today = today or date.today()  # one date for the whole turn

        parsed = self.parser.parse(message, today)  # NLU
        logger.debug("ParseResult: %s", parsed)

        outcome = self.manager.handle(parsed, session_id, role, today)  # dialogue + domain
        logger.debug("DialogueOutcome: %s", outcome)

        try:
            reply = render(outcome)  # responses
        except Exception:
            # The action may already be committed, so report the statuses as they are.
            logger.exception("Rendering failed for %s", outcome.code)
            statuses = ", ".join(f"{r.status.value} ({r.code})" for r in outcome.results)
            reply = f"I could not write a full reply. Action statuses: {statuses or 'no action was run'}."

        for result in outcome.results:
            logger.info("session=%s role=%s %s %s", session_id, role.value, result.code, result.status.value)
        return TurnResult(reply, outcome.results, outcome.data.get("current_animal_id"))


def failure_turn() -> TurnResult:
    """Reply for an unexpected error: never claims success, and does not guess."""
    return TurnResult(
        reply=(
            "Failed: an unexpected error occurred. I cannot confirm that anything was saved; "
            "please check the animal's history."
        ),
        results=[ActionResult(ActionStatus.FAILED, "internal_error")],
    )


@dataclass
class AppContext:
    pipeline: Pipeline
    domain: DomainService
    parser: Parser


def build_app_context(
    db_path: Optional[str] = None,
    parser: Optional[Parser] = None,
    seed_data: Optional[bool] = None,
    read_only: Optional[bool] = None,
    today: Optional[date] = None,
) -> AppContext:
    db_path = db_path or os.environ.get("WILDLIFE_DB_PATH", DEFAULT_DB_PATH)
    today = today or date.today()

    if read_only is None:
        read_only = os.environ.get("WILDLIFE_DB_READONLY", "0") == "1"
    if seed_data is None:
        seed_data = os.environ.get("WILDLIFE_SEED", "1") != "0"

    repository = Repository(db_path, read_only=read_only)
    if not read_only:
        try:
            if seed_data:
                seed(repository, today)
            else:
                repository.init_schema()
        except StorageUnavailable as exc:
            logger.error("Database not available at start-up: %s", exc)

    domain = DomainService(repository)
    manager = DialogueManager(domain, SessionStore(repository))
    parser = parser or build_parser()
    return AppContext(Pipeline(parser, manager), domain, parser)
