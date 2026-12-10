"""Replies state the status the backend returned (objective O2)."""
import pytest

from wildlife.app.responses import RESULT_TEMPLATES, STATUS_WORDS, render
from wildlife.contracts import ActionResult, ActionStatus, DialogueOutcome


@pytest.mark.parametrize("status", list(ActionStatus))
@pytest.mark.parametrize("code", sorted(RESULT_TEMPLATES) + ["brand_new_code"])
def test_status_word_always_matches_the_result(status, code):
    reply = render(DialogueOutcome("result", "action_result", results=[ActionResult(status, code, {})]))
    assert reply.startswith(STATUS_WORDS[status] + ":")


def test_unknown_outcome_code_is_safe():
    reply = render(DialogueOutcome("info", "no_such_template"))
    assert reply and "Succeeded" not in reply
