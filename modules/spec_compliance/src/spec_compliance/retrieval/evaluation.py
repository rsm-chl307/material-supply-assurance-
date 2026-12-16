"""Retrieval evaluation on a SYNTHETIC document set (P3-WP3; V9 protocol preparation).

Relevance comes from the **generator truth** (``truth/spec_rows.jsonl``, ``coa_rows.jsonl``:
document id + row index + parameter), never from the parser's own label mapping, so the
evaluation does not grade the parser against itself.

Two tasks, three query styles (English canonical, English paraphrase, Traditional Chinese):

* ``document``: the user is looking at one document and asks for one parameter. Candidates are
  that document's chunks; relevant = the row(s) holding the parameter. Recall@k and MRR.
* ``family``: the user asks across all documents of one material family. Relevant = every row of
  that parameter in the family. Precision@k (share of the top k that are the right parameter)
  and Hit@1.

k values are reported for 1 / 3 / 5 (document) and 5 / 10 (family); the primary k for the V9
gate is an Owner decision (OPEN_QUESTIONS C7). Results are SYNTHETIC: they validate the
pipeline and compare methods on known data, not real-world retrieval quality.
"""

from __future__ import annotations

import hashlib
import json
from collections import defaultdict
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from pathlib import Path
from typing import Any

import numpy as np

from domain_contracts.master import MaterialFamily
from domain_contracts.provenance import DataOrigin
from spec_compliance.parsing import DocumentChunk, parse_document
from spec_compliance.retrieval.bm25 import Bm25Index
from spec_compliance.retrieval.fusion import rrf
from spec_compliance.retrieval.store import IndexedDocument, storage_chunk_id

STYLES = ("en", "en_paraphrase", "zh_tw")
DOC_K = (1, 3, 5)
FAMILY_K = (5, 10)
CANDIDATE_DEPTH = 50  # per method before fusion

#: Query wording per parameter: (English, English paraphrase, Traditional Chinese).
#: The paraphrase deliberately avoids the most common label words.
QUERIES: dict[str, tuple[str, str, str]] = {
    "glass.thickness": (
        "glass thickness",
        "how thick is the glass sheet",
        "玻璃厚度",
    ),
    "glass.transmittance": (
        "solar transmittance of the glass",
        "how much light passes through the glass",
        "玻璃透光率",
    ),
    "glass.iron_content": (
        "iron content Fe2O3",
        "ferric oxide level in the glass",
        "鐵含量",
    ),
    "glass.length": ("glass length", "long side dimension of the glass sheet", "玻璃長度"),
    "glass.width": ("glass width", "short side dimension of the glass sheet", "玻璃寬度"),
    "glass.surface_compressive_stress": (
        "surface compressive stress",
        "tempering stress at the glass surface",
        "表面壓應力",
    ),
    "encapsulant.thickness": (
        "film thickness",
        "how thick is the encapsulant sheet",
        "膠膜厚度",
    ),
    "encapsulant.transmittance": (
        "light transmittance of the film",
        "how much light passes through the encapsulant",
        "膠膜透光率",
    ),
    "encapsulant.gel_content": (
        "gel content",
        "degree of crosslinking after lamination",
        "交聯度",
    ),
    "encapsulant.volume_resistivity": (
        "volume resistivity",
        "electrical insulation resistance of the film",
        "體積電阻率",
    ),
    "encapsulant.density": ("film density", "mass per volume of the encapsulant", "膠膜密度"),
    "encapsulant.type": ("encapsulant type", "which polymer the film is made of", "膠膜材質"),
    "frame.alloy_temper": (
        "alloy and temper",
        "aluminium grade and heat treatment state",
        "鋁合金牌號與質別",
    ),
    "frame.wall_thickness": (
        "profile wall thickness",
        "minimum thickness of the extrusion walls",
        "壁厚",
    ),
    "frame.anodizing_thickness": (
        "anodizing thickness",
        "oxide coating layer on the aluminium",
        "陽極氧化膜厚",
    ),
    "frame.length": ("frame length", "cut length of the aluminium profile", "邊框長度"),
    "frame.tensile_strength": (
        "tensile strength",
        "maximum stress before the aluminium breaks",
        "抗拉強度",
    ),
    "frame.yield_strength": (
        "yield strength",
        "stress at 0.2% permanent deformation",
        "降伏強度",
    ),
    "cell.efficiency": (
        "cell efficiency",
        "power conversion ratio of the solar cell",
        "電池轉換效率",
    ),
    "cell.efficiency_bin": ("efficiency bin", "efficiency class grouping", "效率分檔"),
    "cell.voc": ("open-circuit voltage", "Voc of the cell", "開路電壓"),
    "cell.thickness": ("cell thickness", "how thick is the silicon wafer", "電池片厚度"),
    "cell.side_length": ("cell side length", "wafer edge dimension", "電池片邊長"),
    "cell.bifaciality": ("bifaciality", "rear to front efficiency ratio", "雙面率"),
    "jbox.rated_current": ("rated current", "maximum continuous current", "額定電流"),
    "jbox.rated_voltage": ("rated system voltage", "maximum system voltage", "額定系統電壓"),
    "jbox.contact_resistance": (
        "contact resistance",
        "resistance across the connector contacts",
        "接觸電阻",
    ),
    "jbox.ip_rating": ("IP rating", "ingress protection against dust and water", "防護等級"),
    "jbox.operating_temp_max": (
        "maximum operating temperature",
        "highest ambient temperature in service",
        "最高工作溫度",
    ),
}


