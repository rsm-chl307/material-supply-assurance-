"""Extractor 0.2.0 on hand-made fixtures (SYNTHETIC; written for these tests, not generated).

The fixtures use layouts and wording written by hand for the tests. They are deliberately not
copies of the generator's holdout layouts: the holdout must stay unseen by development. Each
fixture states one rule:

* multi-lot certificates: no STATED result unless the delivered lot is known;
* annex delegation resolved inside the document;
* product cards and side-by-side product grids;
* prose requirements with comparator words.
"""

from __future__ import annotations

from importlib import resources
from pathlib import Path
from typing import Any

import pytest

from spec_compliance.v3.extract import Extraction, Extractor, Query
from spec_compliance.v3.lots import scan_lots
from spec_compliance.v3.reader import Document, Row, _assign_sections, read_document
from spec_compliance.v3.register import FamilySpec, load_register

Spec = list[tuple[Any, ...]]


@pytest.fixture(scope="module")
def register() -> dict[str, FamilySpec]:
    path = resources.files("synthetic_data.spec_v3") / "ctq_register.json"
    with resources.as_file(path) as p:
        return load_register(Path(p))


def make_doc(spec: Spec, fmt: str = "pdf") -> Document:
    """("h", text, level) heading; ("p", text) one-cell text line; ("t", cells, header?) table
    row; ("l", cells) a text line split into cells; ("new",) starts a new table."""
    doc = Document("handmade", fmt)
    table = 0
    in_table = False
    for item in spec:
        kind = item[0]
        if kind == "h":
            doc.rows.append(Row(0, [item[1]], "heading", page=1, level=item[2]))
            in_table = False
        elif kind == "p":
            doc.rows.append(Row(0, [item[1]], "text", page=1))
            in_table = False
        elif kind == "l":
            doc.rows.append(Row(0, list(item[1]), "text", page=1))
            in_table = False
        elif kind == "new":
            in_table = False
        else:
            if not in_table:
                table += 1
                in_table = True
            header = len(item) > 2 and bool(item[2])
            doc.rows.append(Row(0, list(item[1]), "table", page=1, table=table, is_header=header))
    for i, row in enumerate(doc.rows):
        row.index = i
    _assign_sections(doc)
    return doc


def run(
    register: dict[str, FamilySpec],
    spec: Spec | Document,
    genre: str,
    families: dict[str, str | None] | None = None,
    product: str | None = None,
    lot: str | None = None,
) -> dict[str, Extraction]:
    doc = spec if isinstance(spec, Document) else make_doc(spec)
    q = Query(families or {"SOLAR_GLASS": "FRONT_AR"}, product, genre, lot)
    return {e.ctq_id: e for e in Extractor(register).extract(doc, q)}


def val(e: Extraction) -> str | None:
    assert e.value is not None, (e.status, e.reason)
    v = e.value
    return v.get("value") or v.get("lower") or v.get("upper") or v.get("nominal")


# --- multi-lot certificates ---------------------------------------------------------------

HEAD: Spec = [
    ("h", "Certificate of Analysis", 1),
    ("t", ["Supplier", "Handmade Glass Works"]),
    ("t", ["Product", "HG-320AR"]),
]
LOT_COLUMNS: Spec = [
    ("new",),
    ("t", ["Item", "Unit", "Specification", "Lot HG2611-01", "Lot HG2611-02", "Lot HG2611-03"], 1),
    ("t", ["Solar transmittance", "%", "≥ 93.5", "93.9", "94.1", "93.7"]),
    ("t", ["Fe2O3", "ppm", "≤ 120", "101", "97", "110"]),
    ("t", ["Surface compressive stress", "MPa", "≥ 90", "96", "99", "94"]),
]


def test_lots_as_columns_without_marker_is_never_stated(register: dict[str, FamilySpec]) -> None:
    out = run(register, HEAD + LOT_COLUMNS, "COA_OR_CERT")
    for ctq in ("GL.TRANSMITTANCE", "GL.IRON", "GL.SURFACE_STRESS"):
        assert out[ctq].status == "NEEDS_REVIEW"
        assert out[ctq].reason.startswith("MULTI_LOT: 3 lots")
        assert out[ctq].citation is not None  # the reviewer is shown where the results are


def test_lots_as_columns_marker_legend_selects_delivered_lot(
    register: dict[str, FamilySpec],
) -> None:
    spec = [
        *HEAD,
        ("new",),
        (
            "t",
            ["Item", "Unit", "Specification", "Lot HG2611-01", "Lot HG2611-02 *", "Lot HG2611-03"],
            1,
        ),
        *LOT_COLUMNS[2:],
        ("p", "* Lot supplied under this order."),
    ]
    out = run(register, spec, "COA_OR_CERT")
    assert out["GL.TRANSMITTANCE"].status == "STATED"
    assert val(out["GL.TRANSMITTANCE"]) == "94.1"
    assert val(out["GL.IRON"]) == "97"
    assert "lot HG2611-02 (marker)" in out["GL.IRON"].context


