"""Deterministic dataset writer: JSONL per table + manifest (same seed -> byte-identical)."""

from __future__ import annotations

import hashlib
import json
import shutil
from collections import Counter
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

from pydantic import BaseModel

from domain_contracts.base import SCHEMA_VERSION
from domain_contracts.logistics import Shipment, ShipmentStatus
from domain_contracts.receiving import IqcInspection, IqcResult, QaRelease, QaReleaseStatus
from synthetic_data import GENERATOR_NAME, __version__
from synthetic_data.assumptions import DEFAULT_ASSUMPTIONS, AssumptionSet
from synthetic_data.observe import ObservedDataset, observe
from synthetic_data.truth import ScenarioType
from synthetic_data.validation import validate
from synthetic_data.world import World

MANIFEST = "manifest.json"
DISCLAIMER = (
    "SYNTHETIC data generated from assumption-based parameters. It validates pipelines, "
    "calculations and detection of injected defects; it does not establish real-world "
    "predictive accuracy or represent any real company's records."
)


class DatasetInvalidError(RuntimeError):
    def __init__(self, problems: Sequence[str]) -> None:
        super().__init__(f"{len(problems)} integrity problem(s); first: {problems[:5]}")
        self.problems = list(problems)


def _write_jsonl(path: Path, rows: Iterable[BaseModel]) -> dict[str, Any]:
    digest = hashlib.sha256()
    count = 0
    with path.open("wb") as fh:
        for row in rows:
            line = row.model_dump_json().encode("utf-8") + b"\n"
            fh.write(line)
            digest.update(line)
            count += 1
    return {"records": count, "sha256": digest.hexdigest()}


def build_manifest(
    world: World, observed: ObservedDataset, files: dict[str, Any], assumptions: AssumptionSet
) -> dict[str, Any]:
    c = world.config
    ships = [r for r in observed["shipments"] if isinstance(r, Shipment)]
    insps = [r for r in observed["iqc_inspections"] if isinstance(r, IqcInspection)]
    rels = [r for r in observed["qa_releases"] if isinstance(r, QaRelease)]
    scenario_counts = Counter(lb.scenario.value for lb in world.labels)
    return {
        "generator": GENERATOR_NAME,
        "generator_version": __version__,
        "domain_contracts_schema_version": SCHEMA_VERSION,
        "data_origin": "SYNTHETIC",
        "disclaimer": DISCLAIMER,
        "seed": c.seed,
        "as_of": c.as_of.isoformat(),
        "config_sha256": c.sha256(),
        "config": json.loads(c.canonical_json()),
        "assumptions": [
            {
                "key": a.key,
                "low": a.low,
                "mode": a.mode,
                "high": a.high,
                "unit": a.unit,
                "basis": a.basis.value,
                "rationale": a.rationale,
                "informed_by": list(a.informed_by),
            }
            for a in assumptions.items()
        ],
        "shared_drivers": {
            "closures": [cl.model_dump(mode="json") for cl in c.closures],
            "port_disruptions": len(world.disruptions),
            "correlation_coefficients": "none (dependence only via shared drivers)",
        },
        "scenario_label_counts": {s.value: scenario_counts.get(s.value, 0) for s in ScenarioType},
        "shortages": {
            "injected": sum(1 for s in world.shortages if s.injected),
            "emergent": sum(1 for s in world.shortages if not s.injected),
        },
        "censoring_at_as_of": {
            "open_shipments": sum(1 for s in ships if s.status is not ShipmentStatus.DELIVERED),
            "pending_inspections": sum(1 for i in insps if i.result is IqcResult.PENDING),
            "on_hold_releases": sum(1 for r in rels if r.status is QaReleaseStatus.ON_HOLD),
        },
        "files": files,
    }


def write_dataset(
    world: World,
    out_dir: Path,
    *,
    overwrite: bool = False,
    assumptions: AssumptionSet = DEFAULT_ASSUMPTIONS,
) -> dict[str, Any]:
    """Validate, then write atomically. Refuses to replace a directory it did not create."""
    observed = observe(world)
    problems = validate(observed)
    if problems:
        raise DatasetInvalidError(problems)
    if out_dir.exists():
        if not overwrite:
            raise FileExistsError(f"{out_dir} exists (use overwrite)")
        manifest = out_dir / MANIFEST
        owned = (
            manifest.is_file()
            and json.loads(manifest.read_text("utf-8")).get("generator") == GENERATOR_NAME
        )
        if not owned:
            raise FileExistsError(f"{out_dir} was not created by {GENERATOR_NAME}; not replacing")
    staging = out_dir.with_name(f".{out_dir.name}.partial")
    if staging.exists():
        shutil.rmtree(staging)
    (staging / "observed").mkdir(parents=True)
    (staging / "truth").mkdir()
    files: dict[str, Any] = {}
    for name, rows in observed.tables.items():
        files[f"observed/{name}.jsonl"] = _write_jsonl(staging / "observed" / f"{name}.jsonl", rows)
    truth: dict[str, Sequence[BaseModel]] = {
        "stage_timings": world.stage_timings(),
        "shipment_bookings": world.bookings(),
        "receipt_line_outcomes": world.receipt_outcomes(),
        "scenario_labels": world.labels,
        "shortage_labels": world.shortages,
        "disruption_windows": world.disruptions,
    }
    for name, truth_rows in truth.items():
        files[f"truth/{name}.jsonl"] = _write_jsonl(staging / "truth" / f"{name}.jsonl", truth_rows)
    manifest_data = build_manifest(world, observed, files, assumptions)
    (staging / MANIFEST).write_text(
        json.dumps(manifest_data, indent=2, sort_keys=True) + "\n", encoding="utf-8"
    )
    if out_dir.exists():
        shutil.rmtree(out_dir)
    staging.rename(out_dir)
    return manifest_data
