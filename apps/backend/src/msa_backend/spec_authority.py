"""Backend-only specification approval and authoritative verdict writes (P8-WP2)."""

from __future__ import annotations

import hashlib
import json
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from psycopg import Connection
from psycopg.types.json import Jsonb

from domain_contracts.provenance import DataOrigin
from domain_contracts.spec import (
    ActorKind,
    ComplianceCheck,
    ComplianceOutcome,
    ComplianceVerdict,
    RequirementStatus,
    SpecRequirement,
)
from msa_backend.settings import Settings


class AuthorityError(ValueError):
    """A business-state transition failed closed."""


@dataclass(frozen=True, slots=True)
class Principal:
    """Trusted identity supplied by an authenticated internal caller, never an HTTP body."""

    actor_id: str
    kind: ActorKind
    roles: frozenset[str] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        if not self.actor_id.strip():
            raise AuthorityError("actor_id is required")


def _aware(at: datetime) -> None:
    if at.tzinfo is None or at.utcoffset() is None:
        raise AuthorityError("an aware timestamp is required")


def _digest(payload: dict[str, Any]) -> str:
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(encoded.encode()).hexdigest()


def _synthetic_only_in_dev(conn: Connection[Any], origin: DataOrigin) -> None:
    row = conn.execute("SELECT current_database()").fetchone()
    if row is not None and row[0] == "msa_dev" and origin is not DataOrigin.SYNTHETIC:
        raise AuthorityError("msa_dev accepts SYNTHETIC business records only")


