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

from wildlife.nlu.entity_patterns import (
    ADVERSE,
    BARE_FEEDING,
    BARE_NUMBER_RE,
    BARE_RESULT,
    DATE_DAY_MONTH,
    DATE_ISO,
    DATE_MONTH_DAY,
    DATE_NUMERIC,
    DAYS_AGO,
    DAY_BEFORE_YESTERDAY,
    ERR_INVALID_DATE,
    ERR_MULTIPLE_WEIGHTS,
    FEED_INDEPENDENT,
    FEED_NOT_INDEPENDENT,
    ID_RE,
    KIND_FLIGHT,
    KIND_MOBILITY,
    KIND_MOVEMENT,
    KIND_SWIM,
    MONTHS,
    NOTE_RE,
    REASON_RE,
    REFERS,
    RESULT_FAIL,
    RESULT_PASS,
    SPECIES_NAMES,
    SPECIES_TO_GROUP,
    TARGET_RE,
    TEST_WORD,
    TODAY,
    TOMORROW,
    WEIGHT_CUE_RE,
    WEIGHT_UNIT_RE,
    YESTERDAY,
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
    for match in ID_RE.finditer(work):
        animal_id = f"{match.group(1).upper()}-{int(match.group(2)):04d}"
        if animal_id not in ids:
            ids.append(animal_id)
    if ids:
        entities["animal_id"] = ids[0]
        if len(ids) > 1:
            entities["animal_ids"] = ids
    return ID_RE.sub(lambda m: " " * len(m.group(0)), work)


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

    for m in list(DATE_ISO.finditer(work)):
        take(m, _make_date(int(m.group(1)), int(m.group(2)), int(m.group(3))))
    for m in list(DATE_NUMERIC.finditer(work)):
        take(m, _make_date(_year(m.group(3), today), int(m.group(2)), int(m.group(1))))
    for m in list(DATE_DAY_MONTH.finditer(work)):
        take(m, _make_date(_year(m.group(3), today), MONTHS[m.group(2)], int(m.group(1))))
    for m in list(DATE_MONTH_DAY.finditer(work)):
        take(m, _make_date(_year(m.group(3), today), MONTHS[m.group(1)], int(m.group(2))))

    # "tomorrow" is reported as a future date so that the domain layer rejects it
    # instead of the observation being silently dated today.
    for pattern, offset in ((DAY_BEFORE_YESTERDAY, 2), (YESTERDAY, 1), (TODAY, 0), (TOMORROW, -1)):
        m = pattern.search(work)
        if m:
            take(m, today - timedelta(days=offset))
    m = DAYS_AGO.search(work)
    if m:
        take(m, today - timedelta(days=int(m.group(1))))

    if found is not None:
        entities["date"] = found.isoformat()
    if invalid:
        errors.append(ERR_INVALID_DATE)
    return work


def _extract_weights(work: str, entities: dict, errors: list[str]) -> str:
    # 1. "target 420 g" first, so it is not read as the animal's weight.
    m = TARGET_RE.search(work)
    if m:
        entities["target_weight_g"] = _to_grams(m.group(1), m.group(2))
        if not m.group(2):
            entities["unit_assumed"] = True
        work = _mask(work, m.start(), m.end())

    # 2. numbers that carry a unit.
    values: list[float] = []
    for m in list(WEIGHT_UNIT_RE.finditer(work)):
        values.append(_to_grams(m.group(1), m.group(2)))
        work = _mask(work, m.start(), m.end())

    # 3. a number after "weighs" / "weight is" with no unit: read as grams.
    if not values:
        m = WEIGHT_CUE_RE.search(work)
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
    for name in SPECIES_NAMES:
        for m in re.finditer(rf"\b{name}(?:s|es)?\b", work):
            hits.append((m.start(), name))
            work = _mask(work, m.start(), m.end())
    hits.sort()  # by position in the message
    species = list(dict.fromkeys(name for _, name in hits))
    if species:
        entities["species"] = species[0]
        if len(species) > 1:
            entities["species_all"] = species
        entities["animal_group"] = SPECIES_TO_GROUP[species[0]]
    elif re.search(r"\bbirds?\b", lowered):
        entities["animal_group"] = "bird"
    elif re.search(r"\bmammals?\b", lowered):
        entities["animal_group"] = "mammal"


def _extract_test(lowered: str, entities: dict) -> None:
    flight = bool(KIND_FLIGHT.search(lowered))
    swim = bool(KIND_SWIM.search(lowered))
    mobility = bool(KIND_MOBILITY.search(lowered))
    movement = bool(KIND_MOVEMENT.search(lowered))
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
    if kind or TEST_WORD.search(lowered):
        if RESULT_FAIL.search(lowered):
            entities["test_result"] = "fail"  # a mixed message is read as the cautious one
        elif RESULT_PASS.search(lowered):
            entities["test_result"] = "pass"


def _extract_bare_answers(lowered: str, entities: dict) -> None:
    result = BARE_RESULT.match(lowered)
    if result:
        entities["test_result"] = "pass" if result.group(1).startswith("pass") else "fail"
    feeding = BARE_FEEDING.match(lowered)
    if feeding:
        entities["feeding"] = "not_independent" if feeding.group(1) else "independent"


def _extract_feeding(lowered: str, entities: dict) -> None:
    if FEED_NOT_INDEPENDENT.search(lowered):
        entities["feeding"] = "not_independent"
    elif FEED_INDEPENDENT.search(lowered):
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

    bare = BARE_NUMBER_RE.match(work if work.strip() else "")
    if bare is None:
        bare = BARE_NUMBER_RE.match(lowered)
    if bare and "weight_g" not in entities and "target_weight_g" not in entities:
        entities["number"] = _to_float(bare.group(1))

    _extract_species(lowered, entities)
    _extract_test(lowered, entities)
    _extract_feeding(lowered, entities)
    _extract_bare_answers(lowered, entities)

    if ADVERSE.search(lowered):
        entities["adverse"] = True
    if REFERS.search(lowered):
        entities["refers_to_current"] = True

    note = NOTE_RE.search(original)
    if note:
        entities["note"] = note.group(1).strip()[:300]
    reason = REASON_RE.search(original)
    if reason:
        entities["reason"] = reason.group(1).strip()[:200]

    return entities, errors
