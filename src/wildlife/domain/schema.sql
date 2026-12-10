PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS animals (
    animal_id TEXT PRIMARY KEY,
    species TEXT NOT NULL,
    animal_group TEXT NOT NULL,
    intake_date TEXT NOT NULL,
    intake_weight_g REAL NOT NULL,
    target_weight_g REAL NOT NULL,
    rescue_reason TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    animal_id TEXT NOT NULL,
    event_seq INTEGER NOT NULL,
    observed_on TEXT NOT NULL,
    kind TEXT NOT NULL,
    value TEXT NOT NULL,
    adverse INTEGER NOT NULL DEFAULT 0,
    recorded_by_role TEXT NOT NULL,
    FOREIGN KEY(animal_id) REFERENCES animals(animal_id)
);

CREATE TABLE IF NOT EXISTS clearances (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    animal_id TEXT NOT NULL,
    event_seq INTEGER NOT NULL,
    decision TEXT NOT NULL,
    recorded_by_role TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY(animal_id) REFERENCES animals(animal_id)
);

CREATE TABLE IF NOT EXISTS recommendations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    animal_id TEXT NOT NULL,
    state TEXT NOT NULL,
    created_at TEXT NOT NULL,
    decided_at TEXT,
    FOREIGN KEY(animal_id) REFERENCES animals(animal_id)
);

CREATE TABLE IF NOT EXISTS audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    animal_id TEXT,
    action TEXT NOT NULL,
    status TEXT NOT NULL,
    detail TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS sessions (
    session_id TEXT PRIMARY KEY,
    state_json TEXT NOT NULL
);
