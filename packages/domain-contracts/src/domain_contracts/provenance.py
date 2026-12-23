"""Record-level provenance and field-level lineage (PROJECT_SCOPE.md §3.3, B4 Q7-Q8)."""

from __future__ import annotations

from enum import StrEnum
from typing import Self

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator


class DataOrigin(StrEnum):
    """Evidence class of a record (PROJECT_SCOPE.md §3.1). Never blend these in reporting."""

    UNVERIFIED = "UNVERIFIED"
    REAL_OBSERVED = "REAL_OBSERVED"
    PUBLIC_PROXY = "PUBLIC_PROXY"
    SYNTHETIC = "SYNTHETIC"


_STRICT = ConfigDict(extra="forbid", frozen=True, str_strip_whitespace=True)


class FieldLineage(BaseModel):
    """Source lineage for one important field of a record."""

    model_config = _STRICT

    field: str = Field(min_length=1)
    data_origin: DataOrigin
    source_reference: str | None = Field(default=None, min_length=1)
    derived_from: tuple[str, ...] = ()
    note: str | None = None

    @model_validator(mode="after")
    def _source_required_unless_synthetic(self) -> Self:
        if self.data_origin is not DataOrigin.SYNTHETIC and self.source_reference is None:
            raise ValueError(
                f"lineage for '{self.field}': non-synthetic data needs source_reference"
            )
        return self


class Provenance(BaseModel):
    """Where a record came from, who/what produced it, and when.

    Rules:
    - ``REAL_OBSERVED`` and ``PUBLIC_PROXY`` records need a ``source_reference``
      (URL, document id, or system extract id).
    - ``SYNTHETIC`` records need ``generated_by`` and ``generator_version``.
    - No numerical confidence score is carried here: none is calibrated (PROJECT_SCOPE.md §3.3).
    """

    model_config = _STRICT

    data_origin: DataOrigin
    source_reference: str | None = Field(default=None, min_length=1)
    generated_by: str | None = Field(default=None, min_length=1)
    generator_version: str | None = Field(default=None, min_length=1)
    retrieved_at: AwareDatetime | None = None
    recorded_at: AwareDatetime
    field_lineage: tuple[FieldLineage, ...] = ()

    @model_validator(mode="after")
    def _check_origin_requirements(self) -> Self:
        if self.data_origin is DataOrigin.SYNTHETIC:
            if self.generated_by is None or self.generator_version is None:
                raise ValueError("SYNTHETIC provenance needs generated_by and generator_version")
        elif self.source_reference is None:
            raise ValueError(f"{self.data_origin} provenance needs source_reference")
        fields = [entry.field for entry in self.field_lineage]
        if len(fields) != len(set(fields)):
            raise ValueError("field_lineage contains duplicate field entries")
        return self

    def lineage_for(self, field: str) -> FieldLineage | None:
        return next((entry for entry in self.field_lineage if entry.field == field), None)
