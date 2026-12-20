"""Targeted challenge batches for SPEC corpus v3.1 (coverage audit, 2026-12-20).

The v3.1 corpora have almost no PLACEHOLDER facts, no value without a written unit, no reference
to an attachment that is missing, and few XLSX documents. A challenge batch fills those gaps
without regenerating the corpora: it builds documents with the existing layout builders for a
separate world seed, then applies three targeted transforms to chosen table cells in the IR
before rendering, so locators and truth still come from the normal renderer.

* ``PLACEHOLDER``: the value cell holds an unfilled token (``TBD``, ``____``, ``待定`` ...). The
  fact becomes PLACEHOLDER; a correct extractor reports it unfilled and never invents a value.
* ``MISSING_ATTACHMENT``: the value cell says "see Annex F" and the document has no Annex F. The
  fact becomes DELEGATED to that annex; the target is not available.
* ``UNIT_MISSING``: the unit is removed from the value cell (and the row has it nowhere else).
  The fact stays STATED with no ``unit_as_written``; a correct extractor flags it for review
  instead of assuming the register unit.

State meanings are unchanged. Batches are written to their own directory with their own seed,
batch id, manifest and SHA-256 hashes; they never touch an existing corpus.
"""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from synthetic_data import GENERATOR_NAME, __version__
from synthetic_data.rng import rng_for
from synthetic_data.spec_v3 import CORPUS_VERSION, STATUS, ir
from synthetic_data.spec_v3.anchors import annotate
from synthetic_data.spec_v3.build import (
    CorpusError,
    _doc_record,
    _jsonl,
    _render,
    _world_truth,
    validate_doc,
)
from synthetic_data.spec_v3.ctq import REGISTER_PATH, load_register
from synthetic_data.spec_v3.diversity import page_bands
from synthetic_data.spec_v3.ir import Block, Doc
from synthetic_data.spec_v3.layouts import HOLDOUT_LAYOUTS, LAYOUTS
from synthetic_data.spec_v3.world import build_world

CHALLENGE_VERSION = "1.0.0"
DATASET_TYPE = "spec_corpus_v3_challenge"
CHALLENGE_SEEDS = {"dev": 2001, "holdout": 3001}
MAX_PAGES = 60
SUPPLIERS_PER_FAMILY = 3

# (genre, layout, force_xlsx) per family. Dev uses development layouts only; holdout favours the
# six unseen layout families plus one seen XLSX layout.
PLANS: dict[str, list[tuple[str, str, bool]]] = {
    "dev": [
        ("SUPPLIER_DATASHEET", "DS-TABLE", False),
        ("BUYER_PURCHASE_SPEC", "PS-BODY", False),
        ("BUYER_IQC_STANDARD", "IQC-TABLE", True),
        ("COA_OR_CERT", "COA-TABLE", True),
        ("SUPPLIER_QUALITY_SPEC", "QS-TABLE", False),
        ("STANDARD_REFERENCE", "STD-TABLES", False),
    ],
    "holdout": [
        ("SUPPLIER_DATASHEET", "DS-PROSE", False),
        ("SUPPLIER_CATALOGUE", "CAT-CARDS", False),
        ("SUPPLIER_QUALITY_SPEC", "QS-SPLIT", False),
        ("BUYER_PURCHASE_SPEC", "PS-GTP", False),
        ("COA_OR_CERT", "COA-MULTILOT", False),
        ("BUYER_IQC_STANDARD", "IQC-MATRIX", True),
    ],
}
PLACEHOLDER_TOKENS = ("TBD", "____", "[to be advised]", "待定", "xx.x", "TBA")
ATTACHMENTS = ("Annex F", "Annex G", "Attachment 3", "Appendix 4")
NUMERIC = {"MIN", "MAX", "RANGE", "NOMINAL_TOL"}


def _norm(text: str) -> str:
    return unicodedata.normalize("NFKC", text).replace(",", ".").replace(" ", "")


_LEADER = re.compile(r"^(.*?\.{3,}\s*)(.+)$")


@dataclass(slots=True)
class Slot:
    """Where one fact's value is written: a table cell, or the text after a dot leader."""

    fact_id: str
    block: Block
    row: int = -1  # -1: dot-leader paragraph ("Label ...... 93.9 %")
    col: int = -1

    def get(self) -> str:
        if self.row < 0:
            m = _LEADER.match(self.block.text)
            return m.group(2) if m else ""
        return self.block.rows[self.row][self.col]

    def set(self, value: str) -> None:
        if self.row < 0:
            m = _LEADER.match(self.block.text)
            if m:
                self.block.text = m.group(1) + value
        else:
            self.block.rows[self.row][self.col] = value

    def row_cells(self) -> list[str]:
        return [self.get()] if self.row < 0 else self.block.rows[self.row]


def _walk(blocks: list[Block]) -> list[Block]:
    out: list[Block] = []
    for b in blocks:
        out.append(b)
        out.extend(_walk(b.children))
    return out


