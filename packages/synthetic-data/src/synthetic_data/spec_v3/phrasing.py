# ruff: noqa: RUF001  (deliberate full-width, dash and multiplication glyphs)
"""How a value is written: comparator wording, units, number notation and locale nuisances.

Every function returns the text and the nuisance tags it applied, so truth records exactly what
the reader faces. Phrasings are drawn from forms observed in public documents (CA-052 §3, axis
E and G): "≥", "min.", "not less than", ">", ranges with en dash / tilde / "to", nominal ± tol,
decimal comma, full-width signs and several scientific notations.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field
from decimal import Decimal

UNIT_DISPLAY = {
    "um": "µm",
    "ohm*cm": "Ω·cm",
    "degC": "°C",
    "mm2": "mm²",
    "1": "",
    "month": "months",
    "%/degC": "%/°C",
    "deg": "°",
    "mohm": "mΩ",
    "Mohm": "MΩ",
}
# Alternative but equivalent units: (unit as written, factor applied to the canonical value).
ALT_UNITS: dict[str, tuple[str, Decimal]] = {
    "mm": ("µm", Decimal(1000)),
    "um": ("mm", Decimal("0.001")),
    "ppm": ("%", Decimal("0.0001")),
    "MPa": ("N/mm²", Decimal(1)),
    "mohm": ("Ω", Decimal("0.001")),
    "V": ("kV", Decimal("0.001")),
}


ALT_UNITS_ZH_FIX = {"µm": "μm", "N/mm²": "N/mm2"}


@dataclass(slots=True)
class Written:
    text: str
    unit_as_written: str | None = None
    lower_inclusive: bool = True
    upper_inclusive: bool = True
    nuisances: list[str] = field(default_factory=list)


@dataclass(slots=True)
class Style:
    """Per-document writing habits (drawn once per document from its tier)."""

    decimal_comma: bool = False
    full_width: bool = False
    sci: str = "E"  # E | x10 | star10
    strict_share: float = 0.0  # share of MIN/MAX written with strict > / <
    alt_unit_share: float = 0.0
    zh: bool = False


# Chinese-style documents use forms the CJK font can show (no micro sign, middle dot or ²).
UNIT_DISPLAY_ZH = {**UNIT_DISPLAY, "um": "μm", "ohm*cm": "Ω.cm", "mm2": "mm2"}


def display_unit(unit: str, zh: bool = False) -> str:
    return (UNIT_DISPLAY_ZH if zh else UNIT_DISPLAY).get(unit, unit)


def _num(text: str, style: Style, tags: list[str]) -> str:
    if "E" in text.upper():
        mant, _, exp = text.upper().partition("E")
        exp_i = int(exp)
        if style.sci == "x10":
            text = f"{mant}×10^{exp_i}"
            tags.append("NOTATION_VARIANT")
        elif style.sci == "star10":
            text = f"{mant}*10^{exp_i}"
            tags.append("NOTATION_VARIANT")
        else:
            text = f"{mant}E{exp_i}"
    if style.decimal_comma and "." in text:
        text = text.replace(".", ",")
        tags.append("DECIMAL_COMMA")
    return text


def _scale(text: str, factor: Decimal) -> str:
    value = Decimal(text) * factor
    return format(value.normalize(), "f")


def write(
    comparator: str,
    *,
    lower: str | None = None,
    upper: str | None = None,
    nominal: str | None = None,
    tol: str | None = None,
    allowed: tuple[str, ...] = (),
    text: str | None = None,
    unit: str = "",
    style: Style,
    rng: random.Random,
    unit_in_text: bool = True,
) -> Written:
    tags: list[str] = []
    shown_unit = display_unit(unit, style.zh)
    factor = Decimal(1)
    values = [v for v in (lower, upper, nominal) if v and "E" not in v.upper()]
    if unit in ALT_UNITS and rng.random() < style.alt_unit_share and _alt_ok(unit, values):
        shown_unit, factor = ALT_UNITS[unit]
        tags.append("ALT_UNIT")

    def n(v: str | None) -> str:
        assert v is not None
        return _num(_scale(v, factor) if factor != 1 and "E" not in v.upper() else v, style, tags)

    if style.zh and shown_unit in ALT_UNITS_ZH_FIX:
        shown_unit = ALT_UNITS_ZH_FIX[shown_unit]
    u = f" {shown_unit}" if shown_unit and shown_unit not in ("%", "°") else shown_unit
    if not unit_in_text:
        u = ""
    ge, le, tilde = ("≧", "≦", "～") if style.full_width else ("≥", "≤", "~")
    if style.full_width:
        tags.append("FULL_WIDTH")
    out = Written("", unit_as_written=shown_unit or None)
    if comparator == "MIN":
        if rng.random() < style.strict_share:
            out.lower_inclusive = False
            forms = [
                f"> {n(lower)}{u}",
                f"＞{n(lower)}{u}" if style.full_width else f">{n(lower)}{u}",
            ]
            tags.append("STRICT_BOUND")
        elif style.zh:
            forms = [f"{ge}{n(lower)}{u}", f"不小于{n(lower)}{u}"]
        else:
            forms = [
                f"{ge} {n(lower)}{u}",
                f"{n(lower)}{u} min.",
                f"min. {n(lower)}{u}",
                f"not less than {n(lower)}{u}",
            ]
    elif comparator == "MAX":
        if rng.random() < style.strict_share:
            out.upper_inclusive = False
            forms = [
                f"< {n(upper)}{u}",
                f"＜{n(upper)}{u}" if style.full_width else f"<{n(upper)}{u}",
            ]
            tags.append("STRICT_BOUND")
        elif style.zh:
            forms = [f"{le}{n(upper)}{u}", f"不大于{n(upper)}{u}"]
        else:
            forms = [
                f"{le} {n(upper)}{u}",
                f"{n(upper)}{u} max.",
                f"max. {n(upper)}{u}",
                f"not more than {n(upper)}{u}",
            ]
    elif comparator == "RANGE":
        forms = [
            f"{n(lower)}–{n(upper)}{u}",
            f"{n(lower)} {tilde} {n(upper)}{u}",
            f"{n(lower)} to {n(upper)}{u}",
            f"between {n(lower)} and {n(upper)}{u}",
        ]
    elif comparator == "NOMINAL_TOL":
        nn, tt = n(nominal), n(tol)
        forms = [
            f"{nn} ± {tt}{u}",
            f"{nn}{u}, tolerance ±{tt}{u}",
            f"{nn} (+{tt}/-{tt}){u}",
            f"{nn}{u} ±{tt}",
        ]
    elif comparator == "CATEGORICAL":
        forms = [" / ".join(allowed)]
        out.unit_as_written = None
    else:
        forms = [text or ""]
        out.unit_as_written = None
    out.text = forms[rng.randrange(len(forms))]
    out.nuisances = tags
    return out


def _alt_ok(unit: str, values: list[str]) -> bool:
    """Use an alternative unit only where a real document plausibly would (0.5 mm -> 500 µm)."""
    if unit == "mm":
        return bool(values) and all(abs(Decimal(v)) < 10 for v in values)
    return True


def measured_text(value: str, unit: str, style: Style, rng: random.Random) -> Written:
    tags: list[str] = []
    shown = display_unit(unit, style.zh)
    factor = Decimal(1)
    if unit in ALT_UNITS and rng.random() < style.alt_unit_share and _alt_ok(unit, [value]):
        shown, factor = ALT_UNITS[unit]
        shown = ALT_UNITS_ZH_FIX.get(shown, shown) if style.zh else shown
        tags.append("ALT_UNIT")
    v = _scale(value, factor) if factor != 1 and "E" not in value.upper() else value
    return Written(_num(v, style, tags), unit_as_written=shown or None, nuisances=tags)


def measured_text_as(value: str, unit: str, shown: str | None, style: Style) -> Written:
    """A measured value written in the unit ``shown`` (the register unit or its alternative).

    Used where a separate unit cell already fixes the unit of a value column.
    """
    tags: list[str] = []
    factor = Decimal(1)
    if unit in ALT_UNITS:
        alt, alt_factor = ALT_UNITS[unit]
        if shown in (alt, ALT_UNITS_ZH_FIX.get(alt, alt)):
            factor = alt_factor
            tags.append("ALT_UNIT")
    v = _scale(value, factor) if factor != 1 and "E" not in value.upper() else value
    return Written(_num(v, style, tags), unit_as_written=shown, nuisances=tags)
