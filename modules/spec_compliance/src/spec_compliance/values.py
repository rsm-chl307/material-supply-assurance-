"""Parse written values ("3.2 ± 0.2 mm", "≥ 91.5 %", "<0.5 ppm", "typ. 93.5%") into intervals.

Used for both specification limits and declared / measured values; every numeric form becomes a
``ParsedValue`` whose ``interval()`` is what the rule engine compares.

Conventions (documented assumptions, PROJECT_SCOPE.md §5.2 English source documents):

* ``,`` followed by exactly three digits is a thousands separator ("1,000 h"). Any other comma
  between digits ("3,2") is an **ambiguous number** and is refused, never guessed.
* ``min`` / ``max`` after a unit ("0.5 mm max") is a qualifier; ``30 min`` alone is minutes.
* ``typ.``, ``typical``, ``approx.`` and ``nominal`` without a tolerance give TYPICAL — never a
  limit.
* ``>`` / ``<`` are exclusive bounds; ``≥`` / ``≤`` / ``min`` / ``max`` are inclusive.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from enum import StrEnum

from spec_compliance.tolerance import one_form


class Shape(StrEnum):
    POINT = "POINT"
    MIN = "MIN"
    MAX = "MAX"
    RANGE = "RANGE"
    NOMINAL_TOL = "NOMINAL_TOL"
    TYPICAL = "TYPICAL"


class ValueParseError(ValueError):
    def __init__(self, code: str, text: str) -> None:
        super().__init__(f"{code}: {text!r}")
        self.code = code  # "NON_NUMERIC_VALUE" | "AMBIGUOUS_NUMBER"


@dataclass(frozen=True, slots=True)
class Interval:
    lower: Decimal | None
    upper: Decimal | None
    lower_inclusive: bool = True
    upper_inclusive: bool = True


@dataclass(frozen=True, slots=True)
class ParsedValue:
    shape: Shape
    unit_text: str | None
    lower: Decimal | None = None
    upper: Decimal | None = None
    lower_inclusive: bool = True
    upper_inclusive: bool = True
    nominal: Decimal | None = None
    tol_minus: Decimal | None = None
    tol_plus: Decimal | None = None

    def interval(self) -> Interval | None:
        """None for TYPICAL (a typical value is not a bound or a measurement interval)."""
        if self.shape is Shape.TYPICAL:
            return None
        if self.shape is Shape.NOMINAL_TOL:
            assert self.nominal is not None and self.tol_minus is not None
            assert self.tol_plus is not None
            return Interval(self.nominal - self.tol_minus, self.nominal + self.tol_plus)
        return Interval(self.lower, self.upper, self.lower_inclusive, self.upper_inclusive)


_SUPERSCRIPT = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺", "0123456789-+")
_NUM = r"[-+]?\d+(?:,\d+)*(?:\.\d+)?(?:\s*(?:[eE][-+]?\d+|[x×*]\s*10\s*\^\s*[-+]?\d+))?"
_UNIT = (
    r"[A-Za-z%°µμΩ℃][A-Za-z0-9%°µμΩ℃/*^.·\-]*(?:\s*[·*/]\s*[A-Za-z0-9^]+)*"
    r"(?:\([A-Za-z]+[*·][A-Za-z]+\))?"  # "W/(m*K)"
)

_PREFIXES: tuple[tuple[str, Shape, bool], ...] = (
    ("not less than", Shape.MIN, True),
    ("no less than", Shape.MIN, True),
    ("at least", Shape.MIN, True),
    ("minimum", Shape.MIN, True),
    ("min.", Shape.MIN, True),
    ("min", Shape.MIN, True),
    (">=", Shape.MIN, True),
    ("≥", Shape.MIN, True),
    (">", Shape.MIN, False),
    ("not more than", Shape.MAX, True),
    ("no more than", Shape.MAX, True),
    ("maximum", Shape.MAX, True),
    ("max.", Shape.MAX, True),
    ("max", Shape.MAX, True),
    ("up to", Shape.MAX, True),
    ("<=", Shape.MAX, True),
    ("≤", Shape.MAX, True),
    ("<", Shape.MAX, False),
    ("typical", Shape.TYPICAL, True),
    ("typ.", Shape.TYPICAL, True),
    ("typ", Shape.TYPICAL, True),
    ("approx.", Shape.TYPICAL, True),
    ("approx", Shape.TYPICAL, True),
    ("approximately", Shape.TYPICAL, True),
    ("nominal", Shape.TYPICAL, True),
    ("~", Shape.TYPICAL, True),
)
_SUFFIXES: tuple[tuple[str, Shape], ...] = (
    ("or more", Shape.MIN),
    ("or above", Shape.MIN),
    ("minimum", Shape.MIN),
    ("min.", Shape.MIN),
    ("min", Shape.MIN),
    ("or less", Shape.MAX),
    ("or below", Shape.MAX),
    ("maximum", Shape.MAX),
    ("max.", Shape.MAX),
    ("max", Shape.MAX),
    ("typical", Shape.TYPICAL),
    ("typ.", Shape.TYPICAL),
    ("typ", Shape.TYPICAL),
)


def _prep(text: str) -> str:
    # A superscript run is an exponent: "10¹⁵" -> "10^15" (plain "x 100" is not touched).
    t = re.sub(r"[⁰¹²³⁴⁵⁶⁷⁸⁹⁻⁺]+", lambda m: "^" + m.group(0).translate(_SUPERSCRIPT), text)
    t = one_form(unicodedata.normalize("NFKC", t))
    t = t.replace("−", "-").replace("–", "~").replace("—", "~").replace("～", "~")
    t = re.sub(r"\s+", " ", t).strip()
    return t


def _num(text: str, original: str) -> Decimal:
    t = text.replace(" ", "")
    for m in re.finditer(r"\d,(\d+)", t):
        if len(m.group(1)) != 3:
            raise ValueParseError("AMBIGUOUS_NUMBER", original)
    t = t.replace(",", "")
    sci = re.match(r"^([-+]?[\d.]+)[x×*]10\^([-+]?\d+)$", t)
    if sci:
        t = f"{sci.group(1)}E{sci.group(2)}"
    try:
        value = Decimal(t)
    except InvalidOperation:
        raise ValueParseError("NON_NUMERIC_VALUE", original) from None
    if not value.is_finite():
        raise ValueParseError("NON_NUMERIC_VALUE", original)
    return value


def _unit(*candidates: str | None) -> str | None:
    units = [c.strip() for c in candidates if c and c.strip()]
    if not units:
        return None
    if len(set(units)) > 1:
        raise ValueParseError("NON_NUMERIC_VALUE", " / ".join(units))  # mixed units
    return units[0]


def parse_value(text: str) -> ParsedValue:
    """Parse one written value. Raises ``ValueParseError``."""
    s = _prep(text)
    low = s.lower()
    qualifier: tuple[Shape, bool] | None = None
    for word, shape, inclusive in _PREFIXES:
        if low.startswith(word) and (
            not word[-1].isalpha() or len(low) == len(word) or not low[len(word)].isalpha()
        ):
            qualifier = (shape, inclusive)
            s = s[len(word) :].strip(" :")
            break
    if qualifier is None:
        for word, shape in _SUFFIXES:
            if low.endswith(" " + word):
                head = s[: -len(word)].strip()
                # "30 min" (minutes) has no unit before the suffix: keep it as a unit.
                if re.fullmatch(rf"{_NUM}", head) and word.startswith("min"):
                    break
                qualifier = (shape, True)
                s = head
                break
    if not re.search(r"\d", s):
        raise ValueParseError("NON_NUMERIC_VALUE", text)

    def fm(pattern: str) -> re.Match[str] | None:
        return re.fullmatch(pattern, s)

    tol = fm(rf"(?P<n>{_NUM})\s*(?P<u1>{_UNIT})?\s*±\s*(?P<t>{_NUM})\s*(?P<u2>{_UNIT})?")
    if tol:
        t = _num(tol["t"], text)
        return ParsedValue(
            Shape.NOMINAL_TOL,
            _unit(tol["u1"], tol["u2"]),
            nominal=_num(tol["n"], text),
            tol_minus=abs(t),
            tol_plus=abs(t),
        )
    asym = fm(
        rf"(?P<n>{_NUM})\s*(?P<u1>{_UNIT})?\s*\(?\s*\+\s*(?P<p>\d[\d.,]*)\s*/?\s*"
        rf"-\s*(?P<m>\d[\d.,]*)\s*\)?\s*(?P<u2>{_UNIT})?"
    )
    if asym:
        return ParsedValue(
            Shape.NOMINAL_TOL,
            _unit(asym["u1"], asym["u2"]),
            nominal=_num(asym["n"], text),
            tol_minus=_num(asym["m"], text),
            tol_plus=_num(asym["p"], text),
        )
    rng = fm(rf"(?P<a>{_NUM})\s*(?P<u1>{_UNIT})?\s*(?:~|to|-)\s*(?P<b>{_NUM})\s*(?P<u2>{_UNIT})?")
    if rng:
        lo, hi = _num(rng["a"], text), _num(rng["b"], text)
        if lo > hi:
            raise ValueParseError("NON_NUMERIC_VALUE", text)
        if qualifier is not None:
            raise ValueParseError("NON_NUMERIC_VALUE", text)  # "max 1-2" is not meaningful
        return ParsedValue(Shape.RANGE, _unit(rng["u1"], rng["u2"]), lower=lo, upper=hi)
    point = fm(rf"(?P<n>{_NUM})\s*(?P<u>{_UNIT}|1)?")
    if not point:
        raise ValueParseError("NON_NUMERIC_VALUE", text)
    value = _num(point["n"], text)
    unit = _unit(point["u"])
    if qualifier is None:
        return ParsedValue(Shape.POINT, unit, lower=value, upper=value)
    shape, inclusive = qualifier
    if shape is Shape.MIN:
        return ParsedValue(Shape.MIN, unit, lower=value, lower_inclusive=inclusive)
    if shape is Shape.MAX:
        return ParsedValue(Shape.MAX, unit, upper=value, upper_inclusive=inclusive)
    return ParsedValue(Shape.TYPICAL, unit, nominal=value)


def normalise_text(value: str) -> str:
    """Canonical form for categorical comparison (case, width and whitespace insensitive)."""
    return re.sub(r"\s+", " ", unicodedata.normalize("NFKC", value)).strip().upper()
