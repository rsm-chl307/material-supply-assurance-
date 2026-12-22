"""Extractor 0.3.5: negated comparisons keep their direction; no "first row" default."""

from __future__ import annotations

import pytest
from test_v3_extract_030 import run, text

from spec_compliance.v3.reader import Document, Row
from spec_compliance.v3.values import parse_value

TENSILE = "AF.TENSILE"
OPEN = ("NEEDS_REVIEW", "NOT_STATED", "CONFLICT")
COA, DATASHEET = "COA_OR_CERT", "SUPPLIER_DATASHEET"


@pytest.mark.parametrize(
    ("comparator", "words"),
    [
        *(
            ("MIN", w)
            for w in (
                "does not fall below",
                "will never fall below",
                "cannot be below",
                "at no time below",
                "without falling below",
                "shall not be less than",
                "isn't below",
                "not under",
                "not <",
                "不得低于",
                "不低于",
            )
        ),
        *(
            ("MAX", w)
            for w in (
                "never exceeds",
                "must not be above",
                "never above",
                "not over",
                "should not go above",
                "without exceeding",
                "not >",
                "不超过",
                "不得超過",
            )
        ),
    ],
)
def test_negated_comparison(comparator: str, words: str) -> None:
    parsed, _ = parse_value(f"{words} 200 MPa", "MPa", "MIN")
    assert parsed is not None and parsed.comparator == comparator


@pytest.mark.parametrize(
    "words",
    [
        "may fall below 200 MPa",
        "is less than 200 MPa in rare cases",
        "below 200 MPa is not accepted",
        "above 200 MPa is rejected",
        "is not guaranteed to be above 200 MPa",
        "does not usually fall below 200 MPa",
    ],
)
def test_unclear_comparison_goes_to_a_person(words: str) -> None:
    assert parse_value(words, "MPa", "MIN") == (None, "COMPARISON_UNCLEAR")
    assert run(text(f"Tensile strength {words}"), "AFP-1", DATASHEET)[TENSILE].startswith(OPEN)


def rows(genre: str, *cells: tuple[str, str]) -> str:
    head = ["Row", "Tensile strength"]
    out = [Row(0, head, "table", page=1, header=head, is_header=True, table=1)]
    out += [Row(i, list(c), "table", page=1, header=head, table=1) for i, c in enumerate(cells, 1)]
    got = run(Document("x", "pdf", out), "AFP-1", genre)[TENSILE]
    return got.replace(" (no limit form)", "")


@pytest.mark.parametrize(
    ("genre", "cells", "want"),
    [
        (COA, [("Specification", "200 MPa")], ""),
        (COA, [("Limit", "200 MPa"), ("Lot A1", "100 MPa")], "STATED 100"),
        (COA, [("Specification", "200 MPa"), ("Result", "100 MPa")], "STATED 100"),
        (COA, [("Previous lot", "200 MPa"), ("This lot", "100 MPa")], ""),
        (COA, [("First test", "100 MPa"), ("Retest", "210 MPa")], ""),
        (DATASHEET, [("Plant 1", "min. 200 MPa"), ("Plant 2", "min. 170 MPa")], ""),
        (DATASHEET, [("Internal limit", "min. 200 MPa"), ("Limit", "min. 170 MPa")], "STATED 170"),
        (DATASHEET, [("Internal limit", "min. 200 MPa")], ""),
    ],
)
def test_rows_under_a_named_column(genre: str, cells: list[tuple[str, str]], want: str) -> None:
    got = rows(genre, *cells)
    assert got == want if want else got.startswith(OPEN)
