"""Spend ledger with atomic reservation (SQLite reference implementation).

Amounts are integer micro-USD. A request's committed amount is:
RESERVED → reserved amount; SETTLED / UNKNOWN → actual (UNKNOWN keeps the full reservation);
RELEASED → 0. Every state change is also appended to ``ledger_events`` (audit trail).

SQLite is used for offline development and tests. The production ledger (PostgreSQL) must
provide the same atomic check-and-reserve semantics; it is not implemented yet.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum
from pathlib import Path

from llm_gateway.errors import BudgetExceededError, GatewayUnavailableError

_SCHEMA = """
CREATE TABLE IF NOT EXISTS reservations (
    attempt_id TEXT PRIMARY KEY,
    request_id TEXT NOT NULL,
    user_id TEXT NOT NULL,
    agent TEXT NOT NULL,
    model TEXT NOT NULL,
    day TEXT NOT NULL,
    reserved_micro INTEGER NOT NULL CHECK (reserved_micro >= 0),
    actual_micro INTEGER CHECK (actual_micro >= 0),
    status TEXT NOT NULL,
    price_table_version TEXT NOT NULL,
    created_at TEXT NOT NULL,
    settled_at TEXT
);
CREATE INDEX IF NOT EXISTS ix_res_day ON reservations(day);
CREATE TABLE IF NOT EXISTS ledger_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    attempt_id TEXT NOT NULL,
    event TEXT NOT NULL,
    amount_micro INTEGER NOT NULL,
    at TEXT NOT NULL,
    detail TEXT
);
CREATE TABLE IF NOT EXISTS controls (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,
    reason TEXT,
    updated_at TEXT NOT NULL
);
CREATE TRIGGER IF NOT EXISTS ledger_events_no_update BEFORE UPDATE ON ledger_events
BEGIN SELECT RAISE(ABORT, 'ledger_events is append-only'); END;
CREATE TRIGGER IF NOT EXISTS ledger_events_no_delete BEFORE DELETE ON ledger_events
BEGIN SELECT RAISE(ABORT, 'ledger_events is append-only'); END;
"""

_COMMITTED = """
SELECT COALESCE(SUM(CASE status
    WHEN 'RESERVED' THEN reserved_micro
    WHEN 'RELEASED' THEN 0
    ELSE actual_micro END), 0)
