"""Score the SPEC extractor on several existing corpora in one go, and compare with a baseline.

    cd modules/spec_compliance
    uv run --no-sync python ../../scripts/score_spec_dev.py --save before      # keep a baseline
    uv run --no-sync python ../../scripts/score_spec_dev.py --against before   # after a change

All documents share one worker pool and the read cache, so a full round takes seconds. For
development only: a once-only holdout is scored with ``msa-spec v3-assess`` and no cache.
WB (wrong basis) counts decisions made on a value the document does not state for the item, also
when the outcome is right. SYNTHETIC data; exit status 1 on a false PASS or a wrong basis that
the answer key does not explain.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "data/processed/spec-dev"
os.environ.setdefault("MSA_SPEC_READ_CACHE", str(WORK / "read-cache"))

from spec_compliance.assessment.benchmark import SUPPLIER_GENRES, _one  # noqa: E402

DEFAULT = [
    *(f"standard-holdout5-s{n}" for n in (8301, 8302)),
    *(f"standard-holdout6-s{n}" for n in (8401, 8402)),
    *(f"standard-holdout4-s{n}" for n in (8201, 8202)),
    *(f"standard-holdout3-s{n}" for n in (8101, 8102, 8103, 8104)),
    *(f"standard-holdout2-s{n}" for n in (8001, 8002)),
    *("standard", "small", "small-formats", "challenge-dev"),
    *(f"standard-holdout-s{n}" for n in (6301, 6302, 6201, 6101)),
    *(f"challenge-holdout-s{n}" for n in (7201, 7301, 7302)),
    *(f"small-holdout-{x}" for x in ("s6101-formats", "s4001-formats", "s4001-scan", "scan")),
]
# Every 3.2.0 corpus has the same register; the scan and challenge sets carry no copy.
REGISTER = ROOT / "data/synthetic/spec-corpus-v3-small-3.2.0/truth/ctq_register.json"
# Answer-key errors (validation report of extractor 0.3.0, section 3).
KNOWN = {
    ("standard-holdout2-s8001", "V3-JB-DS-04-S04", "JB.RATED_CURRENT"),
    ("standard-holdout2-s8001", "V3-JB-DS-04-S04", "JB.RATED_VOLTAGE"),
    # The document says "not less than 31 A"; the answer key says strictly more than 31 A.
    ("standard", "V3-JB-DS-05-S05", "JB.RATED_CURRENT"),
}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("corpora", nargs="*", default=DEFAULT)
    ap.add_argument("--workers", type=int, default=min(16, os.cpu_count() or 2))
    ap.add_argument("--save", help="store the outcomes under this name")
    ap.add_argument("--against", help="print every check that changed since this baseline")
    ap.add_argument("--show", type=int, default=20, help="how many lines to list")
    args = ap.parse_args()
    began = time.perf_counter()
    jobs, layouts, names = [], [], []
    for name in args.corpora:
        corpus = ROOT / f"data/synthetic/spec-corpus-v3-{name}-3.2.0"
        for line in (corpus / "truth/documents.jsonl").open(encoding="utf-8"):
            rec = json.loads(line)
            if rec["genre"] in SUPPLIER_GENRES:
                jobs.append((str(corpus), str(REGISTER), rec))
                layouts.append(rec["layout"])
                names.append(name)
    with ProcessPoolExecutor(args.workers) as pool:
        docs = list(pool.map(_one, jobs, chunksize=4))
    per: dict[str, dict[str, Counter[str]]] = {
        "corpus": defaultdict(Counter),
        "layout": defaultdict(Counter),
    }
    outcomes: dict[str, list[str]] = {}
    wrong = []
    basis = []
    for name, layout, doc in zip(names, layouts, docs, strict=True):
        for r in doc["rows"]:
            want, got = r["want"], r["got"] if r["got"] in ("PASS", "FAIL") else "NOT_DECIDED"
            outcomes[f"{name} {doc['doc_id']} {r['ctq_id']}"] = [want, got, r["detail"][:60]]
            for c in (per["corpus"][name], per["layout"][layout]):
                c["checks"] += 1
                c["decidable"] += want != "NOT_DECIDED"
                c["right"] += want == got != "NOT_DECIDED"
                c["false_pass"] += got == "PASS" != want
                c["false_fail"] += got == "FAIL" != want
                c["wrong_basis"] += r["wrong_basis"]
                c["nonconforming"] += want == "FAIL"
                c["found"] += want == got == "FAIL"
            if r["wrong_basis"]:
                basis.append((name, layout, doc["doc_id"], r["ctq_id"], want, got, r["read"]))
            if got != want and got != "NOT_DECIDED":
                wrong.append((name, layout, doc["doc_id"], r["ctq_id"], want, got))
    for axis, groups in per.items():
        print(
            f"{axis:<28}{'right':>7}{'of':>7}{'%':>7}{'FP':>4}{'FF':>4}{'WB':>5}{'fails found':>14}"
        )
        for key, c in groups.items():
            share = 100 * c["right"] / c["decidable"] if c["decidable"] else 0
            print(
                f"{key:<28}{c['right']:>7}{c['decidable']:>7}{share:>7.1f}"
                f"{c['false_pass']:>4}{c['false_fail']:>4}{c['wrong_basis']:>5}"
                f"{c['found']:>7} / {c['nonconforming']}"
            )
    print(f"\nwrong decisions ({len(wrong)}):")
    for w in wrong[: args.show]:
        print("  ", *w, "(answer-key error)" if (w[0], w[2], w[3]) in KNOWN else "")
    print(f"decided on a wrong value ({len(basis)}):")
    for w in basis[: args.show]:
        print("  ", *w, "(answer-key error)" if (w[0], w[2], w[3]) in KNOWN else "")
    WORK.mkdir(parents=True, exist_ok=True)
    if args.against:
        old = json.loads((WORK / f"{args.against}.json").read_text("utf-8"))
        worse = [
            (k, *old[k][1:], *v[1:])
            for k, v in outcomes.items()
            if k in old and old[k][1] == old[k][0] != v[1]
        ]
        better = sum(k in old and old[k][1] != old[k][0] == v[1] for k, v in outcomes.items())
        print(f"against {args.against}: {better} better, {len(worse)} worse")
        for x in worse[: args.show]:
            print("  ", *x)
    if args.save:
        (WORK / f"{args.save}.json").write_text(json.dumps(outcomes), "utf-8")
    print(f"{len(docs)} documents, {len(outcomes)} checks, {time.perf_counter() - began:.0f} s")
    bad = [w for w in wrong if w[5] == "PASS" and (w[0], w[2], w[3]) not in KNOWN]
    bad += [w for w in basis if (w[0], w[2], w[3]) not in KNOWN]
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
