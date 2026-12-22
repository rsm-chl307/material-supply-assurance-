"""Extractor 0.3.4: if a row, head or sentence does not say which value counts, a person decides."""

from __future__ import annotations

import pytest
from test_v3_extract_030 import run, text

from spec_compliance.v3.lots import scan_lots
from spec_compliance.v3.reader import Document, Row

TENSILE, YIELD = "AF.TENSILE", "AF.YIELD"
A, B = "min. 200 MPa", "min. 170 MPa"
OPEN = ("NEEDS_REVIEW", "NOT_STATED", "CONFLICT")
SPEC, CATALOGUE, COA = "SUPPLIER_QUALITY_SPEC", "SUPPLIER_CATALOGUE", "COA_OR_CERT"


def table(
    heads: list[list[str]],
    rows: list[list[str]],
    genre: str = SPEC,
    before: str = "",
    section: tuple[str, ...] = (),
) -> dict[str, str]:
    out = [Row(0, [before], "text", page=1)] if before else []
    for cells in heads:
        head = Row(len(out), cells, "table", page=1, header=cells, is_header=True, table=1)
        out.append(head)
    for cells in rows:
        out.append(
            Row(len(out), cells, "table", page=1, header=heads[-1], table=1, section=section)
        )
    got = run(Document("x", "pdf", out), "AFP-1", genre)
    return {k: v.replace(" (no limit form)", "") for k, v in got.items()}


def row(heads: list[str], cells: list[str], genre: str = SPEC, before: str = "") -> str:
    return table([["Item", *heads]], [["Tensile strength", *cells]], genre, before)[TENSILE]


@pytest.mark.parametrize(
    "heads",
    [
        ["Limit A", "Limit B"],
        ["Factory limit", "Shipping limit"],
        ["Standard", "Premium"],
        ["Before ageing", "After ageing"],
        ["Guaranteed limit", "Alert limit"],
        ["Shop-floor limit", "Limit"],
        ["Requirement", "Our offer"],
        ["Longitudinal", "Transverse"],
        ["2024", "2025"],
    ],
)
def test_two_limits_and_no_known_binding_column(heads: list[str]) -> None:
    assert row(heads, [A, B]).startswith(OPEN)


def test_known_internal_column_is_not_used() -> None:
    assert row(["Internal control limit", "Delivery limit"], [A, B]) == "STATED 170"
    assert row(["Delivery limit", "Internal control limit"], [B, A]) == "STATED 170"
    assert row(["Internal control limit", "Method"], [A, "ISO 6892"]).startswith(OPEN)
    assert row(["Limit A", "Limit B"], [A, "≥ 200 MPa"]) == "STATED 200"  # the same limit twice


@pytest.mark.parametrize(
    ("sentence", "want"),
    [
        # Since 0.4.0 (ADR-039) a second number under a head nobody can explain goes to a person,
        # also if a sentence settles which column is binding.
        ('Only the column "Y limit" is binding towards the customer.', ""),
        ('The column "X limit" is not binding.', ""),
        ('The columns "X limit" and "Y limit" are binding.', ""),
        ("We do not consider the X limit binding.", ""),
        ("The X limit, not the Y limit, is binding.", ""),
        ("The Y limit is valid only for orders before 2024.", ""),
    ],
)
def test_sentence_about_a_column(sentence: str, want: str) -> None:
    got = row(["X limit", "Y limit"], [A, B], before=sentence)
    assert got == want if want else got.startswith(OPEN)


@pytest.mark.parametrize(
    ("heads", "cells", "want"),
    [
        (["Min.", "Max.", "Unit"], ["200", "-", "MPa"], "STATED 200"),
        (["Lower limit [MPa]"], ["200"], "STATED 200"),
        (["Typ.", "Min.", "Unit"], ["220", "200", "MPa"], "STATED 200"),
        (["Internal min.", "Min.", "Unit"], ["200", "170", "MPa"], "STATED 170"),
        (["Nominal", "Unit"], ["200", "MPa"], ""),
        (["Min.", "Min.", "Unit"], ["200", "170", "MPa"], ""),
        (["Max.", "Min.", "Unit"], ["200", "300", "MPa"], ""),
        (["Min.", "Unit"], ["200", "kN"], ""),
        (["Min. [ksi]"], ["29"], ""),
        (["Limit"], ["min. 29 ksi"], ""),
        (["Min.", "Unit"], ["200 / 170", "MPa"], ""),
    ],
)
def test_limit_type_and_unit_in_the_column_head(
    heads: list[str], cells: list[str], want: str
) -> None:
    got = row(heads, cells)
    assert got == want if want else got.startswith(OPEN)


