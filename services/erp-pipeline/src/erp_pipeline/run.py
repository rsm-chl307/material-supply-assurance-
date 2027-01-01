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


def read_erp(conn: psycopg.Connection[TupleRow], as_of: date) -> tuple[str, int]:
    """Bring raw.image up to date. Returns how it was read and the number of changed rows.

    Normally only the changes since the last good run are read. On Sundays, and whenever something
    does not add up, everything is read again, so that an error cannot live on for weeks.
    """
    # 1. Take the changes. They are gone from the log only if the whole run succeeds.
    conn.execute(
        "CREATE TEMP TABLE change (table_name text, op text, payload jsonb) ON COMMIT DROP"
    )
    conn.execute(
        "WITH taken AS (DELETE FROM erp.change_log RETURNING table_name, op, payload)"
        " INSERT INTO change SELECT * FROM taken"
    )
    counted = conn.execute(
        "SELECT count(*), count(*) FILTER (WHERE op = 'EMPTIED'),"
        " EXISTS (SELECT FROM raw.image) FROM change"
    ).fetchone()
    assert counted is not None
    changed, emptied, known = counted
    full = emptied > 0 or not known or as_of.isoweekday() == 7

    # 2. Apply them. A row can be there twice, so rows are counted and not only compared.
    if not full:
        conn.execute(
            "CREATE TEMP TABLE net ON COMMIT DROP AS"
            " SELECT table_name, payload,"
            " sum(CASE op WHEN 'ADDED' THEN 1 ELSE -1 END)::int AS number"
            " FROM change GROUP BY table_name, payload"
        )
        conn.execute(
            "DELETE FROM raw.image WHERE image_id IN ("
            " SELECT image_id FROM ("
            "  SELECT i.image_id, n.number, row_number() OVER"
            "   (PARTITION BY i.table_name, i.payload ORDER BY i.image_id) AS place"
            "  FROM net n JOIN raw.image i ON i.table_name = n.table_name"
            "   AND md5(i.payload::text) = md5(n.payload::text) AND i.payload = n.payload"
            "  WHERE n.number < 0) found"
            " WHERE place <= -number)"
        )
        conn.execute(
            "INSERT INTO raw.image (table_name, payload)"
            " SELECT table_name, payload FROM net, generate_series(1, number)"
        )
        conn.execute("DROP TABLE net")
        for name in TABLES:
            same = conn.execute(
                sql.SQL(
                    "SELECT (SELECT count(*) FROM {}) ="
                    " (SELECT count(*) FROM raw.image WHERE table_name = %s)"
                ).format(sql.Identifier("erp", name)),
                (name,),
            ).fetchone()
            if same != (True,):
                full = True

    # 3. Or read everything.
    if full:
        conn.execute("DELETE FROM raw.image")
        for name in TABLES:
            conn.execute(
                sql.SQL(
                    "INSERT INTO raw.image (table_name, payload) SELECT %s, to_jsonb(t) FROM {} t"
                ).format(sql.Identifier("erp", name)),
                (name,),
            )
    conn.execute("DROP TABLE change")
    return ("FULL" if full else "CHANGES"), changed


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

            # 4. The ERP as it is now, unchanged into raw, numbered in the order of its text.
            mode, changed = read_erp(conn, as_of)
            conn.execute(
                "INSERT INTO raw.source_row (run_id, table_name, row_no, payload)"
                " SELECT %s, table_name, row_number() OVER"
                ' (PARTITION BY table_name ORDER BY payload::text COLLATE "C"), payload'
                " FROM raw.image",
                (run_id,),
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
                " finished_at = clock_timestamp(), read_mode = %s, changed_rows = %s"
                " WHERE run_id = %s",
                (as_of, exported_at, mode, changed, run_id),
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
