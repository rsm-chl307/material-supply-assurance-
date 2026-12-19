"""The v2 draft stays reproducible and cannot silently become an approved rule set."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from synthetic_data.enterprise_specs import (
    PROFILES,
    build_enterprise_specs,
    validate_profiles,
)


def test_v2_complete_and_byte_reproducible(tmp_path: Path) -> None:
    a = tmp_path / "a"
    b = tmp_path / "b"
    first = build_enterprise_specs(a, seed=17)
    second = build_enterprise_specs(b, seed=17)
    assert first == second
    assert first["profiles"] == 7
    assert first["controls"] == 82
    assert len(first["families"]) == 5
    assert len(first["files"]) == 21
    for filename in first["files"]:
        assert (a / filename).read_bytes() == (b / filename).read_bytes()
    for path in a.glob("*.json"):
        if path.name == "manifest.json":
            continue
        document = json.loads(path.read_text())
        assert document["status"] == "DRAFT_SYNTHETIC_NOT_APPROVED"
        assert document["evidence_class"] == "SYNTHETIC"
        assert document["approval"].startswith("NONE")
        assert all(
            row["applicability"]
            and row["method"]
            and row["condition"]
            and row["sampling"]
            and row["evidence"]
            for row in document["controls"]
        )
        assert all(
            row["basis"] == "SYNTHETIC_ASSUMPTION"
            and row["approval_status"] == "DRAFT_SYNTHETIC_NOT_APPROVED"
            and row["source_reference"] == "enterprise_spec_profiles.json"
            for row in document["controls"]
        )


def test_v2_rejects_incomplete_control_and_existing_output(tmp_path: Path) -> None:
    profile = PROFILES[0]
    incomplete = replace(profile.controls[0], condition="")
    with pytest.raises(ValueError, match="incomplete control plan"):
        validate_profiles(
            (replace(profile, controls=(incomplete, *profile.controls[1:])), *PROFILES[1:])
        )
    out = tmp_path / "specs"
    build_enterprise_specs(out)
    with pytest.raises(FileExistsError):
        build_enterprise_specs(out)
