"""P2-WP1/WP2: reproducibility, provenance, transaction-chain integrity, censoring."""

from __future__ import annotations

import itertools
from collections import Counter
from datetime import timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from conftest import SMALL, group_sum, with_
from domain_contracts.logistics import EtaStage, Shipment, ShipmentLine, ShipmentStatus
from domain_contracts.procurement import PurchaseOrderLine
from domain_contracts.provenance import DataOrigin
from domain_contracts.receiving import (
    GoodsReceipt,
    InventorySnapshot,
    IqcInspection,
    IqcResult,
    QaRelease,
    QaReleaseStatus,
    ReceiptLine,
)
from domain_contracts.reconciliation import authoritative_inspections, available_by_receipt_line
from synthetic_data import GENERATOR_NAME, __version__
from synthetic_data.observe import ObservedDataset, observe
from synthetic_data.validation import validate
from synthetic_data.world import World, build_world


def rows[T](ds: ObservedDataset, name: str, kind: type[T]) -> list[T]:
    out: list[T] = [r for r in ds[name] if isinstance(r, kind)]
    assert len(out) == len(ds[name])
    return out


class TestReproducibility:
    def test_same_seed_same_world(self, world: World) -> None:
        again = build_world(SMALL)
        assert [lb.model_dump() for lb in again.labels] == [lb.model_dump() for lb in world.labels]
        assert again.stage_timings() == world.stage_timings()

    def test_different_seed_differs(self, world: World) -> None:
        other = build_world(with_(SMALL, seed=SMALL.seed + 1))
        assert other.stage_timings() != world.stage_timings()

    def test_scenario_rate_change_does_not_reshuffle_unrelated_draws(self, world: World) -> None:
        """Order-independent RNG: changing customs-hold volume leaves manufacturing untouched."""
        rates = SMALL.rates.model_copy(update={"customs_hold": 0.5})
        other = build_world(with_(SMALL, rates=rates))

        def mfg(w: World) -> dict[str, Any]:
            return {s.shipment_id: s.stages[EtaStage.SUPPLIER_MANUFACTURING] for s in w.shipments}

        assert mfg(other) == mfg(world)


class TestProvenance:
    def test_every_record_is_synthetic_and_attributed(self, observed: ObservedDataset) -> None:
        total = 0
        for records in observed.tables.values():
            for r in records:
                p = r.provenance
                assert p.data_origin is DataOrigin.SYNTHETIC
                assert p.generated_by == GENERATOR_NAME
                assert p.generator_version == __version__
                assert p.source_reference and p.source_reference.startswith("synthetic-config:")
                total += 1
        assert total > 1000

    def test_label_fields_carry_lineage(self, observed: ObservedDataset) -> None:
        for gr in rows(observed, "goods_receipts", GoodsReceipt):
            lineage = gr.provenance.lineage_for("received_at")
            assert lineage is not None and lineage.derived_from

    def test_no_fabricated_vessel_links(self, complete: ObservedDataset) -> None:
        assert all(s.vessel_imo is None for s in rows(complete, "shipments", Shipment))


