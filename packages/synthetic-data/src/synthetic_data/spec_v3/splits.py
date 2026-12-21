"""Pinned benchmark splits for SPEC corpus v3.1 (coverage audit, 2026-12-20).

Selects, deterministically and without regenerating anything:

* a **regression set** from the small dev corpus and the dev challenge batch: every dev layout
  family, every family and tier, all XLSX documents and all documents with a CONFLICT or
  PLACEHOLDER fact, plus two challenge documents per family;
* a **fixed synthetic holdout** from the small holdout corpus, excluding every document that is
  byte-identical to a dev-side document (drawings and some amendment notices do not depend on
  the world seed), topped up from the standard holdout to restore 15 documents per genre where
  unique documents exist, plus standard-holdout documents with CONFLICT facts (rare stratum)
  and the whole holdout challenge batch;
* the **holdout OCR set**: scan twins whose source is in the fixed holdout;
* the **holdout format set**: Word / CSV twins whose source is in the fixed holdout.

Documents are identified by corpus, doc id and SHA-256 (doc ids repeat across splits). The
output pins every source manifest hash, so a changed corpus is detected instead of silently
re-selected. Selection never looks at extraction results: documents are not chosen for being
easy.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from pathlib import Path
from typing import Any

from synthetic_data.rng import rng_for
from synthetic_data.spec_v3 import CORPUS_VERSION, STATUS
from synthetic_data.spec_v3.layouts import HOLDOUT_LAYOUTS

# 1.0.0 pinned corpus 3.1.0 (CA-058); 2.0.0 pins 3.2.0 (CA-060); 3.0.0 pins a new holdout built
# with new seeds after the 2.0.0 holdout was used once, plus its Word / CSV format twins (CA-062).
SPLITS_VERSION = "3.0.0"
SELECTION_SEED = 7
PER_GENRE = 15
RARE_CAP = 10
CHALLENGE_PER_FAMILY = 2

Record = dict[str, Any]


class SplitError(ValueError):
    pass


def _has(r: Record, status: str) -> bool:
    return any(f["status"] == status for f in r["facts"])


def _entry(corpus: str, r: Record, stratum: str) -> dict[str, Any]:
    return {
        "corpus": corpus,
        "doc_id": r["doc_id"],
        "sha256": r["sha256"],
        "file": r["file"],
        "genre": r["genre"],
        "layout": r["layout"],
        "layout_holdout": r["layout"] in HOLDOUT_LAYOUTS,
        "family": r["family"],
        "tier": r["tier"],
        "format": r["format"],
        "stratum": stratum,
    }


def select_regression(dev: list[Record], challenge_dev: list[Record]) -> list[dict[str, Any]]:
    rng = rng_for(SELECTION_SEED, "regression")
    rare = [
        r for r in dev if _has(r, "CONFLICT") or _has(r, "PLACEHOLDER") or r["format"] == "xlsx"
    ]
    chosen: dict[str, tuple[Record, str]] = {}
    seen: set[tuple[str, str]] = set()
    by_layout: dict[str, list[Record]] = {}
    for r in sorted(dev, key=lambda x: x["doc_id"]):
        by_layout.setdefault(r["layout"], []).append(r)
    for layout in sorted(by_layout):
        cands = list(by_layout[layout])
        rng.shuffle(cands)
        # Prefer a rare-state / XLSX document, then one adding a new (family, tier) pair.
        cands.sort(key=lambda r: (r not in rare, (r["family"], r["tier"]) in seen))
        pick = cands[0]
        chosen[pick["doc_id"]] = (pick, "layout_coverage")
        seen.add((pick["family"], pick["tier"]))
    for r in sorted(rare, key=lambda x: x["doc_id"]):
        chosen.setdefault(r["doc_id"], (r, "rare_state_or_xlsx"))
    out = [_entry("small_dev", r, s) for r, s in chosen.values()]
    by_family: dict[str, list[Record]] = {}
    for r in sorted(challenge_dev, key=lambda x: x["doc_id"]):
        by_family.setdefault(r["family"], []).append(r)
    layouts_used: Counter[str] = Counter()
    for fam in sorted(by_family):
        cands = list(by_family[fam])
        rng.shuffle(cands)
        for _ in range(CHALLENGE_PER_FAMILY):
            cands.sort(key=lambda r: layouts_used[r["layout"]])
            pick = cands.pop(0)
            layouts_used[pick["layout"]] += 1
            out.append(_entry("challenge_dev", pick, "challenge"))
    return out


def select_holdout(
    holdout: list[Record],
    std_holdout: list[Record],
    dev_shas: set[str],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Fixed holdout and the documents excluded for being byte-identical to dev documents."""

    rng = rng_for(SELECTION_SEED, "holdout")
    excluded = [
        _entry("small_holdout", r, "excluded_dev_identical")
        for r in holdout
        if r["sha256"] in dev_shas
    ]
    main = [r for r in holdout if r["sha256"] not in dev_shas]
    out = [_entry("small_holdout", r, "base") for r in main]
    used = {r["sha256"] for r in holdout}
    per_genre = Counter(r["genre"] for r in main)
    pool = [r for r in std_holdout if r["sha256"] not in dev_shas and r["sha256"] not in used]
    pool.sort(key=lambda x: x["doc_id"])
    rng.shuffle(pool)
    for r in pool:
        if per_genre[r["genre"]] < PER_GENRE and r["sha256"] not in used:
            out.append(_entry("std_holdout", r, "genre_top_up"))
            per_genre[r["genre"]] += 1
            used.add(r["sha256"])
    rare = 0
    for r in pool:
        if rare < RARE_CAP and _has(r, "CONFLICT") and r["sha256"] not in used:
            out.append(_entry("std_holdout", r, "rare_conflict"))
            used.add(r["sha256"])
            rare += 1
    return out, excluded


