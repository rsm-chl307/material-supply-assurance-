"""CTQ-targeted extraction over the rows of one document (Phase D baseline, ADR-032).

For each applicable CTQ the extractor collects *candidates* (rows whose label cell matches a
CTQ alias), reads the value cell, follows pointers ("see clause 1.4.2", "see Note 2",
"shall comply with Table A.3 of Annex A"), applies supersession (annex override, amendment)
and then decides one status:

* ``STATED`` with the parsed value and citations;
* ``NOT_STATED`` when no candidate exists;
* ``DELEGATED`` when the value is sent to another document (or to an attachment that is not in
  this document), or a blanket "all other requirements … as per X" sentence covers the CTQ;
* ``CONFLICT`` when in-scope candidates disagree and nothing supersedes either;
* ``PLACEHOLDER`` for an unfilled template token;
* ``NEEDS_REVIEW`` when the document has no text layer or the value cannot be read.

Rules only; no model, no network. Query inputs are what a buyer knows about the document it
checks: the material families and variants, the target product and the document type.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, replace
from decimal import Decimal
from typing import Any

from spec_compliance.v3.explained import (
    FOR_REFERENCE,
    ONE_OF_SEVERAL,
    PROMISED,
    Around,
    all_numbers,
    doubts,
    elsewhere,
    orphans,
    void,
)
from spec_compliance.v3.layouts import other_product, product_view
from spec_compliance.v3.lots import LotScan, lot_columns, other_lot, scan_lots
from spec_compliance.v3.names import Names
from spec_compliance.v3.names import raw_end as _raw_end
from spec_compliance.v3.reader import Document, Row
from spec_compliance.v3.register import CtqSpec, FamilySpec, skeleton
from spec_compliance.v3.values import ALT, UNIT_FORMS, Parsed, is_unit, parse_value
from spec_compliance.v3.vocabulary import NOT_BINDING

PLACEHOLDER = re.compile(
    r"^\s*(?:TBD|TBA|TBC|_{3,}|\?{2,}|\[?to be (?:advised|confirmed)\]?|待定|xx\.x|x{2,})"
    r"\s*\.?\s*$",
    re.I,
)
POINTER = re.compile(
    r"see clause\s+(?P<clause>[A-Z]?\d+(?:\.\d+)+)|see (?P<note>Note\s+\d+)"
    r"|(?P<table>Table\s+[A-Z0-9][A-Z0-9.]*?)\s+of\s+(?P<annex>Annex\s+[A-Z])",
    re.I,
)
DELEGATION = re.compile(
    r"(?:see|per|as per|according to|refer to|in accordance with)\s+"
    r"(?:the\s+)?(?:(?:buyer|supplier)\s+)?(?:drawing|specification|spec|document|attachment)?\s*"
    r"(?P<target>(?:Annex|Attachment|Appendix)\s+[A-Z0-9]+"
    r"|(?:IEC|EN|ISO|UL|SEMI|ASTM|GB/T|GB|JIS|DIN)\s+[A-Z]{0,3}[- ]?\d[\d.-]*"
    r"|[A-Z][A-Z0-9]*(?:[-/][A-Z0-9]+){1,})",
    re.I,
)
BLANKET = re.compile(
    r"All other requirements for the (?P<family>[\w ]+?):\s*as per\s+(?P<target>[A-Z0-9][\w./-]+)",
    re.I,
)
OVERRIDE = re.compile(r"is replaced by|substitute|supersed|takes precedence", re.I)
OPTION_DEFAULT = re.compile(
    r"(?:unless|where|if)\b(?:[^.]|\.(?=\d))*?\b(class|grade|type|category)\s+([A-Z0-9]{1,3})"
    r"\s+(?:applies|shall apply)"
    r"|(?:purchaser|buyer|order)\s+(?:has\s+)?(?:selected|selects|specifies|specified|orders)\s+"
    r"(class|grade|type|category)\s+([A-Z0-9]{1,3})\b",
    re.I,
)
OPTION_ROW = re.compile(r"^(class|grade|type|category)\s+([A-Z0-9]{1,3})\s*:\s*(.+)$", re.I)
FORM_KEY = re.compile(
    r"^(requirement|specification|spec\.?|limit|acceptance criteria|criteria|value|target)"
    r"\s*:?\s*(.*)$",
    re.I,
)
PRODUCT_CODE = re.compile(r"^[A-Z]{1,5}-?[A-Z0-9]*\d[A-Z0-9-]*$")
STANDARD_ID = re.compile(
    r"\b(?:ISO|IEC|GB/T|GB|JC/T|EN|ASTM|UL|DIN|JIS|SEMI|IEC/TS)\s*(?:[A-Z]{1,3}[- ]?)?\d[\d.]*"
    r"(?:[-:]\d+)*(?:\.\d+)?"
)
VALUE_HEADERS = (
    "is",
    "new",
    "revised",
    "requirement",
    "specification",
    "spec",
    "value",
    "limit",
    "guaranteed",
    "数值",
    "指标",
    "技术要求",
    "保证值",
    "result",
    "acceptance",
    "criteria",
    "buyer requirement",
    "target",
)
RESULT_HEADERS = ("result", "results", "measured", "actual", "test result", "检测结果", "结果")
SKIP_HEADERS = (
    "was",
    "old",
    "reference standard",
    "standard",
    "typical",
    "typ",
    "test",
    "method",
    "condition",
    "conditions",
    "station",
    "class",
    "frequency",
    "sample",
    "unit",
    "remark",
    "clause",
    "item",
    "no",
    "bidder",
    "offer",
    "judgement",
    "引用标准",
    "测试标准",
    "检测标准",
    "检验标准",
    "试验标准",
    "测试方法",
    "检测方法",
    "检验方法",
    "试验方法",
    "测试条件",
    "单位",
    "备注",
    "序号",
)
AUTHORITY = {
    "BUYER_PURCHASE_SPEC": "REQUIREMENT",
    "BUYER_MODULE_SPEC": "REQUIREMENT",
    "BUYER_IQC_STANDARD": "REQUIREMENT",
    "DRAWING_SHEET": "REQUIREMENT",
    "AMENDMENT_NOTICE": "AMENDED_REQUIREMENT",
    "SUPPLIER_DATASHEET": "GUARANTEED",
    "SUPPLIER_CATALOGUE": "GUARANTEED",
    "SUPPLIER_QUALITY_SPEC": "GUARANTEED",
    "STANDARD_REFERENCE": "REFERENCE",
    "COA_OR_CERT": "MEASURED",
}


@dataclass(slots=True)
class Query:
    families: dict[str, str | None]  # family code -> target variant (None: any)
    target_product: str | None = None
    genre: str | None = None
    lot: str | None = None  # delivered lot number known to the buyer (certificates)


@dataclass(slots=True)
class Citation:
    role: str  # VALUE | POINTER | SUPERSEDED
    where: dict[str, Any]
    section: list[str]
    anchor: str | None
    quote: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "role": self.role,
            **self.where,
            "section": self.section,
            "anchor": self.anchor,
            "quote": self.quote,
        }


@dataclass(slots=True)
class Candidate:
    row: Row
    raw: str
    kind: str  # VALUE | PLACEHOLDER | DELEGATED | UNREADABLE
    parsed: Parsed | None = None
    target: str | None = None
    override: bool = False
    chain: list[Citation] = field(default_factory=list)
    context: str = ""
    distance: int = 0  # 0 = the CTQ's own section / column; larger = weaker scope
    typical: bool = False
    singles: list[str] = field(default_factory=list)  # single specimens behind a reported mean


@dataclass(slots=True)
class Extraction:
    ctq_id: str
    status: str
    authority: str | None = None
    value: dict[str, Any] | None = None
    delegated_to: str | None = None
    conflict_values: list[dict[str, Any]] = field(default_factory=list)
    context: str = ""
    citation: Citation | None = None
    chain: list[Citation] = field(default_factory=list)
    reason: str = ""
    singles: list[str] = field(default_factory=list)
    doubts: list[str] = field(default_factory=list)  # all of them; ``reason`` names the first

    def as_dict(self) -> dict[str, Any]:
        return {
            "ctq_id": self.ctq_id,
            "status": self.status,
            "authority": self.authority,
            "value": self.value,
            "delegated_to": self.delegated_to,
            "conflict_values": self.conflict_values,
            "context": self.context,
            "citation": self.citation.as_dict() if self.citation else None,
            "chain": [c.as_dict() for c in self.chain],
            "reason": self.reason,
        }


def _dec(v: Decimal | None) -> str | None:
    return None if v is None else format(v.normalize(), "f") if abs(v) < Decimal("1e6") else str(v)


def value_dict(p: Parsed) -> dict[str, Any]:
    out: dict[str, Any] = {"comparator": p.comparator}
    for k in ("lower", "upper", "nominal", "tol_plus", "tol_minus", "value"):
        v = getattr(p, k)
        if v is not None:
            out[k] = _dec(v)
    if p.comparator == "MIN":
        out["lower_inclusive"] = p.lower_inclusive
    if p.comparator == "MAX":
        out["upper_inclusive"] = p.upper_inclusive
    if p.allowed:
        out["allowed"] = list(p.allowed)
    if p.text:
        out["text"] = p.text
    if p.unit_written:
        out["unit_written"] = p.unit_written
    if p.notes:
        out["notes"] = p.notes
    return out


def _anchor(row: Row) -> str | None:
    text = row.cells[0] if row.cells else ""
    if m := re.match(r"^(Note\s+\d+)", text):
        return m.group(1)
    if m := re.match(r"^(?:Clause\s+)?([A-Z]?\d+(?:\.\d+)+|[A-Z]\.\d+)\b", text):
        return m.group(1)
    if row.kind == "table":
        return row.caption
    return None


def _cite(role: str, row: Row, quote: str) -> Citation:
    return Citation(role, row.where(), list(row.section), _anchor(row), quote[:160])


class _Matcher:
    """Alias lookup on label skeletons, longest alias first."""

    def __init__(self, ctqs: list[CtqSpec]) -> None:
        pairs = []
        for c in ctqs:
            for a in c.aliases:
                sk = skeleton(a)
                if sk:
                    pairs.append((sk, c))
        self.pairs = sorted(pairs, key=lambda p: -len(p[0]))

    def ties(self, text: str) -> list[CtqSpec]:
        """All CTQs whose alias of the best length occurs in ``text`` (shared labels)."""
        best = self.find(text)
        if best is None:
            return []
        sk = skeleton(text)
        length = max(len(a) for a, c in self.pairs if c is best[0] and _word_at(sk, a) >= 0)
        out = []
        for alias, c in self.pairs:
            if len(alias) == length and c not in out and _word_at(sk, alias) >= 0:
                out.append(c)
        return out

    def find(self, text: str, *, prefix_only: bool = False) -> tuple[CtqSpec, int] | None:
        """The CTQ whose alias occurs in ``text`` (at a word boundary) and where it ends."""
        hit = self.locate(text, prefix_only=prefix_only)
        return None if hit is None else (hit[0], hit[2])

    def locate(self, text: str, *, prefix_only: bool = False) -> tuple[CtqSpec, int, int] | None:
        """Like ``find``, with the start as well (both are offsets in the skeleton)."""
        sk = skeleton(text)
        best: tuple[int, int, CtqSpec] | None = None  # (start, -length, ctq)
        for alias, c in self.pairs:
            start = _word_at(sk, alias)
            if start < 0 or (prefix_only and start > 0):
                continue
            if best is None or (start, -len(alias)) < best[:2]:
                best = (start, -len(alias), c)
        return None if best is None else (best[2], best[0], best[0] - best[1])


def _word_at(sk: str, alias: str) -> int:
    """First offset of ``alias`` in ``sk`` between spaces or the ends; -1 if there is none."""
    at = sk.find(alias)
    while at >= 0:
        end = at + len(alias)
        if (at == 0 or sk[at - 1].isspace()) and (end == len(sk) or sk[end].isspace()):
            return at
        at = sk.find(alias, at + 1)
    return -1


def _decimal_comma(doc: Document) -> bool:
    for row in doc.rows:
        for cell in row.cells:
            if re.search(r"\d,\d{1,2}(?!\d)|\d,\d{4,}", cell):
                return True
    return False


def _family_scope(doc: Document, fams: dict[str, FamilySpec]) -> list[str | None]:
    """Per row: the family a heading above it names (multi-material documents), else None."""
    names = {code: [skeleton(f.label), skeleton(f.label_zh)] for code, f in fams.items()}
    scope: list[str | None] = []
    current: str | None = None
    for row in doc.rows:
        if row.kind == "heading":
            sk = skeleton(row.text)
            hit = next((c for c, ns in names.items() if any(n and n in sk for n in ns)), None)
            if hit or row.level <= 2:
                current = hit
        scope.append(current)
    return scope


def _value_columns(
    row: Row,
    label_col: int,
    query: Query,
    fam: FamilySpec,
    option: tuple[str, str] | None = None,
    lots: LotScan | None = None,
) -> list[int]:
    """Columns that may hold the CTQ value for this query, best first."""
    header = [skeleton(h) for h in row.header] if row.header else []
    n = len(row.cells)
    order: list[int] = []
    if lots is not None:
        is_lot_table, selected = lot_columns(lots, row)
        if is_lot_table:
            return selected if lots.selected is not None else selected[:1]
    if header and len(header) == n:
        target_names = []
        if query.target_product:
            target_names.append(skeleton(query.target_product))
        variant = query.families.get(fam.code)
        if variant:
            names = [skeleton(variant), skeleton(fam.variants[variant].split(",")[0])]
            # A variant called "STANDARD" is not the column "Reference standard" (0.5.0).
            target_names += [x for x in names if x not in {skeleton(s) for s in SKIP_HEADERS}]
        if option:
            target_names.append(skeleton(f"{option[0]} {option[1]}"))
        targeted = [
            i
            for i, h in enumerate(header)
            if i != label_col
            and h
            and any(t and (t == h or f" {t} " in f" {h} ") for t in target_names)
        ]
        if targeted:
            return targeted
        products = [h for h in (row.header or []) if PRODUCT_CODE.match(h.strip())]
        if len(products) >= 2 and query.target_product:
            return []  # product columns, none of them the ordered product
        wanted = [
            skeleton(v) for v in (RESULT_HEADERS if query.genre == "COA_OR_CERT" else VALUE_HEADERS)
        ]
        for v in wanted:
            for i, h in enumerate(header):
                if i == label_col or i in order:
                    continue
                if h == v or h.startswith(v + " ") or h.endswith(" " + v) or f" {v} " in f" {h} ":
                    order.append(i)
        skip = [skeleton(x) for x in SKIP_HEADERS]
        rest = [
            i
            for i in range(label_col + 1, n)
            if i not in order
            and not any(
                header[i] == x or header[i].startswith(x + " ") or header[i].endswith(" " + x)
                for x in skip
            )
        ]
        return order + rest
    return list(range(label_col + 1, n))


def _plain(text: str) -> str:
    """Lower case without quotation marks and final stop, for whole-sentence comparison."""
    return " ".join(re.sub(r"[\"“”'‘’«»]", " ", text).strip(" .").lower().split())  # noqa: RUF001


def _head_role(head: str) -> tuple[str | None, str | None]:
    """Limit type ("min", "max", "nom", "tol") and unit that a column head gives its cells."""
    unit = re.search(r"[\[(]([^\[\]()]{1,12})[\])]\s*$", head)
    text = head[: unit.start()] if unit else head
    if unit and not (unit[0].startswith("[") or is_unit(unit[1])):
        unit = None  # "Shrinkage (MD)", "Tolerance (±)": a qualifier, not a unit
    text = text.strip(" .:").lower()
    roles = {
        "min": r"min(?:imum)?|lower(?: spec(?:ification)?)? limit|lsl|下限|最小值?",
        "max": r"max(?:imum)?|upper(?: spec(?:ification)?)? limit|usl|上限|最大值?",
        "nom": r"nom(?:inal)?(?: value)?|target(?: value)?|标称值?|中心值",
        "tol": r"±|\+/-|(?:± ?)?tol(?:erance)?s?\.?(?: ?±)?|公差",
    }
    role = next((k for k, p in roles.items() if re.fullmatch(p, text)), None)
    return role, unit[1].strip() if unit else None


def _only_standard(cell: str) -> bool:
    """The cell holds the number of a standard and nothing else."""
    rest = STANDARD_ID.sub(" ", cell)
    return rest != cell and not re.search(r"\w", rest)


_UNIT_HEADS = frozenset(
    skeleton(h) for h in ("unit", "units", "单位", "单位 unit", "unit 单位", "UoM", "unit SI")
)


def _unit_hint(row: Row, col: int | None = None) -> str | None:
    if not row.header or len(row.header) != len(row.cells):
        # A table goes on without its header: the cell that is nothing but a unit (0.5.0).
        units = [x for x in row.cells if is_unit(x)] if row.kind == "table" else []
        return units[0] if len(units) == 1 else None
    if col is not None and (unit := _head_role(row.header[col])[1]):
        return unit
    for h, c in zip(row.header, row.cells, strict=True):
        if skeleton(h) in _UNIT_HEADS:
            return c
    return None


def _context(row: Row, value_col: int | None) -> str:
    if row.header and len(row.header) == len(row.cells):
        parts = [
            c
            for h, c in zip(row.header, row.cells, strict=True)
            if any(k in skeleton(h) for k in ("condition", "method", "test", "remark"))
            and not _RESULT_WORD.search(h)
        ]
        if parts:
            return "; ".join(parts)
    text = row.text
    m = re.search(r"\[(.+?)\]|\((?:method|condition|band|state)[^)]*\)", text)
    return m.group(0).strip("[]()") if m else ""


class Extractor:
    """Reads the values of all items of a material from one document.

    ``extract`` is the whole way from top to bottom. The methods after it are its steps."""

    # What ``extract`` finds out about the document before it reads values. It sets all of these
    # anew for each document; afterwards only ``winner`` and ``resolving`` change.
    doc: Document  # with tidied rows
    query: Query
    ambiguous: frozenset[int] | set[int]  # rows whose product is not certain
    excluded: list[bool]  # per row: of another product or lot, withdrawn, or not binding
    lots: LotScan | None  # certificates only
    option: tuple[str, str] | None  # the option that the document says was selected
    multi: bool  # the document covers several materials
    scope: list[str | None]  # per row: the material its section is about
    decimal_comma: bool
    alias_skeletons: set[str]  # all known names, to recognise a name inside a scan
    sentences: list[str]  # sentences that say which column is binding
    winner: dict[str, Candidate]  # per item: the candidate that gave the value
    resolving: bool  # a pointer ("see clause 4.2") is being followed

    def __init__(self, register: dict[str, FamilySpec]) -> None:
        self.register = register

    def extract(self, doc: Document, query: Query) -> list[Extraction]:
        # 1. The items to look for. Without text there is nothing to read.
        fams = {code: self.register[code] for code in query.families}
        ctqs = [c for code, f in fams.items() for c in f.ctqs if c.applies_to(query.families[code])]
        certificate = query.genre == "COA_OR_CERT"
        supplier = query.genre in _SUPPLIER
        if not doc.text_layer:
            return [
                Extraction(
                    c.ctq_id, "NEEDS_REVIEW", reason="NO_TEXT_LAYER: needs human review or OCR"
                )
                for c in ctqs
            ]

        # 2. Tidy the rows and find out what the document says about itself.
        doc = replace(doc, rows=_directions([_tidy_header(r) for r in doc.rows]))
        doc, other_cards, self.ambiguous = product_view(doc, query.target_product)
        doc = replace(doc, rows=_named_rows(_paragraphs(doc), ctqs))
        self.doc = doc
        self.query = query
        self.multi = len(fams) > 1
        self.scope = _family_scope(doc, fams) if self.multi else [None] * len(doc.rows)
        self.option = _selected_option(doc)
        self.lots = scan_lots(doc, query.lot) if certificate else None
        self.decimal_comma = _decimal_comma(doc)
        self.alias_skeletons = {
            skeleton(a) for fam in self.register.values() for x in fam.ctqs for a in x.aliases
        }
        self.sentences = []
        for r in doc.rows:
            if r.kind == "text":
                for s in re.split(r"(?<=[.!?。])\s+", r.text):
                    if _BINDING_CLAIM.search(s):
                        self.sentences.append(_plain(s))
        self.winner = {}
        self.resolving = False

        # 3. Rows that must not give a value.
        self.excluded = []
        for r in doc.rows:
            out = r.index in other_cards or _excluded(r, query.target_product, self.option)
            if any(_NOT_BINDING.search(h) for h in (*r.section, r.caption or "")):
                out = True
            if supplier and r.kind != "heading" and len(r.cells) > 1 and void(r):
                out = True  # "Edition 2 (withdrawn)", "void test"
            if self.lots is not None and other_lot(self.lots, r):
                out = True
            self.excluded.append(out)

        # 4. Read the rows from top to bottom and collect candidates for each item.
        matcher = _Matcher(ctqs)
        family_matchers = {code: _Matcher([c for c in ctqs if c.family == code]) for code in fams}
        cands: dict[str, list[Candidate]] = {c.ctq_id: [] for c in ctqs}
        blanket: dict[str, tuple[str, Row]] = {}  # material -> "all values as in document X"
        pending: tuple[CtqSpec, int] | None = None  # item named by a heading, and its row
        for row in doc.rows:
            if self.excluded[row.index]:
                continue
            family = self.scope[row.index]
            if self.multi and family is None:
                continue  # multi-material document: only the component sections state values
            row_matcher = family_matchers[family] if family else matcher

            if row.kind == "heading":
                pending = None
                hit = row_matcher.find(_strip_number(row.text), prefix_only=True)
                if hit is not None and self._in_scope(row, hit[0]):
                    pending = (hit[0], row.index)
                continue
            if row.is_header:
                continue

            # The value of the item that a heading or a line above has named.
            if pending is not None and row.index - pending[1] > 12:
                pending = None
            if pending is not None:
                cand = self._pending_candidate(row, pending[0])
                if cand is not None:
                    cands[pending[0].ctq_id].append(cand)
                    continue

            # "All values of the glass: see document X."
            m = BLANKET.search(row.text)
            if m:
                named = skeleton(m.group("family"))
                for code, f in fams.items():
                    labels = [skeleton(x) for x in (f.label, f.label_zh) if x]
                    if any(x and (x in named or named in x) for x in labels):
                        blanket[code] = (m.group("target").rstrip(".,"), row)
                continue

            # Name and value in the same row.
            found: list[tuple[CtqSpec, Candidate]] = []
            for part in _repeated_columns(row):
                found += self._row_candidates(part, row_matcher, fams)
            for c, cand in found:
                if row.index in self.ambiguous:
                    cand = Candidate(row, cand.raw, "UNREADABLE", target="PRODUCT_GRID_AMBIGUOUS")
                cands[c.ctq_id].append(cand)

            # A line with nothing but a name: its value may follow in the next rows.
            if not found and row.kind == "text" and len(row.cells) == 1:
                line = _strip_number(row.text)
                hit = row_matcher.find(line, prefix_only=True)
                after = line[_raw_end(line, hit[1]) :] if hit is not None else ""
                if hit is not None and self._in_scope(row, hit[0]) and not re.search(r"\d", after):
                    pending = (hit[0], row.index)

        # 5. Layouts that keep name and value in different rows.
        self._transposed(matcher, fams, cands)
        self._stacked(matcher, cands)

        # 6. Decide each item from its candidates. A doubt sends it to a person.
        around = self._around(fams) if supplier else None
        results = []
        for c in ctqs:
            mine = cands[c.ctq_id]
            if certificate and c.kind == "NUMERIC":
                # A certificate must state a result; a limit or range is its specification.
                mine = [x for x in mine if x.parsed is None or x.parsed.comparator == "POINT"]
            ext = self._decide(c, mine, fams[c.family])
            if ext.status == "NOT_STATED" and c.family in blanket:
                target, row = blanket[c.family]
                ext = Extraction(
                    c.ctq_id,
                    "DELEGATED",
                    delegated_to=target,
                    citation=_cite("VALUE", row, row.text),
                    reason="BLANKET_DELEGATION",
                )
            if ext.status == "STATED":
                typical = self.winner[c.ctq_id].typical
                ext.authority = "TYPICAL" if typical else AUTHORITY.get(query.genre or "")
            ext = self._lot_guard(ext)
            if around is not None and ext.status == "STATED":
                ext = self._explained(ext, c, around)
            results.append(ext)
        return results

    def _around(self, fams: dict[str, FamilySpec]) -> Around:
        labels: list[str] = []
        others: list[str] = []
        for code, f in fams.items():
            labels += [f.label, f.label_zh]
            for v in f.variants:
                kinds = labels if v == self.query.families[code] else others
                kinds += [v, f.variants[v].split(",")[0]]
        return Around(
            self.doc,
            self.excluded,
            Names(x for f in fams.values() for x in f.ctqs),
            self.query.target_product,
            self.query.genre == "COA_OR_CERT",
            labels,
            others,
            frozenset(self.lots.ids) if self.lots else frozenset(),
            self.lots.selected if self.lots else None,
        )

    def _explained(self, ext: Extraction, c: CtqSpec, around: Around) -> Extraction:
        """The value stays only if everything around it is understood (0.4.0, ADR-039)."""
        x = self.winner[c.ctq_id]
        split = _statements(x.row.text)
        if not any(x.raw in p for p in split):
            split = _items(x.row.text, keys=True)
        why = doubts(around, c, x.row, x.raw, split)
        if c.kind == "NUMERIC":
            taken = {w.row.index for k, w in self.winner.items() if k != c.ctq_id}
            mine = all_numbers(x.raw)
            why += elsewhere(around, c, {x.row.index}, mine, _statements, taken)
            why += orphans(around, c, {w.row.index for w in self.winner.values()}, mine)
        # A remark that all values are typical makes a number a reference value (ADR-049), unless
        # the row itself promises it: then the document contradicts itself. A type is no number.
        said = around.remark(typical=True)
        typical = x.typical or bool(
            said and c.kind == "NUMERIC" and not PROMISED.search(x.row.text)
        )
        if typical:  # it is reported as a typical value, which is never a guarantee
            why = [
                w
                for w in why
                if not re.search(r": typ(?:ical)?$", w, re.I)
                and not (w.startswith("TABLE: ") and FOR_REFERENCE.search(w))
            ]
        elif said := said or around.remark(typical=False):
            why.append(f"DISCLAIMER: {said}")
        if not why:
            return replace(ext, authority="TYPICAL") if typical else ext
        reason = f"UNEXPLAINED: {why[0]}"
        return replace(ext, status="NEEDS_REVIEW", value=None, reason=reason, doubts=why)

    def _lot_guard(self, ext: Extraction) -> Extraction:
        """A result is evidence only for a known delivered lot (multi-lot certificates)."""
        lots = self.lots
        if lots is None or ext.status not in ("STATED", "CONFLICT"):
            return ext
        if lots.mismatch:
            why = f"LOT_MISMATCH: delivered lot {self.query.lot} not on the certificate"
        elif lots.multi and lots.selected is None:
            why = f"MULTI_LOT: {len(lots.ids)} lots, no delivered-lot marker"
        else:
            if lots.multi:
                ext.context = "; ".join(
                    x for x in (ext.context, f"lot {lots.selected} ({lots.how.lower()})") if x
                )
            return ext
        return Extraction(
            ext.ctq_id,
            "NEEDS_REVIEW",
            citation=ext.citation,
            chain=ext.chain,
            reason=why,
        )

    # -- candidates ---------------------------------------------------------------------------

    def _in_scope(self, row: Row, c: CtqSpec) -> bool:
        s = self.scope[row.index]
        if s is None:
            return not self.multi or self.resolving  # pointers may lead outside the sections
        return s == c.family

    def _row_candidates(
        self, row: Row, matcher: _Matcher, fams: dict[str, FamilySpec]
    ) -> list[tuple[CtqSpec, Candidate]]:
        if row.kind == "table" or len(row.cells) > 1:
            return self._table_candidate(row, matcher, fams)
        return self._text_candidates(row, matcher)

    def _table_candidate(
        self, row: Row, matcher: _Matcher, fams: dict[str, FamilySpec]
    ) -> list[tuple[CtqSpec, Candidate]]:
        """The item a table row names and its value: a list of one pair, or an empty list."""
        # 1. The name: the first of three cells that starts with one.
        hit = None
        for label_col in range(min(3, len(row.cells))):
            # An ECN cell may lead with "DOC cl. 4.2.3 (".
            label = re.sub(r"^.*?\bcl(?:ause)?\.?\s*[A-Z]?[\d.]+\s*\(", "", row.cells[label_col])
            hit = matcher.find(label, prefix_only=True)
            if hit is not None:
                break
        if hit is None:
            return []
        c, end = hit
        if not self._in_scope(row, c):
            return []
        certificate = self.query.genre == "COA_OR_CERT"
        numeric = c.kind == "NUMERIC"

        # 2. The value may follow the name in the same cell.
        tail = _strip_aliases(label[_raw_end(label, end) :].strip(" :."), c)
        tail, label_context = _split_parens(tail)
        tail = tail.strip(" :.")
        cand = None
        if tail and not _is_label_tail(tail):
            cand = self._candidate(row, tail, c, None)

        # 3. Otherwise: the columns that may hold it, best first.
        columns = _value_columns(row, label_col, self.query, fams[c.family], self.option, self.lots)
        if certificate and numeric:
            columns = _result_columns(row, columns)
        if numeric:  # the standard and the unit in columns of their own
            no_value = [j for j, x in enumerate(row.cells) if _only_standard(x) or is_unit(x)]
            columns = [j for j in columns if j not in no_value]
        ticked = [j for j, x in enumerate(row.cells) if x.startswith("■")]
        if ticked and any(x.startswith("□") for x in row.cells):
            columns = ticked  # checkbox options in separate cells: the ticked one
        elif not (row.header and len(row.header) == len(row.cells)):
            # "Name | value | other name | value" without a header: stay on this side.
            stop = _next_name(row, label_col, c, matcher)
            columns = [j for j in columns if j < stop]

        # 4. A limit spread over "Min." and "Max." columns, or several limits to choose from.
        if cand is None and not certificate and not ticked:
            cand = self._limit_columns(row, label_col, c)
            if cand is None and numeric:
                columns = self._binding_columns(row, columns)
                if self._several_limits(row, columns, c):
                    cand = Candidate(row, row.text, "UNREADABLE", target="SEVERAL_LIMITS")

        # 5. The first column that holds a value.
        if cand is None:
            for j in columns:
                if j >= len(row.cells) or row.cells[j] in ("", "-", "—"):
                    continue
                head = row.header[j] if row.header and j < len(row.header) else ""
                typical = bool(re.search(r"\btyp", head, re.I))
                hint = _unit_hint(row, j)
                cand = self._candidate(row, row.cells[j], c, hint, typical=typical)
                if cand is None:
                    continue
                bare = cand.parsed is not None and cand.parsed.comparator in ("POINT", "TOL_ONLY")
                if self.doc.ocr_layer and numeric and bare and j + 1 < len(row.cells):
                    # A value split over cells by OCR gaps ("between 42 and" | "118").
                    joined = self._candidate(row, " ".join(row.cells[j : j + 3]), c, hint)
                    if (
                        joined is not None
                        and joined.parsed is not None
                        and joined.parsed.comparator not in ("POINT", "TOL_ONLY")
                    ):
                        cand = joined
                is_limit = cand.parsed is not None and cand.parsed.comparator != "POINT"
                if certificate and numeric and is_limit:
                    cand = None  # a certificate's limit column, not its result
                    continue
                cand.context = "; ".join(x for x in (_context(row, j), label_context) if x)
                if self.doc.ocr_layer and cand.parsed is not None:
                    cand = self._ocr_column_check(row, columns, j, c, cand)
                break
        if cand is None:
            return []

        # 6. A name shared by several items: the value shows which one is meant.
        c = self._disambiguate(matcher, label, c, cand)
        if certificate and c.kind == "NUMERIC":
            cand = self._with_singles(row, c, cand)
        return [(c, cand)]

    def _text_candidates(self, row: Row, matcher: _Matcher) -> list[tuple[CtqSpec, Candidate]]:
        """The items and values stated in the sentences of a text row."""
        out: list[tuple[CtqSpec, Candidate]] = []
        text = row.cells[0] if row.cells else ""
        body = re.sub(r"^(?:Note\s+\d+|注\s*\d*)\s*[:：]\s*", "", _strip_number(text))  # noqa: RUF001
        clauses = _statements(body)
        for k, clause in enumerate(clauses):
            if k and _CUT_OFF.match(clause):
                continue  # "200 MPa min. | - Tensile strength, 170 ...": its value was cut off
            if _NOT_A_PROMISE.search(clause):
                continue  # "we do not guarantee ...", "on request ...": never a stated limit
            rest = clause
            open_name: CtqSpec | None = None  # a name that has no value yet
            claimed = False  # the text at the start of ``rest`` is the value of the last name
            for _ in range(30):  # one sentence may state several characteristics
                got = self._prose_candidate(row, rest, matcher, claimed)
                at = matcher.locate(rest)
                if at is not None:
                    gap = rest[: _raw_end(rest, at[1])]
                    listed = open_name not in (None, at[0]) and _JOINED.fullmatch(gap)
                    if listed:
                        got = None  # "for A and B we guarantee X and Y": which is whose?
                    open_name = at[0] if got is None else None
                claimed = got is not None
                if got is not None and all(got[0] is not c for c, _ in out):
                    out.append(got)
                hit = matcher.find(rest)
                if hit is None:
                    break
                rest = rest[max(1, _raw_end(rest, hit[1])) :]
        return out

    def _with_singles(self, row: Row, c: CtqSpec, cand: Candidate) -> Candidate:
        """Keep the single specimens beside a mean; one outside the printed limit is unclear."""
        header = row.header
        if cand.parsed is None or not header or len(header) != len(row.cells):
            return cand
        limits = []
        for j, h in enumerate(header):
            one = self._candidate(row, row.cells[j], c, _unit_hint(row, j))
            p = one.parsed if one is not None else None
            if ONE_OF_SEVERAL.fullmatch(h.strip()) and row.cells[j].strip():
                if p is None or p.comparator != "POINT" or p.value is None:
                    return Candidate(row, row.text, "UNREADABLE", target="SPECIMEN_UNREADABLE")
                cand.singles.append(str(p.value))
            elif p is not None and p.comparator in ("MIN", "MAX", "RANGE", "NOMINAL_TOL"):
                limits.append(p)
        for v in map(Decimal, cand.singles):
            if any(_outside(v, p) for p in limits) and not any(
                _outside(cand.parsed.value or v, p) for p in limits
            ):
                return Candidate(row, row.text, "UNREADABLE", target="SPECIMEN_OUTSIDE_LIMIT")
        return cand

    def _binding_columns(self, row: Row, columns: list[int]) -> list[int]:
        """Without columns that are not promised to the customer (internal, warning limits).

        A sentence such as 'Only the column "Delivery limit" is binding' decides first."""
        header = row.header
        if not header or len(header) != len(row.cells):
            return columns
        binding: set[int] = set()
        void: set[int] = set()
        for j in columns:
            name = _plain(header[j])
            said = [x for x in self.sentences if name and f" {name} " in f" {x} "]
            claims = [
                re.fullmatch(
                    rf"(?:only )?(?:the )?(?:columns? |values? (?:in|of) (?:the )?(?:column )?)?"
                    rf"{re.escape(name)} (?:is|are) (not )?(?:the )?(?:legally )?"
                    r"(?:binding|guaranteed|decisive)"
                    r"(?: (?:towards?|to|for) (?:the |our )?"
                    r"(?:customers?|buyers?|deliver(?:y|ies)))?",
                    x,
                )
                for x in said
            ]
            if any(m is not None and m[1] is None for m in claims) and all(claims):
                binding.add(j)
            elif any(m is not None and m[1] for m in claims) and all(claims):
                void.add(j)
            elif said:
                return columns  # something else is said about a column: do not interpret it
        if len(binding) == 1:
            return [j for j in columns if j in binding]
        return [j for j in columns if j not in void and not _NOT_BINDING.search(header[j])]

    def _several_limits(self, row: Row, columns: list[int], c: CtqSpec) -> bool:
        """Two columns hold different limits for one characteristic: which one is promised?"""
        found = set()
        header = row.header if row.header and len(row.header) == len(row.cells) else []
        # "Standard" may be a test standard or a grade; an offer is not the requirement.
        hidden = [j for j, h in enumerate(header) if re.search(_UNSURE_HEAD, h.strip(), re.I)]
        for j in [*columns, *(h for h in hidden if h not in columns)]:
            if j < len(row.cells) and row.cells[j]:
                cand = self._candidate(row, row.cells[j], c, _unit_hint(row, j))
                p = cand.parsed if cand is not None else None
                if p is not None and p.comparator not in ("POINT", "TOL_ONLY"):
                    found.add(_value_key(p))
        return len(found) > 1

    def _limit_columns(self, row: Row, label_col: int, c: CtqSpec) -> Candidate | None:
        """Bare numbers under "Min." / "Nominal" / "Tolerance" / "Max." column heads."""
        header = row.header
        if c.kind != "NUMERIC" or not header or len(header) != len(row.cells):
            return None
        parts: dict[str, str] = {}
        sides = ""
        for j in range(label_col + 1, len(header)):
            role, _ = _head_role(header[j])
            if role is None or row.cells[j].strip() in ("", "-", "—", "–"):  # noqa: RUF001
                continue
            number = row.cells[j].strip()
            if role == "tol":
                if _WHOLE_TOLERANCE.fullmatch(number):
                    sides = number  # "-10/+30" or "±5 %": taken over as it is written
                    number = "0"
                else:
                    number = re.sub(r"^(?:±|\+/-)\s*", "", number)
            if role in parts or not _BARE.fullmatch(number):
                return None  # two "Min." columns, or cells that carry their own limit form
            parts[role] = number
            hint = _unit_hint(row, j)
        if parts.keys() == {"min"}:
            text = f"≥ {parts['min']}"
        elif parts.keys() == {"max"}:
            text = f"≤ {parts['max']}"
        elif parts.keys() == {"nom", "tol"}:
            text = f"{parts['nom']} {sides or '± ' + parts['tol']}"
        elif parts.keys() in ({"min", "max"}, {"min", "nom", "max"}):
            text = f"{parts['min']} ~ {parts['max']}"
            ends = parse_value(text, c.unit, "RANGE", decimal_comma=self.decimal_comma)[0]
            if ends is None or ends.lower is None or ends.upper is None or ends.lower > ends.upper:
                return Candidate(row, row.text, "UNREADABLE", target="MIN_ABOVE_MAX")
        else:
            return None  # a nominal alone promises nothing
        cand = self._candidate(row, text, c, hint)
        if cand is not None:
            cand.raw = " | ".join(x for x in row.cells if x)
            cand.context = _context(row, None)
        return cand

    def _prose_candidate(
        self, row: Row, body: str, matcher: _Matcher, claimed: bool = False
    ) -> tuple[CtqSpec, Candidate] | None:
        # Conditions such as "(nominal thickness: 2.0 mm)" may stand between value and name.
        plain = _CONDITION_PARENS.sub("", body)
        named = matcher.locate(plain)
        if named is not None:
            c, start, end = named
            before = plain[: _raw_end(plain, start)]
            stated = _VALUE_FIRST.match(before)
            if stated is None and not claimed and _VALUE_BEFORE.search(before):
                # "0.9% max. - Damp heat": what follows the name is the next item's value.
                stated = _VALUE_DASH.match(before)
                rest = _strip_aliases(plain[_raw_end(plain, end) :], c)
                if stated is None or re.search(r"\w", _split_parens(rest)[0]):
                    return None
            if stated is not None:  # "We guarantee 30 mm for Profile height"
                after = _strip_aliases(plain[_raw_end(plain, end) :], c)
                also = _LISTS_ON.match(after) and matcher.find(after)
                if re.search(r"\d", after) or also or not self._in_scope(row, c):
                    return None  # a second value or name follows: which belongs to which?
                cand = self._candidate(row, next(g for g in stated.groups() if g), c, None)
                if cand is None or cand.kind == "UNREADABLE":
                    return None
                notes = [m[0].strip(" ()") for m in _CONDITION_PARENS.finditer(body)]
                cand.context = "; ".join(notes) or _context(row, None)
                return self._disambiguate(matcher, plain[: _raw_end(plain, end)], c, cand), cand
        hit = matcher.find(body)
        if hit is not None and hit[0].kind != "NUMERIC" and not _SENTENCE.match(body):
            hit = matcher.find(body, prefix_only=True)
        if hit is None:
            return None
        c, end = hit
        if not self._in_scope(row, c):
            return None
        raw_tail = _strip_aliases(body[_raw_end(body, end) :], c)
        tail = re.sub(r"^[\s.·…:]+", "", raw_tail.lstrip(")] "))
        if c.unit == "month" and (m := re.match(r"[^\d(]{0,20}\d+\s*(?:months?|个月)", tail)):
            tail = m[0]  # the storage condition follows without punctuation
        said = _SAID.match(tail)
        if said is not None:
            tail = tail[said.end() :]
        tail = re.sub(
            r"^(?:of delivered material\s+)?(?:shall be|shall not exceed|is|for [^:]+:)\s*",
            "",
            tail,
        )
        if self.query.genre == "COA_OR_CERT":
            result = _result_part(tail, c)
            if result is None:
                return None  # only a limit, or two values and no word that says which is which
            named_at = matcher.locate(body)
            lead = body[: _raw_end(body, named_at[1])] if named_at else ""
            if not _RESULT_WORD.search(tail) and _ASKED.search(f"{lead} … {tail}"):
                return None  # "the order asks for a tensile strength of 200 MPa"
            tail = result
        elif _NOT_BINDING.search(body[: _raw_end(body, end)]) and not _PROMISED.search(tail):
            return None  # "Internal limit for tensile strength: ..."
        elif _two_limits(tail, matcher, c):
            return None  # "min. 200 MPa (T6), min. 170 MPa (T5)"
        elif _NOT_BINDING.search(tail):
            promised = _PROMISED.search(tail)
            if promised is None:
                return None  # only an internal limit, or no word that says which one is promised
            tail = tail[promised.end() :]
            if internal := _NOT_BINDING.search(tail):
                tail = tail[: internal.start()]
            tail = tail.lstrip(" :=").rstrip(" ,;(")
            if not re.match(r"[^\d,;)]{0,20}\d", tail):
                return None
        if self._crosses(tail, c, matcher):
            return None
        tail, paren = _split_parens(tail) if tail.startswith("(") else (tail, "")
        tail = re.split(r";\s|\s+test per\s", tail)[0]
        # Prose guard: a value must follow the label closely; a categorical or text value needs
        # an explicit separator (colon, dot leader or "shall be").
        sep = bool(re.match(r"^\s*(?:[:.·…]|shall be|is\b|of delivered|[^:\d]{0,15}:)", raw_tail))
        if c.kind != "NUMERIC" and not (sep or said):
            return None
        if c.kind != "NUMERIC" and said:
            tail = _split_parens(tail)[0].strip(" .,")
        if c.kind == "NUMERIC" and not re.match(
            r"^.{0,40}?(?:\d|[≥≤<>≧≦±]|not (?:less|more)|min|max|see |TBD|_{3}"
            r"|at (?:least|most)|no (?:less|more)|(?:less|more|greater|lower|higher) than"
            r"|below|above|exceed)",
            tail,
            re.I,
        ):
            return None
        cand = self._candidate(row, tail, c, None)
        if cand is not None and cand.kind != "UNREADABLE":  # prose: never escalate to review
            cand.context = paren or _context(row, None)
            return self._disambiguate(matcher, body[: _raw_end(body, end)], c, cand), cand
        return None

    def _crosses(self, tail: str, c: CtqSpec, matcher: _Matcher) -> bool:
        """Another characteristic starts between the name and the first value (0.3.1).

        "... for Profile height, while Cut angle is 45" must never give the height 45."""
        value = re.search(r"\d|[≥≤<>≧≦±]", _split_parens(tail)[0])
        gap = _split_parens(tail)[0][: value.start()] if value else tail
        if re.search(r"(?:^|[\s,])(?:while|whereas|but|and)\s", gap):
            return True
        other = matcher.find(gap)
        return other is not None and other[0] is not c and c not in matcher.ties(gap)

    def _stacked(self, matcher: _Matcher, cands: dict[str, list[Candidate]]) -> None:
        """Items written on separate lines: "(7) Wear resistance" | "Requirement: 3.6% max.".

        The name line must hold nothing but the name, and only conditions or methods may stand
        between it and the requirement. Any other line ends the item."""
        if self.doc.ocr_layer or self.multi:
            return  # line order (scan) or family (module BOM) is not certain
        item: tuple[CtqSpec, Row, str] | None = None
        coa = self.query.genre == "COA_OR_CERT"
        wanted, other = (_RESULT_KEY, _REQUIREMENT_KEY) if coa else (_REQUIREMENT_KEY, _RESULT_KEY)
        letter = ""  # of the last sub-item: "a)" after "b)" without a new name is unclear
        for row in self.doc.rows:
            if not row.cells:
                continue
            if row.kind != "text" or len(row.cells) != 1 or self.excluded[row.index]:
                item = None
                continue
            for line in _items(row.cells[0], keys=True):
                if sub := _SUB_ITEM.match(line):
                    if sub[1] <= letter:
                        item = None
                    letter, line = sub[1], line[sub.end() :]
                m = wanted.match(line)
                if m is not None:
                    if item is not None:
                        cand = self._candidate(row, line[m.end() :], item[0], None)
                        if cand is not None:
                            cand.chain.append(_cite("POINTER", item[1], item[1].text))
                            c = self._disambiguate(matcher, item[2], item[0], cand)
                            seen = cands[c.ctq_id]
                            known = [_value_key(x.parsed) for x in seen if x.parsed]
                            if cand.parsed is None or _value_key(cand.parsed) not in known:
                                seen.append(cand)  # a second requirement line is a conflict
                elif not (
                    _CONDITION_KEY.match(line) or other.match(line) or _NOT_BINDING.match(line)
                ):
                    letter = ""
                    name = re.sub(r"^\(\d+\)\s*", "", _strip_number(line))
                    hit = matcher.find(name, prefix_only=True)
                    rest = _strip_aliases(name[_raw_end(name, hit[1]) :], hit[0]) if hit else ""
                    alone = hit is not None and not re.search(r"\w", _split_parens(rest)[0])
                    item = (hit[0], row, name) if hit is not None and alone else None

    def _ocr_column_check(
        self, row: Row, columns: list[int], j: int, c: CtqSpec, cand: Candidate
    ) -> Candidate:
        """An OCR text layer has no ruling lines: cells are split at word gaps, so a column
        cannot be tied to its header. If another cell of the row holds a different value for
        the same characteristic (product columns, spec vs result), refuse to choose."""
        assert cand.parsed is not None
        mine = _value_key(cand.parsed)
        for k in columns:
            if k == j or k >= len(row.cells):
                continue
            other = self._candidate(row, row.cells[k], c, _unit_hint(row))
            if other is not None and other.parsed is not None and _value_key(other.parsed) != mine:
                return Candidate(row, cand.raw, "UNREADABLE", target="OCR_COLUMN_AMBIGUOUS")
        return cand

    def _disambiguate(self, matcher: _Matcher, label: str, c: CtqSpec, cand: Candidate) -> CtqSpec:
        """A label shared by several CTQs ("Dimension"): take the one whose register value is
        closest to the value read (register values are buyer configuration, not truth)."""
        ties = [t for t in matcher.ties(label) if t.reference is not None]
        p = cand.parsed
        if len(ties) < 2 or p is None:
            return c
        v = p.nominal if p.nominal is not None else p.lower if p.lower is not None else p.upper
        if v is None:
            v = p.value
        if v is None:
            return c
        found = v

        def distance(t: CtqSpec) -> Decimal:
            assert t.reference is not None
            return abs((found - t.reference) / (abs(t.reference) or 1))

        return min(ties, key=distance)

    def _pending_candidate(self, row: Row, c: CtqSpec) -> Candidate | None:
        """A value row under a heading or clause that names the CTQ (forms, class clauses)."""
        first = _strip_number(row.cells[0]) if row.cells else ""
        rest = " ".join(row.cells[1:])
        m = OPTION_ROW.match(first)
        if m:
            if self.option is None or m.group(2).upper() != self.option[1].upper():
                return None
            raw = m.group(3)
        else:
            k = FORM_KEY.match(first)
            if k is None:
                return None
            raw = (k.group(2) + " " + rest).strip()
            if self.query.genre == "COA_OR_CERT":
                if _LIMIT_WORD.match(first):
                    return None  # "Limit: 200 MPa" under a name is not its result
                result = _result_part(raw, c)
                if result is None:
                    return None
                raw = result
        cand = self._candidate(row, raw, c, None)
        if cand is not None and len(row.cells) > 1:
            cand.context = _context(row, None)
        return cand

    def _candidate(
        self, row: Row, raw: str, c: CtqSpec, unit_hint: str | None, typical: bool = False
    ) -> Candidate | None:
        raw = raw.strip()
        typical = typical or bool(re.search(r"\btyp(?:ical)?\b\.?", raw, re.I))
        if not raw:
            return None
        if PLACEHOLDER.match(raw) or PLACEHOLDER.match(raw.split(" ")[0]):
            return Candidate(row, raw, "PLACEHOLDER")
        if "■" in raw and "□" in raw:  # checkbox options: the ticked one
            m = re.search(r"■\s*(?:[a-z0-9]{1,2}[:.)]\s*)?([^□■]+)", raw)
            if m:
                raw = m.group(1).strip()
        override = bool(OVERRIDE.search(row.text))
        if override:
            m = re.search(r'substitute\s*"([^"]+)"', row.text) or re.search(
                r"replaced by:?\s*(.+?)\.(?:\s|$)", row.text
            )
            if m:
                raw = m.group(1)
        if re.fullmatch(r"see\s+(?:clause\s+|section\s+)?\d+(?:\.\d+)?\.?", raw.strip(), re.I):
            return Candidate(row, raw, "BACKREF")  # points back to the requirement section
        pm = POINTER.search(raw)
        if pm:
            return self._follow(row, raw, pm, c, unit_hint)
        if re.search(
            r"\b(?:determined?|tested|test|measured?|method:?)\s+(?:per|according to)\b", raw, re.I
        ):
            return None  # a test-method reference, not a delegated value
        dm = DELEGATION.search(raw)
        if dm and not re.search(r"\d", raw.replace(dm.group("target"), "")):
            inner = self._resolve_annex(row, raw, dm.group("target"), c)
            if inner is not None:
                return inner
            return Candidate(row, raw, "DELEGATED", target=dm.group("target"))
        clean_raw = STANDARD_ID.sub(" ", raw) if c.kind == "NUMERIC" else raw
        parsed, why = parse_value(
            clean_raw, c.unit, c.comparator, decimal_comma=self.decimal_comma, unit_hint=unit_hint
        )
        if parsed is None:
            if c.kind == "NUMERIC" and re.search(r"\d", raw):
                return Candidate(row, raw, "UNREADABLE", target=why)
            return None
        if c.kind == "NUMERIC" and parsed.comparator in ("CATEGORICAL", "TEXT"):
            return None
        if (
            self.doc.ocr_layer
            and parsed.comparator == "CATEGORICAL"
            and not _ocr_categorical_ok(raw, c, self.alias_skeletons)
        ):
            return Candidate(row, raw, "UNREADABLE", target="OCR_CATEGORY_SHAPE")
        if (
            parsed.comparator == "POINT"
            and c.unit == "month"
            and c.comparator == "MIN"
            and len(row.cells) == 1
            and not re.search(r"\btyp|典型", row.text, re.I)
        ):
            # A note "Shelf life 4 months" promises at least four months; a bare number in a
            # table ("Typical value | 4") promises nothing.
            parsed = Parsed("MIN", lower=parsed.value, unit_written=parsed.unit_written)
        if (
            parsed.comparator == "POINT"
            and c.comparator in ("MIN", "MAX", "RANGE", "NOMINAL_TOL")
            and self.query.genre not in ("COA_OR_CERT",)
            and not typical
        ):
            # A bare number where a limit is expected: the comparator is missing or unreadable.
            return Candidate(row, raw, "UNREADABLE", target="LIMIT_FORM_MISSING")
        if "UNIT_NOT_WRITTEN" in parsed.notes and (
            _off_scale(parsed, c) or _label_has_other_unit(row, c)
        ):
            # No unit and a magnitude far from the register: possibly another unit. Never guess.
            return Candidate(row, raw, "UNREADABLE", target="UNIT_MISSING_SCALE_AMBIGUOUS")
        return Candidate(
            row,
            raw,
            "VALUE",
            parsed=parsed,
            override=override,
            typical=typical and parsed.comparator == "POINT",
        )

    def _follow(
        self,
        row: Row,
        raw: str,
        pm: re.Match[str],
        c: CtqSpec,
        unit_hint: str | None,
        depth: int = 0,
    ) -> Candidate | None:
        """Resolve a pointer inside this document; the pointing row joins the chain."""
        pointer = _cite("POINTER", row, raw)
        label = pm.group("clause") or pm.group("note") or pm.group("table")
        target_rows = self._find_label(label, c)
        for t in target_rows:
            if t.index == row.index:
                continue
            cand = self._resolve_in(t, c, depth)
            if cand is not None:
                cand.chain.insert(0, pointer)
                return cand
        # Pointer to something that is not in this document: treat as delegation.
        missing = re.search(r"(Annex|Attachment|Appendix)\s+[A-Z0-9]+", raw)
        present = missing is not None and any(
            r.text.startswith(missing.group(0)) for r in self.doc.rows if r.index != row.index
        )
        if missing and not target_rows and not present:
            return Candidate(row, raw, "DELEGATED", target=missing.group(0), chain=[pointer])
        return Candidate(row, raw, "UNREADABLE", target="POINTER_UNRESOLVED", chain=[pointer])

    def _resolve_annex(self, row: Row, raw: str, target: str, c: CtqSpec) -> Candidate | None:
        """A reference to an annex, attachment or appendix printed in this same document is
        followed into it (0.2.0); only a part that is not in the document is a delegation."""
        m = re.match(r"(annex|attachment|appendix)\s+([A-Z0-9]+)$", target.strip(), re.I)
        if m is None or self.resolving:
            return None
        key = skeleton(f"{m.group(1)} {m.group(2)}")

        def opens(text: str) -> bool:
            t = skeleton(text)
            return t == key or t.startswith(key + " ")

        part = [
            r
            for r in self.doc.rows
            if r.index != row.index
            and not r.is_header
            and r.kind != "heading"
            and any(opens(h) for h in r.section)
        ]
        if not part:
            return None
        pointer = _cite("POINTER", row, raw)
        matcher = _Matcher([c])
        self.resolving = True
        try:
            for r in part:
                if self.excluded[r.index]:
                    continue
                sub = self._row_candidates(r, matcher, {c.family: self.register[c.family]})
                if sub:
                    cand = sub[0][1]
                    cand.chain.insert(0, pointer)
                    return cand
        finally:
            self.resolving = False
        return Candidate(row, raw, "UNREADABLE", target="ANNEX_WITHOUT_VALUE", chain=[pointer])

    def _find_label(self, label: str, c: CtqSpec) -> list[Row]:
        lab = label.strip()
        if lab.lower().startswith("table"):
            rows = [
                r
                for r in self.doc.rows
                if r.kind in ("table", "text") and r.caption == lab and not r.text.startswith(lab)
            ]
            return rows
        out = []
        for r in self.doc.rows:
            first = r.cells[0] if r.cells else ""
            if re.match(rf"^(?:Clause\s+)?{re.escape(lab)}(?=\s|:|$)", first):
                out.append(r)
        return out

    def _resolve_in(self, t: Row, c: CtqSpec, depth: int) -> Candidate | None:
        """The value of ``c`` in the row a pointer leads to."""
        matcher = _Matcher([c])
        if t.kind == "table" and t.is_header:
            return None
        if t.kind == "table" and matcher.find(" ".join(t.cells[:3])) is None:
            return None
        self.resolving = True
        try:
            sub = self._row_candidates(t, matcher, {c.family: self.register[c.family]})
            if sub:
                return sub[0][1]
            if depth >= 2:
                return None
            # A note or clause that states the value without repeating the label.
            text = re.sub(r"^(?:Clause\s+)?[A-Z]?\d+(?:\.\d+)+\s+|^Note\s+\d+:\s*", "", t.text)
            text = text.split(":", 1)[1] if ":" in text else text
            return self._candidate(t, text, c, None)
        finally:
            self.resolving = False

    def _transposed(
        self, matcher: _Matcher, fams: dict[str, FamilySpec], cands: dict[str, list[Candidate]]
    ) -> None:
        """Header rows that name two or more CTQs: values sit in the rows below (COA, matrix)."""
        rows = self.doc.rows
        for k, row in enumerate(rows):
            if row.kind != "table" or not row.is_header:
                continue
            hits = [(i, matcher.find(cell)) for i, cell in enumerate(row.cells)]
            cols = [(i, h[0]) for i, h in hits if h is not None and i > 0]
            if not cols:
                continue
            table = row.table
            after = rows[k + 1] if k + 1 < len(rows) else None
            if (
                after is not None
                and after.is_header
                and after.table != table
                and len(after.cells) == len(row.cells)
                and not after.cells[0]
            ):
                table = after.table  # a page break between the first and second header line
            body = [r for r in rows[k + 1 : k + 30] if r.table == table and not r.is_header]
            if not body:
                continue
            wanted = [
                skeleton(v)
                for v in (RESULT_HEADERS if self.query.genre == "COA_OR_CERT" else VALUE_HEADERS)
            ]
            keyed = [r for r in body if r.cells and skeleton(r.cells[0]) in wanted]
            units = next(
                (r for r in body if r.cells and skeleton(r.cells[0]) in ("unit", "units")), None
            )
            pool = self._value_rows(body, keyed)
            grades = [r for r in body if r.cells and PRODUCT_CODE.match(r.cells[0].strip())]
            if grades and self.query.target_product and self.query.genre != "COA_OR_CERT":
                # One row per grade: only the ordered product's own row, and only if it is unique.
                want = skeleton(self.query.target_product)
                own = [r for r in grades if skeleton(r.cells[0]) == want]
                if len(own) != 1:
                    continue
                pool = own
            if self.lots is not None and row.table in self.lots.lot_tables:
                mine = [r for r in body if not self.excluded[r.index]]
                pool = self._value_rows(mine, [r for r in keyed if r in mine])
            if not pool:
                continue
            data = pool[0]
            before = {q for q, xs in cands.items() if any(x.row.table == table for x in xs)}
            for i, c in cols:
                if i >= len(data.cells) or cands.get(c.ctq_id) is None or c.ctq_id in before:
                    continue  # two columns for one characteristic become a conflict
                raw = data.cells[i]
                others = {_plain(r.cells[i]) for r in pool if i < len(r.cells)} - {
                    "",
                    "-",
                    "–",  # noqa: RUF001
                    "—",
                }
                if len(others) > 1:
                    cands[c.ctq_id].append(
                        Candidate(data, data.text, "UNREADABLE", target="SEVERAL_ROWS")
                    )
                    continue
                hint = _head_role(row.cells[i])[1] or (
                    units.cells[i] if units and i < len(units.cells) else None
                )
                role = None
                for sub in rows[k + 1 : k + 3]:  # "min. [%]" on a second header line
                    if sub.table != table or not sub.is_header or i >= len(sub.cells):
                        break
                    role, under = _head_role(sub.cells[i])
                    hint = under or hint
                if role is None and (m := re.search(_HEAD_LIMIT, row.cells[i], re.I)):
                    role = m[1].lower()
                if role in ("min", "max") and _BARE.fullmatch(raw.strip()):
                    raw = f"{'≥' if role == 'min' else '≤'} {raw.strip()}"
                cand = self._candidate(data, raw, c, hint)
                if cand is not None:
                    cand.chain.append(_cite("POINTER", row, row.cells[i]))
                    c = self._disambiguate(matcher, row.cells[i], c, cand)
                    cands[c.ctq_id].append(cand)

    def _value_rows(self, body: list[Row], keyed: list[Row]) -> list[Row]:
        """The rows of a transposed table that can hold the wanted value.

        A row called "Specification" or "Limit" is never a result, and an internal limit is never
        a promise. If several rows are left, the caller compares them."""
        if keyed:
            return keyed
        out = []
        for r in body:
            label = r.cells[0].strip() if r.cells else ""
            if skeleton(label) in ("unit", "units") or _NOT_BINDING.search(label):
                continue
            if self.query.genre == "COA_OR_CERT" and (
                _LIMIT_WORD.search(label) or re.search(_HEAD_LIMIT, label, re.I)
            ):
                continue
            out.append(r)
        return out

    # -- decision -----------------------------------------------------------------------------

    def _decide(self, c: CtqSpec, cands: list[Candidate], fam: FamilySpec) -> Extraction:
        cands = [x for x in cands if x.kind != "BACKREF"]
        if not cands:
            return Extraction(c.ctq_id, "NOT_STATED")
        overrides = [x for x in cands if x.override and x.kind == "VALUE"]
        values = [x for x in cands if x.kind == "VALUE"]
        unreadable = [x for x in cands if x.kind == "UNREADABLE"]
        if (
            self.doc.ocr_layer
            and values
            and not overrides
            and all(len(x.row.cells) == 1 for x in values)
            and any(len(x.row.cells) > 1 for x in unreadable)
        ):
            # OCR (0.2.0): a prose sentence (often a marketing claim) must not stand in for a
            # table or label value that could not be read.
            values = []
        if overrides:
            win = overrides[-1]
            sup = [_cite("SUPERSEDED", x.row, x.raw) for x in values if x is not win]
            pointers = [p for x in cands for p in x.chain if p.role == "POINTER"]
            return self._stated(c, win, extra=pointers + sup)
        if values:
            distinct: dict[str, Candidate] = {}
            merged: dict[str, list[Citation]] = {}
            for x in values:
                assert x.parsed is not None
                key = repr(sorted(value_dict(x.parsed).items(), key=str))
                key = re.sub(r"'unit_written': '[^']*'|'notes': \[[^\]]*\]", "", key)
                distinct.setdefault(key, x)
                merged.setdefault(key, []).extend(x.chain)
            for key, x in distinct.items():
                x.chain = merged[key]
            _merge_strict(distinct)
            noms = [
                x.parsed
                for x in distinct.values()
                if x.parsed and x.parsed.comparator == "NOMINAL_TOL"
            ]
            for k in [
                k for k, x in distinct.items() if x.parsed and x.parsed.comparator == "TOL_ONLY"
            ]:
                pk = distinct[k].parsed
                tol = pk.tol_plus if pk is not None else None
                # A general tolerance note conflicts only with a different stated tolerance.
                if not noms or all(p.tol_plus == tol for p in noms if p):
                    del distinct[k]
            if not distinct:
                return Extraction(c.ctq_id, "NOT_STATED", reason="TOLERANCE_ONLY")
            limits = [x for x in distinct.values() if x.parsed and x.parsed.comparator != "POINT"]
            if len(distinct) > 1 and limits and len(limits) < len(distinct):
                distinct = {k: v for k, v in distinct.items() if v in limits}
            if len(distinct) == 1:
                return self._stated(c, next(iter(distinct.values())))
            first = next(iter(distinct.values()))
            ext = self._stated(c, first)
            ext.status = "CONFLICT"
            ext.conflict_values = [value_dict(x.parsed) for x in distinct.values() if x.parsed]
            ext.chain += [_cite("CONFLICT", x.row, x.raw) for x in list(distinct.values())[1:]]
            return ext
        for kind in ("PLACEHOLDER", "DELEGATED"):
            hit = next((x for x in cands if x.kind == kind), None)
            if hit is not None:
                return Extraction(
                    c.ctq_id,
                    kind,
                    delegated_to=hit.target,
                    citation=_cite("VALUE", hit.row, hit.raw),
                    chain=hit.chain,
                )
        bad = cands[0]
        return Extraction(
            c.ctq_id,
            "NEEDS_REVIEW",
            citation=_cite("VALUE", bad.row, bad.raw),
            chain=bad.chain,
            reason=f"VALUE_UNREADABLE: {bad.target}",
        )

    def _stated(self, c: CtqSpec, x: Candidate, extra: list[Citation] | None = None) -> Extraction:
        assert x.parsed is not None
        self.winner[c.ctq_id] = x
        chain: list[Citation] = []
        seen: set[tuple[str, str, str]] = set()
        for cit in x.chain + (extra or []):
            key = (cit.role, repr(cit.where), cit.quote)
            if key not in seen:
                seen.add(key)
                chain.append(cit)
        return Extraction(
            c.ctq_id,
            "STATED",
            value=value_dict(x.parsed),
            context=x.context,
            citation=_cite("VALUE", x.row, x.raw if x.row.kind == "text" else x.row.text),
            chain=chain,
            singles=x.singles,
        )


def _outside(v: Decimal, p: Parsed) -> bool:
    low, high = p.lower, p.upper
    if p.comparator == "NOMINAL_TOL" and p.nominal is not None:
        low = p.nominal - (p.tol_minus or 0)
        high = p.nominal + (p.tol_plus or 0)
    return (low is not None and (v < low or (v == low and not p.lower_inclusive))) or (
        high is not None and (v > high or (v == high and not p.upper_inclusive))
    )


_SUPPLIER = ("SUPPLIER_DATASHEET", "SUPPLIER_CATALOGUE", "SUPPLIER_QUALITY_SPEC", "COA_OR_CERT")


def _statements(text: str) -> list[str]:
    return [c for item in _items(text) for part in _leader_items(item) for c in _clauses(part)]


def _tidy_header(row: Row) -> Row:
    """ "单 位 Unit" is "单位 Unit": blanks that only spread out a column head (0.5.0)."""
    if row.kind != "table" or not row.header:
        return row
    head = [re.sub(r"(?<=[\u3400-\u9fff]) (?=[\u3400-\u9fff])", "", h) for h in row.header]
    return row if head == row.header else replace(row, header=head)


_DIRECTION = r"(?:MD|TD|CD|纵向|横向)"


def _directions(rows: list[Row]) -> list[Row]:
    """ "Tensile strength | MD ≥100, TD ≥80" is two items: one row for each direction (0.5.0).

    Only for table rows whose value cell holds exactly two directions with a number each."""
    out: list[Row] = []
    for r in rows:
        cells = r.cells if r.kind == "table" and not r.is_header and r.cells[0].strip() else []
        for col, cell in enumerate(cells[1:], start=1):
            split = re.split(rf"(?:\s*[,;、/]\s*|\s+)(?={_DIRECTION})", cell.strip())
            found = [re.fullmatch(rf"({_DIRECTION})\s*[:=]?\s*(\D*\d.*)", x) for x in split]
            parts = [p for p in found if p]
            if len(split) == len(parts) == 2 and parts[0][1] != parts[1][1]:
                for p in parts:
                    own = [f"{cells[0]} ({p[1]})", *cells[1:]]
                    own[col] = p[2]
                    out.append(replace(r, cells=own))
                break
        else:
            out.append(r)
    if len(out) == len(rows):
        return rows
    return [replace(r, index=i) for i, r in enumerate(out)]


def _named_rows(rows: list[Row], ctqs: list[CtqSpec]) -> list[Row]:
    """A table row with an empty name cell belongs to the item above it (0.4.0).

    "Bow | Old value, replaced | 0.16 %" then " | New value | 0.18 %": without the name, only the
    first row would be found."""
    names = Names(ctqs)
    out: list[Row] = []
    above: Row | None = None
    for r in rows:
        same = above is not None and r.kind == "table" and r.table == above.table
        if above is not None and same and not r.is_header and len(r.cells) == len(above.cells) > 1:
            digits = any(re.search(r"\d", x) for x in r.cells[1:])
            if not r.cells[0].strip() and digits and names.mask(above.cells[0])[1]:
                r = replace(r, cells=[above.cells[0], *r.cells[1:]])
        above = r if r.kind == "table" and not r.is_header else None
        out.append(r)
    return out


def _clauses(text: str) -> list[str]:
    """Split prose into clauses that can each state one requirement (0.2.0): sentences,
    semicolons and ", and the / and a" joins. Decimal points and "No. 3" do not split."""
    out = []
    start = depth = 0
    for i, ch in enumerate(text):
        if ch in "([":
            depth += 1
        elif ch in ")]":
            depth = max(0, depth - 1)
        elif depth == 0 and i >= start and (m := _CLAUSE_END.match(text, i)):
            out.append(text[start:i])
            start = m.end()
    out.append(text[start:])
    return [p.strip() for p in out if p.strip()]


_REQUIREMENT_KEY = re.compile(
    r"^(?:Requirement|Limit|Specification|Acceptance\s+(?:value|limit|criteri(?:on|a))"
    r"|(?:Guaranteed|Specified|Required)(?:\s+(?:value|limit))?"
    r"|要求|规格|指标)\s*[:：]\s*",  # noqa: RUF001
    re.I,
)
_RESULT_KEY = re.compile(
    r"^(?:(?:Test\s+)?Results?|(?:Measured|Actual|Found|Tested)(?:\s+value)?|实测值?|检测结果|结果)"
    r"\s*[:：]\s*",  # noqa: RUF001
    re.I,
)
_SUB_ITEM = re.compile(r"^([a-h])[.)]\s+")
# The same roles inside one line: "found 100 MPa, specified min. 200 MPa".
_RESULT_WORD = re.compile(
    r"(?:\b(?:found|measured|actual|results?|tested|obtained|mean|average)\b|实测值?|检测结果|结果)(?:\s+value)?\s*[:：=]?\s*",  # noqa: RUF001
    re.I,
)
_LIMIT_WORD = re.compile(
    r"\b(?:specified|specifications?|spec|required|requirements?|limits?|acceptance|guaranteed"
    r"|nominal|target|permitted|ordered|contract|agreed|order\s+requirement)\b|标准|要求|规格|指标",
    re.I,
)
_NO_RESULT = re.compile(r"\bnot\s+(?:yet\s+)?(?:found|measured|tested)\b|\bno\s+results?\b", re.I)
_BOUND = re.compile(r"[≥≤<>≧≦±~]|\b(?:min|max|than|least|most|between)\b|不[小大]于", re.I)
_NOT_BINDING = NOT_BINDING
# A sentence about what is wanted, not about what was measured.
_ASKED = re.compile(
    r"\b(?:should|shall|must|asks?|asked|expect(?:ed|s)?|order(?:ed|s)?|requir(?:es?|ed|ement)"
    r"|needs?|specified|specifies|limit|agreed|permitted|target)\b|要求|标准",
    re.I,
)
_LIMIT_FORM = re.compile(
    r"(?:(?P<low>≥|>|min(?:imum)?\.?|not less than|at least)"
    r"|(?P<high>≤|<|max(?:imum)?\.?|not more than|at most))\s*"
    r"(?P<n>\d[\d.,]*)\s*(?P<u>[^\s\d,;()]*)",
    re.I,
)
_PROMISED = re.compile(
    r"\b(?:guaranteed|guarantee|binding|delivery|release|customer|shipment|contract\w*)"
    r"(?:\s+(?:limit|value|to\s+(?:the\s+)?customer|for\s+shipment))*\b|保证值?|出货",
    re.I,
)
_BINDING_CLAIM = re.compile(
    r"\b(?:binding|guaranteed|applies|apply|valid|decisive|relevant)\b|有效|为准", re.I
)
_UNSURE_HEAD = r"^standard$|^class$|\boffer(?:ed)?$"
_HEAD_LIMIT = r"[,\s](min|max)(?:imum)?\.?\s*(?:[\[(][^\])]*[\])])?\s*$"
_BARE = re.compile(r"[-−]?\d[\d.,]*(?:\s*(?:E|[x×*]\s*10\^?)\s*[-+]?\d+)?", re.I)  # noqa: RUF001
# A cell of the tolerance column that needs no "±" before it.
_WHOLE_TOLERANCE = re.compile(
    r"(?:±|\+/-)\s*\d[\d.,]*\s*%"
    r"|[-+−–]?\s*\d[\d.,]*\s*(?:%|mm)?\s*[/,;\s]\s*[-+−–]?\s*\d[\d.,]*\s*(?:%|mm)?"  # noqa: RUF001
)
_CONDITION_KEY = re.compile(
    r"^(?:Test|(?:Test\s+)?(?:Condition|Method)s?|Note|Remark|条件|方法|检测方法)\s*[:：]",  # noqa: RUF001
    re.I,
)
_ITEM_SPLIT = re.compile(r"\s+(?=\(\d{1,2}\)\s+[A-Z\u4e00-\u9fff])")
_KEY_SPLIT = re.compile(
    r"\s+(?=(?:Requirement|Condition|Method|Limit|Results?)\s*:\s)"
    r"|\s+(?=[a-h]\)\s+[A-Z][a-z ]{2,20}:\s)"
    r"|(?<![≥≤<>≧≦:±~])(?<!min\.)(?<!max\.)"
    r"(?<!than)(?<!least)(?<!most)(?<!and)\s"
    r"(?=\d{1,2}\.\d{1,2}\s+[A-Z][a-z]{2})"
)
# "We guarantee <value> for", "A value of <value> is guaranteed for"
_VALUE_FIRST = re.compile(
    r"^(?:(?:.*?\s)?(?:we|(?:supplier|manufacturer|seller))\s+(?:guarantee|warrant|specify|ensure)s?\s+(.+?)"
    r"|.*?\b(?:value|limit)\s+of\s+(.+?)\s+is\s+(?:guaranteed|specified))\s+for(?:\s+the)?\s*$",
    re.I,
)
# A value right before a name, and the unambiguous form "<value> - <name>".
_VALUE_BEFORE = re.compile(
    r"(?:\d[\d.,]*\)?\s*(?:[%°℃Ωµμ][^\s\d]*|[A-Za-z][\w/·²³]{0,7})?"
    r"(?:\s*[±(][^–—]{0,24})?(?:\s+(?:max|min)\.?)?|\S)\s+[–—-]\s+$"  # noqa: RUF001
    r"|\d\)?\s*(?:%|°C?|mm2?|[µμ]m|N?/?mm2|MPa|N/\w+|ppm|V|A|W|mΩ|months?)(?:\s+(?:max|min)\.?)?"
    r"\s*(?:[^\w\s(),;.]{1,2}|of|in|as)?\s*$",  # any other link: "200 MPa: name", "= name"
    re.I,
)
_VALUE_DASH = re.compile(r"^\s*(\S.{0,60}?)\s+[–—-]\s+$")  # noqa: RUF001
_CUT_OFF = re.compile(r"^[–—:=→-]\s")  # noqa: RUF001
_BULLET = re.compile(r"\s*[•●▪◦‣]\s*")
_NOT_A_PROMISE = re.compile(
    r"\b(?:cannot|can't|don't|(?:do|does|can|could|is|are|will|shall)\s+not|no\s+longer|never|not)\s+"
    r"(?:be\s+)?(?:guarantee|warrant|specif|ensure|promise|held\b)"
    r"|\b(?:other|competing)\s+(?:makers?|suppliers?|manufacturers?|brands?)\b"
    r"|\b(?:up)?on\s+request\b|\bby\s+agreement\b|\b(?:formerly|previously)\b"
    r"|\b(?:until|before|from)\s+(?:[A-Z][a-z]+\s+)?20\d\d\b",
    re.I,
)
_JOINED = re.compile(r"\s*(?:,|/|&|and|or|,\s*and)?\s*(?:the\s+)?", re.I)
_LISTS_ON = re.compile(r"\s*(?:,|/|&|and\b|or\b)", re.I)
# What stands between a name and its value in a sentence. "typical value" is not listed: it
# must reach ``_candidate``, which keeps it from counting as a guarantee.
_SAID = re.compile(
    r"^,?\s*(?:of\s+(?:every|each|all|the)\s+[a-z ]{3,30}?\s+)?"
    r"(?:(?:the\s+)?(?:guaranteed|specified|required)\s+(?:value|limit)\s+is"
    r"|we\s+(?:guarantee|warrant|specify)|is|are)\s+"
    r"(?:(?:held|guaranteed|specified)\s+(?:at|as)\s+)?",
    re.I,
)
_CONDITION_PARENS = re.compile(r"\s*\((?=[^()]*:)(?:[^()]|\([^()]*\))*\)")
_SENTENCE = re.compile(r"^(?:while|whereas|but|and|for|the)\s", re.I)


def _result_part(tail: str, c: CtqSpec) -> str | None:
    """The measured result in the text after a name on a certificate; None if it is unclear."""
    if _NO_RESULT.search(tail):
        return None
    words = list(_RESULT_WORD.finditer(tail))
    if words:
        if len(words) > 1 and re.search(r"\d", tail[words[0].end() : words[1].start()]):
            tail = tail[: words[1].start()]  # the next item of a glued line
        after = tail[words[0].end() :]
        limit = _LIMIT_WORD.search(after)
        if limit is not None:
            after = after[: limit.start()]
        if c.kind == "NUMERIC":
            one = re.match(r"\s*\d+(?:[.,]\d+)*(?:\s*E\s*[-+]?\d+)?\s*([^\s\d,;)]*)", after)
            if one is None:
                return None  # "found conforming to 200 MPa", "tested at 23 °C, ..."
            rest, unit = after[one.end() :], re.escape(one[1])
            more = r"^\s*(?:[,;/&]|and|to|or)\s*\d"
            if unit:
                more += rf"|\d\s*{unit}(?!\w)"
            if re.search(more, rest):
                return None  # several results: a person decides which one counts
        return re.split(r"[,;，；)\]](?:\s|$)|\s[/|(]\s*", after.strip())[0].strip()  # noqa: RUF001
    if _LIMIT_WORD.search(tail):
        return None
    if c.kind == "NUMERIC":
        outside = re.sub(
            r"\(([^()]*)\)", lambda m: "" if _BOUND.search(m[1]) or ":" in m[1] else m[0], tail
        )
        first = re.split(r"\s(?=[A-Z][a-z]{3})", outside)[0]
        if len(re.findall(r"(?<![\w.,^])\d[\d.,]*(?:E\d+)?", first)) > 1:
            return None
    return tail


def _two_limits(tail: str, matcher: _Matcher, c: CtqSpec) -> bool:
    """Two different limits of the same direction and unit before the next name."""
    other = next((m for m in [matcher.locate(tail)] if m is not None), None)
    if other is not None:
        tail = tail[: _raw_end(tail, other[1])]
    seen: dict[tuple[bool, str], str] = {}
    for m in _LIMIT_FORM.finditer(tail):
        key = (m["low"] is not None, m["u"].rstrip("."))
        number = m["n"].rstrip(".,")
        if seen.setdefault(key, number) != number:
            return True
    return False


def _repeated_columns(row: Row) -> list[Row]:
    """ "Property | Value | Property | Value": one row per repetition of the header."""
    head = [h.strip().lower() for h in row.header or []]
    n = len(head)
    if row.kind != "table" or n < 4 or len(row.cells) != n:
        return [row]
    for width in range(2, n // 2 + 1):
        if n % width == 0 and head[0] and head == head[:width] * (n // width):
            return [
                replace(
                    row, cells=row.cells[k : k + width], header=(row.header or [])[k : k + width]
                )
                for k in range(0, n, width)
            ]
    return [row]


def _result_columns(row: Row, columns: list[int]) -> list[int]:
    """Columns of a certificate row that hold the result; none if that cannot be told."""
    header = row.header if row.header and len(row.header) == len(row.cells) else None
    if header:
        singles = r"(?:specimen|sample|piece|point|reading|test|no)\.?\s*\d+"
        columns = [j for j in columns if not re.fullmatch(singles, header[j].strip(), re.I)]
        columns = [
            j
            for j in columns
            if not _LIMIT_WORD.search(header[j]) or _RESULT_WORD.search(header[j])
        ]
        results = [j for j in columns if _RESULT_WORD.search(header[j])]
        if results and all(re.search(r"\b(?:mean|average)\b", header[j], re.I) for j in results):
            results = columns  # "Annual average | This lot": the mean may not be the lot's result
        columns = results or columns
    single = r"\s*\d[\d.,]*(?:\s*E\s*[-+]?\d+)?\s*[^\d\s]{0,8}\s*"
    numbers = {row.cells[j].strip() for j in columns if re.fullmatch(single, row.cells[j])}
    return [] if len(numbers) > 1 else columns


def _next_name(row: Row, col: int, c: CtqSpec, matcher: _Matcher) -> int:
    """Column of the next cell that is the name of another characteristic."""
    if col + 1 < len(row.cells) and row.cells[col + 1].strip() in ("", "-", "—"):
        for j in range(col + 2, len(row.cells)):  # own value empty: any word starts a new item
            if re.match(r"[A-Z][a-z]{3,}[^\d]*$", row.cells[j]):
                return j
    for j in range(col + 2, len(row.cells)):
        hit = matcher.find(row.cells[j], prefix_only=True)
        if hit is not None and hit[0] is not c:
            return j
    return len(row.cells)


def _items(text: str, *, keys: bool = False) -> list[str]:
    """Split "(3) A ... (4) B ..." items that a PDF text run glued together."""
    parts = [q for p in _BULLET.split(text) for q in _ITEM_SPLIT.split(p)]
    if keys:
        parts = [k for p in parts for k in _KEY_SPLIT.split(p)]
    return [p.strip() for p in parts if p.strip()]


def _leader_items(text: str) -> list[str]:
    """Split "A .... 1 [x] B .... 2", two dot-leader lines the PDF text run glued together."""
    return re.split(r"(?<=\])\s+(?=[^\[\]]*\.{3,})", text)


_CLAUSE_END = re.compile(
    r"(?<!\bNo)(?<!\bapprox)(?<![\d.…])\.\s+(?=[A-Z])"
    r"|(?<![.…])\.\s+(?=[A-Z][^.:;\[\]]{1,50}:\s)"  # after a number: "117. Wear loss: ..."
    r"|;\s+|,?\s+and\s+(?=(?:a|an|the|its)\s)"
    r"|,\s+(?=(?:a|an|the|its)\s(?!(?:[a-z]+\s)?(?:value|limit|requirement)\b))"
    r"|,\s+(?=(?:while|whereas|but|and\s+for)\s)"  # one characteristic per clause
)
_OPEN_END = re.compile(  # a limit whose number, or a number whose unit, is on the next line
    r"(?:\b(?:max|min|typ|approx)\.|\b(?:than|above|below|least|most|between|and|to|of)|:|[±≥≤<>]"
    r"|:\s*[≥≤<>±]?\s*\d[\d.,]*)$",
    re.I,
)
_ITEM_START = re.compile(
    r"^(?:\(\d+\)\s|(?:Requirement|Condition|Method|Limit)\s*:|[A-Z]?\d+(?:\.\d+)*[.)]?\s+[A-Z\u4e00-\u9fff]|[a-z][.)]\s|[-•*]\s)"
)


def _continues(before: str, line: str) -> bool:
    """``line`` is the wrapped rest of the sentence that ``before`` leaves open."""
    if before.count("(") > before.count(")"):
        return True
    if _OPEN_END.search(before):
        return True
    if _ITEM_START.match(line) or re.search(r"\.{4,}|…", line):
        return False
    if re.search(r"[:,;/±≥≤<>]$", before):
        return True
    if re.search(r"\b(?:is|are|we guarantee)\b", before) and not re.search(r"[.!?。:]$", before):
        return True  # a sentence without its full stop goes on, also before a capital or sign
    if re.search(r"\.\s+[A-Z][A-Za-z ]{2,40}$", before):  # "... 65 N/cm. Heat shrinkage" | "MD:"
        return True
    return not re.search(r"[.!?。]$", before) and bool(re.match(r"[a-z\d(±≥≤<>%°µμΩ]", line))


def _paragraphs(doc: Document) -> list[Row]:
    """Join lines of running text that a narrow column wrapped (0.3.0).

    The joined row keeps the index and position of its first line; the other lines become
    empty, so row numbers stay valid. An OCR layer is left alone: its line order is not safe.
    """
    if doc.ocr_layer:
        return doc.rows
    rows = [
        # A "label ..... value" line is content even where the reader took it for a heading.
        replace(r, kind="text") if r.kind == "heading" and re.search(r"\.{4,}", r.text) else r
        for r in doc.rows
    ]
    head: int | None = None
    for i, row in enumerate(rows):
        if row.kind != "text" or len(row.cells) != 1:
            head = None
            continue
        if head is not None:
            first = rows[head]
            same = first.page == row.page and first.section == row.section
            if same and _continues(first.cells[0], row.cells[0]):
                rows[head] = replace(first, cells=[f"{first.cells[0]} {row.cells[0]}"])
                rows[i] = replace(row, cells=[])
                continue
        head = i
    return rows


def _merge_strict(distinct: dict[str, Candidate]) -> None:
    """ "> 31 A" and "not less than 31 A" do not contradict; keep the weaker, inclusive one."""
    by_limit: dict[tuple[str, Decimal | None, Decimal | None], str] = {}
    for key, x in list(distinct.items()):
        p = x.parsed
        if p is None or p.comparator not in ("MIN", "MAX"):
            continue
        limit = (p.comparator, p.lower, p.upper)
        if limit not in by_limit:
            by_limit[limit] = key
            continue
        kept = distinct[by_limit[limit]].parsed
        assert kept is not None
        weaker = kept.lower_inclusive and kept.upper_inclusive
        drop = key if weaker else by_limit[limit]
        keep = by_limit[limit] if weaker else key
        distinct[keep].chain += distinct[drop].chain
        by_limit[limit] = keep
        del distinct[drop]


def _value_key(p: Parsed) -> str:
    key = repr(sorted(value_dict(p).items(), key=str))
    return re.sub(r"'unit_written': '[^']*'|'notes': \[[^\]]*\]", "", key)


def _ocr_categorical_ok(value: str, c: CtqSpec, matcher_aliases: set[str]) -> bool:
    """Shape check for a categorical value read from an OCR text layer."""
    for tok in re.split(r"\s*/\s*|,\s*", value):
        if not re.fullmatch(r"[A-Z0-9][A-Za-z0-9.+-]*(?: [A-Za-z0-9.+-]+)?", tok):
            return False
        if not re.search(r"[A-Za-z]", tok) or STANDARD_ID.fullmatch(tok):
            return False
        if skeleton(tok) in matcher_aliases:
            return False
    return True


def _off_scale(p: Parsed, c: CtqSpec) -> bool:
    ref = c.reference
    v = next((x for x in (p.nominal, p.lower, p.upper, p.value) if x is not None), None)
    if ref is None or v is None or ref == 0 or v == 0:
        return False
    ratio = abs(v / ref)
    return ratio > 20 or ratio < Decimal("0.05")


_LABEL_UNIT = re.compile(r"(?:[\u4e00-\u9fff]\s*/|[,(\[])\s*([^\s,()\[\]]+)\s*[)\]]?\s*[:：]?\s*$")  # noqa: RUF001


def _label_has_other_unit(row: Row, c: CtqSpec) -> bool:
    """ "表干时间/h" for an item in minutes: the number is not in the unit of the item (CA-129)."""
    for cell in (*row.cells, *(row.header or ())):
        m = _LABEL_UNIT.search(cell)
        if m is None or m[1].lower() in ("min", "max") or m[1] in UNIT_FORMS.get(c.unit, ()):
            continue
        if m[1] in ALT.get(c.unit, {}) or is_unit(m[1]):
            return True
    return False


def _strip_aliases(text: str, c: CtqSpec) -> str:
    """Drop further labels of the same CTQ ("栅线 Grid design: 16BB", "断后伸长率 A50")."""
    for _ in range(3):
        lead = re.match(r"[\s\-_.:;,/]*", text)  # never into a parenthesis
        body = text[lead.end() :] if lead else text
        if body.startswith("("):  # a condition such as "(nominal thickness: 2.0 mm)"
            return text
        sk = skeleton(body)
        for alias in sorted(c.aliases, key=len, reverse=True):
            a = skeleton(alias)
            if a and (sk == a or sk.startswith(a + " ")):
                text = body[_raw_end(body, len(a)) :]
                break
        else:
            return text
    return text


def _split_parens(text: str) -> tuple[str, str]:
    """Remove balanced parenthesised groups; return (rest, removed text) for context."""
    out: list[str] = []
    removed: list[str] = []
    buf: list[str] = []
    depth = 0
    for ch in text:
        if ch == "(":
            depth += 1
            if depth == 1:
                buf = []
                continue
        elif ch == ")" and depth:
            depth -= 1
            if depth == 0:
                removed.append("".join(buf))
                continue
        (buf if depth else out).append(ch)
    return "".join(out).strip(), "; ".join(removed)


def _strip_number(text: str) -> str:
    # "200 MPa min. - Tensile strength" starts with a value, not with a clause number.
    unit = r"(?:%|°|mm|[µμ]m\b|MPa|N/|ppm|mΩ|months?\b|[VAW]\b)"
    return re.sub(rf"^(?:Clause\s+)?[A-Z]?\d+(?:\.\d+)*\.?\s+(?!{unit})", "", text).strip()


def _selected_option(doc: Document) -> tuple[str, str] | None:
    """The class / grade / type that applies: a purchaser choice, else the stated default."""
    found: tuple[str, str] | None = None
    for row in doc.rows:
        for m in OPTION_DEFAULT.finditer(row.text):
            kind, value = (m.group(1), m.group(2)) if m.group(1) else (m.group(3), m.group(4))
            found = (kind.lower(), value.upper())
            if m.group(3):
                return found
        for cell in row.cells:
            tick = re.match(r"^■\s*(class|grade|type)\s+([A-Z0-9]{1,3})\b", cell, re.I)
            if tick:
                return (tick.group(1).lower(), tick.group(2).upper())
    return found


def _excluded(row: Row, product: str | None, option: tuple[str, str] | None) -> bool:
    """Rows under a heading for another product, or a table for another class / grade."""
    if other_product(row.section, product):
        return True
    labels = [*row.section, row.caption or ""]
    for h in labels:
        first = h.split(" ")[0] if h else ""
        if product and first and PRODUCT_CODE.match(first) and product not in h and len(h) < 60:
            return True
        if option:
            for m in re.finditer(r"\b(class|grade|type|category)\s+([A-Z0-9]{1,3})\b", h, re.I):
                if m.group(1).lower() == option[0] and m.group(2).upper() != option[1]:
                    return True
    return False


def _is_label_tail(tail: str) -> bool:
    return not re.search(r"\d|TBD|TBA|待定|_{3,}|see\s|per\s", tail, re.I)
