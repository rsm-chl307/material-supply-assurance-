"""Program checks on one answer of the model. All must pass; the first failure is reported.

The quote only *locates* the value. Everything that gives the value its meaning (name, limit,
unit, product, lot, negation) is read from the document row, never from the model's reply.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, field

from spec_compliance.assessment.plausibility import PlausibleRange, from_condition, implausible
from spec_compliance.llm_fallback.request import ItemAnswer, row_id
from spec_compliance.llm_fallback.select import RulesView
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
    unit_forms,
    unknown_word,
    written_units,
)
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
    _raw_end,
    _strip_number,
    _unit_hint,
    value_dict,
)
from spec_compliance.v3.layouts import _CODE
from spec_compliance.v3.lots import _ids, _norm, lot_columns
from spec_compliance.v3.reader import Row, clean
from spec_compliance.v3.register import CtqSpec, FamilySpec, skeleton
from spec_compliance.v3.values import Parsed, normalise, parse_value
from spec_compliance.values import normalise_text

MASK = "\x00"  # stands for text that is already explained: the value, the product, the lot
NAME = "\x01"  # the same for the name of an item
_MAX_QUOTE = 160  # as in the rules' citations
# Columns that say how something was tested, not what it is.
_METHOD_COLUMN = re.compile(
    r"\b(?:method|standard|unit|units|clause|no|frequency|sampling|conditions?)\b|单位|方法|条件",
    re.I,
)
_OLD_COLUMN = re.compile(r"\b(?:was|old|previous|bidder|offer|class|grade)\b", re.I)
_NUMBERS = re.compile(r"\d+(?:[.,]\d+)*(?:\s*E\s*[-+]?\d+)?")
_COUNTS = {"MIN": (1,), "MAX": (1,), "POINT": (1,), "RANGE": (2,), "NOMINAL_TOL": (2, 3)}


class CheckFailed(Exception):
    """``code`` is stable and machine-readable; ``detail`` helps a person."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(code, detail)
        self.code = code
        self.detail = detail


class Names:
    """Finds the names of all items of the material, the longest name first."""

    def __init__(self, family: FamilySpec) -> None:
        owners: dict[str, set[str]] = {}
        for c in family.ctqs:
            for alias in c.aliases:
                if sk := skeleton(alias):
                    owners.setdefault(sk, set()).add(c.ctq_id)
        self._aliases = [
            (re.compile(rf"(?<!\S){re.escape(sk)}(?!\S)"), frozenset(ids))
            for sk, ids in sorted(owners.items(), key=lambda x: -len(x[0]))
        ]

    def find(self, text: str) -> list[tuple[int, int, frozenset[str]]]:
        """(start, end, items with that name). Two items may share a name ("Dimension")."""
        sk = skeleton(text)
        taken: list[tuple[int, int, frozenset[str]]] = []
        for pattern, ids in self._aliases:
            for m in pattern.finditer(sk):
                if all(m.end() <= s or m.start() >= e for s, e, _ in taken):
                    taken.append((m.start(), m.end(), ids))
        out = []
        for s, e, ids in taken:
            start = _raw_end(text, s)
            while start < len(text) and re.match(r"[\s\-_.:;,()/\[\]]", text[start]):
                start += 1
            out.append((start, _raw_end(text, e), ids))
        return out

    def mask(self, text: str) -> tuple[str, set[frozenset[str]]]:
        found = self.find(text)
        for s, e, _ in found:
            text = text[:s] + NAME * (e - s) + text[e:]
        return text, {ids for _, _, ids in found}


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


def _locate(view: RulesView, ans: ItemAnswer) -> _Place:
    quote, value = clean(ans.quote), clean(ans.value_text)
    if not quote or not value:
        raise CheckFailed("ANSWER_INCOMPLETE")
    row = next((r for r in view.doc.rows if row_id(r) == ans.row_id and any(r.cells)), None)
    if row is None:
        raise CheckFailed("ROW_NOT_FOUND", str(ans.row_id))
    if row.is_header or row.kind == "heading":
        raise CheckFailed("ROW_IS_A_HEADING")
    if row.index in view.excluded:
        raise CheckFailed("OTHER_PRODUCT_OR_LOT")
    if row.index in view.ambiguous:
        raise CheckFailed("PRODUCT_NOT_CERTAIN")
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
    if quote.find(value, inside + 1) >= 0:
        raise CheckFailed("VALUE_NOT_UNIQUE")
    start = at + inside
    col = offset = -1
    begin = 0
    for i, cell in enumerate(cells):
        if cell and begin <= start and start + len(value) <= begin + len(cell):
            col, offset = i, begin
        begin += len(cell) + 1 if cell else 0
    if col < 0:
        raise CheckFailed("VALUE_SPANS_CELLS")
    header = [clean(h) for h in row.header] if row.header else None
    if header is not None and len(header) != len(cells):
        raise CheckFailed("COLUMN_NOT_CERTAIN")
    p = _Place(row, cells, header, col, start - offset, start - offset + len(value), value)
    _statement(p)
    return p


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


