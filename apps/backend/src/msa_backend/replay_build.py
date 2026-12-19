"""Offline builder for the versioned SYNTHETIC replay (P9-WP1); not used when serving.

Artifact 2.0.0 replays one shipment line's eight-frame lifecycle and, beside it, coherent
panels computed by the existing deterministic modules:

* ETA: Physical Arrival and Available-to-Use P50/P80/P90 re-forecast at every frame time by
  ``eta_prediction`` from the timeline source, censored at that frame (no look-ahead).
* Decision point (frame ``DECISION_STEP``): a second generator output of the *same* synthetic
  world (identical seed, config and truth hashes; only ``as_of`` differs) supplies the observed
  state at that moment. The frame's ETA records feed ``shortage_risk`` and the resulting
  forecast feeds ``action_recommendation``, so all panels share entity IDs and evidence IDs.
* Compliance: the incoming-quality gate known at each frame (specification version in force,
  receipt, IQC and QA release records). No SPEC/COA document is linked to this lot.

Building is an explicit offline step (``python -m msa_backend.replay_build build``). Serving loads
the committed artifact, checks its pinned SHA-256 and cross-panel consistency, and fails
closed on any mismatch.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from collections import Counter
from datetime import datetime
from pathlib import Path
from typing import Any, cast

from action_recommendation import __version__ as recommendation_version
from action_recommendation.inputs import load_inputs
from action_recommendation.rules import RuleConfig, generate
from eta_prediction import __version__ as eta_version
from eta_prediction.history import build_snapshot, open_dataset
from eta_prediction.montecarlo import McConfig, fit_model, predict
from pydantic import BaseModel
from shortage_risk import __version__ as shortage_version
from shortage_risk.demand import build_demand
from shortage_risk.evaluation import forecasts_to_jsonl
from shortage_risk.inputs import load_dataset
from shortage_risk.positions import SupplyState, build_positions
from shortage_risk.simulation import ShortageConfig, simulate, usable

from domain_contracts import SCHEMA_VERSION as DOMAIN_SCHEMA_VERSION
from domain_contracts.master import MaterialSpecification, SpecificationVersion
from domain_contracts.prediction import EtaPrediction, PredictionTarget
from domain_contracts.receiving import IqcInspection, QaRelease, ReceiptLine
from msa_backend.replay import (
    ARTIFACT_SHA256,
    ARTIFACT_VERSION,
    DECISION_STEP,
    EVIDENCE_CLASS,
    FRAME_KINDS,
    GENERATOR,
    STAGES,
    ReplayIntegrityError,
    load_replay,
    parse_ts,
    render_artifact,
    require,
    sha256_hex,
    validate_replay,
)

REPLAY_SHIPMENT_LINE_ID = "S-PO-P01-AF-0007-1-L1"
ETA_CONFIG = McConfig()  # module defaults: seed 20261215, 2000 simulations, empirical
SHORTAGE_CONFIG = ShortageConfig()  # module defaults: 56-day horizon, 2000 simulations
RULE_CONFIG = RuleConfig()  # module defaults (illustrative placeholder thresholds)
NOTICE = (
    "SYNTHETIC replay generated from assumption-based parameters. Forecast panels show what "
    "the deterministic modules estimated at each moment; outcomes are generator truth. One "
    "shipment is not calibration evidence and nothing here is a real-world accuracy claim."
)


def _rows(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text("utf-8").splitlines() if line.strip()]


def _iso(value: datetime) -> str:
    return value.isoformat().replace("+00:00", "Z")


def _dump(record: BaseModel) -> dict[str, Any]:
    return record.model_dump(mode="json")


# --------------------------------------------------------------------------- source checks


def verify_source(source: Path) -> dict[str, Any]:
    """Check a generator output against its own manifest before any byte is used."""
    manifest_path = source / "manifest.json"
    require(manifest_path.is_file(), f"source manifest missing: {manifest_path.name}")
    raw = manifest_path.read_bytes()
    manifest = cast(dict[str, Any], json.loads(raw))
    require(manifest.get("generator") == GENERATOR, "source must be the synthetic generator")
    require(manifest.get("data_origin") == EVIDENCE_CLASS, "source must be SYNTHETIC")
    files = cast(dict[str, dict[str, Any]], manifest.get("files") or {})
    require(bool(files), "source manifest lists no files")
    present = {p.relative_to(source).as_posix() for p in source.rglob("*.jsonl")}
    require(present == set(files), "source files differ from the manifest file list")
    for rel, meta in sorted(files.items()):
        require(
            sha256_hex((source / rel).read_bytes()) == meta["sha256"],
            f"source file hash mismatch: {rel}",
        )
    return {
        "generator": manifest["generator"],
        "generator_version": manifest["generator_version"],
        "seed": manifest["seed"],
        "as_of": manifest["as_of"],
        "config_sha256": manifest["config_sha256"],
        "manifest_sha256": sha256_hex(raw),
        "domain_contracts_schema_version": manifest["domain_contracts_schema_version"],
        "files": {rel: meta["sha256"] for rel, meta in sorted(files.items())},
        "_config": manifest["config"],
    }


def _same_world(timeline: dict[str, Any], decision: dict[str, Any]) -> dict[str, str]:
    """The decision source may differ from the timeline source only in its observation time."""
    for key in ("generator_version", "seed", "domain_contracts_schema_version"):
        require(timeline[key] == decision[key], f"sources differ in {key}")

    def strip(cfg: dict[str, Any]) -> dict[str, Any]:
        return {k: v for k, v in cfg.items() if k != "as_of"}

    require(
        strip(timeline["_config"]) == strip(decision["_config"]),
        "sources differ in generator config beyond as_of",
    )
    truth = {rel: sha for rel, sha in timeline["files"].items() if rel.startswith("truth/")}
    decision_truth = {
        rel: sha for rel, sha in decision["files"].items() if rel.startswith("truth/")
    }
    require(bool(truth) and truth == decision_truth, "sources are not the same synthetic world")
    require(
        parse_ts(decision["as_of"]) <= parse_ts(timeline["as_of"]), "decision source is too late"
    )
    return truth


# --------------------------------------------------------------------------- build


def _eta_at(ds: Any, at: datetime) -> tuple[list[EtaPrediction], dict[str, EtaPrediction]]:
    snapshot = build_snapshot(ds, at)
    forecasts = predict(snapshot, fit_model(snapshot, ETA_CONFIG), ETA_CONFIG)
    every: list[EtaPrediction] = []
    line: dict[str, EtaPrediction] = {}
    for item in forecasts:
        for pred in (item.physical, item.available):
            if pred is None:
                continue
            every.append(pred)
            if pred.shipment_line_id == REPLAY_SHIPMENT_LINE_ID:
                line[
                    "physical" if pred.target is PredictionTarget.PHYSICAL_ARRIVAL else "available"
                ] = pred
    return every, line


def _retrospective(pred: EtaPrediction | None, actual: datetime) -> dict[str, Any] | None:
    if pred is None or pred.p50 is None or pred.p80 is None or pred.p90 is None:
        return None
    return {
        "actual_at": _iso(actual),
        "p50_error_days": round((actual - pred.p50).total_seconds() / 86400, 3),
        "actual_le_p80": actual <= pred.p80,
        "actual_le_p90": actual <= pred.p90,
    }


def build_replay(timeline_source: Path, decision_source: Path) -> dict[str, Any]:
    """Precompute the replay from two verified SYNTHETIC outputs of the same world."""
    timeline = verify_source(timeline_source)
    decision = verify_source(decision_source)
    truth_hashes = _same_world(timeline, decision)

    obs = timeline_source / "observed"
    truth = timeline_source / "truth"
    outcome = next(
        (
            r
            for r in _rows(truth / "receipt_line_outcomes.jsonl")
            if r["shipment_line_id"] == REPLAY_SHIPMENT_LINE_ID
        ),
        None,
    )
    require(outcome is not None and bool(outcome.get("available_at")), "line not completed")
    assert outcome is not None
    shipment_id = REPLAY_SHIPMENT_LINE_ID.rsplit("-L", 1)[0]
    shipment = next(r for r in _rows(obs / "shipments.jsonl") if r["shipment_id"] == shipment_id)
    ship_line = next(
        r
        for r in _rows(obs / "shipment_lines.jsonl")
        if r["shipment_line_id"] == REPLAY_SHIPMENT_LINE_ID
    )
    po_line = next(
        r
        for r in _rows(obs / "purchase_order_lines.jsonl")
        if r["po_line_id"] == ship_line["po_line_id"]
    )
    timeline_stages = sorted(
        (r for r in _rows(truth / "stage_timings.jsonl") if r["shipment_id"] == shipment_id),
        key=lambda r: r["start"],
    )
    require(tuple(r["stage"] for r in timeline_stages) == STAGES, "replay requires all six stages")
    frame_times = [parse_ts(r["end"]) for r in timeline_stages]
    frame_times += [parse_ts(outcome["physical_arrival_at"]), parse_ts(outcome["available_at"])]
    decision_at = frame_times[DECISION_STEP - 1]
    require(
        parse_ts(decision["as_of"]) == decision_at,
        "decision source as_of is not the decision frame",
    )
    plant_id = shipment["destination_plant_id"]
    material_id = po_line["material_id"]
    require(outcome["material_id"] == material_id and outcome["plant_id"] == plant_id, "ids")

    # ETA at every frame, censored at that frame.
    ds = open_dataset(timeline_source)
    frame_eta: list[dict[str, EtaPrediction]] = []
    decision_predictions: list[EtaPrediction] = []
    for step, at in enumerate(frame_times, start=1):
        every, line = _eta_at(ds, at)
        frame_eta.append(line)
        if step == DECISION_STEP:
            decision_predictions = every
    decision_eta = frame_eta[DECISION_STEP - 1]
    require(
        set(decision_eta) == {"physical", "available"}
        and usable(decision_eta["available"], decision_at),
        "decision frame lacks a usable Available-to-Use ETA",
    )

    # Shortage and recommendations at the decision point, on the decision-source observations.
    with tempfile.TemporaryDirectory(prefix="msa-replay-") as tmp:
        preds_path = Path(tmp) / "eta.jsonl"
        preds_path.write_text("".join(p.model_dump_json() + "\n" for p in decision_predictions))
        inp = load_dataset(decision_source, preds_path)
        positions = build_positions(inp)
        plan = build_demand(inp.demand, inp.materials)
        problems = [*positions.problems, *plan.problems]
        require(not problems, f"shortage input problems: {problems[:3]}")
        supply = [s for s in positions.supply if s.item_id == REPLAY_SHIPMENT_LINE_ID]
        require(
            len(supply) == 1 and supply[0].state is SupplyState.IN_TRANSIT,
            "replay line is not in-transit supply at the decision point",
        )
        by_item = {
            p.po_line_id or p.shipment_line_id or "": p
            for p in inp.predictions
            if p.target is PredictionTarget.AVAILABLE_TO_USE
        }
        require(
            by_item.get(REPLAY_SHIPMENT_LINE_ID) == decision_eta["available"],
            "shortage input does not carry the decision ETA",
        )
        forecasts = simulate(
            positions.positions,
            positions.supply,
            by_item,
            plan,
            {m.material_id: m.is_critical for m in inp.materials},
            inp.as_of,
            inp.data_origin,
            inp.input_version,
            SHORTAGE_CONFIG,
        )
        forecasts_path = Path(tmp) / "shortage.jsonl"
        forecasts_to_jsonl(forecasts, forecasts_path)
        result = generate(load_inputs(decision_source, forecasts_path, preds_path), RULE_CONFIG)
        require(not result.problems, f"recommendation input problems: {result.problems[:3]}")
    forecast = next(f for f in forecasts if (f.plant_id, f.material_id) == (plant_id, material_id))
    recommendations = sorted(
        (
            r
            for r in result.recommendations
            if r.target is not None
            and (r.target.plant_id, r.target.material_id) == (plant_id, material_id)
        ),
        key=lambda r: (r.priority, r.recommendation_id),
    )
    band_counts = Counter(f.risk_band.value for f in forecasts)

    # Incoming-quality gate (compliance) records for the line, from the timeline source.
    receipt = ReceiptLine.model_validate(
        next(
            r
            for r in _rows(obs / "receipt_lines.jsonl")
            if r["shipment_line_id"] == REPLAY_SHIPMENT_LINE_ID
        )
    )
    inspections = sorted(
        (
            IqcInspection.model_validate(r)
            for r in _rows(obs / "iqc_inspections.jsonl")
            if r["receipt_line_id"] == receipt.receipt_line_id
        ),
        key=lambda r: r.attempt,
    )
    inspection_ids = {i.inspection_id for i in inspections}
    releases = [
        QaRelease.model_validate(r)
        for r in _rows(obs / "qa_releases.jsonl")
        if r["inspection_id"] in inspection_ids
    ]
    spec = MaterialSpecification.model_validate(
        next(
            r
            for r in _rows(obs / "material_specifications.jsonl")
            if r["material_id"] == material_id
        )
    )
    spec_versions = sorted(
        (
            SpecificationVersion.model_validate(r)
            for r in _rows(obs / "specification_versions.jsonl")
            if r["spec_id"] == spec.spec_id
        ),
        key=lambda v: v.version,
    )
    require(bool(inspections) and bool(releases) and bool(spec_versions), "compliance records")

    rec_ids = [r.recommendation_id for r in recommendations]
    frames: list[dict[str, Any]] = []
    for step, at in enumerate(frame_times, start=1):
        eta = frame_eta[step - 1]
        physical, available = eta.get("physical"), eta.get("available")
        frame: dict[str, Any] = {
            "step": step,
            "at": _iso(at),
            "kind": FRAME_KINDS[step - 1],
            "stage": STAGES[step - 1] if step <= 6 else None,
            "decision_phase": (
                "BEFORE_DECISION"
                if step < DECISION_STEP
                else "DECISION_POINT"
                if step == DECISION_STEP
                else "AFTER_DECISION"
            ),
            "eta": {
                "physical_arrival": _dump(physical) if physical else None,
                "available_to_use": _dump(available) if available else None,
                "physical_arrival_resolved": at >= frame_times[6],
                "available_to_use_resolved": at >= frame_times[7],
                "physical_arrival_check": _retrospective(physical, frame_times[6]),
                "available_to_use_check": _retrospective(available, frame_times[7]),
            },
            "shortage_forecast_id": forecast.forecast_id if step >= DECISION_STEP else None,
            "recommendation_ids": rec_ids if step >= DECISION_STEP else [],
            "compliance": _compliance_at(
                at, frame_times[6], receipt, inspections, releases, spec_versions
            ),
        }
        frames.append(frame)

    artifact: dict[str, Any] = {
        "artifact_version": ARTIFACT_VERSION,
        "evidence_class": EVIDENCE_CLASS,
        "notice": NOTICE,
        "entity": {
            "shipment_id": shipment_id,
            "shipment_line_id": REPLAY_SHIPMENT_LINE_ID,
            "po_line_id": ship_line["po_line_id"],
            "receipt_line_id": receipt.receipt_line_id,
            "plant_id": plant_id,
            "material_id": material_id,
            "supplier_id": shipment["supplier_id"],
            "mode": shipment["mode"],
        },
        "seed": timeline["seed"],
        "sources": {
            "timeline": {k: v for k, v in timeline.items() if not k.startswith("_")},
            "decision": {k: v for k, v in decision.items() if not k.startswith("_")},
            "same_world_truth_sha256": truth_hashes,
        },
        "versions": {
            "domain_contracts_schema_version": DOMAIN_SCHEMA_VERSION,
            "eta": {
                "module_version": eta_version,
                "model_version": ETA_CONFIG.model_version,
                "config_version": ETA_CONFIG.version,
                "seed": ETA_CONFIG.seed,
                "simulations": ETA_CONFIG.simulations,
            },
            "shortage": {
                "module_version": shortage_version,
                "model_version": forecast.model_version,
                "config_version": SHORTAGE_CONFIG.version,
                "seed": SHORTAGE_CONFIG.seed,
                "simulations": SHORTAGE_CONFIG.simulations,
                "horizon_days": SHORTAGE_CONFIG.horizon_days,
            },
            "recommendation": {
                "module_version": recommendation_version,
                "rule_config_version": RULE_CONFIG.version,
            },
        },
        "decision_point": {
            "step": DECISION_STEP,
            "at": _iso(decision_at),
            "eta": {
                "physical_arrival": _dump(decision_eta["physical"]),
                "available_to_use": _dump(decision_eta["available"]),
            },
            "shortage_forecast": _dump(forecast),
            "recommendations": [_dump(r) for r in recommendations],
            "portfolio": {
                "pairs": len(forecasts),
                "risk_bands": dict(sorted(band_counts.items())),
                "recommendations": len(result.recommendations),
                "pairs_at_risk": result.pairs_at_risk,
            },
        },
        "compliance": {
            "material_specification": _dump(spec),
            "specification_versions": [_dump(v) for v in spec_versions],
            "receipt_line": _dump(receipt),
            "iqc_inspections": [_dump(i) for i in inspections],
            "qa_releases": [_dump(r) for r in releases],
            "document_check": "NOT_LINKED",
            "document_note": (
                "No SPEC/COA document is linked to this synthetic lot; the IQC result is the "
                "generator's observed record, not a rule-engine verdict."
            ),
        },
        "outcome": {
            "physical_arrival_at": outcome["physical_arrival_at"],
            "available_at": outcome["available_at"],
            "accepted_qty": outcome["accepted_qty"],
            "rejected_qty": outcome["rejected_qty"],
            "pair_shortage_label": next(
                (
                    r
                    for r in _rows(truth / "shortage_labels.jsonl")
                    if (r["plant_id"], r["material_id"]) == (plant_id, material_id)
                ),
                None,
            ),
            "source": "generator truth (SYNTHETIC); revealed for retrospective comparison",
        },
        "frames": frames,
    }
    validate_replay(artifact)
    return artifact


def _compliance_at(
    at: datetime,
    received_at: datetime,
    receipt: ReceiptLine,
    inspections: list[IqcInspection],
    releases: list[QaRelease],
    versions: list[SpecificationVersion],
) -> dict[str, Any]:
    """What the incoming-quality gate shows at ``at``; nothing after ``at`` is visible."""
    day = at.date()
    in_force = [
        v.version
        for v in versions
        if v.effective_from <= day and (v.effective_to is None or day < v.effective_to)
    ]
    done = [i for i in inspections if i.completed_at is not None and i.completed_at <= at]
    released = [r for r in releases if r.released_at is not None and r.released_at <= at]
    if released:
        status = f"QA_{released[-1].status.value}"
    elif done:
        status = f"IQC_{done[-1].result.value}"
    elif at >= received_at:
        status = "RECEIVED_IQC_PENDING"
    else:
        status = "AWAITING_RECEIPT"
    return {
        "status": status,
        "spec_versions_in_force": in_force,
        "receipt_line_id": receipt.receipt_line_id if at >= received_at else None,
        "inspection_ids": [i.inspection_id for i in done],
        "release_ids": [r.release_id for r in released],
    }


def write_replay(timeline_source: Path, decision_source: Path, destination: Path) -> str:
    """Build, write and return the SHA-256 to pin in ``ARTIFACT_SHA256``."""
    data = render_artifact(build_replay(timeline_source, decision_source))
    destination.write_bytes(data)
    return sha256_hex(data)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m msa_backend.replay")
    sub = parser.add_subparsers(dest="command", required=True)
    b = sub.add_parser("build", help="precompute the replay from two SYNTHETIC sources")
    b.add_argument("--timeline-source", type=Path, required=True)
    b.add_argument("--decision-source", type=Path, required=True)
    b.add_argument("--out", type=Path, required=True)
    b.add_argument("--overwrite", action="store_true")
    sub.add_parser("verify", help="verify the committed artifact")
    args = parser.parse_args(argv)
    try:
        if args.command == "verify":
            artifact = load_replay()
            print(f"ok {artifact['artifact_version']} sha256 {ARTIFACT_SHA256}")
            return 0
        if args.out.exists() and not args.overwrite:
            print(f"refused: {args.out} exists (use --overwrite)", file=sys.stderr)
            return 1
        digest = write_replay(args.timeline_source, args.decision_source, args.out)
    except ReplayIntegrityError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2
    print(f"wrote {args.out} sha256 {digest}; pin this value in ARTIFACT_SHA256")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
