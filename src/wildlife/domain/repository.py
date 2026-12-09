"""SQLite access. All SQL in the project is in this file and schema.sql.

Every operation opens its own connection, so the repository can be shared by
the API's worker threads. ``write()`` is one transaction: it commits when the
block finishes and rolls back on any exception. Database errors are turned
into ``StorageUnavailable``.

``read_only=True`` opens the database so that every write fails. It is used to
demonstrate scenario N5 (database cannot be written).
"""
from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Iterator, Optional

from wildlife.contracts import Animal, StorageUnavailable

SCHEMA_PATH = Path(__file__).with_name("schema.sql")
TABLES = ("audit_log", "session", "recommendation", "clearance", "observation", "animal")


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def _animal(row: sqlite3.Row) -> Animal:
    return Animal(**{key: row[key] for key in row.keys()})


class Repository:
    def __init__(self, path: str | Path, read_only: bool = False) -> None:
        self.path = Path(path)
        self.read_only = read_only

    # ----------------------------------------------------------- connections

    def _connect(self) -> sqlite3.Connection:
        uri = self.path.resolve().as_uri() + ("?mode=ro" if self.read_only else "?mode=rwc")
        conn = sqlite3.connect(uri, uri=True, timeout=5.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn

    @contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        try:
            conn = self._connect()
            try:
                yield conn
            finally:
                conn.close()
        except sqlite3.Error as exc:
            raise StorageUnavailable(str(exc)) from exc

    @contextmanager
    def write(self) -> Iterator[sqlite3.Connection]:
        with self.read() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                yield conn
                conn.execute("COMMIT")
            except BaseException:
                if conn.in_transaction:
                    conn.execute("ROLLBACK")
                raise

    def init_schema(self, reset: bool = False) -> None:
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise StorageUnavailable(str(exc)) from exc
        with self.read() as conn:
            if reset:
                for table in TABLES:
                    conn.execute(f"DROP TABLE IF EXISTS {table}")
            conn.executescript(SCHEMA_PATH.read_text(encoding="utf-8"))

    # --------------------------------------------------------------- animals

    def get_animal(self, conn: sqlite3.Connection, animal_id: str) -> Optional[Animal]:
        row = conn.execute("SELECT * FROM animal WHERE animal_id = ?", (animal_id,)).fetchone()
        return _animal(row) if row else None

    def list_animals(self, conn: sqlite3.Connection) -> list[Animal]:
        rows = conn.execute("SELECT * FROM animal ORDER BY animal_id").fetchall()
        return [_animal(row) for row in rows]

    def next_animal_id(self, conn: sqlite3.Connection, prefix: str) -> str:
        row = conn.execute(
            "SELECT MAX(CAST(substr(animal_id, 5) AS INTEGER)) FROM animal WHERE animal_id LIKE ?",
            (prefix + "-%",),
        ).fetchone()
        return f"{prefix}-{(row[0] or 0) + 1:04d}"

    def add_animal(self, conn: sqlite3.Connection, animal: Animal) -> None:
        conn.execute(
            "INSERT INTO animal VALUES (?, ?, ?, ?, ?, ?, ?)",
            (animal.animal_id, animal.species, animal.animal_group, animal.intake_date,
             animal.intake_weight_g, animal.target_weight_g, animal.rescue_reason),
        )

    # ----------------------------------------------- observations, clearance

    def _next_seq(self, conn: sqlite3.Connection) -> int:
        """One increasing number shared by observations and clearances."""
        return conn.execute(
            "SELECT COALESCE(MAX(event_seq), 0) + 1 FROM "
            "(SELECT event_seq FROM observation UNION ALL SELECT event_seq FROM clearance)"
        ).fetchone()[0]

    def add_observation(
        self, conn: sqlite3.Connection, animal_id: str, observed_on: str,
        kind: str, value: str, adverse: bool, role: str,
    ) -> None:
        conn.execute(
            "INSERT INTO observation (animal_id, event_seq, observed_on, kind, value, adverse,"
            " recorded_by_role) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (animal_id, self._next_seq(conn), observed_on, kind, value, int(adverse), role),
        )

    def observations(self, conn: sqlite3.Connection, animal_id: str) -> list[sqlite3.Row]:
        return conn.execute(
            "SELECT * FROM observation WHERE animal_id = ? ORDER BY observed_on, event_seq",
            (animal_id,),
        ).fetchall()

    def add_clearance(self, conn: sqlite3.Connection, animal_id: str, decision: str, role: str) -> None:
        conn.execute(
            "INSERT INTO clearance (animal_id, event_seq, decision, recorded_by_role, created_at)"
            " VALUES (?, ?, ?, ?, ?)",
            (animal_id, self._next_seq(conn), decision, role, _now()),
        )

    def clearances(self, conn: sqlite3.Connection, animal_id: str) -> list[sqlite3.Row]:
        return conn.execute(
            "SELECT * FROM clearance WHERE animal_id = ? ORDER BY event_seq", (animal_id,)
        ).fetchall()

    # ------------------------------------------------------- recommendations

    def add_recommendation(self, conn: sqlite3.Connection, animal_id: str) -> None:
        conn.execute(
            "INSERT INTO recommendation (animal_id, state, created_at) VALUES (?, 'pending_approval', ?)",
            (animal_id, _now()),
        )

    def latest_recommendation(self, conn: sqlite3.Connection, animal_id: str) -> Optional[str]:
        row = conn.execute(
            "SELECT state FROM recommendation WHERE animal_id = ? ORDER BY id DESC LIMIT 1",
            (animal_id,),
        ).fetchone()
        return row["state"] if row else None

    def close_recommendation(self, conn: sqlite3.Connection, animal_id: str, state: str) -> None:
        conn.execute(
            "UPDATE recommendation SET state = ?, decided_at = ?"
            " WHERE animal_id = ? AND state = 'pending_approval'",
            (state, _now(), animal_id),
        )

    def pending_recommendations(self, conn: sqlite3.Connection) -> list[str]:
        rows = conn.execute(
            "SELECT animal_id FROM recommendation WHERE state = 'pending_approval' ORDER BY id"
        ).fetchall()
        return [row["animal_id"] for row in rows]

    # ------------------------------------------------------------ audit log

    def add_audit(
        self, conn: sqlite3.Connection, animal_id: Optional[str], action: str, status: str, detail: str
    ) -> None:
        conn.execute(
            "INSERT INTO audit_log (animal_id, action, status, detail, created_at) VALUES (?, ?, ?, ?, ?)",
            (animal_id, action, status, detail, _now()),
        )

    # ------------------------------------- session state (SessionBackend)

    def load_session(self, session_id: str) -> Optional[str]:
        with self.read() as conn:
            row = conn.execute("SELECT state FROM session WHERE session_id = ?", (session_id,)).fetchone()
        return row["state"] if row else None

    def save_session(self, session_id: str, state_json: str) -> None:
        with self.write() as conn:
            conn.execute(
                "INSERT INTO session (session_id, state, updated_at) VALUES (?, ?, ?)"
                " ON CONFLICT (session_id) DO UPDATE SET state = excluded.state,"
                " updated_at = excluded.updated_at",
                (session_id, state_json, _now()),
            )
