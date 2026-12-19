"""The SPEC v2 linked-COA benchmark set is reproducible, provenance-complete and fail-safe."""

import json
from pathlib import Path

import pytest

from synthetic_data.cli import main
from synthetic_data.enterprise_coa_v2 import (
    COAS_PER_PROFILE,
    build_coa,
    build_coa_benchmark,
    load_structure,
    validate_structure,
)
from synthetic_data.enterprise_specs import PROFILES


def test_set_is_byte_reproducible_and_complete(tmp_path: Path) -> None:
    a = build_coa_benchmark(tmp_path / "a", seed=3)
    b = build_coa_benchmark(tmp_path / "b", seed=3)
    assert a == b
    assert a["coas"] == COAS_PER_PROFILE * len(PROFILES) == 168
    assert a["structured_requirements"] == 85
    assert a["defect_counts"]["CLEAN"] == 84
    assert a["status"] == "DRAFT_SYNTHETIC_NOT_APPROVED"
    assert a["evidence_class"] == "SYNTHETIC"
    for rel, meta in a["files"].items():
        data = (tmp_path / "a" / rel).read_bytes()
        assert data == (tmp_path / "b" / rel).read_bytes(), rel
        assert meta["bytes"] == len(data)
    formats = {r.rsplit(".", 1)[1] for r in a["files"] if r.startswith("coa/")}
    assert formats == {"pdf", "xlsx"}


def test_manifest_hashes_match_files(tmp_path: Path) -> None:
    import hashlib

    m = build_coa_benchmark(tmp_path / "s")
    for rel, meta in m["files"].items():
        assert hashlib.sha256((tmp_path / "s" / rel).read_bytes()).hexdigest() == meta["sha256"]
    spec_manifest = (tmp_path / "s" / "specs" / "manifest.json").read_bytes()
    assert hashlib.sha256(spec_manifest).hexdigest() == m["spec_manifest_sha256"]


def test_refuses_existing_output(tmp_path: Path) -> None:
    out = tmp_path / "s"
    out.mkdir()
    with pytest.raises(FileExistsError):
        build_coa_benchmark(out)
    assert main(["coa-v2", "--out", str(out)]) == 2


def test_structure_drift_is_refused() -> None:
    structure = load_structure()
    validate_structure(structure)
    broken = json.loads(json.dumps(structure))
    broken["profiles"]["FRAME"] = broken["profiles"]["FRAME"][1:]
    with pytest.raises(ValueError, match="cover every clause"):
        validate_structure(broken)
    drift = json.loads(json.dumps(structure))
    drift["profiles"]["CELL"][0]["method"] = "SYN-TM-OTHER Rev Z"
    with pytest.raises(ValueError, match="drift"):
        validate_structure(drift)


def test_expected_outcomes_follow_injected_defects() -> None:
    structure = load_structure()
    by_code = {p.code: p for p in PROFILES}
    for code in ("GL-FRONT", "FRAME", "FILM-POE"):
        for index in range(COAS_PER_PROFILE):
            coa = build_coa(by_code[code], index, structure, seed=1)
            values = list(coa.expected_rows.values())
            if coa.defect is None:
                assert all(v["outcome"] != "FAIL" for v in values)
                holds = any(r["kind"] == "HOLD" for r in structure["profiles"][code])
                assert coa.expected_verdict == ("NEEDS_REVIEW" if holds else "PASS")
            elif coa.defect == "MISSING_CRITICAL_EVIDENCE":
                assert coa.expected_rows[str(coa.defect_target)]["reason"] == "EVIDENCE_MISSING"
                assert coa.expected_verdict != "PASS"
            elif coa.defect == "INFORMATIONAL_AS_PASS":
                assert coa.expected_rows[str(coa.defect_target)]["outcome"] == "INFORMATIONAL"
            elif coa.defect == "PROFILE_CONFUSION":
                assert coa.expected_verdict == "FAIL" and coa.profile != code
            elif coa.defect in ("OUT_OF_SPEC", "NONCONFORMING_ATTESTATION"):
                assert coa.expected_verdict == "FAIL"
            elif coa.defect in ("ALT_UNIT", "BOUNDARY_VALUE"):
                assert coa.expected_rows[str(coa.defect_target)]["outcome"] == "PASS"
            else:
                assert coa.expected_verdict == "NEEDS_REVIEW", (code, coa.defect)
