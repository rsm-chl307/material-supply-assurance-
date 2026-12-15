"""P2-WP3: every injected exception appears in the data with a correct ground-truth label,
and no exception appears without one."""

from __future__ import annotations

from collections import Counter, defaultdict
from datetime import timedelta

import pytest

from conftest import SMALL, with_
from domain_contracts.logistics import EtaStage
from synthetic_data.truth import ScenarioLabel, ScenarioType
from synthetic_data.world import World, build_world, days


def labels(world: World, scenario: ScenarioType) -> list[ScenarioLabel]:
    return [lb for lb in world.labels if lb.scenario is scenario]


def magnitude(lb: ScenarioLabel) -> timedelta:
    assert lb.magnitude_days is not None and lb.magnitude_days > 0
    return days(float(lb.magnitude_days))


def stage_days(world: World, shipment_id: str, stage: EtaStage) -> timedelta:
    s = next(s for s in world.shipments if s.shipment_id == shipment_id)
    start, end = s.stages[stage]
    return end - start


@pytest.mark.parametrize("scenario", list(ScenarioType))
def test_every_scenario_injected(world: World, scenario: ScenarioType) -> None:
    assert labels(world, scenario), f"{scenario} not present in small preset"


def test_label_ids_unique(world: World) -> None:
    ids = [lb.label_id for lb in world.labels]
    assert len(ids) == len(set(ids))


def test_zero_rates_inject_nothing() -> None:
    rates = SMALL.rates.model_copy(update={k: 0.0 for k in SMALL.rates.model_dump()})
    w = build_world(with_(SMALL, rates=rates))
    assert w.labels == []
    assert all(len(rl.attempts) == 1 for rl in w.receipt_lines())


def test_supplier_delay(world: World) -> None:
    for lb in labels(world, ScenarioType.SUPPLIER_DELAY):
        line = next(ln for po in world.pos for ln in po.lines if ln.po_line_id == lb.entity_id)
        po = next(po for po in world.pos if po.po_id == line.po_id)
        assert line.ready_at - po.order_at >= magnitude(lb)


def test_partial_shipment(world: World) -> None:
    per_line: dict[str, list[int]] = defaultdict(list)
    for s in world.shipments:
        for sl in s.lines:
            per_line[sl.po_line_id].append(sl.qty)
    labelled = {lb.entity_id: lb for lb in labels(world, ScenarioType.PARTIAL_SHIPMENT)}
    split = {k for k, v in per_line.items() if len(v) > 1}
    assert split == set(labelled)
    for line_id, lb in labelled.items():
        first, rest = per_line[line_id][0], per_line[line_id][1:]
        assert lb.magnitude_fraction is not None
        assert abs(float(lb.magnitude_fraction) - first / (first + sum(rest))) < 1e-3


@pytest.mark.parametrize(
    ("scenario", "stage"),
    [
        (ScenarioType.SHIPMENT_DELAY, EtaStage.MAIN_CARRIAGE),
        (ScenarioType.CUSTOMS_HOLD, EtaStage.IMPORT_CUSTOMS),
    ],
)
def test_stage_delays(world: World, scenario: ScenarioType, stage: EtaStage) -> None:
    for lb in labels(world, scenario):
        assert lb.stage is stage
        assert stage_days(world, lb.entity_id, stage) >= magnitude(lb)


def test_port_disruption(world: World) -> None:
    windows = {d.disruption_id: d for d in world.disruptions}
    affected = labels(world, ScenarioType.PORT_DISRUPTION)
    for lb in affected:
        assert lb.related_id is not None
        w = windows[lb.related_id]
        s = next(s for s in world.shipments if s.shipment_id == lb.entity_id)
        assert s.port_of_discharge == w.port
        assert s.stage_end(EtaStage.MAIN_CARRIAGE) >= w.end
    # completeness: no ocean arrival is left inside a disruption window
    for s in world.shipments:
        arrival = s.stage_end(EtaStage.MAIN_CARRIAGE)
        for w in windows.values():
            if s.port_of_discharge == w.port:
                assert not (w.start <= arrival < w.end)


def test_shared_driver_hits_several_shipments() -> None:
    w = build_world(PRESET_STD)
    per_window = Counter(lb.related_id for lb in labels(w, ScenarioType.PORT_DISRUPTION))
    assert per_window and max(per_window.values()) >= 2


def test_partial_receipt(world: World) -> None:
    per_sl = Counter(rl.shipment_line_id for rl in world.receipt_lines())
    labelled = {lb.entity_id for lb in labels(world, ScenarioType.PARTIAL_RECEIPT)}
    assert {k for k, v in per_sl.items() if v > 1} == labelled


def test_iqc_outcomes_match_labels(world: World) -> None:
    retest = {lb.entity_id for lb in labels(world, ScenarioType.IQC_FAILURE_RETEST)}
    nonconf = {lb.entity_id for lb in labels(world, ScenarioType.NONCONFORMANCE)}
    assert not retest & nonconf
    for rl in world.receipt_lines():
        if rl.receipt_line_id in retest:
            first, second = rl.attempts
            assert (first.accepted, second.rejected) == (0, 0)
            assert second.completed_at > first.completed_at
        elif rl.receipt_line_id in nonconf:
            (only,) = rl.attempts
            assert only.rejected > 0 and only.accepted > 0
        else:
            (only,) = rl.attempts
            assert only.rejected == 0


def test_qa_release_delay(world: World) -> None:
    by_id = {rl.receipt_line_id: rl for rl in world.receipt_lines()}
    for lb in labels(world, ScenarioType.QA_RELEASE_DELAY):
        rl = by_id[lb.entity_id]
        assert rl.released_at is not None
        assert rl.released_at - rl.attempts[-1].completed_at >= magnitude(lb)


def test_injected_shortage_materialises(world: World) -> None:
    injected = {lb.entity_id for lb in labels(world, ScenarioType.INVENTORY_SHORTAGE)}
    found = {f"{s.plant_id}:{s.material_id}" for s in world.shortages if s.injected}
    assert injected == found
    assert all(s.max_shortfall > 0 for s in world.shortages)


PRESET_STD = with_(
    SMALL,
    horizon_days=365,
    n_plants=4,
    as_of=SMALL.start_datetime + timedelta(days=270),
    rates=SMALL.rates.model_copy(update={"port_disruptions_per_year": 12}),
)
