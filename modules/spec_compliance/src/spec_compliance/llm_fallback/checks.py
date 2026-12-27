"""Program checks on one answer of the model. All must pass; the first failure is reported.

The quote only *locates* the value. Everything that gives the value its meaning (name, limit,
unit, product, lot, negation) is read from the document row, never from the model's reply.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Any

from spec_compliance.assessment.plausibility import PlausibleRange, from_condition, implausible
from spec_compliance.llm_fallback.request import ItemAnswer, row_id
from spec_compliance.llm_fallback.select import RulesView
from spec_compliance.llm_fallback.spelling import (
    cell_unit,
    joined,
    listed_category,
    one_category,
    reread,
    same_unit,
    title_unit,
    unit_cell,
    without_scale,
)
from spec_compliance.llm_fallback.wording import (
    CATEGORY_CUT,
    CONDITION_BEFORE,
    CONDITION_NUMBER,
    LEFT_CUT,
    LEFT_CUT_NUMBER,
    PARENTHESES,
    RIGHT_CUT,
    TYPICAL,
    WORDS_GUARANTEE,
    WORDS_PARENTHESES,
    WORDS_RESULT,
    negated,
    not_a_promise,
    number_count,
    plain_to,
    unit_forms,
    unknown_word,
    written_units,
)
from spec_compliance.v3.explained import PROMISED, TYPICAL_NOTE, names_a_subject, whole_remark
from spec_compliance.v3.extract import (
    _BOUND,
    _LIMIT_WORD,
    _RESULT_WORD,
    PRODUCT_CODE,
    STANDARD_ID,
    Citation,
    Extraction,
    _anchor,
    _cite,
    _clauses,
    _context,
    _ocr_categorical_ok,
    _strip_number,
    _unit_hint,
    value_dict,
)
from spec_compliance.v3.layouts import _CODE
from spec_compliance.v3.lots import _ids, _norm, lot_columns
from spec_compliance.v3.names import NAME, Names
from spec_compliance.v3.reader import Row, clean
from spec_compliance.v3.register import CtqSpec
from spec_compliance.v3.values import ASKED, UNIT_FORMS, Parsed, is_unit, normalise, parse_value
from spec_compliance.values import normalise_text

MASK = "\x00"  # stands for text that is already explained: the value, the product, the lot
_MAX_QUOTE = 160  # as in the rules' citations
# Columns that say how something was tested, not what it is.
_METHOD_COLUMN = re.compile(
    r"\b(?:method|standard|unit|units|clause|no|frequency|sampling|conditions?)\b|单位|方法|条件",
    re.I,
)
_LIMIT_LABEL = re.compile(r"(?:min|max)(?:imum)?\.?|最小值?|最大值?|下限|上限|[≥≤]", re.I)
_LIMIT_TITLE = re.compile(
    r"\bspecif(?:ied|ications?)\b|\bguarante|\blimits?\b|\brequirements?\b|规格|保证|指标", re.I
)
_OLD_COLUMN = re.compile(r"\b(?:was|old|previous|bidder|offer|class|grade)\b", re.I)
_NUMBERS = re.compile(r"\d+(?:[.,]\d+)*(?:\s*E\s*[-+]?\d+)?")
_COUNTS = {"MIN": (1,), "MAX": (1,), "POINT": (1,), "RANGE": (2,), "NOMINAL_TOL": (2, 3)}


_TYPICAL_PREFIX = re.compile(rf"(?:{TYPICAL.pattern})(?:\s*(?:value|值))?\s*[:\uff1a]?\s*", re.I)

# Doubts about what the text means, not about what it says. A person who sees the quote can settle
# them, so such an answer may be shown with the warning. It never counts without a person.
# The strong ones (ADR-053) were refusals before: a value that stands in a title or in brackets,
# without a unit, or outside the plausible range.
#
# ``AS_WRITTEN``: the text is in the document, but this program cannot make a safe value of it.
# It is shown as text with the reason, and a person types the value. Nothing is filled in.
# Everything else stays a refusal: text that is not in the document, a value of another product or
# lot, a limit offered as a result, a number of a standard.
#
# What the value is worth is a separate question (ADR-049), kept in ``Extraction.authority``:
# GUARANTEED  the model and the wording agree on a promised limit;
# UNDECLARED  the document does not say: a person decides whether the supplier stands by it;
# TYPICAL     the document itself calls it typical, average or a reference value: never evidence.
STRONG = frozenset(
    {
        "IMPLAUSIBLE_VALUE",
        "ROW_IS_A_HEADING",
        "VALUE_CUT",
        "VALUE_IN_PARENTHESES",
        "VALUE_OVERLAPS_NAME",
    }
)
WARNINGS = frozenset(
    {
        "NAME_NOT_FOUND",
        "NAME_OF_OTHER_ITEM",
        "NEGATED",
        "NOT_A_PROMISE",
        "TYPICAL_NOTE",
        "NOT_CALLED_A_RESULT",
        "OTHER_TEST_CONDITION",
        "OTHER_VALUE_FOR_ITEM",
        "PRODUCT_NOT_CERTAIN",
        "READ_AS",
        "ROW_NOT_CERTAIN",
        "SECOND_VALUE",
        "UNKNOWN_WORD",
        "VALUE_FROM_CONDITION",
        "VALUE_REPEATED",
        *STRONG,
    }
)
AS_WRITTEN = frozenset(
    {
        "CATEGORY_NOT_RECOGNISED",
        "COLUMN_NOT_CERTAIN",
        "QUOTE_NOT_UNIQUE",
        "ROW_IS_A_HEADING",
        "SEVERAL_COLUMNS",
        "UNIT_NOT_VALID",
        "UNIT_NOT_WRITTEN",
        "VALUE_CUT",
        "VALUE_HAS_OTHER_TEXT",
        "VALUE_NOT_UNIQUE",
        "VALUE_OVERLAPS_NAME",
        "VALUE_SPANS_CELLS",
        "VALUE_SPANS_SENTENCES",
        "VALUE_UNPARSEABLE",
    }
)


class CheckFailed(Exception):
    """``code`` is stable and machine-readable; ``detail`` helps a person."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code, detail)
        self.code = code
        self.detail = detail


@dataclass(slots=True)
class _Place:
    """The value in its row. ``parts`` are the texts that belong to the statement."""

    row: Row
    cells: list[str]
    header: list[str] | None
    col: int
    start: int  # offsets in cells[col]
    end: int
    value: str
    parts: dict[int, str] = field(default_factory=dict)  # column -> text; value and names masked
    clause: str = ""  # value's cell or sentence, unmasked
    rest: str = ""  # other sentences of the same cell
    warnings: list[tuple[str, str]] = field(default_factory=list)
    authority: str = "GUARANTEED"
    reading: str = ""  # the value with its limit or tolerance, if that stands in another cell

    def warn(self, code: str, detail: str = "") -> None:
        """Note a doubt and go on, so that a later check can still refuse the answer."""
        assert code in WARNINGS, code
        if code not in {c for c, _ in self.warnings}:
            self.warnings.append((code, detail))


