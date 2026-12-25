"""Units of materials beyond the first five (0.7.0, ADR-053)."""

from __future__ import annotations

from decimal import Decimal

import pytest

from domain_contracts.spec import MeasureUnit
from spec_compliance.material_setup import READABLE_UNITS
from spec_compliance.units import convert, parse_unit
from spec_compliance.v3.values import ALT, UNIT_FORMS, parse_value
from spec_compliance.values import parse_value as parse_canonical


def point(text: str, unit: str, hint: str | None = None) -> str | None:
    p = parse_value(text, unit, "MIN", unit_hint=hint)[0]
    return f"{p.comparator} {(p.lower or p.upper or p.value or 0):f}" if p else None


@pytest.mark.parametrize(
    ("text", "unit", "want"),
    [
        ("10 g/10min", "g/10min", "POINT 10"),
        ("≥ 9.5 g/10 min", "g/10min", "MIN 9.5"),
        ("300 s/100mL", "s/100mL", "POINT 300"),
        ("max. 20 g/100g", "g/100g", "MAX 20"),
        ("12 Pa·s", "mPa*s", "POINT 12000"),
        ("≤ 14000 cP", "mPa*s", "MAX 14000"),
        ("2.4 GPa", "MPa", "POINT 2400"),
        ("230 GPa", "GPa", "POINT 230"),
        ("1200 kg/m³", "g/cm3", "POINT 1.2"),
        ("≥ 14 N/cm", "N/mm", "MIN 1.4"),
        ("0.5 kgf", "gf", "POINT 500"),
        ("≤ 0.162 Ω·g/m²", "ohm*g/m2", "MAX 0.162"),
        ("400 Micron", "mm", "POINT 0.4"),
        ("0.8 g/m", "tex", "POINT 800"),
        # a unit that cannot be converted is never taken for the item's own
        ("65 J/m", "kJ/m2", None),
        ("30 ksi", "MPa", None),
    ],
)
def test_written_units(text: str, unit: str, want: str | None) -> None:
    assert point(text, unit) == want


@pytest.mark.parametrize(
    ("text", "hint", "want"),
    [
        ("30 min", None, "POINT 30"),  # a time, never "at least 30"
        ("≥ 10 min", None, "MIN 10"),
        ("min. 10 min", None, "MIN 10"),
        ("max. 30 minutes", None, "MAX 30"),
        ("2 h", None, "POINT 120"),
        ("10", "min", "POINT 10"),
        ("10 min", "min", None),  # in a column of minutes this may be a minimum
    ],
)
def test_minutes_are_no_minimum(text: str, hint: str | None, want: str | None) -> None:
    assert point(text, "min", hint) == want


def test_every_readable_unit_survives_the_rule_engine() -> None:
    assert {"g/m2", "GPa", "mPa*s", "g/10min", "s/100mL", "min", "tex"} <= set(READABLE_UNITS)
    for unit in READABLE_UNITS:
        if unit in ("1", "min"):
            continue
        p = parse_canonical(f">= 12.5 {unit}")
        assert p.lower == Decimal("12.5") and p.unit_text is not None
        assert parse_unit(p.unit_text) is MeasureUnit(unit), unit


def test_factors_agree_with_the_rule_engine() -> None:
    """The two tables of factors must not drift apart."""
    checked = 0
    for unit, forms in ALT.items():
        for form, factor in forms.items():
            try:
                source = parse_unit(form)
            except ValueError:
                continue  # known to the reader only
            assert convert(Decimal(1), source, MeasureUnit(unit)) == factor, (form, unit)
            checked += 1
    assert checked >= 12
    assert set(ALT) <= set(UNIT_FORMS)
