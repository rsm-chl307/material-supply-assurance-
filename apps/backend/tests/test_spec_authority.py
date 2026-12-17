"""P8-WP2: synthetic-only authority boundary and local database permissions."""

from __future__ import annotations

import os
from datetime import UTC, datetime
from decimal import Decimal
from uuid import uuid4

import psycopg
import pytest

from domain_contracts.master import MaterialFamily
from domain_contracts.provenance import DataOrigin, Provenance
from domain_contracts.spec import (
    ActorKind,
    ComplianceCheck,
    ComplianceOutcome,
    ComplianceVerdict,
    EvidenceRef,
    MeasureUnit,
    ReasonCode,
    SpecRequirement,
    ValueKind,
)
from msa_backend.settings import Environment, Settings
from msa_backend.spec_authority import (
    AuthorityError,
    Principal,
    approve_spec_draft,
    review_spec_draft,
    store_compliance_verdict,
    submit_spec_draft,
    validate_verdict,
)

APP_URL = os.environ.get("MSA_DATABASE_URL")
OWNER_URL = os.environ.get("MSA_MIGRATOR_DATABASE_URL")
needs_db = pytest.mark.skipif(not (APP_URL and OWNER_URL), reason="local DB opt-in")
NOW = datetime(2026, 12, 17, tzinfo=UTC)
AGENT = Principal("agent-test", ActorKind.AGENT)
QA = Principal("qa-test", ActorKind.HUMAN, frozenset({"QA"}))
APPROVER = Principal("approver-test", ActorKind.HUMAN)


def _provenance() -> Provenance:
    return Provenance(
        data_origin=DataOrigin.SYNTHETIC,
        generated_by="authority-test",
        generator_version="1",
        recorded_at=NOW,
    )


def _requirement(identifier: str) -> SpecRequirement:
    return SpecRequirement(
        requirement_id=identifier,
        spec_id="SPEC-TEST",
        spec_version="1",
        family=MaterialFamily.SOLAR_GLASS,
        parameter="glass.thickness",
        value_kind=ValueKind.MIN,
        unit=MeasureUnit.MILLIMETER,
        lower=Decimal("3"),
        is_critical=True,
        clause_ref="SPEC-TEST v1 §1",
        provenance=_provenance(),
    )


def _check(req_id: str) -> ComplianceCheck:
    return ComplianceCheck(
        check_id=f"CHECK-{req_id}",
        requirement_id=req_id,
        spec_id="SPEC-TEST",
        spec_version="1",
        parameter="glass.thickness",
        is_critical=True,
        outcome=ComplianceOutcome.PASS,
        reason=ReasonCode.WITHIN_LIMITS,
        measured_value=Decimal("3.2"),
        unit=MeasureUnit.MILLIMETER,
        evidence=(EvidenceRef(document_id="DOC-TEST", page=1),),
        rule_engine_version="test-1",
        provenance=_provenance(),
    )


def _verdict(check: ComplianceCheck, outcome: ComplianceOutcome) -> ComplianceVerdict:
    return ComplianceVerdict(
        verdict_id=f"VERDICT-{check.requirement_id}",
        material_id="MAT-TEST",
        supplier_id="SUP-TEST",
        document_ids=("DOC-TEST",),
        spec_id="SPEC-TEST",
        spec_version="1",
        outcome=outcome,
        check_ids=(check.check_id,),
        counts={ComplianceOutcome.PASS: 1},
        evaluated_at=NOW,
        rule_engine_version="test-1",
        provenance=_provenance(),
    )


def test_verdict_requires_every_approved_requirement() -> None:
    check = _check("REQ-ONE")
    with pytest.raises(AuthorityError, match="every approved requirement"):
        validate_verdict(
            _verdict(check, ComplianceOutcome.PASS),
            (check,),
            approved_requirement_ids=frozenset({"REQ-ONE", "REQ-OMITTED"}),
            incomplete_source=False,
        )


def test_incomplete_spec_caps_pass() -> None:
    check = _check("REQ-ONE")
    with pytest.raises(AuthorityError, match="incomplete-SPEC cap"):
        validate_verdict(
            _verdict(check, ComplianceOutcome.PASS),
            (check,),
            approved_requirement_ids=frozenset({"REQ-ONE"}),
            incomplete_source=True,
        )
    validate_verdict(
        _verdict(check, ComplianceOutcome.NEEDS_REVIEW),
        (check,),
        approved_requirement_ids=frozenset({"REQ-ONE"}),
        incomplete_source=True,
    )