def _locate(view: RulesView, ans: ItemAnswer, c: CtqSpec) -> _Place:
    quote, value = clean(ans.quote), clean(ans.value_text)
    if not quote or not value:
        raise CheckFailed("ANSWER_INCOMPLETE")
    row = next((r for r in view.doc.rows if row_id(r) == ans.row_id and any(r.cells)), None)
    if row is None:
        raise CheckFailed("ROW_NOT_FOUND", str(ans.row_id))
    # A title may name the type ("EVA ENCAPSULANT"), but a number in a title is not a statement.
    if (row.is_header or row.kind == "heading") and c.kind != "CATEGORICAL":
        raise CheckFailed("ROW_IS_A_HEADING")
    # A note such as "For <our product> the value is ..." inside another product's part.
    if row.index in view.excluded and not _names_only_our_product(view, row):
        raise CheckFailed("OTHER_PRODUCT_OR_LOT")
    cells = [clean(c) for c in row.cells]
    text = " ".join(c for c in cells if c)
    # One row only. Wrapped lines are already joined in the view by the rules' own test; a quote
    # over any other two rows could tie one item's name to the next item's number.
    at = text.find(quote)
    if at < 0:
        raise CheckFailed("QUOTE_NOT_IN_ROW")
    if text.find(quote, at + 1) >= 0:
        raise CheckFailed("QUOTE_NOT_UNIQUE")
    inside = quote.find(value)
    if inside < 0:
        raise CheckFailed("VALUE_NOT_IN_QUOTE")
    repeated = quote.find(value, inside + 1) >= 0
    if repeated:  # whole values only: the "3" of "13" is not a second one
        whole = rf"(?<![\w.,]){re.escape(value)}(?![\w]|[.,]\d)"
        places = [m.start() for m in re.finditer(whole, quote)]
        if not places:
            raise CheckFailed("VALUE_NOT_UNIQUE")
        inside = places[0]  # the same text everywhere, so the value does not depend on the place
    start = at + inside
    col = offset = -1
    begin = 0
    for i, cell in enumerate(cells):
        if cell and begin <= start and start + len(value) <= begin + len(cell):
            col, offset = i, begin
        begin += len(cell) + 1 if cell else 0
    if col < 0:  # "460 μm": the number in its cell and the unit in the next one
        col, value = _number_and_unit_cell(cells, start, value, c)
        offset = sum(len(x) + 1 for x in cells[:col] if x)
    header = [clean(h) for h in row.header] if row.header else None
    if header is not None and len(header) != len(cells):
        raise CheckFailed("COLUMN_NOT_CERTAIN")
    p = _Place(row, cells, header, col, start - offset, start - offset + len(value), value)
    if row.index in view.excluded | view.ambiguous:
        p.warn("PRODUCT_NOT_CERTAIN")
    if row.is_header:
        p.warn("ROW_IS_A_HEADING")
    if repeated:
        p.warn("VALUE_REPEATED", value)
    _statement(p)
    return p


def _number_and_unit_cell(cells: list[str], start: int, value: str, c: CtqSpec) -> tuple[int, str]:
    begin = 0
    for i, cell in enumerate(cells):
        if cell and begin <= start < begin + len(cell):
            number = cell[start - begin :]
            following = next((x for x in cells[i + 1 :] if x), "")
            known = cell_unit(following, c.unit) or cell_unit(following.rstrip("*†‡ "), c.unit)
            if value == f"{number} {following}" and known:
                return i, number
        begin += len(cell) + 1 if cell else 0
    raise CheckFailed("VALUE_SPANS_CELLS")


def _names_only_our_product(view: RulesView, row: Row) -> bool:
    want = clean(view.product).upper()
    prefix = _CODE.match(want)
    if prefix is None or view.lots is not None:
        return False
    named = {m[0] for m in _CODE.finditer(clean(row.text).upper()) if m[1] == prefix[1]}
    return named == {want}


def _statement(p: _Place) -> None:
    """Split the row into the statement that holds the value and the rest."""
    cell = p.cells[p.col]
    lo, hi = 0, len(cell)
    if len(p.cells) == 1:
        at = 0
        for clause in _clauses(cell):
            lo = cell.index(clause, at)
            hi = at = lo + len(clause)
            if p.end <= hi:
                break
        if not lo <= p.start < p.end <= hi:
            raise CheckFailed("VALUE_SPANS_SENTENCES")
    p.clause = cell[lo:hi]
    p.rest = f"{cell[:lo]} {cell[hi:]}".strip()
    p.start, p.end = p.start - lo, p.end - lo
    for i, c in enumerate(p.cells):
        if i == p.col:
            c = p.clause[: p.start] + MASK * (p.end - p.start) + p.clause[p.end :]
        elif p.header is not None and _METHOD_COLUMN.search(p.header[i]):
            continue
        if c:
            p.parts[i] = c


def _check_cut(names: Names, p: _Place, c: CtqSpec) -> None:
    """The value text must be the whole value: "3.5 %" of "93.5 %" or of "≥ 3.5 %" is not."""
    numeric = c.kind == "NUMERIC"
    if any(s < p.end and p.start < e for s, e, _ in names.find(p.clause)):
        if numeric:
            raise CheckFailed("VALUE_OVERLAPS_NAME")
        p.warn("VALUE_OVERLAPS_NAME")
        return
    text = names.mask(p.clause)[0]  # "A50" and "Tj max" are names, not a number or a limit
    left, right = text[: p.start], text[p.end :]
    starts_with_number = bool(re.match(r"[-+−.\d]", p.value))  # noqa: RUF001
    if (
        (LEFT_CUT.search(left) and not plain_to(left, p.value))
        or (re.search(r"[\w.,/-]$", left) and not _name_before_sign(left, p.value))
        or (starts_with_number and LEFT_CUT_NUMBER.search(left))
    ):
        why = f"before: {left[-20:].strip()}"
        if numeric or re.search(r"[-/,&+\d]\s*$", left) or CATEGORY_CUT.search(right):
            raise CheckFailed("VALUE_CUT", why)
        p.warn("VALUE_CUT", why)  # "光伏POE胶膜": a type between other words
    if c.unit == "min":  # "5...10 min": the unit, not a limit
        right = re.sub(r"^\s*min\b\.?", "", right)
    if RIGHT_CUT.search(right) or (not numeric and CATEGORY_CUT.search(right)):
        raise CheckFailed("VALUE_CUT", f"after: {right[:20].strip()}")
    if numeric and not re.search(r"[≥≤<>±~–]|\b(?:min|max|to)\b", p.value, re.I):  # noqa: RUF001
        for i, cell in enumerate(p.cells):  # a row "min." of a table that also has a row "max."
            if i != p.col and _LIMIT_LABEL.fullmatch(cell):
                raise CheckFailed("VALUE_CUT", f"before: {cell}")
    if any(m.start() < p.end and p.start < m.end() for m in STANDARD_ID.finditer(p.clause)):
        raise CheckFailed("VALUE_IN_STANDARD_ID")
    if CONDITION_BEFORE.search(left):
        p.warn("VALUE_FROM_CONDITION", left[-20:].strip())
    if any(m.start() < p.start and p.end < m.end() for m in PARENTHESES.finditer(p.clause)):
        p.warn("VALUE_IN_PARENTHESES")  # usually a condition or a remark


def _name_before_sign(left: str, value: str) -> bool:
    """Chinese has no spaces: in "双面率≥80%" the name ends where the sign begins."""
    return value[0] in "≥≤<>" and bool(re.search(r"[\u4e00-\u9fff]$", left))


