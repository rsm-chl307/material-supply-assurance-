"""Simulation of the full synthetic world (ground truth, uncensored).

Chain: master data -> demand -> PO / PO line -> shipment / shipment line (splits) ->
six-stage timeline -> goods receipt (partial) -> IQC (nonconformance, fail + retest) ->
QA release (delay) -> available inventory; plus shortage ground truth per plant x material.

This module only *simulates*; it never predicts ETA or scores risk.
"""

from __future__ import annotations

import math
import random
from bisect import bisect_right
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, date, datetime, time, timedelta
from decimal import Decimal

from domain_contracts.base import Unit
from domain_contracts.logistics import EtaStage, TransportMode
from domain_contracts.master import EncapsulantType, MaterialFamily
from synthetic_data.assumptions import (
    DEFAULT_ASSUMPTIONS,
    ORIGIN_LANES,
    TW_AIR_GATEWAY,
    TW_OCEAN_PORTS,
    AssumptionSet,
)
from synthetic_data.config import FAMILY_UNITS, GeneratorConfig
from synthetic_data.rng import rng_for, select_ids
from synthetic_data.truth import (
    DisruptionWindow,
    ReceiptLineOutcome,
    ScenarioLabel,
    ScenarioType,
    ShipmentBooking,
    ShortageLabel,
    StageTiming,
)

FAMILY_CODE: dict[MaterialFamily, str] = {
    MaterialFamily.SOLAR_GLASS: "GL",
    MaterialFamily.ENCAPSULANT_FILM: "EN",
    MaterialFamily.ALUMINUM_FRAME: "AF",
    MaterialFamily.TOPCON_CELL: "TC",
    MaterialFamily.JUNCTION_BOX: "JB",
}
_ENCAPSULANT_CYCLE = (EncapsulantType.POE, EncapsulantType.EPE, EncapsulantType.EVA)
_CRITICAL = {MaterialFamily.TOPCON_CELL, MaterialFamily.SOLAR_GLASS}
_FOUR = Decimal("0.0001")


def days(value: float) -> timedelta:
    """Durations are rounded to whole minutes for stable, readable timestamps."""
    return timedelta(minutes=round(value * 1440))


def as_days(delta: timedelta) -> Decimal:
    return (Decimal(delta.total_seconds()) / Decimal(86400)).quantize(_FOUR)


def advance(
    start: datetime, duration: timedelta, closures: list[tuple[datetime, datetime]]
) -> datetime:
    """End of ``duration`` of work starting at ``start``; work pauses inside closures."""
    end = start + duration
    for c_start, c_end in closures:  # sorted, non-overlapping
        if c_end <= start:
            continue
        if c_start >= end:
            break
        end += c_end - max(c_start, start)
    return end


# --- simulated entities -------------------------------------------------------------------


@dataclass(slots=True)
class PlantSim:
    plant_id: str
    name: str
    port: str


@dataclass(slots=True)
class MaterialSim:
    material_id: str
    family: MaterialFamily
    unit: Unit
    name: str
    encapsulant_type: EncapsulantType | None
    is_critical: bool


@dataclass(slots=True)
class SupplierSim:
    supplier_id: str
    family: MaterialFamily
    country: str
    port_of_loading: str
    airport: str
    reliability: float


@dataclass(slots=True)
class SpecVersionSim:
    spec_id: str
    material_id: str
    version: str
    effective_from: date
    effective_to: date | None


@dataclass(slots=True)
class PoLineSim:
    po_line_id: str
    po_id: str
    line_no: int
    material_id: str
    unit: Unit
    qty: int
    required_date: date
    promised_date: date
    ready_at: datetime = field(default=datetime.min.replace(tzinfo=UTC))


@dataclass(slots=True)
class PoSim:
    po_id: str
    supplier: SupplierSim
    plant: PlantSim
    family: MaterialFamily
    mode: TransportMode
    order_at: datetime
    lines: list[PoLineSim] = field(default_factory=list)


@dataclass(slots=True)
class AttemptSim:
    inspection_id: str
    attempt: int
    completed_at: datetime
    accepted: int
    rejected: int


