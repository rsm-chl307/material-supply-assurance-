"""A second reading of a value whose spelling the strict parser does not know (CA-119).

Documents write "4mm2", "75-95", "1.0 x 1015" (a lost superscript) or "182.2mmx199mm±0.5mm".
Each rule below has one meaning only; anything else stays refused, such as a list of values or a
garbled sign. The result is parsed and checked like any other value, and always carries the
warning ``READ_AS`` with the reading, so a person compares it with the source.
"""

from __future__ import annotations

import re
import unicodedata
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
_POWER = re.compile(rf"({_N})\s*[x×*]\s*10\s?(\d{{2}})(?!\d)", re.I)  # noqa: RUF001
_HYPHEN = re.compile(rf"^({_N})\s*-\s*({_N})(?!\d)([^\d-]*)$")
_PERCENT_TOLERANCE = re.compile(rf"^({_N})\s*±\s*({_N})\s*%\s*([^\d%]*)$")
_SIDES = re.compile(rf"^({_N})\s*(?:mm)?\s*[x×*]\s*({_N})\s*(?:mm)?\s*±\s*({_N})\s*(?:mm)?$", re.I)  # noqa: RUF001


def _unit_key(text: str) -> str:
    return re.sub(r"[\s*.·⋅]+", "·", clean(text)).replace("Ohm", "Ω").replace("ohm", "Ω")


def same_unit(hint: str, unit: str) -> str | None:
    """The known spelling of a unit column such as "Ω*cm" or "ohm cm"."""
    return next((f for f in unit_forms(unit) if _unit_key(f) == _unit_key(hint)), None)


def unit_cell(row: Row, unit: str) -> str:
    """The unit from the only cell that is nothing but this unit, in a column without a title."""
    if not row.header or len(row.header) != len(row.cells):
        return ""
    cells = [x for h, x in zip(row.header, row.cells, strict=True) if x and not clean(h)]
    found = [f for x in cells if (f := same_unit(x, unit))]
    return found[0] if len(found) == 1 else ""


def reread(text: str, c: CtqSpec) -> str:
    """``text`` in a spelling the parser knows; unchanged if no rule applies."""
    t = " ".join(unicodedata.normalize("NFKC", text).replace("−", "-").split())  # noqa: RUF001
    if (m := _LAST_PARENTHESES.match(t)) and _CONDITION.fullmatch(m[2].strip()):
        t = m[1]
    if c.unit == "mm2":
        t = _AREA.sub(" mm2", t)  # "4mm2" as one word is not split by the parser
    elif c.unit == "%/degC":
        t = _PER_KELVIN.sub("%/°C", t)  # a difference of 1 K is a difference of 1 °C
    elif c.unit == "V":
        t = _DIRECT_CURRENT.sub(" V", t)
    elif c.unit == "ohm*cm":
        t = _POWER.sub(r"\1 × 10^\2", t)  # noqa: RUF001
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


def one_category(text: str, form: re.Pattern[str]) -> str | None:
    """The only part of ``text`` that is a known form: "16 busbars, 12 pads", "IP68 (potted)"."""
    parts = re.split(r"\s*[,;]\s*", re.sub(r"\s*\([^()]*\)", " ", clean(text)))
    known = {p.strip() for p in parts if form.fullmatch(normalise_text(p.strip()))}
    return known.pop() if len(known) == 1 else None
