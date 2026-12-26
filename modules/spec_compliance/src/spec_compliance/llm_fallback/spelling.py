"""A second reading of a value whose spelling the strict parser does not know (CA-119).

Documents write "4mm2", "75-95", "1.0 x 1015" (a lost superscript) or "182.2mmx199mm±0.5mm".
Each rule below has one meaning only; anything else stays refused, such as a list of values or a
garbled sign. The result is parsed and checked like any other value, and always carries the
warning ``READ_AS`` with the reading, so a person compares it with the source.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Sequence
from decimal import Decimal

from spec_compliance.llm_fallback.wording import unit_forms
from spec_compliance.v3.reader import Row, clean
from spec_compliance.v3.register import CtqSpec
from spec_compliance.values import normalise_text

_N = r"\d+(?:\.\d+)?"
# "(120 °C, 3 min)", "(280-380 nm)": numbers with units of a test condition, and no sign.
_CONDITION = re.compile(
    rf"(?:(?:{_N}|nm|min|h|hrs?|hours?|s|°C|%|RH|UV|cycles)(?:[\s,;/~–-]|(?=\D)|(?<=\D))*)+",  # noqa: RUF001
    re.I,
)
_LAST_PARENTHESES = re.compile(r"^(.*\d.*?)\s*\(([^()]*)\)$")
_AREA = re.compile(r"(?<=\d)\s*mm2(?!\w)")
_PER_KELVIN = re.compile(r"%\s*/\s*°?\s*[KC](?!\w)")
_DIRECT_CURRENT = re.compile(r"(?<=\d)\s*V\s*DC$", re.I)
_POWER = re.compile(rf"({_N})\s*[x×*]\s*10\s?(\d)\s?(\d)(?!\d)", re.I)  # noqa: RUF001
_HYPHEN = re.compile(rf"^({_N})\s*-\s*({_N})(?!\d)(\s*mm2|[^\d-]*)$")
# "75%~90%", "3 mm - 4 mm": the unit after both numbers.
_UNIT_TWICE = re.compile(rf"^({_N})\s*(%|[a-zA-Zμ]+)\s*([~-])\s*({_N})\s*\2$")
# "TUV/UL:1500V": who approved the value; "△YI ≤5": the sign of the index itself.
_APPROVED_BY = re.compile(r"^(?:(?:TUV|TÜV|UL|IEC|CE)\s*/?\s*)+:\s*(?=\d)", re.I)
_INDEX_SIGN = re.compile(r"^[△Δ∆]\s*YI\s*:?\s*(?=[≥≤<>\d])", re.I)
_PERCENT_TOLERANCE = re.compile(rf"^({_N})\s*±\s*({_N})\s*%\s*([^\d%]*)$")
_SIDES = re.compile(rf"^({_N})\s*(?:mm)?\s*[x×*]\s*({_N})\s*(?:mm)?\s*±\s*({_N})\s*(?:mm)?$", re.I)  # noqa: RUF001


def _unit_key(text: str) -> str:
    text = re.sub(r"\s*\u030a\s*C", "°C", clean(text))  # the ring apart from its letter
    text = re.sub(r"(?<=[a-z])\s([23])$", r"\1", text)  # "kg/cm 2": the raised figure torn off
    text = re.sub(r"^gm(?=\s*/)", "g", re.sub(r"\s*/\s*", "/", text))  # "gm/cm3", "g /cm3"
    return re.sub(r"[\s*.·⋅]+", "·", text).replace("Ohm", "Ω").replace("ohm", "Ω")


def same_unit(hint: str, unit: str) -> str | None:
    """The known spelling of a unit column such as "Ω*cm" or "ohm cm"."""
    if unit == "%" and hint == "%T":
        return "%"  # per cent of transmitted light
    return next((f for f in unit_forms(unit) if _unit_key(f) == _unit_key(hint)), None)


_DEGREE_LETTER = re.compile(r"(?:[oO0º°˚]\s*)?C")


def cell_unit(text: str, unit: str) -> str | None:
    """As ``same_unit``, for a cell that holds nothing but a unit: "[oC]", "0C", "C".

    There a lone C beside a number is a temperature whose raised ring was lost. Only for a whole
    cell: "type C" in a title is not one."""
    text = re.sub(r"^\[([^\[\]]+)\]$", r"\1", clean(text)).strip()
    if unit == "degC" and _DEGREE_LETTER.fullmatch(text):
        return "°C"
    return same_unit(text, unit)


def unit_cell(row: Row, unit: str) -> str:
    """The unit from the only cell that is nothing but this unit, in a column without a title."""
    if not row.header or len(row.header) != len(row.cells):
        return ""
    cells = [x for h, x in zip(row.header, row.cells, strict=True) if x and not clean(h)]
    found = [f for x in cells if (f := cell_unit(x, unit))]
    return found[0] if len(found) == 1 else ""


_PERCENT_TITLE = re.compile(r"^%\s*(?:present|weight)?$|\((?:weight|wt\.?|mass)?\s*%\)", re.I)


def title_unit(rows: list[Row], row: Row, col: int, unit: str) -> str:
    """Per cent, if the title of the column, the table or its section says so.

    "Chemical composition (weight %)" gives the unit once for a whole table."""
    if unit != "%" or row.kind != "table":
        return ""
    titles = [row.section[-1]] if row.section else []
    if row.header and len(row.header) == len(row.cells):
        titles.append(row.header[col])
    for r in rows:
        if r.table == row.table and r.kind == "table" and r.index < row.index:
            filled = [x for x in r.cells if x]
            titles += filled if len(filled) == 1 else []
    return "%" if any(_PERCENT_TITLE.search(clean(t)) for t in titles) else ""


# "g/cm 3": the raised figure stands apart. "5...10" and "5…10" are ranges.
_POWER_APART = re.compile(r"(?<=[a-z]/)(mm|cm|m|in|ft)\s([23])(?!\d)")
_DOTS = re.compile(r"(?<=\d)\s*\.{2,3}\s*(?=\d)")
_THOUSANDS = re.compile(r"(?<![\d.,])([1-9]\d{0,2}(?:,\d{3})+)(?![\d,])")
_BOUND_LAST = re.compile(r"^(\d.*?)\s*\b(min|max)imum\.?$", re.I)
_FOOTNOTE = re.compile(r"(?<=\w)\s*[*†‡]+$")
# "130 Min Mpa": the limit word between the number and its unit.
_BOUND_INSIDE = re.compile(r"^(\d[\d.,]*)\s*\b(min|max)(?:imum)?\b\.?\s+([^\s\d]\S*)$", re.I)
# "3,8 - 4,3": decimal commas on both sides of a range. A list such as "25,30" is not one.
_COMMA_RANGE = re.compile(r"^(\d+),(\d{1,2})\s*([-–~])\s*(\d+),(\d{1,2})(?!\d)")  # noqa: RUF001
_APART = re.compile(r"(?<=\d)(?: \. ?| ?\. )(?=\d)")
_WORDS = ("one", "two", "three", "four", "five", "six")
_YEARS = re.compile(rf"\b({'|'.join(_WORDS)})(?=\s+(?:years?|months?)\b)", re.I)


def joined(text: str) -> str:
    """ "5 . 5" and "2 .5": a decimal point torn off its digits."""
    return _APART.sub(".", text)


def reread(text: str, c: CtqSpec, *, decimal_comma: bool = False) -> str:
    """``text`` in a spelling the parser knows; unchanged if no rule applies."""
    t = " ".join(unicodedata.normalize("NFKC", text).replace("−", "-").split())  # noqa: RUF001
    t = _APPROVED_BY.sub("", joined(t))
    if c.unit == "1":
        t = re.sub(r"(?<=\d)\s*\[-\]$", "", t)  # "60 [-]": no unit, said in brackets
    elif c.unit != "month":
        t = re.sub(r"(?<=\d)(\s*[^\W\d_]{2,})\.$", r"\1", t)  # "10 Mil."
    t = _FOOTNOTE.sub("", _DOTS.sub(" ~ ", _POWER_APART.sub(r"\1\2", t)))
    if not decimal_comma:
        t = _THOUSANDS.sub(lambda m: m[0].replace(",", ""), t)
    t = _BOUND_LAST.sub(lambda m: f"{m[2].lower()} {m[1]}", t)  # "5 minimum" is not 5 minutes
    if c.unit != "min":
        t = _BOUND_INSIDE.sub(lambda m: f"{m[2].lower()} {m[1]} {m[3]}", t)
    t = _COMMA_RANGE.sub(r"\1.\2 \3 \4.\5", t)
    if c.unit == "month":
        t = _YEARS.sub(lambda m: str(_WORDS.index(m[0].lower()) + 1), t)
    if ".DYI_" in c.ctq_id:
        t = _INDEX_SIGN.sub("", t)
    if m := _UNIT_TWICE.match(t):
        t = f"{m[1]}{m[3]}{m[4]} {m[2]}"
    if (m := _LAST_PARENTHESES.match(t)) and _CONDITION.fullmatch(m[2].strip()):
        t = m[1]
    if c.unit == "mm2":
        t = _AREA.sub(" mm2", t)  # "4mm2" as one word is not split by the parser
    elif c.unit == "%/degC":
        t = _PER_KELVIN.sub("%/°C", t)  # a difference of 1 K is a difference of 1 °C
    elif c.unit == "V":
        t = _DIRECT_CURRENT.sub(" V", t)
    elif c.unit == "ohm*cm":
        t = _POWER.sub(r"\1 × 10^\2\3", t)  # noqa: RUF001
    if (m := _HYPHEN.match(t)) and Decimal(m[1]) < Decimal(m[2]):
        t = f"{m[1]} ~ {m[2]}{m[3]}"
    elif c.unit != "%" and (m := _PERCENT_TOLERANCE.match(t)):
        tolerance = (Decimal(m[1]) * Decimal(m[2]) / 100).normalize()
        t = f"{m[1]} ± {tolerance:f} {m[3]}".strip()
    elif c.unit == "mm" and c.ctq_id.endswith((".LENGTH", ".WIDTH")):
        # Only a square: documents do not agree on which of two different sides is the length.
        m = _SIDES.match(t)
        if m and Decimal(m[1]) == Decimal(m[2]):
            t = f"{m[1]} ± {m[3]} mm"
    return t


_SCALE = re.compile(r"^(.*\d)\s*(HBW?|HR[ABC]|HV|Shore\s*(?:A|D|OO|00))$", re.I)


def without_scale(text: str, c: CtqSpec) -> str:
    """ "61 HB" of an item called "Brinell hardness" is 61. Another scale stays refused."""
    m = _SCALE.match(clean(text))
    if c.unit != "1" or m is None:
        return text
    mark = re.sub(r"\s+", " ", m[2].upper().replace("00", "OO"))
    mark = "HB" if mark == "HBW" else mark
    known = {"HB": "BRINELL", "HV": "VICKERS"}.get(mark, f"ROCKWELL {mark[-1]}")
    names = " | ".join((c.name, *c.aliases)).upper().replace("SHORE 00", "SHORE OO")
    same = re.search(rf"\b(?:{re.escape(mark)}|{known})\b", names)
    return m[1] if same else text


def one_category(text: str, form: re.Pattern[str]) -> str | None:
    """The only part of ``text`` that is a known form: "16 busbars, 12 pads", "IP68 (potted)",
    "EVA ENCAPSULANT", "polyolefin elastomer (POE)"."""
    text = re.sub(r"(?<=\w)\s+-\s+(?=T\d)", "-", clean(text))  # "6005A - T6"
    outside = re.sub(r"\s*\([^()]*\)", " ", text)
    for by_word, parts in (
        (False, re.split(r"\s*[,;]\s*", outside)),
        (True, outside.split()),
        (False, re.findall(r"\(([^()]*)\)", text)),
    ):
        known = {p.strip() for p in parts if form.fullmatch(normalise_text(p.strip()))}
        if by_word and any(not re.fullmatch(r"[^\W\d_]{2,}", p) for p in parts if p not in known):
            return None  # "V-0 -": more than names stands beside it
        if known:
            return known.pop() if len(known) == 1 else None
    return None


_FLAME_TEST = re.compile(r"\bUL\s*-?\s*94\s*[:,-]?\s*(?=5?V|H)", re.I)


def listed_category(text: str, allowed: Sequence[str]) -> str | None:
    """The one accepted value that ``text`` names: "Neutral-curing", "TYPE 304", "UL 94V-0".

    For items an administrator added: only the accepted values are known, so another type is
    never recognised. None if a second one or any other code or number stands beside it."""
    rest = _FLAME_TEST.sub(" ", re.sub(r"\s*\([^()]*\)", " ", clean(text)))
    found = []
    for a in sorted(allowed, key=len, reverse=True):
        rest, n = re.subn(rf"(?<![\w.]){re.escape(clean(a))}(?![\w.])", " ", rest, flags=re.I)
        found += [a] if n else []
    return found[0] if len(found) == 1 and not re.search(r"[\d/]", rest) else None
