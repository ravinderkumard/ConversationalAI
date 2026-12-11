"""Primary intent handling: ordered, hand-written rules.

Rules run on the lower-cased text with contractions expanded (preprocess.py).
The FIRST rule that matches wins, so the order below is part of the design:

  * words that change the meaning of a request (cancel, approve, reject,
    refuse) come before the plain requests they would otherwise look like;
  * read-only requests (status, history, list) never outrank a request that
    changes data, except that a question mark turns "release it" into a
    readiness question ("can we release the owl?") rather than a request.

If no rule matches but the message carries observation data (a weight, a test
result, a feeding assessment), it is treated as ``record_observation`` with a
lower confidence. Anything else goes to the encoder fallback.
"""
from __future__ import annotations

import re
from typing import Optional

from wildlife.nlu.rule_patterns import (
    APPROVE,
    CANCEL,
    CHECK_READINESS,
    CONFIRM,
    DENY,
    GRANT_CLEARANCE,
    HELP,
    INFERRED_CONFIDENCE,
    LIST_ANIMALS,
    MEDICAL_CONTEXT,
    OBSERVATION_CUE,
    OBSERVATION_ENTITIES,
    OBSERVATION_VERB,
    OUT_OF_SCOPE_GENERAL,
    OUT_OF_SCOPE_MEDICAL,
    RECORD_VERB,
    REFUSE_CLEARANCE,
    REGISTER,
    REJECT,
    RELEASE_IMPERATIVE,
    REQUEST_RELEASE_VERB,
    RULE_CONFIDENCE,
    SHOW_HISTORY,
    WEIGH_WORD,
)

def _is_question(lowered: str) -> bool:
    return lowered.rstrip().endswith("?") or bool(
        re.match(r"^(?:is|are|does|do|did|has|have|can|could|which|what|who|how|when)\b", lowered)
    )


def match_rules(lowered: str, entities: dict) -> Optional[tuple[str, float]]:
    """Return ``(intent, confidence)`` for the first matching rule, else None."""
    question = _is_question(lowered)

    if CANCEL.search(lowered):
        return "cancel", RULE_CONFIDENCE
    if CONFIRM.match(lowered):
        return "confirm", RULE_CONFIDENCE
    if DENY.match(lowered):
        return "deny", RULE_CONFIDENCE
    if HELP.search(lowered):
        return "help", RULE_CONFIDENCE

    # Medication advice is out of scope, but "record that the vet gave
    # antibiotics" is a legitimate note, so recording verbs are exempt.
    if OUT_OF_SCOPE_MEDICAL.search(lowered) and not RECORD_VERB.search(lowered):
        return "out_of_scope", RULE_CONFIDENCE
    if OUT_OF_SCOPE_GENERAL.search(lowered):
        return "out_of_scope", RULE_CONFIDENCE

    if REJECT.search(lowered):
        return "reject_release", RULE_CONFIDENCE
    # "sign off" can also mean medical sign-off, which is a clearance, not an approval.
    if APPROVE.search(lowered) and not MEDICAL_CONTEXT.search(lowered):
        return "approve_release", RULE_CONFIDENCE
    if REFUSE_CLEARANCE.search(lowered):
        return "refuse_clearance", RULE_CONFIDENCE
    if GRANT_CLEARANCE.search(lowered) and not question:
        return "grant_clearance", RULE_CONFIDENCE

    if REQUEST_RELEASE_VERB.search(lowered) and not question:
        return "request_release", RULE_CONFIDENCE
    if RELEASE_IMPERATIVE.search(lowered) and not question:
        return "request_release", RULE_CONFIDENCE
    if REGISTER.search(lowered) and not question:
        return "register_intake", RULE_CONFIDENCE

    if SHOW_HISTORY.search(lowered):
        return "show_history", RULE_CONFIDENCE
    if CHECK_READINESS.search(lowered):
        return "check_readiness", RULE_CONFIDENCE
    if LIST_ANIMALS.search(lowered):
        return "list_animals", RULE_CONFIDENCE

    if OBSERVATION_VERB.search(lowered) and OBSERVATION_CUE.search(lowered):
        return "record_observation", RULE_CONFIDENCE
    # A lone number or "420 g" is probably the answer to a question the system
    # asked, so a weight only counts here when the user also said "weighs" or
    # "weight". Otherwise the dialogue manager decides what the number is for.
    has_data = any(key in entities for key in OBSERVATION_ENTITIES) or (
        ("weight_g" in entities or "weight_candidates" in entities) and WEIGH_WORD.search(lowered)
    )
    if has_data and not question:
        return "record_observation", INFERRED_CONFIDENCE

    return None
