"""Inputs of the ETA module and the adapter that builds them from a dataset at a cutoff.

The module's input is a ``Snapshot``: everything knowable at ``as_of`` — completed stage
durations, right-censored in-progress stages (kept, never dropped), quality (receipt -> release)
durations, and the open items to predict.

Until ``packages/logistics-contracts`` is authorized (P5-WP1), milestone times are read from the
synthetic generator's documented output (``observed/`` + ``truth/``), re-censored at ``as_of``
so that no information after ``as_of`` is used. A production adapter will build the same
``Snapshot`` from logistics events.
"""

from __future__ import annotations

import hashlib
import json
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time
from decimal import Decimal
from enum import StrEnum
from pathlib import Path
from typing import Any

from domain_contracts.logistics import EtaStage, TransportMode
from domain_contracts.master import MaterialFamily
from domain_contracts.provenance import DataOrigin

STAGES: tuple[EtaStage, ...] = tuple(EtaStage)


class ItemKind(StrEnum):
    SHIPMENT_LINE = "SHIPMENT_LINE"
    PO_LINE = "PO_LINE"  # unshipped quantity of a PO line (pre-shipment prediction)


@dataclass(frozen=True, slots=True)
class Lane:
    supplier_id: str
    family: MaterialFamily
    origin_country: str
    plant_id: str
    pol: str | None
    pod: str | None
    mode: TransportMode | None


@dataclass(frozen=True, slots=True)
class StageObservation:
    subject_id: str
    stage: EtaStage
    lane: Lane
    start: datetime
    duration_days: float
    complete: bool  # False = right-censored at as_of (still in progress)


@dataclass(frozen=True, slots=True)
class QualityObservation:
    receipt_line_id: str
    plant_id: str
    material_id: str
    family: MaterialFamily
    arrived_at: datetime
    duration_days: float  # receipt -> QA release
    complete: bool


@dataclass(frozen=True, slots=True)
class OpenItem:
    item_id: str
    kind: ItemKind
    po_line_id: str
    material_id: str
    lane: Lane
    quantity: Decimal
    unit: str
    required_date: date | None
    stage_starts: dict[EtaStage, datetime] = field(default_factory=dict)
    stage_ends: dict[EtaStage, datetime] = field(default_factory=dict)
    arrived_at: datetime | None = None  # set when all six stages are complete


@dataclass(frozen=True, slots=True)
class Snapshot:
    as_of: datetime
    evidence_origin: DataOrigin
    input_version: str
    stages: list[StageObservation]
    quality: list[QualityObservation]
    items: list[OpenItem]


def _read(path: Path) -> Iterator[dict[str, Any]]:
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            if line.strip():
                yield json.loads(line)


def _ts(value: str) -> datetime:
    return datetime.fromisoformat(value)


@dataclass(slots=True)
class _Dataset:
    """Raw tables of a generated dataset, parsed once and re-censored per cutoff."""

    root: Path
    manifest: dict[str, Any]
    suppliers: dict[str, str]
    materials: dict[str, tuple[MaterialFamily, str]]
    pos: dict[str, dict[str, Any]]
    po_lines: dict[str, dict[str, Any]]
    shipments: dict[str, dict[str, Any]]
    shipment_lines: dict[str, dict[str, Any]]
    booked_at: dict[str, datetime]
    timings: dict[str, dict[EtaStage, tuple[datetime, datetime]]]
    outcomes: list[dict[str, Any]]

    @property
    def observed_until(self) -> datetime:
        return _ts(self.manifest["as_of"])


def open_dataset(root: Path) -> _Dataset:
    manifest = json.loads((root / "manifest.json").read_text(encoding="utf-8"))
    obs, truth = root / "observed", root / "truth"
    timings: dict[str, dict[EtaStage, tuple[datetime, datetime]]] = defaultdict(dict)
    for row in _read(truth / "stage_timings.jsonl"):
        timings[row["shipment_id"]][EtaStage(row["stage"])] = (_ts(row["start"]), _ts(row["end"]))
    return _Dataset(
        root=root,
        manifest=manifest,
        suppliers={r["supplier_id"]: r["country"] for r in _read(obs / "suppliers.jsonl")},
        materials={
            r["material_id"]: (MaterialFamily(r["family"]), r["base_unit"])
            for r in _read(obs / "materials.jsonl")
        },
        pos={r["po_id"]: r for r in _read(obs / "purchase_orders.jsonl")},
        po_lines={r["po_line_id"]: r for r in _read(obs / "purchase_order_lines.jsonl")},
        shipments={r["shipment_id"]: r for r in _read(obs / "shipments.jsonl")},
        shipment_lines={r["shipment_line_id"]: r for r in _read(obs / "shipment_lines.jsonl")},
        booked_at={
            r["shipment_id"]: _ts(r["booked_at"]) for r in _read(truth / "shipment_bookings.jsonl")
        },
        timings=dict(timings),
        outcomes=list(_read(truth / "receipt_line_outcomes.jsonl")),
    )


