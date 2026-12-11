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

RULE_CONFIDENCE = 1.0
INFERRED_CONFIDENCE = 0.8


def _r(pattern: str) -> re.Pattern:
    return re.compile(pattern)


_RECORD_VERB = _r(r"\b(?:record|log|note|noted|add|enter)\b")

_CANCEL = _r(
    r"^(?:cancel|never\s*mind|forget\s+it|stop|abort|start\s+over|reset)\b"
    r"|\b(?:cancel|forget)\s+(?:that|this|it)\b"
)
_CONFIRM = _r(
    r"^(?:yes|yeah|yep|yup|y|ok|okay|sure|confirm|confirmed|correct|right"
    r"|that\s+is\s+(?:right|correct)|go\s+ahead|do\s+it|sounds\s+good)"
    r"(?:\s+(?:please|thanks|thank\s+you|do\s+it|go\s+ahead))?\s*[.!]?$"
)
_DENY = _r(
    r"^(?:no|nope|nah|n|not\s+really|wrong|incorrect|that\s+is\s+(?:wrong|not\s+(?:right|correct))"
    r"|no\s+thanks|no\s+thank\s+you)\s*[.!]?$"
)
_HELP = _r(
    r"^help\b|\bcan\s+you\s+help\b|\bhelp\s+me\b|\bwhat\s+can\s+you\s+do\b|\bwhat\s+do\s+you\s+do\b"
    r"|\bhow\s+(?:do\s+i\s+use|does\s+this\s+work)\b|\bshow\s+(?:me\s+)?(?:the\s+)?commands\b"
    # A message that is only a greeting is answered with the list of capabilities.
    r"|^(?:hi|hello|hey|hiya|good\s+(?:morning|afternoon|evening))(?:\s+there)?\s*[.!]?$"
)
_OUT_OF_SCOPE_MEDICAL = _r(
    r"\b(?:dose|doses|dosage|dosing|antibiotics?|medication|medications|medicine|medicines"
    r"|drugs?|painkillers?|injections?|inject|surgery|diagnos\w*|prescri\w*|vaccin\w*"
    r"|sedat\w*|euthan\w*|symptoms?|treat|cure|heal)\b"
    r"|\bwhat\s+should\s+i\s+feed\b|\bhow\s+much\s+(?:food\s+)?should\b"
)
_OUT_OF_SCOPE_GENERAL = _r(
    r"\b(?:weather|joke|poem|recipe|stocks?|football|cricket|news|movie|song|capital\s+of)\b"
)
_APPROVE = _r(r"\b(?:approve|approved|approving|sign\s*off)\b")
_MEDICAL_CONTEXT = _r(r"\bclear\w*\b|\bmedical\w*\b|\bhealth\w*\b")
_REJECT = _r(
    r"\b(?:reject|rejected|rejecting|decline|turn\s+down)\b.*\b(?:release|recommendation|it|that|this)\b"
    r"|\b(?:deny|do\s+not\s+approve)\b.*\b(?:release|recommendation)\b"
)
_REFUSE_CLEARANCE = _r(
    r"\b(?:refuse|withhold|withdraw|revoke)\b.*\bclear"
    r"|\b(?:do\s+not|cannot|not)\s+(?:yet\s+)?clear\b"
    r"|\bnot\s+(?:yet\s+)?cleared\b"
    r"|\bno\s+clearance\b"
    r"|\bdeny\b.*\bclearance\b"
)
_GRANT_CLEARANCE = _r(
    r"^(?:i\s+|we\s+)?(?:hereby\s+)?(?:clear|grant)\b"
    r"|\b(?:i|we)\s+(?:clear|grant)\b"
    r"|\bclearance\s+(?:granted|given|approved|recorded)\b"
    r"|\b(?:record|grant|give|enter|approve)\s+(?:the\s+)?(?:veterinary\s+|vet\s+)?clearance\b"
)
_REQUEST_RELEASE_VERB = _r(
    r"\b(?:recommend|propose|suggest|put\s+forward|raise|submit|request|initiate|prepare)\b"
    r".*\b(?:release|releasing)\b"
    r"|\bput\b.*\bforward\b.*\brelease\b"
    r"|\b(?:want|need|would\s+like|plan|going)\s+to\s+(?:release|let\s+go)\b"
)
_RELEASE_IMPERATIVE = _r(r"^(?:please\s+)?(?:release|let\s+go|set\s+free)\b")
_REGISTER = _r(
    r"\b(?:register|admit)\b"
    r"|\bnew\s+(?:intake|arrival|rescue|patient)\b"
    r"|\bjust\s+(?:got|received|rescued|brought|found)\b"
    r"|\bwe\s+(?:got|received|rescued|took\s+in|have\s+received)\b"
    r"|\bbrought\s+in\b|\btook\s+in\b"
    r"|\blog\s+(?:a\s+)?new\b|\badd\s+(?:a\s+)?new\b"
)
_SHOW_HISTORY = _r(
    r"\bhistory\b|\btimeline\b|\blog\s+of\b|\bwhat\s+happened\b"
    r"|\b(?:show|list|view|see|display|give|get|pull\s+up)\b.*\b(?:records|observations|entries|notes)\b"
    r"|\ball\s+(?:observations|records|entries)\b"
)
_CHECK_READINESS = _r(
    r"\b(?:ready|readiness|eligible)\b"
    r"|\bfit\s+(?:for|to\s+be)\s+release"
    r"|\bstatus\b"
    r"|\b(?:what|which)\b.*\b(?:checks?|missing|left|outstanding|remaining|open|incomplete)\b"
    r"|\bcan\s+(?:we|i|it|he|she|they)\b.*\brelease"
    r"|\bcan\b.*\bbe\s+released\b"
    r"|\b(?:is|has|does|have)\b.*\b(?:clearance|cleared)\b"
    r"|\bhow\s+(?:is|are)\b.*\bdoing\b"
)
_LIST_ANIMALS = _r(
    r"\b(?:list|show|display|see|view|give)\b.*\b(?:animals|patients|birds|mammals|turtles|rescues|residents)\b"
    r"|\bwhich\s+animals\b|\bwhat\s+animals\b|\bhow\s+many\s+animals\b"
    r"|\banimals\s+(?:currently\s+)?in\s+care\b|\bwho\s+is\s+(?:currently\s+)?in\s+care\b"
)
_OBSERVATION_VERB = _r(r"\b(?:update|record|log|add|note|noted|enter)\b")
_OBSERVATION_CUE = _r(
    r"\b(?:weight|weigh\w*|passed|failed|pass|fail|test|eating|feeding|fed|note|observation)\b|\d"
)

