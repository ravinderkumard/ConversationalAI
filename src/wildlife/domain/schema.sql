-- Figure 6 of docs/architecture.md. History tables are only ever appended to.

CREATE TABLE IF NOT EXISTS animal (
    animal_id       TEXT PRIMARY KEY,
    species         TEXT NOT NULL,
    animal_group    TEXT NOT NULL CHECK (animal_group IN ('bird', 'mammal', 'turtle')),
    intake_date     TEXT NOT NULL,
    intake_weight_g REAL NOT NULL CHECK (intake_weight_g > 0),
    target_weight_g REAL NOT NULL CHECK (target_weight_g > 0),
    rescue_reason   TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS observation (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    animal_id        TEXT NOT NULL REFERENCES animal (animal_id),
    event_seq        INTEGER NOT NULL UNIQUE,
    observed_on      TEXT NOT NULL,
    kind             TEXT NOT NULL CHECK (kind IN
                        ('weight', 'flight', 'mobility', 'swim', 'swim_mobility', 'feeding', 'note')),
    value            TEXT NOT NULL,
    adverse          INTEGER NOT NULL DEFAULT 0,
    recorded_by_role TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS clearance (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    animal_id        TEXT NOT NULL REFERENCES animal (animal_id),
    event_seq        INTEGER NOT NULL UNIQUE,
    decision         TEXT NOT NULL CHECK (decision IN ('granted', 'refused')),
    recorded_by_role TEXT NOT NULL,
    created_at       TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS recommendation (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    animal_id  TEXT NOT NULL REFERENCES animal (animal_id),
    state      TEXT NOT NULL CHECK (state IN ('pending_approval', 'approved', 'rejected', 'withdrawn')),
    created_at TEXT NOT NULL,
    decided_at TEXT
);

-- At most one open recommendation per animal, enforced by the database.
CREATE UNIQUE INDEX IF NOT EXISTS one_pending_recommendation
    ON recommendation (animal_id) WHERE state = 'pending_approval';

-- animal_id has no foreign key: failed requests for unknown animals are logged too.
CREATE TABLE IF NOT EXISTS audit_log (
    id         INTEGER PRIMARY KEY AUTOINCREMENT,
    animal_id  TEXT,
    action     TEXT NOT NULL,
    status     TEXT NOT NULL,
    detail     TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS session (
    session_id TEXT PRIMARY KEY,
    state      TEXT NOT NULL,
    updated_at TEXT NOT NULL
);
