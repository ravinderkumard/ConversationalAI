"""Session state and its persistence (docs/architecture.md, section 8.1)."""
from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field, fields
from typing import Optional

from wildlife.contracts import SessionBackend, StorageUnavailable

logger = logging.getLogger(__name__)


@dataclass
class SessionState:
    session_id: str
    role: Optional[str] = None
    current_animal_id: Optional[str] = None  # what "it" refers to
    pending_intent: Optional[str] = None  # request waiting for more information
    slots: dict = field(default_factory=dict)  # values already collected for it
    awaiting: Optional[str] = None  # slot name, "animal" or "confirm"
    candidates: list = field(default_factory=list)  # animals offered to choose from
    failed_attempts: int = 0  # replies that did not answer the question

    def clear_pending(self) -> None:
        """Drop the open request. The current animal is kept."""
        self.pending_intent = None
        self.slots = {}
        self.awaiting = None
        self.candidates = []
        self.failed_attempts = 0

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def from_json(cls, text: str) -> "SessionState":
        data = json.loads(text)
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in data.items() if k in names})


class SessionStore:
    """Loads and saves state through a ``SessionBackend``.

    If the database cannot be written, the state is held in memory so that the
    conversation can continue (scenario N5).
    """

    def __init__(self, backend: SessionBackend) -> None:
        self._backend = backend
        self._unsaved: dict[str, str] = {}

    def load(self, session_id: str) -> SessionState:
        text = self._unsaved.get(session_id)
        if text is None:
            try:
                text = self._backend.load_session(session_id)
            except StorageUnavailable as exc:
                logger.warning("Could not load session %s: %s", session_id, exc)
        if text is None:
            return SessionState(session_id=session_id)
        try:
            return SessionState.from_json(text)
        except (ValueError, TypeError):
            logger.warning("Discarding unreadable state for session %s", session_id)
            return SessionState(session_id=session_id)

    def save(self, state: SessionState) -> None:
        text = state.to_json()
        try:
            self._backend.save_session(state.session_id, text)
            self._unsaved.pop(state.session_id, None)
        except StorageUnavailable as exc:
            logger.warning("Keeping session %s in memory: %s", state.session_id, exc)
            self._unsaved[state.session_id] = text