def _rename(doc: Doc, new_id: str) -> None:
    """Give a built document a batch-unique id (facts, block references and truth ids)."""

    old = doc.doc_id

    def fid(x: str) -> str:
        return new_id + x[len(old) :] if x.startswith(old + ":") else x

    doc.doc_id = new_id
    doc.facts = {fid(k): f for k, f in doc.facts.items()}
    for f in doc.facts.values():
        f.fact_id = fid(f.fact_id)
    for b in _walk(doc.blocks):
        b.facts = [fid(x) for x in b.facts]
        b.row_facts = {r: [fid(x) for x in v] for r, v in b.row_facts.items()}
        b.refs = [(role, fid(x)) for role, x in b.refs]
        b.row_refs = {r: [(role, fid(x)) for role, x in v] for r, v in b.row_refs.items()}


def _value_tokens(f: ir.Fact) -> list[str]:
    return [v for v in (f.lower, f.upper, f.nominal, f.value) if v]


def _slots(doc: Doc) -> list[Slot]:
    """Table cells that hold exactly one target fact's canonical value and little else."""

    owners: Counter[str] = Counter()
    for b in _walk(doc.blocks):
        for x in b.facts:
            owners[x] += 1
        for v in b.row_facts.values():
            for x in v:
                owners[x] += 1

    def eligible(fid: str) -> ir.Fact | None:
        f = doc.facts.get(fid)
        if f is None or f.status != ir.STATED or owners[fid] != 1:
            return None
        if f.comparator in NUMERIC or (f.authority == ir.MEASURED and f.value):
            return f
        return None

    out: list[Slot] = []
    for b in _walk(doc.blocks):
        if b.kind == "para" and len(b.facts) == 1 and (f := eligible(b.facts[0])):
            m = _LEADER.match(b.text)
            tokens = [_norm(t) for t in _value_tokens(f)]
            if (
                m
                and tokens
                and any(t in _norm(m.group(2)) for t in tokens)
                and len(m.group(2)) <= 40
            ):
                out.append(Slot(b.facts[0], b))
            continue
        if b.kind != "table":
            continue
        for r, fids in sorted(b.row_facts.items()):
            if len(fids) != 1 or r < b.header_rows:
                continue
            f = eligible(fids[0])
            if f is None:
                continue
            tokens = [_norm(t) for t in _value_tokens(f)]
            if not tokens or any("E" in t.upper() for t in tokens):
                continue
            row = b.rows[r]
            hits = [c for c, cell in enumerate(row) if any(t in _norm(cell) for t in tokens)]
            if len(hits) == 1 and len(row[hits[0]]) <= 40 and not re.search(r"[;:]", row[hits[0]]):
                out.append(Slot(fids[0], b, r, hits[0]))
    return out


def _clear(f: ir.Fact) -> None:
    for key in ("authority", "comparator", "lower", "upper", "nominal", "tol_plus", "tol_minus"):
        setattr(f, key, None)
    f.value = f.typical = f.unit_as_written = None
    f.allowed = ()


def _doc_text(doc: Doc) -> str:
    parts = [b.text for b in _walk(doc.blocks)]
    parts += [cell for b in _walk(doc.blocks) for row in b.rows for cell in row]
    return "\n".join(parts)


def _unit_removable(slot: Slot, unit: str) -> bool:
    b = slot.block
    if slot.row >= 0 and any(unit in cell for row in b.rows[: b.header_rows] for cell in row):
        return False  # unit stated in a column header: not missing
    return sum(unit in cell for cell in slot.row_cells()) == 1 and slot.get().count(unit) >= 1


def apply_challenges(doc: Doc, seed: int) -> Counter[str]:
    """Apply up to 2 of each challenge (placeholder, missing attachment, missing unit)."""

    rng = rng_for(seed, "challenge", doc.doc_id)
    slots = _slots(doc)
    rng.shuffle(slots)
    done: Counter[str] = Counter()
    text = _doc_text(doc)
    attachment = next((a for a in rng.sample(ATTACHMENTS, len(ATTACHMENTS)) if a not in text), "")
    for slot in slots:
        f = doc.facts[slot.fact_id]
        uw = f.unit_as_written
        if done["UNIT_MISSING"] < 2 and uw and uw not in ("1", "") and _unit_removable(slot, uw):
            slot.set(re.sub(r"\s{2,}", " ", slot.get().replace(uw, "")).strip())
            f.unit_as_written = None
            f.nuisances.append("UNIT_MISSING")
            done["UNIT_MISSING"] += 1
        elif done["MISSING_ATTACHMENT"] < 2 and attachment:
            slot.set(f"see {attachment}")
            _clear(f)
            f.status, f.delegated_to = ir.DELEGATED, attachment
            f.nuisances += ["MISSING_ATTACHMENT", "DELEGATED_VALUE"]
            done["MISSING_ATTACHMENT"] += 1
        elif done["PLACEHOLDER"] < 2:
            token = rng.choice(PLACEHOLDER_TOKENS)
            slot.set(token)
            _clear(f)
            f.status, f.text = ir.PLACEHOLDER, token
            f.nuisances.append("PLACEHOLDER")
            done["PLACEHOLDER"] += 1
        else:
            continue
        if sum(done.values()) >= 6:
            break
    doc.doc_nuisances.extend(sorted(done))
    return done


