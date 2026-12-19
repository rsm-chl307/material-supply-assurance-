"""P9-WP1 replay 2.0.0: fixed, versioned, coherent, independent of live LLM, fail-closed."""

from __future__ import annotations

import hashlib
import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
from synthetic_data.config import PRESETS, GeneratorConfig
from synthetic_data.world import build_world
from synthetic_data.writer import write_dataset

from conftest import make_client
from msa_backend import replay, replay_build
from msa_backend.replay import (
    ARTIFACT_PATH,
    ARTIFACT_SHA256,
    DECISION_STEP,
    ReplayIntegrityError,
    load_replay,
    render_artifact,
    validate_replay,
)
from msa_backend.replay_build import build_replay
from msa_backend.settings import Settings

BACKEND = Path(__file__).resolve().parents[1]
SEED = 20261218


def _generate(out: Path, **overrides: Any) -> Path:
    cfg = GeneratorConfig.model_validate({**PRESETS["small"].model_dump(), **overrides})
    write_dataset(build_world(cfg), out)
    return out


@pytest.fixture(scope="module")
def sources(tmp_path_factory: pytest.TempPathFactory) -> tuple[Path, Path]:
    """Regenerate both SYNTHETIC sources exactly as documented in stage 21."""
    root = tmp_path_factory.mktemp("replay-sources")
    decision = GeneratorConfig.from_toml(BACKEND / "replay" / "decision_source.toml")
    return (
        _generate(root / "timeline", seed=SEED),
        _generate(root / "decision", seed=decision.seed, as_of=decision.as_of),
    )


@pytest.fixture
def artifact() -> dict[str, Any]:
    return load_replay()


def _ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _copy(src: Path, dst: Path) -> Path:
    shutil.copytree(src, dst)
    return dst


# ----------------------------------------------------------------------------- serving


def test_replay_with_llm_kill_switch_on() -> None:
    client = make_client(Settings())
    assert client.get("/live-llm/probe").status_code == 503
    response = client.get("/demo/replay")
    assert response.status_code == 200
    data = response.json()
    assert data == load_replay()
    assert data["evidence_class"] == "SYNTHETIC"
    assert data["seed"] == SEED
    assert len(data["frames"]) == 8
    assert data["frames"][6]["kind"] == "PHYSICAL_ARRIVAL"
    assert data["frames"][7]["kind"] == "AVAILABLE_TO_USE"
    last = client.get("/demo/replay/8").json()
    assert last["frame"] == data["frames"][7]
    assert last["outcome"] == data["outcome"]
    assert client.get("/demo/replay/9").status_code == 404
    assert client.get("/demo/replay/0").status_code == 404
    page = client.get("/demo/replay/view/page")
    assert page.status_code == 200
    assert "No live LLM calls" in page.text
    assert "Available-to-Use" in page.text
    assert "innerHTML" not in page.text  # text-only DOM writes


def test_frame_endpoint_reveals_decision_panels_only_from_the_decision() -> None:
    client = make_client(Settings())
    before = client.get(f"/demo/replay/{DECISION_STEP - 1}").json()
    assert before["shortage_forecast"] is None and before["recommendations"] == []
    assert before["outcome"] is None
    at = client.get(f"/demo/replay/{DECISION_STEP}").json()
    assert at["shortage_forecast"]["risk_band"] in {"LOW", "MEDIUM", "HIGH", "CRITICAL"}
    assert at["recommendations"]
    assert at["frame"]["shortage_forecast_id"] == at["shortage_forecast"]["forecast_id"]


