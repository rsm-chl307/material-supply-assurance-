"""End-to-end on a small SYNTHETIC dataset: synthetic_data -> msa-eta -> msa-shortage ->
msa-recommend. Checks contract validity, traceability, gating and determinism; the numbers say
nothing about real-world usefulness."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from action_recommendation.cli import main
from action_recommendation.evaluation import (
    evaluate,
    governance_violations,
    input_record_ids,
    realised_shortage_pairs,
)
from action_recommendation.inputs import load_inputs, load_jsonl
from action_recommendation.rules import BAND_ORDER, RuleConfig, generate
from conftest import E2E
from domain_contracts.risk import COMMERCIAL_ACTIONS, ActionRecommendation
from domain_contracts.shortage import RiskBand


def _args(e2e: E2E) -> list[str]:
    return [
        "--dataset",
        str(e2e.dataset),
        "--forecasts",
        str(e2e.forecasts),
        "--predictions",
        str(e2e.predictions),
    ]


def test_generate_cli_writes_valid_traceable_records(e2e: E2E, tmp_path: Path) -> None:
    out = tmp_path / "rec.jsonl"
    assert main(["generate", *_args(e2e), "--out", str(out)]) == 0
    recs = load_jsonl(out, ActionRecommendation)
    assert recs, "the stressed synthetic config is expected to produce at-risk pairs"
    inp = load_inputs(e2e.dataset, e2e.forecasts, e2e.predictions)
    known = input_record_ids(inp)
    forecasts = {(f.plant_id, f.material_id): f for f in inp.forecasts}
    for r in recs:
        assert r.target is not None
        f = forecasts[(r.target.plant_id, r.target.material_id)]
        assert BAND_ORDER[f.risk_band] >= BAND_ORDER[RiskBand.MEDIUM]
        assert r.evidence_ids[0] == f.forecast_id
        assert set(r.evidence_ids) <= known
        assert r.created_at == inp.as_of
        assert r.provenance.data_origin is inp.data_origin
        if r.action_type in COMMERCIAL_ACTIONS:
            assert r.requires_human_approval and r.status.value == "PENDING_APPROVAL"
    assert governance_violations(recs) == []
    assert sorted(r.priority or 0 for r in recs) == list(range(1, len(recs) + 1))
    # same inputs -> byte-identical output
    again = tmp_path / "rec2.jsonl"
    assert main(["generate", *_args(e2e), "--out", str(again)]) == 0
    assert out.read_bytes() == again.read_bytes()


def test_generate_refuses_to_overwrite(e2e: E2E, tmp_path: Path) -> None:
    out = tmp_path / "rec.jsonl"
    out.write_text("keep\n", encoding="utf-8")
    assert main(["generate", *_args(e2e), "--out", str(out)]) == 1
    assert out.read_text(encoding="utf-8") == "keep\n"
    assert main(["generate", *_args(e2e), "--out", str(out), "--overwrite"]) == 0


def test_generate_refuses_on_input_problems(e2e: E2E, tmp_path: Path) -> None:
    # a prediction file with every record duplicated is an integrity problem
    dup = tmp_path / "dup.jsonl"
    text = e2e.predictions.read_text(encoding="utf-8")
    dup.write_text(text + text, encoding="utf-8")
    args = ["generate", "--dataset", str(e2e.dataset), "--forecasts", str(e2e.forecasts)]
    out = tmp_path / "rec.jsonl"
    assert main([*args, "--predictions", str(dup), "--out", str(out)]) == 3
    assert not out.exists()
    assert main([*args, "--predictions", str(dup), "--out", str(out), "--allow-problems"]) == 0


def test_min_band_low_recommends_more_pairs(e2e: E2E) -> None:
    inp = load_inputs(e2e.dataset, e2e.forecasts, e2e.predictions)
    default = generate(inp)
    wide = generate(inp, RuleConfig(min_band=RiskBand.LOW))
    assert wide.pairs_at_risk == wide.pairs_considered >= default.pairs_at_risk
    assert len(wide.recommendations) >= len(default.recommendations)


def test_evaluate_cli_writes_labelled_report(e2e: E2E, tmp_path: Path) -> None:
    report, js = tmp_path / "report.md", tmp_path / "metrics.json"
    assert main(["evaluate", *_args(e2e), "--report", str(report), "--json", str(js)]) == 0
    text = report.read_text(encoding="utf-8")
    assert "Dataset type: SYNTHETIC" in text and "not** evidence of real-world" in text
    assert "Limitations" in text and "illustrative placeholder" in text
    metrics = json.loads(js.read_text(encoding="utf-8"))["metrics"]
    assert metrics["governance_violations"] == []
    assert metrics["unresolved_evidence_ids"] == []
    assert metrics["pairs"] > 0 and metrics["recommendations"] > 0
    assert 0 <= metrics["share_commercial"] <= 1


def test_realised_truth_and_recall_are_consistent(e2e: E2E) -> None:
    inp = load_inputs(e2e.dataset, e2e.forecasts, e2e.predictions)
    realised = realised_shortage_pairs(e2e.dataset, inp.forecasts)
    horizon = {(f.plant_id, f.material_id): f for f in inp.forecasts}
    for pair, first in realised.items():
        f = horizon[pair]
        assert f.as_of.date() < first <= f.horizon_end
    cfg = RuleConfig()
    ev = evaluate(e2e.dataset, inp, generate(inp, cfg), cfg)
    m = ev.metrics
    assert m["truth_positive_pairs"] == len(realised)
    if realised:
        assert m["recall_any_recommendation"] <= m["recall_band_filter"]
    assert ev.dataset["data_origin"] == "SYNTHETIC"


@pytest.mark.parametrize("command", ["generate", "evaluate"])
def test_cli_rejects_unknown_band(e2e: E2E, command: str, tmp_path: Path) -> None:
    out = (
        ["--out", str(tmp_path / "x")]
        if command == "generate"
        else ["--report", str(tmp_path / "x")]
    )
    with pytest.raises(SystemExit):
        main([command, *_args(e2e), "--min-band", "SEVERE", *out])
