"""Extractor 0.3.3: a certificate's limit is never its result; sub-items; repeated columns."""

from __future__ import annotations

import pytest
from test_v3_extract_030 import run, text

from spec_compliance.v3.reader import Document, Row

TENSILE, YIELD = "AF.TENSILE", "AF.YIELD"


def certificate(*lines: str) -> str:
    return run(text(*lines), "AFP-1", "COA_OR_CERT")[TENSILE].replace(" (no limit form)", "")


def table(cells: list[str], header: list[str] | None, genre: str) -> dict[str, str]:
    got = run(Document("x", "pdf", [Row(0, cells, "table", page=1, header=header)]), "AFP-1", genre)
    return {k: v.replace(" (no limit form)", "") for k, v in got.items() if v != "NOT_STATED"}


@pytest.mark.parametrize(
    "line",
    [
        "Tensile strength: found 100 MPa, specified min. 200 MPa, OK",
        "Tensile strength: specified min. 200 MPa, found 100 MPa",
        "Tensile strength: min. 200 MPa, found 100 MPa",
        "Tensile strength: requirement 200 MPa, result 100 MPa",
        "Tensile strength: actual value: 100 MPa, nominal value: 200 MPa",
        "Tensile strength: found 100 MPa (ISO 6892-1), specified min. 200 MPa",
        "The tensile strength of this lot was 100 MPa; the limit is 200 MPa.",
        "Tensile strength: expected 200 MPa, obtained 100 MPa",  # read since 0.3.4
        "抗拉强度: 实测 100 MPa, 标准 ≥200 MPa",
        "抗拉强度: 标准 200 MPa, 实测 100 MPa",
    ],
)
def test_result_is_read_not_the_limit(line: str) -> None:
    assert certificate(line) == "STATED 100"


@pytest.mark.parametrize(
    "line",
    [
        "Tensile strength: ≥ 200 MPa",
        "Tensile strength: not measured, specified 200 MPa",
        "Tensile strength: result pending, target 200 MPa",
        "Tensile strength: found n/a, specified 200 MPa",
        "Tensile strength: 200 / 100 MPa",
        "Tensile strength: 200 MPa spec, 100 MPa",
        "Tensile strength: 100 MPa (min. 200 MPa) or 210 MPa",
        "Tensile strength: previous lot 210 MPa, this lot 100 MPa",
        "Tensile strength: found 210 MPa, 205 MPa and 100 MPa, specified min. 200 MPa",
        "Tensile strength: found 210, 100 MPa",
        "Tensile strength: found 210 to 100 MPa",
        "Tensile strength: found conforming to 200 MPa",
        "Tensile strength: tested at 23 °C, 100 MPa",
    ],
)
def test_unclear_certificate_line_goes_to_a_person(line: str) -> None:
    assert certificate(line) == "NOT_STATED"


def test_separate_result_and_limit_lines() -> None:
    assert certificate("Tensile strength", "Limit: 200 MPa", "Result: 100 MPa") == "STATED 100"
    assert certificate("Tensile strength", "Result: 100 MPa", "Limit: 200 MPa") == "STATED 100"
    assert certificate("Tensile strength", "Limit: 200 MPa") == "NOT_STATED"


@pytest.mark.parametrize(
    ("cells", "header", "want"),
    [
        (["200 MPa", "100 MPa"], ["Item", "Specification", "Result"], {TENSILE: "STATED 100"}),
        (["200 MPa", "100 MPa"], ["Item", "Nominal", "Value"], {TENSILE: "STATED 100"}),
        (["200 MPa", ""], ["Item", "Specification", "Result"], {}),
        (["min. 200 MPa", "100 MPa"], None, {TENSILE: "STATED 100"}),
        (["200 MPa", "100 MPa"], None, {}),  # nothing says which one is the result
    ],
)
def test_certificate_table(
    cells: list[str], header: list[str] | None, want: dict[str, str]
) -> None:
    assert table(["Tensile strength", *cells], header, "COA_OR_CERT") == want


def spec(*lines: str) -> str:
    return run(text(*lines), "AFP-1", "QUALITY_SPEC")[TENSILE]


def test_sub_items() -> None:
    value, test = "Acceptance value: min. 200 MPa", "Test: ISO 6892"
    assert spec("3.1 Tensile strength", f"a) {value}", f"b) {test}") == "STATED 200"
    assert spec("3.1 Tensile strength", f"a) {test}", f"b) {value}") == "STATED 200"
    # A name the extractor does not know, or a restarted list, must not lend its value.
    other = "a) Acceptance value: min. 170 MPa"
    assert spec("3.1 Tensile strength", f"a) {value}", "3.2 Colour", other) == "STATED 200"
    assert spec("3.1 Tensile strength", f"a) {value}", f"b) {test}", other) == "STATED 200"
    assert spec("3.1 Tensile strength", f"a) {test}", other) == "NOT_STATED"


def test_a_value_is_not_a_clause_number() -> None:
    line = "Requirement: ≥ 200.5 MPa Condition: 23 °C"
    assert spec("(1) Tensile strength", line) == "STATED 200.5"


@pytest.mark.parametrize(
    ("cells", "header", "want"),
    [
        (
            ["Tensile strength", "min. 200 MPa", "Yield strength", "min. 170 MPa"],
            ["Property", "Guaranteed"] * 2,
            {TENSILE: "STATED 200", YIELD: "STATED 170"},
        ),
        (
            ["Tensile strength", "220 MPa", "min. 200 MPa", "Yield strength", "-", "min. 170 MPa"],
            ["Property", "Typical", "Guaranteed"] * 2,
            {TENSILE: "STATED 200", YIELD: "STATED 170"},
        ),
        (
            ["Tensile strength", "", "Yield strength", "min. 170 MPa"],
            ["Property", "Guaranteed"] * 2,
            {YIELD: "STATED 170"},
        ),
        (["Tensile strength", "", "Yield strength", "min. 170 MPa"], None, {}),
        (["Tensile strength", "", "Colour", "min. 170 MPa"], None, {}),
    ],
)
def test_two_items_in_one_table_row(
    cells: list[str], header: list[str] | None, want: dict[str, str]
) -> None:
    assert table(cells, header, "SUPPLIER_CATALOGUE") == want
