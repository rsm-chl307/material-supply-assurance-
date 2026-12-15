from __future__ import annotations

from collections import defaultdict
from dataclasses import replace
from datetime import UTC, date, datetime
from decimal import Decimal

from domain_contracts.base import Unit
from domain_contracts.demand import DemandCategory, DemandRequirement
from domain_contracts.master import Material
from domain_contracts.provenance import DataOrigin, Provenance
from shortage_risk.demand import build_demand, scenario_ids
from shortage_risk.inputs import Inputs
from shortage_risk.positions import SupplyState, build_positions

PROV = Provenance(
    data_origin=DataOrigin.SYNTHETIC,
    generated_by="tests",
    generator_version="0",
    recorded_at=datetime(2026, 1, 1, tzinfo=UTC),
)


class TestPositions:
    def test_clean_synthetic_data_has_no_problems(self, inputs: Inputs) -> None:
        assert build_positions(inputs).problems == []

    def test_po_quantity_conserved(self, inputs: Inputs) -> None:
        res = build_positions(inputs)
        on_order = {s.item_id: s.quantity for s in res.supply if s.state is SupplyState.ON_ORDER}
        shipped: dict[str, Decimal] = defaultdict(Decimal)
        for sl in inputs.shipment_lines:
            shipped[sl.po_line_id] += sl.shipped.value
        for pl in inputs.po_lines:
            assert on_order.get(pl.po_line_id, Decimal(0)) + shipped[pl.po_line_id] == (
                pl.ordered.value
            )

    def test_states_non_negative_and_consistent(self, inputs: Inputs) -> None:
        res = build_positions(inputs)
        assert res.supply and all(s.quantity > 0 for s in res.supply)
        for p in res.positions.values():
            for v in (p.available, p.in_quality, p.blocked, p.in_transit, p.on_order):
                assert v >= 0
        by_pair: dict[tuple[str, str], Decimal] = defaultdict(Decimal)
        for s in res.supply:
            by_pair[(s.plant_id, s.material_id)] += s.quantity
        for pair, p in res.positions.items():
            assert by_pair[pair] == p.on_order + p.in_transit + p.in_quality

    def test_mismatch_is_reported_not_hidden(self, inputs: Inputs) -> None:
        snap = max(inputs.snapshots, key=lambda s: s.as_of)
        bad = snap.model_copy(
            update={
                "quality_hold": snap.quality_hold.model_copy(
                    update={"value": snap.quality_hold.value + 1}
                )
            }
        )
        others = [s for s in inputs.snapshots if s is not snap]
        res = build_positions(replace(inputs, snapshots=[*others, bad]))
        assert any(p.startswith("POSITION_MISMATCH") for p in res.problems)
        dup = build_positions(replace(inputs, snapshots=[*inputs.snapshots, bad]))
        assert any(p.startswith("DUPLICATE_SNAPSHOT") for p in dup.problems)


def row(
    day: int,
    qty: int,
    cat: DemandCategory,
    scenario: str | None = None,
    unit: Unit = Unit.SQUARE_METER,
) -> DemandRequirement:
    return DemandRequirement(
        plant_id="P01",
        material_id="MAT-1",
        required_date=date(2027, 1, day),
        required_quantity=Decimal(qty),
        unit=unit,
        demand_source="test",
        category=cat,
        scenario_id=scenario,
        provenance=PROV,
    )


def material(inputs: Inputs) -> Material:
    m = inputs.materials[0]
    return m.model_copy(update={"material_id": "MAT-1", "base_unit": Unit.SQUARE_METER})


class TestDemand:
    def test_confirmed_wins_and_is_reported(self, inputs: Inputs) -> None:
        plan = build_demand(
            [
                row(1, 10, DemandCategory.FORECAST),
                row(1, 7, DemandCategory.CONFIRMED),
                row(2, 5, DemandCategory.FORECAST),
            ],
            [material(inputs)],
        )
        assert plan.by_pair[("P01", "MAT-1")] == {date(2027, 1, 1): 7, date(2027, 1, 2): 5}
        assert any("CONFIRMED_OVER_FORECAST" in p for p in plan.problems)

    def test_scenario_replaces_only_its_dates(self, inputs: Inputs) -> None:
        rows = [
            row(1, 10, DemandCategory.CONFIRMED),
            row(2, 10, DemandCategory.CONFIRMED),
            row(2, 25, DemandCategory.SCENARIO, "SCN-1"),
            row(2, 99, DemandCategory.SCENARIO, "SCN-2"),
        ]
        assert scenario_ids(rows) == ("SCN-1", "SCN-2")
        base = build_demand(rows, [material(inputs)])
        scn = build_demand(rows, [material(inputs)], "SCN-1")
        assert base.by_pair[("P01", "MAT-1")][date(2027, 1, 2)] == 10
        assert scn.by_pair[("P01", "MAT-1")] == {date(2027, 1, 1): 10, date(2027, 1, 2): 25}

    def test_unit_mismatch_excluded_never_converted(self, inputs: Inputs) -> None:
        plan = build_demand(
            [row(1, 10, DemandCategory.CONFIRMED, unit=Unit.PIECE)], [material(inputs)]
        )
        assert plan.by_pair == {} and plan.problems[0].startswith("UNIT_MISMATCH")
