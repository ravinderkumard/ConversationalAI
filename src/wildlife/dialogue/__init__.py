"""Dialogue layer (Member 2): state, context and clarification.

Takes a ``ParseResult``, decides whether to ask, confirm, decline or act, and
returns a ``DialogueOutcome``. It reaches records only through ``DomainPort``.
"""
from wildlife.dialogue.manager import DialogueManager
from wildlife.dialogue.state import SessionState, SessionStore

__all__ = ["DialogueManager", "SessionState", "SessionStore"]
