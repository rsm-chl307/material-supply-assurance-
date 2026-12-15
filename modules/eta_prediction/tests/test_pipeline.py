"""Snapshot censoring, Monte Carlo properties, evaluation and CLI on a synthetic dataset."""

from __future__ import annotations

import json
from dataclasses import replace
from datetime import timedelta
from pathlib import Path

import numpy as np
import pytest

from domain_contracts.prediction import (
    BorrowingLevel,
    EtaPrediction,
    PredictionAvailability,
    PredictionTarget,
)
from domain_contracts.provenance import DataOrigin
from eta_prediction.cli import main
from eta_prediction.evaluation import EvalConfig, render_markdown, run, summarize
from eta_prediction.history import ItemKind, Snapshot, _Dataset, build_snapshot, targets
from eta_prediction.model import StageModel
from eta_prediction.montecarlo import ItemForecast, McConfig, fit_model, predict


class TestSnapshot:
    def test_no_information_after_as_of(self, snapshot: Snapshot) -> None:
        t = snapshot.as_of
        for o in snapshot.stages:
            assert o.start <= t
            end = o.start + timedelta(days=o.duration_days)
            assert end <= t + timedelta(seconds=1)
            if not o.complete:  # right-censored exactly at as_of
                assert abs((end - t).total_seconds()) < 1
        for q in snapshot.quality:
            assert q.arrived_at <= t

    def test_censored_observations_retained(self, snapshot: Snapshot) -> None:
        assert any(not o.complete for o in snapshot.stages)
        assert any(not q.complete for q in snapshot.quality)

    def test_open_items_both_kinds(self, snapshot: Snapshot) -> None:
        kinds = {i.kind for i in snapshot.items}
        assert kinds == {ItemKind.SHIPMENT_LINE, ItemKind.PO_LINE}

    def test_later_cutoff_rejected(self, dataset: _Dataset) -> None:
        with pytest.raises(ValueError):
            build_snapshot(dataset, dataset.observed_until + timedelta(days=1))

    def test_excluded_supplier_history_removed_items_kept(
        self, dataset: _Dataset, snapshot: Snapshot
    ) -> None:
        sup = snapshot.items[0].lane.supplier_id
        snap = build_snapshot(dataset, exclude_suppliers=frozenset({sup}))
        assert all(o.lane.supplier_id != sup for o in snap.stages)
        assert any(i.lane.supplier_id == sup for i in snap.items)

    def test_targets_are_after_as_of(self, dataset: _Dataset, snapshot: Snapshot) -> None:
        truth = targets(dataset, snapshot)
        assert truth
        for item in snapshot.items:
            if item.item_id in truth:
                pa, au = truth[item.item_id]
                assert au is None or au > snapshot.as_of
                if item.arrived_at is None:
                    assert pa > snapshot.as_of


@pytest.fixture(scope="module")
def forecasts(snapshot: Snapshot) -> list[ItemForecast]:
    cfg = McConfig()
    return predict(snapshot, fit_model(snapshot, cfg), cfg)


