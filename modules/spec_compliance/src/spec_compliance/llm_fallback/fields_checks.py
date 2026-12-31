"""Program checks on an answer given field by field (ADR-058).

The model says what the text means. The program tests what needs no knowledge of the language:
the numbers stand in the row, the words the model relies on stand where they can belong to this
value, the unit can be converted, and nothing the program does know says otherwise. A word it
does not know is no reason to refuse; it becomes a warning that names the word, for the person.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Any

from spec_compliance.assessment.plausibility import PlausibleRange
from spec_compliance.llm_fallback import checks as base
from spec_compliance.llm_fallback.checks import MASK, CheckFailed, _Place
from spec_compliance.llm_fallback.fields_request import FieldAnswer, FieldReply, Statement, Written
from spec_compliance.llm_fallback.request import row_id
from spec_compliance.llm_fallback.select import RulesView
from spec_compliance.llm_fallback.spelling import cell_unit, joined, reread, without_scale
from spec_compliance.llm_fallback.unit_choices import (
    SCALE,
    Conversion,
    choices,
    conversion_of,
    convert,
    number,
)
from spec_compliance.llm_fallback.wording import (
    CONDITION_BEFORE,
    PARENTHESES,
    TYPICAL,
    unit_forms,
)
from spec_compliance.v3.explained import (
    NOT_A_CONTRACT,
    PROMISED,
    TYPICAL_NOTE,
    other_form_of_iron,
)
from spec_compliance.v3.extract import STANDARD_ID, Extraction
from spec_compliance.v3.names import Names
from spec_compliance.v3.reader import Row, clean
from spec_compliance.v3.register import CtqSpec
from spec_compliance.v3.values import ALT, ASKED, UNIT_FORMS, Parsed, is_unit, normalise

# Doubts only this design has. The texts of the website do not know them yet.
NEW_WARNINGS = frozenset(
    {
        "COLUMN_NOT_CERTAIN",
        "LIMIT_BY_MODEL",  # the program does not know the word that makes the value a limit
        "NAME_BY_MODEL",  # the program does not know the name; the model says it is the item
        "NUMBER_AMBIGUOUS",  # "1,200" can be 1200 or 1.2
        "RULES_DOUBT",  # the rules found another number, several rows or a disclaimer
        "RULES_NOT_READ",  # the rules only met a word, heading or form they do not know
        "RULES_ONLY",  # the rules read a value, the model found none
        "SEVERAL_COLUMNS",
        "UNIT_BY_MODEL",  # the program does not know the spelling; the model chose the unit
        "WORTH_BY_MODEL",  # the words for the worth are not where they can belong to the value
    }
)
# Two levels (ADR-059). A note says that the program lacks a word or changed only the spelling; it
# is no sign of an error. Everything else is an alarm, also a code added later and forgotten here.
NOTES = frozenset({"NAME_BY_MODEL", "READ_AS", "RULES_NOT_READ", "UNKNOWN_WORD"})
_NOT_READ = re.compile(
    r"UNEXPLAINED: (?:WORD|HEAD): |VALUE_UNREADABLE: (?:LIMIT_FORM_MISSING|UNPARSEABLE)$"
)
# The text is there, but the program cannot make a safe value of it: shown as text only.
AS_WRITTEN = base.AS_WRITTEN | {
    "LIMIT_LEFT_OUT",
    "LIMIT_NOT_WRITTEN",
    "LIMIT_OF_OTHER_COLUMN",
    "OTHER_CHEMICAL_FORM",
}


def is_alarm(warnings: Iterable[tuple[str, str]]) -> bool:
    return any(code not in NOTES for code, _ in warnings)


def rules_doubt(e: Extraction) -> tuple[str, str]:
    """Why the rules gave no value: a note, or an alarm that names the worst reason first."""
    reasons = [f"UNEXPLAINED: {x}" for x in e.doubts] or [e.reason]
    worse = [x for x in reasons if not _NOT_READ.match(x)]
    return ("RULES_DOUBT", worse[0][:160]) if worse else ("RULES_NOT_READ", reasons[0][:160])


class _FieldPlace(_Place):
    __slots__ = ()

    def warn(self, code: str, detail: str = "") -> None:
        assert code in base.WARNINGS | NEW_WARNINGS, code
        if code not in {c for c, _ in self.warnings}:
            self.warnings.append((code, detail))


@dataclass(frozen=True, slots=True)
class _Number:
    text: str
    col: int
    start: int
    end: int


def _squeeze(text: str) -> str:
    return re.sub(r"\s+", "", clean(text)).lower()


def _find(row_cells: Sequence[str], w: Written, *, tolerance: bool = False) -> _Number:
    """The number as a whole in the named column, or in the only other cell that holds it.

    ``tolerance``: a minus sign before it is the side of the tolerance ("300 mm -10/+30")."""
    text = clean(w.text)
    if not re.search(r"\d", text):
        raise CheckFailed("NUMBER_NOT_VALID", w.text)
    body = r"\s*".join(re.escape(x) for x in text.split())
    whole = re.compile(rf"(?<![\d.,A-Za-z]){body}(?!\d|[.,]\d)")
    hits = {i: list(whole.finditer(x)) for i, x in enumerate(row_cells) if whole.search(x)}
    col = w.column - 1
    if col not in hits:
        if len(hits) != 1:
            raise CheckFailed("NUMBER_NOT_IN_ROW", w.text)
        col = next(iter(hits))
    m = hits[col][0]
    left = row_cells[col][: m.start()]
    minus = re.search(r"(?:^|[^\d\s%)])\s*[-−]\s*$|^\s*[-−]\s*$", left)  # noqa: RUF001
    if minus and not tolerance and text[0] not in "-+−":  # noqa: RUF001
        raise CheckFailed("VALUE_CUT", "a minus sign stands before the number")
    return _Number(m[0], col, m.start(), m.end())


def _place(view: RulesView, ans: FieldAnswer, c: CtqSpec) -> tuple[_FieldPlace, list[_Number]]:
    row = next((r for r in view.doc.rows if row_id(r) == ans.row_id and any(r.cells)), None)
    if row is None:
        raise CheckFailed("ROW_NOT_FOUND", str(ans.row_id))
    if row.index in view.excluded and not base._names_only_our_product(view, row):
        raise CheckFailed("OTHER_PRODUCT_OR_LOT")
    cells = [clean(x) for x in row.cells]
    values = ans.values or []
    want = {"RANGE": (2,), "NOMINAL_TOLERANCE": (2, 3)}.get(str(ans.kind), (1,))
    if len(values) not in want:
        raise CheckFailed("ANSWER_INCOMPLETE")
    if c.kind == "CATEGORICAL":
        text = clean(values[0].text)
        cols = [i for i, x in enumerate(cells) if text and text in x]
        if not cols:
            raise CheckFailed("NUMBER_NOT_IN_ROW", text)
        col = values[0].column - 1 if values[0].column - 1 in cols else cols[0]
        at = cells[col].index(text)
        numbers = [_Number(text, col, at, at + len(text))]
    else:
        tolerance = ans.kind == "NOMINAL_TOLERANCE"
        numbers = [_find(cells, w, tolerance=tolerance and i > 0) for i, w in enumerate(values)]
    first = numbers[0]
    same = [n for n in numbers if n.col == first.col]
    start, end = min(n.start for n in same), max(n.end for n in same)
    header = [clean(h) for h in row.header] if row.header else None
    torn = header is not None and len(header) != len(cells)
    p = _FieldPlace(
        row, cells, None if torn else header, first.col, start, end, cells[first.col][start:end]
    )
    if torn:
        p.warn("COLUMN_NOT_CERTAIN")
    if row.index in view.excluded | view.ambiguous:
        p.warn("PRODUCT_NOT_CERTAIN")
    if (row.is_header or row.kind == "heading") and c.kind != "CATEGORICAL":
        p.warn("ROW_IS_A_HEADING")
    cell = cells[first.col]
    base._statement(p)
    for n in numbers:
        if n.col != first.col and n.col in p.parts:
            t = p.parts[n.col]
            p.parts[n.col] = t[: n.start] + MASK * (n.end - n.start) + t[n.end :]
        if any(m.start() < n.end and n.start < m.end() for m in STANDARD_ID.finditer(cells[n.col])):
            raise CheckFailed("VALUE_IN_STANDARD_ID")
    if CONDITION_BEFORE.search(cell[:start]):
        p.warn("VALUE_FROM_CONDITION", cell[:start][-20:].strip())
    if any(m.start() < start and end < m.end() for m in PARENTHESES.finditer(cell)):
        p.warn("VALUE_IN_PARENTHESES")
    if len(numbers) == 1 and re.match(r"\s*(?:[-–—~÷]|to\b|bis\b)\s*\d", cell[end:]):  # noqa: RUF001
        raise CheckFailed("VALUE_CUT", f"after: {cell[end:][:20].strip()}")
    return p, numbers


@dataclass(frozen=True, slots=True)
class _Around:
    """The texts that can say something about the value, by where they stand."""

    own: str  # the value's own cell
    row: tuple[str, ...]  # other cells of the row that hold no other value
    others: tuple[str, ...]  # cells of the row that hold another value
    title: str  # title of the column
    above: tuple[str, ...]  # section, caption, title lines, title of the label column

    def holds(self, text: str, *, title: bool = True) -> bool:
        want = _squeeze(text)
        places = [self.own, *self.row]
        if title:
            places += [self.title, *self.above]
        return bool(want) and any(want in _squeeze(x) for x in places)


def _around(view: RulesView, p: _Place, numbers: Sequence[_Number]) -> _Around:
    titles = base._titles(view, p.row)
    mine = {n.col for n in numbers}
    label = next((i for i, x in enumerate(p.cells) if x), 0)
    row: list[str] = []
    others: list[str] = []
    for i, x in enumerate(p.cells):
        if x and i not in mine:
            value = i != label and base._VALUE_CELL.match(x) and not is_unit(x)
            (others if value else row).append(x)
    title = titles[p.col]
    if not title:  # one title over several columns
        title = next((t for t in reversed(titles[: p.col]) if t), "")
    above = [*p.row.section, p.row.caption or ""]
    if label not in mine:
        above.append(titles[label])
    for r in view.doc.rows:
        if r.index < p.row.index and r.table == p.row.table and r.kind == "table":
            filled = [x for x in r.cells if x]
            above += filled if len(filled) == 1 else []
    before = next((r for r in reversed(view.doc.rows[: p.row.index]) if any(r.cells)), None)
    if before is not None and before.kind in ("text", "heading") and before.page == p.row.page:
        above += [before.text] if len([x for x in before.cells if x]) == 1 else []
    texts = tuple(clean(x) for x in above if clean(x))
    return _Around(p.cells[p.col], tuple(row), tuple(others), title, texts)


# Only to notice a contradiction. A word that is missing here costs a warning, never the value.
_LOW = re.compile(
    r"≥|>|\bmin(?:imum|imo|\b)|\bm[íi]n(?:imo)?\b|\bmind(?:estens|est)?\b|\bNLT\b|\bat least\b"
    r"|\bno menos\b|\bau moins\b|最小|最低|下限|以上|不小于|不小於|不低于|不低於",
    re.I,
)
_HIGH = re.compile(
    r"≤|<|\bmax(?:imum|imo|\b)|\bm[áa]x(?:imo)?\b|\bh[öo]chst(?:ens)?\b|\bNMT\b|\bat most\b"
    r"|\bup to\b|\bno m[áa]s\b|\bau plus\b|最大|最高|上限|以下|不大于|不大於|不高于|不高於|不超",
    re.I,
)
_TIME = re.compile(r"(?:\d|/)\s*min\b\.?", re.I)


def _side(text: str) -> str:
    """MIN or MAX if the program knows the words, "" if it knows none or finds both."""
    t = normalise(_TIME.sub(" ", text), False)
    low, high = bool(_LOW.search(t)), bool(_HIGH.search(t))
    return "" if low == high else "MIN" if low else "MAX"


def _without(text: str, *gone: str | None) -> str:
    for g in gone:
        if g and clean(g):
            body = r"\s*".join(re.escape(x) for x in clean(g).split())
            text = re.sub(body, " ", text, flags=re.I)
    return text


def _check_whose_limit(
    view: RulesView, p: _Place, ans: FieldAnswer, around: _Around, mine: str
) -> None:
    """ "Bulk density (≥) | 0.45 | 0.55": limit and result, or two grades. The sign in the name of
    the row says only that one of the numbers is a limit, not that ours is.

    Ours is if its own cell or title says so, or if the title names our product."""
    label = next((i for i, x in enumerate(p.cells) if x), 0)
    title = around.title
    if p.col == label or not _side(p.cells[label]) or _side(p.cells[p.col]) or _side(title):
        return
    ours, named = _squeeze(view.product), _squeeze(title)
    if base._LIMIT_TITLE.search(title) or (named and (ours in named or named in ours)):
        return
    titles = base._titles(view, p.row)
    for i, x in enumerate(p.cells):
        if i in (label, p.col) or base._METHOD_COLUMN.search(titles[i]) or is_unit(x):
            continue
        left = _without(STANDARD_ID.sub(" ", x), ans.unit_text, ans.condition_text)
        if any(n != mine for n in re.findall(r"(?<![\w.,])\d+(?:[.,]\d+)?(?!\w)", left)):
            raise CheckFailed("LIMIT_OF_OTHER_COLUMN", f"{p.cells[label][:40]}: {x[:30]} | {mine}")


def _check_limit(
    view: RulesView, p: _Place, ans: FieldAnswer, around: _Around, numbers: list[_Number]
) -> None:
    kind = str(ans.kind)
    if kind in ("RANGE", "NOMINAL_TOLERANCE"):
        _check_pair(p, ans, around, numbers)
        return
    told = [
        _without(around.own, ans.unit_text, ans.condition_text),
        _without(around.title, ans.unit_text, ans.condition_text),
        *(_without(x, ans.unit_text, ans.condition_text) for x in around.row),
    ]
    known = {s for x in told if (s := _side(x))}
    if kind == "SINGLE":
        if known:
            raise CheckFailed("LIMIT_LEFT_OUT", ", ".join(sorted(known)))
        return
    _check_whose_limit(view, p, ans, around, numbers[0].text)
    if known - {kind}:
        raise CheckFailed("LIMIT_CONTRADICTED", ", ".join(sorted(known)))
    word = _without(clean(ans.limit_text), *(n.text for n in numbers), ans.unit_text).strip()
    if not word:
        if kind not in known:
            raise CheckFailed("LIMIT_NOT_WRITTEN")
        return
    if not around.holds(word):
        raise CheckFailed("EVIDENCE_NOT_FOUND", f"limit: {word[:40]}")
    side = _side(word)
    if side and side != kind:
        raise CheckFailed("LIMIT_CONTRADICTED", word[:40])
    if not side and kind not in known:
        p.warn("LIMIT_BY_MODEL", f"{word[:40]} = {kind}")


def _side_of(p: _Place, n: _Number) -> str:
    """The sign written with a tolerance: "+", "-", "±", or "" if there is none."""
    before = p.cells[n.col][: n.start] + re.sub(r"[\d.,\s]", "", n.text)
    m = re.search(r"(±|\+\s*/?\s*[-−–]|[-+−–])\s*$", before)  # noqa: RUF001
    if m is None:
        return ""
    return "±" if len(m[1]) > 1 else m[1].replace("−", "-").replace("–", "-")  # noqa: RUF001


def _two_sides(p: _Place, numbers: list[_Number]) -> tuple[int, int]:
    """Where the minus and the plus tolerance stand in ``numbers``. The signs of the document
    decide, not the order of the answer; only without signs is it the order that was asked for."""
    signs = [_side_of(p, n) for n in numbers[1:]]
    if signs in (["+", "-"], ["+", ""], ["", "-"]):
        return 2, 1
    if signs in (["-", "+"], ["-", ""], ["", "+"], ["", ""]):
        return 1, 2
    raise CheckFailed("VALUE_HAS_OTHER_TEXT", "both limits on the same side of the value")


def _check_pair(p: _Place, ans: FieldAnswer, around: _Around, numbers: list[_Number]) -> None:
    """Two numbers must be joined by something; an unknown sign or word is a doubt."""
    a, b = numbers[0], min(numbers[1:], key=lambda n: (n.col, n.start))
    if ans.kind == "NOMINAL_TOLERANCE" and len(numbers) == 2 and _side_of(p, b) in ("+", "-"):
        raise CheckFailed("LIMIT_LEFT_OUT", "only one side of the tolerance")
    if a.col == b.col:
        cell = p.cells[a.col]
        if b.start < a.end:
            raise CheckFailed("NUMBER_NOT_IN_ROW", "the same place twice")
        between = _without(cell[a.end : b.start], ans.unit_text)
        if b.text[0] in "-+−–":  # noqa: RUF001 - the answer holds the sign as well
            between += b.text[0]
        known = r"\s*(?:[-–—~±]|\+\s*/?\s*-|/?\s*\+|to|bis|至|到|and|,)\s*"  # noqa: RUF001
        if ans.kind == "NOMINAL_TOLERANCE":
            known = r"\s*[,(]?\s*(?:±|\+\s*/?\s*-|/?\s*[-+]|tolerance)\s*"
        if not re.fullmatch(known, between, re.I):
            p.warn("LIMIT_BY_MODEL", f"{cell[a.start : b.end][:40]} = {ans.kind}")
    elif abs(a.col - b.col) > 1 and any(p.cells[min(a.col, b.col) + 1 : max(a.col, b.col)]):
        raise CheckFailed("SEVERAL_COLUMNS", f"{a.text} | {b.text}")
    else:
        p.warn("LIMIT_BY_MODEL", f"{a.text} | {b.text} = {ans.kind}")


def _known_unit(text: str, unit: str) -> str:
    """The spelling the parser knows for ``text``, or ""."""
    text = clean(text)
    bare = re.sub(r"^[\s(\[,]+|[\s)\],:;]+$", "", text)
    bare = re.sub(r"\s*(?:≤|≥|<|>)\s*$", "", bare)
    for t in (text, bare):
        found = cell_unit(t, unit) or base._unit_of(t, unit) or base._in_title(f"x ({t})", unit)
        if found and found != "?":
            return found
    return ""


_COLOUR_SCALE = re.compile(r"APHA|Hazen|Pt\s*[/-]\s*Co", re.I)


def _by_weight(view: RulesView, p: _Place, said: str, unit: str) -> str:
    """ "% w/w" printed as a fraction: the reader finds "% /" with a lone "w" above and below."""
    if unit != "%" or not re.fullmatch(r"%\s*/", said):
        return ""
    rows = [r for r in view.doc.rows if any(r.cells)]
    at = next(i for i, r in enumerate(rows) if r.index == p.row.index)
    near = [rows[i].text.strip().lower() for i in (at - 1, at + 1) if 0 <= i < len(rows)]
    # Two such rows one below the other: the lower "w" of one and the upper "w" of the next.
    return "% w/w" if len(near) == 2 and all(x in ("w", "w w") for x in near) else ""


def _factor(form: str, unit: str) -> Decimal | None:
    if form in unit_forms(unit) and form not in ASKED.get(unit, {}) | ALT.get(unit, {}):
        return Decimal(1)
    return ALT.get(unit, {}).get(form) or ASKED.get(unit, {}).get(form)


def _stands_anywhere(view: RulesView, text: str) -> bool:
    """In a row that does not belong to another product, such as "* values in weight %"."""
    want = _squeeze(text)
    return bool(want) and any(
        want in _squeeze(r.text) for r in view.doc.rows if r.index not in view.excluded
    )


def _chosen(
    view: RulesView, p: _Place, c: CtqSpec, ans: FieldAnswer, around: _Around
) -> Conversion | None:
    """The conversion of the unit the model chose from our list, for words we do not know.

    The words must stand in the document, and no unit beside the value may say otherwise."""
    by = choices(c.unit).get(ans.unit_code or "")
    said = clean(ans.unit_text)
    if by is None or not said or not _stands_anywhere(view, said):
        return None
    if ans.unit_code != SCALE:
        beside = [x for i, x in enumerate(p.cells) if i != p.col and is_unit(x)]
        after = next(iter(p.clause[p.end :].split()), "").strip("()[],;:")
        limit = _squeeze(ans.limit_text or "")
        beside += [after] if after and is_unit(after) and _squeeze(after) not in limit else []
        beside = [x for x in beside if _squeeze(x) not in _squeeze(said)]
        known = [k for x in beside if (k := conversion_of(x, c.unit))]
        if any(k != by for k in known):
            return None
    p.warn("UNIT_BY_MODEL", f"{said[:40]} = {_said_as(c, ans)}")
    return by


def _said_as(c: CtqSpec, ans: FieldAnswer) -> str:
    return "–" if ans.unit_code == SCALE else str(ans.unit_code)  # noqa: RUF001


def _unit_or_choice(
    view: RulesView, names: Names, p: _Place, c: CtqSpec, ans: FieldAnswer, around: _Around
) -> tuple[str, Conversion | None]:
    """The unit the program reads itself, or else the conversion of the chosen one."""
    try:
        unit = _unit(view, names, p, c, ans, around)
    except CheckFailed as why:
        if why.code == "UNIT_NOT_WRITTEN" or not (by := _chosen(view, p, c, ans, around)):
            raise
        return "", by
    code = ans.unit_code
    if unit and code and clean(ans.unit_text) and _factor(unit, c.unit) is not None:
        by = choices(c.unit).get(code)
        # OTHER is no other opinion: the model often misses a spelling the program knows (CA-154).
        if by is not None and by != (_factor(unit, c.unit), Decimal(0)):
            p.warn("UNIT_BY_MODEL", f"{clean(ans.unit_text)[:40]} = {code}?")
    return unit, None


def _unit(
    view: RulesView, names: Names, p: _Place, c: CtqSpec, ans: FieldAnswer, around: _Around
) -> str:
    said = clean(ans.unit_text)
    if c.unit == "1":
        plain = said in ("", "-", "–", "—", "1", *unit_forms("1"))  # noqa: RUF001
        if _COLOUR_SCALE.fullmatch(said) and around.holds(said):
            p.warn("READ_AS", said)  # one scale with several names (ISO 6271, ASTM D1209)
            plain = True
        named = bool(said) and any(c.ctq_id in ids for ids in names.mask(said)[1])
        if not plain and not named and without_scale(f"1 {said}", c) == f"1 {said}":
            raise CheckFailed("UNIT_NOT_VALID", said)
        return ""
    if not said:
        near = base._near_unit(view, names, p, c)[0]
        if not near:
            raise CheckFailed("UNIT_NOT_WRITTEN")
        return near
    if not around.holds(said):
        raise CheckFailed("EVIDENCE_NOT_FOUND", f"unit: {said[:40]}")
    unit = _known_unit(said, c.unit) or _by_weight(view, p, said, c.unit)
    if not unit:
        raise CheckFailed("UNIT_NOT_VALID", said)
    word = next(iter(p.clause[p.end :].split()), "").strip("()[],;:")
    if word == "%" and ans.kind == "NOMINAL_TOLERANCE":
        word = ""  # "1.10 mm (±5 %)": the tolerance in per cent
    if _squeeze(word) and _squeeze(word).strip(".") in _squeeze(ans.limit_text or ""):
        word = ""  # "99.9 min" with the unit in the title: a limit, not minutes
    if word and is_unit(word) and not p.clause[p.end :].strip().startswith(said):  # "g/cm 3"
        beside = _known_unit(word, c.unit)
        if not beside or _factor(beside, c.unit) != _factor(unit, c.unit):
            raise CheckFailed("UNIT_CONTRADICTED", f"{said} / {word}")
    return unit


def _plain(p: _Place, text: str, comma: bool) -> str:
    """The number with a decimal point. A doubtful comma or point is told to the person."""
    t = " ".join(joined(unicodedata.normalize("NFKC", text)).replace("−", "-").split())  # noqa: RUF001
    if re.fullmatch(r"\d{1,3}(?: \d{3})+", t):
        p.warn("READ_AS", t.replace(" ", ""))
        return t.replace(" ", "")
    if "," in t and "." in t:
        last = max(t.rfind(","), t.rfind("."))
        t = t[:last].replace(",", "").replace(".", "") + "." + t[last + 1 :]
        p.warn("READ_AS", t)
    elif re.search(r"(?<!\d)[1-9]\d{0,2}(?:,\d{3})+(?!\d)", t):
        several = t.count(",") > 1
        t = t.replace(",", "." if comma and not several else "")
        p.warn("READ_AS" if several else "NUMBER_AMBIGUOUS", t)
    elif comma and re.fullmatch(r"[1-9]\d{0,2}(?:\.\d{3})+", t):
        p.warn("NUMBER_AMBIGUOUS", t)  # "1.200" with decimal commas elsewhere may be 1200
    return t.replace(",", ".")


def _value(
    view: RulesView,
    p: _Place,
    c: CtqSpec,
    ans: FieldAnswer,
    numbers: list[_Number],
    unit: str,
    by: Conversion | None = None,
) -> Parsed:
    n = [_plain(p, x.text, view.decimal_comma) for x in numbers]
    around = f"{p.clause} {ans.limit_text or ''}"
    per_cent = (
        ans.kind == "NOMINAL_TOLERANCE"
        and c.unit != "%"
        and any(re.match(r"\s*%", p.cells[x.col][x.end :]) for x in numbers[1:])
    )
    if by is not None:
        plain = [number(x) for x in n]
        if any(x is None for x in plain):
            raise CheckFailed("VALUE_UNPARSEABLE", ", ".join(n))
        tolerance = ans.kind == "NOMINAL_TOLERANCE"
        n = [
            f"{x if per_cent and i else convert(x, by, difference=tolerance and i > 0):f}"
            for i, x in enumerate(plain)
            if x is not None
        ]
        unit = UNIT_FORMS[c.unit][0] if c.unit != "1" else ""
    if ans.kind == "MIN":
        text = f"{'>' if '>' in around else '≥'} {n[0]}"
    elif ans.kind == "MAX":
        text = f"{'<' if '<' in around else '≤'} {n[0]}"
    elif ans.kind == "RANGE":
        text = f"{n[0]} ~ {n[1]}"
    elif ans.kind == "NOMINAL_TOLERANCE":
        t = [x.lstrip("+-–") for x in n[1:]]  # noqa: RUF001
        if per_cent:
            t = [f"{(Decimal(n[0]) * Decimal(x) / 100).normalize():f}" for x in t]
        if len(t) == 1:
            text = f"{n[0]} ± {t[0]}"
        else:
            minus, plus = _two_sides(p, numbers)
            text = f"{n[0]} (+{t[plus - 1]} / -{t[minus - 1]})"
    else:
        text = n[0]
    text = f"{text} {unit}".strip()
    pointed = replace(view, decimal_comma=False)
    try:
        parsed = base._number(pointed, text, "", c)
    except CheckFailed:
        again = reread(text, c)
        if again == text:
            raise
        parsed = base._number(pointed, again, "", c)
        p.warn("READ_AS", again)
    if unit and unit in ASKED.get(c.unit, ()):
        p.warn("READ_AS", text)
    low, high = parsed.lower, parsed.upper
    if low is not None and high is not None and low > high:
        raise CheckFailed("VALUE_UNPARSEABLE", "the lower number is the larger one")
    return parsed


def one_of_two_units(ans: FieldAnswer, unit: str) -> tuple[FieldAnswer, str]:
    """ "850 kg/m3 | 53 lb/ft3" is one value in two units, and "3.4 | 3.4" the same number twice.

    Only if the program can convert each of them and they agree to 2 %, which rounding explains.
    The number in the item's own unit is kept. Returns the answer and what was compared."""
    values = ans.values or []
    if ans.kind not in ("MIN", "MAX", "SINGLE") or len(values) < 2:
        return ans, ""
    if len({clean(v.text) for v in values}) == 1:
        return ans.model_copy(update={"values": values[:1]}), ""
    units = [x for x in re.split(r"\s*[;|()]\s*|\s+/\s+|,\s+", clean(ans.unit_text)) if x]
    if len(units) != len(values):
        return ans, ""
    by = [conversion_of(u, unit) for u in units]
    read = [number(clean(v.text).replace(",", ".")) for v in values]
    same = [convert(x, k) for x, k in zip(read, by, strict=True) if x is not None and k]
    if len(same) != len(values) or max(same) - min(same) > abs(same[0]) * Decimal("0.02"):
        return ans, ""
    own = [i for i, u in enumerate(units) if u in UNIT_FORMS.get(unit, ())]
    metric = [i for i, u in enumerate(units) if u in ALT.get(unit, {})]
    i = (own or metric or [0])[0]
    told = " = ".join(f"{v.text} {u}" for v, u in zip(values, units, strict=True))
    chosen = {"values": [values[i]], "unit_text": units[i], "unit_code": None}
    return ans.model_copy(update=chosen), told


