"""Context resolution: which animal does the user mean?

Rules (docs/architecture.md, section 8.3):
  1. an animal ID in the message wins;
  2. a species word ("the turtle") selects the animal only if exactly one
     matches, otherwise the user is asked;
  3. with no reference ("it"), the current animal is used;
  4. otherwise the user is asked.
This module only reads. It never changes records.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Optional

from wildlife.contracts import DomainPort, UnknownAnimal

REFERENCE_KEYS = ("animal_id", "animal_ids", "species", "animal_group")

# "turtle" is used for every animal of the turtle group, including tortoises.
_GROUP_WORDS = {"turtle"}

_ORDINALS = {"first": 0, "second": 1, "third": 2, "fourth": 3, "fifth": 4, "last": -1}


@dataclass
class Resolution:
    animal_id: Optional[str] = None
    candidates: list[str] = field(default_factory=list)  # ask the user to choose
    unknown: Optional[str] = None  # an ID or species that is not registered


def reference_from(entities: dict) -> dict:
    """The parts of a message that point at an animal."""
    ref = {k: entities[k] for k in REFERENCE_KEYS if k in entities}
    # In "note: scared of the crow", the crow is not the animal being discussed.
    note = str(entities.get("note", "")).lower()
    if note and "animal_id" not in ref and ref.get("species", "\0") in note:
        ref.pop("species")
        ref.pop("animal_group", None)
    return ref


def _matching(ref: dict, domain: DomainPort) -> Optional[list[str]]:
    """IDs matching a species or group word, or None if there is no such word."""
    species, group = ref.get("species"), ref.get("animal_group")
    if species and species not in _GROUP_WORDS:
        return [a.animal_id for a in domain.find_animals(species=species)]
    if group:
        return [a.animal_id for a in domain.find_animals(group=group)]
    return None


def resolve(ref: dict, current_animal_id: Optional[str], domain: DomainPort) -> Resolution:
    if "animal_ids" in ref:
        return Resolution(candidates=list(ref["animal_ids"]))

    if "animal_id" in ref:
        try:
            return Resolution(animal_id=domain.get_animal(ref["animal_id"]).animal_id)
        except UnknownAnimal:
            return Resolution(unknown=ref["animal_id"])

    matches = _matching(ref, domain)
    if matches is not None:
        if len(matches) == 1:
            return Resolution(animal_id=matches[0])
        if matches:
            return Resolution(candidates=matches)
        return Resolution(unknown=ref.get("species") or ref.get("animal_group"))

    return Resolution(animal_id=current_animal_id)


def choose(text: str, entities: dict, candidates: list[str], domain: DomainPort) -> Resolution:
    """Read the answer to "which animal do you mean?"."""
    if "animal_id" in entities:
        return resolve({"animal_id": entities["animal_id"]}, None, domain)

    words = text.lower().strip(" .!").split()
    if candidates:
        for word, index in _ORDINALS.items():
            if word in words and index < len(candidates):
                return Resolution(animal_id=candidates[index])
        number = entities.get("number")
        if number is not None and number.is_integer() and 1 <= number <= len(candidates):
            return Resolution(animal_id=candidates[int(number) - 1])

    matches = _matching(entities, domain)
    if matches:
        narrowed = [m for m in matches if m in candidates] or matches
        if len(narrowed) == 1:
            return Resolution(animal_id=narrowed[0])
        return Resolution(candidates=narrowed)
    return Resolution()
