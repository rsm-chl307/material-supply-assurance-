"""Reviewer view of an assessment: plain data for the API and the local page export."""

from __future__ import annotations

import json
import re
import unicodedata
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import pdfplumber

from spec_compliance.assessment.bridge import Assessment

DPI = 200  # sharp enough to enlarge; about 50 to 80 KB per page


def finding_views(result: Assessment, register: Path, variant: str) -> list[dict[str, Any]]:
    families = json.loads(register.read_text("utf-8"))["families"]
    ctqs = {c["ctq_id"]: c for f in families.values() for c in f["ctqs"]}
    out = []
    for f in result.findings:
        c = ctqs[f.ctq_id]
        item = f.as_dict()
        item.pop("check")
        zh = c.get("aliases", {}).get("zh") or [""]
        item |= {
            "name": c["name"],
            "name_zh": zh[0],
            "kind": c["kind"],
            "comparator": c["comparator"],
            "unit": "" if c["unit"] == "1" else c["unit"],
            "requirement": {
                **c["requirement"],
                **(c.get("variant_requirements", {}).get(variant) or {}),
            },
        }
        out.append(item)
    return out


_NUMBER = re.compile(r"\d+(?:[.,]\d+)?")


def _tokens(text: str) -> list[str]:
    return re.findall(r"[^\W_]+", unicodedata.normalize("NFKC", text).lower())


def locate(words: Sequence[dict[str, Any]], quote: str) -> list[float] | None:
    """Bounding box (x0, top, x1, bottom) of the text lines that best match ``quote``.

    A line with the numbers of the quote counts more: repeated sentences differ only in them.
    """
    want = set(_tokens(quote))
    if not want:
        return None
    lines: list[list[dict[str, Any]]] = []
    for w in sorted(words, key=lambda w: (round(w["top"]), w["x0"])):
        if lines and abs(lines[-1][0]["top"] - w["top"]) < 3:
            lines[-1].append(w)
        else:
            lines.append([w])
    scored = []
    rank = []
    numbers = set(_NUMBER.findall(quote))
    for i, line in enumerate(lines):
        got = [t for w in line for t in _tokens(w["text"])]
        hits = sum(t in want for t in got)
        scored.append((hits * hits / len(got) if got else 0.0, i))
        there = numbers & set(_NUMBER.findall(" ".join(w["text"] for w in line)))
        rank.append((scored[i][0] * (1 + len(there) / max(1, len(numbers))), i))
    best, at = max(rank, default=(0.0, 0))
    if best <= 0:
        return None
    keep = [at]
    for step in (-1, 1):  # neighbouring lines of the same row or sentence
        j = at + step
        while 0 <= j < len(lines) and scored[j][0] >= 0.5 * len(lines[j]) and abs(j - at) < 4:
            keep.append(j)
            j += step
    chosen = [w for i in keep for w in lines[i]]
    return [
        round(min(w["x0"] for w in chosen), 1),
        round(min(w["top"] for w in chosen), 1),
        round(max(w["x1"] for w in chosen), 1),
        round(max(w["bottom"] for w in chosen), 1),
    ]


def add_page_boxes(path: Path, findings: list[dict[str, Any]]) -> dict[str, Any]:
    """Add ``box`` to every citation of a PDF; return the size of each cited page."""
    if path.suffix.lower() != ".pdf":
        return {}
    cited: dict[int, list[dict[str, Any]]] = {}
    for item in findings:
        cit = (item["extraction"] or {}).get("citation")
        if cit and cit.get("pages"):
            cited.setdefault(cit["pages"][0], []).append(cit)
    sizes: dict[str, Any] = {}
    with pdfplumber.open(path) as pdf:
        for number, citations in sorted(cited.items()):
            page = pdf.pages[number - 1]
            words = page.extract_words()
            for cit in citations:
                cit["box"] = locate(words, cit["quote"])
            sizes[str(number)] = {"width": float(page.width), "height": float(page.height)}
    return sizes


def save_page_image(path: Path, number: int, out: Path) -> None:
    with pdfplumber.open(path) as pdf:
        if not 1 <= number <= len(pdf.pages):
            raise ValueError("no such page")
        image = pdf.pages[number - 1].to_image(resolution=DPI).original.convert("P")
        image.save(out, format="PNG", optimize=True)
