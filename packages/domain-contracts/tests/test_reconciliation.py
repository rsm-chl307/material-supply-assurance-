"""End-to-end chain reconciliation: split shipments, partial receipts, partial IQC, retest and
staged QA release (OPEN_QUESTIONS.md §6)."""

from __future__ import annotations

from datetime import date, timedelta
from decimal import Decimal

import pytest
from pydantic import ValidationError

from conftest import T0, qty, synthetic
from domain_contracts.base import Unit
from domain_contracts.logistics import ShipmentLine
from domain_contracts.procurement import PurchaseOrderLine
from domain_contracts.receiving import (
    IqcInspection,
    IqcResult,
    QaRelease,
    QaReleaseStatus,
    ReceiptLine,
)
from domain_contracts.reconciliation import (
    ViolationCode,
    available_by_receipt_line,
    reconcile_chain,
)


def po_line(ordered: int = 1000, unit: Unit = Unit.PIECE) -> PurchaseOrderLine:
    return PurchaseOrderLine(
        po_line_id="PO1/1",
        po_id="PO1",
        line_no=1,
        material_id="CELL-TOPCON-182",
        ordered=qty(ordered, unit),
        required_date=date(2027, 1, 15),
        provenance=synthetic(),
    )


def sl(i: int, shipped: int, po_line_id: str = "PO1/1", unit: Unit = Unit.PIECE) -> ShipmentLine:
    return ShipmentLine(
        shipment_line_id=f"SL{i}",
        shipment_id=f"SH{i}",
        po_line_id=po_line_id,
        shipped=qty(shipped, unit),
        provenance=synthetic(),
    )


def rl(i: int, shipment_line_id: str, received: int) -> ReceiptLine:
    return ReceiptLine(
        receipt_line_id=f"RL{i}",
        receipt_id=f"GR{i}",
        shipment_line_id=shipment_line_id,
        received=qty(received),
        provenance=synthetic(),
    )


def iqc(
    inspection_id: str, receipt_line_id: str, attempt: int, inspected: int, accepted: int
) -> IqcInspection:
    rejected = inspected - accepted
    result = (
        IqcResult.PASS if rejected == 0 else IqcResult.FAIL if accepted == 0 else IqcResult.PARTIAL
    )
    return IqcInspection(
        inspection_id=inspection_id,
        receipt_line_id=receipt_line_id,
        attempt=attempt,
        unit=Unit.PIECE,
        inspected_qty=Decimal(inspected),
        accepted_qty=Decimal(accepted),
        rejected_qty=Decimal(rejected),
        result=result,
        completed_at=T0 + timedelta(days=attempt),
        provenance=synthetic("completed_at"),
    )


def rel(release_id: str, inspection_id: str, value: int, released: bool = True) -> QaRelease:
    return QaRelease(
        release_id=release_id,
        inspection_id=inspection_id,
        status=QaReleaseStatus.RELEASED if released else QaReleaseStatus.ON_HOLD,
        quantity=qty(value),
        released_at=T0 + timedelta(days=5) if released else None,
        provenance=synthetic("released_at") if released else synthetic(),
    )


def codes(violations: list) -> set[ViolationCode]:  # type: ignore[type-arg]
    return {v.code for v in violations}


class TestConsistentChain:
    def test_split_partial_retest_staged_release(self) -> None:
        """1000 ordered → shipped 600 + 400; first shipment received 600, second only 300
        (partial receipt); RL1 fails IQC then passes retest; staged QA release on RL1;
        RL2 partially accepted, part on hold."""
        po = [po_line(1000)]
        sls = [sl(1, 600), sl(2, 400)]
        rls = [rl(1, "SL1", 600), rl(2, "SL2", 300)]
        insps = [
            iqc("IQ1a", "RL1", attempt=1, inspected=600, accepted=0),  # fail
            iqc("IQ1b", "RL1", attempt=2, inspected=600, accepted=600),  # retest pass
            iqc("IQ2", "RL2", attempt=1, inspected=300, accepted=250),  # partial
        ]
        rels = [
            rel("QA1", "IQ1b", 400),
            rel("QA2", "IQ1b", 200),  # staged release
            rel("QA3", "IQ2", 250, released=False),  # on hold: not available
        ]
        assert reconcile_chain(po, sls, rls, insps, rels) == []
        available = available_by_receipt_line(insps, rels)
        assert available == {"RL1": (Decimal(600), Unit.PIECE)}
        assert "RL2" not in available  # QA hold → never counted as available


