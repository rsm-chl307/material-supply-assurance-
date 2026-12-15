"""Common base types for all contracts."""

from __future__ import annotations

from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Any, ClassVar, Self

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

from domain_contracts.provenance import Provenance

SCHEMA_VERSION = "0.3.0"

# Canonical ID strategy is still open (OPEN_QUESTIONS.md §7 #2). Until decided, an ID is an
# opaque, whitespace-free token; no prefix or format is implied.
EntityId = Annotated[
    str,
    StringConstraints(min_length=1, max_length=64, pattern=r"^[A-Za-z0-9][A-Za-z0-9._:/-]*$"),
]

# UN/LOCODE: 2-letter country + 3-character location (e.g. TWKHH).
UnLocode = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}[A-Z2-9]{3}$")]

CountryCode = Annotated[str, StringConstraints(pattern=r"^[A-Z]{2}$")]


class ContractModel(BaseModel):
    """Immutable, strict base for value objects."""

    model_config = ConfigDict(
        extra="forbid",
        frozen=True,
        str_strip_whitespace=True,
        validate_default=True,
    )


class Record(ContractModel):
    """Base for persisted business records: carries provenance and schema version.

    Subclasses list important fields in ``LINEAGE_FIELDS``; when such a field holds a value,
    the record's provenance must include a field-level lineage entry for it (B4 Q7).
    """

    LINEAGE_FIELDS: ClassVar[frozenset[str]] = frozenset()

    schema_version: str = SCHEMA_VERSION
    provenance: Provenance

    @model_validator(mode="after")
    def _check_field_lineage(self) -> Self:
        known = set(type(self).model_fields)
        for entry in self.provenance.field_lineage:
            if entry.field not in known:
                raise ValueError(f"field_lineage refers to unknown field '{entry.field}'")
        for name in self.LINEAGE_FIELDS:
            if getattr(self, name) is not None and self.provenance.lineage_for(name) is None:
                raise ValueError(f"field '{name}' requires a field_lineage entry")
        return self


class Unit(StrEnum):
    """Units of measure for material quantities. Conversion between units is not done here;
    quantities with different units are never summed or compared (see reconciliation)."""

    PIECE = "PCS"
    SET = "SET"
    SQUARE_METER = "M2"
    METER = "M"
    KILOGRAM = "KG"
    ROLL = "ROLL"


NonNegativeDecimal = Annotated[Decimal, Field(ge=0, max_digits=18, decimal_places=6)]


class Quantity(ContractModel):
    value: NonNegativeDecimal
    unit: Unit

    def same_unit(self, other: Quantity) -> bool:
        return self.unit is other.unit


def model_json_schemas(models: list[type[BaseModel]]) -> dict[str, dict[str, Any]]:
    return {model.__name__: model.model_json_schema() for model in models}