def _titles(view: RulesView, row: Row) -> list[str]:
    """The titles above each cell. A reader may take a section line for the header, so the
    first and the nearest block of rows without any value count as titles too."""
    out = [""] * len(row.cells)
    if row.header and len(row.header) == len(row.cells):
        out = [clean(h) for h in row.header]
    if row.kind not in ("table", "text") or len(row.cells) < 2:
        return out
    blocks: list[list[Row]] = [[]]
    for r in reversed(view.doc.rows[: row.index]):
        if row.kind == "text":  # lines set in columns: the title line has as many cells
            if r.kind != "text" or r.page != row.page:
                break
            if len(r.cells) != len(row.cells):
                continue
        elif r.kind == "table" and r.table != row.table and r.page == row.page:
            continue  # two tables side by side: their rows come in turn
        elif r.table != row.table or len(r.cells) != len(row.cells):
            break
        filled = [x for x in r.cells if x]
        if len(filled) > 1 and (r.is_header or not any(_holds_value(x) for x in filled)):
            blocks[-1].insert(0, r)
        elif blocks[-1]:
            blocks.append([])
    blocks = [b for b in blocks if b]
    for r in [r for b in (blocks[-1:] + blocks[:-1][:1]) for r in b]:
        for i, x in enumerate(r.cells):
            if x and clean(x) not in out[i]:
                out[i] = f"{out[i]} {clean(x)}".strip()
    return out


_VALUE_CELL = re.compile(r"[-+±≥≤<>~\s]*\.?\d")
# "min. 1500", "typ. 45 V": a value that begins with a word, not a title (0.12.1).
_WORDED_VALUE = re.compile(
    r"(?:min(?:imum)?|max(?:imum)?|typ(?:ical)?|nom(?:inal)?|avg|approx|ca|up to|at least|at most)"
    r"\b\.?\s*[≥≤<>±]?\s*\d[\d.,]*(?:\s*\S{1,12})?",
    re.I,
)


def _holds_value(cell: str) -> bool:
    return bool(_VALUE_CELL.match(cell) or _WORDED_VALUE.fullmatch(clean(cell)))


# What a column holds, as opposed to which size or type it is for.
_ROLE_TITLE = re.compile(
    r"\b(?:min|max|typ|avg|spec|std)\b|typical|average|nominal|target|standard|specif|limit"
    r"|guarante|requirement|result|measured|actual|minimum|maximum"
    r"|典型|平均|标准|標準|规格|規格|指标|指標|保证|保證|实测|實測|结果|結果|检测|檢測",
    re.I,
)


_MIN_TITLE = re.compile(r"\bmin(?:imum)?\b|最小|下限", re.I)
_MAX_TITLE = re.compile(r"\bmax(?:imum)?\b|最大|上限", re.I)
_TOLERANCE_TITLE = re.compile(r"\btol(?:erance)?s?\b|公差|允差", re.I)
_BARE = re.compile(r"(\d[\d.,]*)\s*([^\d\s]\S*)?")


def _whole_statement(view: RulesView, names: Names, p: _Place, c: CtqSpec) -> str:
    """The value with the limit or tolerance that the table keeps in another cell, or "".

    "Minimum 2.2 % | Maximum 2.8 %" is one range, "3.5 | 10 %" under "Tolerance" is 3.5 ± 10 %,
    and "Ash content % max. | 0.20" is a maximum."""
    value = joined(p.value)
    own = _BARE.fullmatch(value)
    if own is None or c.unit == "min" or p.value != p.cells[p.col]:
        return ""
    filled = [i for i, x in enumerate(p.cells) if x]
    titles = list(p.header) if p.header is not None else _titles(view, p.row)
    head = [h for h in p.header or [] if h]
    if len(head) == len(filled) and not titles[p.col]:
        # The titles stand one column beside their values, and there is one for each value.
        titles = [""] * len(p.cells)
        for i, h in zip(filled, head, strict=True):
            titles[i] = h
    titles = ["" if re.search(r"\d", t) else t for t in titles]  # "Maximum 3 mm" is a value
    low, high = (
        [i for i, t in enumerate(titles) if this.search(t) and not other.search(t)]
        for this, other in ((_MIN_TITLE, _MAX_TITLE), (_MAX_TITLE, _MIN_TITLE))
    )
    if p.col in (*low, *high) and len(low) < 2 and len(high) < 2:
        if TYPICAL.search(titles[p.col]):
            return ""
        pair = [p.cells[side[0]] if side else "" for side in (low, high)]
        ends = [_BARE.fullmatch(joined(x)) for x in pair]
        if any(x and re.search(r"\d", x) and e is None for x, e in zip(pair, ends, strict=True)):
            return ""
        if ends[0] and ends[1]:
            return f"{ends[0][1]} ~ {ends[1][1]} {ends[1][2] or ends[0][2] or ''}".strip()
        return f"{'min' if p.col in low else 'max'} {value}"
    after = next((i for i in filled if i > p.col), None)
    if after is not None and _TOLERANCE_TITLE.search(titles[after]):
        tolerance = re.fullmatch(r"±?\s*(\d[\d.,]*\s*%?)", p.cells[after])
        if tolerance and not (c.unit == "%" and "%" in tolerance[1]):
            return f"{own[1]} ± {tolerance[1]}"
    limits = set()
    for i, x in enumerate(p.cells):
        masked, ids = names.mask(x)
        ours = not ids or any(c.ctq_id in s for s in ids)  # the label of the row, known or not
        if i < p.col and ours and (m := _NAME_LIMIT.search(masked)):
            limits.add(m[1].lower())
    return f"{limits.pop()} {value}" if len(limits) == 1 else ""


# "Ash content % max.", "Purity, min. (%)": the limit at the end of the item's own cell.
# Not "g/10 min" or "(50 mm / min)", which is a time.
_NAME_LIMIT = re.compile(
    r"(?:^|[\s,%)\]])(?<!\d\s)(?<!/\s)(min|max)(?:imum)?\b\.?[\s,]*(?:[(\[]?%)?[)\]]?\s*$", re.I
)


