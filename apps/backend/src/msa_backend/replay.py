"""Serving side of the versioned SYNTHETIC replay (P9-WP1): pinned hash + consistency checks.

Imports only shared contracts; never calls an LLM, provider, database or computation module.
The artifact is precomputed offline by ``msa_backend.replay_build`` (see stage 21).
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime
from pathlib import Path
from typing import Any, cast

from pydantic import BaseModel, ValidationError

from domain_contracts.master import MaterialSpecification, SpecificationVersion
from domain_contracts.prediction import EtaPrediction, PredictionTarget
from domain_contracts.receiving import IqcInspection, QaRelease, ReceiptLine
from domain_contracts.risk import ActionRecommendation, RecommendationStatus
from domain_contracts.shortage import ShortageForecast

ARTIFACT_VERSION = "2.0.0"
ARTIFACT_PATH = Path(__file__).with_name("replay_artifact.json")
# SHA-256 of the committed artifact bytes. A rebuild must update this deliberately; any other
# change to the artifact makes the replay unavailable (fail closed).
ARTIFACT_SHA256 = "e3126f4e60336234fcbc568bfee447c71c16c642cdeae8003917abd2b3b281eb"

EVIDENCE_CLASS = "SYNTHETIC"
GENERATOR = "msa-synthetic-data"
DECISION_STEP = 3  # EXPORT_CUSTOMS complete: cargo has left origin, risk is still actionable
STAGES = (
    "SUPPLIER_MANUFACTURING",
    "ORIGIN_INLAND",
    "EXPORT_CUSTOMS",
    "MAIN_CARRIAGE",
    "IMPORT_CUSTOMS",
    "DESTINATION_INLAND",
)
FRAME_KINDS = ("STAGE_COMPLETE",) * 6 + ("PHYSICAL_ARRIVAL", "AVAILABLE_TO_USE")


class ReplayIntegrityError(ValueError):
    """A source, artifact or cross-panel check failed; the replay must not be served."""


def require(condition: bool, message: str) -> None:
    if not condition:
        raise ReplayIntegrityError(message)


def sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def parse_ts(value: str) -> datetime:
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


# --------------------------------------------------------------------------- validation


def _model[M: BaseModel](model: type[M], data: Any, what: str) -> M:
    try:
        return model.model_validate(data)
    except ValidationError as exc:
        raise ReplayIntegrityError(f"{what} is not a valid {model.__name__}") from exc


def _synthetic(record: BaseModel, what: str) -> None:
    provenance = getattr(record, "provenance", None)
    require(
        provenance is not None and provenance.data_origin.value == EVIDENCE_CLASS,
        f"{what} is not SYNTHETIC",
    )


def validate_replay(artifact: dict[str, Any]) -> None:
    """Cross-panel consistency: shared entity IDs, provenance, versions and decision links."""
    require(artifact.get("artifact_version") == ARTIFACT_VERSION, "unsupported artifact version")
    require(artifact.get("evidence_class") == EVIDENCE_CLASS, "artifact is not SYNTHETIC")
    entity = artifact["entity"]
    line_id = entity["shipment_line_id"]
    plant, material = entity["plant_id"], entity["material_id"]
    require(line_id.rsplit("-L", 1)[0] == entity["shipment_id"], "shipment id mismatch")

    sources = artifact["sources"]
    timeline, decision = sources["timeline"], sources["decision"]
    require(artifact["seed"] == timeline["seed"] == decision["seed"], "seed mismatch")
    truth = sources["same_world_truth_sha256"]
    for src in (timeline, decision):
        require(src["generator"] == GENERATOR, "unexpected source generator")
        require(
            {k: v for k, v in src["files"].items() if k.startswith("truth/")} == truth,
            "source truth hashes differ",
        )
        for digest in [src["manifest_sha256"], src["config_sha256"], *src["files"].values()]:
            require(
                isinstance(digest, str)
                and len(digest) == 64
                and all(c in "0123456789abcdef" for c in digest),
                "malformed source hash",
            )
    require(timeline["generator_version"] == decision["generator_version"], "generator version")

    frames = artifact["frames"]
    require(len(frames) == 8, "replay requires eight frames")
    require([f["step"] for f in frames] == list(range(1, 9)), "frame steps out of order")
    require(tuple(f["kind"] for f in frames) == FRAME_KINDS, "frame kinds out of order")
    require(tuple(f["stage"] for f in frames[:6]) == STAGES, "frame stages out of order")
    times = [parse_ts(f["at"]) for f in frames]
    require(times == sorted(times), "frame times are not monotonic")

    point = artifact["decision_point"]
    step = point["step"]
    require(step == DECISION_STEP and point["at"] == frames[step - 1]["at"], "decision frame")
    require(parse_ts(decision["as_of"]) == parse_ts(point["at"]), "decision source as_of mismatch")
    eta_versions = artifact["versions"]["eta"]

    def check_eta(data: Any, target: PredictionTarget, at: str, what: str) -> EtaPrediction:
        pred = _model(EtaPrediction, data, what)
        _synthetic(pred, what)
        require(pred.evidence_origin.value == EVIDENCE_CLASS, f"{what} evidence is not SYNTHETIC")
        require(pred.shipment_line_id == line_id, f"{what} entity mismatch")
        require(pred.target is target, f"{what} target mismatch")
        require(pred.predicted_at == parse_ts(at), f"{what} time mismatch")
        require(
            (pred.model_version, pred.config_version)
            == (eta_versions["model_version"], eta_versions["config_version"]),
            f"{what} version mismatch",
        )
        return pred

    resolved_physical, resolved_available = times[6], times[7]
    for frame in frames:
        at = frame["at"]
        eta = frame["eta"]
        phys, avail = eta["physical_arrival"], eta["available_to_use"]
        expect_phys = parse_ts(at) < resolved_physical
        expect_avail = parse_ts(at) < resolved_available
        require((phys is not None) == expect_phys, f"frame {frame['step']} physical ETA presence")
        require(
            (avail is not None) == expect_avail, f"frame {frame['step']} available ETA presence"
        )
        require(eta["physical_arrival_resolved"] is not expect_phys, "physical resolution flag")
        require(eta["available_to_use_resolved"] is not expect_avail, "available resolution flag")
        if phys is not None:
            check_eta(
                phys, PredictionTarget.PHYSICAL_ARRIVAL, at, f"frame {frame['step']} physical"
            )
        if avail is not None:
            check_eta(
                avail, PredictionTarget.AVAILABLE_TO_USE, at, f"frame {frame['step']} available"
            )
        phase_ok = {
            "BEFORE_DECISION": frame["step"] < step,
            "DECISION_POINT": frame["step"] == step,
            "AFTER_DECISION": frame["step"] > step,
        }
        require(phase_ok.get(frame["decision_phase"], False), "frame decision phase")

    decision_frame = frames[step - 1]["eta"]
    require(point["eta"]["physical_arrival"] == decision_frame["physical_arrival"], "decision ETA")
    require(point["eta"]["available_to_use"] == decision_frame["available_to_use"], "decision ETA")
    available = check_eta(
        point["eta"]["available_to_use"],
        PredictionTarget.AVAILABLE_TO_USE,
        point["at"],
        "decision available",
    )

    forecast = _model(ShortageForecast, point["shortage_forecast"], "shortage forecast")
    _synthetic(forecast, "shortage forecast")
    require((forecast.plant_id, forecast.material_id) == (plant, material), "forecast entity")
    require(forecast.as_of == parse_ts(point["at"]), "forecast time mismatch")
    require(
        forecast.model_version == artifact["versions"]["shortage"]["model_version"],
        "forecast version mismatch",
    )
    rec_ids: list[str] = []
    for index, data in enumerate(point["recommendations"]):
        rec = _model(ActionRecommendation, data, f"recommendation {index}")
        _synthetic(rec, f"recommendation {index}")
        target = rec.target
        require(
            target is not None and (target.plant_id, target.material_id) == (plant, material),
            "recommendation entity",
        )
        assert target is not None
        require(rec.created_at == parse_ts(point["at"]), "recommendation time mismatch")
        require(
            rec.status in (RecommendationStatus.DRAFT, RecommendationStatus.PENDING_APPROVAL)
            and rec.decided_by is None
            and rec.decided_at is None,
            "replayed advice must be undecided",
        )
        require(
            rec.status is not RecommendationStatus.PENDING_APPROVAL or rec.requires_human_approval,
            "pending advice must require human approval",
        )
        require(forecast.forecast_id in rec.evidence_ids, "recommendation lacks its forecast")
        if target.shipment_line_id == line_id:
            require(
                available.prediction_id in rec.evidence_ids,
                "line recommendation does not cite the decision ETA",
            )
        rec_ids.append(rec.recommendation_id)
    require(len(set(rec_ids)) == len(rec_ids), "duplicate recommendation ids")
    for frame in frames:
        after = frame["step"] >= step
        require(
            frame["shortage_forecast_id"] == (forecast.forecast_id if after else None),
            "frame shortage reference",
        )
        require(frame["recommendation_ids"] == (rec_ids if after else []), "frame advice refs")

    compliance = artifact["compliance"]
    spec = _model(MaterialSpecification, compliance["material_specification"], "specification")
    require(spec.material_id == material, "specification entity")
    for data in compliance["specification_versions"]:
        version = _model(SpecificationVersion, data, "specification version")
        require(version.spec_id == spec.spec_id, "specification version entity")
    receipt = _model(ReceiptLine, compliance["receipt_line"], "receipt line")
    require(receipt.shipment_line_id == line_id, "receipt entity")
    require(receipt.receipt_line_id == entity["receipt_line_id"], "receipt id")
    inspection_ids = set()
    for data in compliance["iqc_inspections"]:
        inspection = _model(IqcInspection, data, "IQC inspection")
        require(inspection.receipt_line_id == receipt.receipt_line_id, "inspection entity")
        inspection_ids.add(inspection.inspection_id)
    for data in compliance["qa_releases"]:
        release = _model(QaRelease, data, "QA release")
        require(release.inspection_id in inspection_ids, "release entity")
    for record in (spec, receipt):
        _synthetic(record, type(record).__name__)
    require(compliance["document_check"] == "NOT_LINKED", "document check state")
    for frame in frames:
        rid = frame["compliance"]["receipt_line_id"]
        require(rid in (None, receipt.receipt_line_id), "frame compliance entity")
        require((rid is not None) == (parse_ts(frame["at"]) >= resolved_physical), "receipt timing")
    outcome = artifact["outcome"]
    require(
        parse_ts(outcome["physical_arrival_at"]) == resolved_physical
        and parse_ts(outcome["available_at"]) == resolved_available,
        "outcome does not match the timeline",
    )


# --------------------------------------------------------------------------- serving


def render_artifact(artifact: dict[str, Any]) -> bytes:
    return (json.dumps(artifact, sort_keys=True, indent=2) + "\n").encode("utf-8")


def load_replay(path: Path | None = None, expected_sha256: str | None = None) -> dict[str, Any]:
    """Load the committed artifact; any byte change or inconsistency fails closed."""
    data = (path or ARTIFACT_PATH).read_bytes()
    require(sha256_hex(data) == (expected_sha256 or ARTIFACT_SHA256), "artifact hash mismatch")
    try:
        artifact = cast(dict[str, Any], json.loads(data))
        validate_replay(artifact)
    except ReplayIntegrityError:
        raise
    except (KeyError, TypeError, ValueError, AttributeError, IndexError) as exc:
        raise ReplayIntegrityError("artifact structure is invalid") from exc
    return artifact
