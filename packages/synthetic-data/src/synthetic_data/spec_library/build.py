"""Write the synthetic specification library, its questions and its answer key (ADR-044).

Layout of the output directory::

    library/standards.jsonl, specifications.jsonl, parts.jsonl   what a search may read
    supplier/*.pdf, supplier/documents.jsonl                     supplier documents
    questions/lookup.jsonl, descriptions_{dev,check,final}.jsonl
    truth/clauses.jsonl, supplier.jsonl                          answer key
    manifest.json                                                counts, versions, SHA-256

``validate`` re-reads the finished files and recomputes every answer it can from them. It runs
before the directory gets its final name, so an inconsistent library is never written.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from collections import Counter
from collections.abc import Iterable
from datetime import date
from itertools import pairwise
from pathlib import Path
from typing import Any

from synthetic_data.spec_library.conditions import BY_CTQ, validate_catalogue
from synthetic_data.spec_library.library import AS_OF, build_library
from synthetic_data.spec_library.parts import BY_PREFIX, SPLITS, build_parts
from synthetic_data.spec_library.queries import (
    build_clause_questions,
    build_descriptions,
    build_lookups,
)
from synthetic_data.spec_library.suppliers import (
    COMPANY_NOT_STATED,
    DIFFERENT,
    NOT_STATED,
    SAME,
    build_suppliers,
    meets,
    overall,
)
from synthetic_data.spec_v3.ctq import load_register

LIBRARY_VERSION = "1.0.0"
STATUS = "DRAFT_SYNTHETIC_NOT_APPROVED"


class LibraryError(RuntimeError):
    pass


def _dump(path: Path, records: Iterable[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    text = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in records)
    path.write_text(text, "utf-8")


def _load(path: Path) -> list[dict[str, Any]]:
    return [json.loads(x) for x in path.read_text("utf-8").splitlines()]


def build(out: Path, *, seed: int = 1) -> dict[str, Any]:
    if out.exists():
        raise FileExistsError(f"{out} exists; use a new directory")
    validate_catalogue()
    register = load_register()
    parts = build_parts(seed)
    lib = build_library(seed, register, parts)
    suppliers = build_suppliers(seed, lib, register)
    descriptions = build_descriptions(seed, lib)
    tmp = out.with_name(out.name + ".partial")
    if tmp.exists():
        shutil.rmtree(tmp)
    _dump(tmp / "library/standards.jsonl", (r.as_dict() for r in lib.standards))
    _dump(tmp / "library/specifications.jsonl", (r.as_dict() for r in lib.specs))
    _dump(
        tmp / "library/parts.jsonl",
        (
            {
                "part_no": p.part_no,
                "family": BY_PREFIX[p.prefix].noun,
                "title": p.title,
                "attributes": p.attributes,
                "revisions": p.revisions,
            }
            for p in parts
        ),
    )
    for d in suppliers:
        (tmp / "supplier").mkdir(parents=True, exist_ok=True)
        (tmp / "supplier" / f"{d.doc_id}.pdf").write_bytes(d.pdf)
    _dump(tmp / "supplier/documents.jsonl", (d.public() for d in suppliers))
    _dump(tmp / "questions/lookup.jsonl", build_lookups(seed, lib))
    for split in SPLITS:
        _dump(tmp / f"questions/descriptions_{split}.jsonl", descriptions[split])
    _dump(tmp / "truth/clauses.jsonl", build_clause_questions(lib))
    _dump(tmp / "truth/supplier.jsonl", (d.truth() for d in suppliers))
    _dump(
        tmp / "truth/parts.jsonl",
        (
            {
                "part_no": p.part_no,
                "split": p.split,
                "group": p.group,
                "differs_in": p.differs_in,
                "lifecycle": p.lifecycle,
            }
            for p in parts
        ),
    )
    problems = validate(tmp)
    if problems:
        shutil.rmtree(tmp)
        raise LibraryError(f"{len(problems)} problems, first: {problems[0]}")
    cases = _load(tmp / "truth/clauses.jsonl")
    relations = Counter(i["relation"] for d in suppliers for i in d.items if "relation" in i)
    manifest = {
        "library_version": LIBRARY_VERSION,
        "status": STATUS,
        "evidence_class": "SYNTHETIC",
        "seed": seed,
        "as_of": AS_OF.isoformat(),
        "register_version": register.version,
        "counts": {
            "parts": len(parts),
            "specification_revisions": len(lib.specs),
            "standards": len({r.doc_id for r in lib.standards}),
            "standard_revisions": len(lib.standards),
            "clauses": sum(len(r.clauses) for r in lib.revisions.values()),
            "supplier_documents": len(suppliers),
            "descriptions": {s: len(descriptions[s]) for s in SPLITS},
            "clause_cases": dict(Counter(c["split"] for c in cases)),
            "clause_sources": dict(sorted(Counter(c["source"] for c in cases).items())),
            "lifecycles": dict(sorted(Counter(p.lifecycle for p in parts).items())),
            "supplier_relations": dict(sorted(relations.items())),
            "met_but_different": sum(
                bool(i["meets_limit"]) and i.get("relation") == DIFFERENT
                for d in suppliers
                for i in d.items
            ),
        },
        "files": {
            str(p.relative_to(tmp)): hashlib.sha256(p.read_bytes()).hexdigest()
            for p in sorted(tmp.rglob("*"))
            if p.is_file()
        },
    }
    (tmp / "manifest.json").write_text(json.dumps(manifest, indent=1) + "\n", "utf-8")
    tmp.rename(out)
    return manifest


# --- validation of the written files --------------------------------------------------------


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).lower()


def _force(revs: list[dict[str, Any]], day: str) -> list[dict[str, Any]]:
    return [
        r
        for r in revs
        if r["effective_from"] <= day and (r["valid_to"] is None or day < r["valid_to"])
    ]


def validate(root: Path, as_of: date = AS_OF) -> list[str]:
    """Problems found in the written files; an empty list means the library is consistent."""
    bad: list[str] = []
    day = as_of.isoformat()
    parts = {p["part_no"]: p for p in _load(root / "library/parts.jsonl")}
    specs = _load(root / "library/specifications.jsonl")
    standards = _load(root / "library/standards.jsonl")
    revs = {r["key"]: r for r in (*specs, *standards)}
    text = {(r["key"], c["no"]): c["text"] for r in revs.values() for c in r["clauses"]}
    if len(revs) != len(specs) + len(standards):
        bad.append("duplicate revision key")
    ctq_ids = set(BY_CTQ)
    for r in revs.values():
        numbers = [c["no"] for c in r["clauses"]]
        if len(set(numbers)) != len(numbers):
            bad.append(f"{r['key']}: duplicate clause number")
        if any(c in x["text"] for x in r["clauses"] for c in ctq_ids):
            bad.append(f"{r['key']}: a CTQ id is visible in the text")
        for ref in r["references"]:
            if len(_force([s for s in standards if s["doc_id"] == ref], day)) != 1:
                bad.append(f"{r['key']}: reference {ref} has no single revision in force")
    # Part numbers and revisions agree.
    if len({tuple(sorted(p["attributes"].items())) for p in parts.values()}) != len(parts):
        bad.append("two parts have the same attributes")
    current: dict[str, dict[str, Any] | None] = {}
    for no, p in parts.items():
        mine = sorted((s for s in specs if s["part_no"] == no), key=lambda s: str(s["rev"]))
        if [s["key"] for s in mine] != p["revisions"]:
            bad.append(f"{no}: revision list differs")
        for a, b in pairwise(mine):
            if a["valid_to"] != b["effective_from"]:
                bad.append(f"{no}: gap or overlap between {a['rev']} and {b['rev']}")
        for s in mine:
            if no not in s["clauses"][0]["text"]:
                bad.append(f"{s['key']}: part number missing in clause 1.1")
            for q in s["requirements"]:
                if q["limit_text"] not in text[(s["key"], q["clause"])]:
                    bad.append(f"{s['key']}: limit of {q['ctq_id']} not in clause {q['clause']}")
        active = _force(mine, day)
        if len(active) > 1:
            bad.append(f"{no}: {len(active)} revisions in force")
        current[no] = active[0] if active else None
    # Every deciding clause holds a wording of its option, is in force and is reachable.
    company: dict[tuple[str, str], dict[str, str]] = {}
    for case in _load(root / "truth/clauses.jsonl"):
        spec = revs[case["spec_key"]]
        if current[spec["part_no"]] is not spec:
            bad.append(f"{case['case_id']}: specification is not in force")
        reach = {spec["key"]}
        todo = [spec]
        while todo:
            for ref in todo.pop()["references"]:
                s = _force([x for x in standards if x["doc_id"] == ref], day)[0]
                if s["key"] not in reach:
                    reach.add(s["key"])
                    todo.append(s)
        if {tuple(x) for x in case["gold"]} & {tuple(x) for x in case["supporting"]}:
            bad.append(f"{case['case_id']}: a clause has two grades")
        for doc, no in (*case["gold"], *case["supporting"]):
            if doc not in reach or (doc, no) not in text:
                bad.append(f"{case['case_id']}: clause {doc} {no} cannot be reached")
        for name, f in case["conditions"].items():
            facet = next(x for x in BY_CTQ[case["ctq_id"]].facets if x.name == name)
            clause = _norm(text[(f["doc"], f["clause"])])
            if not any(_norm(w) in clause for w in facet.option(f["option"]).buyer):
                bad.append(f"{case['case_id']}: {name} not written in clause {f['clause']}")
        company[(spec["key"], case["ctq_id"])] = {
            n: f["option"] for n, f in case["conditions"].items()
        }
    # Supplier answers recomputed from option ids, values and the text of the document.
    public = {d["doc_id"]: d for d in _load(root / "supplier/documents.jsonl")}
    for t in _load(root / "truth/supplier.jsonl"):
        lines = _norm("\n".join(public[t["doc_id"]]["lines"]))
        limits = {q["ctq_id"]: q for q in revs[t["spec_key"]]["requirements"]}
        for i in t["items"]:
            q = limits[i["ctq_id"]]
            if i["value"] is not None:
                if meets(q["limit"], q["comparator"], i["value"]) != i["meets_limit"]:
                    bad.append(f"{t['doc_id']}: {i['ctq_id']} limit result differs")
                if _norm(i["value"]) not in lines:
                    bad.append(f"{t['doc_id']}: {i['ctq_id']} value not in the text")
            if "conditions" not in i:
                continue
            ours = company[(t["spec_key"], i["ctq_id"])]
            for name, f in i["conditions"].items():
                want = (
                    COMPANY_NOT_STATED
                    if name not in ours
                    else NOT_STATED
                    if f["supplier_option"] is None
                    else SAME
                    if f["supplier_option"] == ours[name]
                    else DIFFERENT
                )
                if want != f["relation"] or f["company_option"] != ours.get(name):
                    bad.append(f"{t['doc_id']}: {i['ctq_id']}.{name} relation differs")
                if f["supplier_text"] and _norm(f["supplier_text"]) not in lines:
                    bad.append(f"{t['doc_id']}: {i['ctq_id']}.{name} wording not in the text")
            if overall([f["relation"] for f in i["conditions"].values()]) != i["relation"]:
                bad.append(f"{t['doc_id']}: {i['ctq_id']} overall relation differs")
    # Questions: answers recomputed from the attribute table; no text shared between splits.
    texts: dict[str, set[str]] = {}
    for split in SPLITS:
        qs = _load(root / f"questions/descriptions_{split}.jsonl")
        texts[split] = {q["text"] for q in qs}
        for q in qs:
            family = parts[q["asked_part"]]["family"]
            gold = sorted(
                no
                for no, p in parts.items()
                if current[no]
                and p["family"] == family
                and all(p["attributes"].get(k) == v for k, v in q["stated"].items())
            )
            if gold != q["gold_parts"] or q["asked_part"] not in gold:
                bad.append(f"{q['query_id']}: answer differs")
    if texts["dev"] & texts["final"] or texts["check"] & (texts["dev"] | texts["final"]):
        bad.append("a question occurs in two splits")
    for q in _load(root / "questions/lookup.jsonl"):
        cur = current[q["part_no"]] if q["part_no"] else None
        if (cur["key"] if cur else None) != q["expected"]:
            bad.append(f"{q['query_id']}: expected revision differs")
    return bad
