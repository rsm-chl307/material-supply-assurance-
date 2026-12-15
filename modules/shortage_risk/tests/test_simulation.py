from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

import numpy as np
import pytest

from domain_contracts.prediction import (
    QUANTILE_LEVELS,
    EtaPrediction,
    PredictionAvailability,
    PredictionTarget,
)
from domain_contracts.provenance import DataOrigin
from domain_contracts.shortage import ShortageForecast
from shortage_risk.cli import main
from shortage_risk.demand import DemandPlan
from shortage_risk.evaluation import evaluate, metrics, render_markdown
from shortage_risk.inputs import Inputs
from shortage_risk.positions import Position, SupplyLine, SupplyState
from shortage_risk.simulation import (
    ShortageConfig,
    band,
    sample_days,
    scenario_impact,
    simulate,
    usable,
)

PAIR = ("P01", "MAT-1")


@pytest.fixture(scope="module")
def template(inputs: Inputs) -> EtaPrediction:
    return next(p for p in inputs.predictions if usable(p, inputs.as_of))


def arriving(
    template: EtaPrediction, as_of: datetime, day: float, spread: float = 0.0
) -> EtaPrediction:
    base = datetime.combine(as_of.date(), datetime.min.time(), tzinfo=as_of.tzinfo)
    grid = tuple(base + timedelta(days=day + 0.5 + spread * (q - 0.5)) for q in QUANTILE_LEVELS)
    return template.model_copy(
        update={
            "quantiles": grid,
            "predicted_at": as_of,
            "p50": grid[10],
            "p80": grid[16],
            "p90": grid[18],
        }
    )


def run(
    template: EtaPrediction,
    *,
    stock: int,
    demand: dict[int, int],
    supply: list[tuple[int, float, float]],
    as_of: datetime | None = None,
    cfg: ShortageConfig | None = None,
    extra: dict[str, EtaPrediction] | None = None,
    extra_due: int = 5,
) -> ShortageForecast:
    as_of = as_of or template.predicted_at
    cfg = cfg or ShortageConfig(horizon_days=30, simulations=1000)
    positions = {PAIR: Position(*PAIR, "PCS", available=Decimal(stock))}
    lines, preds = [], dict(extra or {})
    for i, (qty, day, spread) in enumerate(supply):
        lines.append(SupplyLine(f"L{i}", SupplyState.IN_TRANSIT, *PAIR, Decimal(qty), as_of.date()))
        preds[f"L{i}"] = arriving(template, as_of, day, spread)
    if extra:
        due = as_of.date() + timedelta(days=extra_due)
        lines += [SupplyLine(k, SupplyState.ON_ORDER, *PAIR, Decimal(100), due) for k in extra]
    plan = DemandPlan(
        None, {PAIR: {as_of.date() + timedelta(days=d): Decimal(q) for d, q in demand.items()}}, ()
    )
    (out,) = simulate(
        positions, lines, preds, plan, {}, as_of, DataOrigin.SYNTHETIC, "test-input", cfg
    )
    return out


class TestDeterministicCases:
    def test_no_demand_no_risk(self, template: EtaPrediction) -> None:
        f = run(template, stock=0, demand={}, supply=[])
        assert f.shortage_probability == 0 and f.first_shortage_p50 is None

    def test_certain_shortage_dates_and_shortfall(self, template: EtaPrediction) -> None:
        f = run(template, stock=50, demand={3: 40, 5: 40}, supply=[])
        start = template.predicted_at.date()
        assert f.shortage_probability == 1.0
        assert f.first_shortage_p50 == start + timedelta(days=5)
        assert f.expected_max_shortfall == pytest.approx(30)
        assert f.expected_shortage_days == pytest.approx(26)  # day 5 .. day 30 inclusive
        assert f.risk_band == "CRITICAL"

    def test_supply_before_demand_prevents_shortage(self, template: EtaPrediction) -> None:
        assert (
            run(template, stock=0, demand={10: 100}, supply=[(100, 4, 0)]).shortage_probability == 0
        )

    def test_supply_after_demand_causes_shortage(self, template: EtaPrediction) -> None:
        f = run(template, stock=0, demand={10: 100}, supply=[(100, 15, 0)])
        assert f.shortage_probability == 1.0 and f.expected_shortage_days == pytest.approx(5)


class TestProbabilistic:
    def test_probability_matches_arrival_distribution(self, template: EtaPrediction) -> None:
        # arrival day uniform-ish around 10 +/- 5; demand on day 10 -> about half short
        f = run(
            template,
            stock=0,
            demand={10: 100},
            supply=[(100, 10, 10)],
            cfg=ShortageConfig(horizon_days=30, simulations=20000),
        )
        assert 0.35 < f.shortage_probability < 0.65

    def test_reproducible_and_seed_sensitive(self, template: EtaPrediction) -> None:
        kw = {"stock": 0, "demand": {10: 100}, "supply": [(100, 10, 10)]}
        a = run(template, **kw)  # type: ignore[arg-type]
        assert run(template, **kw) == a  # type: ignore[arg-type]
        b = run(template, cfg=ShortageConfig(horizon_days=30, simulations=1000, seed=7), **kw)  # type: ignore[arg-type]
        assert b.random_seed != a.random_seed

    def test_convergence(self, template: EtaPrediction) -> None:
        kw = {"stock": 0, "demand": {10: 100}, "supply": [(100, 10, 10)]}
        lo = run(template, cfg=ShortageConfig(horizon_days=30, simulations=2000), **kw)  # type: ignore[arg-type]
        hi = run(template, cfg=ShortageConfig(horizon_days=30, simulations=50000), **kw)  # type: ignore[arg-type]
        assert abs(lo.shortage_probability - hi.shortage_probability) < 0.04

    def test_sample_days_inverse_cdf(self, template: EtaPrediction) -> None:
        pred = arriving(template, template.predicted_at, 10, 10)
        days = sample_days(pred, template.predicted_at, np.array([0.01, 0.5, 0.99]))
        assert list(days) == sorted(days) and days[1] == 10