def _check_cut(names: Names, p: _Place, numeric: bool) -> None:
    """The value text must be the whole value: "3.5 %" of "93.5 %" or of "≥ 3.5 %" is not."""
    if any(s < p.end and p.start < e for s, e, _ in names.find(p.clause)):
        raise CheckFailed("VALUE_OVERLAPS_NAME")
    text = names.mask(p.clause)[0]  # "A50" and "Tj max" are names, not a number or a limit
    left, right = text[: p.start], text[p.end :]
    starts_with_number = bool(re.match(r"[-+−.\d]", p.value))  # noqa: RUF001
    if (
        LEFT_CUT.search(left)
        or re.search(r"[\w.,/-]$", left)
        or (starts_with_number and LEFT_CUT_NUMBER.search(left))
    ):
        raise CheckFailed("VALUE_CUT", f"before: {left[-20:].strip()}")
    if RIGHT_CUT.search(right) or (not numeric and CATEGORY_CUT.search(right)):
        raise CheckFailed("VALUE_CUT", f"after: {right[:20].strip()}")
    if any(m.start() < p.end and p.start < m.end() for m in STANDARD_ID.finditer(p.clause)):
        raise CheckFailed("VALUE_IN_STANDARD_ID")
    if CONDITION_BEFORE.search(left):
        raise CheckFailed("VALUE_FROM_CONDITION", left[-20:].strip())
    if any(m.start() < p.start and p.end < m.end() for m in PARENTHESES.finditer(p.clause)):
        raise CheckFailed("VALUE_IN_PARENTHESES")  # usually a condition or a remark


def _parse(view: RulesView, p: _Place, c: CtqSpec, forms: Mapping[str, re.Pattern[str]]) -> Parsed:
    if c.kind == "CATEGORICAL":
        parsed, why = parse_value(p.value, c.unit, c.comparator)
        if parsed is None or parsed.allowed != (p.value,):
            raise CheckFailed("VALUE_UNPARSEABLE", why)
        form = forms.get(c.ctq_id)  # "is EPE", or a word an OCR layer misread
        if form is None or not form.fullmatch(normalise_text(p.value)):
            raise CheckFailed("CATEGORY_NOT_RECOGNISED", p.value)
        if view.doc.ocr_layer and not _ocr_categorical_ok(p.value, c, set(view.alias_skeletons)):
            raise CheckFailed("VALUE_UNPARSEABLE", "OCR_CATEGORY_SHAPE")
        return parsed
    hint = clean(_unit_hint(p.row))
    units, other = written_units(p.value, c.unit)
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
        p.value, c.unit, c.comparator, decimal_comma=view.decimal_comma, unit_hint=hint or None
    )
    if parsed is None:
        raise CheckFailed("VALUE_UNPARSEABLE", why)
    if number_count(p.value, view.decimal_comma) not in _COUNTS.get(parsed.comparator, ()):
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
    _only(found, c)
    head: set[frozenset[str]] = set()
    if p.header is not None:
        _, head = names.mask(p.header[p.col])
        _only(head, c)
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
        raise CheckFailed("NAME_NOT_FOUND")
    line, ids = names.mask(_strip_number(clean(before.cells[0])))
    _only(ids, c)
    if not ids or re.search(r"\w", line):  # the line must hold the name and nothing else
        raise CheckFailed("NAME_NOT_FOUND")
    if p.rest:
        raise CheckFailed("NAME_NOT_FOUND", "not the first sentence after the name line")
    return before


def _only(found: set[frozenset[str]], c: CtqSpec) -> None:
    others = sorted({i for ids in found for i in ids} - {c.ctq_id})
    if others:
        raise CheckFailed("NAME_OF_OTHER_ITEM", ", ".join(others))


def _check_column(view: RulesView, p: _Place) -> None:
    """The item is a column. The row label must not leave open which row counts."""

    def of_target(cells: list[str]) -> bool:
        lot = view.lots.selected if view.lots else None
        text = _norm(" ".join(cells))
        return _norm(view.product) in text or (lot is not None and _norm(lot) in text)

    mine = of_target(p.cells)
    label = _mask_known(view, p.cells[0])
    if p.col and re.search(r"\d", label):
        raise CheckFailed("ROW_NOT_CERTAIN", p.cells[0])
    p.parts = {i: t for i, t in p.parts.items() if i in (0, p.col) or not re.search(r"\d", t)}
    for r in view.doc.rows:
        if r.table != p.row.table or r.index in view.excluded or r.is_header or r is p.row:
            continue
        cells = [clean(x) for x in r.cells]
        same = len(cells) == len(p.cells) and cells[p.col] != p.cells[p.col]
        if same and re.search(r"\w", cells[p.col]) and (not mine or of_target(cells)):
            raise CheckFailed("OTHER_VALUE_FOR_ITEM", f"{row_id(r)}: {cells[p.col]}")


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


