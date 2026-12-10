from __future__ import annotations

import sqlite3
from pathlib import Path
from typing import Iterable

from wildlife.contracts import StorageUnavailable, UnknownAnimal


class Repository:
    def __init__(self, db_path: str, read_only: bool = False) -> None:
        self.db_path = str(db_path)
        self.read_only = read_only
        if not read_only:
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        self.init_schema() if not read_only else None

    def connect(self) -> sqlite3.Connection:
        try:
            if self.read_only:
                conn = sqlite3.connect(f"file:{Path(self.db_path).as_posix()}?mode=ro", uri=True)
            else:
                conn = sqlite3.connect(self.db_path)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON")
            return conn
        except sqlite3.Error as exc:
            raise StorageUnavailable(str(exc)) from exc

    def init_schema(self) -> None:
        if self.read_only:
            return
        schema = Path(__file__).with_name("schema.sql").read_text(encoding="utf-8")
        conn = self.connect()
        try:
            conn.executescript(schema)
        except sqlite3.Error as exc:
            raise StorageUnavailable(str(exc)) from exc
        finally:
            conn.close()

    def load_session(self, session_id: str) -> str | None:
        conn = self.connect()
        try:
            row = conn.execute("SELECT state_json FROM sessions WHERE session_id=?", (session_id,)).fetchone()
            return None if row is None else row["state_json"]
        except sqlite3.Error as exc:
            raise StorageUnavailable(str(exc)) from exc
        finally:
            conn.close()

    def save_session(self, session_id: str, state_json: str) -> None:
        if self.read_only:
            raise StorageUnavailable("Database is read-only")
        conn = self.connect()
        try:
            conn.execute("INSERT INTO sessions(session_id,state_json) VALUES(?,?) ON CONFLICT(session_id) DO UPDATE SET state_json=excluded.state_json", (session_id, state_json))
            conn.commit()
        except sqlite3.Error as exc:
            raise StorageUnavailable(str(exc)) from exc
        finally:
            conn.close()

    def fetch_one(self, sql: str, params: tuple = ()):
        conn = self.connect()
        try:
            return conn.execute(sql, params).fetchone()
        except sqlite3.Error as exc:
            raise StorageUnavailable(str(exc)) from exc
        finally:
            conn.close()

    def fetch_all(self, sql: str, params: tuple = ()):
        conn = self.connect()
        try:
            return conn.execute(sql, params).fetchall()
        except sqlite3.Error as exc:
            raise StorageUnavailable(str(exc)) from exc
        finally:
            conn.close()

    def execute_many(self, statements: Iterable[tuple[str, tuple]]) -> None:
        if self.read_only:
            raise StorageUnavailable("Database is read-only")
        conn = self.connect()
        try:
            for sql, params in statements:
                conn.execute(sql, params)
            conn.commit()
        except sqlite3.Error as exc:
            conn.rollback()
            raise StorageUnavailable(str(exc)) from exc
        finally:
            conn.close()
