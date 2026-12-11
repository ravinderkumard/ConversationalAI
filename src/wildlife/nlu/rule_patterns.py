"""Patterns and settings used by intent_rules.py.

The order of the rules is decided in match_rules(); this file only holds
the patterns, so it can be read without the matching logic around it.
"""
from __future__ import annotations

import re

RULE_CONFIDENCE = 1.0
INFERRED_CONFIDENCE = 0.8


def compile_pattern(pattern: str) -> re.Pattern:
    return re.compile(pattern)


RECORD_VERB = compile_pattern(r"\b(?:record|log|note|noted|add|enter)\b")

CANCEL = compile_pattern(
    r"^(?:cancel|never\s*mind|forget\s+it|stop|abort|start\s+over|reset)\b"
    r"|\b(?:cancel|forget)\s+(?:that|this|it)\b"
)
CONFIRM = compile_pattern(
    r"^(?:yes|yeah|yep|yup|y|ok|okay|sure|confirm|confirmed|correct|right"
    r"|that\s+is\s+(?:right|correct)|go\s+ahead|do\s+it|sounds\s+good)"
    r"(?:\s+(?:please|thanks|thank\s+you|do\s+it|go\s+ahead))?\s*[.!]?$"
)
DENY = compile_pattern(
    r"^(?:no|nope|nah|n|not\s+really|wrong|incorrect|that\s+is\s+(?:wrong|not\s+(?:right|correct))"
    r"|no\s+thanks|no\s+thank\s+you)\s*[.!]?$"
)
HELP = compile_pattern(
    r"^help\b|\bcan\s+you\s+help\b|\bhelp\s+me\b|\bwhat\s+can\s+you\s+do\b|\bwhat\s+do\s+you\s+do\b"
    r"|\bhow\s+(?:do\s+i\s+use|does\s+this\s+work)\b|\bshow\s+(?:me\s+)?(?:the\s+)?commands\b"
    # A message that is only a greeting is answered with the list of capabilities.
    r"|^(?:hi|hello|hey|hiya|good\s+(?:morning|afternoon|evening))(?:\s+there)?\s*[.!]?$"
)
OUT_OF_SCOPE_MEDICAL = compile_pattern(
    r"\b(?:dose|doses|dosage|dosing|antibiotics?|medication|medications|medicine|medicines"
    r"|drugs?|painkillers?|injections?|inject|surgery|diagnos\w*|prescri\w*|vaccin\w*"
    r"|sedat\w*|euthan\w*|symptoms?|treat|cure|heal)\b"
    r"|\bwhat\s+should\s+i\s+feed\b|\bhow\s+much\s+(?:food\s+)?should\b"
)
OUT_OF_SCOPE_GENERAL = compile_pattern(
    r"\b(?:weather|joke|poem|recipe|stocks?|football|cricket|news|movie|song|capital\s+of)\b"
)
APPROVE = compile_pattern(r"\b(?:approve|approved|approving|sign\s*off)\b")
MEDICAL_CONTEXT = compile_pattern(r"\bclear\w*\b|\bmedical\w*\b|\bhealth\w*\b")
REJECT = compile_pattern(
    r"\b(?:reject|rejected|rejecting|decline|turn\s+down)\b.*\b(?:release|recommendation|it|that|this)\b"
    r"|\b(?:deny|do\s+not\s+approve)\b.*\b(?:release|recommendation)\b"
)
REFUSE_CLEARANCE = compile_pattern(
    r"\b(?:refuse|withhold|withdraw|revoke)\b.*\bclear"
    r"|\b(?:do\s+not|cannot|not)\s+(?:yet\s+)?clear\b"
    r"|\bnot\s+(?:yet\s+)?cleared\b"
    r"|\bno\s+clearance\b"
    r"|\bdeny\b.*\bclearance\b"
)
GRANT_CLEARANCE = compile_pattern(
    r"^(?:i\s+|we\s+)?(?:hereby\s+)?(?:clear|grant)\b"
    r"|\b(?:i|we)\s+(?:clear|grant)\b"
    r"|\bclearance\s+(?:granted|given|approved|recorded)\b"
    r"|\b(?:record|grant|give|enter|approve)\s+(?:the\s+)?(?:veterinary\s+|vet\s+)?clearance\b"
)
REQUEST_RELEASE_VERB = compile_pattern(
    r"\b(?:recommend|propose|suggest|put\s+forward|raise|submit|request|initiate|prepare)\b"
    r".*\b(?:release|releasing)\b"
    r"|\bput\b.*\bforward\b.*\brelease\b"
    r"|\b(?:want|need|would\s+like|plan|going)\s+to\s+(?:release|let\s+go)\b"
)
RELEASE_IMPERATIVE = compile_pattern(r"^(?:please\s+)?(?:release|let\s+go|set\s+free)\b")
REGISTER = compile_pattern(
    r"\b(?:register|admit)\b"
    r"|\bnew\s+(?:intake|arrival|rescue|patient)\b"
    r"|\bjust\s+(?:got|received|rescued|brought|found)\b"
    r"|\bwe\s+(?:got|received|rescued|took\s+in|have\s+received)\b"
    r"|\bbrought\s+in\b|\btook\s+in\b"
    r"|\blog\s+(?:a\s+)?new\b|\badd\s+(?:a\s+)?new\b"
)
SHOW_HISTORY = compile_pattern(
    r"\bhistory\b|\btimeline\b|\blog\s+of\b|\bwhat\s+happened\b"
    r"|\b(?:show|list|view|see|display|give|get|pull\s+up)\b.*\b(?:records|observations|entries|notes)\b"
    r"|\ball\s+(?:observations|records|entries)\b"
)
CHECK_READINESS = compile_pattern(
    r"\b(?:ready|readiness|eligible)\b"
    r"|\bfit\s+(?:for|to\s+be)\s+release"
    r"|\bstatus\b"
    r"|\b(?:what|which)\b.*\b(?:checks?|missing|left|outstanding|remaining|open|incomplete)\b"
    r"|\bcan\s+(?:we|i|it|he|she|they)\b.*\brelease"
    r"|\bcan\b.*\bbe\s+released\b"
    r"|\b(?:is|has|does|have)\b.*\b(?:clearance|cleared)\b"
    r"|\bhow\s+(?:is|are)\b.*\bdoing\b"
)
LIST_ANIMALS = compile_pattern(
    r"\b(?:list|show|display|see|view|give)\b.*\b(?:animals|patients|birds|mammals|turtles|rescues|residents)\b"
    r"|\bwhich\s+animals\b|\bwhat\s+animals\b|\bhow\s+many\s+animals\b"
    r"|\banimals\s+(?:currently\s+)?in\s+care\b|\bwho\s+is\s+(?:currently\s+)?in\s+care\b"
)
OBSERVATION_VERB = compile_pattern(r"\b(?:update|record|log|add|note|noted|enter)\b")
OBSERVATION_CUE = compile_pattern(
    r"\b(?:weight|weigh\w*|passed|failed|pass|fail|test|eating|feeding|fed|note|observation)\b|\d"
)

OBSERVATION_ENTITIES = ("test_result", "feeding", "note", "adverse")
WEIGH_WORD = compile_pattern(r"\bweigh\w*\b|\bweight\b")
