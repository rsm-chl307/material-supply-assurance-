"""Generator configuration and scale presets."""

from __future__ import annotations

import hashlib
import json
import tomllib
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from typing import Annotated, Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

from domain_contracts.base import CountryCode, Unit
from domain_contracts.master import MaterialFamily
from synthetic_data.assumptions import ORIGIN_LANES

Rate = Annotated[float, Field(ge=0, le=1)]

FAMILY_UNITS: dict[MaterialFamily, Unit] = {
    MaterialFamily.SOLAR_GLASS: Unit.PIECE,
    MaterialFamily.ENCAPSULANT_FILM: Unit.SQUARE_METER,
    MaterialFamily.ALUMINUM_FRAME: Unit.PIECE,
    MaterialFamily.TOPCON_CELL: Unit.PIECE,
    MaterialFamily.JUNCTION_BOX: Unit.SET,
}


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ScenarioRates(_Strict):
    """Share of eligible entities that receive each injected exception (exact counts)."""

    supplier_delay: Rate = 0.08  # PO lines
    partial_shipment: Rate = 0.10  # PO lines
    shipment_delay: Rate = 0.08  # shipments
    customs_hold: Rate = 0.04  # shipments
    partial_receipt: Rate = 0.05  # shipment lines
    nonconformance: Rate = 0.04  # receipt lines
    iqc_failure_retest: Rate = 0.03  # receipt lines
    qa_release_delay: Rate = 0.06  # receipt lines
    inventory_shortage: Rate = 0.08  # plant x material pairs
    port_disruptions_per_year: float = Field(default=4, ge=0, le=100)


class Closure(_Strict):
    """A shared calendar driver: manufacturing / origin work pauses in this window."""

    country: CountryCode
    start: date
    end: date
    label: str
    note: str = "ASSUMPTION: closure length assumed; holiday dates to VERIFY"

    @model_validator(mode="after")
    def _order(self) -> Self:
        if self.end <= self.start:
            raise ValueError("closure end must be after start")
        return self


def _lunar_closures() -> tuple[Closure, ...]:
    out: list[Closure] = []
    # Lunar New Year day (CN Spring Festival / VN Tet); closure assumed day-3 .. day+10.
    for ny in (date(2026, 2, 17), date(2027, 2, 6), date(2028, 1, 26)):
        for country in ("CN", "VN"):
            out.append(
                Closure(
                    country=country,
                    start=ny - timedelta(days=3),
                    end=ny + timedelta(days=10),
                    label=f"Lunar New Year {ny.year}",
                )
            )
    for year in (2026, 2027, 2028):
        out.append(
            Closure(
                country="CN",
                start=date(year, 10, 1),
                end=date(year, 10, 8),
                label=f"Golden Week {year}",
            )
        )
    return tuple(out)


class DemandRange(_Strict):
    low: int = Field(gt=0)
    high: int = Field(gt=0)

    @model_validator(mode="after")
    def _order(self) -> Self:
        if self.high < self.low:
            raise ValueError("high must be >= low")
        return self


def _default_demand() -> dict[MaterialFamily, DemandRange]:
    return {
        MaterialFamily.SOLAR_GLASS: DemandRange(low=800, high=3000),
        MaterialFamily.ENCAPSULANT_FILM: DemandRange(low=1500, high=6000),
        MaterialFamily.ALUMINUM_FRAME: DemandRange(low=800, high=3000),
        MaterialFamily.TOPCON_CELL: DemandRange(low=20000, high=80000),
        MaterialFamily.JUNCTION_BOX: DemandRange(low=800, high=3000),
    }


def _default_air_share() -> dict[MaterialFamily, Rate]:
    return {MaterialFamily.TOPCON_CELL: 0.25}


class GeneratorConfig(_Strict):
    name: str = Field(default="custom", pattern=r"^[a-z0-9][a-z0-9_-]*$")
    seed: int = Field(ge=0)
    start_date: date
    horizon_days: int = Field(ge=28, le=3650)
    as_of: AwareDatetime
    n_plants: int = Field(ge=1, le=60)
    suppliers_per_family: int = Field(ge=1, le=500)
    skus_per_family: int = Field(ge=1, le=200)
    plant_sku_usage: Rate = 0.7
    supplier_countries: tuple[CountryCode, ...] = ("CN", "CN", "VN", "MY", "TH")
    po_interval_days: int = Field(default=7, ge=1, le=90)
    opening_stock_days: int = Field(default=21, ge=0, le=365)  # safety stock
    shortage_opening_stock_days: int = Field(default=3, ge=0, le=365)
    daily_demand: dict[MaterialFamily, DemandRange] = Field(default_factory=_default_demand)
    air_share: dict[MaterialFamily, Rate] = Field(default_factory=_default_air_share)
    spec_revision_share: Rate = 0.3
    confirmed_demand_days: int = Field(default=28, ge=0, le=365)
    rates: ScenarioRates = Field(default_factory=ScenarioRates)
    closures: tuple[Closure, ...] = Field(default_factory=_lunar_closures)

    @model_validator(mode="after")
    def _check(self) -> Self:
        unknown = sorted(set(self.supplier_countries) - set(ORIGIN_LANES))
        if unknown:
            raise ValueError(f"no lane assumptions for supplier countries {unknown}")
        if set(self.daily_demand) != set(MaterialFamily):
            raise ValueError("daily_demand must cover all five material families")
        if not self.start_datetime <= self.as_of <= self.end_datetime:
            raise ValueError("as_of must lie within [start_date, start_date + horizon_days]")
        return self

    @property
    def start_datetime(self) -> datetime:
        return datetime.combine(self.start_date, time(0, 0), tzinfo=UTC)

    @property
    def end_datetime(self) -> datetime:
        return self.start_datetime + timedelta(days=self.horizon_days)

    def canonical_json(self) -> str:
        return json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))

    def sha256(self) -> str:
        return hashlib.sha256(self.canonical_json().encode("utf-8")).hexdigest()

    @classmethod
    def from_toml(cls, path: Path) -> GeneratorConfig:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        preset = data.pop("preset", None)
        base = PRESETS[preset].model_dump() if preset else {}
        base.update(data)
        return cls.model_validate(base)


def _preset(
    name: str, plants: int, suppliers: int, skus: int, horizon: int, seed: int = 20261215
) -> GeneratorConfig:
    start = date(2026, 1, 5)
    as_of = datetime.combine(start + timedelta(days=int(horizon * 0.75)), time(8, 0), tzinfo=UTC)
    return GeneratorConfig(
        name=name,
        seed=seed,
        start_date=start,
        horizon_days=horizon,
        as_of=as_of,
        n_plants=plants,
        suppliers_per_family=suppliers,
        skus_per_family=skus,
    )


PRESETS: dict[str, GeneratorConfig] = {
    # Unit / CI tests: seconds.
    "small": _preset("small", plants=2, suppliers=2, skus=2, horizon=150),
    # Development and benchmark work.
    "standard": _preset("standard", plants=4, suppliers=6, skus=5, horizon=365),
    # Near-enterprise volume (hundreds of thousands of records).
    "enterprise": _preset("enterprise", plants=8, suppliers=12, skus=10, horizon=730),
}