def _load(path: Path) -> tuple[list[Record], dict[str, Any], str]:
    mpath = path / "manifest.json"
    if not mpath.exists():
        raise SplitError(f"{path} has no manifest.json")
    raw = mpath.read_bytes()
    manifest = json.loads(raw)
    docs = [json.loads(line) for line in (path / "truth/documents.jsonl").open(encoding="utf-8")]
    for r in docs:
        if manifest["files"].get(r["file"]) != r["sha256"]:
            raise SplitError(f"{path}: truth and manifest disagree for {r['doc_id']}")
    return docs, manifest, hashlib.sha256(raw).hexdigest()


def write_splits(
    out: Path,
    *,
    dev: Path,
    std_dev: Path,
    holdout: Path,
    std_holdout: Path,
    challenge_dev: Path,
    challenge_holdout: Path,
    holdout_scan: Path | None = None,
    holdout_formats: Path | None = None,
) -> dict[str, Any]:
    if out.exists():
        raise SplitError(f"{out} already exists; splits are immutable, write a new version")
    paths = {
        "small_dev": dev,
        "std_dev": std_dev,
        "small_holdout": holdout,
        "std_holdout": std_holdout,
        "challenge_dev": challenge_dev,
        "challenge_holdout": challenge_holdout,
    }
    loaded = {k: _load(p) for k, p in paths.items()}
    expect = {
        "small_dev": "dev",
        "std_dev": "dev",
        "small_holdout": "holdout",
        "std_holdout": "holdout",
        "challenge_dev": "dev",
        "challenge_holdout": "holdout",
    }
    for k, (_, m, _) in loaded.items():
        if m["split"] != expect[k]:
            raise SplitError(f"{k} is split {m['split']}, expected {expect[k]}")
    dev_shas = {
        r["sha256"] for k in ("small_dev", "std_dev", "challenge_dev") for r in loaded[k][0]
    }
    regression = select_regression(loaded["small_dev"][0], loaded["challenge_dev"][0])
    fixed, excluded = select_holdout(loaded["small_holdout"][0], loaded["std_holdout"][0], dev_shas)
    challenge = [
        _entry("challenge_holdout", r, "challenge") for r in loaded["challenge_holdout"][0]
    ]
    for e in challenge:
        if e["sha256"] in dev_shas:
            raise SplitError(f"challenge holdout document {e['doc_id']} is identical to a dev one")
    holdout_shas = {e["sha256"] for e in fixed + challenge}
    if holdout_shas & dev_shas:
        raise SplitError("a holdout document is byte-identical to a dev-side document")
    if holdout_shas & {e["sha256"] for e in regression}:
        raise SplitError("a document is in both the regression set and the holdout")
    if len(holdout_shas) != len(fixed) + len(challenge):
        raise SplitError("duplicate document in the holdout selection")
    ocr: list[dict[str, Any]] = []
    sources: dict[str, Any] = {
        k: {
            "directory": p.name,
            "manifest_sha256": loaded[k][2],
            "seed": loaded[k][1]["seed"],
            "split": loaded[k][1]["split"],
            "batch_id": loaded[k][1].get("batch_id"),
        }
        for k, p in paths.items()
    }
    if holdout_scan is not None:
        sdocs, smanifest, ssha = _load(holdout_scan)
        src = smanifest.get("source_corpus", {}).get("manifest_sha256")
        if src != loaded["small_holdout"][2]:
            raise SplitError("holdout scan was not built from the small holdout corpus")
        keep = {e["doc_id"] for e in fixed if e["corpus"] == "small_holdout"}
        ocr = [
            dict(_entry("small_holdout_scan", r, r["text_layer"]), source_doc_id=r["source_doc_id"])
            for r in sdocs
            if r["source_doc_id"] in keep
        ]
        sources["small_holdout_scan"] = {
            "directory": holdout_scan.name,
            "manifest_sha256": ssha,
            "seed": smanifest["seed"],
            "split": "holdout",
            "batch_id": None,
        }
    formats: list[dict[str, Any]] = []
    if holdout_formats is not None:
        fdocs, fmanifest, fsha = _load(holdout_formats)
        src = fmanifest.get("source_corpus", {}).get("manifest_sha256")
        if src != loaded["small_holdout"][2]:
            raise SplitError("holdout format twins were not built from the small holdout corpus")
        keep = {e["doc_id"] for e in fixed if e["corpus"] == "small_holdout"}
        formats = [
            dict(_entry("small_holdout_formats", r, r["format"]), source_doc_id=r["twin_of"])
            for r in fdocs
            if r["twin_of"] in keep
        ]
        sources["small_holdout_formats"] = {
            "directory": holdout_formats.name,
            "manifest_sha256": fsha,
            "seed": fmanifest["source_corpus"]["seed"],
            "split": "holdout",
            "batch_id": None,
        }
    result: dict[str, Any] = {
        "dataset_type": "spec_corpus_v3_benchmark_splits",
        "splits_version": SPLITS_VERSION,
        "corpus_version": CORPUS_VERSION,
        "selection_seed": SELECTION_SEED,
        "evidence_class": "SYNTHETIC",
        "status": STATUS,
        "rules": {
            "regression": "dev-derived; tuning allowed; fixed list; run after every change",
            "fixed_holdout": "score once at the end; no tuning or prompt changes; report seen and "
            "unseen layouts separately; never edit, re-select only as a new splits version",
            "holdout_ocr": "scan twins of fixed-holdout documents; same rules as fixed_holdout",
            "holdout_formats": "Word / CSV twins of fixed-holdout documents; same rules as "
            "fixed_holdout",
            "public_benchmark": "separate (docs/data/public_spec_document_ledger.json)",
            "location": "source directories live under data/synthetic/ (git-ignored); rebuild them "
            "with the recorded seeds and check manifest_sha256 before use",
        },
        "sources": sources,
        "counts": {
            "regression": len(regression),
            "fixed_holdout": len(fixed),
            "holdout_challenge": len(challenge),
            "holdout_ocr": len(ocr),
            "holdout_formats": len(formats),
            "excluded_dev_identical": len(excluded),
        },
        "regression": regression,
        "fixed_holdout": fixed,
        "holdout_challenge": challenge,
        "holdout_ocr": ocr,
        "holdout_formats": formats,
        "excluded_dev_identical": excluded,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, indent=1, ensure_ascii=False) + "\n", "utf-8")
    return result
