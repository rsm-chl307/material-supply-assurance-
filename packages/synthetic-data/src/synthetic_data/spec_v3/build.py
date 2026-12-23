"""Build the v3 corpus: world model -> genre documents -> rendered files + truth + manifest.

Presets (Owner decision 2a): ``small`` = 5 families x 10 genres x 3 instances (one per tier:
clean, realistic, hard) = 150 documents; ``standard`` = 13 instances per family and genre
(650 documents) and 6 suppliers per family. Both allow up to 60 pages.

v3.1 (Owner decisions 1a and 2a, 2026-12-20): each document is built by a **layout family**
(``layouts.LAYOUTS``), rotated per family and instance. ``split="dev"`` never uses the
holdout families; ``split="holdout"`` uses an unseen family for every other document and
should be built with its own seed. The manifest carries diversity metrics (``diversity``).

Output (a new directory; never overwrites)::

    docs/<family>/<doc_id>.pdf|.xlsx
    truth/documents.jsonl          one record per document, one fact per applicable CTQ
    truth/products.jsonl           supplier guarantees vs buyer requirements (world truth)
    truth/requirements.jsonl       buyer requirement per CTQ and variant, with amendments
    truth/ctq_register.json        the register used
    manifest.json                  counts, nuisance totals, page statistics, sha256 per file
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from synthetic_data import GENERATOR_NAME, __version__
from synthetic_data.spec_v3 import CORPUS_VERSION, DATASET_TYPE, STATUS, ir
from synthetic_data.spec_v3.anchors import annotate
from synthetic_data.spec_v3.ctq import REGISTER_PATH, Family, load_register
from synthetic_data.spec_v3.diversity import diversity, page_bands
from synthetic_data.spec_v3.genres import GENRES, TIERS
from synthetic_data.spec_v3.ir import Doc
from synthetic_data.spec_v3.layouts import HOLDOUT_LAYOUTS, LAYOUTS, SPLITS, pick_layout
from synthetic_data.spec_v3.layouts_demo import DEMO_LAYOUTS, LAYOUTS_DEMO
from synthetic_data.spec_v3.layouts_demo import SPLIT as DEMO
from synthetic_data.spec_v3.layouts_holdout2 import (
    HOLDOUT2_LAYOUTS,
    LAYOUTS_2,
    pick_layout2,
)
from synthetic_data.spec_v3.layouts_holdout2 import SPLIT as HOLDOUT2
from synthetic_data.spec_v3.layouts_holdout3 import (
    HOLDOUT3_LAYOUTS,
    LAYOUTS_3,
    pick_layout3,
)
from synthetic_data.spec_v3.layouts_holdout3 import SPLIT as HOLDOUT3
from synthetic_data.spec_v3.layouts_holdout4 import (
    HOLDOUT4_LAYOUTS,
    LAYOUTS_4,
    pick_layout4,
)
from synthetic_data.spec_v3.layouts_holdout4 import SPLIT as HOLDOUT4
from synthetic_data.spec_v3.layouts_holdout5 import (
    HOLDOUT5_LAYOUTS,
    LAYOUTS_5,
    pick_layout5,
)
from synthetic_data.spec_v3.layouts_holdout5 import SPLIT as HOLDOUT5
from synthetic_data.spec_v3.layouts_holdout6 import (
    HOLDOUT6_LAYOUTS,
    LAYOUTS_6,
    pick_layout6,
)
from synthetic_data.spec_v3.layouts_holdout6 import SPLIT as HOLDOUT6
from synthetic_data.spec_v3.layouts_holdout7 import (
    HOLDOUT7_LAYOUTS,
    LAYOUTS_7,
    pick_layout7,
)
from synthetic_data.spec_v3.layouts_holdout7 import SPLIT as HOLDOUT7
from synthetic_data.spec_v3.render_pdf import render_pdf
from synthetic_data.spec_v3.render_xlsx import render_xlsx
from synthetic_data.spec_v3.world import World, build_world


class CorpusError(RuntimeError):
    pass


@dataclass(frozen=True, slots=True)
class Preset:
    name: str
    suppliers_per_family: int
    instances: int
    max_pages: int


PRESETS = {
    "small": Preset("small", 3, 3, 60),
    "standard": Preset("standard", 6, 13, 60),
}


def _docs_for(world: World, fam: Family, genre: str, preset: Preset, split: str) -> list[Doc]:
    sups = world.suppliers[fam.code]
    out: list[Doc] = []
    # Rotate tiers across families and genres so supplier style, language and tier are not
    # confounded; every family x genre still receives each tier. Layout families rotate with
    # a different offset so layout and tier are not confounded either.
    fam_index = list(world.register.families).index(fam.code)
    offset = fam_index + GENRES.index(genre)
    for i in range(preset.instances):
        tier = TIERS[(i + offset) % len(TIERS)]
        if split == HOLDOUT2:
            layout, builder = pick_layout2(genre, i, fam_index)
        elif split == HOLDOUT3:
            layout, builder = pick_layout3(genre, i, fam_index)
        elif split == HOLDOUT4:
            layout, builder = pick_layout4(genre, i, fam_index)
        elif split == HOLDOUT5:
            layout, builder = pick_layout5(genre, i, fam_index)
        elif split == HOLDOUT6:
            layout, builder = pick_layout6(genre, i, fam_index)
        elif split == HOLDOUT7:
            layout, builder = pick_layout7(genre, i, fam_index)
        elif split == DEMO:
            ((layout, builder),) = LAYOUTS_DEMO[genre].items()
        else:
            layout = pick_layout(genre, split, i, fam_index)
            builder = LAYOUTS[genre][layout]
        doc = builder(world, fam, sups[i % len(sups)], i, tier, preset.max_pages)
        doc.layout_name = layout
        out.append(doc)
    return out


def _render(doc: Doc) -> bytes:
    return render_xlsx(doc) if doc.fmt == "xlsx" else render_pdf(doc)


def validate_doc(doc: Doc, max_pages: int) -> list[str]:
    """Fail-closed checks on one rendered document; returns problems (empty = valid)."""
    problems: list[str] = []
    if doc.fmt == "pdf" and not 1 <= doc.pages <= max_pages:
        problems.append(f"{doc.doc_id}: {doc.pages} pages outside 1..{max_pages}")
    stated = [f for f in doc.facts.values() if f.status != ir.NOT_STATED]
    if not stated and "EDITORIAL_ONLY" not in doc.doc_nuisances:
        problems.append(f"{doc.doc_id}: no CTQ stated")
    for f in stated:
        if doc.fmt == "pdf" and not f.pages:
            problems.append(f"{f.fact_id}: stated but no page locator")
        if doc.fmt == "xlsx" and not f.cells:
            problems.append(f"{f.fact_id}: stated but no cell locator")
        if f.status == ir.STATED and f.authority is None:
            problems.append(f"{f.fact_id}: stated without authority")
        if f.status == ir.DELEGATED and not f.delegated_to:
            problems.append(f"{f.fact_id}: delegated without target")
        if f.status == ir.CONFLICT and len(f.conflict_values) < 2:
            problems.append(f"{f.fact_id}: conflict without two values")
    return problems


def _doc_record(
    doc: Doc, rel: str, sha: str, unseen: frozenset[str] = HOLDOUT_LAYOUTS
) -> dict[str, Any]:
    return {
        "doc_id": doc.doc_id,
        "file": rel,
        "sha256": sha,
        "format": doc.fmt,
        "genre": doc.genre,
        "family": doc.family,
        "tier": doc.tier,
        "language": doc.language,
        "title": doc.title,
        "issuer": doc.issuer,
        "issuer_role": doc.issuer_role,
        "doc_number": doc.doc_number,
        "revision": doc.revision,
        "issued": doc.issued,
        "target_product": doc.target_product,
        "target_variant": doc.target_variant,
        "amends": doc.amends,
        "layout": doc.layout_name,
        "layout_holdout": doc.layout_name in unseen,
        "families": doc.families or [doc.family],
        "target_variants": doc.target_variants or {doc.family: doc.target_variant},
        "pages": doc.pages,
        "nuisances": sorted(
            set(doc.doc_nuisances) | {n for f in doc.facts.values() for n in f.nuisances}
        ),
        "facts": [doc.facts[k].as_dict() for k in sorted(doc.facts)],
        "evidence_class": "SYNTHETIC",
        "status": STATUS,
    }


def _world_truth(world: World) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    products, reqs = [], []
    for code, fam in world.register.families.items():
        for variant in fam.variants:
            for c in fam.ctqs:
                if not c.applies_to(variant):
                    continue
                amds = [
                    a
                    for a in world.amendments.get(code, [])
                    if a.ctq_id == c.ctq_id and a.variant == variant
                ]
                reqs.append(
                    {
                        "family": code,
                        "variant": variant,
                        "ctq_id": c.ctq_id,
                        "criticality": c.criticality,
                        "comparator": c.comparator,
                        "unit": c.unit,
                        "base": c.requirement_for(variant).as_dict(),
                        "amendments": [
                            {"effective": a.effective.isoformat(), "new": a.new.as_dict()}
                            for a in amds
                        ],
                    }
                )
        for sup in world.suppliers[code]:
            for p in sup.products:
                products.append(
                    {
                        "product_id": p.product_id,
                        "grade": p.grade,
                        "supplier_id": sup.supplier_id,
                        "family": code,
                        "variant": p.variant,
                        "supplier_style": sup.style,
                        "values": {
                            cid: {
                                "guaranteed": v.guaranteed.as_dict(),
                                "typical": v.typical,
                                "measured_lot": v.measured,
                                "guarantee_meets_base_requirement": not v.weak,
                            }
                            for cid, v in sorted(p.values.items())
                        },
                    }
                )
    return products, reqs


def _jsonl(path: Path, rows: list[dict[str, Any]]) -> bytes:
    data = "".join(json.dumps(r, ensure_ascii=False, sort_keys=True) + "\n" for r in rows)
    raw = data.encode("utf-8")
    path.write_bytes(raw)
    return raw


def build_corpus(
    out: Path,
    *,
    seed: int = 1,
    preset: str = "small",
    genres: tuple[str, ...] = GENRES,
    split: str = "dev",
) -> dict[str, Any]:
    if preset not in PRESETS:
        raise CorpusError(f"unknown preset {preset}; choose from {sorted(PRESETS)}")
    later = {
        HOLDOUT2: HOLDOUT2_LAYOUTS,
        HOLDOUT3: HOLDOUT3_LAYOUTS,
        HOLDOUT4: HOLDOUT4_LAYOUTS,
        HOLDOUT5: HOLDOUT5_LAYOUTS,
        HOLDOUT6: HOLDOUT6_LAYOUTS,
        HOLDOUT7: HOLDOUT7_LAYOUTS,
        DEMO: DEMO_LAYOUTS,
    }
    if split not in (*SPLITS, *later):
        raise CorpusError(f"unknown split {split}; choose from {[*SPLITS, *later]}")
    unseen = later.get(split, HOLDOUT_LAYOUTS)
    if split == HOLDOUT2:  # only the supplier genres have second-generation families
        genres = tuple(g for g in genres if g in LAYOUTS_2)
    elif split == HOLDOUT3:
        genres = tuple(g for g in genres if g in LAYOUTS_3)
    elif split == HOLDOUT4:
        genres = tuple(g for g in genres if g in LAYOUTS_4)
    elif split == HOLDOUT5:
        genres = tuple(g for g in genres if g in LAYOUTS_5)
    elif split == HOLDOUT6:
        genres = tuple(g for g in genres if g in LAYOUTS_6)
    elif split == HOLDOUT7:
        genres = tuple(g for g in genres if g in LAYOUTS_7)
    elif split == DEMO:
        genres = tuple(g for g in genres if g in LAYOUTS_DEMO)
    if out.exists():
        raise CorpusError(f"{out} already exists; choose a new directory")
    cfg = PRESETS[preset]
    register = load_register()
    world = build_world(register, seed=seed, suppliers_per_family=cfg.suppliers_per_family)
    docs: list[Doc] = []
    for fam in register.families.values():
        for genre in genres:
            docs.extend(_docs_for(world, fam, genre, cfg, split))
    ids = [d.doc_id for d in docs]
    if len(ids) != len(set(ids)):
        raise CorpusError("duplicate document ids")
    out.mkdir(parents=True)
    (out / "truth").mkdir()
    files: dict[str, str] = {}
    records: list[dict[str, Any]] = []
    problems: list[str] = []
    for doc in docs:
        data = _render(doc)
        annotate(doc)
        problems += validate_doc(doc, cfg.max_pages)
        rel = f"docs/{doc.family.lower()}/{doc.doc_id}.{doc.fmt}"
        path = out / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        sha = hashlib.sha256(data).hexdigest()
        files[rel] = sha
        records.append(_doc_record(doc, rel, sha, unseen))
    if problems:
        raise CorpusError("corpus validation failed:\n" + "\n".join(problems[:50]))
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
        "corpus_version": CORPUS_VERSION,
        "preset": preset,
        "split": split,
        "seed": seed,
        "generator": GENERATOR_NAME,
        "generator_version": __version__,
        "register_version": register.version,
        "evidence_class": "SYNTHETIC",
        "status": STATUS,
        "documents": len(records),
        "by_genre": dict(sorted(Counter(r["genre"] for r in records).items())),
        "by_tier": dict(sorted(Counter(r["tier"] for r in records).items())),
        "by_format": dict(sorted(Counter(r["format"] for r in records).items())),
        "by_language": dict(sorted(Counter(r["language"] for r in records).items())),
        "fact_status": dict(sorted(status.items())),
        "facts": sum(status.values()),
        "nuisance_documents": dict(
            sorted(Counter(n for r in records for n in r["nuisances"]).items())
        ),
        "pdf_pages": {"min": min(pages), "max": max(pages), "total": sum(pages)},
        "pdf_page_bands": page_bands(pages),
        "reference_roles": dict(
            sorted(
                Counter(
                    x["role"] for r in records for f in r["facts"] for x in f.get("references", [])
                ).items()
            )
        ),
        "by_layout": dict(sorted(Counter(r["layout"] for r in records).items())),
        "holdout_layouts": sorted(unseen),
        "holdout_layout_documents": sum(r["layout_holdout"] for r in records),
        "diversity": diversity(docs),
        "files": dict(sorted(files.items())),
        "limitations": [
            "SYNTHETIC: limits are assumptions, not QA-approved; not expert-reviewed.",
            "Digital text layer; scanned twins are built separately (corpus-v3-scan).",
            "Layout families are hand-written templates; real documents vary more.",
            "Nuisance shares are design choices, not measured real-world frequencies.",
        ],
    }
    (out / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", "utf-8"
    )
    return manifest