def _check_owner(view: RulesView, names: Names, p: _Place, name_row: Row | None) -> None:
    """No other product or lot may be named next to the value."""
    texts = [*p.cells, p.header[p.col] if p.header else "", name_row.text if name_row else ""]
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
        if i != p.col and PRODUCT_CODE.match(left.strip()) and not STANDARD_ID.match(left.strip()):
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
        raise CheckFailed("NEGATED")
    around = [row_text, head, *p.row.section, p.row.caption or ""]
    for r in _neighbours(view, p.row):
        text = clean(r.text)
        # A remark on the value ("This is not guaranteed."), not the next item.
        if r is not name_row and not re.search(r"\d", text) and not names.find(text):
            if negated(text, view.decimal_comma):
                raise CheckFailed("NEGATED", f"{row_id(r)}: {text[:60]}")
            around.append(text)
    for text in around:
        if why := not_a_promise(text):
            raise CheckFailed("NOT_A_PROMISE", why)
    for text in [*p.parts.values(), names.mask(head)[0], *p.row.section, p.row.caption or ""]:
        if m := TYPICAL.search(text):
            raise CheckFailed("TYPICAL_VALUE", m[0])
    result = view.genre == "COA_OR_CERT"
    words = WORDS_RESULT if result else WORDS_GUARANTEE
    words |= {w.lower() for w in re.findall(r"[^\W\d_]+", view.family.label)}
    for text in [*p.parts.values(), names.mask(_mask_known(view, head))[0]]:
        text = STANDARD_ID.sub(" ", _mask_known(view, text))
        text = normalise(text, view.decimal_comma)  # "not less than 91" becomes a sign
        text = written_units(CONDITION_NUMBER.sub(" ", text), c.unit, keep=True)[1]
        for m in PARENTHESES.finditer(text):
            if bad := unknown_word(m[0], words | WORDS_PARENTHESES, result):
                raise CheckFailed("UNKNOWN_WORD", bad)
        if bad := unknown_word(PARENTHESES.sub(" ", _BOUND.sub(" ", text)), words, result):
            raise CheckFailed("UNKNOWN_WORD", bad)


def _neighbours(view: RulesView, row: Row) -> list[Row]:
    rows = [r for r in view.doc.rows if any(r.cells)]
    at = next(i for i, r in enumerate(rows) if r is row)
    near = [rows[i] for i in (at - 1, at + 1) if 0 <= i < len(rows)]
    return [r for r in near if r.kind == "text" and r.section == row.section]


def _check_guarantee(view: RulesView, p: _Place, c: CtqSpec, parsed: Parsed) -> None:
    """A promised limit: no bare number, no measured value, no second value next to it."""
    if parsed.comparator in ("POINT", "TOL_ONLY", "TEXT"):
        raise CheckFailed("NOT_A_LIMIT", parsed.comparator)
    head = p.header[p.col] if p.header else ""
    if _METHOD_COLUMN.search(head):
        raise CheckFailed("VALUE_FROM_CONDITION", head)
    if _OLD_COLUMN.search(head):
        raise CheckFailed("NOT_A_PROMISE", head)
    for text in (head, *p.parts.values()):
        plain = re.sub(
            r"\b(?:tested|measured)\s+(?:per|acc|in accordance)\b", " ", text, flags=re.I
        )
        if m := _RESULT_WORD.search(plain):
            raise CheckFailed("NOT_A_PROMISE", m[0].strip())
    for i, text in p.parts.items():
        text = _strip_number(STANDARD_ID.sub(" ", _mask_known(view, text)))
        if _BOUND.search(text):
            raise CheckFailed("SECOND_VALUE", _shown(text))
        if i == 0 and re.fullmatch(r"\d+(?:\.\d+)*", text):
            continue  # a clause number in its own cell
        text = PARENTHESES.sub(" ", _conditions_removed(text, c))
        if re.search(r"\d", text) and (i == p.col or p.header is None or NAME in text):
            raise CheckFailed("SECOND_VALUE", _shown(text))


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
            raise CheckFailed("VALUE_FROM_CONDITION", head)
        if _LIMIT_WORD.search(head):
            raise CheckFailed("LIMIT_IS_NOT_A_RESULT", head)
        of_lot = view.lots is not None and lot_columns(view.lots, p.row)[0]
        result_column = of_lot or bool(_RESULT_WORD.search(head))
        for i, h in enumerate(p.header):
            rival = i != p.col and _RESULT_WORD.search(h) and not _LIMIT_WORD.search(h)
            if rival and re.search(r"\d", p.cells[i]) and p.cells[i] != p.cells[p.col]:
                raise CheckFailed("SECOND_VALUE", f"{h}: {p.cells[i]}")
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
        raise CheckFailed("SECOND_VALUE", _shown(text))
    if _LIMIT_WORD.search(text) and own != {"RESULT"}:
        raise CheckFailed("LIMIT_IS_NOT_A_RESULT", _shown(text))
    lot_row = view.lots is not None and p.row.table in view.lots.lot_tables
    if not (result_column or lot_row or any(_RESULT_WORD.search(t) for t in (text, *around))):
        raise CheckFailed("NOT_CALLED_A_RESULT")


