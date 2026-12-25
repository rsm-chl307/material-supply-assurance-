"""Repairs after the third blind test (CA-128): units near the number, the specification column,
types of new materials. Every such reading carries a warning and waits for a person."""

from __future__ import annotations

from decimal import Decimal

import pytest

from spec_compliance.assessment.plausibility import PlausibleRange
from spec_compliance.llm_fallback.checks import CheckFailed, check_answer
from spec_compliance.llm_fallback.request import ItemAnswer
from spec_compliance.llm_fallback.select import RulesView
from spec_compliance.llm_fallback.spelling import listed_category, reread
from spec_compliance.v3.extract import Query
from spec_compliance.v3.names import Names
from spec_compliance.v3.reader import Document, Row
from spec_compliance.v3.register import CtqSpec, FamilySpec
from spec_compliance.v3.values import parse_value


def item(unit: str, comparator: str = "MIN", kind: str = "NUMERIC") -> CtqSpec:
    return CtqSpec(
        "XX.ITEM", "TEST", "Strength", ("Strength",), kind, comparator, unit, frozenset(), None
    )


def ask(
    rows: list[list[str]],
    value: str,
    c: CtqSpec,
    *,
    role: str = "NOT_DECLARED",
    limits: tuple[str, str] = ("0", "1000000"),
    allowed: tuple[str, ...] = (),
    heads: tuple[int, ...] = (),
) -> tuple[dict[str, object], set[str], str | None]:
    """The last row holds the value. ``heads``: rows the reader takes for headers."""
    made: list[Row] = []
    header: list[str] | None = None
    for i, cells in enumerate(rows):
        if i in heads:
            header = cells
        row = Row(i, cells, "table", 1, header=header, table=1, is_header=i in heads)
        made.append(row)
    doc = Document("x.pdf", "pdf", made, 1)
    family = FamilySpec("TEST", "XX", "Test sheet", "", {"STANDARD": "x"}, (c,))
    query = Query({"TEST": "STANDARD"}, "QX-1", "SUPPLIER_DATASHEET")
    none: frozenset[int] = frozenset()
    view = RulesView(
        doc,
        query,
        "SUPPLIER_DATASHEET",
        "QX-1",
        family,
        none,
        none,
        None,
        False,
        frozenset({"strength"}),
    )
    quote = " ".join(x for x in rows[-1] if x)
    ans = ItemAnswer(
        item_id=c.ctq_id,
        answer="STATED",
        role=role,  # type: ignore[arg-type]
        value_text=value,
        quote=quote,
        row_id=f"R{len(rows) - 1}",
    )
    ranges = {c.ctq_id: PlausibleRange(c.unit, Decimal(limits[0]), Decimal(limits[1]))}
    listed = {c.ctq_id: allowed} if allowed else {}
    ext, warnings = check_answer(view, Names((c,)), c, ans, ranges, {}, "test", listed)
    assert ext.value is not None
    return ext.value, {code for code, _ in warnings}, ext.authority


@pytest.mark.parametrize(
    ("row", "value", "unit", "want"),
    [
        (["Strength", "3 N/mm2"], "3", "MPa", "3"),
        (["Strength, %", "40"], "40", "%", "40"),
        (["Strength (g/100g):", "23"], "23", "g/100g", "23"),
        (["Strength", "0.15 wt. %"], "0.15", "%", "0.15"),
        (["Strength, ksi", "30"], "30", "MPa", "206.84271"),
        (["Strength", "0.29 lb/in3"], "0.29 lb/in3", "g/cm3", "8.027171"),
        (["Strength", "4.0 g/cm 3"], "4.0 g/cm 3", "g/cm3", "4.0"),
        (["Strength", "11 (1.9)", "lb/in (N/mm)"], "11 (1.9)", "N/mm", "1.9"),
        (["Strength", "1.9 (11)", "N/mm (lb/in)"], "1.9 (11)", "N/mm", "1.9"),
    ],
)
def test_the_unit_beside_the_number(row: list[str], value: str, unit: str, want: str) -> None:
    got, codes, _ = ask([row], value, item(unit))
    assert Decimal(str(got["value"])) == Decimal(want)
    assert "READ_AS" in codes and "UNIT_NOT_WRITTEN" not in codes


def test_a_cell_with_the_unit_alone_needs_no_new_reading() -> None:
    got, codes, _ = ask([["Strength", "um", "0.4"]], "0.4", item("um"))
    assert got["value"] == "0.4" and not codes & {"READ_AS", "UNIT_NOT_WRITTEN"}


