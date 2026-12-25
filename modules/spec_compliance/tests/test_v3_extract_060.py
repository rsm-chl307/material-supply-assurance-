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
        "以上数值仅供参考。",
    ],
)
def test_a_remark_that_all_values_are_typical_makes_reference_values(remark: str) -> None:
    got = read(document("# Data", LINE, "# Notes", remark))["R"]
    assert (got.status, got.authority) == ("STATED", "TYPICAL")
    assert got.value is not None and Decimal(got.value["lower"]) == Decimal("2E15")
    # The row itself promises the value: the document contradicts itself, a person decides.
    got = read(document("# Data", LINE + " (guaranteed)", "# Notes", remark))["R"]
    assert got.status == "NEEDS_REVIEW"


@pytest.mark.parametrize(
    "remark",
    [
        "These data do not constitute any guarantee of properties.",
        "No warranty is given for the accuracy of the information.",
        # About another material in a comparison: no verdict on this product, but a doubt.
        "注: EVA 典型值仅供参考, 具体性能因厂商而异",
    ],
)
def test_a_document_that_promises_nothing_needs_a_person(remark: str) -> None:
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
    got = read(document("# Data", LINE, "# Notes", remark))["R"]
    assert "DISCLAIMER" not in got.reason and got.authority != "TYPICAL"


def series(*titles: str) -> Document:
    doc = document("# Encapsulant sheet", *titles)
    body = [["Test", "Unit", "Result", ""], ["", "", "AB - T12F", "AB - T12B"]]
    body += [["Gloss", "%", "≥ 70", ""], ["Haze", "%", "-", "360"]]
    for cells in body:
        doc.rows.append(Row(len(doc.rows), cells, "table", 1, table=1, header=body[0]))
    return doc


def test_a_series_title_is_not_another_product() -> None:
    # Only the row with a value in the column of the other product is left out.
    assert product_view(series("T1200 Series"), "AB - T12F")[1] == {5}
    assert product_view(series("T1200 系列"), "AB - T12F")[1] == {5}


def test_a_series_title_may_begin_another_card() -> None:
    assert 5 in product_view(series("T1200 Series", "T1300 Series"), "AB - T12F")[1]
    # Our product was named before: what follows the title may be about the other one.
    assert 5 in product_view(series("AB - T12F", "T1200 Series"), "AB - T12F")[1]
