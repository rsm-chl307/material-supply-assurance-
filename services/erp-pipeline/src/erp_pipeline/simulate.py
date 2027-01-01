"""The simulated ERP of one morning: the content of schema erp is replaced from CSV files."""

from __future__ import annotations

import csv
from datetime import date
from pathlib import Path

import psycopg
from psycopg import sql
from psycopg.rows import TupleRow

from erp_pipeline.database import TABLES, Refused


def simulate(conn: psycopg.Connection[TupleRow], source: Path, day: date) -> dict[str, int]:
    """Load <source>/<day>/<table>.csv in one transaction. Returns the rows per table."""
    folder = source / day.isoformat()
    missing = [name for name in TABLES if not (folder / f"{name}.csv").is_file()]
    if missing:
        raise Refused(f"{folder}: no file for {', '.join(missing)}")

    rows: dict[str, int] = {}
    with conn.transaction():
        for name in TABLES:
            path = folder / f"{name}.csv"
            table = sql.Identifier("erp", name)

            # The header must name every column of the table, in any order.
            result = conn.execute(sql.SQL("SELECT * FROM {} LIMIT 0").format(table))
            columns = [column.name for column in result.description or []]
            with path.open(encoding="utf-8", newline="") as file:
                header = next(csv.reader(file), [])
            if sorted(header) != sorted(columns):
                raise Refused(f"{path}: the header must be {','.join(columns)}")

            # As in a real ERP, only what differs is written: the log of changes sees only that.
            conn.execute(
                sql.SQL("CREATE TEMP TABLE new_rows (LIKE {}) ON COMMIT DROP").format(table)
            )
            copy = sql.SQL(
                "COPY {} ({}) FROM STDIN WITH (FORMAT csv, HEADER true, ENCODING 'UTF8')"
            ).format(
                sql.Identifier("new_rows"),
                sql.SQL(", ").join(sql.Identifier(column) for column in header),
            )
            cursor = conn.cursor()
            with cursor.copy(copy) as stream:
                stream.write(path.read_bytes())
            rows[name] = cursor.rowcount
            conn.execute(
                sql.SQL(
                    "CREATE TEMP TABLE added ON COMMIT DROP AS"
                    " SELECT * FROM new_rows EXCEPT ALL SELECT * FROM {}"
                ).format(table)
            )
            # Of equal rows, as many stay as the new day has.
            conn.execute(
                sql.SQL(
                    "DELETE FROM {} WHERE ctid IN (SELECT o.id FROM"
                    " (SELECT t.ctid AS id, t::text AS line, row_number() OVER"
                    "  (PARTITION BY t::text) AS place FROM {} t) o LEFT JOIN"
                    " (SELECT n::text AS line, count(*) AS number FROM new_rows n GROUP BY 1) k"
                    " USING (line) WHERE o.place > coalesce(k.number, 0))"
                ).format(table, table)
            )
            conn.execute(sql.SQL("INSERT INTO {} SELECT * FROM added").format(table))
            conn.execute("DROP TABLE new_rows, added")

        # The files must be those of the day that was asked for.
        found = conn.execute("SELECT as_of FROM erp.system_state").fetchall()
        if found != [(f"{day:%Y/%m/%d}",)]:
            raise Refused(f"{folder}: system_state does not say {day:%Y/%m/%d}, but {found}")
    return rows