def build_challenge(out: Path, *, split: str = "dev", seed: int | None = None) -> dict[str, Any]:
    if split not in PLANS:
        raise CorpusError(f"unknown split {split}; choose from {sorted(PLANS)}")
    if out.exists():
        raise CorpusError(f"{out} already exists; choose a new directory")
    seed = CHALLENGE_SEEDS[split] if seed is None else seed
    batch_id = f"V3C-{split}-{seed}"
    register = load_register()
    world = build_world(register, seed=seed, suppliers_per_family=SUPPLIERS_PER_FAMILY)
    docs: list[Doc] = []
    applied: Counter[str] = Counter()
    for fi, fam in enumerate(register.families.values()):
        sups = world.suppliers[fam.code]
        for k, (genre, layout, force_xlsx) in enumerate(PLANS[split]):
            tier = ("realistic", "hard")[(fi + k) % 2]
            doc = LAYOUTS[genre][layout](world, fam, sups[k % len(sups)], k, tier, MAX_PAGES)
            doc.layout_name = layout
            if force_xlsx:
                doc.fmt = "xlsx"
            _rename(
                doc, f"V3C{split[0].upper()}-{fam.code[:2]}-{genre.split('_')[-1][:4]}-{k + 1:02d}"
            )
            applied += apply_challenges(doc, seed)
            docs.append(doc)
    out.mkdir(parents=True)
    (out / "truth").mkdir()
    files: dict[str, str] = {}
    records: list[dict[str, Any]] = []
    problems: list[str] = []
    for doc in docs:
        data = _render(doc)
        annotate(doc)
        problems += validate_doc(doc, MAX_PAGES)
        rel = f"docs/{doc.family.lower()}/{doc.doc_id}.{doc.fmt}"
        (out / rel).parent.mkdir(parents=True, exist_ok=True)
        (out / rel).write_bytes(data)
        sha = hashlib.sha256(data).hexdigest()
        files[rel] = sha
        record = _doc_record(doc, rel, sha)
        record["batch_id"] = batch_id
        records.append(record)
    if problems:
        raise CorpusError("challenge validation failed:\n" + "\n".join(problems[:50]))
    products, reqs = _world_truth(world)
    for name, rows in (("documents", records), ("products", products), ("requirements", reqs)):
        files[f"truth/{name}.jsonl"] = hashlib.sha256(
            _jsonl(out / "truth" / f"{name}.jsonl", rows)
        ).hexdigest()
    reg_bytes = REGISTER_PATH.read_bytes()
    (out / "truth" / "ctq_register.json").write_bytes(reg_bytes)
    files["truth/ctq_register.json"] = hashlib.sha256(reg_bytes).hexdigest()
    status = Counter(f["status"] for r in records for f in r["facts"])
    pages = [r["pages"] for r in records if r["format"] == "pdf"]
    manifest: dict[str, Any] = {
        "dataset_type": DATASET_TYPE,
        "batch_id": batch_id,
        "challenge_version": CHALLENGE_VERSION,
        "corpus_version": CORPUS_VERSION,
        "split": split,
        "seed": seed,
        "generator": GENERATOR_NAME,
        "generator_version": __version__,
        "register_version": register.version,
        "evidence_class": "SYNTHETIC",
        "status": STATUS,
        "plan": [{"genre": g, "layout": lay, "force_xlsx": x} for g, lay, x in PLANS[split]],
        "documents": len(records),
        "by_genre": dict(sorted(Counter(r["genre"] for r in records).items())),
        "by_layout": dict(sorted(Counter(r["layout"] for r in records).items())),
        "by_format": dict(sorted(Counter(r["format"] for r in records).items())),
        "by_tier": dict(sorted(Counter(r["tier"] for r in records).items())),
        "holdout_layout_documents": sum(r["layout"] in HOLDOUT_LAYOUTS for r in records),
        "challenge_facts": dict(sorted(applied.items())),
        "reference_roles": dict(
            sorted(
                Counter(
                    x["role"] for r in records for f in r["facts"] for x in f.get("references", [])
                ).items()
            )
        ),
        "fact_status": dict(sorted(status.items())),
        "facts": sum(status.values()),
        "pdf_pages": {"min": min(pages), "max": max(pages), "total": sum(pages)},
        "pdf_page_bands": page_bands(pages),
        "files": dict(sorted(files.items())),
        "limitations": [
            "SYNTHETIC: limits are assumptions, not QA-approved; not expert-reviewed.",
            "Targeted challenge batch: scenario shares are deliberately high, not realistic.",
            "Transforms touch table cells and dot-leader lines only; prose values are untouched.",
        ],
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", "utf-8"
    )
    return manifest
