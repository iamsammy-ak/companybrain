"""SQLite persistence: one database file per data folder, WAL mode, no ORM.

Every call opens a short-lived connection, which keeps the store safe to use from the request thread pool and the
pipeline worker without sharing connection objects across threads. Batch work uses :meth:`Store.tx`, one connection
and one transaction for many statements.

Rows come back as plain dictionaries. Columns listed in :data:`JSON_COLUMNS` hold JSON text and are decoded on the
way out and encoded on the way in, so callers only ever see lists and dictionaries.
"""

from __future__ import annotations

import json
import sqlite3
import threading
import uuid
from collections.abc import Iterable, Iterator, Sequence
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from .schema import SCHEMA, SCHEMA_VERSION, TABLES

#: Column names that always hold JSON (the same meaning in every table that has them).
JSON_COLUMNS = frozenset({
    "keywords", "important_dates", "people", "organisations", "decision_sentences", "unlinked", "counts", "aliases",
    "participants", "topics", "risks", "follow_ups", "project_ids", "employee_ids", "document_ids", "alternatives",
    "affects", "decided_by", "evidence", "record_refs", "categories", "config", "details", "payload", "detail",
    "before_state", "after_state", "expertise", "money", "methods", "highlights", "members",
})


def new_id(prefix: str) -> str:
    """A short random id with a readable prefix, e.g. ``doc_3f9a1c2b7d10``."""
    return f"{prefix}_{uuid.uuid4().hex[:12]}"


def _encode(value: Any) -> Any:
    if isinstance(value, (list, dict, tuple)):
        return json.dumps(value, ensure_ascii=False)
    if isinstance(value, bool):
        return int(value)
    return value


