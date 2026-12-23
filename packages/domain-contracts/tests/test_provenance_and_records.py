from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from conftest import T0, qty, synthetic
from domain_contracts.base import Quantity, Unit
from domain_contracts.demand import DemandCategory, DemandRequirement
from domain_contracts.master import (
    EncapsulantType,
    Material,
    MaterialFamily,
    SpecificationVersion,
    SpecVersionStatus,
)
from domain_contracts.provenance import DataOrigin, FieldLineage, Provenance
from domain_contracts.receiving import GoodsReceipt


class TestProvenance:
    def test_synthetic_requires_generator_identity(self) -> None:
        with pytest.raises(ValidationError, match="generated_by and generator_version"):
            Provenance(data_origin=DataOrigin.SYNTHETIC, recorded_at=T0)

    @pytest.mark.parametrize(
        "origin", [DataOrigin.UNVERIFIED, DataOrigin.REAL_OBSERVED, DataOrigin.PUBLIC_PROXY]
    )
    def test_non_synthetic_requires_source_reference(self, origin: DataOrigin) -> None:
        with pytest.raises(ValidationError, match="needs source_reference"):
            Provenance(data_origin=origin, recorded_at=T0)

    def test_public_proxy_with_source_is_valid(self) -> None:
        p = Provenance(
            data_origin=DataOrigin.PUBLIC_PROXY,
            source_reference="https://data.gov.tw/dataset/99641",
            retrieved_at=T0,
            recorded_at=T0,
        )
        assert p.data_origin is DataOrigin.PUBLIC_PROXY

    def test_naive_timestamp_rejected(self) -> None:
        with pytest.raises(ValidationError):
            Provenance(
                data_origin=DataOrigin.SYNTHETIC,
                generated_by="g",
                generator_version="1",
                recorded_at=datetime(2026, 1, 1),
            )

    def test_duplicate_lineage_rejected(self) -> None:
        entry = FieldLineage(field="received_at", data_origin=DataOrigin.SYNTHETIC)
        with pytest.raises(ValidationError, match="duplicate"):
            Provenance(
                data_origin=DataOrigin.SYNTHETIC,
                generated_by="g",
                generator_version="1",
                recorded_at=T0,
                field_lineage=(entry, entry),
            )

    def test_non_synthetic_lineage_requires_source(self) -> None:
        with pytest.raises(ValidationError, match="source_reference"):
            FieldLineage(field="received_at", data_origin=DataOrigin.REAL_OBSERVED)

    def test_records_are_immutable_and_strict(self) -> None:
        gr = GoodsReceipt(
            receipt_id="GR1", plant_id="P1", received_at=T0, provenance=synthetic("received_at")
        )
        with pytest.raises(ValidationError):
            gr.receipt_id = "X"  # type: ignore[misc]
        with pytest.raises(ValidationError, match="Extra inputs"):
            GoodsReceipt.model_validate({**gr.model_dump(), "unexpected": 1})


class TestFieldLineage:
    def test_important_field_requires_lineage(self) -> None:
        with pytest.raises(ValidationError, match="requires a field_lineage entry"):
            GoodsReceipt(receipt_id="GR1", plant_id="P1", received_at=T0, provenance=synthetic())

    def test_lineage_for_unknown_field_rejected(self) -> None:
        with pytest.raises(ValidationError, match="unknown field"):
            GoodsReceipt(
                receipt_id="GR1",
                plant_id="P1",
                received_at=T0,
                provenance=synthetic("received_at", "recieved_at"),
            )

    def test_lineage_round_trips_through_json(self) -> None:
        """WP4 acceptance: record + field lineage survive serialisation unchanged."""
        prov = Provenance(
            data_origin=DataOrigin.PUBLIC_PROXY,
            source_reference="dataset:mpb-99641#row-17",
            retrieved_at=T0,
            recorded_at=T0,
            field_lineage=(
                FieldLineage(
                    field="received_at",
                    data_origin=DataOrigin.SYNTHETIC,
                    derived_from=("eta_stage:DESTINATION_INLAND",),
                    note="assumed 1-day inland leg",
                ),
            ),
        )
        gr = GoodsReceipt(receipt_id="GR1", plant_id="P1", received_at=T0, provenance=prov)
        restored = GoodsReceipt.model_validate_json(gr.model_dump_json())
        assert restored == gr
        lineage = restored.provenance.lineage_for("received_at")
        assert lineage is not None
        assert lineage.data_origin is DataOrigin.SYNTHETIC  # field origin differs from record
        assert restored.provenance.data_origin is DataOrigin.PUBLIC_PROXY


