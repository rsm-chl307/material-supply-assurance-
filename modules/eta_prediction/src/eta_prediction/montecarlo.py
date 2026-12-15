"""Monte Carlo ETA (PROJECT_SCOPE.md §6.4-§6.5).

Remaining stage durations are sampled independently (no invented correlation) and summed.
Completed stages are fixed and never resampled; the stage in progress is sampled conditional on
its elapsed time. Physical Arrival and Available-to-Use are produced as separate predictions.
Every random stream is derived from (seed, item, input version), so results are reproducible
and independent of item order.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, time, timedelta

import numpy as np

from domain_contracts.logistics import EtaStage
from domain_contracts.prediction import (
    QUANTILE_LEVELS,
    BorrowingLevel,
    EtaPrediction,
    PredictionAvailability,
    PredictionTarget,
)
from domain_contracts.provenance import Provenance
from eta_prediction import MODULE_NAME, __version__
from eta_prediction.estimators import ESTIMATORS, FloatArray
from eta_prediction.history import STAGES, ItemKind, OpenItem, Snapshot
from eta_prediction.model import StageModel

_LEVELS = np.asarray(QUANTILE_LEVELS)


@dataclass(frozen=True, slots=True)
class McConfig:
    seed: int = 20261215
    simulations: int = 2000
    estimator: str = "empirical"

    def __post_init__(self) -> None:
        if self.simulations < 100:
            raise ValueError("simulations must be >= 100")
        if self.estimator not in ESTIMATORS:
            raise ValueError(f"unknown estimator {self.estimator}")

    @property
    def version(self) -> str:
        blob = json.dumps(asdict(self), sort_keys=True).encode()
        return hashlib.sha256(blob).hexdigest()[:12]

    @property
    def model_version(self) -> str:
        return f"eta-stage-mc-{self.estimator}-{__version__}"


@dataclass(frozen=True, slots=True)
class ItemForecast:
    item: OpenItem
    physical: EtaPrediction | None  # None when physical arrival already happened
    available: EtaPrediction


def item_seed(cfg: McConfig, item_id: str, input_version: str) -> int:
    digest = hashlib.sha256(f"{cfg.seed}|{item_id}|{input_version}".encode()).digest()
    return int.from_bytes(digest[:8], "big") >> 1  # non-negative int64


def _days(delta: timedelta) -> float:
    return delta.total_seconds() / 86400


def _at(t: datetime, days: float) -> datetime:
    return t + timedelta(minutes=round(days * 1440))


class _Unknown(Exception):
    pass


def fit_model(snapshot: Snapshot, cfg: McConfig) -> StageModel:
    return StageModel.fit(ESTIMATORS[cfg.estimator], snapshot.stages, snapshot.quality)


def predict(snapshot: Snapshot, model: StageModel, cfg: McConfig) -> list[ItemForecast]:
    prov = Provenance(
        data_origin=snapshot.evidence_origin,
        source_reference=f"eta-snapshot:{snapshot.input_version}",
        generated_by=MODULE_NAME,
        generator_version=__version__,
        recorded_at=snapshot.as_of,
    )
    return [_predict_item(snapshot, model, cfg, prov, item) for item in snapshot.items]


def _predict_item(
    snapshot: Snapshot, model: StageModel, cfg: McConfig, prov: Provenance, item: OpenItem
) -> ItemForecast:
    t = snapshot.as_of
    seed = item_seed(cfg, item.item_id, snapshot.input_version)
    rng = np.random.default_rng(seed)
    n = cfg.simulations
    completed = tuple(s for s in STAGES if s in item.stage_ends)
    base = dict(
        po_line_id=item.item_id if item.kind is ItemKind.PO_LINE else None,
        shipment_line_id=item.item_id if item.kind is ItemKind.SHIPMENT_LINE else None,
        predicted_at=t,
        evidence_origin=snapshot.evidence_origin,
        completed_stages=completed,
        model_version=cfg.model_version,
        config_version=cfg.version,
        input_version=snapshot.input_version,
        provenance=prov,
    )
    stamp = t.strftime("%Y%m%d%H%M")

    def unknown(
        target: PredictionTarget, reason: str, levels: dict[EtaStage, BorrowingLevel]
    ) -> EtaPrediction:
        return EtaPrediction(
            prediction_id=f"ETA-{target.value[:2]}-{item.item_id}-{stamp}",
            target=target,
            availability=PredictionAvailability.UNKNOWN,
            unknown_reason=reason,
            borrowing_levels=levels,
            **base,
        )

    def emit(
        target: PredictionTarget,
        samples: FloatArray,
        levels: dict[EtaStage, BorrowingLevel],
        quality: BorrowingLevel | None,
    ) -> EtaPrediction:
        q = np.quantile(samples, _LEVELS)
        grid = tuple(_at(t, float(v)) for v in q)
        grid = tuple(max(grid[: i + 1]) for i in range(len(grid)))  # guard rounding
        by = dict(zip(QUANTILE_LEVELS, grid, strict=True))
        prob = None
        if item.required_date is not None:
            due = datetime.combine(item.required_date + timedelta(days=1), time(0, 0), tzinfo=UTC)
            prob = float(np.mean(samples <= _days(due - t)))
        return EtaPrediction(
            prediction_id=f"ETA-{target.value[:2]}-{item.item_id}-{stamp}",
            target=target,
            availability=PredictionAvailability.AVAILABLE,
            p50=by[0.50],
            p80=by[0.80],
            p90=by[0.90],
            quantiles=grid,
            required_date=item.required_date if prob is not None else None,
            prob_by_required_date=prob,
            borrowing_levels=levels,
            quality_borrowing_level=quality,
            random_seed=seed,
            simulation_count=n,
            **base,
        )

    # Logistics: remaining stages only.
    levels: dict[EtaStage, BorrowingLevel] = {}
    logistics = np.zeros(n)
    reason: str | None = None
    for stage in STAGES:
        if stage in item.stage_ends:
            continue
        start = item.stage_starts.get(stage)
        elapsed = max(0.0, _days(t - start)) if start is not None else 0.0
        res = model.resolve_stage(stage, item.lane, elapsed)
        if res is None:
            reason = (
                f"no defensible basis for {stage.value} "
                f"(elapsed {elapsed:.1f} d; no level with enough observations)"
            )
            break
        levels[stage] = res.level
        logistics += np.maximum(res.sampler(rng, n) - elapsed, 0.0)

    physical: EtaPrediction | None
    if reason is not None:
        physical = unknown(PredictionTarget.PHYSICAL_ARRIVAL, reason, levels)
        return ItemForecast(
            item, physical, unknown(PredictionTarget.AVAILABLE_TO_USE, reason, levels)
        )
    physical = (
        None
        if item.arrived_at is not None
        else emit(PredictionTarget.PHYSICAL_ARRIVAL, logistics, levels, None)
    )

    q_elapsed = max(0.0, _days(t - item.arrived_at)) if item.arrived_at is not None else 0.0
    family = item.lane.family
    qres = model.resolve_quality(item.lane.plant_id, item.material_id, family, q_elapsed)
    if qres is None:
        return ItemForecast(
            item,
            physical,
            unknown(
                PredictionTarget.AVAILABLE_TO_USE,
                f"no defensible basis for receipt-to-release (elapsed {q_elapsed:.1f} d)",
                levels,
            ),
        )
    quality = np.maximum(qres.sampler(rng, n) - q_elapsed, 0.0)
    available = emit(PredictionTarget.AVAILABLE_TO_USE, logistics + quality, levels, qres.level)
    return ItemForecast(item, physical, available)