def _several_columns(view: RulesView, names: Names, p: _Place, c: CtqSpec) -> None:
    """One column for each size or type, and the document does not say which one is ours."""
    if view.lots is not None or (p.header is None and len(p.cells) < 3):
        return
    titles = _titles(view, p.row)
    mine = titles[p.col]
    if names.find(mine) or _norm(view.product) in _norm(mine):
        return
    right = next((i for i, x in enumerate(p.cells) if i > p.col and x), None)
    spans = right is not None and not titles[right] and bool(_VALUE_CELL.match(p.cells[right]))
    if _ROLE_TITLE.search(mine) and not spans:  # "Typical value" over three columns says nothing
        return
    named = [i for i, x in enumerate(p.cells) if any(c.ctq_id in s for s in names.mask(x)[1])]

    def words(title: str) -> set[str]:
        return {w.lower() for w in re.findall(r"[^\W\d_]{3,}|[\u4e00-\u9fff]{2,}", title)}

    def beside(i: int) -> str:
        x = next(iter(p.cells[i + 1 : i + 2]), "")
        return "" if _VALUE_CELL.match(x) else x

    def shape(text: str) -> str:
        return re.sub(r"[\d.,\s]+", "0", text).strip("0")

    def number(text: str) -> list[Decimal]:  # "0" and "0.0" are the same value
        return [Decimal(n.replace(",", ".")) for n in re.findall(r"\d+(?:[.,]\d+)?", text)]

    for i, x in enumerate(p.cells):
        clause = i == 0 and re.fullmatch(r"\d+(?:\.\d+)*\.?", x) and p.col > 0
        if i == p.col or clause or i <= min(named, default=-1) or not _VALUE_CELL.match(x):
            continue
        if _METHOD_COLUMN.search(titles[i]) or _ROLE_TITLE.search(titles[i]):
            continue
        units = [
            {u for w in t.split() if (u := _unit_of(w.strip("()[],;:"), c.unit))}
            for t in (mine, titles[i])
        ]
        if units[0] != units[1]:
            continue  # the same value in two units
        if beside(i) and beside(p.col) and beside(i) != beside(p.col):
            continue  # "610 | ksi | 4200 | MPa"
        if not named and words(mine) and words(titles[i]) and words(mine) != words(titles[i]):
            continue  # each column is another property
        if shape(x) == shape(p.cells[p.col]) and number(x) != number(p.cells[p.col]):
            raise CheckFailed("SEVERAL_COLUMNS", f"{p.cells[p.col]} | {x}")


def _specified(view: RulesView, p: _Place, ans: ItemAnswer) -> ItemAnswer | None:
    """The same row read in its specification column, if the model took the typical one."""
    titles = _titles(view, p.row)
    if not TYPICAL.search(titles[p.col]):
        return None
    limits = [
        i
        for i, t in enumerate(titles)
        if _LIMIT_TITLE.search(t) and not TYPICAL.search(t) and re.search(r"\d", p.cells[i])
    ]
    if len(limits) != 1:
        return None
    text = " ".join(x for x in p.cells if x)
    said = {"value_text": p.cells[limits[0]], "quote": text, "role": "GUARANTEE"}
    return ans.model_copy(update=said)


def _unit_of(text: str, unit: str) -> str:
    """The item's unit if ``text`` is nothing but it, "?" if it is another unit, else ""."""
    text = text.rstrip("*†‡ ")
    return same_unit(text, unit) or ("?" if is_unit(text) else "")


_TWO = re.compile(r"^([^()]*[^()\s])\s*\(([^()]+)\)$")


def _two_units(p: _Place, text: str, unit: str) -> str:
    """ "6 (1.05)" beside "lb/in (N/mm)": the number that belongs to the item's unit."""
    value = _TWO.match(text)
    if value is None or not re.match(r"[-+≥≤<>\s]*\d", value[2]):
        return ""
    after = p.clause[p.end :].strip()
    for x in (after, *(x for i, x in enumerate(p.cells) if i != p.col)):
        if m := _TWO.match(x):
            units = [_unit_of(m[1], unit), _unit_of(m[2], unit)]
            own = [i for i, u in enumerate(units) if u in UNIT_FORMS.get(unit, ())]
            own = own or [i for i, u in enumerate(units) if u and u != "?"]
            if all(units) and own:
                return f"{value[own[0] + 1]} {units[own[0]]}"
    return ""


_LIMIT_IN_TITLE = re.compile(r"(?<=\S)[\s,]+(?:min|max)(?:imum)?\.?$", re.I)


def _in_title(text: str, unit: str) -> str:
    """The unit in brackets or at the end of a title: "Oil absorption (g/100g):", "Yield, ksi",
    "Ash content % max."."""
    if unit != "min":
        text = re.sub(r"[\s,]*\b(?:min|max)(?:imum)?\b\.?\s*$", "", text, flags=re.I)
    text = text.rstrip(" ,")
    found = set()
    for m in re.finditer(
        r"[(\[]((?:[^()\[\]]|\([^()]*\))+)[)\]]|(?:[,\s]|[\u4e00-\u9fff]/)([^\s,()]+)\s*:?\s*$",
        text,
    ):
        part = (m[1] or m[2]).strip(" :")
        if unit != "min":
            part = _LIMIT_IN_TITLE.sub("", part)  # "Ash (% max.)"
        found |= {_unit_of(part, unit)} - {""}
    if (two := _TWO.match(text)) and _unit_of(two[1], unit):
        return "?"  # "lb/in (N/mm)": two units for two numbers
    return found.pop() if len(found) == 1 else "?" if found else ""


def _near_unit(view: RulesView, names: Names, p: _Place, c: CtqSpec) -> tuple[str, str]:
    """(the item's unit written near the number, the limit word of its column title).

    The nearest place that names any unit decides; another unit there means no unit here."""
    if c.unit == "1":
        return "", ""
    forms = "|".join(re.escape(f) for f in sorted(unit_forms(c.unit), key=len, reverse=True))
    after = p.clause[p.end :]
    if m := re.match(rf"\s*(?:wt\.?\s*)?({forms})(?![\w/·²³])", after):
        return m[1], ""
    if (word := after.split()[:1]) and is_unit(word[0].strip("()[],;")):
        return "", ""
    others = [x for i, x in enumerate(p.cells) if x and i != p.col]
    cells = {cell_unit(x, c.unit) or _unit_of(x, c.unit) for x in others} - {""}
    if cells:
        return (cells.pop().replace("?", "") if len(cells) == 1 else ""), ""
    names_only = [x for x in others if not _VALUE_CELL.match(x)]  # "605 °C" is another value
    labels = {_in_title(x, c.unit) for x in (*names_only, p.clause[: p.start])} - {""}
    if labels:
        return (labels.pop().replace("?", "") if len(labels) == 1 else ""), ""
    title = _titles(view, p.row)[p.col]
    words = {w.strip("()[],;:") for w in title.split()} - {"min", "Min", "MIN", "in"}
    found = {_unit_of(w, c.unit) for w in words} - {""}
    if not found and re.search(r"[%/]", title):
        # "Hydrolysable chlorinewt%≤": the unit stuck to the name. "mg/eq" is not "g/eq".
        stuck = re.search(rf"(?<![kKmMµμnGc/])({forms})\s*[≤≥]?\s*$", title)
        found = {stuck[1]} if stuck and re.search(r"[%/]", stuck[1]) else set()
    if found:
        limit = re.findall(r"\b(min|max)(?:imum)?\b|([≤≥])(?!\s*\d)", title, re.I)
        one = found.pop() if len(found) == 1 else "?"
        return one.replace("?", ""), "".join(limit[0]).lower() if len(limit) == 1 else ""
    # A table torn apart: "ASTM D792 | kg/m3" on the line before "Density | 1200".
    before = next((r for r in reversed(view.doc.rows[: p.row.index]) if any(r.cells)), None)
    if before is not None and before.page == p.row.page and not names.find(clean(before.text)):
        cells_before = [clean(x) for x in before.cells if x]
        rest = [x for x in cells_before if not same_unit(x, c.unit)]
        if len(rest) == len(cells_before) - 1 and all(STANDARD_ID.match(x) for x in rest):
            return next(u for x in cells_before if (u := same_unit(x, c.unit))), ""
    return "", ""