def test_system_cannot_submit_draft() -> None:
    with pytest.raises(AuthorityError, match="human or agent"):
        submit_spec_draft(
            None,  # type: ignore[arg-type]
            _requirement("REQ-ONE"),
            principal=Principal("system-test", ActorKind.SYSTEM),
            unresolved_rows=0,
            at=NOW,
        )


def test_verdict_rejects_mismatched_criticality_and_evidence() -> None:
    check = _check("REQ-ONE")
    verdict = _verdict(check, ComplianceOutcome.PASS)
    with pytest.raises(AuthorityError, match="criticality"):
        validate_verdict(
            verdict,
            (check,),
            approved_requirement_ids=frozenset({"REQ-ONE"}),
            incomplete_source=False,
            approved_requirement_attributes={"REQ-ONE": ("glass.thickness", False)},
        )
    with pytest.raises(AuthorityError, match="evidence document"):
        validate_verdict(
            verdict,
            (check.model_copy(update={"evidence": (EvidenceRef(document_id="OTHER", page=1),)}),),
            approved_requirement_ids=frozenset({"REQ-ONE"}),
            incomplete_source=False,
        )


@needs_db
def test_local_db_authority_flow_and_rollback() -> None:
    assert APP_URL
    req_id = f"REQ-{uuid4().hex}"
    with psycopg.connect(APP_URL, connect_timeout=3) as conn:
        conn.execute("SELECT 1")  # outer transaction; service transactions become savepoints
        try:
            submit_spec_draft(
                conn, _requirement(req_id), principal=AGENT, unresolved_rows=0, at=NOW
            )
            with pytest.raises(AuthorityError, match="only a human"):
                review_spec_draft(conn, req_id, principal=AGENT, at=NOW)
            review_spec_draft(conn, req_id, principal=QA, at=NOW)
            with pytest.raises(AuthorityError, match="only a human"):
                approve_spec_draft(conn, req_id, principal=AGENT, at=NOW, settings=Settings())
            approved = approve_spec_draft(
                conn, req_id, principal=APPROVER, at=NOW, settings=Settings()
            )
            assert approved.status.value == "APPROVED"
            check = _check(req_id)
            verdict = _verdict(check, ComplianceOutcome.PASS)
            with pytest.raises(AuthorityError, match="QA human"):
                store_compliance_verdict(conn, verdict, (check,), principal=APPROVER, at=NOW)
            store_compliance_verdict(conn, verdict, (check,), principal=QA, at=NOW)
            assert conn.execute(
                "SELECT count(*) FROM audit.event WHERE entity_id IN (%s,%s)",
                (req_id, verdict.verdict_id),
            ).fetchone() == (3,)
        finally:
            conn.rollback()


@needs_db
def test_local_db_agent_role_has_no_core_or_audit_write() -> None:
    assert OWNER_URL
    with psycopg.connect(OWNER_URL, connect_timeout=3) as conn:
        for table in ("core.spec_requirement", "core.compliance_verdict", "audit.event"):
            assert conn.execute(
                "SELECT has_table_privilege('msa_agent_rw', %s, 'INSERT')", (table,)
            ).fetchone() == (False,)
        assert conn.execute(
            "SELECT has_column_privilege('msa_agent_rw', 'work.spec_requirement_draft', "
            "'payload', 'INSERT')"
        ).fetchone() == (True,)
        assert conn.execute(
            "SELECT has_column_privilege('msa_agent_rw', 'work.spec_requirement_draft', "
            "'approved_at', 'INSERT')"
        ).fetchone() == (False,)


@needs_db
def test_four_eyes_blocks_author_approval() -> None:
    assert APP_URL
    req_id = f"REQ-{uuid4().hex}"
    with psycopg.connect(APP_URL, connect_timeout=3) as conn:
        conn.execute("SELECT 1")
        try:
            submit_spec_draft(conn, _requirement(req_id), principal=QA, unresolved_rows=0, at=NOW)
            review_spec_draft(conn, req_id, principal=QA, at=NOW)
            with pytest.raises(AuthorityError, match="four-eyes"):
                approve_spec_draft(conn, req_id, principal=QA, at=NOW, settings=Settings())
            approved = approve_spec_draft(
                conn,
                req_id,
                principal=QA,
                at=NOW,
                settings=Settings(env=Environment.DEMO, four_eyes=False),
            )
            assert approved.status.value == "APPROVED"
        finally:
            conn.rollback()