class TestViolations:
    def test_over_shipped(self) -> None:
        v = reconcile_chain([po_line(1000)], [sl(1, 600), sl(2, 500)], [], [], [])
        assert codes(v) == {ViolationCode.OVER_SHIPPED}

    def test_over_received(self) -> None:
        v = reconcile_chain([po_line()], [sl(1, 100)], [rl(1, "SL1", 60), rl(2, "SL1", 50)], [], [])
        assert codes(v) == {ViolationCode.OVER_RECEIVED}

    def test_unit_mismatch_not_converted(self) -> None:
        v = reconcile_chain([po_line(1000, Unit.PIECE)], [sl(1, 10, unit=Unit.SET)], [], [], [])
        assert codes(v) == {ViolationCode.UNIT_MISMATCH}

    def test_missing_references(self) -> None:
        v = reconcile_chain(
            [po_line()],
            [sl(1, 10, po_line_id="PO9/1")],
            [rl(1, "SL404", 1)],
            [iqc("IQ1", "RL404", 1, 1, 1)],
            [rel("QA1", "IQ404", 1)],
        )
        assert codes(v) == {ViolationCode.MISSING_REFERENCE}
        assert len(v) == 4

    def test_duplicate_ids(self) -> None:
        v = reconcile_chain([po_line(), po_line()], [], [], [], [])
        assert codes(v) == {ViolationCode.DUPLICATE_ID}

    def test_over_inspected(self) -> None:
        v = reconcile_chain(
            [po_line()], [sl(1, 100)], [rl(1, "SL1", 100)], [iqc("IQ1", "RL1", 1, 120, 120)], []
        )
        assert codes(v) == {ViolationCode.OVER_INSPECTED}

    def test_duplicate_attempt(self) -> None:
        v = reconcile_chain(
            [po_line()],
            [sl(1, 100)],
            [rl(1, "SL1", 100)],
            [iqc("IQ1", "RL1", 1, 100, 100), iqc("IQ2", "RL1", 1, 100, 100)],
            [],
        )
        assert ViolationCode.DUPLICATE_ATTEMPT in codes(v)

    def test_release_against_superseded_attempt(self) -> None:
        insps = [iqc("IQ1", "RL1", 1, 100, 100), iqc("IQ2", "RL1", 2, 100, 40)]
        rels = [rel("QA1", "IQ1", 100)]
        v = reconcile_chain([po_line()], [sl(1, 100)], [rl(1, "SL1", 100)], insps, rels)
        assert codes(v) == {ViolationCode.RELEASE_FROM_SUPERSEDED_INSPECTION}
        assert available_by_receipt_line(insps, rels) == {}

    def test_over_released(self) -> None:
        v = reconcile_chain(
            [po_line()],
            [sl(1, 100)],
            [rl(1, "SL1", 100)],
            [iqc("IQ1", "RL1", 1, 100, 70)],
            [rel("QA1", "IQ1", 50), rel("QA2", "IQ1", 30)],
        )
        assert codes(v) == {ViolationCode.OVER_RELEASED}

    def test_release_against_pending_inspection(self) -> None:
        pending = IqcInspection(
            inspection_id="IQ1",
            receipt_line_id="RL1",
            attempt=1,
            unit=Unit.PIECE,
            inspected_qty=Decimal(100),
            result=IqcResult.PENDING,
            provenance=synthetic(),
        )
        v = reconcile_chain(
            [po_line()], [sl(1, 100)], [rl(1, "SL1", 100)], [pending], [rel("QA1", "IQ1", 10)]
        )
        assert codes(v) == {ViolationCode.RELEASE_FROM_PENDING_INSPECTION}


class TestIqcAndQaRecords:
    def test_result_must_match_quantities(self) -> None:
        with pytest.raises(ValidationError, match="inconsistent"):
            IqcInspection(
                inspection_id="IQ1",
                receipt_line_id="RL1",
                attempt=1,
                unit=Unit.PIECE,
                inspected_qty=Decimal(10),
                accepted_qty=Decimal(5),
                rejected_qty=Decimal(5),
                result=IqcResult.PASS,
                completed_at=T0,
                provenance=synthetic("completed_at"),
            )

    def test_quantities_must_sum(self) -> None:
        with pytest.raises(ValidationError, match="must equal"):
            IqcInspection(
                inspection_id="IQ1",
                receipt_line_id="RL1",
                attempt=1,
                unit=Unit.PIECE,
                inspected_qty=Decimal(10),
                accepted_qty=Decimal(5),
                rejected_qty=Decimal(4),
                result=IqcResult.PARTIAL,
                completed_at=T0,
                provenance=synthetic("completed_at"),
            )

    def test_release_time_only_when_released(self) -> None:
        with pytest.raises(ValidationError, match="exactly when"):
            QaRelease(
                release_id="QA1",
                inspection_id="IQ1",
                status=QaReleaseStatus.ON_HOLD,
                quantity=qty(1),
                released_at=T0,
                provenance=synthetic("released_at"),
            )