def _parse(
    view: RulesView,
    names: Names,
    p: _Place,
    c: CtqSpec,
    forms: Mapping[str, re.Pattern[str]],
    listed: Mapping[str, tuple[str, ...]],
) -> Parsed:
    if c.ctq_id in listed:
        one = listed_category(p.value, listed[c.ctq_id])
        if one is None:
            raise CheckFailed("CATEGORY_NOT_RECOGNISED", p.value)
        p.warn("READ_AS", one)  # only accepted values are known, so a person always confirms
        return Parsed("CATEGORICAL", allowed=(one,))
    if c.kind == "CATEGORICAL":
        value, form = p.value, forms.get(c.ctq_id)
        parsed, why = parse_value(value, c.unit, c.comparator)
        plain = form is not None and form.fullmatch(normalise_text(value))
        if parsed is None or parsed.allowed != (value,) or not plain:
            known = one_category(value, form) if form is not None else None
            second = parse_value(known, c.unit, c.comparator)[0] if known else None
            if known is None or second is None or second.allowed != (known,):
                if parsed is not None and parsed.allowed == (value,):
                    raise CheckFailed("CATEGORY_NOT_RECOGNISED", value)
                raise CheckFailed("VALUE_UNPARSEABLE", why)
            parsed = second
            value = known
            p.warn("READ_AS", value)
        # "is EPE", or a word an OCR layer misread
        if form is None or not form.fullmatch(normalise_text(value)):
            raise CheckFailed("CATEGORY_NOT_RECOGNISED", value)
        if view.doc.ocr_layer and not _ocr_categorical_ok(value, c, set(view.alias_skeletons)):
            raise CheckFailed("VALUE_UNPARSEABLE", "OCR_CATEGORY_SHAPE")
        return parsed
    hint = clean(_unit_hint(p.row, p.col))
    text = p.reading or p.value
    if p.reading:
        p.warn("READ_AS", p.reading)
    if (bare := without_scale(text, c)) != text:
        p.warn("READ_AS", text)
        text = bare
    if view.genre != "COA_OR_CERT" and (m := _TYPICAL_PREFIX.match(text)):
        # "typically 94.6 %": the model quoted the word with the number. It decides the worth.
        p.authority, text = "TYPICAL", text[m.end() :]
    try:
        parsed = _number(view, text, hint, c)
        if clean(parsed.unit_written or "") in {clean(f) for f in ASKED.get(c.unit, ())}:
            p.warn("READ_AS", text if written_units(text, c.unit)[0] else f"{text} {hint}")
        return parsed
    except CheckFailed as first:
        both = _two_units(p, text, c.unit)
        again = reread(both or text, c, decimal_comma=view.decimal_comma)
        if hint:
            unit = cell_unit(hint, c.unit) or hint
        else:
            unit = unit_cell(p.row, c.unit) or title_unit(view.doc.rows, p.row, p.col, c.unit)
            if not unit and not written_units(again, c.unit)[0]:
                unit, limit = _near_unit(view, names, p, c)
                if limit and re.fullmatch(r"\d[\d.,]*", again):
                    again = f"{limit} {again}"
        if (again, unit) == (text, hint):
            raise
        try:
            parsed = _number(view, again, unit, c)
        except CheckFailed:
            # The first reason: it speaks of the text as written. A missing unit is never filled
            # in: "0.1" of a column in wt% is not 0.1 ppm, and it looks normal (CA-128).
            raise first from None
        p.warn("READ_AS", again if written_units(again, c.unit)[0] else f"{again} {unit}")
        return parsed


# "1013 Ω·cm" is 10¹³ with its raised figure on the line. As a number it would look normal.
_LOST_POWER = re.compile(r"[≥≤<>\s]*10(?:[5-9]|1\d)(?![\d.,])")


def _number(view: RulesView, text: str, hint: str, c: CtqSpec) -> Parsed:
    """The number, its limits and its unit, all as written."""
    if c.unit in ("ohm*cm", "Mohm") and _LOST_POWER.match(text):
        raise CheckFailed("VALUE_UNPARSEABLE", "the power of ten may be lost")
    units, other = written_units(text, c.unit)
    if other:
        raise CheckFailed("VALUE_HAS_OTHER_TEXT", other)
    if c.unit == "1":
        if hint not in ("", "-", "1", *unit_forms("1")):
            raise CheckFailed("UNIT_NOT_VALID", hint)
    elif len(units | ({hint} if hint else set())) != 1:
        raise CheckFailed("UNIT_NOT_WRITTEN" if not units and not hint else "UNIT_NOT_VALID", hint)
    elif hint and hint not in unit_forms(c.unit):
        raise CheckFailed("UNIT_NOT_VALID", hint)
    parsed, why = parse_value(
        text,
        c.unit,
        c.comparator,
        decimal_comma=view.decimal_comma,
        unit_hint=hint or None,
        asked=True,
    )
    if parsed is None:
        raise CheckFailed("VALUE_UNPARSEABLE", why)
    if number_count(text, view.decimal_comma, c.unit) not in _COUNTS.get(parsed.comparator, ()):
        raise CheckFailed("VALUE_UNPARSEABLE", f"numbers do not fit {parsed.comparator}")
    return parsed


def _check_name(view: RulesView, names: Names, p: _Place, c: CtqSpec) -> Row | None:
    """The document must name the item, and only this item, for this value.

    Returns the preceding name line if the name stands there. Masks names in ``p.parts``.
    """
    found: set[frozenset[str]] = set()
    for i, part in p.parts.items():
        p.parts[i], ids = names.mask(part)
        found |= ids
    _only(p, found, c)
    head: set[frozenset[str]] = set()
    if p.header is not None:
        _, head = names.mask(p.header[p.col])
        _only(p, head, c)
    if found:
        return None
    if head:
        _check_column(view, p)
        return None
    before = next((r for r in reversed(view.doc.rows[: p.row.index]) if any(r.cells)), None)
    if (
        before is None
        or len(p.cells) != 1
        or len(before.cells) != 1
        or before.kind not in ("text", "heading")
        or before.index in view.excluded | view.ambiguous
        or before.page != p.row.page
    ):
        p.warn("NAME_NOT_FOUND")
        return None
    line, ids = names.mask(_strip_number(clean(before.cells[0])))
    _only(p, ids, c)
    if not ids or re.search(r"\w", line):  # the line must hold the name and nothing else
        p.warn("NAME_NOT_FOUND")
        return None
    if p.rest:
        p.warn("NAME_NOT_FOUND", "not the first sentence after the name line")
    return before


def _only(p: _Place, found: set[frozenset[str]], c: CtqSpec) -> None:
    others = sorted({i for ids in found for i in ids} - {c.ctq_id})
    if others:
        p.warn("NAME_OF_OTHER_ITEM", ", ".join(others))


def _check_column(view: RulesView, p: _Place) -> None:
    """The item is a column. The row label must not leave open which row counts."""

    def of_target(cells: list[str]) -> bool:
        lot = view.lots.selected if view.lots else None
        text = _norm(" ".join(cells))
        return _norm(view.product) in text or (lot is not None and _norm(lot) in text)

    mine = of_target(p.cells)
    label = _mask_known(view, p.cells[0])
    if p.col and re.search(r"\d", label):
        p.warn("ROW_NOT_CERTAIN", p.cells[0])
    p.parts = {i: t for i, t in p.parts.items() if i in (0, p.col) or not re.search(r"\d", t)}
    for r in view.doc.rows:
        if r.table != p.row.table or r.index in view.excluded or r.is_header or r is p.row:
            continue
        cells = [clean(x) for x in r.cells]
        same = len(cells) == len(p.cells) and cells[p.col] != p.cells[p.col]
        if same and re.search(r"\w", cells[p.col]) and (not mine or of_target(cells)):
            p.warn("OTHER_VALUE_FOR_ITEM", f"{row_id(r)}: {cells[p.col]}")


