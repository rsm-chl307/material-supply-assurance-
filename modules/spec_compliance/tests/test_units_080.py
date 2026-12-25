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
from spec_compliance.v3.extract import Extractor, Query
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


@pytest.mark.parametrize("value", ["30,000", "300"])
def test_a_missing_unit_is_never_filled_in(value: str) -> None:
    """CA-127: 30,000 psi was offered as 30,000 MPa. CA-128: 0.1 wt% as 0.1 ppm, which looks
    normal, so an ordinary number gives no value either."""
    with pytest.raises(CheckFailed) as why:
        ask([["Strength", value]], value, item("MPa"), limits=("20", "2000"))
    assert why.value.code == "UNIT_NOT_WRITTEN"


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


SIZES = ["Thickness", "", "12", "18", "35"]


@pytest.mark.parametrize(
    ("rows", "value", "several"),
    [
        ([SIZES, ["Strength", "MPa", "42", "40", "38"]], "42", True),
        (
            [["Property", "Unit", "Values", "", ""], ["Strength", "MPa", "42", "40", "38"]],
            "42",
            True,
        ),
        # the same for every size, or columns that say what they hold
        ([SIZES, ["Strength", "MPa", "42", "42.0", "42"]], "42", False),
        (
            [["Property", "Unit", "Specification", "Result"], ["Strength", "MPa", "42", "50"]],
            "42",
            False,
        ),
        # each column is another property; the same value in two units
        ([["Type", "Strength MPa", "Stretch %"], ["X", "42", "9"]], "42", False),
        ([["Property", "", ""], ["Strength", "42", "MPa", "6.1", "ksi"]], "42 MPa", False),
        ([["Property", "Unit", "Value"], ["3.", "Strength", "MPa", "42"]], "42", False),
    ],
)
def test_one_column_for_each_size(rows: list[list[str]], value: str, several: bool) -> None:
    """CA-128: the program took the first thickness of a product without a fixed one."""
    try:
        ask(rows, value, item("MPa"))
        code = ""
    except CheckFailed as why:
        code = why.code
    assert (code == "SEVERAL_COLUMNS") is several, code


def test_a_unit_stuck_to_the_name_in_the_title() -> None:
    """CA-128: "chlorinewt%≤" over 0.1 is a maximum of 1,000 ppm, never 0.1 ppm."""
    rows = [["Brand", "Epoxy equivalentg/eq", "Hydrolysable chlorinewt%≤"], ["QX-1", "190", "0.1"]]
    got, codes, _ = ask(rows, "0.1", item("ppm", "MAX"))
    assert (got["comparator"], Decimal(str(got["upper"]))) == ("MAX", Decimal(1000))
    assert "READ_AS" in codes


def rules(rows: list[list[str]], c: CtqSpec, note: str = "") -> tuple[str, str | None, str]:
    """What the rules alone make of a table with a header."""
    made = [
        Row(i, x, "table", 1, header=rows[0], table=1, is_header=i == 0) for i, x in enumerate(rows)
    ]
    if note:
        made.append(Row(len(made), [note], "text", 1))
    family = FamilySpec("TEST", "XX", "Test sheet", "", {"STANDARD": "x"}, (c,))
    query = Query({"TEST": "STANDARD"}, "QX-1", "SUPPLIER_DATASHEET")
    got = Extractor({"TEST": family}).extract(Document("x.pdf", "pdf", made, 1), query)[0]
    return got.status, got.authority, got.reason


def test_the_rules_do_not_assume_the_unit_against_the_label() -> None:
    """CA-129: a drying time in hours was read as minutes, without any warning."""
    head = ["Property", "Value"]
    c = item("min", "MAX")
    assert rules([head, ["Strength (h)", "≤ 3"]], c)[0] == "NEEDS_REVIEW"
    assert rules([head, ["Strength (min)", "≤ 3"]], c)[0] == "STATED"


def test_a_table_for_reference_only_gives_reference_values() -> None:
    rows = [["Property", "Unit", "Typical Value"], ["Strength", "MPa", "42"]]
    note = "All the typical value listed above is for your reference only."
    assert rules(rows, item("MPa"), note)[:2] == ("STATED", "TYPICAL")
    status, _, reason = rules(rows, item("MPa"), f"{note} The table is withdrawn.")
    assert (status, "withdrawn" in reason) == ("NEEDS_REVIEW", True)


def test_typical_values_for_reference_only_leave_the_limits_alone() -> None:
    """The remark is about the typical column; the limit beside it stays a guarantee."""
    rows = [["Property", "Unit", "Guaranteed", "Typical"], ["Strength", "MPa", "≥ 42", "50"]]
    note = "Typical values are for reference only."
    assert rules(rows, item("MPa"), note)[:2] == ("STATED", "GUARANTEED")
    assert rules(rows, item("MPa"), f"{note} The table is withdrawn.")[0] == "NEEDS_REVIEW"
