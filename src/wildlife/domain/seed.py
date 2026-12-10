"""Synthetic starting data. No real animals or people.

    python -m wildlife.domain.seed --reset

Dates are relative to ``today`` so the demonstration behaves the same on any
day. The data is arranged for the use cases:
  * the next bird registered becomes BRD-0007 (UC1);
  * MAM-0003 passes C1 to C4 and only lacks clearance (UC5, UC6);
  * two turtles are registered, so "the turtle" is ambiguous (N3).
"""
from __future__ import annotations

import argparse
import os
from datetime import date, timedelta
from typing import Optional

from wildlife.contracts import Animal
from wildlife.domain.repository import Repository

DEFAULT_DB_PATH = "data/wildlife.db"

# (id, species, group, days since intake, intake g, target g, reason)
_ANIMALS = [
    ("BRD-0005", "pigeon", "bird", 6, 250, 300, "entangled in netting"),
    ("BRD-0006", "kestrel", "bird", 25, 160, 200, "wing strain after a window strike"),
    ("MAM-0003", "squirrel", "mammal", 30, 95, 140, "orphaned juvenile, dehydration"),
    ("TRT-0001", "tortoise", "turtle", 16, 520, 550, "minor shell abrasion"),
    ("TRT-0002", "green turtle", "turtle", 45, 4200, 4800, "caught in a fishing line"),
]

# (id, days ago, kind, value, adverse)
_OBSERVATIONS = [
    ("BRD-0006", 3, "weight", "185", True),
    ("BRD-0006", 2, "flight", "fail", True),
    ("MAM-0003", 2, "weight", "145", False),
    ("MAM-0003", 2, "mobility", "pass", False),
    ("MAM-0003", 1, "feeding", "independent", False),
    ("TRT-0001", 2, "weight", "530", True),
    ("TRT-0001", 2, "feeding", "independent", False),
    ("TRT-0002", 1, "swim", "pass", False),
]


def seed(repo: Repository, today: Optional[date] = None, reset: bool = False) -> int:
    """Create the schema and add the synthetic animals if there are none.

    Returns the number of animals added.
    """
    today = today or date.today()
    repo.init_schema(reset=reset)

    def ago(days: int) -> str:
        return (today - timedelta(days=days)).isoformat()

    with repo.write() as conn:
        if repo.list_animals(conn):
            return 0
        for animal_id, species, group, days, weight, target, reason in _ANIMALS:
            repo.add_animal(conn, Animal(animal_id, species, group, ago(days), weight, target, reason))
            repo.add_observation(conn, animal_id, ago(days), "weight", str(weight),
                                 weight < target, "caretaker")
        for animal_id, days, kind, value, adverse in _OBSERVATIONS:
            repo.add_observation(conn, animal_id, ago(days), kind, value, adverse, "caretaker")
    return len(_ANIMALS)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Create the database and load synthetic data.")
    ap.add_argument("--db", default=os.environ.get("WILDLIFE_DB_PATH", DEFAULT_DB_PATH))
    ap.add_argument("--reset", action="store_true", help="delete all records in this database first")
    args = ap.parse_args(argv)
    added = seed(Repository(args.db), reset=args.reset)
    print(f"{args.db}: added {added} synthetic animals" if added else f"{args.db}: already has data")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