def _mask_known(view: RulesView, text: str) -> str:
    """Hide the target product and the delivered lot: they are allowed anywhere."""
    known = [view.product, view.lots.selected if view.lots else None]
    for k in known:
        if k:
            text = re.sub(
                rf"(?<![\w-]){re.escape(clean(k))}(?![\w-])",
                lambda m: MASK * len(m[0]),
                text,
                flags=re.I,
            )
    return text


_ASTM_NUMBER = re.compile(r"[A-G]-?\d{2,4}(?:[-/]\d{2,4})?[a-z]?", re.I)
_OTHER_METHOD = re.compile(r"(?:IPC|J-?STD|MIL-STD)\b.*\d", re.I)


_METHOD_TITLE = re.compile(r"\D*(?:\b(?:method|standard|norm|ASTM)s?\b|方法|标准|標準)\D*", re.I)


def _is_method(view: RulesView, text: str, title: str) -> bool:
    """A standard or test method, not a product: "ASTM D1512", or "D1512" under "Test method".

    A bare number counts only if the document names ASTM and has a second one of its kind, and
    never if our own product is named in the same way."""
    if STANDARD_ID.match(text) or _OTHER_METHOD.match(text):
        return True
    ours = _CODE.match(clean(view.product).upper())
    if (
        not _ASTM_NUMBER.fullmatch(text)
        or not _METHOD_TITLE.fullmatch(title)
        or (ours and ours[1] == text[0].upper())
    ):
        return False
    cells = {clean(x) for r in view.doc.rows for x in r.cells}
    alike = {x for x in cells if x[:1] == text[0] and _ASTM_NUMBER.fullmatch(x)}
    return len(alike) > 1 and any(re.search(r"\bASTM\b", x) for x in cells)


def _check_owner(view: RulesView, names: Names, p: _Place, name_row: Row | None) -> None:
    """No other product or lot may be named next to the value."""
    texts = [*p.cells, p.header[p.col] if p.header else "", name_row.text if name_row else ""]
    titles = [*_titles(view, p.row), ""]
    texts.insert(-2, titles[p.col])  # a title line that the reader did not mark
    want = clean(view.product).upper()
    prefix = _CODE.match(want)
    for text in texts:
        for m in _CODE.finditer(clean(text).upper()):
            if prefix is not None and m[1] == prefix[1] and m[0] != want:
                raise CheckFailed("OTHER_PRODUCT_OR_LOT", m[0])
        if view.lots is not None and view.lots.selected is not None:
            known = {_norm(x) for x in view.lots.ids} - {_norm(view.lots.selected)}
            if other := [x for x in _ids(clean(text)) if _norm(x) in known]:
                raise CheckFailed("OTHER_PRODUCT_OR_LOT", other[0])
    for i, cell in enumerate([*p.cells, texts[-2]]):
        left = names.mask(_mask_known(view, cell))[0]
        code = left.strip()
        if i != p.col and PRODUCT_CODE.match(code) and not _is_method(view, code, titles[i]):
            raise CheckFailed("OTHER_PRODUCT_OR_LOT", cell)
    if view.lots is not None:
        is_lot_table, selected = lot_columns(view.lots, p.row)
        if is_lot_table and p.col not in selected:
            raise CheckFailed("OTHER_PRODUCT_OR_LOT", "column of another lot")


def _check_wording(
    view: RulesView, names: Names, p: _Place, c: CtqSpec, name_row: Row | None
) -> None:
    """Negations, reservations and unknown words anywhere near the value."""
    row_text = " ".join(names.mask(x)[0] for x in p.cells)  # "IF(AV)" is not an "if"
    head = p.header[p.col] if p.header else ""
    if negated(row_text, view.decimal_comma):
        p.warn("NEGATED")
    around = [row_text, head, *p.row.section, p.row.caption or ""]
    for r in _neighbours(view, p.row):
        text = clean(r.text)
        # A remark on the value ("This is not guaranteed."), not the next item.
        if r is not name_row and not re.search(r"\d", text) and not names.find(text):
            if negated(text, view.decimal_comma):
                p.warn("NEGATED", f"{row_id(r)}: {text[:60]}")
            around.append(text)
    for text in around:
        if why := not_a_promise(text):
            p.warn("NOT_A_PROMISE", why)
    for text in [*p.parts.values(), names.mask(head)[0], *p.row.section, p.row.caption or ""]:
        for m in TYPICAL.finditer(text):
            if view.genre == "COA_OR_CERT":
                raise CheckFailed("TYPICAL_VALUE", m[0])
            if m[0].lower() != "nominal":
                p.authority = "TYPICAL"
            elif p.authority != "TYPICAL":
                p.authority = "UNDECLARED"
    result = view.genre == "COA_OR_CERT"
    words = WORDS_RESULT if result else WORDS_GUARANTEE
    words |= {w.lower() for w in re.findall(r"[^\W\d_]+", view.family.label)}
    for text in [*p.parts.values(), names.mask(_mask_known(view, head))[0]]:
        text = STANDARD_ID.sub(" ", _mask_known(view, text))
        text = normalise(text, view.decimal_comma)  # "not less than 91" becomes a sign
        text = written_units(CONDITION_NUMBER.sub(" ", text), c.unit, keep=True)[1]
        for m in PARENTHESES.finditer(text):
            if bad := unknown_word(m[0], words | WORDS_PARENTHESES, result):
                p.warn("UNKNOWN_WORD", bad)
        if bad := unknown_word(PARENTHESES.sub(" ", _BOUND.sub(" ", text)), words, result):
            p.warn("UNKNOWN_WORD", bad)


def _check_notes(view: RulesView, p: _Place, c: CtqSpec) -> None:
    """A remark elsewhere may say that the values of the document are only typical ones."""
    for r in view.doc.rows:
        text = clean(" ".join(r.cells))
        if r is p.row or r.index in view.excluded or not TYPICAL_NOTE.search(text):
            continue
        about_all = (
            c.kind == "NUMERIC"
            and whole_remark(r, TYPICAL_NOTE)
            and not names_a_subject(r, TYPICAL_NOTE)
        )
        if p.authority == "UNDECLARED" or (about_all and not PROMISED.search(p.row.text)):
            p.authority = "TYPICAL"  # also a limit: "≥ 91 %" of a sheet of typical values
        elif p.authority == "GUARANTEED":  # its own words promise it; the remark is a doubt
            p.warn("TYPICAL_NOTE", f"{row_id(r)}: {text[:100]}")
        return


def _neighbours(view: RulesView, row: Row) -> list[Row]:
    rows = [r for r in view.doc.rows if any(r.cells)]
    at = next(i for i, r in enumerate(rows) if r is row)
    near = [rows[i] for i in (at - 1, at + 1) if 0 <= i < len(rows)]
    return [r for r in near if r.kind == "text" and r.section == row.section]


