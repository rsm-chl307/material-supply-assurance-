"""Shared test helpers. All test data here is SYNTHETIC and exists only to exercise validation."""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal

import pytest

from domain_contracts.base import Quantity, Unit
from domain_contracts.provenance import DataOrigin, FieldLineage, Provenance

T0 = datetime(2026, 12, 1, 8, 0, tzinfo=UTC)


def synthetic(*lineage_fields: str) -> Provenance:
    return Provenance(
        data_origin=DataOrigin.SYNTHETIC,
        generated_by="tests",
        generator_version="0",
        recorded_at=T0,
        field_lineage=tuple(
            FieldLineage(field=f, data_origin=DataOrigin.SYNTHETIC) for f in lineage_fields
        ),
    )


def qty(value: str | int, unit: Unit = Unit.PIECE) -> Quantity:
    return Quantity(value=Decimal(str(value)), unit=unit)


@pytest.fixture
def prov() -> Provenance:
    return synthetic()
