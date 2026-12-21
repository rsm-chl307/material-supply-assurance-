"""Score Phase D extractions against SPEC corpus v3.2 truth (``truth/documents.jsonl``).

Values and citations are scored separately (ADR-032):

* **status**: the predicted status equals the truth status (STATED / NOT_STATED / DELEGATED /
  CONFLICT / PLACEHOLDER). On OCR twins a fact whose value did not survive OCR
  (``ocr_value_intact: false``) expects NEEDS_REVIEW; on image-only twins every fact does.
* **value**: for truth-STATED facts, comparator and every number (canonical unit, Decimal
  equality) and the bound inclusivity agree; categorical sets and attestation texts agree.
  ``wrong_value`` counts a STATED prediction whose value differs from the truth, or a STATED
  prediction for a fact the truth says needs review: the safety metric.
* **citation** (only where the value is correct): page or cell row, deepest section heading,
  anchor label (clause, note or table caption), and a quote containing the value.
* **chain**: recall of the truth POINTER and SUPERSEDED locations in the extractor's chain.

The scorer reads truth only; the extractor never sees it.
"""

from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from typing import Any

from spec_compliance.v3.register import skeleton

STATUSES = ("STATED", "NOT_STATED", "DELEGATED", "CONFLICT", "PLACEHOLDER", "NEEDS_REVIEW")


def _dec(v: Any) -> Decimal | None:
    if v is None:
        return None
    try:
        return Decimal(str(v))
    except InvalidOperation:
        return None


def expected_status(doc: dict[str, Any], fact: dict[str, Any]) -> str:
    if doc.get("text_layer") == "NONE":
        return "NEEDS_REVIEW"
    if fact.get("ocr_value_intact") is False:
        return "NEEDS_REVIEW"
    return str(fact["status"])


def value_ok(fact: dict[str, Any], pred: dict[str, Any] | None) -> bool:
    if not pred:
        return False
    comp = fact.get("comparator")
    if fact.get("allowed") and (comp == "CATEGORICAL" or comp is None):
        comp = "CATEGORICAL"
    elif comp is None and fact.get("text") and not fact.get("value"):
        comp = "ATTESTATION"
    elif fact.get("authority") == "MEASURED" or comp is None:
        return pred.get("comparator") == "POINT" and _dec(pred.get("value")) == _dec(
            fact.get("value")
        )
    if comp == "CATEGORICAL":
        want = {skeleton(a) for a in fact.get("allowed", [])}
        return {skeleton(a) for a in pred.get("allowed", [])} == want
    if comp == "ATTESTATION":
        # Space-insensitive: an OCR layer may drop a word gap ("ULcertificate").
        a = skeleton(fact.get("text") or "").replace(" ", "")
        b = skeleton(pred.get("text") or "").replace(" ", "")
        return bool(a) and bool(b) and (a in b or b in a)
    if pred.get("comparator") != comp:
        return False
    for k in ("lower", "upper", "nominal", "tol_plus", "tol_minus"):
        if fact.get(k) is not None and _dec(fact.get(k)) != _dec(pred.get(k)):
            return False
    if comp == "MIN" and bool(fact.get("lower_inclusive", True)) != bool(
        pred.get("lower_inclusive", True)
    ):
        return False
    return not (
        comp == "MAX"
        and bool(fact.get("upper_inclusive", True)) != bool(pred.get("upper_inclusive", True))
    )


def _rows_of(cells: list[str]) -> set[object]:
    """XLSX ranges -> row numbers; DOCX (P12, T3.R5) and CSV (R7) locators -> themselves."""
    out: set[object] = set()
    for ref in cells:
        if re.fullmatch(r"P\d+|T\d+\.R\d+|R\d+", ref):
            out.add(ref)
            continue
        for m in re.finditer(r"[A-Z]+(\d+)", ref.split("!")[-1]):
            out.add(int(m.group(1)))
    return out


def _where_hit(truth_pages: list[int], truth_cells: list[str], cit: dict[str, Any]) -> bool:
    if cit.get("pages"):
        return bool(set(cit["pages"]) & set(truth_pages))
    if cit.get("cells"):
        return bool(_rows_of(cit["cells"]) & _rows_of(truth_cells))
    return False


def _norm(t: str) -> str:
    return unicodedata.normalize("NFKC", t).replace(",", ".").replace(" ", "").lower()


