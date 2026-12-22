"""Extractor 0.3.0: one small hand-written document per error found on the released layouts."""

from __future__ import annotations

from decimal import Decimal
from importlib import resources
from pathlib import Path

import pytest

from spec_compliance.assessment.plausibility import from_condition
from spec_compliance.v3.extract import Extractor, Query, _clauses, _paragraphs
from spec_compliance.v3.names import raw_end as _raw_end
from spec_compliance.v3.reader import Document, Row
from spec_compliance.v3.register import load_register
from spec_compliance.v3.values import parse_value


def text(*lines: str) -> Document:
    return Document("x", "pdf", [Row(i, [t], "text", page=1) for i, t in enumerate(lines)])


def lines(doc: Document) -> list[str]:
    return [r.text for r in _paragraphs(doc) if r.text]


@pytest.mark.parametrize(
    ("before", "after"),
    [
        ("Sb2O3: max.", "0.16%. Wear loss: max. 3%."),
        ("Peak reverse voltage: 45", "V min."),
        ("Adhesion: min. 65 N/cm. Heat shrinkage", "MD: < 3.0%."),
        ("IP rating: IP68 (1 m, 1 h,", "Mated), certified."),
    ],
)
def test_wrapped_sentence_is_joined(before: str, after: str) -> None:
    assert lines(text(before, after)) == [f"{before} {after}"]


@pytest.mark.parametrize(
    ("first", "second"),
    [
        ("Thickness: 2.0 mm.", "Width: 1134 mm."),
        ("4.1 Film type: EVA", "4.2 Gel content: min. 75%"),
        ("Rated current ........ 30 A", "Rated voltage ........ 1500 V"),
    ],
)
def test_separate_lines_stay_separate(first: str, second: str) -> None:
    assert lines(text(first, second)) == [first, second]


def test_joined_row_keeps_position_and_numbering() -> None:
    doc = text("Fe2O3: max.", "115 ppm.", "Next: 1 mm.")
    rows = _paragraphs(doc)
    assert [r.index for r in rows] == [0, 1, 2]
    assert rows[1].cells == []
    assert len(doc.rows[0].cells) == 1 and doc.rows[0].text == "Fe2O3: max."  # input unchanged


def test_ocr_lines_and_other_sections_are_not_joined() -> None:
    doc = text("Fe2O3: max.", "115 ppm.")
    doc.ocr_layer = True
    assert len(lines(doc)) == 2
    other = text("Fe2O3: max.", "115 ppm.")
    other.rows[1].section = ("Other",)
    assert len(lines(other)) == 2


def test_clauses_split_after_a_number_but_not_inside_parentheses() -> None:
    assert _clauses("Fragments: between 43 and 117. Wear loss: max. 3% (a; b). Weight: 2 kg.") == [
        "Fragments: between 43 and 117",
        "Wear loss: max. 3% (a; b)",
        "Weight: 2 kg.",
    ]
    dotted = "Connector ........ MC4-EVO2 [condition: same-brand pair]"
    assert _clauses(dotted) == [dotted]


def test_label_end_ignores_leading_separators() -> None:
    assert _raw_end(". Sb2O3: max", len("sb2o3")) == len(". Sb2O3")


def test_speed_is_not_a_minimum() -> None:
    parsed, _ = parse_value("60 N/cm at 100 mm/min", "N/cm", "MIN")
    assert parsed is None or parsed.lower != Decimal(100)


def test_zero_with_three_decimals_is_a_decimal_comma() -> None:
    parsed, _ = parse_value("max. 0,005 Ω", "mohm", "MAX")
    assert parsed is not None and parsed.upper == Decimal(5)


def test_unit_written_after_the_bound_word() -> None:
    parsed, _ = parse_value("1.5 min. kV", "V", "MIN")
    assert parsed is not None and parsed.lower == Decimal(1500)


def test_converted_value_is_not_blamed_on_the_condition() -> None:
    value = {"nominal": "2.0"}
    ctx = "nominal thickness: 2.0 mm"
    assert from_condition(value, "2000 ± 130 μm " + ctx, ctx) is None
    assert from_condition(value, "see note " + ctx, ctx) is not None


def test_test_time_is_not_a_minimum() -> None:
    assert parse_value("120 °C, 3 min", "%", "MAX")[0] is None


# -- whole documents -------------------------------------------------------------------------