def _worth(view: RulesView, p: _Place, ans: FieldAnswer, around: _Around) -> None:
    """The model's opinion. The program's own reading of the words may still lower it."""
    p.authority = "GUARANTEED" if ans.worth == "GUARANTEE" else "UNDECLARED"
    if ans.worth != "TYPICAL":
        return
    said = clean(ans.worth_text)
    remark = any(
        _squeeze(said) in _squeeze(r.text)
        for r in view.doc.rows
        if r.index not in view.excluded and len([x for x in r.cells if x]) == 1
    )
    if said and (around.holds(said) or remark):
        p.authority = "TYPICAL"
    else:
        p.warn("WORTH_BY_MODEL", said[:40])


def _stands_in(view: RulesView, row: str, text: str) -> bool:
    """The words stand in that row, and the row does not speak of another product."""
    want = _squeeze(text)
    return len(want) >= 6 and any(
        row_id(r) == row and r.index not in view.excluded and want in _squeeze(r.text)
        for r in view.doc.rows
    )


def _covers(s: Statement, item: str) -> bool:
    return s.covers == "ALL_VALUES" or item in (s.item_ids or ())


def apply_statements(
    view: RulesView, reply: FieldReply
) -> tuple[list[FieldAnswer], list[dict[str, Any]]]:
    """Carry "for information only" over to every value it covers (ADR-066).

    The model finds and reads the statement; that it also holds for each value is left to the
    program. It only ever lowers the worth, and only for words that stand in the document.
    "Typical | Guaranteed" in one row are the titles of two columns, not a statement about both:
    there the answer of the model stays, which names its column (CA-153).
    Returns the answers, and the statements with the items they changed for the audit."""
    answers, told = list(reply.items), []
    for s in reply.statements:
        found, changed = _stands_in(view, s.row_id, s.text), []
        if found and s.meaning == "INFORMATION_ONLY":
            beside = [
                x for x in reply.statements if x.meaning == "PROMISE" and x.row_id == s.row_id
            ]
            for i, a in enumerate(answers):
                if any(_covers(x, a.item_id) for x in beside):
                    continue
                if (
                    _covers(s, a.item_id)
                    and a.answer == "STATED"
                    and a.worth in ("GUARANTEE", "NOT_DECLARED")
                ):
                    lower = {"worth": "TYPICAL", "worth_text": s.text}
                    answers[i] = a.model_copy(update=lower)
                    changed.append(a.item_id)
        told.append(s.model_dump() | {"found": found, "changed": changed})
    return answers, told