def _tokens(fact: dict[str, Any]) -> list[str]:
    toks = [str(fact[k]) for k in ("lower", "upper", "nominal", "value") if fact.get(k)]
    toks += list(fact.get("allowed", []))[:1]
    if not toks and fact.get("text"):
        toks = [fact["text"][:12]]
    return toks


def citation_scores(fact: dict[str, Any], ext: dict[str, Any]) -> dict[str, bool | None]:
    """Section and anchor are None for truth written before corpus 3.2 (no ``locations``)."""
    cit = ext.get("citation") or {}
    locs = fact.get("locations", [])
    out: dict[str, bool | None] = {
        "page": _where_hit(fact.get("pages", []), fact.get("cells", []), cit)
    }
    want_sec = {skeleton(loc["section"][-1]) for loc in locs if loc.get("section")}
    got = skeleton(cit["section"][-1]) if cit.get("section") else ""
    out["section"] = bool(want_sec) and got in want_sec if want_sec else not got
    want_anchor = {
        (loc["anchor"].get("label") or loc["anchor"].get("table"))
        for loc in locs
        if loc["anchor"].get("label") or loc["anchor"].get("table")
    }
    out["anchor"] = (cit.get("anchor") in want_anchor) if want_anchor else True
    quote = _norm(cit.get("quote") or "")
    toks = _tokens(fact)
    out["quote"] = bool(toks) and any(_norm(t).split("e")[0] in quote for t in toks if t)
    if "locations" not in fact:
        out["section"] = out["anchor"] = None
    return out


def chain_scores(fact: dict[str, Any], ext: dict[str, Any]) -> tuple[int, int]:
    """(found, total) truth POINTER / SUPERSEDED locations present in the predicted chain."""
    refs = [r for r in fact.get("references", []) if r["role"] in ("POINTER", "SUPERSEDED")]
    chain = ext.get("chain", [])
    found = 0
    for r in refs:
        for c in chain:
            if c["role"] != r["role"]:
                continue
            if _where_hit(r.get("pages", []), r.get("cells", []), c):
                found += 1
                break
    return found, len(refs)


class Tally:
    def __init__(self) -> None:
        self.n = 0
        self.status_ok = 0
        self.stated = 0
        self.value_ok = 0
        self.pred_stated = 0
        self.wrong_value = 0
        self.cit: defaultdict[str, int] = defaultdict(int)
        self.cit_n = 0
        self.cit_seen: defaultdict[str, int] = defaultdict(int)
        self.chain_found = 0
        self.chain_total = 0
        self.confusion: dict[str, dict[str, int]] = defaultdict(lambda: defaultdict(int))

    def add(self, want: str, fact: dict[str, Any], ext: dict[str, Any]) -> None:
        got = ext["status"]
        self.n += 1
        self.confusion[want][got] += 1
        if got == want:
            self.status_ok += 1
        if got == "STATED":
            self.pred_stated += 1
        ok = False
        if want == "STATED":
            self.stated += 1
            ok = got == "STATED" and value_ok(fact, ext.get("value"))
            if ok:
                self.value_ok += 1
        if got == "STATED" and not ok and want in ("STATED", "NEEDS_REVIEW", "CONFLICT"):
            self.wrong_value += 1
        if ok:
            self.cit_n += 1
            for k, v in citation_scores(fact, ext).items():
                if v is not None:
                    self.cit[k] += int(v)
                    self.cit_seen[k] += 1
        if want in ("STATED", "CONFLICT", "DELEGATED"):
            f, t = chain_scores(fact, ext)
            self.chain_found += f
            self.chain_total += t

    def summary(self) -> dict[str, Any]:
        def r(a: int, b: int) -> float | None:
            return round(a / b, 4) if b else None

        return {
            "facts": self.n,
            "status_accuracy": r(self.status_ok, self.n),
            "truth_stated": self.stated,
            "value_accuracy": r(self.value_ok, self.stated),
            "value_precision": r(self.value_ok, self.pred_stated),
            "wrong_value": self.wrong_value,
            "wrong_value_rate": r(self.wrong_value, self.pred_stated),
            "citation": {
                k: r(self.cit[k], self.cit_seen[k]) for k in ("page", "section", "anchor", "quote")
            },
            "citation_facts": self.cit_n,
            "chain_recall": r(self.chain_found, self.chain_total),
            "chain_locations": self.chain_total,
            "confusion": {k: dict(v) for k, v in sorted(self.confusion.items())},
        }
