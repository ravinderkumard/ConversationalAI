"""Fixtures shared by the domain, dialogue and app tests."""
from datetime import date

import pytest

from wildlife.app.pipeline import build_app_context
from wildlife.contracts import Role
from wildlife.nlu.parser import build_parser

TODAY = date(2026, 12, 8)  # fixed so date-dependent results are repeatable


@pytest.fixture
def today():
    return TODAY


@pytest.fixture
def db_path(tmp_path):
    return str(tmp_path / "test.db")


@pytest.fixture
def context(db_path):
    """The real application on a fresh seeded database, rules only."""
    return build_app_context(
        db_path=db_path, parser=build_parser(use_encoder=False),
        seed_data=True, read_only=False, today=TODAY,
    )


@pytest.fixture
def domain(context):
    return context.domain


@pytest.fixture
def say(context):
    def _say(message, role=Role.CARETAKER, session="s1"):
        return context.pipeline.run_turn(session, role, message, TODAY)

    return _say
