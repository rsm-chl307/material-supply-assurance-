"""Configuration, defect catalogue and presets for synthetic SPEC / COA documents.

Volumes are exact: every defect type appears exactly ``defect_counts[type]`` times, document
formats are split by an exact count (``round(share * n)``) and the number of PDFs forced onto
several pages is exact. Generation fails closed when a configuration cannot be satisfied.
"""

from __future__ import annotations

import hashlib
import json
import tomllib
from datetime import date
from enum import StrEnum
from pathlib import Path
from typing import Annotated, Self

from pydantic import BaseModel, ConfigDict, Field, model_validator

Rate = Annotated[float, Field(ge=0, le=1)]


class DefectType(StrEnum):
    """Brief §6. A clean row is the absence of a defect."""

    BOUNDARY_VALUE = "BOUNDARY_VALUE"
    OUT_OF_SPEC_LOW = "OUT_OF_SPEC_LOW"
    OUT_OF_SPEC_HIGH = "OUT_OF_SPEC_HIGH"
    MISSING_PARAMETER = "MISSING_PARAMETER"
    EMPTY_RESULT = "EMPTY_RESULT"
    ALT_UNIT = "ALT_UNIT"
    WRONG_DIMENSION_UNIT = "WRONG_DIMENSION_UNIT"
    UNKNOWN_UNIT = "UNKNOWN_UNIT"
    MISSING_UNIT = "MISSING_UNIT"
    TYPICAL_REPORTED = "TYPICAL_REPORTED"
    DECIMAL_COMMA = "DECIMAL_COMMA"
    CENSORED_WITHIN = "CENSORED_WITHIN"
    CENSORED_STRADDLE = "CENSORED_STRADDLE"
    CATEGORICAL_MISMATCH = "CATEGORICAL_MISMATCH"
    SUPPLIER_JUDGEMENT_WRONG = "SUPPLIER_JUDGEMENT_WRONG"
    MULTI_SAMPLE_ONE_FAIL = "MULTI_SAMPLE_ONE_FAIL"


class DocFormat(StrEnum):
    PDF = "pdf"
    XLSX = "xlsx"


class DocType(StrEnum):
    SPEC = "SPEC"
    COA = "COA"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


def _counts(n: int) -> dict[DefectType, int]:
    return dict.fromkeys(DefectType, n)


class DocumentConfig(_Strict):
    name: str = Field(default="custom", pattern=r"^[a-z0-9][a-z0-9_-]*$")
    seed: int = Field(ge=0)
    materials_per_family: int = Field(ge=1, le=200)
    suppliers_per_family: int = Field(ge=1, le=200)
    coas_per_material: int = Field(ge=1, le=5000)
    defect_counts: dict[DefectType, Annotated[int, Field(ge=0, le=100_000)]]
    max_defects_per_coa: int = Field(default=2, ge=1, le=5)
    min_clean_coas: int = Field(default=0, ge=0)
    spec_pdf_share: Rate = 0.5
    coa_pdf_share: Rate = 0.5
    multipage_pdf_count: int = Field(default=0, ge=0)  # PDFs forced onto 2-3 pages
    multi_sample_share: Rate = 0.15  # COAs that report several samples per parameter
    max_samples: int = Field(default=4, ge=2, le=10)
    inline_unit_share: Rate = 0.15  # clean rows with the unit written inline in the value cell
    judgement_column_share: Rate = 0.6
    standard_column_share: Rate = 0.5
    method_column_share: Rate = 0.5
    rows_per_page: int = Field(default=28, ge=4, le=34)
    base_date: date = date(2026, 1, 5)
    horizon_days: int = Field(default=365, ge=1, le=3650)

    @model_validator(mode="after")
    def _check(self) -> Self:
        missing = sorted(set(DefectType) - set(self.defect_counts))
        if missing:
            raise ValueError(f"defect_counts must list every defect type; missing {missing}")
        n_coas = self.n_coas
        if self.min_clean_coas > n_coas:
            raise ValueError("min_clean_coas exceeds the number of COAs")
        capacity = (n_coas - self.min_clean_coas) * self.max_defects_per_coa
        if self.total_defects > capacity:
            raise ValueError(
                f"{self.total_defects} defects exceed capacity {capacity} "
                "((COAs - min_clean_coas) * max_defects_per_coa)"
            )
        return self

    @property
    def n_coas(self) -> int:
        return 5 * self.materials_per_family * self.coas_per_material

    @property
    def total_defects(self) -> int:
        return sum(self.defect_counts.values())

    def canonical_json(self) -> str:
        return json.dumps(self.model_dump(mode="json"), sort_keys=True, separators=(",", ":"))

    def sha256(self) -> str:
        return hashlib.sha256(self.canonical_json().encode("utf-8")).hexdigest()

    @classmethod
    def from_toml(cls, path: Path) -> DocumentConfig:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        preset = data.pop("preset", None)
        base = PRESETS[preset].model_dump() if preset else {}
        if "defect_counts" in data and "defect_counts" in base:
            data["defect_counts"] = {**base["defect_counts"], **data["defect_counts"]}
        base.update(data)
        return cls.model_validate(base)


PRESETS: dict[str, DocumentConfig] = {
    # Unit / CI tests: 80 COAs, 5 of every defect type.
    "small": DocumentConfig(
        name="small",
        seed=20261215,
        materials_per_family=1,
        suppliers_per_family=2,
        coas_per_material=16,
        defect_counts=_counts(5),
        min_clean_coas=10,
        multipage_pdf_count=4,
    ),
    # Default: parser benchmark (360 COAs, 12 of every defect type).
    "standard": DocumentConfig(
        name="standard",
        seed=20261215,
        materials_per_family=3,
        suppliers_per_family=4,
        coas_per_material=24,
        defect_counts=_counts(12),
        min_clean_coas=60,
        multipage_pdf_count=12,
    ),
    # Volume run (5,000 COAs).
    "enterprise": DocumentConfig(
        name="enterprise",
        seed=20261215,
        materials_per_family=10,
        suppliers_per_family=8,
        coas_per_material=100,
        defect_counts=_counts(150),
        min_clean_coas=1000,
        multipage_pdf_count=150,
    ),
}
DEFAULT_PRESET = "standard"