_OBSERVATION_ENTITIES = ("test_result", "feeding", "note", "adverse")
_WEIGH_WORD = _r(r"\bweigh\w*\b|\bweight\b")


def _is_question(lowered: str) -> bool:
    return lowered.rstrip().endswith("?") or bool(
        re.match(r"^(?:is|are|does|do|did|has|have|can|could|which|what|who|how|when)\b", lowered)
    )


def match_rules(lowered: str, entities: dict) -> Optional[tuple[str, float]]:
    """Return ``(intent, confidence)`` for the first matching rule, else None."""
    question = _is_question(lowered)

    if _CANCEL.search(lowered):
        return "cancel", RULE_CONFIDENCE
    if _CONFIRM.match(lowered):
        return "confirm", RULE_CONFIDENCE
    if _DENY.match(lowered):
        return "deny", RULE_CONFIDENCE
    if _HELP.search(lowered):
        return "help", RULE_CONFIDENCE

    # Medication advice is out of scope, but "record that the vet gave
    # antibiotics" is a legitimate note, so recording verbs are exempt.
    if _OUT_OF_SCOPE_MEDICAL.search(lowered) and not _RECORD_VERB.search(lowered):
        return "out_of_scope", RULE_CONFIDENCE
    if _OUT_OF_SCOPE_GENERAL.search(lowered):
        return "out_of_scope", RULE_CONFIDENCE

    if _REJECT.search(lowered):
        return "reject_release", RULE_CONFIDENCE
    # "sign off" can also mean medical sign-off, which is a clearance, not an approval.
    if _APPROVE.search(lowered) and not _MEDICAL_CONTEXT.search(lowered):
        return "approve_release", RULE_CONFIDENCE
    if _REFUSE_CLEARANCE.search(lowered):
        return "refuse_clearance", RULE_CONFIDENCE
    if _GRANT_CLEARANCE.search(lowered) and not question:
        return "grant_clearance", RULE_CONFIDENCE

    if _REQUEST_RELEASE_VERB.search(lowered) and not question:
        return "request_release", RULE_CONFIDENCE
    if _RELEASE_IMPERATIVE.search(lowered) and not question:
        return "request_release", RULE_CONFIDENCE
    if _REGISTER.search(lowered) and not question:
        return "register_intake", RULE_CONFIDENCE

    if _SHOW_HISTORY.search(lowered):
        return "show_history", RULE_CONFIDENCE
    if _CHECK_READINESS.search(lowered):
        return "check_readiness", RULE_CONFIDENCE
    if _LIST_ANIMALS.search(lowered):
        return "list_animals", RULE_CONFIDENCE

    if _OBSERVATION_VERB.search(lowered) and _OBSERVATION_CUE.search(lowered):
        return "record_observation", RULE_CONFIDENCE
    # A lone number or "420 g" is probably the answer to a question the system
    # asked, so a weight only counts here when the user also said "weighs" or
    # "weight". Otherwise the dialogue manager decides what the number is for.
    has_data = any(key in entities for key in _OBSERVATION_ENTITIES) or (
        ("weight_g" in entities or "weight_candidates" in entities) and _WEIGH_WORD.search(lowered)
    )
    if has_data and not question:
        return "record_observation", INFERRED_CONFIDENCE

    return None
