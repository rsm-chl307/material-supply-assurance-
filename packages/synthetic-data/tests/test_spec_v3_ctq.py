"""CTQ register (CA-053 Phase A): structure, fail-closed validation and ledger consistency."""

from __future__ import annotations

import json
from dataclasses import replace
from pathlib import Path

import pytest

from synthetic_data.spec_v3.ctq import (
    REGISTER_PATH,
    Register,
    RegisterError,
    Requirement,
    load_register,
    validate_register,
)

ROOT = Path(__file__).resolve().parents[3]
LEDGER = ROOT / "docs" / "data" / "public_spec_document_ledger.json"


def test_register_loads_five_families() -> None:
    reg = load_register()
    assert set(reg.families) == {
        "SOLAR_GLASS",
        "ENCAPSULANT_FILM",
        "ALUMINUM_FRAME",
        "TOPCON_CELL",
        "JUNCTION_BOX",
    }
    assert reg.count >= 50
    assert reg.status == "DRAFT_SYNTHETIC_NOT_APPROVED"


def test_variant_override_and_not_applicable() -> None:
    reg = load_register()
    tr = reg.ctq("GL.TRANSMITTANCE")
    assert tr.requirement_for("FRONT_AR").lower == "93.5"
    assert tr.requirement_for("REAR").lower == "91.5"
    dh = reg.ctq("GL.AR_DH_LOSS")
    assert not dh.applies_to("REAR")
    with pytest.raises(RegisterError):
        dh.requirement_for("REAR")


def test_requirement_shape_is_checked() -> None:
    reg = load_register()
    fam = reg.families["SOLAR_GLASS"]
    bad = replace(fam.ctqs[0], requirement=Requirement(lower="1"))  # NOMINAL_TOL without nominal
    broken = Register(
        reg.version,
        reg.status,
        {**reg.families, "SOLAR_GLASS": replace(fam, ctqs=(bad, *fam.ctqs[1:]))},
    )
    with pytest.raises(RegisterError, match="comparator"):
        validate_register(broken)


def test_duplicate_and_status_fail_closed() -> None:
    reg = load_register()
    fam = reg.families["JUNCTION_BOX"]
    dup = Register(
        reg.version,
        reg.status,
        {**reg.families, "JUNCTION_BOX": replace(fam, ctqs=(*fam.ctqs, fam.ctqs[0]))},
    )
    with pytest.raises(RegisterError, match="duplicate"):
        validate_register(dup)
    with pytest.raises(RegisterError):
        validate_register(Register(reg.version, "APPROVED", reg.families))


def test_raw_register_is_synthetic(tmp_path: Path) -> None:
    raw = json.loads(REGISTER_PATH.read_text("utf-8"))
    raw["evidence_class"] = "PUBLIC_PROXY"
    path = tmp_path / "r.json"
    path.write_text(json.dumps(raw), "utf-8")
    with pytest.raises(RegisterError, match="SYNTHETIC"):
        load_register(path)


def test_public_anchors_resolve_to_ledger() -> None:
    ledger = json.loads(LEDGER.read_text("utf-8"))
    ids = {d["document_id"] for d in ledger["documents"]}
    for d in ledger["documents"]:
        assert d["evidence_class"] == "PUBLIC_PROXY"
        assert len(d["sha256"]) == 64 and "not expert-reviewed" in d["annotation"]
    for fam in load_register().families.values():
        for c in fam.ctqs:
            assert set(c.anchor_sources) <= ids, c.ctq_id
