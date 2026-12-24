"""Master data: suppliers, materials, plants, specifications (PROJECT_SCOPE.md §2, §4)."""

from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import Annotated, Self

from pydantic import Field, StringConstraints, model_validator

from domain_contracts.base import CountryCode, EntityId, Record, Unit

# A material a specification requirement can belong to. Open since 0.8.0 (ADR-046): an
# administrator may add materials beyond the five below.
MaterialCode = Annotated[str, StringConstraints(pattern=r"^[A-Z][A-Z0-9_]{1,39}$")]


class MaterialFamily(StrEnum):
    """The five material families in the approved prototype scope (B2).

    Purchasing and logistics records use only these; specification requirements use the open
    ``MaterialCode``.
    """

    SOLAR_GLASS = "SOLAR_GLASS"
    ENCAPSULANT_FILM = "ENCAPSULANT_FILM"
    ALUMINUM_FRAME = "ALUMINUM_FRAME"
    TOPCON_CELL = "TOPCON_CELL"
    JUNCTION_BOX = "JUNCTION_BOX"


class EncapsulantType(StrEnum):
    """EPE is an EVA-POE-EVA co-extruded film and is never treated as EVA or POE (§2.1)."""

    POE = "POE"
    EPE = "EPE"
    EVA = "EVA"


class Supplier(Record):
    supplier_id: EntityId
    name: str = Field(min_length=1)
    country: CountryCode


class Plant(Record):
    plant_id: EntityId
    name: str = Field(min_length=1)
    country: CountryCode = "TW"


class Material(Record):
    material_id: EntityId
    family: MaterialFamily
    name: str = Field(min_length=1)
    base_unit: Unit
    encapsulant_type: EncapsulantType | None = None
    is_critical: bool = False

    @model_validator(mode="after")
    def _encapsulant_type_only_for_encapsulant(self) -> Self:
        is_encapsulant = self.family is MaterialFamily.ENCAPSULANT_FILM
        if is_encapsulant and self.encapsulant_type is None:
            raise ValueError("ENCAPSULANT_FILM material needs encapsulant_type")
        if not is_encapsulant and self.encapsulant_type is not None:
            raise ValueError("encapsulant_type is only valid for ENCAPSULANT_FILM")
        return self


class SupplierMaterial(Record):
    """Sourcing relationship. A public supplier identity does not imply access to its records."""

    supplier_id: EntityId
    material_id: EntityId
    approved: bool


class SpecVersionStatus(StrEnum):
    DRAFT = "DRAFT"
    APPROVED = "APPROVED"
    RETIRED = "RETIRED"


class MaterialSpecification(Record):
    spec_id: EntityId
    material_id: EntityId
    title: str = Field(min_length=1)


class SpecificationVersion(Record):
    """A version of a specification. An empty ``plant_ids`` means it applies to all plants."""

    spec_id: EntityId
    version: str = Field(min_length=1)
    status: SpecVersionStatus
    effective_from: date
    effective_to: date | None = None
    plant_ids: tuple[EntityId, ...] = ()

    @model_validator(mode="after")
    def _check_dates(self) -> Self:
        if self.effective_to is not None and self.effective_to <= self.effective_from:
            raise ValueError("effective_to must be after effective_from")
        return self

    def applies_to(self, plant_id: str, on: date) -> bool:
        if self.status is not SpecVersionStatus.APPROVED:
            return False
        if on < self.effective_from or (self.effective_to is not None and on >= self.effective_to):
            return False
        return not self.plant_ids or plant_id in self.plant_ids