FROM reservations
"""


class AttemptStatus(StrEnum):
    RESERVED = "RESERVED"
    SETTLED = "SETTLED"
    UNKNOWN = "UNKNOWN"
    RELEASED = "RELEASED"


@dataclass(frozen=True, slots=True)
class ReservationRequest:
    attempt_id: str
    request_id: str
    user_id: str
    agent: str
    model: str
    reserve_micro: int
    price_table_version: str
    now: datetime


@dataclass(frozen=True, slots=True)
class Caps:
    """Caps in micro-USD."""

    global_lifetime: int
    global_daily: int
    per_user_daily: int
    per_agent_daily: int
    per_request: int


class SqliteLedger:
    def __init__(self, path: Path) -> None:
        self._path = path
        try:
            with self._connect() as conn:
                conn.executescript(_SCHEMA)
        except sqlite3.Error as exc:
            raise GatewayUnavailableError(f"ledger unavailable: {exc}") from exc

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self._path, timeout=30, isolation_level=None)
        conn.execute("PRAGMA busy_timeout = 30000")
        return conn

    @contextmanager
    def _tx(self) -> Iterator[sqlite3.Connection]:
        try:
            conn = self._connect()
        except sqlite3.Error as exc:
            raise GatewayUnavailableError(f"ledger unavailable: {exc}") from exc
        try:
            conn.execute("BEGIN IMMEDIATE")
            yield conn
            conn.execute("COMMIT")
        except sqlite3.Error as exc:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise GatewayUnavailableError(f"ledger unavailable: {exc}") from exc
        except BaseException:
            if conn.in_transaction:
                conn.execute("ROLLBACK")
            raise
        finally:
            conn.close()

    # --- reservation lifecycle -------------------------------------------------

    def reserve(self, req: ReservationRequest, caps: Caps) -> None:
        """Atomically check every cap and insert the reservation, or raise BudgetExceededError."""
        if req.reserve_micro > caps.per_request:
            raise BudgetExceededError("per_request", 0, req.reserve_micro, caps.per_request)
        day = req.now.date().isoformat()
        with self._tx() as conn:
            scopes = [
                ("global_lifetime", _COMMITTED, (), caps.global_lifetime),
                ("global_daily", _COMMITTED + " WHERE day = ?", (day,), caps.global_daily),
                (
                    "per_user_daily",
                    _COMMITTED + " WHERE day = ? AND user_id = ?",
                    (day, req.user_id),
                    caps.per_user_daily,
                ),
                (
                    "per_agent_daily",
                    _COMMITTED + " WHERE day = ? AND agent = ?",
                    (day, req.agent),
                    caps.per_agent_daily,
                ),
            ]
            for scope, sql, params, cap in scopes:
                committed = int(conn.execute(sql, params).fetchone()[0])
                if committed + req.reserve_micro > cap:
                    raise BudgetExceededError(scope, committed, req.reserve_micro, cap)
            conn.execute(
                "INSERT INTO reservations (attempt_id, request_id, user_id, agent, model, day, "
                "reserved_micro, status, price_table_version, created_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    req.attempt_id,
                    req.request_id,
                    req.user_id,
                    req.agent,
                    req.model,
                    day,
                    req.reserve_micro,
                    AttemptStatus.RESERVED,
                    req.price_table_version,
                    req.now.isoformat(),
                ),
            )
            self._event(conn, req.attempt_id, "RESERVE", req.reserve_micro, req.now, None)

    def settle(self, attempt_id: str, actual_micro: int, now: datetime, detail: str) -> None:
        self._close(attempt_id, AttemptStatus.SETTLED, actual_micro, now, detail)

    def settle_unknown(self, attempt_id: str, now: datetime, detail: str) -> None:
        """Outcome unknown: keep the full reservation as spent (never release optimistically)."""
        with self._tx() as conn:
            row = conn.execute(
                "SELECT reserved_micro FROM reservations WHERE attempt_id = ? AND status = ?",
                (attempt_id, AttemptStatus.RESERVED),
            ).fetchone()
            if row is None:
                raise GatewayUnavailableError(f"no open reservation {attempt_id}")
            self._update(conn, attempt_id, AttemptStatus.UNKNOWN, int(row[0]), now, detail)

    def release(self, attempt_id: str, now: datetime, detail: str) -> None:
        self._close(attempt_id, AttemptStatus.RELEASED, 0, now, detail)

    def _close(
        self, attempt_id: str, status: AttemptStatus, amount: int, now: datetime, detail: str
    ) -> None:
        with self._tx() as conn:
            self._update(conn, attempt_id, status, amount, now, detail)

    def _update(
        self,
        conn: sqlite3.Connection,
        attempt_id: str,
        status: AttemptStatus,
        amount: int,
        now: datetime,
        detail: str,
    ) -> None:
        cur = conn.execute(
            "UPDATE reservations SET status = ?, actual_micro = ?, settled_at = ? "
            "WHERE attempt_id = ? AND status = ?",
            (status, amount, now.isoformat(), attempt_id, AttemptStatus.RESERVED),
        )
        if cur.rowcount != 1:
            raise GatewayUnavailableError(f"no open reservation {attempt_id}")
        self._event(conn, attempt_id, status.value, amount, now, detail)

    @staticmethod
    def _event(
        conn: sqlite3.Connection,
        attempt_id: str,
        event: str,
        amount: int,
        now: datetime,
        detail: str | None,
    ) -> None:
        conn.execute(
            "INSERT INTO ledger_events (attempt_id, event, amount_micro, at, detail) "
            "VALUES (?, ?, ?, ?, ?)",
            (attempt_id, event, amount, now.isoformat(), detail),
        )

    # --- queries ---------------------------------------------------------------

    def committed_micro(self) -> int:
        with self._tx() as conn:
            return int(conn.execute(_COMMITTED).fetchone()[0])

    def attempt(self, attempt_id: str) -> tuple[AttemptStatus, int, int | None] | None:
        with self._tx() as conn:
            row = conn.execute(
                "SELECT status, reserved_micro, actual_micro FROM reservations "
                "WHERE attempt_id = ?",
                (attempt_id,),
            ).fetchone()
        if row is None:
            return None
        return AttemptStatus(row[0]), int(row[1]), None if row[2] is None else int(row[2])

    def events(self) -> list[tuple[str, str, int]]:
        with self._tx() as conn:
            rows = conn.execute(
                "SELECT attempt_id, event, amount_micro FROM ledger_events ORDER BY id"
            ).fetchall()
        return [(str(a), str(e), int(m)) for a, e, m in rows]

    # --- controls (kill switch) --------------------------------------------------

    def get_control(self, key: str) -> str | None:
        with self._tx() as conn:
            row = conn.execute("SELECT value FROM controls WHERE key = ?", (key,)).fetchone()
        return None if row is None else str(row[0])

    def set_control(self, key: str, value: str, reason: str, now: datetime) -> None:
        with self._tx() as conn:
            conn.execute(
                "INSERT INTO controls (key, value, reason, updated_at) VALUES (?, ?, ?, ?) "
                "ON CONFLICT(key) DO UPDATE SET value = excluded.value, reason = excluded.reason, "
                "updated_at = excluded.updated_at",
                (key, value, reason, now.isoformat()),
            )
            self._event(conn, f"control:{key}", f"SET {value}", 0, now, reason)
