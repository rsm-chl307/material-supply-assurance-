"""Extractor 0.5.0 (ADR-048): layouts seen in real backsheet sheets (CA-107, M3).

The texts are written for the test; the layouts are those of the documents."""

from __future__ import annotations

from collections.abc import Sequence
from decimal import Decimal

import pytest

from spec_compliance.v3.extract import Extraction, Extractor, Query
from spec_compliance.v3.names import Names
from spec_compliance.v3.reader import Document, Row
from spec_compliance.v3.register import CtqSpec, FamilySpec, skeleton
from spec_compliance.v3.values import is_unit, parse_value


def item(ctq: str, name: str, unit: str, *more: str, comparator: str = "MIN") -> CtqSpec:
    return CtqSpec(ctq, "BS", name, (name, *more), "NUMERIC", comparator, unit, frozenset())


ITEMS = (
    item("MD", "Tensile strength (MD)", "MPa", "拉伸强度 Tensile strength(MD)"),
    item("TD", "Tensile strength (TD)", "MPa", "拉伸强度 Tensile strength(TD)"),
    item("BREAKDOWN", "Breakdown voltage", "V", "击穿电压 Breakdown voltage"),
    item("PEEL", "Peel strength", "N/cm"),
    item("SHRINK", "Heat shrinkage", "%", comparator="MAX"),
)
HEAD = ["项 目 Item", "单 位 Unit", "引用标准 Reference standard", "数 值 Value"]
STD = "GB/T 13542.2-2009"


def read(
    rows: Sequence[Sequence[str]], head: list[str] | None = None, items: Sequence[CtqSpec] = ITEMS
) -> dict[str, Extraction]:
    body = [Row(0, list(r), "table", page=1, table=1, header=head) for r in rows]
    if head:
        body.insert(0, Row(0, head, "table", page=1, table=1, header=head, is_header=True))
    for i, r in enumerate(body):
        r.index = i
    family = FamilySpec("BS", "BS", "Backsheet", "", {"STANDARD": "Backsheet"}, tuple(items))
    query = Query({"BS": "STANDARD"}, "AB-100", "SUPPLIER_DATASHEET")
    found = Extractor({"BS": family}).extract(Document("x", "pdf", body), query)
    return {x.ctq_id: x for x in found}


def lower(x: Extraction) -> str | None:
    return x.value["lower"] if x.status == "STATED" and x.value else None


def test_the_quoted_standard_is_not_the_value() -> None:
    got = read([["拉伸强度 Tensile strength(MD)", "N/mm2", STD, "≥120"]], HEAD)
    assert lower(got["MD"]) == "120"


def test_a_table_that_goes_on_without_its_header() -> None:
    got = read(
        [
            ["击穿电压 Breakdown voltage", "", "kV", STD, "≥18"],
            ["Peel strength", "", "N/10mm", "GB/T 2790-1995", "≥45"],
        ]
    )
    assert (lower(got["BREAKDOWN"]), lower(got["PEEL"])) == ("18000", "45")


@pytest.mark.parametrize("unit", ["N/15mm", "N/1.5cm", "kN/m", "g/m2"])
def test_a_unit_that_cannot_be_converted_goes_to_a_person(unit: str) -> None:
    assert read([["Peel strength", "", unit, STD, "≥45"]])["PEEL"].status == "NEEDS_REVIEW"
    assert read([["Peel strength", f"≥ 45{unit}"]])["PEEL"].status == "NEEDS_REVIEW"


def test_names_in_two_languages_may_touch() -> None:
    got = read([["拉伸强度Tensile strength(TD)", "N/mm2", STD, "≥110"]], HEAD)
    assert (lower(got["TD"]), got["MD"].status) == ("110", "NOT_STATED")


def test_the_place_of_a_name_is_found_where_scripts_touch() -> None:
    for text in ("拉伸强度Tensile strength(MD)≥120", "拉伸强度 Tensile strength(MD)≥120"):
        ((start, end, ids),) = Names(ITEMS).find(text)
        assert (start, ids) == (0, frozenset({"MD"}))
        assert text[end:].lstrip(")") == "≥120"
    ((start, end, _),) = Names([item("T", "厚度", "mm")]).find("厚度Thickness")
    assert (start, end) == (0, 2)
    ((start, end, _),) = Names([item("T", "Thickness", "mm")]).find("厚度Thickness")
    assert (start, end) == (2, 11)
    assert skeleton("厚度Bow") == skeleton("厚度 Bow")


@pytest.mark.parametrize("cell", ["MD ≥100, TD≥ 80", "MD: ≥100 TD: ≥80", "TD ≥80; MD ≥100"])
def test_two_directions_in_one_cell(cell: str) -> None:
    got = read([["Tensile strength", "MPa", cell]], ["Properties", "Units", "Parameter"])
    assert (lower(got["MD"]), lower(got["TD"])) == ("100", "80")


def test_two_directions_for_one_item_are_a_question() -> None:
    one = [item("ANY", "Tensile strength", "MPa")]
    got = read([["Tensile strength", "MPa", "MD ≥100, TD ≥80"]], ["Item", "Unit", "Value"], one)
    assert got["ANY"].status not in ("STATED", "NOT_STATED")


def test_a_wrong_unit_in_the_document_goes_to_a_person() -> None:
    got = read([["Heat shrinkage", "Mpa", "≤1.5"]], ["Item", "Units", "Parameter"])
    assert got["SHRINK"].status == "NEEDS_REVIEW"


@pytest.mark.parametrize(
    ("text", "unit", "value"),
    [
        ("≥ 20KV", "V", "20000"),
        ("≥ 20 kV", "V", "20000"),
        ("≥ 1500 VDC", "V", "1500"),
        ("≥ 1500 V DC", "V", "1500"),
        ("≥ 100 Mpa", "MPa", "100"),
        ("≥ 60 N/10mm", "N/cm", "60"),
        ("≥ 60 N/1.5cm", "N/cm", None),
        ("≥ 20 kV/mm", "V", None),
        ("≥ 1000 VAC", "V", None),
        ("≥ 60 N/cm²", "N/cm", None),
    ],
)
def test_the_whole_unit_is_read(text: str, unit: str, value: str | None) -> None:
    parsed, why = parse_value(text, unit, "MIN")
    if value is None:
        assert parsed is None and why == "UNIT_NOT_KNOWN"
    else:
        assert parsed is not None and parsed.lower == Decimal(value)


def test_words_with_a_slash_are_not_units() -> None:
    assert not any(is_unit(x) for x in ("film/glass", "min/max", "pass/fail", "A/B", "N/A"))
