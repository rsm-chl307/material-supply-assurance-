"""A tolerance with two different sides, and one in per cent (extractor 0.14.0). SYNTHETIC."""

from __future__ import annotations

from typing import Any

import pytest
from test_llm_fields import PRODUCT, ask, outcome, register, said, table

from spec_compliance.material_setup import read_limit
from spec_compliance.tolerance import one_form
from spec_compliance.v3.extract import Extractor, Query
from spec_compliance.v3.register import CtqSpec, FamilySpec
from spec_compliance.v3.values import parse_value as rules
from spec_compliance.values import parse_value as typed

__all__ = ["ask", "register"]  # fixtures

THICK = "GL.THICKNESS"
LENGTH = CtqSpec(
    "L", "JB", "Cable length", ("Cable length",), "NUMERIC", "NOMINAL_TOL", "mm", frozenset()
)
UNIT = ["Property", "Unit", "Guaranteed value"]
COLUMNS = ["Property", "Unit", "Nominal", "Tolerance"]
FAMILY = FamilySpec("JB", "JB", "Junction box", "", {"STANDARD": "Junction box"}, (LENGTH,))


@pytest.mark.parametrize(
    "text",
    [
        "300 -10/+30 mm",
        "300 -10, +30 mm",
        "300 -10 +30 mm",
        "300 +30 -10 mm",
        "300 (-10/+30) mm",
        "300 mm (-10, +30)",
        "300 mm (+30 / -10)",
        "300 mm -10 mm, +30 mm",
        "300mm+30/-10",
        "300 mm −10 / +30 mm",
        "300 mm –10 / +30 mm",
        "300 mm, tolerance -10/+30 mm",
        "300 mm 公差 -10/+30 mm",
        "300 mm (-3.333333333333333333333333333 %/+10 %)",
    ],
)
def test_every_spelling_means_the_same(text: str) -> None:
    by_person = typed(text)
    by_rules, _ = rules(text, "mm", "NOMINAL_TOL")
    assert by_rules is not None and by_person.unit_text == "mm"
    for p in (by_person, by_rules):
        assert p.tol_minus is not None
        assert [p.nominal, round(p.tol_minus, 6), p.tol_plus] == [300, 10, 30]


@pytest.mark.parametrize(
    ("text", "minus", "plus"),
    [("300 0/-10 mm", 10, 0), ("300 +30/0 mm", 0, 30), ("300 +0/-10 mm", 10, 0)],
)
def test_one_side_may_be_zero(text: str, minus: int, plus: int) -> None:
    p = typed(text)
    assert [p.nominal, p.tol_minus, p.tol_plus] == [300, minus, plus]


@pytest.mark.parametrize("text", ["300 mm ±5%", "300 mm (± 5 %)", "300 mm +/-5%"])
def test_per_cent_is_a_part_of_the_value(text: str) -> None:
    """Until 0.13.0 the rules read ± 5 mm, which is narrower than the promise."""
    p, _ = rules(text, "mm", "NOMINAL_TOL")
    assert p is not None and [p.nominal, p.tol_minus, p.tol_plus] == [300, 15, 15]
    assert typed(text).tol_plus == 15


def test_per_cent_of_a_percentage_stays_as_it_is() -> None:
    p, _ = rules("80 ±5 %", "%", "NOMINAL_TOL")
    assert p is not None and p.tol_plus == 5
    p, _ = rules("80 -1/+2 %", "%", "NOMINAL_TOL")
    assert p is not None and [p.tol_minus, p.tol_plus] == [1, 2]


@pytest.mark.parametrize(
    "text",
    [
        "300-10+30",  # may be a product code
        "300 +10/+30 mm",  # both limits above the value
        "-40/+85 °C",
        "-10, +30 mm",  # no value
        "200 h, -40/+85 °C",
        "300 10/30 mm",
    ],
)
def test_what_is_not_clear_is_left_alone(text: str) -> None:
    assert one_form(text) == text