def _check_elsewhere(view: RulesView, names: Names, p: _Place, c: CtqSpec) -> None:
    """The document must not give another number for the item: the model would hide it."""
    if c.kind != "NUMERIC":
        return
    mine = set(_NUMBERS.findall(p.value))
    unit = "|".join(re.escape(f) for f in unit_forms(c.unit)) if c.unit != "1" else ""
    pattern = re.compile(rf"({_NUMBERS.pattern})\s*(?:{unit})")
    texts = [(p.row, p.rest)]
    texts += [
        (r, " | ".join(clean(x) for x in r.cells))
        for r in view.doc.rows
        if r is not p.row and r.index not in view.excluded and not r.is_header
    ]
    for r, text in texts:
        masked, ids = names.mask(text)
        if not any(c.ctq_id in i for i in ids):
            continue
        masked = _conditions_removed(STANDARD_ID.sub(" ", _mask_known(view, masked)), c)
        for m in pattern.finditer(_strip_number(masked)):
            limit = "LIMIT" in _marks(_strip_number(masked), m.start(), m.end())
            if m[1] not in mine and not (view.genre == "COA_OR_CERT" and limit):
                raise CheckFailed("OTHER_VALUE_FOR_ITEM", f"{row_id(r)}: {m[0].strip()}")


def check_answer(
    view: RulesView,
    names: Names,
    c: CtqSpec,
    ans: ItemAnswer,
    ranges: Mapping[str, PlausibleRange],
    forms: Mapping[str, re.Pattern[str]],
    marker: str,
) -> Extraction:
    """The answer as a STATED extraction, or ``CheckFailed``."""
    certificate = view.genre == "COA_OR_CERT"
    if ans.role != ("MEASURED_RESULT" if certificate else "GUARANTEE"):
        raise CheckFailed("ROLE_NOT_ACCEPTED", str(ans.role))
    p = _locate(view, ans)
    numeric = c.kind == "NUMERIC"
    _check_cut(names, p, numeric)
    parsed = _parse(view, p, c, forms)
    name_row = _check_name(view, names, p, c)
    _check_owner(view, names, p, name_row)
    if certificate:
        _check_result(view, p, c, parsed)
    else:
        _check_guarantee(view, p, c, parsed)
    _check_wording(view, names, p, c, name_row)
    _check_elsewhere(view, names, p, c)
    value = value_dict(parsed)
    if numeric:
        rng = ranges.get(c.ctq_id)
        if rng is None:
            raise CheckFailed("NO_PLAUSIBLE_RANGE")
        if why := implausible(value, rng):
            raise CheckFailed("IMPLAUSIBLE_VALUE", why)
    quote = p.clause if len(p.cells) == 1 else " ".join(x for x in p.cells if x)
    if len(quote) > _MAX_QUOTE:  # keep the part that holds the value
        end = max(quote.index(p.value) + len(p.value), _MAX_QUOTE)
        quote = quote[end - _MAX_QUOTE : end]
    context = _context(p.row, p.col)
    if numeric and (why := from_condition(value, quote, context)):
        raise CheckFailed("VALUE_FROM_CONDITION", why)
    if view.lots is not None and view.lots.multi:
        lot = f"lot {view.lots.selected} ({view.lots.how.lower()})"
        context = "; ".join(x for x in (context, lot) if x)
    return Extraction(
        c.ctq_id,
        "STATED",
        authority="MEASURED" if certificate else "GUARANTEED",
        value=value,
        context=context,
        citation=Citation("VALUE", p.row.where(), list(p.row.section), _anchor(p.row), quote),
        chain=[_cite("POINTER", name_row, name_row.text)] if name_row else [],
        reason=marker,
    )
