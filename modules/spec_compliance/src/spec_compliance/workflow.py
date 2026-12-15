"""Structured-requirement approval workflow (PROJECT_SCOPE.md §5.1 steps 4 and 7; P3-WP5).

    DRAFT --review--> REVIEWED --approve--> APPROVED --retire--> RETIRED
      |                  |  \\--send back--> DRAFT
      +--reject--> REJECTED <--reject--+

Rules enforced here (persistence is the backend's job, D3; this is the deterministic logic):

* Agents (LLM) may only CREATE drafts and EDIT drafts. Every transition is a human action.
* A human edit needs a reason. Editing a REVIEWED requirement sends it back to DRAFT (the review
  no longer covers the content). APPROVED / REJECTED / RETIRED requirements are immutable:
  change means retiring and creating a new requirement.
* Four-eyes (default on): the approver must not be the creator or any editor of the content.
  The single-operator demo profile turns it off (ADR-021); a self-approval is then annotated in
  the audit record, so the trail always shows the control was off.
* Every action appends a ``RequirementAudit`` record; history is never rewritten.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

from domain_contracts.provenance import Provenance
from domain_contracts.spec import (
    ActorKind,
    AuditAction,
    RequirementAudit,
    RequirementStatus,
    SpecRequirement,
)
from domain_contracts.transitions import REQUIREMENT_TRANSITIONS, check_transition
from spec_compliance import MODULE_NAME, __version__

S = RequirementStatus
_EDITABLE = frozenset({S.DRAFT, S.REVIEWED})
_IMMUTABLE_FIELDS = frozenset({"requirement_id", "status", "provenance", "schema_version"})


FOUR_EYES_DISABLED_NOTE = "four-eyes disabled (demo profile, ADR-021)"


class WorkflowError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Actor:
    actor_id: str
    kind: ActorKind


@dataclass(slots=True)
class RequirementWorkflow:
    four_eyes: bool = True
    _current: dict[str, SpecRequirement] = field(default_factory=dict)
    _audit: list[RequirementAudit] = field(default_factory=list)

    # ------------------------------------------------------------------ queries
    def get(self, requirement_id: str) -> SpecRequirement:
        try:
            return self._current[requirement_id]
        except KeyError:
            raise WorkflowError(f"unknown requirement {requirement_id}") from None

    def history(self, requirement_id: str) -> list[RequirementAudit]:
        return [a for a in self._audit if a.requirement_id == requirement_id]

    def approved(self) -> list[SpecRequirement]:
        return [r for r in self._current.values() if r.status is S.APPROVED]

    # ------------------------------------------------------------------ commands
    def propose(self, req: SpecRequirement, actor: Actor, at: datetime) -> SpecRequirement:
        if req.requirement_id in self._current:
            raise WorkflowError(f"{req.requirement_id} already exists")
        if req.status is not S.DRAFT:
            raise WorkflowError("new requirements start as DRAFT")
        self._current[req.requirement_id] = req
        self._log(req, AuditAction.CREATE, actor, at)
        return req

    def edit(
        self,
        requirement_id: str,
        changes: dict[str, Any],
        actor: Actor,
        at: datetime,
        reason: str | None = None,
    ) -> SpecRequirement:
        req = self.get(requirement_id)
        if req.status not in _EDITABLE:
            raise WorkflowError(
                f"{requirement_id} is {req.status}: retire it and create a new "
                "requirement instead of editing"
            )
        bad = set(changes) & _IMMUTABLE_FIELDS
        if bad:
            raise WorkflowError(f"fields cannot be edited: {sorted(bad)}")
        if actor.kind is ActorKind.AGENT and req.status is not S.DRAFT:
            raise WorkflowError("agents may edit DRAFT requirements only")
        if actor.kind is ActorKind.HUMAN and not (reason or "").strip():
            raise WorkflowError("a human edit requires a reason")
        changed = tuple(sorted(k for k, v in changes.items() if getattr(req, k) != v))
        if not changed:
            raise WorkflowError("edit changes nothing")
        updated = SpecRequirement.model_validate(req.model_dump() | changes | {"status": S.DRAFT})
        self._current[requirement_id] = updated
        self._log(updated, AuditAction.EDIT, actor, at, changed=changed, reason=reason)
        if req.status is S.REVIEWED:  # the review no longer covers the content
            self._log(
                updated,
                AuditAction.TRANSITION,
                actor,
                at,
                S.REVIEWED,
                S.DRAFT,
                reason=f"content edited: {', '.join(changed)}",
            )
        return updated

    def transition(
        self,
        requirement_id: str,
        target: RequirementStatus,
        actor: Actor,
        at: datetime,
        reason: str | None = None,
    ) -> SpecRequirement:
        req = self.get(requirement_id)
        if actor.kind is not ActorKind.HUMAN:
            raise WorkflowError(f"{actor.kind} cannot change requirement status")
        check_transition("requirement", REQUIREMENT_TRANSITIONS, req.status, target)
        if target in (S.REJECTED, S.RETIRED, S.DRAFT) and not (reason or "").strip():
            raise WorkflowError(f"moving to {target} requires a reason")
        if target is S.APPROVED:
            authors = {
                a.actor_id
                for a in self.history(requirement_id)
                if a.action in (AuditAction.CREATE, AuditAction.EDIT)
            }
            if actor.actor_id in authors:
                if self.four_eyes:
                    raise WorkflowError("four-eyes: the approver authored or edited this content")
                # ADR-021: demo profile only; the audit trail must show the control was off.
                note = f"{FOUR_EYES_DISABLED_NOTE}: self-approval"
                reason = f"{reason}; {note}" if reason else note
        updated = req.model_copy(update={"status": target})
        self._current[requirement_id] = updated
        self._log(updated, AuditAction.TRANSITION, actor, at, req.status, target, reason=reason)
        return updated

    # ------------------------------------------------------------------ internal
    def _log(
        self,
        req: SpecRequirement,
        action: AuditAction,
        actor: Actor,
        at: datetime,
        from_status: RequirementStatus | None = None,
        to_status: RequirementStatus | None = None,
        changed: tuple[str, ...] = (),
        reason: str | None = None,
    ) -> None:
        n = len(self._audit)
        digest = hashlib.sha256(f"{req.requirement_id}|{n}|{at.isoformat()}".encode())
        self._audit.append(
            RequirementAudit(
                audit_id=f"AUD-{digest.hexdigest()[:20]}",
                requirement_id=req.requirement_id,
                action=action,
                actor_id=actor.actor_id,
                actor_kind=actor.kind,
                at=at,
                from_status=from_status,
                to_status=to_status,
                changed_fields=changed,
                reason=reason,
                provenance=Provenance(
                    data_origin=req.provenance.data_origin,
                    generated_by=MODULE_NAME,
                    generator_version=__version__,
                    source_reference=f"requirement:{req.requirement_id}",
                    recorded_at=at,
                ),
            )
        )
