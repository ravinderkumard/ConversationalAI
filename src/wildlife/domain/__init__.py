"""Domain layer (Member 3): records, readiness rules and actions.

This is the only package that changes animal records. Other packages use
``DomainService`` through the ``DomainPort`` interface in ``contracts.py``.
"""
from wildlife.domain.repository import Repository
from wildlife.domain.services import DomainService

__all__ = ["DomainService", "Repository"]
