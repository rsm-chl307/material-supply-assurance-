"""The units an answer may choose from (ADR-067).

Suppliers spell units in ways no list foresees ("p. cent en masse", a lost raised figure). The
model knows what such a spelling means but must not calculate. So it picks one entry of this list
beside the words it copied, and the program converts with its own factor. A person always sees
the words and the unit they were taken for.
"""

from __future__ import annotations

import re
import unicodedata
from decimal import Decimal
from functools import cache

from spec_compliance.v3.reader import clean
from spec_compliance.v3.values import ALT, ASKED, UNIT_FORMS

OTHER = "OTHER"
SCALE = "NO_UNIT_OR_SCALE_OF_THE_ITEM"  # items without a unit, such as a hardness of one scale
Conversion = tuple[Decimal, Decimal]  # value * factor + offset

# Only for a choice or to compare two units; the parser of the rules does not know them.
_MORE: dict[str, dict[str, tuple[str, str]]] = {
    "degC": {"°F": ("0.5555555556", "-17.7777777778"), "K": ("1", "-273.15")},
    "%": {"ppm": ("0.0001", "0")},
    "W/(m*K)": {
        "cal/(cm·s·°C)": ("418.4", "0"),
        "kcal/(m·h·°C)": ("1.163", "0"),
        "BTU/(h·ft·°F)": ("1.730735", "0"),
        "BTU·in/(h·ft²·°F)": ("0.1442279", "0"),
    },
    "kV/mm": {"V/m": ("0.000001", "0")},
    "MPa": {"lb/in2": ("0.006894757", "0"), "Pa": ("0.000001", "0")},
    "N/mm": {
        "N/25mm": ("0.04", "0"),
        "g/25mm": ("0.000392266", "0"),
        "kgf/25mm": ("0.392266", "0"),
        "oz/in": ("0.01094540", "0"),
    },
    "N/cm": {
        "N/mm": ("10", "0"),
        "N/m": ("0.01", "0"),
        "N/25mm": ("0.4", "0"),
        "kgf/cm": ("9.80665", "0"),
        "lb/in": ("1.751268", "0"),
        "oz/in": ("0.1094540", "0"),
    },
    "mm": {"cm": ("10", "0"), "m": ("1000", "0")},
    "kJ/m2": {"J/m2": ("0.001", "0"), "kgf·cm/cm2": ("0.980665", "0")},
    "A": {"mA": ("0.001", "0")},
    "W": {"kW": ("1000", "0")},
}


@cache
def choices(unit: str) -> dict[str, Conversion]:
    """One spelling for every unit that can be converted to ``unit``, the item's own first."""
    if unit in ("", "1"):
        return {SCALE: (Decimal(1), Decimal(0))}
    own = UNIT_FORMS.get(unit, ())
    out: dict[str, Conversion] = {own[0]: (Decimal(1), Decimal(0))} if own else {}
    for table in (ALT, ASKED):
        for form, factor in table.get(unit, {}).items():
            if factor not in {f for f, _ in out.values()}:
                out[form] = (factor, Decimal(0))
    for form, (factor_, offset) in _MORE.get(unit, {}).items():
        new = (Decimal(factor_), Decimal(offset))
        if new not in out.values():
            out[form] = new
    return out


def offered(unit: str) -> list[str]:
    return [*choices(unit), OTHER]


def _key(text: str) -> str:
    text = unicodedata.normalize("NFKC", clean(text)).lower()
    return re.sub(r"[\s·.*⋅()]+", "", text).replace("lbs", "lb").replace("lbf", "lb")


def conversion_of(text: str, unit: str) -> Conversion | None:
    """The conversion of a unit as written, or None if it is not surely one of ours."""
    zero = Decimal(0)
    exact: dict[str, Conversion] = {f: (Decimal(1), zero) for f in UNIT_FORMS.get(unit, ())}
    for table in (ALT, ASKED):
        exact |= {f: (x, zero) for f, x in table.get(unit, {}).items() if f not in exact}
    exact |= {
        f: (Decimal(a), Decimal(b)) for f, (a, b) in _MORE.get(unit, {}).items() if f not in exact
    }
    if clean(text) in exact:
        return exact[clean(text)]
    # "Lb/ft3": without case, unless that makes two units of it ("mPa" and "MPa").
    key, first = _key(text), clean(text)[:1]
    found = {
        c
        for f, c in exact.items()
        if _key(f) == key and not (first in "mM" and f[0] in "mM" and first != f[0])
    }
    return found.pop() if len(found) == 1 else None


_POWER = re.compile(r"^(-?\d+(?:\.\d+)?)\s*[x×*]\s*10\s*\^\s*(-?\d{1,2})$", re.I)  # noqa: RUF001


def number(text: str) -> Decimal | None:
    """A plain number or "15 x 10^6". A power without its sign may have lost it: None."""
    t = text.strip()
    if m := _POWER.match(t):
        return Decimal(m[1]).scaleb(int(m[2]))
    return Decimal(t) if re.fullmatch(r"[-+]?\d+(?:\.\d+)?", t) else None


def convert(value: Decimal, by: Conversion, *, difference: bool = False) -> Decimal:
    """``difference``: a tolerance has no zero point, so the offset does not belong to it."""
    out = value * by[0] + (Decimal(0) if difference else by[1])
    return Decimal(f"{out:.6g}") if by[0] != 1 or by[1] else out
