"""Second reading of a value: each spelling has one meaning, everything else stays as it is."""

from __future__ import annotations

import re

import pytest

from spec_compliance.llm_fallback.spelling import (
    one_category,
    reread,
    same_unit,
    title_unit,
    unit_cell,
)
from spec_compliance.v3.reader import Row
from spec_compliance.v3.register import CtqSpec


def ctq(unit: str, item: str = "X.ITEM") -> CtqSpec:
    return CtqSpec(item, "X", "Item", ("Item",), "NUMERIC", "MIN", unit, frozenset())


@pytest.mark.parametrize(
    ("unit", "text", "want"),
    [
        ("%", "75-95", "75 ~ 95"),
        ("mm", "0.4 - 0.8", "0.4 ~ 0.8"),
        ("um", "10- 25μm", "10 ~ 25μm"),
        ("mm2", "4mm2", "4 mm2"),
        ("V", "1500V DC", "1500 V"),
        ("%/degC", "-0.30%/°K", "-0.30%/°C"),
        ("%/degC", "-0.34%/ °C", "-0.34%/°C"),
        ("ohm*cm", "≥1.0 × 1015 Ω·cm", "≥1.0 × 10^15 Ω·cm"),
        ("ohm*cm", "≥ 1*1015", "≥ 1 × 10^15"),
        ("um", "130±10%μm", "130 ± 13 μm"),
        ("%", "≤1.5% (120 °C, 3 min)", "≤1.5%"),
        ("%", "75%~90%", "75~90 %"),
        ("mm2", "4-6mm2", "4 ~ 6 mm2"),
        ("V", "TUV/UL:1500V", "1500V"),
        ("ohm*cm", "≥ 1 × 10 1 5 Ω·cm", "≥ 1 × 10^15 Ω·cm"),
    ],
)
def test_known_spellings(unit: str, text: str, want: str) -> None:
    assert reread(text, ctq(unit)) == want


@pytest.mark.parametrize(
    ("unit", "text"),
    [
        ("%", "95-75"),  # falling: not a range
        ("%", "5-3-2"),
        ("%", "-5"),
        ("A", "20A, 25A, 30A"),
        ("A", "A:14A(20A diode) B:18A(25A diode)"),
        ("mm", "3,2mm and 4,0mm"),
        ("%", ";:::: 91"),
        ("mm", "6.0 m (customizable)"),
        ("%", "≥ 90 % (min. 85 %)"),
        ("%", "≥ 90 % (± 2 %)"),
        ("%", "≥ 90 % (rear 85 %)"),
        ("mm", "1.0 × 1015 mm"),  # only a resistivity is written with a power of ten
        ("%", "93 ± 2 %"),
        ("mm2", "2 4 mm2"),
    ],
)
def test_everything_else_is_left_alone(unit: str, text: str) -> None:
    assert reread(text, ctq(unit)) == text


@pytest.mark.parametrize(
    ("item", "text", "want"),
    [
        ("CE.LENGTH", "182.2mmx182.2mm±0.5mm", "182.2 ± 0.5 mm"),
        ("CE.WIDTH", "182.2 × 182.2 ± 0.5", "182.2 ± 0.5 mm"),
        ("CE.LENGTH", "182.2mmx210mm±0.5mm", None),  # which side is the length?
        ("JB.CABLE_LENGTH", "182mmx182mm±0.5mm", None),
        ("CE.LENGTH", "210*210±0.25Φ295mm", None),
    ],
)
def test_sides(item: str, text: str, want: str | None) -> None:
    assert reread(text, ctq("mm", item)) == (want or text)


def test_units() -> None:
    assert same_unit("Ω*cm", "ohm*cm") and same_unit("ohm cm", "ohm*cm")
    assert same_unit("Ω", "ohm*cm") is None and same_unit("kV", "%") is None
    row = Row(1, ["Shrinkage", "%", "ISO 1", "≤ 3"], "table", header=["", "", "", "EP1"])
    assert (unit_cell(row, "%"), unit_cell(row, "mm")) == ("%", "")
    row.header = ["", "Yield", "", "EP1"]  # a column with a title of its own
    assert unit_cell(row, "%") == ""


@pytest.mark.parametrize(
    ("text", "want"),
    [
        ("IP68(In potting)", "IP68"),
        ("16BB, 12 pads", "16BB"),
        ("IP65/IP68(1m,1h)", None),
        ("IP65, IP68", None),
        ("splash-proof", None),
        ("rated IP68", "IP68"),
        ("box (IP68)", "IP68"),
        ("IP68 -", None),
        ("IP68 or IP65", None),
    ],
)
def test_one_category(text: str, want: str | None) -> None:
    assert one_category(text, re.compile(r"IP\d{2}|\d{1,2}BB")) == want


def test_index_sign() -> None:
    assert reread("△YI ≤5", ctq("1", "EN.DYI_UV")) == "≤5"
    assert reread("△YI ≤5", ctq("1", "EN.OTHER")) == "△YI ≤5"


def test_per_cent_in_a_title() -> None:
    head = Row(0, ["Composition (weight %)", "", ""], "table", table=1)
    row = Row(1, ["", "Mg", "0.45"], "table", table=1)
    assert title_unit([head, row], row, 2, "%") == "%"
    assert title_unit([head, row], row, 2, "ppm") == ""
    assert title_unit([Row(0, ["Composition"], "table", table=1), row], row, 2, "%") == ""