@pytest.mark.parametrize(
    ("header", "row", "minus", "plus"),
    [
        (["Property", "Guaranteed value"], ["Cable length", "300 mm (-10, +30)"], "10", "30"),
        (UNIT, ["Cable length", "mm", "300 -10/+30"], "10", "30"),
        (COLUMNS, ["Cable length", "mm", "300", "-10, +30"], "10", "30"),
        (COLUMNS, ["Cable length", "mm", "300", "±5%"], "15", "15"),
        (COLUMNS, ["Cable length", "mm", "300", "±10"], "10", "10"),
    ],
)  # fmt: skip
def test_the_rules_read_it_in_a_table(
    header: list[str], row: list[str], minus: str, plus: str
) -> None:
    query = Query({"JB": "STANDARD"}, PRODUCT, "SUPPLIER_DATASHEET")
    (got,) = Extractor({"JB": FAMILY}).extract(table(header, row), query)
    assert got.status == "STATED" and got.value is not None
    assert (got.value["nominal"], got.value["tol_minus"], got.value["tol_plus"]) == (
        "300",
        minus,
        plus,
    )


def test_a_tolerance_with_both_limits_on_one_side_goes_to_a_person() -> None:
    query = Query({"JB": "STANDARD"}, PRODUCT, "SUPPLIER_DATASHEET")
    doc = table(
        ["Property", "Unit", "Nominal", "Tolerance"], ["Cable length", "mm", "300", "+10/+30"]
    )
    (got,) = Extractor({"JB": FAMILY}).extract(doc, query)
    assert got.status == "NEEDS_REVIEW" and got.value is None


@pytest.mark.parametrize(
    ("cell", "values"),
    [
        ("3.2 mm -0.1/+0.3", ("3.2", "0.1", "0.3")),
        ("3.2 (-0.1, +0.3) mm", ("3.2", "0.1", "0.3")),
        ("3.2 (-0.1, +0.3) mm", ("3.2", "-0.1", "+0.3")),
        ("3.2 mm +0.3/-0.1", ("3.2", "0.3", "0.1")),  # in the order of the document
        ("3.2 mm +0.3/-0.1", ("3.2", "0.1", "0.3")),
    ],
)
def test_the_signs_decide_which_side_the_ai_read(
    ask: Any, cell: str, values: tuple[str, ...]
) -> None:
    doc = table(["Größe", "Wert"], ["Dicke", cell])
    numbers = [(v, 2) for v in values]
    ans = said(THICK, 2, "NOMINAL_TOLERANCE", *numbers, name_text="Dicke", unit_text="mm")
    res = ask(doc, ans)
    value = res.suggestions[THICK].value
    assert (value["nominal"], value["tol_minus"], value["tol_plus"]) == ("3.2", "0.1", "0.3")
    assert outcome(res, THICK)[0] == "CHECKED"


def test_an_answer_of_the_ai_with_one_side_only_is_no_value(ask: Any) -> None:
    doc = table(["Größe", "Wert"], ["Dicke", "3.2 mm -0.1/+0.3"])
    more = {"name_text": "Dicke", "unit_text": "mm"}
    ans = said(THICK, 2, "NOMINAL_TOLERANCE", ("3.2", 2), ("0.1", 2), **more)
    assert outcome(ask(doc, ans), THICK)[:2] == ("AS_WRITTEN", "LIMIT_LEFT_OUT")
    doc = table(["Größe", "Wert"], ["Dicke", "3.2 mm +0.1/+0.3"])
    ans = said(THICK, 2, "NOMINAL_TOLERANCE", ("3.2", 2), ("0.1", 2), ("0.3", 2), **more)
    assert THICK not in ask(doc, ans).suggestions


def test_the_ai_reads_per_cent_for_both_sides(ask: Any) -> None:
    doc = table(["Größe", "Wert"], ["Dicke", "2.0 mm -5/+10 %"])
    numbers = [("2.0", 2), ("5", 2), ("10", 2)]
    ans = said(THICK, 2, "NOMINAL_TOLERANCE", *numbers, name_text="Dicke", unit_text="mm")
    value = ask(doc, ans).suggestions[THICK].value
    assert (value["tol_minus"], value["tol_plus"]) == ("0.1", "0.2")


def test_the_requirement_of_the_buyer_may_have_two_sides() -> None:
    assert read_limit("300 -10/+30 mm", "NOMINAL_TOL", "mm") == (
        "NOMINAL_TOL",
        {"nominal": "300", "tol_plus": "30", "tol_minus": "10"},
    )
    assert read_limit("300 ± 10 mm", "NOMINAL_TOL", "mm") == (
        "NOMINAL_TOL",
        {"nominal": "300", "tol": "10"},
    )
