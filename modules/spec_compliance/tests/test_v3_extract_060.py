"""Extractor 0.6.0 (ADR-051): errors found in real documents by the blind test CA-121.

The texts are written for the test; the layouts are those of the documents."""

from __future__ import annotations

from decimal import Decimal

import pytest

from spec_compliance.v3.extract import Extraction, Extractor, Query
from spec_compliance.v3.layouts import _card_code, product_view
from spec_compliance.v3.reader import Document, Row
from spec_compliance.v3.register import CtqSpec, FamilySpec
from spec_compliance.v3.values import parse_value

ITEMS = (
    CtqSpec(
        "IP", "JB", "IP rating", ("IP rating",), "CATEGORICAL", "CATEGORICAL", "1", frozenset()
    ),
    CtqSpec("R", "JB", "Resistivity", ("Resistivity",), "NUMERIC", "MIN", "ohm*cm", frozenset()),
)
FAMILY = FamilySpec("JB", "JB", "Junction box", "", {"STANDARD": "Junction box"}, ITEMS)


def document(*lines: str) -> Document:
    """ "# x" is a heading."""
    doc = Document("x", "pdf")
    section: tuple[str, ...] = ()
    for i, line in enumerate(lines):
        head = line.startswith("# ")
        section = (line[2:],) if head else section
        doc.rows.append(
            Row(i, [line.removeprefix("# ")], "heading" if head else "text", 1, level=2 * head)
        )
        doc.rows[-1].section = section
    return doc


def read(doc: Document, product: str = "Solar box with lid") -> dict[str, Extraction]:
    query = Query({"JB": "STANDARD"}, product, "SUPPLIER_DATASHEET")
    return {x.ctq_id: x for x in Extractor({"JB": FAMILY}).extract(doc, query)}


@pytest.mark.parametrize("text", ["≥1×1015 Ω·cm", "≥ 1 x 10 15 Ω·cm", "1.5*1013"])
def test_a_lost_exponent_is_never_read_as_the_factor(text: str) -> None:
    assert parse_value(text, "ohm*cm", "MIN") == (None, "UNPARSEABLE")


def test_a_written_exponent_is_read() -> None:
    parsed = parse_value("≥1 × 10^15 Ω-cm", "ohm*cm", "MIN")[0]
    assert parsed is not None and parsed.lower == Decimal("1E15")


CATALOGUE = (
    "# Solar box with lid",
    "# Description",
    "For small modules.",
    "# Data",
    "Colour: black",
    "# Plug with cap",
    "# Description",
    "# Data",
    "IP rating: IP65",
    "All goods are sold as seen.",
)


def test_a_value_of_another_catalogue_entry_is_not_used() -> None:
    assert read(document(*CATALOGUE))["IP"].status == "NOT_STATED"
    own = [x.replace("Colour: black", "IP rating: IP68") for x in CATALOGUE]
    got = read(document(*own))["IP"]
    assert got.status == "STATED" and got.value is not None and got.value["allowed"] == ["IP68"]
    other = read(document(*CATALOGUE), "Plug with cap")["IP"]
    assert other.status == "STATED" and other.value is not None
    assert other.value["allowed"] == ["IP65"]


def test_remarks_in_a_catalogue_stay_visible() -> None:
    excluded = product_view(document(*CATALOGUE), "Solar box with lid")[1]
    assert 8 in excluded and 9 not in excluded
    # One entry only, or a product with a code: nothing changes.
    assert product_view(document(*CATALOGUE[:5]), "Solar box with lid")[1] == set()


def test_a_management_standard_is_not_a_product() -> None:
    assert _card_code(Row(0, ["ISO14001"], "text")) is None
    assert _card_code(Row(0, ["AB-140"], "text")) == "AB-140"


LINE = "Resistivity: ≥ 2 × 10^15 Ω·cm"


@pytest.mark.parametrize(
    "remark",
    [
        "The values above are typical test results and are provided for reference.",
        "These data do not constitute any guarantee of properties.",
        "No warranty is given for the accuracy of the information.",
        "以上数值仅供参考。",
    ],
)
def test_a_remark_on_the_whole_document_needs_a_person(remark: str) -> None:
    got = read(document("# Data", LINE, "# Notes", remark))["R"]
    assert got.status == "NEEDS_REVIEW" and "DISCLAIMER" in got.reason


@pytest.mark.parametrize(
    "remark",
    [
        "Typical values are for information.",
        'The figures under "Lots of last year" are for information.',
        "The supplier guarantees all values of this sheet.",
    ],
)
def test_other_remarks_leave_the_limits_alone(remark: str) -> None:
    assert "DISCLAIMER" not in read(document("# Data", LINE, "# Notes", remark))["R"].reason
