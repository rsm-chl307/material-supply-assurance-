"""``msa-spec parse <file>``: parse a SPEC / COA document offline and print the result as JSON.

No network, no LLM. Exit code 0 when the parse report has no document-level errors, 1 when
it has, 2 on usage errors.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any

from domain_contracts.master import MaterialFamily
from domain_contracts.provenance import DataOrigin
from spec_compliance.parsing import parse_document


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="msa-spec", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("parse", help="parse one .pdf / .xlsx SPEC or COA document")
    p.add_argument("file")
    p.add_argument(
        "--origin",
        required=True,
        choices=[o.value for o in DataOrigin],
        help="evidence class of the document (AGENTS.md §4)",
    )
    p.add_argument("--family", choices=[f.value for f in MaterialFamily], default=None)
    p.add_argument(
        "--recorded-at",
        default=None,
        help="ISO timestamp with offset for provenance (default: now, UTC)",
    )
    p.add_argument("--records", action="store_true", help="include records and chunks")
    args = parser.parse_args(argv)

    recorded_at = datetime.fromisoformat(args.recorded_at) if args.recorded_at else None
    if recorded_at is not None and recorded_at.tzinfo is None:
        parser.error("--recorded-at needs a UTC offset")
    result = parse_document(
        args.file,
        data_origin=DataOrigin(args.origin),
        recorded_at=recorded_at or datetime.now(UTC),
        family=MaterialFamily(args.family) if args.family else None,
    )
    out: dict[str, Any] = {"report": result.report.to_dict()}
    if args.records:
        out["measurements"] = [m.model_dump(mode="json") for m in result.measurements]
        out["requirements"] = [r.model_dump(mode="json") for r in result.requirements]
        out["chunks"] = [
            {
                "chunk_id": c.chunk_id,
                "document_id": c.document_id,
                "kind": c.kind.value,
                "ordinal": c.ordinal,
                "text": c.text,
                "page": c.locator.page,
                "sheet": c.locator.sheet,
                "cell": c.locator.cell,
                "row_index": c.row_index,
                "parameter": c.parameter,
            }
            for c in result.chunks
        ]
    json.dump(out, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0 if result.report.ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