def test_a_qualifier_in_the_head_is_not_a_unit() -> None:
    heads = ["Item", "Tensile strength (T6)", "Yield strength (MPa)"]
    rows = [["Unit", "MPa", ""], ["Result", "210", "180"]]
    got = table([heads], rows, COA)
    assert (got[TENSILE], got[YIELD]) == ("STATED 210", "STATED 180")


def test_rows_under_an_internal_heading_are_ignored() -> None:
    got = table(
        [["Item", "Min.", "Unit"]],
        [["Tensile strength", "200", "MPa"]],
        section=("2 Internal control limits",),
    )
    assert got[TENSILE] == "NOT_STATED"


HEAD = ["Grade", "Tensile strength", "Yield strength"]
UNITS = ["", "min. [MPa]", "min. [MPa]"]


def test_one_row_per_grade() -> None:
    other = ["AFP-2", "210", "180"]
    got = table([HEAD, UNITS], [other, ["AFP-1", "200", "170"]], CATALOGUE)
    assert (got[TENSILE], got[YIELD]) == ("STATED 200", "STATED 170")
    for rows in ([other], [["AFP-1", "200", "170"], ["AFP-1", "190", "160"]]):
        assert table([HEAD, UNITS], rows, CATALOGUE)[TENSILE].startswith(OPEN)
    bare = table([HEAD, ["", "[MPa]", "[MPa]"]], [["AFP-1", "200", "170"]], CATALOGUE)
    assert bare[TENSILE].startswith(OPEN)
    twice = [["Grade", "Tensile strength", "Tensile strength"], UNITS]
    assert table(twice, [["AFP-1", "210", "200"]], CATALOGUE)[TENSILE].startswith(OPEN)


@pytest.mark.parametrize(
    "line",
    [
        "Internal limit for Tensile strength: min. 200 MPa",
        "Our internal control value for tensile strength is min. 200 MPa.",
        "Tensile strength: internal limit min. 200 MPa",
        "Tensile strength: min. 200 MPa in house, min. 170 MPa for customers",
        "Tensile strength: min. 200 MPa (T6), min. 170 MPa (T5)",
        "Tensile strength: min. 200 MPa or min. 170 MPa",
    ],
)
def test_sentence_with_an_internal_or_a_second_limit(line: str) -> None:
    assert run(text(line), "AFP-1", SPEC)[TENSILE].startswith(OPEN)


def test_internal_line_does_not_end_the_item() -> None:
    lines = ("Tensile strength", f"Internal limit: {A}", f"Limit: {B}")
    assert run(text(*lines), "AFP-1", SPEC)[TENSILE] == "STATED 170"


@pytest.mark.parametrize(
    "line",
    [
        "The tensile strength should be 200 MPa.",
        "The order asks for a tensile strength of 200 MPa.",
        "Tensile strength expected: 200 MPa",
    ],
)
def test_what_is_asked_for_is_not_a_result(line: str) -> None:
    assert run(text(line), "AFP-1", COA)[TENSILE].startswith(OPEN)


@pytest.mark.parametrize(
    ("heads", "cells", "want"),
    [
        (["Limit", "Specimen 1", "Specimen 2", "Mean"], [A, "205 MPa", "215 MPa", "210 MPa"], 210),
        # 0.4.0 (ADR-039): the mean passes, one specimen is outside the limit: a person decides
        (["Limit", "Specimen 1", "Specimen 2", "Mean"], [A, "190 MPa", "230 MPa", "210 MPa"], 0),
        (["Limit", "Specimen 1", "Specimen 2"], [A, "190 MPa", "230 MPa"], 0),
        (["Mean", "Result"], ["210 MPa", "190 MPa"], 0),
        (["Annual average", "This lot"], ["210 MPa", "190 MPa"], 0),
        (["Previous result", "Result"], ["210 MPa", "190 MPa"], 0),
    ],
)
def test_result_columns(heads: list[str], cells: list[str], want: int) -> None:
    got = row(heads, cells, COA)
    assert got == f"STATED {want}" if want else got.startswith(OPEN)


@pytest.mark.parametrize(
    ("line", "ids"),
    [
        ("Record IR-L2601, lot L2601, grade SG-311AR, issued 2026-03-14", ["L2601"]),
        ("we tested lot L2601 of SG-311AR before dispatch", ["L2601"]),
        ("the lot gave 2382 mm", []),
        ("Alloy: established on the lot: 6063-T5", []),
        ("Lots: L2601, L2602 and L2603", ["L2601", "L2602", "L2603"]),
        ("Lot L2601 (delivered), L2602", ["L2601", "L2602"]),
    ],
)
def test_numbers_after_the_word_lot(line: str, ids: list[str]) -> None:
    assert scan_lots(text(line)).ids == ids