def _audit(
    conn: Connection[Any],
    *,
    at: datetime,
    principal: Principal,
    action: str,
    entity_type: str,
    entity_id: str,
    origin: DataOrigin,
    before: dict[str, Any] | None = None,
    after: dict[str, Any] | None = None,
    reason: str | None = None,
    annotations: dict[str, Any] | None = None,
) -> None:
    conn.execute(
        """INSERT INTO audit.event
           (occurred_at,actor_kind,actor_id,action,entity_type,entity_id,
            before,after,reason,annotations,data_origin)
           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
        (
            at,
            principal.kind.value,
            principal.actor_id,
            action,
            entity_type,
            entity_id,
            Jsonb(before) if before is not None else None,
            Jsonb(after) if after is not None else None,
            reason,
            Jsonb(annotations or {}),
            origin.value,
        ),
    )


def submit_spec_draft(
    conn: Connection[Any],
    requirement: SpecRequirement,
    *,
    principal: Principal,
    unresolved_rows: int,
    at: datetime,
) -> None:
    """Store a non-authoritative draft. Public writers have no core/audit access."""

    _aware(at)
    if requirement.status is not RequirementStatus.DRAFT:
        raise AuthorityError("new requirement must be DRAFT")
    if unresolved_rows < 0:
        raise AuthorityError("unresolved_rows must be non-negative")
    if principal.kind not in (ActorKind.HUMAN, ActorKind.AGENT):
        raise AuthorityError("draft author must be a human or agent")
    with conn.transaction():
        _synthetic_only_in_dev(conn, requirement.provenance.data_origin)
        conn.execute(
            """INSERT INTO work.spec_requirement_draft
               (requirement_id,payload,data_origin,unresolved_rows,created_by,created_kind,created_at)
               VALUES (%s,%s,%s,%s,%s,%s,%s)""",
            (
                requirement.requirement_id,
                Jsonb(requirement.model_dump(mode="json")),
                requirement.provenance.data_origin.value,
                unresolved_rows,
                principal.actor_id,
                principal.kind.value,
                at,
            ),
        )


def review_spec_draft(
    conn: Connection[Any], requirement_id: str, *, principal: Principal, at: datetime
) -> None:
    """A human records review of the exact current draft payload."""

    _aware(at)
    if principal.kind is not ActorKind.HUMAN:
        raise AuthorityError("only a human may review")
    with conn.transaction():
        row = conn.execute(
            """SELECT payload,data_origin,approved_at FROM work.spec_requirement_draft
               WHERE requirement_id=%s FOR UPDATE""",
            (requirement_id,),
        ).fetchone()
        if row is None or row[2] is not None:
            raise AuthorityError("draft missing or already approved")
        requirement = SpecRequirement.model_validate(row[0])
        if requirement.status is not RequirementStatus.DRAFT:
            raise AuthorityError("review requires DRAFT")
        digest = _digest(row[0])
        conn.execute(
            """UPDATE work.spec_requirement_draft
               SET reviewed_by=%s,reviewed_at=%s,reviewed_payload_hash=%s
               WHERE requirement_id=%s""",
            (principal.actor_id, at, digest, requirement_id),
        )
        _audit(
            conn,
            at=at,
            principal=principal,
            action="REVIEW",
            entity_type="spec_requirement",
            entity_id=requirement_id,
            origin=DataOrigin(row[1]),
            after={"draft_sha256": digest},
        )


def approve_spec_draft(
    conn: Connection[Any],
    requirement_id: str,
    *,
    principal: Principal,
    at: datetime,
    settings: Settings,
    reason: str | None = None,
) -> SpecRequirement:
    """Validate and promote a reviewed draft in one audited transaction."""

    _aware(at)
    if principal.kind is not ActorKind.HUMAN:
        raise AuthorityError("only a human may approve")
    with conn.transaction():
        row = conn.execute(
            """SELECT payload,data_origin,unresolved_rows,created_by,created_kind,
                      reviewed_payload_hash,approved_at
               FROM work.spec_requirement_draft WHERE requirement_id=%s FOR UPDATE""",
            (requirement_id,),
        ).fetchone()
        if row is None or row[6] is not None:
            raise AuthorityError("draft missing or already approved")
        payload, raw_origin, unresolved_rows, created_by, created_kind, reviewed_hash, _ = row
        origin = DataOrigin(raw_origin)
        _synthetic_only_in_dev(conn, origin)
        if reviewed_hash is None or reviewed_hash != _digest(payload):
            raise AuthorityError("current draft has not been reviewed")
        self_approval = created_kind == ActorKind.HUMAN.value and created_by == principal.actor_id
        if self_approval and settings.four_eyes:
            raise AuthorityError("four-eyes: author cannot approve own requirement")
        draft = SpecRequirement.model_validate(payload)
        if (
            draft.status is not RequirementStatus.DRAFT
            or draft.provenance.data_origin is not origin
        ):
            raise AuthorityError("draft status or origin mismatch")
        approved = draft.model_copy(update={"status": RequirementStatus.APPROVED})
        conn.execute(
            """INSERT INTO core.spec_requirement
               (requirement_id,payload,data_origin,source_draft_id,unresolved_rows,approved_by,approved_at)
               VALUES (%s,%s,%s,%s,%s,%s,%s)""",
            (
                requirement_id,
                Jsonb(approved.model_dump(mode="json")),
                origin.value,
                requirement_id,
                unresolved_rows,
                principal.actor_id,
                at,
            ),
        )
        conn.execute(
            "UPDATE work.spec_requirement_draft SET approved_at=%s WHERE requirement_id=%s",
            (at, requirement_id),
        )
        note = (
            "four-eyes disabled (demo profile, ADR-021): self-approval" if self_approval else None
        )
        _audit(
            conn,
            at=at,
            principal=principal,
            action="APPROVE",
            entity_type="spec_requirement",
            entity_id=requirement_id,
            origin=origin,
            before=payload,
            after=approved.model_dump(mode="json"),
            reason=reason,
            annotations={"note": note} if note else None,
        )
        return approved


def validate_verdict(
    verdict: ComplianceVerdict,
    checks: tuple[ComplianceCheck, ...],
    *,
    approved_requirement_ids: frozenset[str],
    incomplete_source: bool,
    approved_requirement_attributes: dict[str, tuple[str, bool]] | None = None,
) -> None:
    """Reconcile aggregate results and enforce the incomplete-SPEC PASS cap."""

    if not checks or not approved_requirement_ids:
        raise AuthorityError("verdict requires approved requirements and checks")
    if len({c.check_id for c in checks}) != len(checks):
        raise AuthorityError("duplicate check id")
    if len({c.requirement_id for c in checks}) != len(checks):
        raise AuthorityError("duplicate requirement check")
    if set(verdict.check_ids) != {c.check_id for c in checks} or len(verdict.check_ids) != len(
        checks
    ):
        raise AuthorityError("verdict check ids mismatch")
    if {c.requirement_id for c in checks} != approved_requirement_ids:
        raise AuthorityError("verdict must cover every approved requirement in the spec version")
    if approved_requirement_attributes is not None and any(
        approved_requirement_attributes.get(c.requirement_id) != (c.parameter, c.is_critical)
        for c in checks
    ):
        raise AuthorityError("check parameter or criticality differs from approved requirement")
    if any(
        c.rule_engine_version != verdict.rule_engine_version
        or any(e.document_id not in verdict.document_ids for e in c.evidence)
        for c in checks
    ):
        raise AuthorityError("check engine or evidence document differs from verdict")
    if any(
        c.requirement_id not in approved_requirement_ids
        or c.spec_id != verdict.spec_id
        or c.spec_version != verdict.spec_version
        or c.provenance.data_origin is not verdict.provenance.data_origin
        for c in checks
    ):
        raise AuthorityError("check references an unapproved or mismatched requirement")
    counts = Counter(c.outcome for c in checks)
    if dict(counts) != verdict.counts:
        raise AuthorityError("verdict counts mismatch")
    critical = {
        c.requirement_id
        for c in checks
        if c.is_critical
        and c.outcome not in (ComplianceOutcome.PASS, ComplianceOutcome.INFORMATIONAL)
    }
    if set(verdict.critical_not_passed) != critical:
        raise AuthorityError("verdict critical failures mismatch")
    judged = [c.outcome for c in checks if c.outcome is not ComplianceOutcome.INFORMATIONAL]
    if ComplianceOutcome.FAIL in judged:
        expected = ComplianceOutcome.FAIL
    elif not judged or any(
        outcome in (ComplianceOutcome.UNKNOWN, ComplianceOutcome.NEEDS_REVIEW) for outcome in judged
    ):
        expected = ComplianceOutcome.NEEDS_REVIEW
    else:
        expected = ComplianceOutcome.PASS
    if expected is ComplianceOutcome.PASS and incomplete_source:
        expected = ComplianceOutcome.NEEDS_REVIEW
    if verdict.outcome is not expected:
        raise AuthorityError(
            "verdict outcome violates deterministic aggregate or incomplete-SPEC cap"
        )


def store_compliance_verdict(
    conn: Connection[Any],
    verdict: ComplianceVerdict,
    checks: tuple[ComplianceCheck, ...],
    *,
    principal: Principal,
    at: datetime,
) -> None:
    """QA-only authoritative write, with inputs and audit in the same transaction."""

    _aware(at)
    if principal.kind is not ActorKind.HUMAN or "QA" not in principal.roles:
        raise AuthorityError("formal compliance verdict requires a QA human")
    with conn.transaction():
        _synthetic_only_in_dev(conn, verdict.provenance.data_origin)
        rows = conn.execute(
            """SELECT requirement_id,unresolved_rows,payload FROM core.spec_requirement
               WHERE payload->>'spec_id'=%s AND payload->>'spec_version'=%s
                 AND data_origin=%s""",
            (verdict.spec_id, verdict.spec_version, verdict.provenance.data_origin.value),
        ).fetchall()
        validate_verdict(
            verdict,
            checks,
            approved_requirement_ids=frozenset(row[0] for row in rows),
            incomplete_source=any(row[1] > 0 for row in rows),
            approved_requirement_attributes={
                row[0]: (row[2]["parameter"], row[2]["is_critical"]) for row in rows
            },
        )
        incomplete = any(row[1] > 0 for row in rows)
        conn.execute(
            """INSERT INTO core.compliance_verdict
               (verdict_id,payload,checks,outcome,data_origin,incomplete_source,decided_by,decided_at)
               VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
            (
                verdict.verdict_id,
                Jsonb(verdict.model_dump(mode="json")),
                Jsonb([c.model_dump(mode="json") for c in checks]),
                verdict.outcome.value,
                verdict.provenance.data_origin.value,
                incomplete,
                principal.actor_id,
                at,
            ),
        )
        _audit(
            conn,
            at=at,
            principal=principal,
            action="FORMAL_VERDICT",
            entity_type="compliance_verdict",
            entity_id=verdict.verdict_id,
            origin=verdict.provenance.data_origin,
            after=verdict.model_dump(mode="json"),
            annotations={"incomplete_source": incomplete},
        )
