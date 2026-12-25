"""Score the rules version of the SPEC review on documents labelled outside this project.

    cd modules/spec_compliance
    uv run --no-sync python ../../scripts/score_labelled_documents.py FOLDER --lock
    uv run --no-sync python ../../scripts/score_labelled_documents.py FOLDER --out DIR
    uv run --no-sync python ../../scripts/score_labelled_documents.py --self-test CORPUS

``--lock`` records the hashes, ``--out`` scores the locked documents once, ``--self-test`` checks
this script on known synthetic data.

FOLDER holds ``truth.jsonl`` and the files it names (format: independent test set). The labels
are the answer key; nothing here decides what a document says. The person's part of the review,
naming the material, variant and product, is taken from the labels. No LLM, no cost.

* false PASS / FAIL: decided so by the program, while the label does not give this outcome;
* wrong basis: decided on a value that is not the labelled one, also when the outcome is right;
* attestations have no expected outcome and are counted apart.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
from collections import Counter, defaultdict
from decimal import Decimal
from pathlib import Path
from typing import Any

from spec_compliance.assessment import ASSESSMENT_VERSION
from spec_compliance.assessment.benchmark import judge
from spec_compliance.assessment.bridge import SUPPLIER_GENRES
from spec_compliance.assessment.products import extract_own
from spec_compliance.llm_fallback.spelling import listed_category
from spec_compliance.v3 import V3_EXTRACTOR_VERSION
from spec_compliance.v3.benchmark import _query
from spec_compliance.v3.material import detect_material
from spec_compliance.v3.reader import read_document
from spec_compliance.v3.register import load_register
from spec_compliance.v3.score import value_ok

ROOT = Path(__file__).resolve().parents[1]
# Other materials: MSA_SCORE_REGISTER names the register (scripts/register_from_items.py).
REGISTER = Path(
    os.environ.get("MSA_SCORE_REGISTER")
    or ROOT / "data/synthetic/spec-corpus-v3-small-3.2.0/truth/ctq_register.json"
)
# A label converted from another unit is rounded by a person ("4,900 psi" -> 33.8 MPa).
ROUNDING = Decimal("0.005")
AUTHORITY = {
    "GUARANTEE": "GUARANTEED",
    "TEST_RESULT": "MEASURED",
    "TYPICAL": "TYPICAL",
    "NOT_DECLARED": "UNDECLARED",  # ADR-050: the document does not say
}
DECIDED = ("PASS", "FAIL")
NUMBERS = ("lower", "upper", "nominal", "tol_minus", "tol_plus", "value")
LOCK = "scoring-lock.json"


def fact_of(item: dict[str, Any]) -> dict[str, Any]:
    """A label in the form the project's own value comparison reads."""
    fact: dict[str, Any] = {"ctq_id": item["item_id"], "status": item["status"]}
    if item["status"] != "STATED":
        return fact
    fact["authority"] = AUTHORITY[item["basis"]]
    fact["converted"] = "converted" in (item.get("note") or "").lower()
    form = item["form"]
    if form == "CATEGORY":
        return fact | {"comparator": "CATEGORICAL", "allowed": [item["text"]]}
    if form == "TEXT":
        return fact | {"text": item["text"]}
    if form != "POINT":
        fact["comparator"] = form
    return fact | {k: item[k] for k in NUMBERS if item.get(k) is not None}


def same_value(fact: dict[str, Any], read: dict[str, Any] | None) -> bool:
    """The labels do not say whether a limit is strict, so that is not compared."""
    if fact["status"] != "STATED" or not read:
        return False
    strict = {k: read[k] for k in ("lower_inclusive", "upper_inclusive") if k in read}
    if fact.get("comparator") == "CATEGORICAL" and len(read.get("allowed") or ()) == 1:
        # "Type 304" and "Neutral-curing" name the accepted value the program shows (CA-128).
        one = read["allowed"][0]
        if listed_category(fact["allowed"][0], [one]) == one:
            return True
    if fact.get("converted"):
        for k in NUMBERS:
            if fact.get(k) is None or read.get(k) is None:
                continue
            a, b = Decimal(str(fact[k])), Decimal(str(read[k]))
            if abs(a - b) <= ROUNDING * abs(a):
                strict[k] = read[k]
    return value_ok(fact | strict, read)


def score(doc: dict[str, Any], folder: Path) -> dict[str, Any]:
    rec = {
        "doc_id": doc["doc_id"],
        "genre": doc["document_type"],
        "target_variants": {doc["material"]: doc["variant"]},
        "target_product": doc["product"],
        "facts": [fact_of(i) for i in doc["items"]],
    }
    read = read_document(folder / doc["file"])
    result = judge(rec, str(REGISTER), extract_own(read, REGISTER, _query(rec)))
    guess = detect_material(read, load_register(REGISTER))
    labels = {i["item_id"]: i for i in doc["items"]}
    facts = {f["ctq_id"]: f for f in rec["facts"]}
    rows = []
    for r in result["rows"]:
        label = labels.get(r["ctq_id"])
        if label is None:
            raise ValueError(f"{doc['doc_id']}: {r['ctq_id']} has no label")
        ok = same_value(facts[r["ctq_id"]], r["read"])
        rows.append(
            {
                "item_id": r["ctq_id"],
                "status": label["status"],
                "basis": label.get("basis"),
                "want": label["expected"],
                "got": r["got"],
                "detail": r["detail"],
                "value_ok": ok,
                "wrong_basis": r["got"] in DECIDED and not ok,
                "read": r["read"],
            }
        )
    if len(rows) != len(labels):
        raise ValueError(f"{doc['doc_id']}: labels and program do not cover the same items")
    return {
        "doc_id": doc["doc_id"],
        "material": doc["material"],
        "detected": list(guess.proposed),
        "text_rows": len(read.rows),
        "errors": list(read.errors),
        "rows": rows,
    }