class TestChainIntegrity:
    @pytest.mark.parametrize("fraction", [0.0, 0.25, 0.5, 0.75, 1.0])
    def test_valid_at_any_observation_time(self, world: World, fraction: float) -> None:
        c = world.config
        t = c.start_datetime + timedelta(days=c.horizon_days * fraction)
        assert validate(observe(world, t)) == []

    def test_complete_view_valid(self, complete: ObservedDataset) -> None:
        assert validate(complete) == []

    def test_quantities_reconcile_when_complete(self, complete: ObservedDataset) -> None:
        ordered = {
            ln.po_line_id: ln.ordered.value
            for ln in rows(complete, "purchase_order_lines", PurchaseOrderLine)
        }
        sls = rows(complete, "shipment_lines", ShipmentLine)
        shipped = group_sum([(sl.po_line_id, int(sl.shipped.value)) for sl in sls])
        assert {k: Decimal(v) for k, v in shipped.items()} == ordered
        received = group_sum(
            [
                (rl.shipment_line_id, int(rl.received.value))
                for rl in rows(complete, "receipt_lines", ReceiptLine)
            ]
        )
        assert received == {sl.shipment_line_id: int(sl.shipped.value) for sl in sls}

    def test_split_shipments_and_partial_receipts_present(self, complete: ObservedDataset) -> None:
        per_po_line = Counter(
            sl.po_line_id for sl in rows(complete, "shipment_lines", ShipmentLine)
        )
        per_sl = Counter(rl.shipment_line_id for rl in rows(complete, "receipt_lines", ReceiptLine))
        assert max(per_po_line.values()) >= 2
        assert max(per_sl.values()) >= 2

    def test_rejected_and_unreleased_never_available(self, observed: ObservedDataset) -> None:
        insps = rows(observed, "iqc_inspections", IqcInspection)
        rels = rows(observed, "qa_releases", QaRelease)
        auth = authoritative_inspections(insps)
        for line_id, (qty, _) in available_by_receipt_line(insps, rels).items():
            assert qty <= auth[line_id].accepted_qty
        on_hold = [r for r in rels if r.status is QaReleaseStatus.ON_HOLD]
        assert all(r.released_at is None for r in on_hold)

    def test_inventory_matches_independent_recalculation(
        self, world: World, observed: ObservedDataset
    ) -> None:
        t = observed.as_of
        released: dict[tuple[str, str], int] = {}
        for rl in world.receipt_lines():
            if rl.released_at is not None and rl.released_at <= t:
                key = (rl.plant_id, rl.material_id)
                released[key] = released.get(key, 0) + rl.released_qty
        consumed = group_sum(
            [
                ((d.plant_id, d.material_id), d.qty)
                for d in world.demand
                if d.required_date <= t.date()
            ]
        )
        snaps = {
            (s.plant_id, s.material_id): s
            for s in rows(observed, "inventory_snapshots", InventorySnapshot)
            if s.as_of == t
        }
        assert set(snaps) == set(world.usage)
        for pair, snap in snaps.items():
            expected = max(
                0, world.opening_stock[pair] + released.get(pair, 0) - consumed.get(pair, 0)
            )
            assert snap.available.value == expected


class TestTimelineAndCensoring:
    def test_six_contiguous_stages(self, world: World) -> None:
        order = list(EtaStage)
        for s in world.shipments:
            assert list(s.stages) == order
            for prev, nxt in itertools.pairwise(order):
                assert s.stages[prev][1] == s.stages[nxt][0]
            assert all(end >= start for start, end in s.stages.values())

    def test_available_after_physical_arrival(self, world: World) -> None:
        for out in world.receipt_outcomes():
            assert out.available_at is not None
            assert out.available_at >= out.physical_arrival_at

    def test_open_items_are_retained_not_dropped(self, observed: ObservedDataset) -> None:
        ships = rows(observed, "shipments", Shipment)
        insps = rows(observed, "iqc_inspections", IqcInspection)
        assert any(s.status is not ShipmentStatus.DELIVERED for s in ships)
        assert any(i.result is IqcResult.PENDING for i in insps)

    def test_observation_grows_monotonically(self, world: World) -> None:
        c = world.config
        early = observe(world, c.start_datetime + timedelta(days=40)).counts()
        late = observe(world, c.as_of).counts()
        for table in ("purchase_orders", "shipments", "goods_receipts", "receipt_lines"):
            assert early[table] <= late[table]


class TestFailClosed:
    """The validator must catch corrupted data, and the writer must refuse to write it."""

    def _corrupt(self, observed: ObservedDataset) -> ObservedDataset:
        broken = ObservedDataset(observed.as_of, {k: list(v) for k, v in observed.tables.items()})
        sl = rows(broken, "shipment_lines", ShipmentLine)[0]
        broken["shipment_lines"].append(
            sl.model_copy(update={"shipment_line_id": "DUP-X", "po_line_id": "NO-SUCH-LINE"})
        )
        gr = rows(broken, "goods_receipts", GoodsReceipt)[0]
        broken["goods_receipts"].append(
            gr.model_copy(
                update={"receipt_id": "LATE", "received_at": observed.as_of + timedelta(days=1)}
            )
        )
        return broken

    def test_validator_reports_problems(self, observed: ObservedDataset) -> None:
        problems = validate(self._corrupt(observed))
        assert any("MISSING_REFERENCE" in p and "DUP-X" in p for p in problems)
        assert any(p.startswith("future leak: LATE") for p in problems)

    def test_writer_refuses_invalid_dataset(
        self, world: World, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        import synthetic_data.writer as writer

        monkeypatch.setattr(writer, "observe", lambda w: self._corrupt(observe(w)))
        with pytest.raises(writer.DatasetInvalidError) as exc:
            writer.write_dataset(world, tmp_path / "bad")
        assert exc.value.problems
        assert not (tmp_path / "bad").exists()
