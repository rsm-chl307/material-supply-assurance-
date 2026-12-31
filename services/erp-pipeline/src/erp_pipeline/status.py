"""What the last runs did, in words."""

from __future__ import annotations

import psycopg
from psycopg.rows import TupleRow

WORDS = {
    "DUPLICATE_ROW": "the same row twice, counted once",
    "CONFLICTING_ROWS": "same key with other content, none is used",
    "MISSING_VALUE": "a needed value is empty",
    "BAD_ID": "not a usable code",
    "BAD_DATE": "not a date of the calendar",
    "BAD_NUMBER": "not a usable number",
    "BAD_VALUE": "a value that is not known here",
    "BAD_PRICE": "not a usable price, used without it",
    "BAD_CURRENCY": "not a currency code, used without it",
    "UNKNOWN_REFERENCE": "names something that is not there",
    "DIFFERENT_UNITS": "the unit differs between item list, needs, orders and stock",
    "NO_STOCK_ROW": "needed, but the stock table does not have it",
    "NEGATIVE_STOCK": "stock below zero, used as it is",
    "NO_SCHEDULE": "order line without a delivery schedule, in no mart",
    "NO_ROUTING": "product without routing, missing in the capacity",
    "ROWS_FELL": "less than half the rows of the morning before",
}


def status(conn: psycopg.Connection[TupleRow]) -> list[str]:
    lines = ["Last runs"]
    runs = conn.execute(
        "SELECT r.run_id, r.as_of, r.status, r.started_at, r.finished_at - r.started_at, r.error,"
        " d.run_id IS NOT NULL"
        " FROM ops.run r LEFT JOIN ops.day d ON d.run_id = r.run_id"
        " ORDER BY r.run_id DESC LIMIT 10"
    ).fetchall()
    if not runs:
        return ["No run yet"]
    for run_id, as_of, state, started, took, error, shown in runs:
        text = f"  {run_id}  day {as_of or 'unknown'}  {state}  {started:%Y-%m-%d %H:%M:%S}"
        if took is not None:
            text += f"  {took.total_seconds():.1f} s"
        if state == "SUCCEEDED" and not shown:
            text += "  (replaced by a later run of this day)"
        if error:
            text += f"  {error.splitlines()[0]}"
        lines.append(text)

    newest = conn.execute(
        "SELECT as_of, run_id FROM ops.day ORDER BY as_of DESC LIMIT 1"
    ).fetchone()
    if newest is None:
        return [*lines, "No good run yet"]
    as_of, run_id = newest

    lines.append(f"Rows of {as_of} (run {run_id}): raw = good + refused")
    counts = conn.execute(
        "SELECT table_name, raw_rows, good_rows, refused_rows FROM ops.table_count"
        " WHERE run_id = %s ORDER BY table_name",
        (run_id,),
    ).fetchall()
    for name, raw, good, refused in counts:
        lines.append(f"  {name}: {raw} = {good} + {refused}")

    problems = conn.execute(
        "SELECT source_table, source_row, source_key, material_id, code, field, found, blocks"
        " FROM ops.problem WHERE run_id = %s ORDER BY blocks DESC, problem_id",
        (run_id,),
    ).fetchall()
    lines.append(f"Problems of {as_of}: {len(problems)}")
    for table, row, key, material, code, field, found, blocks in problems:
        text = f"  {table}"
        if row is not None:
            text += f" row {row} [{key}]"
        text += f": {WORDS.get(code, code)}"
        if field:
            text += f" ({field}: {found if found is not None else 'empty'})"
        elif found:
            text += f" ({found})"
        if blocks:
            text += f" -> {material} cannot be calculated"
        lines.append(text)
    return lines
