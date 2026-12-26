"""Repairs of extractor 0.12.0 (ADR-060). SYNTHETIC rows in the form of the known documents."""

from __future__ import annotations

import pytest

from spec_compliance.v3.layouts import product_view
from spec_compliance.v3.reader import Document, Row

LINE = "_" * 40


def doc(*rows: tuple[str, str]) -> Document:
    out = [Row(i, text.split("|"), kind, 1) for i, (kind, text) in enumerate(rows)]
    return Document("synthetic.pdf", "pdf", out, 1)


def excluded(d: Document, product: str) -> set[int]:
    return product_view(d, product)[1]


def test_a_drawn_line_does_not_begin_another_entry() -> None:
    rows = [("heading", LINE), ("heading", "Pure Alcohol"), ("heading", LINE)]
    rows += [("text", "Purity|wt%|99.8 Min"), ("heading", LINE)]
    assert excluded(doc(*rows), "Pure Alcohol") == set()
    # A subheading with words still separates the entries of a catalogue.
    parts = [("heading", "Pure Alcohol"), ("heading", "Properties"), ("text", "Purity|99.8")]
    parts += [("heading", "Raw Alcohol"), ("heading", "Properties"), ("text", "Purity|95.0")]
    assert 5 in excluded(doc(*parts), "Pure Alcohol")


@pytest.mark.parametrize("mark", ["V5 (11/24)", "Rev 2 (03/2021)", "V1.2 (01.02.2024)"])
def test_the_version_of_the_sheet_is_no_product(mark: str) -> None:
    rows = [("text", "DATA SHEET 2110"), ("text", mark), ("text", "Thickness|1.10 mm")]
    assert excluded(doc(*rows), "2110") == set()


@pytest.mark.parametrize("title", ["V5", "V5 (black)", "HG-330"])
def test_another_product_still_has_its_own_card(title: str) -> None:
    rows = [("text", "DATA SHEET 2110"), ("text", title), ("text", "Thickness|1.10 mm")]
    assert excluded(doc(*rows), "2110") == {2}
