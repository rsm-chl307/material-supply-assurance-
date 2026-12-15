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
from pathlib import Path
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
    b = sub.add_parser(
        "benchmark", help="SYNTHETIC end-to-end benchmark on a msa-synthetic documents set"
    )
    b.add_argument("--dataset", required=True, help="directory written by msa-synthetic documents")
    b.add_argument("--report", required=True, help="Markdown report path")
    b.add_argument("--json", default=None, help="optional JSON metrics path")
    args = parser.parse_args(argv)
    if args.command == "benchmark":
        return _benchmark(args, argv)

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


def _benchmark(args: argparse.Namespace, argv: Sequence[str] | None) -> int:
    import shlex

    from spec_compliance.benchmark import BenchmarkInputError, run_benchmark, to_json, to_markdown

    try:
        res = run_benchmark(Path(args.dataset))
    except BenchmarkInputError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 3
    raw = list(argv) if argv is not None else sys.argv[1:]
    command = "msa-spec " + " ".join(shlex.quote(a) for a in raw)
    Path(args.report).write_text(to_markdown(res, command), "utf-8")
    metrics = to_json(res)
    if args.json:
        Path(args.json).write_text(json.dumps(metrics, indent=1, sort_keys=True) + "\n", "utf-8")
    false_pass = sum(m["verdict_false_pass"] for m in metrics["modes"].values()) + sum(
        t["false_pass"] for m in metrics["modes"].values() for t in m["checks"].values()
    )
    print(f"wrote {args.report}; false PASS total: {false_pass}")
    return 0 if false_pass == 0 else 1
