"""Repairs after the sixth blind test (CA-134): the name of a material or a series is not another
product, more unit spellings, and a warning if the document gives a second value."""

from __future__ import annotations

import pytest
from test_units_080 import ask, item

from spec_compliance.llm_fallback.checks import CheckFailed
from spec_compliance.llm_fallback.spelling import joined, reread
from spec_compliance.v3.layouts import product_view
from spec_compliance.v3.reader import Document, Row


def excluded(product: str, lines: list[list[str]], table_from: int) -> set[int]:
    rows = [
        Row(i, c, "table" if i >= table_from else "text", 1, table=1 if i >= table_from else None)
        for i, c in enumerate(lines)
    ]
    return product_view(Document("x.pdf", "pdf", rows, 1), product)[1]


DATA = [["Property", "Value"], ["Strength", "9.0 MPa"]]


@pytest.mark.parametrize(
    ("product", "lines"),
    [
        ("BRANDAMID A70 GF30", [["BRANDAMID®", "A70 GF30"], ["PA66-GF30"]]),  # the plastic
        ("SAC305 solder paste", [["NC-998"], ["SAC305 solder paste data"]]),  # another name
        ("Brandmid A3WG6 LT BK", [["Brandmid"], ["A3WG6 LT BK"]]),  # a part of our name
        ("FTP-3053", [["FTP-305 系列锡膏采用球形度好,粒度均匀,氧含量低的焊粉及优良助焊剂配制"]]),
        ("QX TR92", [["QX TR92"], ["TS22 5FD, UK"]]),  # a postcode
    ],
)
def test_not_the_title_of_another_product(product: str, lines: list[list[str]]) -> None:
    assert not excluded(product, [*lines, *DATA], len(lines))


@pytest.mark.parametrize(
    ("product", "lines"),
    [
        # our product is only mentioned, or not at all
        ("SAC305 solder paste", [["NC-998"]]),
        (
            "SAC305 solder paste",
            [["NC-998"], ["this can be used in place of our SAC305 solder paste"]],
        ),
        # a code below our title may begin the sheet of another product
        ("SAC305 solder paste", [["SAC305 solder paste"], ["NC-998"]]),
        # a sibling with the same letters
        ("HG-320", [["HG-320 family"], ["HG-330"]]),
        ("A3WG6 LT BK", [["A3WG6 LT BK"], ["A3WG6 HR"]]),
        ("HG-32", [["HG-32"], ["HG-320"]]),
        ("HG-320", [["HG-320"], ["HG-32"]]),
        ("HG-32", [["HG-32"], ["HG-32-A"]]),
        # two other codes: a catalogue
        ("SAC305 solder paste", [["SAC305 solder paste"], ["NC-998"], ["LF-200"]]),
    ],
)
def test_another_product_stays_excluded(product: str, lines: list[list[str]]) -> None:
    rows = [*lines, *DATA]
    assert len(rows) - 1 in excluded(product, rows, len(lines))


def test_a_card_below_the_first_table_stays_excluded() -> None:
    lines = [["SAC305 solder paste"], *DATA, ["NC-998"], ["Strength", "5.0 MPa"]]
    rows = [
        Row(i, c, "table" if i in (1, 2) else "text", 1, table=1 if i in (1, 2) else None)
        for i, c in enumerate(lines)
    ]
    out = product_view(Document("x.pdf", "pdf", rows, 1), "SAC305 solder paste")[1]
    assert out == {4}


@pytest.mark.parametrize(
    ("row", "value", "unit", "want"),
    [
        (["Strength (W/(m⋅K))", "3.0"], "3.0", "W/(m*K)", {"value": "3"}),
        (["Strength", "wt%", "<1.5"], "<1.5", "%", {"upper": "1.5"}),
        (["Strength (% max.)", "0.1"], "0.1", "%", {"comparator": "MAX", "upper": "0.1"}),
        (["*Strength, % max.", "2 . 5"], "2 . 5", "%", {"comparator": "MAX", "upper": "2.5"}),
        (["Strength", "10 Mil."], "10 Mil.", "um", {"value": "254"}),
        (["Strength", "60 [-]"], "60 [-]", "1", {"value": "60"}),
    ],
)
def test_more_spellings(row: list[str], value: str, unit: str, want: dict[str, str]) -> None:
    got, codes, _ = ask([row], value, item(unit))
    found = {k: str(got[k]).rstrip("0").rstrip(".") if k != "comparator" else got[k] for k in want}
    assert found == {k: v.rstrip("0").rstrip(".") for k, v in want.items()}
    assert "READ_AS" in codes


def test_ohm_metre_is_converted() -> None:
    got, _, _ = ask(
        [["Strength", "5 x 10^9 Ohm-m"]], "5 x 10^9 Ohm-m", item("ohm*cm"), limits=("0", "1E30")
    )
    assert float(str(got["value"])) == 5e11


@pytest.mark.parametrize("value", ["1013", ">1010", "≥ 1012"])
def test_a_lost_power_of_ten_gives_no_value(value: str) -> None:
    with pytest.raises(CheckFailed) as e:
        ask([["Strength", value, "Ω·cm"]], value, item("ohm*cm"))
    assert e.value.code == "VALUE_UNPARSEABLE"


def test_a_time_in_the_test_condition_is_not_a_limit() -> None:
    row = ["Strength (50 mm / min)", "MPa", "22.0"]
    assert ask([row], "22.0", item("MPa"))[0]["comparator"] == "POINT"


def test_only_a_torn_decimal_point_is_joined() -> None:
    assert (joined("5 . 5 - 8 . 5"), joined("2 .5")) == ("5.5 - 8.5", "2.5")
    assert joined("3.5 4.5") == "3.5 4.5"
    assert reread("5 . 5 - 8 . 5", item("1")) == "5.5 ~ 8.5"


@pytest.mark.parametrize(
    "other",
    [
        ["Strength", "5.5", "ISO 22007-2", "MPa"],  # the unit behind another cell
        ["Stre ngth", "5.5", "ISO 22007-2", "MPa"],  # the name torn
        ["Strength A50", "4 - 8.0 MPa"],  # our number, but as the end of a range
    ],
)
def test_a_second_value_gives_a_warning(other: list[str]) -> None:
    assert (
        "OTHER_VALUE_FOR_ITEM" in ask([other, ["Strength", "8.0 MPa"]], "8.0 MPa", item("MPa"))[1]
    )


@pytest.mark.parametrize(
    "other",
    [
        ["Strength", "8.00", "ISO 22007-2", "MPa"],  # the same value
        ["Strength", "23 °C", "ISO 527"],  # a condition, no value
        ["Hardness", "5.5", "ISO 22007-2", "MPa"],  # another property
    ],
)
def test_no_warning_without_a_second_value(other: list[str]) -> None:
    codes = ask([other, ["Strength", "8.0 MPa"]], "8.0 MPa", item("MPa"))[1]
    assert not codes & {"OTHER_VALUE_FOR_ITEM", "OTHER_TEST_CONDITION"}
