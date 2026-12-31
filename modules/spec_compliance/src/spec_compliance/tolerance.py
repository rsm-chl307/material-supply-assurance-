"""A value with a different tolerance to each side: "300 mm -10, +30", "300 (+30/-10) mm".

Both parsers (``values`` and ``v3.values``) know one form, "300 (+30 / -10) mm". Documents write
the minus side first or last, with a comma, a slash or a space, with or without the unit after
each number, and in per cent of the value. ``one_form`` brings all of these into the known form.
"""

from __future__ import annotations

import re
from decimal import Decimal

_N = r"\d+(?:,\d{3})*(?:\.\d+)?(?!\d|[.,]\d)"  # the whole number, never a part of it
_MINUS = "-−–"  # noqa: RUF001
_U = r"(?!tol)[A-Za-z%°µμΩ℃][A-Za-z%°µμΩ℃/*^.·²³]{0,9}(?<!/)"
_TWO_SIDED = re.compile(
    rf"(?<![\w.,])(?P<value>[{_MINUS}]?{_N})(?P<gap>\s*(?P<unit>{_U})?\s*,?\s*"
    rf"(?:\b(?:tolerance|tol\.?)\s*:?\s*|公差\s*[::]?\s*)?[(\[]?\s*)"
    rf"(?P<s1>[+{_MINUS}])?\s*(?P<t1>{_N})\s*(?P<u1>{_U})?"
    rf"(?P<sep>\s*[/,;]\s*|\s*(?=[+{_MINUS}]))"
    rf"(?P<s2>[+{_MINUS}])?\s*(?P<t2>{_N})\s*(?P<close>[)\]])?\s*(?P<u2>{_U})?(?P<close2>[)\]])?"
)
_EVEN_PER_CENT = re.compile(
    rf"(?<![\w.,])(?P<value>{_N})\s*(?P<unit>{_U})?\s*,?\s*\(?\s*±\s*(?P<tol>{_N})\s*%\s*\)?"
)


def _number(text: str) -> Decimal:
    return Decimal(text.replace(",", ""))


def one_form(text: str, item_unit: str = "") -> str:
    """``text`` with its tolerance in the known form, or as it is if anything is unclear.

    ``item_unit``: the unit of the item if it is known. "300 -10%/+30%" of a length is a part of
    the 300; "20 -1/+2 %" of a percentage is not."""
    text = re.sub(rf"\+\s*/?\s*[{_MINUS}](?=\s*\d)", "±", text)
    even = _EVEN_PER_CENT.search(text)
    if even:
        unit = even["unit"] or ""
        if unit == "%" or (not unit and item_unit in ("", "%")):
            return text
        part = _number(even["value"]) * _number(even["tol"]) / 100
        new = f"{even['value']} ± {part.normalize():f} {unit}"
        return (text[: even.start()] + new + " " + text[even.end() :]).strip()

    m = _TWO_SIDED.search(text)
    if m is None:
        return text
    # One side is above and one below. A zero may stand without a sign: "300 0/-10".
    first, second = m["s1"], m["s2"]
    if first is None and (second is None or _number(m["t1"]) != 0 or not m["sep"].strip()):
        return text
    if second is None and (_number(m["t2"]) != 0 or not m["sep"].strip()):
        return text
    plus_first = first == "+" if first else second != "+"
    if first and second and plus_first == (second == "+"):
        return text  # "+10/+30": both limits are above the value
    if first and not plus_first and not m["gap"] and not m["sep"].strip():
        return text  # "300-10+30" may be a product code
    plus, minus = (m["t1"], m["t2"]) if plus_first else (m["t2"], m["t1"])

    unit, u1, u2 = m["unit"] or "", m["u1"] or "", m["u2"] or ""
    beside = u2 or u1
    if u1 and u2 and u1 != u2:
        return text
    if beside == "%" and unit != "%" and (unit or item_unit not in ("", "%")):
        value = abs(_number(m["value"].lstrip(_MINUS)))
        plus = f"{(value * _number(plus) / 100).normalize():f}"
        minus = f"{(value * _number(minus) / 100).normalize():f}"
    elif unit and beside and unit != beside:
        return text  # "200 h, -40/+85 °C": a time and a temperature
    else:
        unit = unit or beside
    new = f"{m['value']} (+{plus} / -{minus}) {unit}".strip()
    return text[: m.start()] + new + text[m.end() :]
