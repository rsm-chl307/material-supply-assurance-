"""Extractor 0.4.0 (ADR-039): a value counts only if everything around it is understood.

Hand-written cases in wordings that no synthetic layout uses. ``OPEN`` means that a person decides.
"""

from __future__ import annotations

from collections.abc import Sequence

import pytest
from test_v3_extract_030 import run

from spec_compliance.v3.reader import Document, Row

T, TENSILE = "Tensile strength", "AF.TENSILE"
A, B = "min. 200 MPa", "min. 170 MPa"
OPEN = ("NEEDS_REVIEW", "NOT_STATED", "CONFLICT")
DATASHEET, CATALOGUE, COA = "SUPPLIER_DATASHEET", "SUPPLIER_CATALOGUE", "COA_OR_CERT"
HEAD = ["Property", "Value"]


def read(
    *lines: str | Sequence[Sequence[str]], genre: str = DATASHEET, section: str | None = None
) -> str:
    """Strings are text lines; a list of rows is a table whose first row is the header."""
    out: list[Row] = []
    for n, item in enumerate(lines):
        if isinstance(item, str):
            out.append(Row(len(out), [item], "text", page=1))
            continue
        head = list(item[0])
        for k, cells in enumerate(item):
            out.append(
                Row(len(out), list(cells), "table", page=1, header=head, is_header=not k, table=n)
            )
    for r in out:
        r.section = (section,) if section else ()
    return run(Document("x", "pdf", out), "AFP-1", genre)[TENSILE].replace(" (no limit form)", "")


def is_open(got: str) -> bool:
    return got.startswith(OPEN)


def test_plain_values_are_still_read() -> None:
    assert read([HEAD, [T, A]]) == "STATED 200"
    assert read(f"{T}: {A}") == "STATED 200"
    assert read([HEAD, [T, A]], "All values are guaranteed for each delivery.") == "STATED 200"
    assert read([["Property", "Value", "Method"], [T, A, "ISO 6892-1"]]) == "STATED 200"
    line = "Packaging: the humidity in the box shall be below 50 %."
    assert read([HEAD, [T, A]], line) == "STATED 200"


STATUS = (
    "Retired", "Expired", "Rescinded", "Out of date", "Revoked", "Legacy", "Until 2024",
    "Before revision C", "Discontinued", "For history", "Not for new orders", "Pending", "Planned",
    "From 2027", "Under discussion", "Desired", "Inquiry", "Tender", "Market average", "Benchmark",
    "Rival product", "Pilot line", "Prototype", "Simulated", "Estimated", "Approx.",
    "Subject to confirmation", "To be confirmed", "TBD", "Provisional",
)  # fmt: skip


@pytest.mark.parametrize("word", STATUS)
def test_a_status_nobody_taught(word: str) -> None:
    assert is_open(read([["Property", "Status", "Value"], [T, word, A]]))
    assert is_open(read([["Property", word], [T, A]]))
    assert is_open(read([HEAD, [T, f"{A} ({word.lower()})"]]))
    assert is_open(read(f"{word} {T.lower()}: {A}"))
    assert is_open(read(f"{T}: {A}", f"{word}."))
    assert is_open(read([HEAD, [T, A], ["", word]]))
    assert is_open(read([HEAD, [T, A]], section=f"{word} values"))


@pytest.mark.parametrize(
    ("old", "new"),
    [("withdrawn", "valid"), ("no longer valid", "current"), ("superseded", "in force")],
)
def test_row_without_a_name_belongs_to_the_item_above(old: str, new: str) -> None:
    head = ["Property", "Status", "Value"]
    assert read([head, [T, old, A], ["", new, B]]) == "STATED 170"
    assert read([head, [T, new, B], ["", old, A]]) == "STATED 170"
    assert read([head, [T, "", ""], ["", old, A], ["", new, B]]) == "STATED 170"


@pytest.mark.parametrize(("one", "two"), [("Old", "New"), ("Edition 1", "Edition 2"), ("A", "B")])
def test_two_values_without_a_clear_status(one: str, two: str) -> None:
    assert is_open(read([["Property", "Issue", "Value"], [T, one, A], ["", two, B]]))


@pytest.mark.parametrize(
    "line",
    [
        "AFP-1: tensile strength min. 170 MPa.",
        "Type AFP-1 has min. 170 MPa.",
        "Exception: AFP-1, 170 MPa",
        "AFP-1 deviates from the series, see drawing.",
        "All types except AFP-1.",
        "AFP-1 is made of a softer alloy.",
        "Lower strength applies to AFP-1.",
        "For T5 temper: min. 170 MPa",
        "Below 2 mm wall thickness: min. 170 MPa",
        "Transverse: min. 170 MPa",
        "The buyer accepted 170 MPa on 3 May.",
        "These values apply to samples cut lengthwise.",
        "All values ± 15 %.",
        "Mechanical values reduced by 15 % after anodising.",
        "The binding value is agreed per order.",
        "Corrigendum: replace 200 by 170.",
        "a) valid for AFP-3 only",
    ],
)
def test_a_line_beside_the_table_changes_the_value(line: str) -> None:
    assert is_open(read([HEAD, [T, A]], line, genre=CATALOGUE))
    assert is_open(read([["Property", "Value", "Remark"], [T, A, line]]))


@pytest.mark.parametrize(
    "table",
    [
        [["Type", "Note"], ["AFP-1", "lower strength"]],
        [["Type", "Item 1"], ["AFP-1", B]],
        [["No.", "Type", "Changed to"], ["1", "AFP-1", B]],
    ],
)
def test_exception_table_that_cannot_be_read(table: list[list[str]]) -> None:
    assert is_open(read([HEAD, [T, A]], "Deviating types", table, genre=CATALOGUE))
    assert is_open(read("Deviating types", table, "Series", [HEAD, [T, A]], genre=CATALOGUE))


@pytest.mark.parametrize(
    ("heads", "cells", "want"),
    [
        (["Limit", "Specimen 1", "Specimen 2", "Mean"], [A, "205 MPa", "215 MPa", "210 MPa"], 210),
        (["Limit", "Specimen 1", "Specimen 2", "Mean"], [A, "190 MPa", "230 MPa", "210 MPa"], 0),
        (["Limit", "Lowest", "Average"], [A, "190 MPa", "205 MPa"], 0),
        (["Limit", "Result", "Range"], [A, "205 MPa", "190-215 MPa"], 0),
        (["Limit", "Head", "Tail", "Mean"], [A, "210 MPa", "190 MPa", "205 MPa"], 0),
    ],
)
def test_one_specimen_outside_the_limit(heads: list[str], cells: list[str], want: int) -> None:
    got = read([["Item", *heads], [T, *cells]], genre=COA)
    assert got == f"STATED {want}" if want else is_open(got)
