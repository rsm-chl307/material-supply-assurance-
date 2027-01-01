"""Commands of the pipeline.

Exit codes: 0 good, 1 a run or a load failed, 2 refused as given, 3 another run is under way.
"""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from datetime import date
from pathlib import Path

import psycopg

from erp_pipeline.database import Refused, connect
from erp_pipeline.run import Busy, RunFailed, run
from erp_pipeline.simulate import simulate
from erp_pipeline.status import status

SIM = "MSA_ERP_DEMO_SIM_URL"
PIPELINE = "MSA_ERP_DEMO_PIPELINE_URL"


def day_folders(source: Path, until: date) -> list[date]:
    """The days that have a folder, in order, up to and with `until`."""
    if not source.is_dir():
        raise Refused(f"{source} is not a folder")
    days: list[date] = []
    for folder in source.iterdir():
        if not folder.is_dir():
            continue
        try:
            day = date.fromisoformat(folder.name)
        except ValueError:
            continue  # another folder, not a day
        if folder.name == day.isoformat() and day <= until:
            days.append(day)
    if not days:
        raise Refused(f"{source} has no day up to {until}")
    return sorted(days)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="msa-erp", description="Simulated ERP to marts")
    commands = parser.add_subparsers(dest="command", required=True)
    one = commands.add_parser("simulate", help="replace the content of the simulated ERP")
    one.add_argument("--source", type=Path, required=True)
    one.add_argument("--day", type=date.fromisoformat, required=True)
    commands.add_parser("run", help="one run for the day that is in the ERP now")
    many = commands.add_parser("days", help="simulate and run, day after day")
    many.add_argument("--source", type=Path, required=True)
    many.add_argument("--until", type=date.fromisoformat, required=True)
    commands.add_parser("status", help="last runs, row counts and problems")
    args = parser.parse_args(argv)

    try:
        if args.command == "status":
            with connect(PIPELINE) as conn:
                print("\n".join(status(conn)))
            return 0

        # `days` is simulate and run for each day; the two others are one half of it.
        days: list[date | None] = [None]
        if args.command == "simulate":
            days = [args.day]
        elif args.command == "days":
            days = list(day_folders(args.source, args.until))
        for day in days:
            if day is not None:
                # Some mornings the first read fails: the ERP had not written its state yet.
                # The run is repeated as soon as the ERP is ready.
                early = args.source / day.isoformat() / "system_state.first.csv"
                if args.command == "days" and early.is_file():
                    with connect(SIM) as conn:
                        conn.execute("DELETE FROM erp.system_state")
                    try:
                        with connect(PIPELINE) as conn:
                            run(conn)
                    except RunFailed as error:
                        print(f"{day}: first read: {error}")
                with connect(SIM) as conn:
                    rows = simulate(conn, args.source, day)
                print(f"{day}: {sum(rows.values())} rows in {len(rows)} tables loaded")
            if args.command != "simulate":
                with connect(PIPELINE) as conn:
                    result = run(conn)
                print(
                    f"{result.as_of}: run {result.run_id} good, {result.problems} problems,"
                    f" {result.blocked_materials} materials cannot be calculated"
                )
    except Refused as error:
        print(f"refused: {error}", file=sys.stderr)
        return 2
    except Busy as error:
        print(error, file=sys.stderr)
        return 3
    except (RunFailed, psycopg.Error) as error:
        print(f"failed: {error}", file=sys.stderr)
        return 1
    return 0