def leave_worth_open(
    view: RulesView, answers: Sequence[FieldAnswer], reply: FieldReply
) -> tuple[list[FieldAnswer], dict[str, Any] | None]:
    """The document holds "for reference only" or "without commitment", and the model still calls a
    value a guarantee.

    Neither is surely right: the remark may speak of other values. So nobody but a person says
    what the value is worth (ADR-067). A value whose own row, or whose column by name, promises it
    keeps its worth."""
    note = None
    for r in view.doc.rows:
        text = clean(" ".join(r.cells))
        remark = TYPICAL_NOTE.search(text) or NOT_A_CONTRACT.search(text)
        if remark and r.index not in view.excluded:
            note = r
            break
    if note is None:
        return list(answers), None
    rows = {row_id(r): r for r in view.doc.rows}
    promised = {
        i
        for s in reply.statements
        if s.meaning == "PROMISE" and s.covers == "SOME_VALUES"
        if _stands_in(view, s.row_id, s.text) and PROMISED.search(s.text)
        for i in s.item_ids or ()
    }
    out, changed = [], []
    for a in answers:
        row = rows.get(a.row_id or "")
        own = row is not None and (row is note or PROMISED.search(row.text))
        claimed = a.answer == "STATED" and a.worth == "GUARANTEE" and a.kind != "CATEGORY"
        if claimed and not own and a.item_id not in promised:
            a = a.model_copy(update={"worth": "NOT_DECLARED", "worth_text": None})
            changed.append(a.item_id)
        out.append(a)
    told = {"row_id": row_id(note), "text": clean(note.text)[:200], "by": "PROGRAM"}
    return out, told | {"changed": changed}