def _order_at(po: dict[str, Any]) -> datetime:
    return datetime.combine(date.fromisoformat(po["order_date"]), time(0, 0), tzinfo=UTC)


def _days(start: datetime, end: datetime) -> float:
    return (end - start).total_seconds() / 86400


def build_snapshot(
    ds: _Dataset, as_of: datetime | None = None, exclude_suppliers: frozenset[str] = frozenset()
) -> Snapshot:
    """Everything knowable at ``as_of``. ``exclude_suppliers`` removes those suppliers' history
    (not their open items) for unseen-supplier evaluation."""
    t = as_of or ds.observed_until
    if t > ds.observed_until:
        raise ValueError("as_of is later than the dataset's observation time")
    origin = DataOrigin(ds.manifest["data_origin"])
    version_src = f"{ds.manifest['config_sha256']}|{t.isoformat()}|{sorted(exclude_suppliers)}"
    input_version = hashlib.sha256(version_src.encode()).hexdigest()[:16]

    visible_pos = {pid: po for pid, po in ds.pos.items() if _order_at(po) <= t}
    visible_ships = {
        sid: s
        for sid, s in ds.shipments.items()
        if ds.booked_at.get(sid, datetime.max.replace(tzinfo=UTC)) <= t
    }
    lines_by_ship: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for sl in ds.shipment_lines.values():
        if sl["shipment_id"] in visible_ships:
            lines_by_ship[sl["shipment_id"]].append(sl)

    def ship_lane(sid: str) -> Lane:
        s = visible_ships[sid]
        material = ds.po_lines[lines_by_ship[sid][0]["po_line_id"]]["material_id"]
        return Lane(
            s["supplier_id"],
            ds.materials[material][0],
            ds.suppliers[s["supplier_id"]],
            s["destination_plant_id"],
            s["port_of_loading"],
            s["port_of_discharge"],
            TransportMode(s["mode"]),
        )

    lanes = {sid: ship_lane(sid) for sid in visible_ships if lines_by_ship[sid]}

    # Stage observations: complete before as_of, or right-censored at as_of.
    stage_obs: list[StageObservation] = []
    for sid, lane in lanes.items():
        if lane.supplier_id in exclude_suppliers:
            continue
        for stage, (start, end) in ds.timings[sid].items():
            if start > t:
                continue
            done = end <= t
            stage_obs.append(
                StageObservation(sid, stage, lane, start, _days(start, end if done else t), done)
            )

    # Shipped quantity visible per PO line; POs with nothing shipped yet give censored
    # manufacturing observations (the order is known to be still in production).
    shipped: dict[str, Decimal] = defaultdict(Decimal)
    for sid in lanes:
        for sl in lines_by_ship[sid]:
            shipped[sl["po_line_id"]] += Decimal(sl["shipped"]["value"])

    # Planned lane for unshipped quantity: the supplier's most frequent past lane to the plant.
    lane_votes: dict[tuple[str, str], Counter[Lane]] = defaultdict(Counter)
    for lane in lanes.values():
        lane_votes[(lane.supplier_id, lane.plant_id)][lane] += 1
        lane_votes[(lane.supplier_id, "*")][lane] += 1
    plant_votes: dict[tuple[str, MaterialFamily], Counter[tuple[str | None, TransportMode | None]]]
    plant_votes = defaultdict(Counter)
    for lane in lanes.values():
        plant_votes[(lane.plant_id, lane.family)][(lane.pod, lane.mode)] += 1

    def planned_lane(supplier: str, family: MaterialFamily, plant: str) -> Lane:
        for key in ((supplier, plant), (supplier, "*")):
            votes = lane_votes.get(key)
            if votes:
                best = max(votes.items(), key=lambda kv: (kv[1], str(kv[0])))[0]
                return Lane(
                    supplier,
                    family,
                    ds.suppliers[supplier],
                    plant,
                    best.pol,
                    best.pod if key[1] == plant else None,
                    best.mode,
                )
        pv = plant_votes.get((plant, family))
        pod, mode = max(pv.items(), key=lambda kv: (kv[1], str(kv[0])))[0] if pv else (None, None)
        return Lane(supplier, family, ds.suppliers[supplier], plant, None, pod, mode)

    items: list[OpenItem] = []
    for plid, pl in sorted(ds.po_lines.items()):
        po = visible_pos.get(pl["po_id"])
        if po is None:
            continue
        family, unit = ds.materials[pl["material_id"]]
        remaining = Decimal(pl["ordered"]["value"]) - shipped[plid]
        if remaining <= 0:
            continue
        lane = planned_lane(po["supplier_id"], family, po["plant_id"])
        start = _order_at(po)
        items.append(
            OpenItem(
                plid,
                ItemKind.PO_LINE,
                plid,
                pl["material_id"],
                lane,
                remaining,
                unit,
                date.fromisoformat(pl["required_date"]),
                {EtaStage.SUPPLIER_MANUFACTURING: start},
            )
        )
        if shipped[plid] == 0 and po["supplier_id"] not in exclude_suppliers:
            stage_obs.append(
                StageObservation(
                    plid, EtaStage.SUPPLIER_MANUFACTURING, lane, start, _days(start, t), False
                )
            )

    # Quality observations and per-shipment-line progress.
    released_done: dict[str, bool] = defaultdict(lambda: True)
    received: dict[str, Decimal] = defaultdict(Decimal)
    quality_obs: list[QualityObservation] = []
    for oc in ds.outcomes:
        arrived = _ts(oc["physical_arrival_at"])
        if arrived > t:
            released_done[oc["shipment_line_id"]] = False
            continue
        received[oc["shipment_line_id"]] += Decimal(oc["received_qty"])
        avail = oc["available_at"]
        done = avail is not None and _ts(avail) <= t
        if not done:
            released_done[oc["shipment_line_id"]] = False
        family = ds.materials[oc["material_id"]][0]
        quality_obs.append(
            QualityObservation(
                oc["receipt_line_id"],
                oc["plant_id"],
                oc["material_id"],
                family,
                arrived,
                _days(arrived, _ts(avail) if done else t),
                done,
            )
        )

    for sid, lane in sorted(lanes.items()):
        tm = ds.timings[sid]
        starts = {st: s for st, (s, _) in tm.items() if s <= t}
        ends = {st: e for st, (_, e) in tm.items() if e <= t}
        arrived_at = ends.get(EtaStage.DESTINATION_INLAND)
        for sl in lines_by_ship[sid]:
            qty = Decimal(sl["shipped"]["value"])
            slid = sl["shipment_line_id"]
            if received[slid] >= qty and released_done[slid]:
                continue  # fully available: nothing left to predict
            pl = ds.po_lines[sl["po_line_id"]]
            items.append(
                OpenItem(
                    slid,
                    ItemKind.SHIPMENT_LINE,
                    sl["po_line_id"],
                    pl["material_id"],
                    lane,
                    qty,
                    sl["shipped"]["unit"],
                    date.fromisoformat(pl["required_date"]),
                    starts,
                    ends,
                    arrived_at,
                )
            )
    stage_obs.sort(key=lambda o: (o.stage.value, o.subject_id))
    quality_obs.sort(key=lambda o: o.receipt_line_id)
    return Snapshot(t, origin, input_version, stage_obs, quality_obs, items)