class TestIdsAndUnits:
    @pytest.mark.parametrize("bad", ["", " ", "has space", "-leading", "x" * 65])
    def test_invalid_ids_rejected(self, bad: str) -> None:
        with pytest.raises(ValidationError):
            GoodsReceipt(
                receipt_id=bad, plant_id="P1", received_at=T0, provenance=synthetic("received_at")
            )

    def test_negative_quantity_rejected(self) -> None:
        with pytest.raises(ValidationError):
            Quantity(value=Decimal("-1"), unit=Unit.PIECE)

    def test_malformed_unit_rejected(self) -> None:
        with pytest.raises(ValidationError):
            Quantity.model_validate({"value": "1", "unit": "pieces"})

    def test_quantity_precision_limited(self) -> None:
        with pytest.raises(ValidationError):
            Quantity(value=Decimal("1.1234567"), unit=Unit.KILOGRAM)


class TestMaster:
    def test_encapsulant_needs_type(self, prov: Provenance) -> None:
        with pytest.raises(ValidationError, match="needs encapsulant_type"):
            Material(
                material_id="M1",
                family=MaterialFamily.ENCAPSULANT_FILM,
                name="Film",
                base_unit=Unit.SQUARE_METER,
                provenance=prov,
            )

    def test_encapsulant_type_forbidden_elsewhere(self, prov: Provenance) -> None:
        with pytest.raises(ValidationError, match="only valid for ENCAPSULANT_FILM"):
            Material(
                material_id="M1",
                family=MaterialFamily.SOLAR_GLASS,
                name="Glass",
                base_unit=Unit.PIECE,
                encapsulant_type=EncapsulantType.EVA,
                provenance=prov,
            )

    def test_epe_is_distinct_type(self, prov: Provenance) -> None:
        m = Material(
            material_id="M2",
            family=MaterialFamily.ENCAPSULANT_FILM,
            name="Rear EPE",
            base_unit=Unit.SQUARE_METER,
            encapsulant_type=EncapsulantType.EPE,
            provenance=prov,
        )
        assert m.encapsulant_type not in {EncapsulantType.EVA, EncapsulantType.POE}

    def test_spec_version_applicability(self, prov: Provenance) -> None:
        v = SpecificationVersion(
            spec_id="S1",
            version="2",
            status=SpecVersionStatus.APPROVED,
            effective_from=date(2026, 1, 1),
            effective_to=date(2027, 1, 1),
            plant_ids=("TW01",),
            provenance=prov,
        )
        assert v.applies_to("TW01", date(2026, 6, 1))
        assert not v.applies_to("TW02", date(2026, 6, 1))
        assert not v.applies_to("TW01", date(2027, 1, 1))  # effective_to is exclusive
        draft = v.model_copy(update={"status": SpecVersionStatus.DRAFT})
        assert not draft.applies_to("TW01", date(2026, 6, 1))

    def test_spec_version_dates_ordered(self, prov: Provenance) -> None:
        with pytest.raises(ValidationError, match="effective_to"):
            SpecificationVersion(
                spec_id="S1",
                version="1",
                status=SpecVersionStatus.DRAFT,
                effective_from=date(2026, 1, 1),
                effective_to=date(2026, 1, 1),
                provenance=prov,
            )


class TestDemand:
    def test_scenario_demand_needs_scenario_id(self, prov: Provenance) -> None:
        with pytest.raises(ValidationError, match="scenario_id"):
            DemandRequirement(
                plant_id="TW01",
                material_id="M1",
                required_date=date(2027, 1, 5),
                required_quantity=Decimal(100),
                unit=Unit.PIECE,
                demand_source="plan-v1",
                category=DemandCategory.SCENARIO,
                provenance=prov,
            )

    def test_confirmed_demand_valid(self, prov: Provenance) -> None:
        d = DemandRequirement(
            plant_id="TW01",
            material_id="M1",
            required_date=date(2027, 1, 5),
            required_quantity=qty(100).value,
            unit=Unit.PIECE,
            demand_source="plan-v1",
            category=DemandCategory.CONFIRMED,
            provenance=prov,
        )
        assert d.scenario_id is None