def query_text(parameter: str, style: str) -> str:
    return QUERIES[parameter][STYLES.index(style)]


# ---------------------------------------------------------------- corpus


@dataclass(slots=True)
class ParsedDoc:
    doc: IndexedDocument
    chunks: list[DocumentChunk]


@dataclass(slots=True)
class Corpus:
    """Parsed documents plus relevance: storage chunk id -> (document_id, family, parameter)."""

    docs: list[ParsedDoc] = field(default_factory=list)
    texts: dict[str, str] = field(default_factory=dict)
    chunk_doc: dict[str, str] = field(default_factory=dict)
    chunk_family: dict[str, str] = field(default_factory=dict)
    relevant_param: dict[str, str] = field(default_factory=dict)  # truth, table rows only
    parse_errors: list[str] = field(default_factory=list)

    @property
    def chunk_ids(self) -> list[str]:
        return list(self.texts)


def _jsonl(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def load_corpus(dataset: Path, parser_version: str) -> Corpus:
    truth = dataset / "truth"
    eff = {
        r["spec_id"]: date.fromisoformat(r["effective_from"])
        for r in _jsonl(truth / "spec_versions.jsonl")
    }
    rows = _jsonl(truth / "spec_rows.jsonl") + _jsonl(truth / "coa_rows.jsonl")
    truth_param = {(r["document_id"], r["row_index"]): r["parameter"] for r in rows}
    out = Corpus()
    for d in _jsonl(truth / "documents.jsonl"):
        if d.get("data_origin") != "SYNTHETIC":
            raise ValueError(f"{d['document_id']}: only SYNTHETIC sets are evaluated here")
        path = dataset / d["path"]
        at = datetime.combine(eff[d["spec_id"]], time(12, 0), tzinfo=UTC)
        pr = parse_document(
            path,
            data_origin=DataOrigin.SYNTHETIC,
            recorded_at=at,
            family=MaterialFamily(d["family"]),
            source_reference=d["path"],
        )
        if not pr.report.ok:
            out.parse_errors.append(f"{d['document_id']}: {'; '.join(pr.report.errors)}")
            continue
        doc = IndexedDocument(
            document_id=d["document_id"],
            doc_type=d["doc_type"],
            file_format=d["format"],
            file_sha256=_sha256(path),
            source_reference=d["path"],
            data_origin="SYNTHETIC",
            parser_version=parser_version,
            parsed_at=at,
            material_family=d["family"],
            spec_id=d.get("spec_id"),
            spec_version=d.get("spec_version"),
        )
        out.docs.append(ParsedDoc(doc, pr.chunks))
        for ch in pr.chunks:
            cid = storage_chunk_id(doc.document_key, str(ch.kind), ch.ordinal)
            out.texts[cid] = ch.text
            out.chunk_doc[cid] = doc.document_id
            out.chunk_family[cid] = d["family"]
            if ch.row_index is not None:
                p = truth_param.get((d["document_id"], ch.row_index))
                if p is not None:
                    out.relevant_param[cid] = p
    return out


# ---------------------------------------------------------------- rankers

Ranker = Callable[[str, str, Sequence[str]], list[str]]  # (query, style, candidates) -> ranking


class Rankers:
    """BM25, exact dense (cosine on normalised vectors) and RRF hybrid over a candidate set."""

    def __init__(
        self,
        corpus: Corpus,
        chunk_vectors: Mapping[str, Sequence[float]] | None,
        query_vectors: Mapping[str, Sequence[float]] | None,
    ) -> None:
        self.corpus = corpus
        self._cv = chunk_vectors
        self._qv = query_vectors
        self._bm25: dict[tuple[str, ...], Bm25Index] = {}

    def _index(self, candidates: Sequence[str]) -> Bm25Index:
        key = tuple(candidates)
        if key not in self._bm25:
            self._bm25[key] = Bm25Index([(c, self.corpus.texts[c]) for c in candidates])
        return self._bm25[key]

    def bm25(self, query: str, candidates: Sequence[str]) -> list[str]:
        return [s.key for s in self._index(candidates).search(query, CANDIDATE_DEPTH)]

    def dense(self, query: str, candidates: Sequence[str]) -> list[str]:
        if self._cv is None or self._qv is None:
            raise ValueError("dense ranking needs chunk and query vectors")
        cands = [c for c in candidates if c in self._cv]
        if not cands:
            return []
        m = np.asarray([self._cv[c] for c in cands], dtype=np.float64)
        sims = m @ np.asarray(self._qv[query], dtype=np.float64)
        order = sorted(range(len(cands)), key=lambda i: (-float(sims[i]), cands[i]))
        return [cands[i] for i in order[:CANDIDATE_DEPTH]]

    def hybrid(self, query: str, candidates: Sequence[str]) -> list[str]:
        return rrf([self.bm25(query, candidates), self.dense(query, candidates)])


# ---------------------------------------------------------------- metrics


def recall_at(ranking: Sequence[str], relevant: set[str], k: int) -> float:
    return len(set(ranking[:k]) & relevant) / len(relevant)


def reciprocal_rank(ranking: Sequence[str], relevant: set[str]) -> float:
    for i, key in enumerate(ranking, start=1):
        if key in relevant:
            return 1.0 / i
    return 0.0


def precision_at(ranking: Sequence[str], relevant: set[str], k: int) -> float:
    return len(set(ranking[:k]) & relevant) / k


def _mean(xs: Sequence[float]) -> float:
    return round(sum(xs) / len(xs), 4) if xs else 0.0


def evaluate(corpus: Corpus, rankers: Rankers, methods: Sequence[str]) -> dict[str, Any]:
    by_doc: dict[str, list[str]] = defaultdict(list)
    by_family: dict[str, list[str]] = defaultdict(list)
    for cid in corpus.chunk_ids:
        by_doc[corpus.chunk_doc[cid]].append(cid)
        by_family[corpus.chunk_family[cid]].append(cid)
    rel_doc: dict[tuple[str, str], set[str]] = defaultdict(set)
    rel_fam: dict[tuple[str, str], set[str]] = defaultdict(set)
    for cid, p in corpus.relevant_param.items():
        rel_doc[(corpus.chunk_doc[cid], p)].add(cid)
        rel_fam[(corpus.chunk_family[cid], p)].add(cid)
    missing = sorted({p for _, p in rel_doc} - set(QUERIES))
    if missing:
        raise ValueError(f"no query wording for parameters {missing}")

    results: dict[str, Any] = {"document": {}, "family": {}}
    for method in methods:
        rank: Callable[[str, Sequence[str]], list[str]] = getattr(rankers, method)
        for style in STYLES:
            rec: dict[int, list[float]] = {k: [] for k in DOC_K}
            rr: list[float] = []
            for (doc_id, p), rel in sorted(rel_doc.items()):
                ranking = rank(query_text(p, style), by_doc[doc_id])
                for k in DOC_K:
                    rec[k].append(recall_at(ranking, rel, k))
                rr.append(reciprocal_rank(ranking, rel))
            results["document"][f"{method}/{style}"] = {
                "queries": len(rr),
                **{f"recall@{k}": _mean(rec[k]) for k in DOC_K},
                "mrr": _mean(rr),
            }
            prec: dict[int, list[float]] = {k: [] for k in FAMILY_K}
            hit1: list[float] = []
            for (fam, p), rel in sorted(rel_fam.items()):
                ranking = rank(query_text(p, style), by_family[fam])
                for k in FAMILY_K:
                    prec[k].append(precision_at(ranking, rel, k))
                hit1.append(1.0 if ranking[:1] and ranking[0] in rel else 0.0)
            results["family"][f"{method}/{style}"] = {
                "queries": len(hit1),
                **{f"precision@{k}": _mean(prec[k]) for k in FAMILY_K},
                "hit@1": _mean(hit1),
            }
    return results


def all_query_texts() -> list[str]:
    return sorted({q for qs in QUERIES.values() for q in qs})