@pytest.mark.parametrize(
    ("rows", "unit"),
    [
        ([["Strength", "94", "ppm"]], "%"),
        ([["Strength (J/m)", "850"]], "kJ/m2"),
        ([["Strength", "94", "ppm", "%"]], "%"),
        ([["Strength", "7", "lb/in (N/mm)"]], "N/mm"),
        ([["Name", "Test J/m"], ["Strength", "850"]], "kJ/m2"),
    ],
)
def test_another_unit_near_the_number_gives_no_value(rows: list[list[str]], unit: str) -> None:
    value = next(x for x in rows[-1] if x.isdigit())
    with pytest.raises(CheckFailed) as why:
        ask(rows, value, item(unit))
    assert why.value.code in ("UNIT_NOT_WRITTEN", "UNIT_NOT_VALID")


def test_the_title_gives_the_unit_and_the_limit() -> None:
    rows = [["State", "Strength", "Stretch"], ["", "Min PSI", "% Min"], ["Annealed", "30,000", "9"]]
    got, codes, _ = ask(rows, "30,000", item("MPa"))
    assert got["comparator"] == "MIN" and Decimal(str(got["lower"])) == Decimal("206.84271")
    assert "READ_AS" in codes


def test_no_unit_and_an_unusual_number_is_no_value() -> None:
    """CA-127: 30,000 psi was offered as 30,000 MPa."""
    with pytest.raises(CheckFailed) as why:
        ask([["Strength", "30,000"]], "30,000", item("MPa"), limits=("20", "2000"))
    assert why.value.code == "UNIT_NOT_WRITTEN"
    got, codes, _ = ask([["Strength", "300"]], "300", item("MPa"), limits=("20", "2000"))
    assert got["value"] == "300" and "UNIT_NOT_WRITTEN" in codes


def test_the_specification_column_goes_before_the_typical_one() -> None:
    rows = [
        ["Property", "Unit", "Specification", "Typical Value"],
        ["Thermal", "", "", ""],  # the reader takes this section line for the header
        ["Strength", "MPa", "150 minimum", "155"],
    ]
    got, codes, authority = ask(rows, "155", item("MPa"), role="TYPICAL", heads=(1,))
    assert (got["comparator"], got["lower"], authority) == ("MIN", "150", "GUARANTEED")
    assert "READ_AS" in codes
    rows[-1][2] = "–"  # nothing specified: the typical value stays a reference value
    got, _, authority = ask(rows, "155", item("MPa"), role="TYPICAL", heads=(1,))
    assert (got["value"], authority) == ("155", "TYPICAL")


@pytest.mark.parametrize(
    ("text", "allowed", "want"),
    [
        ("Neutral-curing", ("Neutral", "Oxime"), "Neutral"),
        ("TYPE 304", ("304", "304L"), "304"),
        ("304L", ("304", "304L"), "304L"),
        ("UL 94V-0", ("V-0",), "V-0"),
        ("304/304L", ("304", "304L"), None),
        ("304 / 316", ("304",), None),
        ("V-2", ("V-0",), None),
        ("neutralised", ("Neutral",), None),
        ("1304", ("304",), None),
    ],
)
def test_a_type_of_an_added_item(text: str, allowed: tuple[str, ...], want: str | None) -> None:
    assert listed_category(text, allowed) == want


def test_a_recognised_type_always_waits_for_a_person() -> None:
    c = item("1", "CATEGORICAL", "CATEGORICAL")
    got, codes, _ = ask([["Strength", "Neutral"]], "Neutral", c, allowed=("Neutral",))
    assert got["allowed"] == ["Neutral"] and "READ_AS" in codes
    with pytest.raises(CheckFailed, match="CATEGORY_NOT_RECOGNISED"):
        ask([["Strength", "Acetoxy"]], "Acetoxy", c, allowed=("Neutral",))


def test_the_rules_alone_do_not_read_the_added_units() -> None:
    assert parse_value("30 ksi", "MPa", "MIN") == (None, "UNIT_NOT_KNOWN")
    assert parse_value("30 ksi", "MPa", "MIN", asked=True)[0] is not None


@pytest.mark.parametrize(
    ("text", "unit", "want"),
    [
        ("5 minimum", "min", "min 5"),
        ("5...10", "min", "5 ~ 10"),
        ("11,000 - 14,000 cP", "mPa*s", "11000 ~ 14000 cP"),
        ("at least two years", "month", "at least 2 years"),
        ("0,260", "um", "0,260"),
    ],
)
def test_reading_again(text: str, unit: str, want: str) -> None:
    assert reread(text, item(unit)) == want