@dataclass(slots=True)
class ReceiptLineSim:
    receipt_line_id: str
    receipt_id: str
    shipment_line_id: str
    po_line_id: str
    material_id: str
    family: MaterialFamily
    plant_id: str
    unit: Unit
    qty: int
    received_at: datetime
    attempts: list[AttemptSim] = field(default_factory=list)
    released_at: datetime | None = None
    released_qty: int = 0


@dataclass(slots=True)
class ReceiptSim:
    receipt_id: str
    shipment_id: str
    plant_id: str
    received_at: datetime
    mode: TransportMode
    lines: list[ReceiptLineSim] = field(default_factory=list)


@dataclass(slots=True)
class ShipmentLineSim:
    shipment_line_id: str
    po_line_id: str
    material_id: str
    family: MaterialFamily
    unit: Unit
    qty: int


@dataclass(slots=True)
class ShipmentSim:
    shipment_id: str
    po: PoSim
    seq: int
    ready_at: datetime
    booking_at: datetime
    port_of_loading: str
    port_of_discharge: str
    lines: list[ShipmentLineSim] = field(default_factory=list)
    stages: dict[EtaStage, tuple[datetime, datetime]] = field(default_factory=dict)
    receipts: list[ReceiptSim] = field(default_factory=list)

    @property
    def mode(self) -> TransportMode:
        return self.po.mode

    def stage_end(self, stage: EtaStage) -> datetime:
        return self.stages[stage][1]


@dataclass(slots=True)
class DemandSim:
    plant_id: str
    material_id: str
    required_date: date
    qty: int
    unit: Unit


@dataclass(slots=True)
class World:
    config: GeneratorConfig
    plants: list[PlantSim]
    materials: list[MaterialSim]
    suppliers: list[SupplierSim]
    spec_versions: list[SpecVersionSim]
    usage: list[tuple[str, str]]  # (plant_id, material_id), sorted
    daily_demand: dict[tuple[str, str], int]
    opening_stock: dict[tuple[str, str], int]
    demand: list[DemandSim]
    pos: list[PoSim]
    shipments: list[ShipmentSim]
    disruptions: list[DisruptionWindow]
    labels: list[ScenarioLabel]
    shortages: list[ShortageLabel]

    @property
    def materials_by_id(self) -> dict[str, MaterialSim]:
        return {m.material_id: m for m in self.materials}

    def receipt_lines(self) -> list[ReceiptLineSim]:
        return [rl for s in self.shipments for r in s.receipts for rl in r.lines]

    def last_event_at(self) -> datetime:
        latest = self.config.end_datetime
        for rl in self.receipt_lines():
            for t in (rl.received_at, rl.released_at, *(a.completed_at for a in rl.attempts)):
                if t is not None and t > latest:
                    latest = t
        for s in self.shipments:
            latest = max(latest, s.stage_end(EtaStage.DESTINATION_INLAND))
        return latest

    def stage_timings(self) -> list[StageTiming]:
        out: list[StageTiming] = []
        for s in self.shipments:
            for stage in EtaStage:
                start, end = s.stages[stage]
                out.append(
                    StageTiming(
                        shipment_id=s.shipment_id,
                        mode=s.mode,
                        stage=stage,
                        start=start,
                        end=end,
                        duration_days=as_days(end - start),
                    )
                )
        return out

    def bookings(self) -> list[ShipmentBooking]:
        return [
            ShipmentBooking(shipment_id=s.shipment_id, po_id=s.po.po_id, booked_at=s.booking_at)
            for s in self.shipments
        ]

    def receipt_outcomes(self) -> list[ReceiptLineOutcome]:
        out: list[ReceiptLineOutcome] = []
        for rl in self.receipt_lines():
            final = rl.attempts[-1]
            out.append(
                ReceiptLineOutcome(
                    receipt_line_id=rl.receipt_line_id,
                    shipment_line_id=rl.shipment_line_id,
                    po_line_id=rl.po_line_id,
                    plant_id=rl.plant_id,
                    material_id=rl.material_id,
                    unit=rl.unit,
                    received_qty=Decimal(rl.qty),
                    physical_arrival_at=rl.received_at,
                    iqc_attempts=len(rl.attempts),
                    accepted_qty=Decimal(final.accepted),
                    rejected_qty=Decimal(final.rejected),
                    available_at=rl.released_at,
                )
            )
        return out