class TestUnknownSupply:
    def test_unusable_predictions_are_excluded_and_counted(self, template: EtaPrediction) -> None:
        t = template.predicted_at
        unknown = template.model_copy(
            update={
                "availability": PredictionAvailability.UNKNOWN,
                "quantiles": (),
                "p50": None,
                "p80": None,
                "p90": None,
            }
        )
        stale = arriving(template, t - timedelta(days=1), 2)
        physical = arriving(template, t, 2).model_copy(
            update={"target": PredictionTarget.PHYSICAL_ARRIVAL}
        )
        for bad in (unknown, stale, physical):
            assert not usable(bad, t)
        f = run(
            template,
            stock=0,
            demand={10: 100},
            supply=[],
            extra={"U1": unknown, "U2": stale, "U3": physical},
        )
        assert f.unknown_supply_lines == 3 and f.unknown_supply_qty == 300
        assert f.known_supply == 0 and f.shortage_probability == 1.0  # never assumed to arrive
        # optimistic bound: the 300 arrive on day 5, before the day-10 demand
        assert f.shortage_probability_optimistic == 0.0
        assert f.risk_band == "CRITICAL" and f.risk_band_optimistic == "LOW"
        assert f.optimistic_assumption.startswith("ASSUMPTION")

    def test_optimistic_bound_overdue_and_late(self, template: EtaPrediction) -> None:
        unknown = template.model_copy(update={"availability": PredictionAvailability.UNKNOWN})
        overdue = run(
            template, stock=0, demand={1: 100}, supply=[], extra={"U": unknown}, extra_due=-20
        )
        assert overdue.shortage_probability_optimistic == 0.0  # overdue -> day 1
        late = run(
            template, stock=0, demand={10: 100}, supply=[], extra={"U": unknown}, extra_due=12
        )
        start = template.predicted_at.date()
        assert late.shortage_probability_optimistic == 1.0
        assert late.first_shortage_p50_optimistic == start + timedelta(days=10)
        assert late.expected_max_shortfall_optimistic == pytest.approx(100)

    def test_optimistic_never_above_primary(self, template: EtaPrediction) -> None:
        unknown = template.model_copy(update={"availability": PredictionAvailability.UNKNOWN})
        for due in (-3, 4, 9, 15, 40):
            f = run(
                template,
                stock=20,
                demand={6: 60, 12: 60},
                supply=[(50, 8, 10)],
                extra={"U": unknown},
                extra_due=due,
            )
            assert f.shortage_probability_optimistic <= f.shortage_probability
            assert f.expected_max_shortfall_optimistic <= f.expected_max_shortfall + 1e-9

    def test_no_unknown_supply_bounds_coincide(self, template: EtaPrediction) -> None:
        f = run(template, stock=0, demand={10: 100}, supply=[(100, 10, 10)])
        assert f.shortage_probability_optimistic == f.shortage_probability


class TestBandsAndImpact:
    @pytest.mark.parametrize(
        ("p", "name"),
        [
            (0.0, "LOW"),
            (0.2, "LOW"),
            (0.21, "MEDIUM"),
            (0.5, "HIGH"),
            (0.71, "CRITICAL"),
            (1.0, "CRITICAL"),
        ],
    )
    def test_bands(self, p: float, name: str) -> None:
        assert band(p) == name

    def test_scenario_impact(self, template: EtaPrediction) -> None:
        base = run(template, stock=100, demand={5: 50}, supply=[])
        scn = run(template, stock=100, demand={5: 150}, supply=[])
        assert scenario_impact([base], [scn]) == {PAIR: 1.0}

    def test_config_validation(self) -> None:
        with pytest.raises(ValueError):
            ShortageConfig(horizon_days=0)
        with pytest.raises(ValueError):
            ShortageConfig(simulations=10)


class TestEndToEnd:
    def test_evaluation_report(self, built: tuple[Path, Path]) -> None:
        ev = evaluate([built], ShortageConfig(simulations=300), (1.0, 0.0))
        m = metrics(ev.outcomes)
        assert m["n"] == 2 * ev.runs[0]["pairs"]
        stressed = [r for r in ev.outcomes if r.stock_scale == 0.0]
        normal = [r for r in ev.outcomes if r.stock_scale == 1.0]
        assert sum(r.actual for r in stressed) >= sum(r.actual for r in normal)
        report = render_markdown(ev)
        assert "SYNTHETIC" in report and "Limitations" in report

    def test_cli_simulate(self, built: tuple[Path, Path], tmp_path: Path) -> None:
        ds, preds = built
        out = tmp_path / "s.jsonl"
        args = [
            "simulate",
            "--dataset",
            str(ds),
            "--predictions",
            str(preds),
            "--simulations",
            "200",
            "--out",
            str(out),
        ]
        assert main(args) == 0
        rows = [
            ShortageForecast.model_validate(json.loads(x)) for x in out.read_text().splitlines()
        ]
        assert rows and all(r.provenance.data_origin is DataOrigin.SYNTHETIC for r in rows)
        assert all(r.horizon_end > date(2000, 1, 1) for r in rows)
        assert main(args) == 1  # refuses to overwrite
