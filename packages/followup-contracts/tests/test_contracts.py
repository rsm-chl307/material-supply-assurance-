from __future__ import annotations

from datetime import date
from pathlib import Path

import pytest
from pydantic import ValidationError

from domain_contracts.provenance import DataOrigin
from followup_contracts import (
    Contact,
    ContactKind,
    ErpSnapshot,
    InternalReport,
    LineResult,
    LineStatus,
    OpenPoLine,
    SupplierDraft,
)
from followup_contracts.schema_export import render_schemas

SCHEMAS = Path(__file__).parents[1] / "schemas"


def line(**more: object) -> OpenPoLine:
    base = {"po_id": "PO-1", "line_no": 1, "material_id": "M-1", "supplier_id": "S-1"}
    base |= {"supplier_name": "Supplier", "ordered_qty": "10", "unit": "PCS"}
    return OpenPoLine.model_validate(base | {"due_date": date(2027, 1, 8)} | more)


def test_an_order_line_appears_once() -> None:
    more = {"needs": (), "stock": (), "data_origin": DataOrigin.SYNTHETIC}
    ErpSnapshot(as_of=date(2027, 1, 4), orders=(line(), line(line_no=2)), **more)
    with pytest.raises(ValidationError, match="appears twice"):
        ErpSnapshot(as_of=date(2027, 1, 4), orders=(line(), line()), **more)


def test_a_changed_line_has_a_difference() -> None:
    with pytest.raises(ValidationError, match="only a changed line"):
        LineResult(po_id="PO-1", line_no=1, material_id="M-1", status=LineStatus.CHANGED)


def test_a_contact_is_either_internal_or_of_a_supplier() -> None:
    more = {"contact_id": "C-1", "name": "A", "email": "a@example.com"}
    Contact(kind=ContactKind.INTERNAL, **more)
    with pytest.raises(ValidationError):
        Contact(kind=ContactKind.SUPPLIER, **more)
    with pytest.raises(ValidationError):
        Contact(kind=ContactKind.INTERNAL, supplier_id="S-1", **more)


def test_a_supplier_draft_has_no_place_for_internal_data() -> None:
    assert set(SupplierDraft.model_fields) == {
        "draft_id",
        "audience",
        "supplier_id",
        "language",
        "subject",
        "body",
    }
    draft = SupplierDraft(
        draft_id="D-1", supplier_id="S-1", language="en", subject="PO-1", body="Please confirm."
    )
    with pytest.raises(ValidationError):
        InternalReport.model_validate(draft.model_dump())


def test_the_committed_schemas_are_current() -> None:
    for name, content in render_schemas().items():
        assert (SCHEMAS / name).read_text("utf-8") == content