def _hide_explained(p: _Place, ans: FieldAnswer) -> None:
    """The words the model has explained. What is left and unknown becomes a warning."""
    worth = ans.worth_text if not TYPICAL.search(ans.worth_text or "") else None
    for said in (ans.name_text, ans.limit_text, ans.unit_text, ans.condition_text, worth):
        if not said or not re.search(r"[^\s\d]", said) or len(clean(said)) > 80:
            continue
        body = r"\s*".join(re.escape(x) for x in clean(said).split())
        for i, t in p.parts.items():
            p.parts[i] = re.sub(body, lambda m: MASK * len(m[0]), t, flags=re.I)


def check_fields(
    view: RulesView,
    names: Names,
    c: CtqSpec,
    ans: FieldAnswer,
    ranges: Mapping[str, PlausibleRange],
    forms: Mapping[str, re.Pattern[str]],
    marker: str,
    listed: Mapping[str, tuple[str, ...]],
) -> tuple[Extraction, list[tuple[str, str]]]:
    """The answer as a STATED extraction with its warnings, or ``CheckFailed``."""
    numeric = c.kind == "NUMERIC"
    if ans.kind is None or ans.worth is None or (ans.kind == "CATEGORY") == numeric:
        raise CheckFailed("ANSWER_INCOMPLETE", str(ans.kind))
    two = ""
    if numeric:
        ans, two = one_of_two_units(ans, c.unit)
    p, numbers = _place(view, ans, c)
    if two:
        p.warn("READ_AS", two)
    around = _around(view, p, numbers)
    base._check_owner(view, names, p, None)
    if numeric:
        # No conversion: whether the limit is meant for Fe or for Fe2O3 is a person's to say.
        if other := other_form_of_iron(c, [*p.cells, clean(ans.name_text)]):
            raise CheckFailed("OTHER_CHEMICAL_FORM", other[:60])
        _check_limit(view, p, ans, around, numbers)
        unit, by = _unit_or_choice(view, names, p, c, ans, around)
        parsed = _value(view, p, c, ans, numbers, unit, by)
        if len({n.col for n in numbers}) == 1:
            try:
                base._several_columns(view, names, p, c)
            except CheckFailed as why:
                p.warn("SEVERAL_COLUMNS", why.detail)
    else:
        parsed = base._parse(view, names, p, c, forms, listed)
    _worth(view, p, ans, around)
    name_row = base._check_name(view, names, p, c)
    if any(code == "NAME_NOT_FOUND" for code, _ in p.warnings) and around.holds(
        ans.name_text or ""
    ):
        p.warnings = [w for w in p.warnings if w[0] != "NAME_NOT_FOUND"]
        p.warn("NAME_BY_MODEL", clean(ans.name_text)[:60])
    base._check_owner(view, names, p, name_row)
    _hide_explained(p, ans)
    base._check_guarantee(view, p, c, parsed)
    base._check_wording(view, names, p, c, name_row)
    base._check_notes(view, p, c)
    base._check_elsewhere(view, names, p, c)
    return base.finish(view, p, c, parsed, name_row, ranges, marker), p.warnings


def text_of_row(view: RulesView, names: Names, c: CtqSpec, ans: FieldAnswer) -> dict[str, Any]:
    """The row, for an answer that failed one of ``AS_WRITTEN``. Raises if it is not ours."""
    p, _ = _place_or_row(view, ans, c)
    base._check_owner(view, names, p, None)
    quote = " ".join(x for x in p.cells if x)
    return {"where": p.row.where(), "quote": quote[: base._MAX_QUOTE]}


def _place_or_row(view: RulesView, ans: FieldAnswer, c: CtqSpec) -> tuple[_Place, Row]:
    row = next(r for r in view.doc.rows if row_id(r) == ans.row_id and any(r.cells))
    cells = [clean(x) for x in row.cells]
    if row.index in view.excluded and not base._names_only_our_product(view, row):
        raise CheckFailed("OTHER_PRODUCT_OR_LOT")
    if c.kind == "NUMERIC":
        col = next(_find(cells, w).col for w in ans.values or [])
    else:
        col = max(0, min((ans.values or [])[0].column - 1, len(cells) - 1))
    header = [clean(h) for h in row.header] if row.header else None
    if header is not None and len(header) != len(cells):
        header = None
    return _Place(row, cells, header, col, 0, 0, ""), row
