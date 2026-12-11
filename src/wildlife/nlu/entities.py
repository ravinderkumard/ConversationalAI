"""Entity extraction with patterns and word lists.

The entity set is small and closed (see docs/architecture.md, section 6.1),
so patterns are enough. Extraction only reports what the user wrote. It does
not check whether a value is acceptable: a weight of -20 g is extracted as
-20 and the domain layer rejects it (scenario N2).

Entity keys returned (all optional):

    animal_id          "BRD-0007"            first animal ID in the message
    animal_ids         ["BRD-0007", ...]     only when more than one
    species            "barn owl"            first species word
    species_all        [...]                 only when more than one
    animal_group       "bird" | "mammal" | "turtle"
    weight_g           365.0                 grams; kg are converted
    weight_candidates  [310.0, 365.0]        when several different weights appear
    target_weight_g    420.0
    unit_assumed       True                  a number was read as grams without a unit
    number             420.0                 the whole message is just a number
    date               "2026-12-03"          ISO date, resolved against `today`
    test_kind          "flight" | "mobility" | "swim" | "swim_mobility" | "movement"
    test_result        "pass" | "fail"
    feeding            "independent" | "not_independent"
    adverse            True                  the user described a setback
    refers_to_current  True                  "it", "him", "that one" ...
    note               free text after "note:" / "note that"
    reason             free text after "because" / "reason is"
"""
from __future__ import annotations

import re
from datetime import date, timedelta
from typing import Optional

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

_SPECIES_TO_GROUP = {
    name: group for group, names in SPECIES_BY_GROUP.items() for name in names
}
# Longest first, so "barn owl" is found before "owl".
_SPECIES_NAMES = sorted(_SPECIES_TO_GROUP, key=len, reverse=True)

_MONTHS = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9, "oct": 10,
    "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
_MONTH_RE = "|".join(sorted(_MONTHS, key=len, reverse=True))

# ------------------------------------------------------------------ patterns

_ID_RE = re.compile(r"\b(brd|mam|trt)\s?[-_ ]?\s?(\d{1,4})\b")

_NUM = r"-?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?"
_UNIT = r"(?:kilograms?|kilos?|kgs?|grams?|gms?|g)"

_TARGET_RE = re.compile(
    rf"\btarget(?:\s+weight)?(?:\s+(?:of|is|at|to|should\s+be))?\s*[:=]?\s*"
    rf"(?<![\w.])({_NUM})\s*({_UNIT})?(?![\w.])"
)
_WEIGHT_UNIT_RE = re.compile(rf"(?<![\w.])({_NUM})\s*({_UNIT})(?![\w.])")
_WEIGHT_CUE_RE = re.compile(
    r"\b(?:weigh\w*|weight)(?:\s+(?:is|was|of|at|to|now|today|currently|about|around|up|down))*"
    rf"\s*[:=]?\s*(?<![\w.])({_NUM})(?![\w.])"
)
_BARE_NUMBER_RE = re.compile(rf"^\s*({_NUM})\s*({_UNIT})?\s*[.!]?\s*$")