def _check_guarantee(view: RulesView, p: _Place, c: CtqSpec, parsed: Parsed) -> None:
    """A promised limit: no measured value, no second value next to it."""
    if parsed.comparator in ("TOL_ONLY", "TEXT"):
        raise CheckFailed("NOT_A_LIMIT", parsed.comparator)
    if (
        parsed.comparator == "POINT" and p.authority != "TYPICAL"
    ):  # a bare number does not say what it promises
        p.authority = "UNDECLARED"
    head = p.header[p.col] if p.header else ""
    if _METHOD_COLUMN.search(head):
        p.warn("VALUE_FROM_CONDITION", head)
    if _OLD_COLUMN.search(head):
        p.warn("NOT_A_PROMISE", head)
    for text in (head, *p.parts.values()):
        plain = re.sub(
            r"\b(?:tested|measured)\s+(?:per|acc|in accordance)\b", " ", text, flags=re.I
        )
        if m := _RESULT_WORD.search(plain):
            p.warn("NOT_A_PROMISE", m[0].strip())
    for i, text in p.parts.items():
        text = _strip_number(STANDARD_ID.sub(" ", _mask_known(view, text)))
        if _BOUND.search(text):
            p.warn("SECOND_VALUE", _shown(text))
        if i == 0 and re.fullmatch(r"\d+(?:\.\d+)*", text):
            continue  # a clause number in its own cell
        text = PARENTHESES.sub(" ", _conditions_removed(text, c))
        if re.search(r"\d", text) and (i == p.col or p.header is None or NAME in text):
            p.warn("SECOND_VALUE", _shown(text))


def _shown(text: str) -> str:
    return re.sub(r"[\x00\x01]+", "…", text).strip()[:60]


def _conditions_removed(text: str, c: CtqSpec) -> str:
    return CONDITION_NUMBER.sub(
        lambda m: m[0] if m["degc"] and c.unit == "degC" else " " * len(m[0]), text
    )


def _marks(text: str, start: int, end: int) -> set[str]:
    """What the words next to a number call it: a RESULT, a LIMIT, both or nothing."""
    left = re.split(r"[,;|()\[\]\d\x00]", text[:start])[-1]
    right = re.split(r"[,;|()\[\]\d\x00]", text[end:], maxsplit=1)[0]
    if re.match(r"[\d\x00]", text[end + len(right) :]):
        right = ""  # "found 94.1 % specified 91.5 %": the word belongs to the next number
    near = f"{left} | {right}"
    marks = {"RESULT"} if _RESULT_WORD.search(near) else set()
    if _LIMIT_WORD.search(near) or _BOUND.search(near):
        marks.add("LIMIT")
    return marks


def _check_result(view: RulesView, p: _Place, c: CtqSpec, parsed: Parsed) -> None:
    """A measured result: one value that the certificate calls a result and never a limit."""
    if c.kind == "NUMERIC" and parsed.comparator != "POINT":
        raise CheckFailed("LIMIT_IS_NOT_A_RESULT", parsed.comparator)
    around = [*p.row.section, p.row.caption or ""]
    around += [t for r in _neighbours(view, p.row) if not re.search(r"\d", t := clean(r.text))]
    for text in around:
        if _LIMIT_WORD.search(text) and not _RESULT_WORD.search(text):
            raise CheckFailed("LIMIT_IS_NOT_A_RESULT", text[:60])
    result_column = False
    if p.header is not None:
        head = p.header[p.col]
        if _METHOD_COLUMN.search(head):
            p.warn("VALUE_FROM_CONDITION", head)
        if _LIMIT_WORD.search(head):
            raise CheckFailed("LIMIT_IS_NOT_A_RESULT", head)
        of_lot = view.lots is not None and lot_columns(view.lots, p.row)[0]
        result_column = of_lot or bool(_RESULT_WORD.search(head))
        for i, h in enumerate(p.header):
            rival = i != p.col and _RESULT_WORD.search(h) and not _LIMIT_WORD.search(h)
            if rival and re.search(r"\d", p.cells[i]) and p.cells[i] != p.cells[p.col]:
                p.warn("SECOND_VALUE", f"{h}: {p.cells[i]}")
    # In a result column the other columns do not matter, except the item's name. Elsewhere
    # nothing but the words in the row says which number is the result.
    columns = [
        i for i, t in sorted(p.parts.items()) if i == p.col or not result_column or NAME in t
    ]
    text = " | ".join(p.parts[i] for i in columns)
    at = p.start + sum(len(p.parts[i]) + 3 for i in columns if i < p.col)
    text = _conditions_removed(STANDARD_ID.sub(lambda m: " " * len(m[0]), text), c)
    text = re.sub(
        r"^(?:Clause\s+)?[A-Z]?\d+(?:\.\d+)*[.)]?[\s|]+(?=[\x00\x01])",
        lambda m: " " * len(m[0]),
        text,
    )
    own = _marks(text, at, at + len(p.value))
    others = [_marks(text, m.start(), m.end()) for m in _NUMBERS.finditer(_mask_known(view, text))]
    if "LIMIT" in own:
        raise CheckFailed("LIMIT_IS_NOT_A_RESULT", _shown(text))
    if any(o != {"LIMIT"} for o in others):
        p.warn("SECOND_VALUE", _shown(text))
    if _LIMIT_WORD.search(text) and own != {"RESULT"}:
        raise CheckFailed("LIMIT_IS_NOT_A_RESULT", _shown(text))
    lot_row = view.lots is not None and p.row.table in view.lots.lot_tables
    if not (result_column or lot_row or any(_RESULT_WORD.search(t) for t in (text, *around))):
        p.warn("NOT_CALLED_A_RESULT")


# "(1.8 MPa)", "@ 23 °C", "(10 N)": a number with a unit, in brackets or after "at".
_TEST_CONDITION = re.compile(
    r"(?:[(@]|\bat\b)\s*[+-]?(\d[\d.,]*\s*(?:°C|K|k?N|[MG]?Pa|kgf?|mm(?:/min)?|h|min|[kMG]?Hz|%))",
)


def _conditions(cells: Sequence[str]) -> list[str]:
    """The test conditions written in a row, for a comparison with another row of the item."""
    text = " ".join(clean(x) for x in cells)
    return sorted({re.sub(r"\s+", " ", m) for m in _TEST_CONDITION.findall(text)})


def _check_elsewhere(view: RulesView, names: Names, p: _Place, c: CtqSpec) -> None:
    """The document must not give another number for the item: the model would hide it."""
    if c.kind != "NUMERIC":
        return
    mine = _numbers(p.value)
    unit = "|".join(re.escape(f) for f in unit_forms(c.unit)) if c.unit != "1" else ""
    pattern = re.compile(rf"({_NUMBERS.pattern})[\s|]*(?:{unit})")  # the unit may have its cell
    texts = [(p.row, p.rest)]
    texts += [
        (r, " | ".join(clean(x) for x in r.cells))
        for r in view.doc.rows
        if r is not p.row and r.index not in view.excluded and not r.is_header
    ]
    for r, text in texts:
        masked, ids = names.mask(text)
        named = any(c.ctq_id in i for i in ids)
        if r is not p.row and (named or _torn_name(r, c)):
            _other_statement(names, p, r, c)
        if not named:
            continue
        masked = _conditions_removed(STANDARD_ID.sub(" ", _mask_known(view, masked)), c)
        for m in pattern.finditer(_strip_number(masked)):
            limit = "LIMIT" in _marks(_strip_number(masked), m.start(), m.end())
            if not _numbers(m[1]) <= mine and not (view.genre == "COA_OR_CERT" and limit):
                _warn_of_other(p, r, m[0].replace(" |", "").strip())