def _row_factory(cursor: sqlite3.Cursor, row: tuple[Any, ...]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for column, value in zip(cursor.description, row):  # noqa: B905 - same length by construction
        name = column[0]
        if name in JSON_COLUMNS and isinstance(value, str):
            try:
                value = json.loads(value)
            except ValueError:
                pass
        out[name] = value
    return out


class Tx:
    """Query helpers bound to one connection (one transaction)."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn

    def all(self, sql: str, params: Sequence[Any] = ()) -> list[dict[str, Any]]:
        return self.conn.execute(sql, tuple(params)).fetchall()

    def one(self, sql: str, params: Sequence[Any] = ()) -> dict[str, Any] | None:
        return self.conn.execute(sql, tuple(params)).fetchone()

    def scalar(self, sql: str, params: Sequence[Any] = ()) -> Any:
        row = self.conn.execute(sql, tuple(params)).fetchone()
        return next(iter(row.values())) if row else None

    def run(self, sql: str, params: Sequence[Any] = ()) -> int:
        """Execute a statement; returns the last inserted row id for INSERT, else the affected row count."""
        cursor = self.conn.execute(sql, tuple(_encode(p) for p in params))
        return cursor.lastrowid if sql.lstrip()[:6].upper() == "INSERT" else cursor.rowcount

    def insert(self, table: str, row: dict[str, Any], *, replace: bool = False) -> int:
        columns = list(row)
        verb = "INSERT OR REPLACE" if replace else "INSERT"
        sql = f"{verb} INTO {table} ({', '.join(columns)}) VALUES ({', '.join('?' for _ in columns)})"
        return self.conn.execute(sql, tuple(_encode(row[c]) for c in columns)).lastrowid or 0

    def insert_many(self, table: str, rows: Iterable[dict[str, Any]]) -> None:
        rows = list(rows)
        if not rows:
            return
        columns = list(rows[0])
        sql = f"INSERT INTO {table} ({', '.join(columns)}) VALUES ({', '.join('?' for _ in columns)})"
        self.conn.executemany(sql, [tuple(_encode(r[c]) for c in columns) for r in rows])

    def update(self, table: str, key: Any, fields: dict[str, Any], *, key_column: str = "id") -> int:
        if not fields:
            return 0
        assignments = ", ".join(f"{c} = ?" for c in fields)
        sql = f"UPDATE {table} SET {assignments} WHERE {key_column} = ?"
        return self.conn.execute(sql, (*(_encode(v) for v in fields.values()), key)).rowcount


class Store:
    """The database of one data folder."""

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self._init_lock = threading.Lock()
        self._local = threading.local()
        self._connections: list[sqlite3.Connection] = []
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._connection().execute("PRAGMA journal_mode=WAL")
        self.migrate()

    def _connection(self) -> sqlite3.Connection:
        """This thread's connection (opened on first use; opening one per call is slow on some platforms)."""
        conn = getattr(self._local, "conn", None)
        if conn is None:
            conn = sqlite3.connect(str(self.path), timeout=30.0, check_same_thread=False)
            conn.row_factory = _row_factory
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("PRAGMA synchronous=NORMAL")
            self._local.conn = conn
            self._local.depth = 0
            with self._init_lock:
                self._connections.append(conn)
        return conn

    @contextmanager
    def tx(self) -> Iterator[Tx]:
        """One transaction on this thread's connection: committed on success, rolled back on error.

        Nested use joins the outer transaction, so a helper that opens its own ``tx`` can be called from inside
        another one without deadlocking, and nothing is committed until the outermost block succeeds.
        """
        conn = self._connection()
        self._local.depth += 1
        try:
            yield Tx(conn)
            if self._local.depth == 1:
                conn.commit()
        except BaseException:
            if self._local.depth == 1:
                conn.rollback()
            raise
        finally:
            self._local.depth -= 1

    def close(self) -> None:
        """Close every connection this store opened (call when the process or a test is done with it)."""
        with self._init_lock:
            connections, self._connections = self._connections, []
        for conn in connections:
            try:
                conn.close()
            except sqlite3.Error:
                pass
        self._local = threading.local()

    # ------------------------------------------------------------------ one-statement helpers
    def all(self, sql: str, params: Sequence[Any] = ()) -> list[dict[str, Any]]:
        with self.tx() as tx:
            return tx.all(sql, params)

    def one(self, sql: str, params: Sequence[Any] = ()) -> dict[str, Any] | None:
        with self.tx() as tx:
            return tx.one(sql, params)

    def scalar(self, sql: str, params: Sequence[Any] = ()) -> Any:
        with self.tx() as tx:
            return tx.scalar(sql, params)

    def run(self, sql: str, params: Sequence[Any] = ()) -> int:
        with self.tx() as tx:
            return tx.run(sql, params)

    def insert(self, table: str, row: dict[str, Any], *, replace: bool = False) -> int:
        with self.tx() as tx:
            return tx.insert(table, row, replace=replace)

    def update(self, table: str, key: Any, fields: dict[str, Any], *, key_column: str = "id") -> int:
        with self.tx() as tx:
            return tx.update(table, key, fields, key_column=key_column)

    # ------------------------------------------------------------------ schema
    def migrate(self) -> None:
        """Create the schema on an empty database; later versions append migration steps here."""
        with self._init_lock, self.tx() as tx:
            tx.conn.execute("CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT NOT NULL)")
            version = tx.scalar("SELECT value FROM meta WHERE key = 'schema_version'")
            if version is None:
                tx.conn.executescript(SCHEMA)
                tx.conn.execute("INSERT OR REPLACE INTO meta (key, value) VALUES ('schema_version', ?)",
                                (str(SCHEMA_VERSION),))

    def get_meta(self, key: str) -> str | None:
        return self.scalar("SELECT value FROM meta WHERE key = ?", (key,))

    def set_meta(self, key: str, value: str) -> None:
        self.run("INSERT OR REPLACE INTO meta (key, value) VALUES (?, ?)", (key, value))

    def get_setting(self, company_id: str, key: str, default: Any = None) -> Any:
        raw = self.scalar("SELECT value FROM settings WHERE company_id = ? AND key = ?", (company_id, key))
        if raw is None:
            return default
        try:
            return json.loads(raw)
        except ValueError:
            return raw

    def set_setting(self, company_id: str, key: str, value: Any) -> None:
        self.run("INSERT OR REPLACE INTO settings (company_id, key, value) VALUES (?, ?, ?)",
                 (company_id, key, json.dumps(value, ensure_ascii=False)))

    def delete_company_rows(self, company_id: str, *, keep: Sequence[str] = ("audit_log",)) -> None:
        """Remove every row of one company from every business table except those in ``keep``."""
        with self.tx() as tx:
            for table in TABLES:
                if table in keep:
                    continue
                tx.conn.execute(f"DELETE FROM {table} WHERE company_id = ?", (company_id,))
