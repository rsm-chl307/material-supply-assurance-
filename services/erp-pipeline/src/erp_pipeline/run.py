"""One run: erp -> raw -> staging -> core. The marts are views on core."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.rows import TupleRow

from erp_pipeline.database import TABLES

SQL_FOLDER = Path(__file__).parent / "sql"
STEPS = ("01_clean.sql", "02_check_rows.sql", "03_typed.sql", "04_core.sql", "05_check_day.sql")
LOCK = 720_261_231  # any fixed number; every run asks for the same one


class Busy(Exception):
    """Another run is under way."""


class RunFailed(Exception):
    """The run is recorded as failed; the last good data is untouched."""


@dataclass(frozen=True)
class RunResult:
    run_id: int
    as_of: date
    problems: int
    blocked_materials: int


def run(conn: psycopg.Connection[TupleRow]) -> RunResult:
    """Take over the morning that is in schema erp now."""
    locked = conn.execute("SELECT pg_try_advisory_lock(%s)", (LOCK,)).fetchone()
    if locked != (True,):
        raise Busy("another run is under way")
    try:
        return _run_locked(conn)
    finally:
        conn.execute("SELECT pg_advisory_unlock(%s)", (LOCK,))


def _run_locked(conn: psycopg.Connection[TupleRow]) -> RunResult:
    # 1. Record the start. We hold the lock, so an older RUNNING entry is a run that was killed.
    with conn.transaction():
        conn.execute(
            "UPDATE ops.run SET status = 'FAILED', finished_at = clock_timestamp(),"
            " error = 'interrupted' WHERE status = 'RUNNING'"
        )
        started = conn.execute(
            "INSERT INTO ops.run (status) VALUES ('RUNNING') RETURNING run_id"
        ).fetchone()
    assert started is not None
    run_id: int = started[0]
    as_of: date | None = None

    try:
        # 2. All the data in one transaction: either the whole new day is visible or nothing.
        with conn.transaction():
            state = conn.execute(
                "SELECT as_of, staging.read_date(as_of), exported_at FROM erp.system_state"
            ).fetchall()
            if len(state) != 1:
                raise ValueError(f"erp.system_state has {len(state)} rows instead of one")
            written, as_of, exported_at = state[0]
            if as_of is None:
                raise ValueError(f"erp.system_state: {written!r} is not a date")

            # 3. This run takes the place of an older run of the same day; the cascade removes
            #    what that one had written.
            conn.execute("DELETE FROM ops.day WHERE as_of = %s", (as_of,))
            conn.execute("INSERT INTO ops.day (as_of, run_id) VALUES (%s, %s)", (as_of, run_id))

            # 4. Every row unchanged into raw, numbered in the order of its text.
            for name in TABLES:
                conn.execute(
                    sql.SQL(
                        "INSERT INTO raw.source_row (run_id, table_name, row_no, payload)"
                        ' SELECT %s, %s, row_number() OVER (ORDER BY t::text COLLATE "C"),'
                        " to_jsonb(t) FROM {} t"
                    ).format(sql.Identifier("erp", name)),
                    (run_id, name),
                )

            # 5. The transformations, file by file.
            for step in STEPS:
                text = (SQL_FOLDER / step).read_bytes()
                conn.execute(text, {"run_id": run_id, "as_of": as_of})

            counted = conn.execute(
                "SELECT count(*), count(DISTINCT material_id) FILTER (WHERE blocks)"
                " FROM ops.problem WHERE run_id = %s",
                (run_id,),
            ).fetchone()
            assert counted is not None
            conn.execute(
                "UPDATE ops.run SET as_of = %s, exported_at = %s, status = 'SUCCEEDED',"
                " finished_at = clock_timestamp() WHERE run_id = %s",
                (as_of, exported_at, run_id),
            )
    except Exception as error:
        # Whatever it was: the transaction is rolled back and the failure is recorded.
        message = str(error).strip()[:1000]
        conn.execute(
            "UPDATE ops.run SET as_of = %s, status = 'FAILED', finished_at = clock_timestamp(),"
            " error = %s WHERE run_id = %s",
            (as_of, message, run_id),
        )
        raise RunFailed(f"run {run_id} failed: {message}") from error
    return RunResult(run_id, as_of, counted[0], counted[1])