def test_tampered_artifact_fails_closed_on_every_route(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    tampered = tmp_path / "replay_artifact.json"
    data = json.loads(ARTIFACT_PATH.read_text())
    data["frames"][0]["eta"]["available_to_use"]["p50"] = "2026-03-13T19:22:00Z"
    tampered.write_bytes(render_artifact(data))
    monkeypatch.setattr(replay, "ARTIFACT_PATH", tampered)
    client = make_client(Settings())
    for path in ("/demo/replay", "/demo/replay/1"):
        response = client.get(path)
        assert response.status_code == 503
        assert response.json()["error"]["code"] == "replay_unavailable"
    monkeypatch.setattr(replay, "ARTIFACT_PATH", tmp_path / "missing.json")
    assert client.get("/demo/replay").status_code == 503


def test_pinned_hash_matches_committed_bytes() -> None:
    assert hashlib.sha256(ARTIFACT_PATH.read_bytes()).hexdigest() == ARTIFACT_SHA256
    with pytest.raises(ReplayIntegrityError, match="hash mismatch"):
        load_replay(expected_sha256="0" * 64)


# ------------------------------------------------------------------- panel coherence


def test_panels_share_entity_versions_and_evidence(artifact: dict[str, Any]) -> None:
    entity = artifact["entity"]
    line = entity["shipment_line_id"]
    point = artifact["decision_point"]
    forecast = point["shortage_forecast"]
    assert (forecast["plant_id"], forecast["material_id"]) == (
        entity["plant_id"],
        entity["material_id"],
    )
    assert forecast["as_of"] == point["at"] == artifact["frames"][DECISION_STEP - 1]["at"]
    available_id = point["eta"]["available_to_use"]["prediction_id"]
    line_recs = [r for r in point["recommendations"] if r["target"]["shipment_line_id"] == line]
    assert line_recs, "the replayed line should carry advice at the decision point"
    for rec in point["recommendations"]:
        assert forecast["forecast_id"] in rec["evidence_ids"]
        assert rec["provenance"]["data_origin"] == "SYNTHETIC"
    for rec in line_recs:
        assert available_id in rec["evidence_ids"]
    sources = artifact["sources"]
    assert sources["timeline"]["seed"] == sources["decision"]["seed"] == SEED
    assert sources["decision"]["as_of"].startswith("2026-03-01T17:41")


def test_physical_and_available_are_separate_and_censored(artifact: dict[str, Any]) -> None:
    frames = artifact["frames"]
    for frame in frames:
        eta = frame["eta"]
        at = _ts(frame["at"])
        for key, target in (
            ("physical_arrival", "PHYSICAL_ARRIVAL"),
            ("available_to_use", "AVAILABLE_TO_USE"),
        ):
            pred = eta[key]
            if pred is None:
                continue
            assert pred["target"] == target
            assert pred["predicted_at"] == frame["at"]
            # No look-ahead: every completed stage ended at or before the forecast time.
            assert len(pred["completed_stages"]) == min(frame["step"], 6)
            assert pred["availability"] == "AVAILABLE"
            assert at < _ts(pred["p50"]) <= _ts(pred["p80"]) <= _ts(pred["p90"])
    assert frames[6]["eta"]["physical_arrival"] is None
    assert frames[6]["eta"]["available_to_use"] is not None
    assert frames[7]["eta"]["available_to_use"] is None
    assert frames[7]["compliance"]["status"] == "QA_RELEASED"
    assert frames[0]["compliance"]["status"] == "AWAITING_RECEIPT"


@pytest.mark.parametrize(
    "mutate, message",
    [
        (lambda a: a["decision_point"]["eta"]["available_to_use"].update(p50=None), "decision"),
        (lambda a: a["entity"].update(material_id="MAT-GL-001"), "entity"),
        (lambda a: a["frames"][1].update(shortage_forecast_id="SHF-x"), "shortage reference"),
        (
            lambda a: a["decision_point"]["recommendations"][0].update(status="APPROVED"),
            "recommendation 0|advice",
        ),
        (lambda a: a["sources"]["decision"].update(seed=1), "seed"),
        (
            lambda a: a["frames"][0]["eta"]["available_to_use"].update(
                evidence_origin="REAL_OBSERVED"
            ),
            "evidence",
        ),
        (lambda a: a.update(evidence_class="REAL_OBSERVED"), "SYNTHETIC"),
        (lambda a: a["frames"].pop(), "eight frames"),
    ],
)
def test_cross_panel_inconsistency_is_rejected(
    artifact: dict[str, Any], mutate: Any, message: str
) -> None:
    mutate(artifact)
    with pytest.raises(ReplayIntegrityError, match=message):
        validate_replay(artifact)


def test_rehashed_inconsistent_artifact_still_fails(tmp_path: Path) -> None:
    data = json.loads(ARTIFACT_PATH.read_text())
    data["decision_point"]["shortage_forecast"]["plant_id"] = "P02"
    path = tmp_path / "a.json"
    body = render_artifact(data)
    path.write_bytes(body)
    with pytest.raises(ReplayIntegrityError, match="forecast entity"):
        load_replay(path, expected_sha256=hashlib.sha256(body).hexdigest())


def test_malformed_artifact_is_integrity_error(tmp_path: Path) -> None:
    path = tmp_path / "a.json"
    path.write_bytes(b"{}")
    with pytest.raises(ReplayIntegrityError):
        load_replay(path, expected_sha256=hashlib.sha256(b"{}").hexdigest())


# --------------------------------------------------------------- build and sources


def test_rebuild_from_regenerated_sources_is_byte_identical(sources: tuple[Path, Path]) -> None:
    timeline, decision = sources
    assert render_artifact(build_replay(timeline, decision)) == ARTIFACT_PATH.read_bytes()


def test_tampered_source_file_fails_closed(sources: tuple[Path, Path], tmp_path: Path) -> None:
    timeline = _copy(sources[0], tmp_path / "timeline")
    path = timeline / "truth" / "stage_timings.jsonl"
    path.write_text(path.read_text().replace("2026-03-01T17:41:00Z", "2026-03-01T17:42:00Z"))
    with pytest.raises(ReplayIntegrityError, match="hash mismatch"):
        build_replay(timeline, sources[1])


def test_unlisted_source_file_fails_closed(sources: tuple[Path, Path], tmp_path: Path) -> None:
    decision = _copy(sources[1], tmp_path / "decision")
    (decision / "observed" / "extra.jsonl").write_text("{}\n")
    with pytest.raises(ReplayIntegrityError, match="file list"):
        build_replay(sources[0], decision)


def test_decision_source_from_another_world_is_rejected(
    sources: tuple[Path, Path], tmp_path: Path
) -> None:
    other = _generate(
        tmp_path / "other", seed=SEED + 1, as_of=datetime.fromisoformat("2026-03-01T17:41:00+00:00")
    )
    with pytest.raises(ReplayIntegrityError, match="seed"):
        build_replay(sources[0], other)


def test_decision_source_at_wrong_time_is_rejected(
    sources: tuple[Path, Path], tmp_path: Path
) -> None:
    wrong = _generate(
        tmp_path / "wrong", seed=SEED, as_of=datetime.fromisoformat("2026-03-02T08:00:00+00:00")
    )
    with pytest.raises(ReplayIntegrityError, match="decision frame"):
        build_replay(sources[0], wrong)


def test_non_synthetic_source_is_rejected(sources: tuple[Path, Path], tmp_path: Path) -> None:
    timeline = _copy(sources[0], tmp_path / "timeline")
    manifest = json.loads((timeline / "manifest.json").read_text())
    manifest["data_origin"] = "REAL_OBSERVED"
    (timeline / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ReplayIntegrityError, match="SYNTHETIC"):
        build_replay(timeline, sources[1])


def test_cli_refuses_existing_output_and_verifies(tmp_path: Path) -> None:
    existing = tmp_path / "out.json"
    existing.write_text("keep")
    code = replay_build.main(
        ["build", "--timeline-source", "x", "--decision-source", "y", "--out", str(existing)]
    )
    assert code == 1 and existing.read_text() == "keep"
    assert replay_build.main(["verify"]) == 0


def test_serving_module_does_not_import_computation_modules() -> None:
    source = Path(replay.__file__).read_text()
    for module in ("eta_prediction", "shortage_risk", "action_recommendation", "synthetic_data"):
        assert f"import {module}" not in source and f"from {module}" not in source
