"""Repairs after the fifth blind test (CA-132): torn units, method numbers, limits and tolerances
in other cells, test conditions and number spellings. Nothing here is used without a person."""

from __future__ import annotations

import pytest
from test_units_080 import ask, item

from spec_compliance.llm_fallback.checks import CheckFailed
from spec_compliance.llm_fallback.spelling import cell_unit, reread, same_unit, without_scale
from spec_compliance.v3.layouts import product_view
from spec_compliance.v3.reader import Document, Row


@pytest.mark.parametrize(
    ("text", "unit", "known"),
    [
        ("gm/cm3", "g/cm3", True),
        ("g /cm3", "g/cm3", True),
        ("g/cm 3", "g/cm3", True),
        ("kJ/m 2", "kJ/m2", True),
        ("[oC]", "degC", True),
        ("0C", "degC", True),
        ("o C", "degC", True),
        ("C", "degC", True),
        ("C", "MPa", False),
        ("Type C", "degC", False),
        ("J/m", "kJ/m2", False),  # another quantity, never a spelling
        ("ppm", "%", False),
    ],
)
def test_a_cell_that_holds_only_a_unit(text: str, unit: str, known: bool) -> None:
    assert (cell_unit(text, unit) is not None) is known


def test_a_lone_c_is_a_unit_only_as_a_whole_cell() -> None:
    assert same_unit("C", "degC") is None
    value, codes, _ = ask([["Strength", "125", "C", "ASTM D1525"]], "125", item("degC"))
    assert (value["value"], "READ_AS" in codes) == ("125", True)


def test_a_missing_unit_is_still_never_filled_in() -> None:
    with pytest.raises(CheckFailed) as e:
        ask([["Property", "Value"], ["Strength", "125"]], "125", item("degC"), heads=(0,))
    assert e.value.code == "UNIT_NOT_WRITTEN"


METHODS = [
    ["Property", "Test method", "QX-1"],
    ["Colour", "ASTM D1500", "3 MPa"],
    ["Loss", "D1509", "0.1 MPa"],
]


def test_a_method_number_is_not_a_product() -> None:
    value, _, _ = ask([*METHODS, ["Strength", "D1512", "9.0 MPa"]], "9.0 MPa", item("MPa"))
    assert value["value"] == "9"


@pytest.mark.parametrize(
    "rows",
    [
        # the same kind of number, but under "Grade": other products
        [["Property", "Grade", "QX-1"], *METHODS[1:], ["Strength", "D1512", "9.0 MPa"]],
        # a second one of its kind is missing
        [METHODS[0], METHODS[1], ["Strength", "D1512", "9.0 MPa"]],
        # the document names no such standard
        [METHODS[0], METHODS[2], ["Strength", "D1512", "9.0 MPa"]],
    ],
)
def test_a_number_that_may_be_a_product_stays_refused(rows: list[list[str]]) -> None:
    with pytest.raises(CheckFailed) as e:
        ask(rows, "9.0 MPa", item("MPa"))
    assert e.value.code == "OTHER_PRODUCT_OR_LOT"


def test_a_sentence_is_not_the_title_of_another_card() -> None:
    def excluded(line: str) -> set[int]:
        cells = [["QX-10-H32"], [line], ["Strength", "9.0 MPa"]]
        rows = [Row(i, c, "text", 1) for i, c in enumerate(cells)]
        return product_view(Document("x.pdf", "pdf", rows, 1), "QX-10-H32")[1]

    assert 2 not in excluded("QX-10 is typically used in:")
    assert 2 in excluded("QX-20 Sheet")


MIN_MAX = ["", "Minimum", "Maximum"]


@pytest.mark.parametrize(
    ("rows", "heads", "form", "lower", "upper"),
    [
        ([MIN_MAX, ["Strength", "2.2 %", "2.8 %"]], (0,), "RANGE", "2.2", "2.8"),
        ([MIN_MAX, ["Strength", "2.2 %", ""]], (0,), "MIN", "2.2", None),
        ([["Strength % min.", "2.2"]], (), "MIN", "2.2", None),
        ([["Strength, min. (%)", "2.2"]], (), "MIN", "2.2", None),
    ],
)
def test_limits_in_another_cell(
    rows: list[list[str]], heads: tuple[int, ...], form: str, lower: str, upper: str | None
) -> None:
    value, codes, _ = ask(rows, rows[-1][1], item("%"), heads=heads)
    assert (value["comparator"], value.get("lower"), value.get("upper")) == (form, lower, upper)
    assert "READ_AS" in codes


def test_a_time_in_the_unit_is_not_a_limit() -> None:
    value, _, _ = ask([["Strength", "g/10 min", "21"]], "21", item("g/10min"))
    assert value["comparator"] == "POINT"


def test_a_title_with_a_number_is_a_value() -> None:
    rows = [["Corners", "Maximum 3 mm"], ["Strength", "0.3 %"]]
    assert ask(rows, "0.3 %", item("%"), heads=(0,))[0]["comparator"] == "POINT"


def test_a_tolerance_in_its_own_column() -> None:
    head = ["Property", "Unit", "QX-1", "Tolerance"]
    value, codes, _ = ask([head, ["Strength", "MPa", "200", "10%"]], "200", item("MPa"), heads=(0,))
    assert (value["comparator"], value["tol_plus"], value["tol_minus"]) == (
        "NOMINAL_TOL",
        "20",
        "20",
    )
    assert "READ_AS" in codes
    # without that title the second number stays unexplained and is not used
    head = ["Property", "Unit", "QX-1", "Change"]
    value, _, _ = ask([head, ["Strength", "MPa", "200", "10%"]], "200", item("MPa"), heads=(0,))
    assert value["comparator"] == "POINT"


def test_one_title_over_several_columns() -> None:
    rows = [["Property", "Unit", "Typical value", "", ""], ["Strength", "MPa", "12", "13", "14"]]
    with pytest.raises(CheckFailed) as e:
        ask(rows, "12", item("MPa"), heads=(0,))
    assert e.value.code == "SEVERAL_COLUMNS"


def test_another_test_condition_is_named() -> None:
    rows = [["Strength", "(0.45 MPa)", "115", "°C"], ["Strength", "(1.8 MPa)", "69", "°C"]]
    _, codes, _ = ask(rows, "69", item("degC"))
    assert "OTHER_TEST_CONDITION" in codes and "OTHER_VALUE_FOR_ITEM" not in codes
    rows = [["Strength", "115", "°C"], ["Strength", "69", "°C"]]
    assert "OTHER_VALUE_FOR_ITEM" in ask(rows, "69", item("degC"))[1]


def test_number_spellings() -> None:
    assert "3.8 ~ 4.3" in reread("3,8 - 4,3", item("1"))
    assert "25,30" in reread("25,30", item("1"))  # a list, not a decimal comma
    assert reread("130 Min MPa", item("MPa")).startswith("min 130")


def test_hardness_scale_only_if_the_item_names_it() -> None:
    c = item("1")
    brinell = type(c)(**{**{f: getattr(c, f) for f in c.__slots__}, "name": "Brinell hardness"})
    assert without_scale("61 HB", brinell) == "61"
    assert without_scale("61 HRC", brinell) == "61 HRC"
    assert without_scale("61 HB", c) == "61 HB"
