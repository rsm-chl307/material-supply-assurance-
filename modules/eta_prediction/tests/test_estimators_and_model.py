from __future__ import annotations

import numpy as np
import pytest

from domain_contracts.logistics import EtaStage, TransportMode
from domain_contracts.master import MaterialFamily
from domain_contracts.prediction import BorrowingLevel
from eta_prediction.estimators import (
    EmpiricalEstimator,
    KaplanMeierEstimator,
    Pool,
    kaplan_meier,
)
from eta_prediction.history import Lane, StageObservation
from eta_prediction.model import StageModel, TriangularPrior, stage_keys

RNG = np.random.default_rng(1)


def pool(n: int, censored: int = 0, scale: float = 5.0) -> Pool:
    durations = list(np.linspace(1, scale, n))
    complete = [True] * (n - censored) + [False] * censored
    return Pool.of(durations, complete)


class TestKaplanMeier:
    def test_known_values(self) -> None:
        times, surv = kaplan_meier(
            np.array([1.0, 2.0, 3.0, 4.0]), np.array([True, True, False, True])
        )
        assert list(times) == [1.0, 2.0, 4.0]
        assert list(np.round(surv, 6)) == [0.75, 0.5, 0.0]

    def test_matches_empirical_without_censoring(self) -> None:
        p = pool(400)
        km = KaplanMeierEstimator().sampler(p, 0.0)
        em = EmpiricalEstimator().sampler(p, 0.0)
        assert km is not None and em is not None
        a = np.quantile(km(np.random.default_rng(2), 20000), [0.5, 0.8, 0.9])
        b = np.quantile(em(np.random.default_rng(2), 20000), [0.5, 0.8, 0.9])
        assert np.allclose(a, b, atol=0.1)

    def test_heavy_censoring_is_not_a_basis(self) -> None:
        assert KaplanMeierEstimator().sampler(pool(40, censored=30), 0.0) is None


class TestConditioning:
    @pytest.mark.parametrize("est", [EmpiricalEstimator(), KaplanMeierEstimator()])
    def test_samples_exceed_elapsed(self, est: EmpiricalEstimator | KaplanMeierEstimator) -> None:
        s = est.sampler(pool(200), 3.0)
        assert s is not None
        assert (s(RNG, 5000) > 3.0).all()

    def test_insufficient_data_returns_none(self) -> None:
        assert EmpiricalEstimator().sampler(pool(10), 0.0) is None
        assert EmpiricalEstimator().sampler(pool(200), 4.99) is None  # beyond history

    def test_baseline_ignores_censored(self) -> None:
        s = EmpiricalEstimator(min_samples=5).sampler(
            Pool.of([1.0] * 10 + [50.0] * 10, [True] * 10 + [False] * 10), 0.0
        )
        assert s is not None and set(s(RNG, 1000)) == {1.0}


LANE = Lane("SUP-A", MaterialFamily.SOLAR_GLASS, "CN", "P01", "CNSHA", "TWKHH", TransportMode.OCEAN)


def obs(supplier: str, n: int, stage: EtaStage = EtaStage.MAIN_CARRIAGE) -> list[StageObservation]:
    lane = Lane(supplier, LANE.family, "CN", "P01", "CNSHA", "TWKHH", TransportMode.OCEAN)
    import datetime as dt

    t0 = dt.datetime(2026, 1, 1, tzinfo=dt.UTC)
    return [StageObservation(f"{supplier}-{i}", stage, lane, t0, 3 + i % 5, True) for i in range(n)]


class TestBorrowing:
    def test_own_history_used_first(self) -> None:
        m = StageModel.fit(EmpiricalEstimator(), obs("SUP-A", 30) + obs("SUP-B", 30), [])
        res = m.resolve_stage(EtaStage.MAIN_CARRIAGE, LANE, 0.0)
        assert res is not None and res.level is BorrowingLevel.SUPPLIER_ROUTE

    def test_borrows_route_when_supplier_unseen(self) -> None:
        m = StageModel.fit(EmpiricalEstimator(), obs("SUP-B", 30), [])
        res = m.resolve_stage(EtaStage.MAIN_CARRIAGE, LANE, 0.0)
        assert res is not None and res.level is BorrowingLevel.ROUTE_MODE

    def test_no_basis_is_none_and_prior_is_labelled(self) -> None:
        m = StageModel.fit(EmpiricalEstimator(), [], [])
        assert m.resolve_stage(EtaStage.MAIN_CARRIAGE, LANE, 0.0) is None
        prior = TriangularPrior(2, 4, 8, "ASSUMPTION: test prior")
        m = StageModel.fit(
            EmpiricalEstimator(), [], [], stage_priors={EtaStage.MAIN_CARRIAGE: prior}
        )
        res = m.resolve_stage(EtaStage.MAIN_CARRIAGE, LANE, 0.0)
        assert res is not None and res.level is BorrowingLevel.PROXY_OR_SYNTHETIC

    def test_lane_without_route_skips_route_levels(self) -> None:
        lane = Lane("SUP-A", LANE.family, "CN", "P01", None, None, None)
        assert all(key is None for _, key in stage_keys(EtaStage.MAIN_CARRIAGE, lane))
        levels = [k for _, k in stage_keys(EtaStage.SUPPLIER_MANUFACTURING, lane)]
        assert all(k is not None for k in levels)  # manufacturing does not need a route