def run(doc: Document, product: str, genre: str = "SUPPLIER_DATASHEET") -> dict[str, str]:
    path = resources.files("synthetic_data.spec_v3") / "ctq_register.json"
    with resources.as_file(path) as p:
        reg = load_register(Path(p))
    ctq_prefix = {"SG": "GL.", "EF": "EN.", "JX": "JB.", "AF": "AF."}[product[:2]]
    family = next(f for f in reg.values() if f.ctqs[0].ctq_id.startswith(ctq_prefix))
    query = Query({family.code: next(iter(family.variants))}, product, genre)
    out = {}
    for e in Extractor(reg).extract(doc, query):
        v = e.value or {}
        shown = v.get("lower") or v.get("upper") or v.get("value") or v.get("nominal")
        out[e.ctq_id] = f"{e.status} {shown or ','.join(v.get('allowed', []))}".strip()
        if v.get("comparator") == "POINT":
            out[e.ctq_id] += " (no limit form)"
    return out


def cards(first: str, second: str) -> Document:
    rows = []
    for code, limit in ((first, "80"), (second, "95")):
        heading = Row(0, [f"Card: {code}"], "heading", page=1, level=2)
        value = Row(0, [f"Surface stress ........ min. {limit} MPa"], "text", page=1)
        value.section = heading.section = (f"Card: {code}",)
        rows += [heading, value]
    for i, r in enumerate(rows):
        r.index = i
    return Document("x", "pdf", rows)


def test_only_the_card_of_the_target_is_read() -> None:
    doc = cards("SG-211AR", "SG-221AR")
    assert run(doc, "SG-221AR")["GL.SURFACE_STRESS"] == "STATED 95"
    assert run(doc, "SG-211AR")["GL.SURFACE_STRESS"] == "STATED 80"


def test_scanned_cards_and_product_tables_go_to_a_person() -> None:
    doc = cards("SG-221AR", "SG-2l1AR")
    for r in doc.rows:
        r.kind, r.section = "text", ()
    doc.rows.append(Row(4, ["Card: SG-231AR"], "text", page=1))
    doc.ocr_layer = True
    assert not run(doc, "SG-221AR")["GL.SURFACE_STRESS"].startswith("STATED")
    table = Document("x", "pdf", ocr_layer=True)
    for i, cells in enumerate(
        [["Property", "Unit |SG-211AR", "SG-221AR"], ["Surface stress", "MPa", "min. 80", "[a3"]]
    ):
        table.rows.append(Row(i, cells, "text", page=1))
    assert not run(table, "SG-221AR")["GL.SURFACE_STRESS"].startswith("STATED")


def test_bare_typical_shelf_life_is_not_a_promise() -> None:
    header = ["Property", "Unit", "Typical value"]
    doc = Document("x", "pdf")
    doc.rows = [
        Row(0, header, "table", page=1, table=1, is_header=True),
        Row(1, ["Shelf life", "months", "5"], "table", page=1, table=1, header=header),
    ]
    assert run(doc, "EF-111P")["EN.SHELF_LIFE"] == "STATED 5 (no limit form)"
    note = text("Note: shelf life 4 months when stored sealed at 0-30 °C, 10-60 % RH.")
    assert run(note, "EF-111P")["EN.SHELF_LIFE"] == "STATED 4"


def test_strict_and_inclusive_forms_agree_but_other_limits_conflict() -> None:
    same = text("Rated current: not less than 31 A.", "Rated current: > 31 A.")
    assert run(same, "JX-11130A")["JB.RATED_CURRENT"] == "STATED 31"
    other = text("Rated current: not less than 31 A.", "Rated current: > 35 A.")
    assert run(other, "JX-11130A")["JB.RATED_CURRENT"].startswith("CONFLICT")


def certificate(field: str) -> Document:
    head = ["Item", "Lot L26010112-A", "Lot L26010112-B"]
    doc = Document("x", "pdf")
    doc.rows = [
        Row(0, ["Lot / batch", "L26010112"], "table", page=1, table=1),
        Row(1, [field, "L26010112-B"], "table", page=1, table=1),
        Row(2, head, "table", page=1, table=2, is_header=True),
        Row(3, ["Surface stress (MPa)", "81", "97"], "table", page=1, table=2, header=head),
    ]
    return doc


def test_delivered_sub_lot_is_not_confused_with_its_parent_lot() -> None:
    named = run(certificate("Lot delivered"), "SG-111AR", "COA_OR_CERT")
    assert named["GL.SURFACE_STRESS"] == "STATED 97 (no limit form)"
    unnamed = run(certificate("Other lot"), "SG-111AR", "COA_OR_CERT")
    assert not unnamed["GL.SURFACE_STRESS"].startswith("STATED")
