"""Test fixtures. All data is SYNTHETIC.

* ``Scenario`` builds small hand-made contract records for rule-level tests.
* ``e2e`` builds a small synthetic dataset once per session and runs the upstream public CLIs
  (``msa-eta predict`` -> ``msa-shortage simulate``), so this module is fed the same contract
  records a production pipeline would hand over. Offline, a few seconds.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import UTC, date, datetime, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

import pytest

from action_recommendation.inputs import Inputs
from domain_contracts.base import Quantity, Unit
from domain_contracts.logistics import Shipment, ShipmentLine, ShipmentStatus, TransportMode
from domain_contracts.master import Material, MaterialFamily, SupplierMaterial
from domain_contracts.prediction import EtaPrediction, PredictionAvailability, PredictionTarget
from domain_contracts.procurement import PurchaseOrder, PurchaseOrderLine
from domain_contracts.provenance import DataOrigin, FieldLineage, Provenance
from domain_contracts.receiving import (
    IqcInspection,
    IqcResult,
    QaRelease,
    QaReleaseStatus,
    ReceiptLine,
)
from domain_contracts.shortage import RiskBand, ShortageForecast
from eta_prediction.cli import main as eta_main
from shortage_risk.cli import main as shortage_main
from synthetic_data.config import PRESETS, GeneratorConfig
from synthetic_data.world import build_world
from synthetic_data.writer import write_dataset

T0 = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)
D0 = T0.date()
HORIZON = 28


def synthetic(*lineage: str) -> Provenance:
    return Provenance(
        data_origin=DataOrigin.SYNTHETIC,
        generated_by="tests",
        generator_version="0",
        recorded_at=T0,
        field_lineage=tuple(
            FieldLineage(field=f, data_origin=DataOrigin.SYNTHETIC) for f in lineage
        ),
    )


def qty(v: int | str, unit: Unit = Unit.PIECE) -> Quantity:
    return Quantity(value=Decimal(str(v)), unit=unit)


def day(offset: int) -> date:
    return D0 + timedelta(days=offset)


def at(offset: int) -> datetime:
    return T0 + timedelta(days=offset)


def forecast(
    plant: str = "P1",
    material: str = "M1",
    *,
    prob: float = 0.6,
    opt: float | None = None,
    band: RiskBand = RiskBand.HIGH,
    opt_band: RiskBand | None = None,
    first: int | None = 10,
    shortfall: float = 30.0,
    unknown_lines: int = 0,
    unknown_qty: int = 0,
    as_of: datetime = T0,
    unit: Unit | None = Unit.PIECE,
) -> ShortageForecast:
    start = as_of.date()
    first_d = None if first is None or prob == 0 else start + timedelta(days=first)
    return ShortageForecast(
        forecast_id=f"SHF-{plant}-{material}",
        plant_id=plant,
        material_id=material,
        unit=unit,
        as_of=as_of,
        horizon_end=start + timedelta(days=HORIZON),
        shortage_probability=prob,
        expected_max_shortfall=shortfall,
        expected_shortage_days=3.0,
        first_shortage_p50=first_d,
        first_shortage_p10=first_d,
        daily_probability=tuple(0.0 for _ in range(HORIZON)),
        risk_band=band,
        shortage_probability_optimistic=prob if opt is None else opt,
        expected_max_shortfall_optimistic=shortfall,
        first_shortage_p50_optimistic=first_d if (opt is None or opt > 0) else None,
        risk_band_optimistic=opt_band or band,
        is_critical_material=False,
        starting_available=Decimal(0),
        horizon_demand=Decimal(100),
        known_supply=Decimal(0),
        unknown_supply_qty=Decimal(unknown_qty),
        unknown_supply_lines=unknown_lines,
        simulations=100,
        random_seed=1,
        model_version="test",
        config_version="test",
        input_version="test",
        provenance=synthetic(),
    )


def prediction(
    key: str,
    target: PredictionTarget = PredictionTarget.AVAILABLE_TO_USE,
    p50: int | None = 5,
    *,
    shipment: bool = False,
    predicted_at: datetime = T0,
) -> EtaPrediction:
    kind = "PH" if target is PredictionTarget.PHYSICAL_ARRIVAL else "AV"
    ids: dict[str, Any] = {"shipment_line_id": key} if shipment else {"po_line_id": key}
    common: dict[str, Any] = {
        "prediction_id": f"ETA-{kind}-{key}",
        "target": target,
        "predicted_at": predicted_at,
        "evidence_origin": DataOrigin.SYNTHETIC,
        "model_version": "test",
        "config_version": "test",
        "input_version": "test",
        "provenance": synthetic(),
        **ids,
    }
    if p50 is None:
        return EtaPrediction(
            availability=PredictionAvailability.UNKNOWN, unknown_reason="no basis", **common
        )
    return EtaPrediction(
        availability=PredictionAvailability.AVAILABLE,
        p50=at(p50),
        p80=at(p50 + 2),
        p90=at(p50 + 3),
        random_seed=1,
        simulation_count=100,
        **common,
    )


@dataclass
class Scenario:
    """Plant P1 x material M1 with three open supply items:

    * PL1 (supplier S1): 100 PCS ON_ORDER;
    * SL2 (supplier S2): 50 PCS IN_TRANSIT on shipment SH2;
    * RL3 (supplier S1): 40 PCS received, IQC PENDING (IN_QUALITY).

    Approved for M1: S1, S2; S3 exists but is not approved. Forecast: HIGH, first shortage day 10.
    """

    forecasts: list[ShortageForecast] = field(default_factory=lambda: [forecast()])
    predictions: list[EtaPrediction] = field(
        default_factory=lambda: [
            prediction("PL1", p50=5),
            prediction("SL2", p50=6, shipment=True),
            prediction("SL2", PredictionTarget.PHYSICAL_ARRIVAL, p50=3, shipment=True),
            prediction("SL3", p50=2, shipment=True),
        ]
    )
    supplier_materials: list[SupplierMaterial] = field(
        default_factory=lambda: [
            SupplierMaterial(supplier_id=s, material_id="M1", approved=a, provenance=synthetic())
            for s, a in (("S1", True), ("S2", True), ("S3", False))
        ]
    )
    inspections: list[IqcInspection] = field(
        default_factory=lambda: [
            IqcInspection(
                inspection_id="IQC3",
                receipt_line_id="RL3",
                attempt=1,
                unit=Unit.PIECE,
                inspected_qty=Decimal(40),
                result=IqcResult.PENDING,
                provenance=synthetic(),
            )
        ]
    )
    releases: list[QaRelease] = field(default_factory=list)
    po_line_unit: Unit = Unit.PIECE
    as_of: datetime = T0

    def inputs(self) -> Inputs:
        p = synthetic()
        materials = [
            Material(
                material_id=m,
                family=MaterialFamily.JUNCTION_BOX,
                name=m,
                base_unit=Unit.PIECE,
                provenance=p,
            )
            for m in ("M1", "M2")
        ]
        pos = [
            PurchaseOrder(po_id=po, supplier_id=s, plant_id="P1", order_date=day(-60), provenance=p)
            for po, s in (("PO1", "S1"), ("PO2", "S2"), ("PO3", "S1"))
        ]
        po_lines = [
            PurchaseOrderLine(
                po_line_id=f"PL{i}",
                po_id=f"PO{i}",
                line_no=1,
                material_id="M1",
                ordered=qty(q, self.po_line_unit if i == 1 else Unit.PIECE),
                required_date=day(7),
                provenance=p,
            )
            for i, q in ((1, 100), (2, 50), (3, 40))
        ]
        shipments = [
            Shipment(
                shipment_id=f"SH{i}",
                supplier_id=s,
                destination_plant_id="P1",
                mode=TransportMode.OCEAN,
                status=ShipmentStatus.DEPARTED_ORIGIN if i == 2 else ShipmentStatus.DELIVERED,
                provenance=p,
            )
            for i, s in ((2, "S2"), (3, "S1"))
        ]
        shipment_lines = [
            ShipmentLine(
                shipment_line_id=f"SL{i}",
                shipment_id=f"SH{i}",
                po_line_id=f"PL{i}",
                shipped=qty(q),
                provenance=p,
            )
            for i, q in ((2, 50), (3, 40))
        ]
        receipt_lines = [
            ReceiptLine(
                receipt_line_id="RL3",
                receipt_id="GR3",
                shipment_line_id="SL3",
                received=qty(40),
                provenance=p,
            )
        ]
        return Inputs(
            as_of=self.as_of,
            data_origin=DataOrigin.SYNTHETIC,
            input_version="test",
            materials=materials,
            supplier_materials=self.supplier_materials,
            purchase_orders=pos,
            po_lines=po_lines,
            shipments=shipments,
            shipment_lines=shipment_lines,
            receipt_lines=receipt_lines,
            inspections=self.inspections,
            releases=self.releases,
            forecasts=self.forecasts,
            predictions=self.predictions,
        )


def released(qty_: int = 40) -> tuple[list[IqcInspection], list[QaRelease]]:
    insp = IqcInspection(
        inspection_id="IQC3",
        receipt_line_id="RL3",
        attempt=1,
        unit=Unit.PIECE,
        inspected_qty=Decimal(40),
        accepted_qty=Decimal(40),
        result=IqcResult.PASS,
        completed_at=at(-1),
        provenance=synthetic("completed_at"),
    )
    rel = QaRelease(
        release_id="QA3",
        inspection_id="IQC3",
        status=QaReleaseStatus.RELEASED if qty_ == 40 else QaReleaseStatus.ON_HOLD,
        quantity=qty(qty_),
        released_at=at(-1) if qty_ == 40 else None,
        provenance=synthetic("released_at") if qty_ == 40 else synthetic(),
    )
    return [insp], [rel]


# --- end-to-end synthetic dataset ------------------------------------------------------------

BASE = PRESETS["small"]
E2E_CONFIG = GeneratorConfig.model_validate(
    {
        **BASE.model_dump(),
        "name": "recommend-tests",
        "horizon_days": 240,
        "suppliers_per_family": 3,
        "opening_stock_days": 4,
        "rates": {
            **BASE.rates.model_dump(),
            "supplier_delay": 0.3,
            "shipment_delay": 0.3,
            "customs_hold": 0.2,
            "qa_release_delay": 0.3,
        },
        "as_of": BASE.start_datetime + timedelta(days=200, hours=8),
    }
)


@dataclass(frozen=True)
class E2E:
    dataset: Path
    predictions: Path
    forecasts: Path
    root: Path


@pytest.fixture(scope="session")
def e2e(tmp_path_factory: pytest.TempPathFactory) -> E2E:
    root = tmp_path_factory.mktemp("recommend")
    ds, eta, sh = root / "ds", root / "eta.jsonl", root / "shortage.jsonl"
    write_dataset(build_world(E2E_CONFIG), ds)
    assert (
        eta_main(["predict", "--dataset", str(ds), "--simulations", "300", "--out", str(eta)]) == 0
    )
    assert (
        shortage_main(
            [
                "simulate",
                "--dataset",
                str(ds),
                "--predictions",
                str(eta),
                "--simulations",
                "300",
                "--out",
                str(sh),
            ]
        )
        == 0
    )
    return E2E(ds, eta, sh, root)