def targets(ds: _Dataset, snapshot: Snapshot) -> dict[str, tuple[datetime, datetime | None]]:
    """Ground truth per open item: (Physical Arrival, Available-to-Use), both for the item's
    **full** quantity (latest receipt / latest release). Evaluation only."""
    t = snapshot.as_of
    by_sl: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for oc in ds.outcomes:
        by_sl[oc["shipment_line_id"]].append(oc)
    later_lines: dict[str, list[str]] = defaultdict(list)  # PO line -> shipment lines after t
    for slid, sl in ds.shipment_lines.items():
        if ds.booked_at[sl["shipment_id"]] > t:
            later_lines[sl["po_line_id"]].append(slid)

    def combine(sl_ids: list[str]) -> tuple[datetime, datetime | None] | None:
        rows = [oc for slid in sl_ids for oc in by_sl.get(slid, [])]
        if not rows:
            return None
        pa = max(_ts(r["physical_arrival_at"]) for r in rows)
        avail = [r["available_at"] for r in rows]
        au = None if any(a is None for a in avail) else max(_ts(a) for a in avail)
        return pa, au

    out: dict[str, tuple[datetime, datetime | None]] = {}
    for item in snapshot.items:
        ids = [item.item_id] if item.kind is ItemKind.SHIPMENT_LINE else later_lines[item.item_id]
        result = combine(ids)
        if result is not None:
            out[item.item_id] = result
    return out
