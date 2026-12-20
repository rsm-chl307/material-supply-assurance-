"""Corpus diversity metrics (v3.1, Owner decision 1a item 5).

Three questions, answered from the rendered documents' IR so they cost no PDF parsing:

* **Structure.** How many distinct structural signatures does each genre have? A signature
  is the sequence of block kinds (runs of paragraphs collapsed) plus each table's column
  count and header words with digits removed. One signature per genre means every document
  of that genre has the same skeleton.
* **Near-duplicates.** For each document, the highest Jaccard similarity of its word
  5-gram shingles (digits replaced by ``#``, so values do not count as differences) to any
  other document of the same genre. A share of documents at or above 0.9 means templates
  repeat almost verbatim.
* **Dispersion.** On how many distinct pages do a document's stated CTQ facts appear, and,
  for documents of 10 pages or more, how far into the document is the first fact?
"""

from __future__ import annotations

import hashlib
import re
from collections import Counter, defaultdict
from statistics import median
from typing import Any

from synthetic_data.spec_v3 import ir
from synthetic_data.spec_v3.ir import Block, Doc

NEAR_DUPLICATE = 0.9
_DIGITS = re.compile(r"\d+([.,]\d+)?")
_WORD = re.compile(r"[^\W_]+|#", re.UNICODE)


def _norm(text: str) -> str:
    return _DIGITS.sub("#", text.lower())


def signature(doc: Doc) -> str:
    """Hash of the document skeleton (block kinds, table shapes and header words)."""
    parts: list[str] = []
    for b in _walk(doc.blocks):
        if b.kind == "para" and parts and parts[-1] == "para":
            continue
        if b.kind == "table":
            header = " ".join(_norm(c) for c in b.rows[0]) if b.rows and b.header_rows else ""
            ncols = max((len(r) for r in b.rows), default=0)
            parts.append(f"table/{ncols}/{header}")
        elif b.kind == "heading":
            parts.append(f"heading/{b.level}")
        else:
            parts.append(b.kind)
    if doc.drawing:
        parts.append("drawing/" + "/".join(sorted(k for k in doc.drawing if doc.drawing[k])))
    return hashlib.sha256("|".join(parts).encode()).hexdigest()[:16]


def _walk(blocks: list[Block]) -> list[Block]:
    out: list[Block] = []
    for b in blocks:
        out.append(b)
        if b.children:
            out.extend(_walk(b.children))
    return out


def _text(doc: Doc) -> str:
    chunks = []
    for b in _walk(doc.blocks):
        chunks.append(b.text)
        for row in b.rows:
            chunks.extend(row)
    if doc.drawing:
        chunks.extend(str(d.get("text", "")) for d in doc.drawing.get("dims", []))
        chunks.extend(str(n) for n in doc.drawing.get("notes", []))
    return _norm(" ".join(chunks))


def _h(words: list[str]) -> int:
    # Stable across processes (built-in str hashing is salted per run).
    return int.from_bytes(hashlib.blake2b(" ".join(words).encode(), digest_size=8).digest())


def shingles(doc: Doc, n: int = 5) -> set[int]:
    words = _WORD.findall(_text(doc))
    if len(words) < n:
        return {_h(words)}
    return {_h(words[i : i + n]) for i in range(len(words) - n + 1)}


def _jaccard(a: set[int], b: set[int]) -> float:
    if not a and not b:
        return 1.0
    inter = len(a & b)
    return inter / (len(a) + len(b) - inter)


def diversity(docs: list[Doc]) -> dict[str, Any]:
    by_genre: dict[str, list[Doc]] = defaultdict(list)
    for d in docs:
        by_genre[d.genre].append(d)
    genres: dict[str, Any] = {}
    all_max: list[float] = []
    for genre, items in sorted(by_genre.items()):
        sigs = Counter(signature(d) for d in items)
        sh = [shingles(d) for d in items]
        best = []
        for i in range(len(items)):
            sims = [_jaccard(sh[i], sh[j]) for j in range(len(items)) if j != i]
            best.append(max(sims) if sims else 0.0)
        all_max.extend(best)
        genres[genre] = {
            "documents": len(items),
            "layout_families": len({d.layout_name for d in items}),
            "structure_signatures": len(sigs),
            "max_similarity_mean": round(sum(best) / len(best), 4) if best else 0.0,
            "near_duplicate_share": round(sum(b >= NEAR_DUPLICATE for b in best) / len(best), 4)
            if best
            else 0.0,
        }
    pdf = [d for d in docs if d.fmt == "pdf"]
    spread = [_fact_pages(d) for d in pdf]
    long_docs = [d for d in pdf if d.pages >= 10]
    first = [min(p) / d.pages for d in long_docs if (p := _all_fact_pages(d))]
    long_spread = [_fact_pages(d) for d in long_docs]
    return {
        "near_duplicate_threshold": NEAR_DUPLICATE,
        "structure_signatures": len({signature(d) for d in docs}),
        "near_duplicate_share": round(sum(b >= NEAR_DUPLICATE for b in all_max) / len(all_max), 4)
        if all_max
        else 0.0,
        "by_genre": genres,
        "fact_pages_per_pdf": _summary(spread),
        "long_documents": len(long_docs),
        "fact_pages_per_long_pdf": _summary(long_spread),
        "long_pdfs_with_facts_on_3_or_more_pages": round(
            sum(s >= 3 for s in long_spread) / len(long_spread), 4
        )
        if long_spread
        else 0.0,
        "first_fact_position_in_long_pdfs": _summary(first, digits=3),
    }


def _all_fact_pages(doc: Doc) -> set[int]:
    return {p for f in doc.facts.values() if f.status != ir.NOT_STATED for p in f.pages}


def _fact_pages(doc: Doc) -> int:
    return len(_all_fact_pages(doc))


def _summary(values: list[float] | list[int], digits: int = 2) -> dict[str, float]:
    if not values:
        return {}
    return {
        "min": round(float(min(values)), digits),
        "median": round(float(median(values)), digits),
        "max": round(float(max(values)), digits),
    }


def page_bands(pages: list[int]) -> dict[str, int]:
    """Page-count bands used in reports (and by the Owner's review of v3.0)."""
    bands = {"1": 0, "2-9": 0, "10-39": 0, "40+": 0}
    for p in pages:
        key = "1" if p <= 1 else "2-9" if p <= 9 else "10-39" if p <= 39 else "40+"
        bands[key] += 1
    return bands