# --- generator ---------------------------------------------------------------------------------


class _Builder:
    def __init__(self, config: GeneratorConfig, assumptions: AssumptionSet) -> None:
        self.c = config
        self.a = assumptions
        self.seed = config.seed
        self.labels: list[ScenarioLabel] = []
        self.closures: dict[str, list[tuple[datetime, datetime]]] = defaultdict(list)
        for cl in config.closures:
            self.closures[cl.country].append(
                (
                    datetime.combine(cl.start, time(0, 0), tzinfo=UTC),
                    datetime.combine(cl.end, time(0, 0), tzinfo=UTC),
                )
            )
        for windows in self.closures.values():
            windows.sort()

    def rng(self, *keys: str) -> random.Random:
        return rng_for(self.seed, *keys)

    def label(
        self,
        scenario: ScenarioType,
        entity_type: str,
        entity_id: str,
        at: datetime,
        *,
        stage: EtaStage | None = None,
        delay: timedelta | None = None,
        fraction: float | None = None,
        related: str | None = None,
    ) -> None:
        self.labels.append(
            ScenarioLabel(
                label_id=f"LBL-{scenario.value}-{entity_id}" + (f"-{related}" if related else ""),
                scenario=scenario,
                entity_type=entity_type,
                entity_id=entity_id,
                stage=stage,
                magnitude_days=None if delay is None else as_days(delay),
                magnitude_fraction=None if fraction is None else Decimal(str(round(fraction, 4))),
                related_id=related,
                effective_at=at,
            )
        )

    # master data -------------------------------------------------------------------------

    def master(self) -> tuple[list[PlantSim], list[MaterialSim], list[SupplierSim]]:
        plants = [
            PlantSim(
                f"P{i:02d}",
                f"Synthetic Plant {i:02d}",
                TW_OCEAN_PORTS[(i - 1) % len(TW_OCEAN_PORTS)],
            )
            for i in range(1, self.c.n_plants + 1)
        ]
        materials: list[MaterialSim] = []
        suppliers: list[SupplierSim] = []
        for family in MaterialFamily:
            code = FAMILY_CODE[family]
            for k in range(1, self.c.skus_per_family + 1):
                enc = (
                    _ENCAPSULANT_CYCLE[(k - 1) % 3]
                    if family is MaterialFamily.ENCAPSULANT_FILM
                    else None
                )
                suffix = f" {enc.value}" if enc else ""
                materials.append(
                    MaterialSim(
                        f"MAT-{code}-{k:03d}",
                        family,
                        FAMILY_UNITS[family],
                        f"Synthetic {family.value.replace('_', ' ').title()}{suffix} SKU {k:03d}",
                        enc,
                        family in _CRITICAL,
                    )
                )
            for j in range(1, self.c.suppliers_per_family + 1):
                sid = f"SUP-{code}-{j:03d}"
                r = self.rng("supplier", sid)
                country = r.choice(self.c.supplier_countries)
                ports, airport = ORIGIN_LANES[country]
                suppliers.append(
                    SupplierSim(
                        sid,
                        family,
                        country,
                        r.choice(ports),
                        airport,
                        self.a["supplier.reliability_factor"].sample(r),
                    )
                )
        return plants, materials, suppliers

    def specs(self, materials: list[MaterialSim]) -> list[SpecVersionSim]:
        out: list[SpecVersionSim] = []
        revised = select_ids(
            self.seed,
            "spec_revision",
            [m.material_id for m in materials],
            self.c.spec_revision_share,
        )
        first = self.c.start_date - timedelta(days=365)
        for m in materials:
            spec_id = f"SPEC-{m.material_id}"
            if m.material_id in revised:
                r = self.rng("spec_revision", m.material_id)
                rev = self.c.start_date + timedelta(days=r.randrange(14, self.c.horizon_days))
                out.append(SpecVersionSim(spec_id, m.material_id, "1", first, rev))
                out.append(SpecVersionSim(spec_id, m.material_id, "2", rev, None))
            else:
                out.append(SpecVersionSim(spec_id, m.material_id, "1", first, None))
        return out

    def usage(self, plants: list[PlantSim], materials: list[MaterialSim]) -> list[tuple[str, str]]:
        pairs: list[tuple[str, str]] = []
        for p in plants:
            for family in MaterialFamily:
                fam = [m for m in materials if m.family is family]
                used = [
                    m
                    for m in fam
                    if self.rng("usage", p.plant_id, m.material_id).random()
                    < self.c.plant_sku_usage
                ]
                pairs += [(p.plant_id, m.material_id) for m in (used or fam[:1])]
        return sorted(pairs)

    # demand --------------------------------------------------------------------------------

    def demand(
        self, usage: list[tuple[str, str]], mats: dict[str, MaterialSim]
    ) -> tuple[dict[tuple[str, str], int], dict[tuple[str, str], int], list[DemandSim]]:
        daily: dict[tuple[str, str], int] = {}
        opening: dict[tuple[str, str], int] = {}
        rows: list[DemandSim] = []
        shortage = select_ids(
            self.seed,
            "inventory_shortage",
            [f"{p}:{m}" for p, m in usage],
            self.c.rates.inventory_shortage,
        )
        for pair in usage:
            m = mats[pair[1]]
            rng_ = self.c.daily_demand[m.family]
            daily[pair] = self.rng("daily_demand", *pair).randint(rng_.low, rng_.high)
            key = f"{pair[0]}:{pair[1]}"
            injected = key in shortage
            stock_days = (
                self.c.shortage_opening_stock_days if injected else self.c.opening_stock_days
            )
            opening[pair] = daily[pair] * stock_days
            if injected:
                self.label(
                    ScenarioType.INVENTORY_SHORTAGE, "plant_material", key, self.c.start_datetime
                )
            d = self.c.start_date
            while d < self.c.start_date + timedelta(days=self.c.horizon_days):
                rows.append(DemandSim(pair[0], pair[1], d, daily[pair] * 7, m.unit))
                d += timedelta(days=7)
        return daily, opening, rows

    # purchase orders ----------------------------------------------------------------------

    def planned_lead_days(self, family: MaterialFamily, mode: TransportMode, country: str) -> int:
        a = self.a
        total = (
            a.mfg(family).mode
            + a["origin_inland"].mode
            + a.by_mode("export_customs", mode).mode
            + a.main_carriage(mode, country).mode
            + a.by_mode("import_customs", mode).mode
            + a.by_mode("destination_inland", mode).mode
            + a.iqc(family).mode
            + a["qa_release"].mode
        )
        return math.ceil(total) + 5

    def purchase_orders(
        self,
        plants: list[PlantSim],
        mats: dict[str, MaterialSim],
        suppliers: list[SupplierSim],
        usage: list[tuple[str, str]],
        daily: dict[tuple[str, str], int],
    ) -> list[PoSim]:
        by_family: dict[MaterialFamily, list[SupplierSim]] = defaultdict(list)
        for s in suppliers:
            by_family[s.family].append(s)
        used: dict[tuple[str, MaterialFamily], list[str]] = defaultdict(list)
        for plant_id, mat_id in usage:
            used[(plant_id, mats[mat_id].family)].append(mat_id)
        interval = self.c.po_interval_days
        # Warm-up: orders placed before start_date are in transit at the start, so the world
        # begins in steady state instead of with an empty pipeline.
        warmup = (
            max(
                self.planned_lead_days(f, TransportMode.OCEAN, country)
                for f in MaterialFamily
                for country in ORIGIN_LANES
            )
            + interval
        )
        pos: list[PoSim] = []
        for plant in plants:
            for family in MaterialFamily:
                skus = used.get((plant.plant_id, family), [])
                if not skus:
                    continue
                code = FAMILY_CODE[family]
                phase = self.rng("po_phase", plant.plant_id, code).randrange(interval)
                for k, offset in enumerate(
                    range(phase - warmup, self.c.horizon_days, interval), start=1
                ):
                    po_id = f"PO-{plant.plant_id}-{code}-{k:04d}"
                    r = self.rng("po", po_id)
                    supplier = r.choice(by_family[family])
                    air = r.random() < self.c.air_share.get(family, 0.0)
                    mode = TransportMode.AIR if air else TransportMode.OCEAN
                    order_at = self.c.start_datetime + timedelta(days=offset, hours=1)
                    po = PoSim(po_id, supplier, plant, family, mode, order_at)
                    lead = self.planned_lead_days(family, mode, supplier.country)
                    promise = math.ceil(self.a.mfg(family).mode * supplier.reliability) + 2
                    for n, mat_id in enumerate(skus, start=1):
                        factor = self.a["order.quantity_factor"].sample(r)
                        qty = max(1, round(daily[(plant.plant_id, mat_id)] * interval * factor))
                        po.lines.append(
                            PoLineSim(
                                f"{po_id}-L{n}",
                                po_id,
                                n,
                                mat_id,
                                mats[mat_id].unit,
                                qty,
                                order_at.date() + timedelta(days=lead),
                                order_at.date() + timedelta(days=promise),
                            )
                        )
                    pos.append(po)
        return pos

    # shipments ------------------------------------------------------------------------------

    def shipments(self, pos: list[PoSim], mats: dict[str, MaterialSim]) -> list[ShipmentSim]:
        all_lines = [ln.po_line_id for po in pos for ln in po.lines]
        delayed = select_ids(self.seed, "supplier_delay", all_lines, self.c.rates.supplier_delay)
        partial = select_ids(
            self.seed, "partial_shipment", all_lines, self.c.rates.partial_shipment
        )
        out: list[ShipmentSim] = []
        for po in pos:
            closures = self.closures.get(po.supplier.country, [])
            first: list[ShipmentLineSim] = []
            remainders: list[tuple[datetime, ShipmentLineSim]] = []
            ready_first = po.order_at
            for ln in po.lines:
                r = self.rng("mfg", ln.po_line_id)
                work = days(self.a.mfg(po.family).sample(r) * po.supplier.reliability)
                if ln.po_line_id in delayed:
                    extra = days(self.a["scenario.supplier_delay"].sample(r))
                    work += extra
                    self.label(
                        ScenarioType.SUPPLIER_DELAY,
                        "po_line",
                        ln.po_line_id,
                        po.order_at,
                        stage=EtaStage.SUPPLIER_MANUFACTURING,
                        delay=extra,
                    )
                ln.ready_at = advance(po.order_at, work, closures)
                ready_first = max(ready_first, ln.ready_at)
                family = mats[ln.material_id].family
                if ln.po_line_id in partial and ln.qty >= 2:
                    frac = self.a["fraction.partial_shipment_first"].sample(r)
                    q1 = min(ln.qty - 1, max(1, round(ln.qty * frac)))
                    gap = days(self.a["scenario.partial_shipment_remainder"].sample(r))
                    later = advance(ln.ready_at, gap, closures)
                    first.append(
                        ShipmentLineSim("", ln.po_line_id, ln.material_id, family, ln.unit, q1)
                    )
                    remainders.append(
                        (
                            later,
                            ShipmentLineSim(
                                "", ln.po_line_id, ln.material_id, family, ln.unit, ln.qty - q1
                            ),
                        )
                    )
                    self.label(
                        ScenarioType.PARTIAL_SHIPMENT,
                        "po_line",
                        ln.po_line_id,
                        ln.ready_at,
                        fraction=q1 / ln.qty,
                        delay=gap,
                    )
                else:
                    first.append(
                        ShipmentLineSim("", ln.po_line_id, ln.material_id, family, ln.unit, ln.qty)
                    )
            batches = [(ready_first, [*first])] + [(t, [sl]) for t, sl in remainders]
            for seq, (ready, lines) in enumerate(batches, start=1):
                sid = f"S-{po.po_id}-{seq}"
                r = self.rng("shipment", sid)
                lead = days(self.a["booking_lead"].sample(r))
                pol = (
                    po.supplier.airport
                    if po.mode is TransportMode.AIR
                    else po.supplier.port_of_loading
                )
                pod = TW_AIR_GATEWAY if po.mode is TransportMode.AIR else po.plant.port
                sh = ShipmentSim(sid, po, seq, ready, max(po.order_at, ready - lead), pol, pod)
                for n, sl in enumerate(lines, start=1):
                    sl.shipment_line_id = f"{sid}-L{n}"
                    sh.lines.append(sl)
                out.append(sh)
        return out

    def disruptions(self) -> list[DisruptionWindow]:
        count = round(self.c.rates.port_disruptions_per_year * self.c.horizon_days / 365)
        out: list[DisruptionWindow] = []
        for i in range(1, count + 1):
            did = f"DISR-{i:03d}"
            r = self.rng("disruption", did)
            start = self.c.start_datetime + days(r.uniform(0, self.c.horizon_days))
            length = days(self.a["scenario.port_disruption_length"].sample(r))
            out.append(
                DisruptionWindow(
                    disruption_id=did,
                    port=r.choice(TW_OCEAN_PORTS),
                    start=start,
                    end=start + length,
                )
            )
        return out

    def timelines(self, ships: list[ShipmentSim], disruptions: list[DisruptionWindow]) -> None:
        ids = [s.shipment_id for s in ships]
        delayed = select_ids(self.seed, "shipment_delay", ids, self.c.rates.shipment_delay)
        held = select_ids(self.seed, "customs_hold", ids, self.c.rates.customs_hold)
        by_port: dict[str, list[DisruptionWindow]] = defaultdict(list)
        for d in disruptions:
            by_port[d.port].append(d)
        a = self.a
        for s in ships:
            r = self.rng("timeline", s.shipment_id)
            closures = self.closures.get(s.po.supplier.country, [])
            mode = s.mode
            s.stages[EtaStage.SUPPLIER_MANUFACTURING] = (s.po.order_at, s.ready_at)
            t0 = s.ready_at
            t1 = advance(t0, days(a["origin_inland"].sample(r)), closures)
            s.stages[EtaStage.ORIGIN_INLAND] = (t0, t1)
            t2 = advance(t1, days(a.by_mode("export_customs", mode).sample(r)), closures)
            s.stages[EtaStage.EXPORT_CUSTOMS] = (t1, t2)
            t3 = t2 + days(a.main_carriage(mode, s.po.supplier.country).sample(r))
            if s.shipment_id in delayed:
                extra = days(a["scenario.shipment_delay"].sample(r))
                t3 += extra
                self.label(
                    ScenarioType.SHIPMENT_DELAY,
                    "shipment",
                    s.shipment_id,
                    t2,
                    stage=EtaStage.MAIN_CARRIAGE,
                    delay=extra,
                )
            if mode is TransportMode.OCEAN:
                for d in by_port.get(s.port_of_discharge, []):
                    if d.start <= t3 < d.end:
                        new_t3 = d.end + days(r.uniform(0, 0.5))
                        self.label(
                            ScenarioType.PORT_DISRUPTION,
                            "shipment",
                            s.shipment_id,
                            t3,
                            stage=EtaStage.MAIN_CARRIAGE,
                            delay=new_t3 - t3,
                            related=d.disruption_id,
                        )
                        t3 = new_t3
            s.stages[EtaStage.MAIN_CARRIAGE] = (t2, t3)
            t4 = t3 + days(a.by_mode("import_customs", mode).sample(r))
            if s.shipment_id in held:
                extra = days(a["scenario.customs_hold"].sample(r))
                t4 += extra
                self.label(
                    ScenarioType.CUSTOMS_HOLD,
                    "shipment",
                    s.shipment_id,
                    t3,
                    stage=EtaStage.IMPORT_CUSTOMS,
                    delay=extra,
                )
            s.stages[EtaStage.IMPORT_CUSTOMS] = (t3, t4)
            t5 = t4 + days(a.by_mode("destination_inland", mode).sample(r))
            s.stages[EtaStage.DESTINATION_INLAND] = (t4, t5)

    # receiving, IQC, QA ------------------------------------------------------------------------

    def receiving(self, ships: list[ShipmentSim]) -> None:
        sl_ids = [sl.shipment_line_id for s in ships for sl in s.lines]
        partial = select_ids(self.seed, "partial_receipt", sl_ids, self.c.rates.partial_receipt)
        for s in ships:
            arrived = s.stage_end(EtaStage.DESTINATION_INLAND)
            main = ReceiptSim(
                f"GR-{s.shipment_id}-1", s.shipment_id, s.po.plant.plant_id, arrived, s.mode
            )
            s.receipts.append(main)
            for sl in s.lines:
                qty_first = sl.qty
                if sl.shipment_line_id in partial and sl.qty >= 2:
                    r = self.rng("partial_receipt", sl.shipment_line_id)
                    frac = self.a["fraction.partial_receipt_first"].sample(r)
                    qty_first = min(sl.qty - 1, max(1, round(sl.qty * frac)))
                    gap = days(self.a["scenario.partial_receipt_gap"].sample(r))
                    extra = ReceiptSim(
                        f"GR-{s.shipment_id}-{len(s.receipts) + 1}",
                        s.shipment_id,
                        s.po.plant.plant_id,
                        arrived + gap,
                        s.mode,
                    )
                    self._receipt_line(extra, sl, sl.qty - qty_first)
                    s.receipts.append(extra)
                    self.label(
                        ScenarioType.PARTIAL_RECEIPT,
                        "shipment_line",
                        sl.shipment_line_id,
                        arrived,
                        fraction=qty_first / sl.qty,
                        delay=gap,
                    )
                self._receipt_line(main, sl, qty_first)

    def _receipt_line(self, receipt: ReceiptSim, sl: ShipmentLineSim, qty: int) -> None:
        receipt.lines.append(
            ReceiptLineSim(
                f"{receipt.receipt_id}-L{len(receipt.lines) + 1}",
                receipt.receipt_id,
                sl.shipment_line_id,
                sl.po_line_id,
                sl.material_id,
                sl.family,
                receipt.plant_id,
                sl.unit,
                qty,
                receipt.received_at,
            )
        )

    def quality(self, ships: list[ShipmentSim]) -> None:
        lines = [rl for s in ships for r in s.receipts for rl in r.lines]
        ids = [rl.receipt_line_id for rl in lines]
        nonconf = select_ids(self.seed, "nonconformance", ids, self.c.rates.nonconformance)
        retest = select_ids(
            self.seed,
            "iqc_failure_retest",
            [i for i in ids if i not in nonconf],
            self.c.rates.iqc_failure_retest,
        )
        qa_delay = select_ids(self.seed, "qa_release_delay", ids, self.c.rates.qa_release_delay)
        a = self.a
        for rl in lines:
            r = self.rng("quality", rl.receipt_line_id)
            done = rl.received_at + days(a.iqc(rl.family).sample(r))
            base = f"IQC-{rl.receipt_line_id}"
            if rl.receipt_line_id in retest:
                rl.attempts.append(AttemptSim(f"{base}-1", 1, done, 0, rl.qty))
                gap = days(a["scenario.iqc_retest_gap"].sample(r))
                rl.attempts.append(AttemptSim(f"{base}-2", 2, done + gap, rl.qty, 0))
                self.label(
                    ScenarioType.IQC_FAILURE_RETEST,
                    "receipt_line",
                    rl.receipt_line_id,
                    done,
                    delay=gap,
                )
            elif rl.receipt_line_id in nonconf and rl.qty >= 2:
                frac = a["fraction.nonconformance_reject"].sample(r)
                rejected = min(rl.qty - 1, max(1, round(rl.qty * frac)))
                rl.attempts.append(AttemptSim(f"{base}-1", 1, done, rl.qty - rejected, rejected))
                self.label(
                    ScenarioType.NONCONFORMANCE,
                    "receipt_line",
                    rl.receipt_line_id,
                    done,
                    fraction=rejected / rl.qty,
                )
            else:
                rl.attempts.append(AttemptSim(f"{base}-1", 1, done, rl.qty, 0))
            final = rl.attempts[-1]
            release = final.completed_at + days(a["qa_release"].sample(r))
            if rl.receipt_line_id in qa_delay:
                extra = days(a["scenario.qa_release_delay"].sample(r))
                release += extra
                self.label(
                    ScenarioType.QA_RELEASE_DELAY,
                    "receipt_line",
                    rl.receipt_line_id,
                    final.completed_at,
                    delay=extra,
                )
            rl.released_at = release
            rl.released_qty = final.accepted

    # shortage ground truth ---------------------------------------------------------------------

    def shortages(
        self,
        usage: list[tuple[str, str]],
        opening: dict[tuple[str, str], int],
        demand: list[DemandSim],
        ships: list[ShipmentSim],
        mats: dict[str, MaterialSim],
    ) -> list[ShortageLabel]:
        releases: dict[tuple[str, str], list[tuple[date, int]]] = defaultdict(list)
        for s in ships:
            for rc in s.receipts:
                for rl in rc.lines:
                    if rl.released_at is not None and rl.released_qty:
                        releases[(rl.plant_id, rl.material_id)].append(
                            (rl.released_at.date(), rl.released_qty)
                        )
        rows: dict[tuple[str, str], list[DemandSim]] = defaultdict(list)
        for d in demand:
            rows[(d.plant_id, d.material_id)].append(d)
        injected = {
            lb.entity_id for lb in self.labels if lb.scenario is ScenarioType.INVENTORY_SHORTAGE
        }
        out: list[ShortageLabel] = []
        for pair in usage:
            rel = sorted(releases.get(pair, []))
            rel_dates = [d for d, _ in rel]
            cum_rel: list[int] = []
            total = 0
            for _, q in rel:
                total += q
                cum_rel.append(total)
            consumed = 0
            first: date | None = None
            worst = 0
            short_days = 0
            for row in sorted(rows[pair], key=lambda x: x.required_date):
                consumed += row.qty
                idx = bisect_right(rel_dates, row.required_date)
                supply = opening[pair] + (cum_rel[idx - 1] if idx else 0)
                balance = supply - consumed
                if balance < 0:
                    first = first or row.required_date
                    worst = max(worst, -balance)
                    short_days += 7
            if first is not None:
                out.append(
                    ShortageLabel(
                        plant_id=pair[0],
                        material_id=pair[1],
                        unit=mats[pair[1]].unit,
                        first_shortage_date=first,
                        max_shortfall=Decimal(worst),
                        shortage_days=short_days,
                        injected=f"{pair[0]}:{pair[1]}" in injected,
                    )
                )
        return out


def build_world(config: GeneratorConfig, assumptions: AssumptionSet = DEFAULT_ASSUMPTIONS) -> World:
    b = _Builder(config, assumptions)
    plants, materials, suppliers = b.master()
    mats = {m.material_id: m for m in materials}
    specs = b.specs(materials)
    usage = b.usage(plants, materials)
    daily, opening, demand = b.demand(usage, mats)
    pos = b.purchase_orders(plants, mats, suppliers, usage, daily)
    ships = b.shipments(pos, mats)
    disruptions = b.disruptions()
    b.timelines(ships, disruptions)
    b.receiving(ships)
    b.quality(ships)
    shortages = b.shortages(usage, opening, demand, ships, mats)
    labels = sorted(b.labels, key=lambda lb: (lb.scenario.value, lb.entity_id))
    return World(
        config,
        plants,
        materials,
        suppliers,
        specs,
        usage,
        daily,
        opening,
        demand,
        pos,
        ships,
        disruptions,
        labels,
        shortages,
    )