def test_lots_as_columns_buyer_lot_selects_column(register: dict[str, FamilySpec]) -> None:
    out = run(register, HEAD + LOT_COLUMNS, "COA_OR_CERT", lot="HG2611-03")
    assert val(out["GL.TRANSMITTANCE"]) == "93.7"
    assert val(out["GL.SURFACE_STRESS"]) == "94"


def test_lots_as_rows_delivered_field(register: dict[str, FamilySpec]) -> None:
    spec = [
        *HEAD,
        ("t", ["Delivered batch", "B-77312"]),
        ("new",),
        ("t", ["Batch No.", "Solar transmittance (%)", "Fe2O3 (ppm)"], 1),
        ("t", ["B-77310", "93.6", "118"]),
        ("t", ["B-77311", "93.8", "104"]),
        ("t", ["B-77312", "94.2", "99"]),
    ]
    out = run(register, spec, "COA_OR_CERT")
    assert val(out["GL.TRANSMITTANCE"]) == "94.2"
    assert val(out["GL.IRON"]) == "99"
    # The same table without the delivered field: refused.
    out = run(register, spec[:3] + spec[4:], "COA_OR_CERT")
    assert out["GL.IRON"].status == "NEEDS_REVIEW"


def test_lot_blocks_with_shipped_marker(register: dict[str, FamilySpec]) -> None:
    def block(lot: str, t: str, fe: str) -> Spec:
        return [
            ("h", f"Lot {lot} test results", 2),
            ("t", ["Item", "Requirement", "Result"], 1),
            ("t", ["Solar transmittance", "≥ 93.5 %", t]),
            ("t", ["Fe2O3", "≤ 120 ppm", fe]),
            ("new",),
        ]

    spec = [
        *HEAD,
        ("p", "Shipped lot: 2611A-02"),
        *block("2611A-01", "93.6", "115"),
        *block("2611A-02", "94.4", "92"),
    ]
    out = run(register, spec, "COA_OR_CERT")
    assert val(out["GL.TRANSMITTANCE"]) == "94.4"
    assert val(out["GL.IRON"]) == "92"
    unmarked = [x for x in spec if x != ("p", "Shipped lot: 2611A-02")]
    out = run(register, unmarked, "COA_OR_CERT")
    assert {out[c].status for c in ("GL.TRANSMITTANCE", "GL.IRON")} == {"NEEDS_REVIEW"}


def test_lot_list_in_header_field_refuses(register: dict[str, FamilySpec]) -> None:
    spec = [
        *HEAD,
        ("t", ["Lot No.", "HG2611-01, HG2611-02"]),
        ("new",),
        ("t", ["Item", "Specification", "Result"], 1),
        ("t", ["Fe2O3", "≤ 120 ppm", "101"]),
    ]
    out = run(register, spec, "COA_OR_CERT")
    assert out["GL.IRON"].status == "NEEDS_REVIEW"
    assert scan_lots(make_doc(spec)).ids == ["HG2611-01", "HG2611-02"]


def test_single_lot_certificate_and_lot_mismatch(register: dict[str, FamilySpec]) -> None:
    spec = [
        *HEAD,
        ("t", ["Lot / batch", "L26010112"]),
        ("t", ["PO No.", "PO-010112"]),
        ("new",),
        ("t", ["Item", "Specification", "Result"], 1),
        ("t", ["Fe2O3", "≤ 120 ppm", "101"]),
    ]
    assert scan_lots(make_doc(spec)).ids == ["L26010112"]  # the PO number is not a lot
    assert val(run(register, spec, "COA_OR_CERT")["GL.IRON"]) == "101"
    assert val(run(register, spec, "COA_OR_CERT", lot="L26010112")["GL.IRON"]) == "101"
    wrong = run(register, spec, "COA_OR_CERT", lot="L26010199")["GL.IRON"]
    assert wrong.status == "NEEDS_REVIEW" and wrong.reason.startswith("LOT_MISMATCH")


def test_lot_columns_through_csv_reader(register: dict[str, FamilySpec], tmp_path: Path) -> None:
    path = tmp_path / "coa.csv"
    path.write_text(
        "Certificate of Analysis\n\nProduct,HG-320AR\n\n"
        "Item,Unit,Lot HG2611-01,Lot HG2611-02\nFe2O3,ppm,101,97\n",
        encoding="utf-8",
    )
    doc = read_document(path)
    assert any(r.is_header for r in doc.rows)  # a lot header is not read as a value row
    assert run(register, doc, "COA_OR_CERT")["GL.IRON"].status == "NEEDS_REVIEW"
    assert val(run(register, doc, "COA_OR_CERT", lot="HG2611-02")["GL.IRON"]) == "97"