class TestMonteCarlo:
    def test_reproducible(self, snapshot: Snapshot, forecasts: list[ItemForecast]) -> None:
        cfg = McConfig()
        again = predict(snapshot, fit_model(snapshot, cfg), cfg)
        assert [f.available for f in again] == [f.available for f in forecasts]

    def test_order_independent(self, snapshot: Snapshot, forecasts: list[ItemForecast]) -> None:
        cfg = McConfig()
        rev = replace(snapshot, items=list(reversed(snapshot.items)))
        by_id = {f.item.item_id: f.available for f in predict(rev, fit_model(rev, cfg), cfg)}
        assert all(by_id[f.item.item_id] == f.available for f in forecasts)

    def test_available_after_physical(self, forecasts: list[ItemForecast]) -> None:
        checked = 0
        for f in forecasts:
            pa, au = f.physical, f.available
            if pa is None or pa.p50 is None or au.p50 is None:
                continue
            assert au.quantiles and pa.quantiles
            assert all(a >= p for a, p in zip(au.quantiles, pa.quantiles, strict=True))
            checked += 1
        assert checked > 10

    def test_completed_stages_not_resampled(self, forecasts: list[ItemForecast]) -> None:
        for f in forecasts:
            pred = f.available
            assert set(pred.completed_stages) == set(f.item.stage_ends)
            assert not set(pred.borrowing_levels) & set(pred.completed_stages)

    def test_arrived_items_have_no_physical_prediction(self, forecasts: list[ItemForecast]) -> None:
        arrived = [f for f in forecasts if f.item.arrived_at is not None]
        assert arrived and all(f.physical is None for f in arrived)
        assert all(
            f.available.quality_borrowing_level is not None
            for f in arrived
            if f.available.availability is PredictionAvailability.AVAILABLE
        )

    def test_versions_and_provenance(
        self, snapshot: Snapshot, forecasts: list[ItemForecast]
    ) -> None:
        for f in forecasts:
            p = f.available
            assert p.input_version == snapshot.input_version
            assert p.evidence_origin is DataOrigin.SYNTHETIC
            assert p.provenance.generated_by == "msa-eta-prediction"
            if p.availability is PredictionAvailability.AVAILABLE:
                assert p.random_seed is not None and p.simulation_count == 2000

    def test_unknown_without_basis(self, snapshot: Snapshot) -> None:
        cfg = McConfig()
        empty = StageModel.fit(fit_model(snapshot, cfg).estimator, [], [])
        out = predict(snapshot, empty, cfg)
        assert all(f.available.availability is PredictionAvailability.UNKNOWN for f in out)
        assert all(f.available.p50 is None and not f.available.quantiles for f in out)

    def test_convergence(self, snapshot: Snapshot) -> None:
        def p80s(n: int) -> np.ndarray:
            cfg = McConfig(simulations=n)
            out = predict(snapshot, fit_model(snapshot, cfg), cfg)
            return np.array(
                [
                    (f.available.p80 - snapshot.as_of).total_seconds() / 86400
                    for f in out
                    if f.available.p80 is not None
                ]
            )

        a, b = p80s(2000), p80s(20000)
        assert a.size == b.size and a.size > 10
        assert float(np.median(np.abs(a - b))) < 0.5

    def test_records_validate_as_contract(self, forecasts: list[ItemForecast]) -> None:
        for f in forecasts[:50]:
            data = f.available.model_dump_json()
            assert EtaPrediction.model_validate_json(data) == f.available


class TestEvaluation:
    def test_run_and_report(self, dataset_dir: Path, dataset: _Dataset) -> None:
        end = dataset.observed_until
        cfg = EvalConfig(cutoffs=(end - timedelta(days=30), end), simulations=500)
        result = run(dataset_dir, cfg)
        targets_seen = {r.target for r in result.rows}
        assert targets_seen == {t.value for t in PredictionTarget}
        unseen = [r for r in result.rows if r.scope == "unseen_supplier"]
        assert unseen
        assert all(r.mfg_level != BorrowingLevel.SUPPLIER_ROUTE.value for r in unseen)
        m = summarize([r for r in result.rows if r.scope == "all"])
        assert m["mae_p50"] is not None and 0 <= m["p80_coverage"] <= 1
        report = render_markdown(result)
        assert "SYNTHETIC" in report and "Limitations" in report and "not** real-world" in report


class TestCli:
    def test_predict_writes_contract_records(self, dataset_dir: Path, tmp_path: Path) -> None:
        out = tmp_path / "pred.jsonl"
        assert (
            main(
                [
                    "predict",
                    "--dataset",
                    str(dataset_dir),
                    "--simulations",
                    "300",
                    "--out",
                    str(out),
                ]
            )
            == 0
        )
        rows = [
            EtaPrediction.model_validate(json.loads(line)) for line in out.read_text().splitlines()
        ]
        assert rows
        assert main(["predict", "--dataset", str(dataset_dir), "--out", str(out)]) == 1