_DATE_ISO = re.compile(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b")
_DATE_NUMERIC = re.compile(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{4}|\d{2})\b")  # day first
_DATE_DAY_MONTH = re.compile(
    rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+(?:of\s+)?({_MONTH_RE})\b\.?(?:,?\s+(\d{{4}}))?"
)
_DATE_MONTH_DAY = re.compile(
    rf"\b({_MONTH_RE})\b\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?\b(?:,?\s+(\d{{4}}))?"
)
_DAY_BEFORE_YESTERDAY = re.compile(r"\bday\s+before\s+yesterday\b")
_YESTERDAY = re.compile(r"\byesterday\b")
_TOMORROW = re.compile(r"\btomorrow\b")
_TODAY = re.compile(r"\b(?:today|this\s+(?:morning|afternoon|evening)|tonight|just\s+now)\b")
_DAYS_AGO = re.compile(r"\b(\d{1,3})\s+days?\s+ago\b")

_KIND_FLIGHT = re.compile(r"\b(?:flight|fly|flies|flew|flying)\b")
_KIND_SWIM = re.compile(r"\b(?:swim|swims|swam|swimming)\b")
_KIND_MOBILITY = re.compile(r"\b(?:mobility|walk|walks|walked|walking|mobile)\b")
_KIND_MOVEMENT = re.compile(r"\bmovement\b")
_TEST_WORD = re.compile(r"\b(?:test|tests|check|trial|assessment)\b")

_RESULT_FAIL = re.compile(r"\b(?:fail|failed|fails|failing|unsuccessful)\b|\bnot\s+(?:yet\s+)?pass(?:ed)?\b")
_RESULT_PASS = re.compile(r"\b(?:pass|passed|passes|successful|successfully)\b")

_FEED_NOT_INDEPENDENT = re.compile(
    r"\bnot\s+(?:yet\s+)?(?:able\s+to\s+)?(?:eat|eating|feed|feeding|fed)\b.*"
    r"\b(?:own|itself|himself|herself|independent|independently|alone|unaided)\b"
    r"|\bcannot\s+(?:eat|feed)\b"
    r"|\b(?:hand|tube|force)[- ]?(?:fed|feeding)\b"
    r"|\bassisted\s+feeding\b"
    r"|\bneeds?\s+(?:help|assistance)\s+(?:with\s+)?(?:eating|feeding)\b"
    r"|\bstill\s+needs?\s+to\s+be\s+fed\b"
    r"|\bnot\s+independent\b"
)
_FEED_INDEPENDENT = re.compile(
    r"\b(?:eat|eats|eating|ate|feed|feeds|feeding|fed)\b.*"
    r"\b(?:on\s+(?:its|his|her|their)\s+own|by\s+(?:itself|himself|herself|themselves)|independent|independently|unaided)\b"
    r"|\b(?:self|independent)[- ]?(?:feeding|eating)\b"
)

_ADVERSE = re.compile(
    r"\b(?:setback|relapse|relapsed|deteriorat\w*|worsen\w*|got\s+worse|getting\s+worse|regress\w*)\b"
)

_REFERS = re.compile(r"\b(?:it|him|her|them|this\s+one|that\s+one|same\s+(?:one|animal))\b")

# "note: x", "note that x", "note for BRD-0007: x"
_NOTE_RE = re.compile(r"\bnote(?:\s+(?:for|on|about)\s+[^:]{1,40}(?=:))?\s*(?:that\b|:)\s*(.+)$", re.IGNORECASE)
# The reason ends at a sentence break, or at a comma that starts another field
# ("..., target weight 450 g"), so those values are not swallowed into it.
_REASON_RE = re.compile(
    r"\b(?:because|reason(?:\s+for\s+(?:the\s+)?rescue)?\s*(?:is|was|:)|due\s+to|rescued\s+after)\s*:?\s*"
    r"((?:(?!,\s*(?:target|weigh\w*|admitted|intake|today|yesterday|\d))[^.;!?])+)",
    re.IGNORECASE,
)


# ------------------------------------------------------------------- helpers

def _mask(text: str, start: int, end: int) -> str:
    """Blank out a matched span so later patterns cannot reuse its digits."""
    return text[:start] + " " * (end - start) + text[end:]


def _to_float(number: str) -> float:
    return float(number.replace(",", ""))


def _to_grams(number: str, unit: Optional[str]) -> float:
    value = _to_float(number)
    if unit and unit.startswith("k"):
        value *= 1000
    return round(value, 3)


def _make_date(year: int, month: int, day: int) -> Optional[date]:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def _year(raw: Optional[str], today: date) -> int:
    if raw is None:
        return today.year
    year = int(raw)
    return 2000 + year if year < 100 else year


# -------------------------------------------------------- individual extractors

def _extract_ids(work: str, entities: dict) -> str:
    ids: list[str] = []
    for match in _ID_RE.finditer(work):
        animal_id = f"{match.group(1).upper()}-{int(match.group(2)):04d}"
        if animal_id not in ids:
            ids.append(animal_id)
    if ids:
        entities["animal_id"] = ids[0]
        if len(ids) > 1:
            entities["animal_ids"] = ids
    return _ID_RE.sub(lambda m: " " * len(m.group(0)), work)


def _extract_dates(work: str, today: date, entities: dict, errors: list[str]) -> str:
    """Find one date. Earlier patterns win; matched text is masked."""
    found: Optional[date] = None
    invalid = False

    def take(match: re.Match, parsed: Optional[date]) -> None:
        nonlocal work, found, invalid
        work = _mask(work, match.start(), match.end())
        if parsed is None:
            invalid = True
        elif found is None:
            found = parsed

    for m in list(_DATE_ISO.finditer(work)):
        take(m, _make_date(int(m.group(1)), int(m.group(2)), int(m.group(3))))
    for m in list(_DATE_NUMERIC.finditer(work)):
        take(m, _make_date(_year(m.group(3), today), int(m.group(2)), int(m.group(1))))
    for m in list(_DATE_DAY_MONTH.finditer(work)):
        take(m, _make_date(_year(m.group(3), today), _MONTHS[m.group(2)], int(m.group(1))))
    for m in list(_DATE_MONTH_DAY.finditer(work)):
        take(m, _make_date(_year(m.group(3), today), _MONTHS[m.group(1)], int(m.group(2))))

    # "tomorrow" is reported as a future date so that the domain layer rejects it
    # instead of the observation being silently dated today.
    for pattern, offset in ((_DAY_BEFORE_YESTERDAY, 2), (_YESTERDAY, 1), (_TODAY, 0), (_TOMORROW, -1)):
        m = pattern.search(work)
        if m:
            take(m, today - timedelta(days=offset))
    m = _DAYS_AGO.search(work)
    if m:
        take(m, today - timedelta(days=int(m.group(1))))

    if found is not None:
        entities["date"] = found.isoformat()
    if invalid:
        errors.append(ERR_INVALID_DATE)
    return work


def _extract_weights(work: str, entities: dict, errors: list[str]) -> str:
    # 1. "target 420 g" first, so it is not read as the animal's weight.
    m = _TARGET_RE.search(work)
    if m:
        entities["target_weight_g"] = _to_grams(m.group(1), m.group(2))
        if not m.group(2):
            entities["unit_assumed"] = True
        work = _mask(work, m.start(), m.end())

    # 2. numbers that carry a unit.
    values: list[float] = []
    for m in list(_WEIGHT_UNIT_RE.finditer(work)):
        values.append(_to_grams(m.group(1), m.group(2)))
        work = _mask(work, m.start(), m.end())

    # 3. a number after "weighs" / "weight is" with no unit: read as grams.
    if not values:
        m = _WEIGHT_CUE_RE.search(work)
        if m:
            values.append(_to_grams(m.group(1), None))
            entities["unit_assumed"] = True
            work = _mask(work, m.start(), m.end())

    distinct = sorted(set(values), key=values.index)
    if len(distinct) == 1:
        entities["weight_g"] = distinct[0]
    elif len(distinct) > 1:
        # Ambiguous: do not guess. The dialogue layer asks which one is meant.
        entities["weight_candidates"] = distinct
        errors.append(ERR_MULTIPLE_WEIGHTS)
    return work


def _extract_species(lowered: str, entities: dict) -> None:
    work = lowered
    hits: list[tuple[int, str]] = []
    for name in _SPECIES_NAMES:
        for m in re.finditer(rf"\b{name}(?:s|es)?\b", work):
            hits.append((m.start(), name))
            work = _mask(work, m.start(), m.end())
    hits.sort()  # by position in the message
    species = list(dict.fromkeys(name for _, name in hits))
    if species:
        entities["species"] = species[0]
        if len(species) > 1:
            entities["species_all"] = species
        entities["animal_group"] = _SPECIES_TO_GROUP[species[0]]
    elif re.search(r"\bbirds?\b", lowered):
        entities["animal_group"] = "bird"
    elif re.search(r"\bmammals?\b", lowered):
        entities["animal_group"] = "mammal"


def _extract_test(lowered: str, entities: dict) -> None:
    flight = bool(_KIND_FLIGHT.search(lowered))
    swim = bool(_KIND_SWIM.search(lowered))
    mobility = bool(_KIND_MOBILITY.search(lowered))
    movement = bool(_KIND_MOVEMENT.search(lowered))
    if swim and mobility:
        kind = "swim_mobility"
    elif flight:
        kind = "flight"
    elif swim:
        kind = "swim"
    elif mobility:
        kind = "mobility"
    elif movement:
        kind = "movement"
    else:
        kind = None
    if kind:
        entities["test_kind"] = kind

    # A pass/fail word only counts as a test result when a test is mentioned.
    if kind or _TEST_WORD.search(lowered):
        if _RESULT_FAIL.search(lowered):
            entities["test_result"] = "fail"  # a mixed message is read as the cautious one
        elif _RESULT_PASS.search(lowered):
            entities["test_result"] = "pass"


# A one-word reply to "pass or fail?" or "is it feeding independently?".
_BARE_RESULT = re.compile(r"^(?:it\s+)?(pass|passed|fail|failed)\s*[.!]?$")
_BARE_FEEDING = re.compile(r"^(not\s+)?(?:yet\s+)?independent(?:ly)?\s*[.!]?$")


def _extract_bare_answers(lowered: str, entities: dict) -> None:
    result = _BARE_RESULT.match(lowered)
    if result:
        entities["test_result"] = "pass" if result.group(1).startswith("pass") else "fail"
    feeding = _BARE_FEEDING.match(lowered)
    if feeding:
        entities["feeding"] = "not_independent" if feeding.group(1) else "independent"


def _extract_feeding(lowered: str, entities: dict) -> None:
    if _FEED_NOT_INDEPENDENT.search(lowered):
        entities["feeding"] = "not_independent"
    elif _FEED_INDEPENDENT.search(lowered):
        entities["feeding"] = "independent"


# ------------------------------------------------------------------- public

def extract_entities(
    lowered: str, original: str, today: date
) -> tuple[dict, list[str]]:
    """Extract entities from one cleaned message.

    ``lowered`` is the lower-cased text with contractions expanded;
    ``original`` keeps the user's capitalisation for free-text fields.
    Returns ``(entities, errors)``.
    """
    entities: dict = {}
    errors: list[str] = []

    # Order matters: each step blanks out what it used.
    work = _extract_ids(lowered, entities)
    work = _extract_dates(work, today, entities, errors)
    work = _extract_weights(work, entities, errors)

    bare = _BARE_NUMBER_RE.match(work if work.strip() else "")
    if bare is None:
        bare = _BARE_NUMBER_RE.match(lowered)
    if bare and "weight_g" not in entities and "target_weight_g" not in entities:
        entities["number"] = _to_float(bare.group(1))

    _extract_species(lowered, entities)
    _extract_test(lowered, entities)
    _extract_feeding(lowered, entities)
    _extract_bare_answers(lowered, entities)

    if _ADVERSE.search(lowered):
        entities["adverse"] = True
    if _REFERS.search(lowered):
        entities["refers_to_current"] = True

    note = _NOTE_RE.search(original)
    if note:
        entities["note"] = note.group(1).strip()[:300]
    reason = _REASON_RE.search(original)
    if reason:
        entities["reason"] = reason.group(1).strip()[:200]

    return entities, errors
