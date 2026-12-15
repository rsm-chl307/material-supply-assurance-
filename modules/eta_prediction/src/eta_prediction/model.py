"""Stage models with hierarchical data borrowing (PROJECT_SCOPE.md §6.3).

For every stage the model tries borrowing levels in order and records which level produced the
estimate. Borrowed data is never presented as supplier-specific.

Keys per level:

- SUPPLIER_ROUTE: logistics = supplier + POL + POD + mode; manufacturing = supplier + family;
  quality (receipt -> release) = plant + material.
- ROUTE_MODE: logistics = POL + POD + mode (other suppliers); manufacturing = family + origin
  country; quality = plant + family.
- SIMILAR_ROUTE: origin-side stages = origin country + mode; destination-side stages = POD +
  mode; manufacturing = family; quality = family.
- PROXY_OR_SYNTHETIC: a configured, labelled prior only (none by default).

If no level yields a defensible basis the stage is UNKNOWN and so is the prediction.
"""

from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

import numpy as np

from domain_contracts.logistics import EtaStage
from domain_contracts.master import MaterialFamily
from domain_contracts.prediction import BorrowingLevel
from eta_prediction.estimators import Estimator, FloatArray, Pool, Sampler
from eta_prediction.history import Lane, QualityObservation, StageObservation

Key = tuple[str, ...]
LEVELS: tuple[BorrowingLevel, ...] = (
    BorrowingLevel.SUPPLIER_ROUTE,
    BorrowingLevel.ROUTE_MODE,
    BorrowingLevel.SIMILAR_ROUTE,
)
_ORIGIN_SIDE = {EtaStage.ORIGIN_INLAND, EtaStage.EXPORT_CUSTOMS, EtaStage.MAIN_CARRIAGE}


def stage_keys(stage: EtaStage, lane: Lane) -> list[tuple[BorrowingLevel, Key | None]]:
    """Grouping key per level; None when the lane lacks the needed attribute."""
    fam = lane.family.value
    if stage is EtaStage.SUPPLIER_MANUFACTURING:
        return [
            (BorrowingLevel.SUPPLIER_ROUTE, (lane.supplier_id, fam)),
            (BorrowingLevel.ROUTE_MODE, (fam, lane.origin_country)),
            (BorrowingLevel.SIMILAR_ROUTE, (fam,)),
        ]
    mode = lane.mode.value if lane.mode else None
    full: Key | None = None
    rmode: Key | None = None
    if lane.pol is not None and lane.pod is not None and mode is not None:
        rmode = (lane.pol, lane.pod, mode)
        full = (lane.supplier_id, *rmode)
    if stage in _ORIGIN_SIDE:
        similar = None if mode is None else (lane.origin_country, mode)
    else:
        similar = None if mode is None or lane.pod is None else (lane.pod, mode)
    return [
        (BorrowingLevel.SUPPLIER_ROUTE, full),
        (BorrowingLevel.ROUTE_MODE, rmode),
        (BorrowingLevel.SIMILAR_ROUTE, similar),
    ]


def quality_keys(
    plant_id: str, material_id: str, family: MaterialFamily
) -> list[tuple[BorrowingLevel, Key]]:
    return [
        (BorrowingLevel.SUPPLIER_ROUTE, (plant_id, material_id)),
        (BorrowingLevel.ROUTE_MODE, (plant_id, family.value)),
        (BorrowingLevel.SIMILAR_ROUTE, (family.value,)),
    ]


@dataclass(frozen=True, slots=True)
class TriangularPrior:
    """Optional level-4 prior. Must be labelled; using one makes the estimate PROXY/SYNTHETIC."""

    low: float
    mode: float
    high: float
    basis: str  # e.g. "ASSUMPTION: ..." or "PUBLIC_PROXY: <source>"

    def sampler(self, elapsed: float) -> Sampler | None:
        if elapsed >= self.high:
            return None
        lo = max(self.low, elapsed)
        md = min(max(self.mode, lo), self.high)

        def draw(rng: np.random.Generator, n: int) -> FloatArray:
            return rng.triangular(lo, md, self.high, size=n)

        return draw


@dataclass(frozen=True, slots=True)
class Resolution:
    sampler: Sampler
    level: BorrowingLevel
    pool_size: int


@dataclass(slots=True)
class StageModel:
    estimator: Estimator
    stage_priors: dict[EtaStage, TriangularPrior] = field(default_factory=dict)
    quality_prior: TriangularPrior | None = None
    _stage_pools: dict[tuple[EtaStage, BorrowingLevel, Key], Pool] = field(default_factory=dict)
    _quality_pools: dict[tuple[BorrowingLevel, Key], Pool] = field(default_factory=dict)

    @classmethod
    def fit(
        cls,
        estimator: Estimator,
        stages: list[StageObservation],
        quality: list[QualityObservation],
        stage_priors: dict[EtaStage, TriangularPrior] | None = None,
        quality_prior: TriangularPrior | None = None,
    ) -> StageModel:
        model = cls(estimator, dict(stage_priors or {}), quality_prior)
        raw: dict[tuple[EtaStage, BorrowingLevel, Key], tuple[list[float], list[bool]]]
        raw = defaultdict(lambda: ([], []))
        for o in stages:
            for level, key in stage_keys(o.stage, o.lane):
                if key is not None:
                    d, c = raw[(o.stage, level, key)]
                    d.append(o.duration_days)
                    c.append(o.complete)
        model._stage_pools = {k: Pool.of(*v) for k, v in raw.items()}
        qraw: dict[tuple[BorrowingLevel, Key], tuple[list[float], list[bool]]]
        qraw = defaultdict(lambda: ([], []))
        for q in quality:
            for level, key in quality_keys(q.plant_id, q.material_id, q.family):
                d, c = qraw[(level, key)]
                d.append(q.duration_days)
                c.append(q.complete)
        model._quality_pools = {k: Pool.of(*v) for k, v in qraw.items()}
        return model

    def resolve_stage(self, stage: EtaStage, lane: Lane, elapsed: float) -> Resolution | None:
        for level, key in stage_keys(stage, lane):
            if key is None:
                continue
            pool = self._stage_pools.get((stage, level, key))
            if pool is not None:
                sampler = self.estimator.sampler(pool, elapsed)
                if sampler is not None:
                    return Resolution(sampler, level, pool.n)
        prior = self.stage_priors.get(stage)
        if prior is not None:
            sampler = prior.sampler(elapsed)
            if sampler is not None:
                return Resolution(sampler, BorrowingLevel.PROXY_OR_SYNTHETIC, 0)
        return None

    def resolve_quality(
        self, plant_id: str, material_id: str, family: MaterialFamily, elapsed: float
    ) -> Resolution | None:
        for level, key in quality_keys(plant_id, material_id, family):
            pool = self._quality_pools.get((level, key))
            if pool is not None:
                sampler = self.estimator.sampler(pool, elapsed)
                if sampler is not None:
                    return Resolution(sampler, level, pool.n)
        if self.quality_prior is not None:
            sampler = self.quality_prior.sampler(elapsed)
            if sampler is not None:
                return Resolution(sampler, BorrowingLevel.PROXY_OR_SYNTHETIC, 0)
        return None
