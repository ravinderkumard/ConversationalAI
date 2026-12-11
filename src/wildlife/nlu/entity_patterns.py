"""Vocabulary and regular expressions used by entities.py.

Kept apart from the extraction logic so the word lists and patterns can be
read and changed without wading through the code that uses them.
"""
from __future__ import annotations

import re

ERR_INVALID_DATE = "invalid_date"
ERR_MULTIPLE_WEIGHTS = "multiple_weights"

# ---------------------------------------------------------------- vocabulary

SPECIES_BY_GROUP = {
    "bird": [
        "barn owl", "tawny owl", "owl", "kestrel", "sparrow", "pigeon", "dove",
        "parrot", "crow", "eagle", "hawk", "heron", "duck", "kite", "swallow",
    ],
    "mammal": [
        "squirrel", "hedgehog", "rabbit", "hare", "bat", "fox", "otter",
        "mongoose", "shrew", "mouse",
    ],
    "turtle": ["sea turtle", "green turtle", "turtle", "tortoise", "terrapin"],
}

SPECIES_TO_GROUP = {
    name: group for group, names in SPECIES_BY_GROUP.items() for name in names
}
# Longest first, so "barn owl" is found before "owl".
SPECIES_NAMES = sorted(SPECIES_TO_GROUP, key=len, reverse=True)

MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9, "oct": 10,
    "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
MONTH_RE = "|".join(sorted(MONTHS, key=len, reverse=True))

# ------------------------------------------------------------------ patterns

ID_RE = re.compile(r"\b(brd|mam|trt)\s?[-_ ]?\s?(\d{1,4})\b")

NUM = r"-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
UNIT = r"(?:kilograms?|kilos?|kgs?|grams?|gms?|g)"

TARGET_RE = re.compile(
    rf"\btarget(?:\s+weight)?(?:\s+(?:of|is|at|to|should\s+be))?\s*[:=]?\s*"
    rf"(?<![\w.])({NUM})\s*({UNIT})?(?![\w.])"
)
WEIGHT_UNIT_RE = re.compile(rf"(?<![\w.])({NUM})\s*({UNIT})(?![\w.])")
WEIGHT_CUE_RE = re.compile(
    r"\b(?:weigh\w*|weight)(?:\s+(?:is|was|of|at|to|now|today|currently|about|around|up|down))*"
    rf"\s*[:=]?\s*(?<![\w.])({NUM})(?![\w.])"
)
BARE_NUMBER_RE = re.compile(rf"^\s*({NUM})\s*({UNIT})?\s*[.!]?\s*$")

DATE_ISO = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
DATE_NUMERIC = re.compile(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{4}|\d{2})\b")  # day first
DATE_DAY_MONTH = re.compile(
    rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({MONTH_RE})\b\.?(?:,?\s+(\d{{4}}))?"
)
DATE_MONTH_DAY = re.compile(
    rf"\b({MONTH_RE})\b\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?:,?\s+(\d{{4}}))?"
)
DAY_BEFORE_YESTERDAY = re.compile(r"\bday\s+before\s+yesterday\b")
YESTERDAY = re.compile(r"\byesterday\b")
TOMORROW = re.compile(r"\btomorrow\b")
TODAY = re.compile(r"\b(?:today|this\s+(?:morning|afternoon|evening)|tonight|just\s+now)\b")
DAYS_AGO = re.compile(r"\b(\d{1,3})\s+days?\s+ago\b")

KIND_FLIGHT = re.compile(r"\b(?:flight|fly|flies|flew|flying)\b")
KIND_SWIM = re.compile(r"\b(?:swim|swims|swam|swimming)\b")
KIND_MOBILITY = re.compile(r"\b(?:mobility|walk|walks|walked|walking|mobile)\b")
KIND_MOVEMENT = re.compile(r"\bmovement\b")
TEST_WORD = re.compile(r"\b(?:test|tests|check|trial|assessment)\b")

RESULT_FAIL = re.compile(r"\b(?:fail|failed|fails|failing|unsuccessful)\b|\bnot\s+(?:yet\s+)?pass(?:ed)?\b")
RESULT_PASS = re.compile(r"\b(?:pass|passed|passes|successful|successfully)\b")

FEED_NOT_INDEPENDENT = re.compile(
    r"\bnot\s+(?:yet\s+)?(?:able\s+to\s+)?(?:eat|eating|feed|feeding|fed)\b.*"
    r"\b(?:own|itself|himself|herself|independent|independently|alone|unaided)\b"
    r"|\bcannot\s+(?:eat|feed)\b"
    r"|\b(?:hand|tube|force)[- ]?(?:fed|feeding)\b"
    r"|\bassisted\s+feeding\b"
    r"|\bneeds?\s+(?:help|assistance)\s+(?:with\s+)?(?:eating|feeding)\b"
    r"|\bstill\s+needs?\s+to\s+be\s+fed\b"
    r"|\bnot\s+independent\b"
)
FEED_INDEPENDENT = re.compile(
    r"\b(?:eat|eats|eating|ate|feed|feeds|feeding|fed)\b.*"
    r"\b(?:on\s+(?:its|his|her|their)\s+own|by\s+(?:itself|himself|herself|themselves)|independent|independently|unaided)\b"
    r"|\b(?:self|independent)[- ]?(?:feeding|eating)\b"
)

ADVERSE = re.compile(
    r"\b(?:setback|relapse|relapsed|deteriorat\w*|worsen\w*|got\s+worse|getting\s+worse|regress\w*)\b"
)

REFERS = re.compile(r"\b(?:it|him|her|them|this\s+one|that\s+one|same\s+(?:one|animal))\b")

# "note: x", "note that x", "note for BRD-0007: x"
NOTE_RE = re.compile(r"\bnote(?:\s+(?:for|on|about)\s+[^:]{1,40}(?=:))?\s*(?:that\b|:)\s*(.+)$", re.IGNORECASE)
# The reason ends at a sentence break, or at a comma that starts another field
# ("..., target weight 450 g"), so those values are not swallowed into it.
REASON_RE = re.compile(
    r"\b(?:because|reason(?:\s+for\s+(?:the\s+)?rescue)?\s*(?:is|was|:)|due\s+to|rescued\s+after)\s*:?\s*"
    r"((?:(?!,\s*(?:target|weigh\w*|admitted|intake|today|yesterday|\d))[^.;!?])+)",
    re.IGNORECASE,
)

# A one-word reply to "pass or fail?" or "is it feeding independently?".
BARE_RESULT = re.compile(r"^(?:it\s+)?(pass|passed|fail|failed)\s*[.!]?$")
BARE_FEEDING = re.compile(r"^(not\s+)?(?:yet\s+)?independent(?:ly)?\s*[.!]?$")