def totals(docs: list[dict[str, Any]]) -> dict[str, dict[str, int]]:
    out: dict[str, Counter[str]] = defaultdict(Counter)
    for d in docs:
        for group in ("all", d["material"]):
            c = out[group]
            c["documents"] += 1
            c["material_right"] += d["detected"] == [d["material"]]
            c["material_wrong"] += bool(d["detected"]) and d["material"] not in d["detected"]
            for r in d["rows"]:
                c["items"] += 1
                c[f"label_{r['status']}"] += 1
                c["value_right"] += r["value_ok"]
                if r["want"] is None:
                    c["attestations"] += 1
                    c["attestations_decided"] += r["got"] in DECIDED
                    continue
                c["decidable"] += r["want"] in DECIDED
                c["decided"] += r["got"] in DECIDED
                c["decided_right"] += r["got"] in DECIDED and r["got"] == r["want"]
                c["false_pass"] += r["got"] == "PASS" != r["want"]
                c["false_fail"] += r["got"] == "FAIL" != r["want"]
                c["wrong_basis"] += r["wrong_basis"]
                c["truth_fail"] += r["want"] == "FAIL"
                c["fail_found"] += r["want"] == r["got"] == "FAIL"
    return {k: dict(sorted(v.items())) for k, v in out.items()}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load(folder: Path) -> tuple[list[dict[str, Any]], dict[str, str]]:
    truth = folder / "truth.jsonl"
    docs = [json.loads(x) for x in truth.read_text("utf-8").splitlines()]
    hashes = {"truth.jsonl": sha(truth), "ctq_register.json": sha(REGISTER)}
    for d in docs:
        hashes[d["file"]] = sha(folder / d["file"])
        if hashes[d["file"]] != d["sha256"]:
            raise ValueError(f"{d['doc_id']}: the file is not the labelled one")
    return docs, hashes


def self_test(corpus: Path) -> int:
    """On known synthetic documents this script must give the counts of the old benchmark."""
    lines = (corpus / "truth/documents.jsonl").read_text("utf-8").splitlines()
    recs = [r for r in map(json.loads, lines) if r["genre"] in SUPPLIER_GENRES]
    differ = checks = 0
    seen: Counter[str] = Counter()
    for rec in recs:
        exts = extract_own(read_document(corpus / rec["file"]), REGISTER, _query(rec))
        old = {r["ctq_id"]: r for r in judge(rec, str(REGISTER), exts)["rows"]}
        ((material, variant),) = rec["target_variants"].items()
        facts = {f["ctq_id"]: f for f in rec["facts"]}
        items = []
        for ctq, r in old.items():
            f = facts.get(ctq, {"status": "NOT_STATED"})
            item: dict[str, Any] = {"item_id": ctq, "status": f["status"]}
            item["expected"] = r["want"] if r["want"] in DECIDED else "PERSON"
            if f["status"] == "STATED":
                item["basis"] = {v: k for k, v in AUTHORITY.items()}[f["authority"]]
                item |= {k: f[k] for k in NUMBERS if f.get(k) is not None}
                if f.get("allowed"):
                    item |= {"form": "CATEGORY", "text": f["allowed"][0]}
                elif f.get("text") and not f.get("value"):
                    item |= {"form": "TEXT", "text": f["text"]}
                else:
                    item["form"] = f.get("comparator") or "POINT"
            items.append(item)
        doc = {
            "doc_id": rec["doc_id"],
            "file": rec["file"],
            "material": material,
            "variant": variant,
            "document_type": rec["genre"],
            "product": rec["target_product"],
            "items": items,
        }
        for row in score(doc, corpus)["rows"]:
            before = old[row["item_id"]]
            checks += 1
            seen[f"{row['want']}->{row['got']}"] += 1
            differ += (row["got"], row["wrong_basis"]) != (before["got"], before["wrong_basis"])
    print(f"self-test: {len(recs)} documents, {checks} checks, {differ} differ", dict(seen))
    return 1 if differ or not checks else 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("folder", type=Path, nargs="?")
    ap.add_argument("--lock", action="store_true", help="record the hashes; needed for scoring")
    ap.add_argument("--out", type=Path, help="folder for the details of the scoring run")
    ap.add_argument("--self-test", type=Path, metavar="CORPUS")
    args = ap.parse_args()
    if args.self_test:
        return self_test(args.self_test)
    if args.folder is None:
        ap.error("FOLDER is missing")
    docs, hashes = load(args.folder)
    lock = args.folder / LOCK
    if args.lock:
        if lock.exists():
            raise SystemExit("already locked")
        lock.write_text(json.dumps(hashes, indent=1) + "\n", "utf-8")
        print(f"locked {len(docs)} documents, truth {hashes['truth.jsonl']}")
        return 0
    if not lock.is_file() or json.loads(lock.read_text("utf-8")) != hashes:
        raise SystemExit("not locked, or changed since it was locked")
    if args.out is None:
        ap.error("--out is missing")
    target = args.out / "results.json"
    if target.exists():
        raise SystemExit("already scored: these documents are used")
    scored = [score(d, args.folder) for d in docs]
    report = {
        "evidence_class": "PUBLIC_PROXY",
        "extractor_version": V3_EXTRACTOR_VERSION,
        "assessment_version": ASSESSMENT_VERSION,
        "truth_sha256": hashes["truth.jsonl"],
        "totals": totals(scored),
        "documents": scored,
    }
    args.out.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(report, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print(json.dumps(report["totals"], indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