# --- annex in the same document -----------------------------------------------------------


def test_annex_reference_inside_document_is_followed(register: dict[str, FamilySpec]) -> None:
    spec = [
        ("h", "Purchase specification - front glass", 1),
        ("h", "3 Requirements", 2),
        ("t", ["Characteristic", "Requirement"], 1),
        ("t", ["Solar transmittance", "per Annex C"]),
        ("t", ["Fe2O3", "per Attachment 4"]),
        ("t", ["Overall bow", "see Annex C"]),
        ("new",),
        ("h", "Annex C Optical and flatness limits", 2),
        ("t", ["Item", "Limit"], 1),
        ("t", ["Solar transmittance", "≥ 93.8 %"]),
    ]
    out = run(register, spec, "BUYER_PURCHASE_SPEC")
    t = out["GL.TRANSMITTANCE"]
    assert t.status == "STATED" and val(t) == "93.8"
    assert [c.role for c in t.chain] == ["POINTER"]  # the referring row stays in the chain
    assert t.citation is not None and t.citation.section[-1].startswith("Annex C")
    # Attachment 4 is not in the document: still a delegation.
    assert out["GL.IRON"].status == "DELEGATED" and out["GL.IRON"].delegated_to == "Attachment 4"
    # Annex C is present but has no bow value: refused, not delegated or guessed.
    assert out["GL.BOW"].status == "NEEDS_REVIEW"


# --- product cards and grids --------------------------------------------------------------


def test_product_cards_in_sequence(register: dict[str, FamilySpec]) -> None:
    spec = [
        ("h", "Product catalogue 2026", 1),
        ("p", "HG-320AR"),
        ("p", "Solar transmittance: ≥ 93.5 %"),
        ("p", "Fe2O3: ≤ 120 ppm"),
        ("p", "HG-400AR Thick front glass"),
        ("p", "Solar transmittance: ≥ 92.0 %"),
        ("p", "Fe2O3: ≤ 150 ppm"),
    ]
    out = run(register, spec, "SUPPLIER_CATALOGUE", product="HG-400AR")
    assert val(out["GL.TRANSMITTANCE"]) == "92"
    assert val(out["GL.IRON"]) == "150"
    # Without the ordered product the two cards disagree: a conflict, never a pick.
    assert run(register, spec, "SUPPLIER_CATALOGUE")["GL.IRON"].status == "CONFLICT"


def test_product_grid_side_by_side(register: dict[str, FamilySpec]) -> None:
    spec = [
        ("h", "Front glass range", 1),
        ("l", ["HG-320AR", "HG-400AR", "HG-500AR"]),
        (
            "l",
            [
                "Solar transmittance: ≥ 93.5 %",
                "Solar transmittance: ≥ 92.0 %",
                "Solar transmittance: ≥ 91.0 %",
            ],
        ),
        ("l", ["Fe2O3", "≤ 120 ppm", "Fe2O3", "≤ 150 ppm", "Fe2O3", "≤ 200 ppm"]),
        ("l", ["Surface compressive stress: ≥ 90 MPa", "≥ 90 MPa"]),  # cannot be assigned
    ]
    out = run(register, spec, "SUPPLIER_CATALOGUE", product="HG-400AR")
    assert val(out["GL.TRANSMITTANCE"]) == "92"
    assert val(out["GL.IRON"]) == "150"
    stress = out["GL.SURFACE_STRESS"]  # the row's cells do not fit the grid: never a pick
    assert stress.status == "NEEDS_REVIEW" and "PRODUCT_GRID_AMBIGUOUS" in stress.reason
    other = run(register, spec, "SUPPLIER_CATALOGUE", product="HG-999AR")
    assert other["GL.IRON"].status == "NOT_STATED"


# --- prose ---------------------------------------------------------------------------------


def test_prose_comparator_words_and_several_requirements(register: dict[str, FamilySpec]) -> None:
    spec = [
        ("h", "Product description", 1),
        (
            "p",
            "The glass offers a solar transmittance of at least 93.6 % and the Fe2O3 content "
            "does not exceed 110 ppm. Surface compressive stress is 95 MPa or more.",
        ),
        ("p", "Overall bow: less than 0.2 %."),
    ]
    out = run(register, spec, "SUPPLIER_DATASHEET")
    t, fe, ss, bow = (
        out[c] for c in ("GL.TRANSMITTANCE", "GL.IRON", "GL.SURFACE_STRESS", "GL.BOW")
    )
    assert (t.value or {}).get("lower") == "93.6"
    assert (fe.value or {}).get("upper") == "110"
    assert (ss.value or {}).get("lower") == "95"
    assert bow.value is not None and bow.value["upper"] == "0.2"
    assert bow.value["upper_inclusive"] is False
    for e in (t, fe, ss):
        assert e.citation is not None and e.citation.quote  # cited to the sentence's row
