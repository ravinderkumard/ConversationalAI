from __future__ import annotations

from datetime import date, timedelta

from wildlife.domain.repository import Repository

DEFAULT_DB_PATH = "data/wildlife.db"


def seed(repo: Repository, today: date) -> None:
    repo.init_schema()
    existing = repo.fetch_one("SELECT COUNT(*) AS n FROM animals")
    if existing and existing["n"]:
        return
    animals = [
        ("BRD-0006", "kestrel", "bird", (today - timedelta(days=40)).isoformat(), 175.0, 190.0, "injured wing"),
        ("MAM-0003", "hedgehog", "mammal", (today - timedelta(days=35)).isoformat(), 138.0, 145.0, "found near road"),
        ("TRT-0001", "red-eared turtle", "turtle", (today - timedelta(days=50)).isoformat(), 420.0, 500.0, "found after storm"),
        ("TRT-0002", "sea turtle", "turtle", (today - timedelta(days=45)).isoformat(), 780.0, 900.0, "tangled in debris"),
        ("MAM-0001", "squirrel", "mammal", (today - timedelta(days=28)).isoformat(), 260.0, 300.0, "orphaned"),
    ]
    statements = [("INSERT INTO animals VALUES(?,?,?,?,?,?,?)", a) for a in animals]
    observations = []
    seq = 0
    def add(aid, kind, value, days, adverse=0):
        nonlocal seq
        seq += 1
        observations.append((aid, seq, (today-timedelta(days=days)).isoformat(), kind, value, adverse, "system"))
    add("BRD-0006", "weight", "190", 2)
    add("BRD-0006", "flight", "pass", 2)
    add("BRD-0006", "feeding", "independent", 2)
    add("MAM-0003", "weight", "145", 2)
    add("MAM-0003", "mobility", "pass", 2)
    add("MAM-0003", "feeding", "independent", 2)
    add("TRT-0001", "weight", "490", 3)
    add("TRT-0001", "swim_mobility", "pass", 3)
    add("TRT-0001", "feeding", "independent", 3)
    add("TRT-0002", "weight", "820", 4)
    add("TRT-0002", "swim_mobility", "fail", 4)
    add("TRT-0002", "feeding", "independent", 4)
    add("MAM-0001", "weight", "290", 3)
    add("MAM-0001", "mobility", "pass", 3)

    statements += [("INSERT INTO observations(animal_id,event_seq,observed_on,kind,value,adverse,recorded_by_role) VALUES(?,?,?,?,?,?,?)", o) for o in observations]
    seq += 1
    statements.append(("INSERT INTO clearances(animal_id,event_seq,decision,recorded_by_role,created_at) VALUES(?,?,?,?,?)", ("MAM-0003", seq, "granted", "system", today.isoformat())))
    repo.execute_many(statements)