def _warn_of_other(p: _Place, r: Row, other: str) -> None:
    here, there = (
        _conditions(x) for x in ([x for i, x in enumerate(p.cells) if i != p.col], r.cells)
    )
    if r is not p.row and here and there and here != there:
        said = f"{', '.join(here)}; {row_id(r)}: {other} at {', '.join(there)}"
        p.warn("OTHER_TEST_CONDITION", said)
    else:
        p.warn("OTHER_VALUE_FOR_ITEM", f"{row_id(r)}: {other}")


def _torn_name(r: Row, c: CtqSpec) -> bool:
    """The label of the row is a name of the item with a gap in a word or a condition stuck to
    it: "Thermal C onductivity", "Dielectric constant@1GHz". Enough for a warning, not to read."""
    label = re.sub(r"\s+", "", next((clean(x) for x in r.cells if x), "")).lower()
    for name in (c.name, *c.aliases):
        squeezed = re.sub(r"\s+", "", clean(name)).lower()
        if len(squeezed) >= 8 and re.match(rf"{re.escape(squeezed)}(?![^\W\d_])", label):
            return True
    return False


def _numbers(text: str) -> set[str]:
    """Without trailing zeros and with one decimal sign: only to compare two statements."""
    found = (n.replace(",", ".") for n in _NUMBERS.findall(joined(text)))
    return {n.rstrip("0").rstrip(".") if "." in n else n for n in found}


def _other_statement(names: Names, p: _Place, r: Row, c: CtqSpec) -> None:
    """Warn if a value cell of the row says something else than ours: "12 %" for "4 - 12 %",
    or a number whose unit stands behind another cell."""
    cells = [clean(x) for x in r.cells]
    mine = _numbers(p.value)
    unit_beside = c.unit == "1" or any(cell_unit(x, c.unit) for x in cells)
    for x in cells[1:]:
        if not _VALUE_CELL.match(x) or STANDARD_ID.match(x) or names.mask(x)[1]:
            continue
        units, rest = written_units(joined(x), c.unit)
        said = _numbers(x)
        if said and said != mine and not rest and (units or unit_beside):
            _warn_of_other(p, r, x)


def as_written(view: RulesView, names: Names, c: CtqSpec, ans: ItemAnswer) -> dict[str, Any]:
    """Where the quoted text stands, for an answer that failed one of ``AS_WRITTEN``.

    The checks behind the failed one did not run, so product and lot are looked at here. Without
    a certain column every title counts. Raises ``CheckFailed`` if the text may not be shown."""
    row = next(r for r in view.doc.rows if row_id(r) == ans.row_id and any(r.cells))
    cells = [clean(x) for x in row.cells]
    quote, value = clean(ans.quote), clean(ans.value_text)
    if quote not in " ".join(x for x in cells if x) or value not in quote:
        raise CheckFailed("QUOTE_NOT_IN_ROW")
    header = [clean(h) for h in row.header] if row.header else None
    if header is not None and len(header) != len(cells):
        header = None
    holding = [i for i, x in enumerate(cells) if value in x]
    for col in holding[:1] if len(holding) == 1 else range(len(cells)):
        _check_owner(view, names, _Place(row, cells, header, col, 0, 0, value), None)
    return {"where": row.where(), "quote": quote}


def check_answer(
    view: RulesView,
    names: Names,
    c: CtqSpec,
    ans: ItemAnswer,
    ranges: Mapping[str, PlausibleRange],
    forms: Mapping[str, re.Pattern[str]],
    marker: str,
    listed: Mapping[str, tuple[str, ...]] | None = None,
) -> tuple[Extraction, list[tuple[str, str]]]:
    """The answer as a STATED extraction with its warnings, or ``CheckFailed``.

    Only an answer without warnings passed every check.
    """
    certificate = view.genre == "COA_OR_CERT"
    if (ans.role != "MEASURED_RESULT") if certificate else (ans.role == "MEASURED_RESULT"):
        raise CheckFailed("ROLE_NOT_ACCEPTED", str(ans.role))
    p = _locate(view, ans, c)
    numeric = c.kind == "NUMERIC"
    if numeric and not certificate and (better := _specified(view, p, ans)) is not None:
        ans = better
        p = _locate(view, ans, c)
        p.warn("READ_AS", p.value)
    if numeric and not certificate:
        p.reading = _whole_statement(view, names, p, c)
    if numeric and " ~ " not in p.reading:
        _several_columns(view, names, p, c)
    _check_cut(names, p, c)
    if not certificate and ans.role != "GUARANTEE":
        p.authority = "UNDECLARED"  # the model's opinion only; the wording may still say more
    parsed = _parse(view, names, p, c, forms, listed or {})
    name_row = _check_name(view, names, p, c)
    _check_owner(view, names, p, name_row)
    if certificate:
        _check_result(view, p, c, parsed)
    else:
        _check_guarantee(view, p, c, parsed)
    _check_wording(view, names, p, c, name_row)
    if not certificate:
        _check_notes(view, p, c)
    _check_elsewhere(view, names, p, c)
    return finish(view, p, c, parsed, name_row, ranges, marker), p.warnings


def finish(
    view: RulesView,
    p: _Place,
    c: CtqSpec,
    parsed: Parsed,
    name_row: Row | None,
    ranges: Mapping[str, PlausibleRange],
    marker: str,
) -> Extraction:
    """The last doubts (size of the value) and the extraction with its source and warnings."""
    numeric = c.kind == "NUMERIC"
    value = value_dict(parsed)
    if numeric:
        rng = ranges.get(c.ctq_id)
        if rng is None:
            raise CheckFailed("NO_PLAUSIBLE_RANGE")
        if why := implausible(value, rng):
            p.warn("IMPLAUSIBLE_VALUE", why)
    quote = p.clause if len(p.cells) == 1 else " ".join(x for x in p.cells if x)
    if len(quote) > _MAX_QUOTE:  # keep the part that holds the value
        end = max(quote.index(p.value) + len(p.value), _MAX_QUOTE)
        quote = quote[end - _MAX_QUOTE : end]
    context = _context(p.row, p.col)
    if numeric and (why := from_condition(value, quote, context)):
        p.warn("VALUE_FROM_CONDITION", why)
    if view.lots is not None and view.lots.multi:
        lot = f"lot {view.lots.selected} ({view.lots.how.lower()})"
        context = "; ".join(x for x in (context, lot) if x)
    return Extraction(
        c.ctq_id,
        "STATED",
        authority="MEASURED" if view.genre == "COA_OR_CERT" else p.authority,
        value=value,
        context=context,
        citation=Citation("VALUE", p.row.where(), list(p.row.section), _anchor(p.row), quote),
        chain=[_cite("POINTER", name_row, name_row.text)] if name_row else [],
        reason="; ".join([marker, *(f"LLM_WARNING: {code}" for code, _ in p.warnings)]),
    )
