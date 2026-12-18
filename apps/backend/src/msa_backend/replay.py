"""Versioned, precomputed synthetic shipment replay; no LLM or database dependency."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, cast

ARTIFACT_VERSION = "1.0.0"
ARTIFACT_PATH = Path(__file__).with_name("replay_artifact.json")


def _rows(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines() if line]


def build_replay(source: Path) -> dict[str, Any]:
    """Precompute one traceable shipment lifecycle from a SYNTHETIC generator output."""
    manifest_path = source / "manifest.json"
    raw_manifest = manifest_path.read_bytes()
    manifest = json.loads(raw_manifest)
    if manifest.get("generator") != "msa-synthetic-data":
        raise ValueError("source must be the synthetic generator")
    shipments = _rows(source / "observed" / "shipments.jsonl")
    outcomes = _rows(source / "truth" / "receipt_line_outcomes.jsonl")
    stages = _rows(source / "truth" / "stage_timings.jsonl")
    by_id = {row["shipment_id"]: row for row in shipments}
    eligible = sorted(
        (
            row
            for row in outcomes
            if row.get("available_at") and row["shipment_line_id"].rsplit("-L", 1)[0] in by_id
        ),
        key=lambda row: row["shipment_line_id"],
    )
    if not eligible:
        raise ValueError("source has no completed available-to-use receipt")
    outcome = eligible[0]
    shipment_id = outcome["shipment_line_id"].rsplit("-L", 1)[0]
    shipment = by_id[shipment_id]
    timeline = sorted(
        (row for row in stages if row["shipment_id"] == shipment_id),
        key=lambda row: row["start"],
    )
    if len(timeline) != 6:
        raise ValueError("replay requires all six shipment stages")
    frames = [
        {"step": index + 1, "at": stage["end"], "kind": "STAGE_COMPLETE", "stage": stage["stage"]}
        for index, stage in enumerate(timeline)
    ]
    frames.extend(
        [
            {"step": 7, "at": outcome["physical_arrival_at"], "kind": "PHYSICAL_ARRIVAL"},
            {"step": 8, "at": outcome["available_at"], "kind": "AVAILABLE_TO_USE"},
        ]
    )
    return {
        "artifact_version": ARTIFACT_VERSION,
        "evidence_class": "SYNTHETIC",
        "generator_version": manifest["generator_version"],
        "seed": manifest["seed"],
        "config_sha256": manifest["config_sha256"],
        "source_manifest_sha256": hashlib.sha256(raw_manifest).hexdigest(),
        "shipment_id": shipment_id,
        "shipment_line_id": outcome["shipment_line_id"],
        "material_id": outcome["material_id"],
        "destination_plant_id": shipment["destination_plant_id"],
        "mode": shipment["mode"],
        "frames": frames,
        "notice": "Synthetic retrospective timeline; not an ETA accuracy claim.",
    }


def write_replay(source: Path, destination: Path) -> None:
    artifact = build_replay(source)
    destination.write_text(json.dumps(artifact, sort_keys=True, indent=2) + "\n")


def load_replay(path: Path = ARTIFACT_PATH) -> dict[str, Any]:
    artifact = json.loads(path.read_text())
    if artifact.get("artifact_version") != ARTIFACT_VERSION:
        raise ValueError("unsupported replay artifact version")
    if artifact.get("evidence_class") != "SYNTHETIC" or len(artifact.get("frames", [])) != 8:
        raise ValueError("invalid replay artifact")
    return cast(dict[str, Any], artifact)
