from __future__ import annotations

from datetime import datetime, timedelta
from decimal import Decimal

import pytest

from conftest import T0, req
from domain_contracts.spec import ActorKind, AuditAction, RequirementStatus
from domain_contracts.transitions import InvalidTransitionError
from spec_compliance.workflow import Actor, RequirementWorkflow, WorkflowError

S = RequirementStatus
AGENT = Actor("extractor-agent", ActorKind.AGENT)
ALICE = Actor("alice", ActorKind.HUMAN)  # reviewer
BOB = Actor("bob", ActorKind.HUMAN)  # approver
RID = "REQ-glass.thickness"


def t(minutes: int) -> datetime:
    return T0 + timedelta(minutes=minutes)


@pytest.fixture
def wf() -> RequirementWorkflow:
    w = RequirementWorkflow()
    w.propose(req(status=S.DRAFT), AGENT, t(0))
    return w


def test_happy_path_and_audit(wf: RequirementWorkflow) -> None:
    wf.edit(RID, {"tol_plus": Decimal("0.3")}, ALICE, t(1), reason="clause says +0.3")
    wf.transition(RID, S.REVIEWED, ALICE, t(2))
    wf.transition(RID, S.APPROVED, BOB, t(3))
    assert wf.get(RID).status is S.APPROVED and [r.requirement_id for r in wf.approved()] == [RID]
    actions = [(a.action, a.to_status, a.actor_id) for a in wf.history(RID)]
    assert actions == [
        (AuditAction.CREATE, None, "extractor-agent"),
        (AuditAction.EDIT, None, "alice"),
        (AuditAction.TRANSITION, S.REVIEWED, "alice"),
        (AuditAction.TRANSITION, S.APPROVED, "bob"),
    ]
    assert wf.history(RID)[1].changed_fields == ("tol_plus",)


def test_agents_cannot_review_or_approve(wf: RequirementWorkflow) -> None:
    with pytest.raises(WorkflowError):
        wf.transition(RID, S.REVIEWED, AGENT, t(1))
    wf.transition(RID, S.REVIEWED, ALICE, t(1))
    with pytest.raises(WorkflowError, match="agents may edit DRAFT"):
        wf.edit(RID, {"tol_plus": Decimal("0.3")}, AGENT, t(2))


def test_no_skipping_review(wf: RequirementWorkflow) -> None:
    with pytest.raises(InvalidTransitionError):
        wf.transition(RID, S.APPROVED, BOB, t(1))


def test_four_eyes(wf: RequirementWorkflow) -> None:
    wf.edit(RID, {"tol_plus": Decimal("0.3")}, BOB, t(1), reason="fix")
    wf.transition(RID, S.REVIEWED, ALICE, t(2))
    with pytest.raises(WorkflowError, match="four-eyes"):
        wf.transition(RID, S.APPROVED, BOB, t(3))
    wf.transition(RID, S.APPROVED, ALICE, t(3))  # alice reviewed but did not author content


def test_four_eyes_can_be_disabled() -> None:
    w = RequirementWorkflow(four_eyes=False)
    w.propose(req(status=S.DRAFT), BOB, t(0))
    w.transition(RID, S.REVIEWED, BOB, t(1))
    assert w.transition(RID, S.APPROVED, BOB, t(2)).status is S.APPROVED
    note = w.history(RID)[-1].reason or ""
    assert "four-eyes disabled" in note and "self-approval" in note


def test_four_eyes_off_still_unannotated_for_independent_approver() -> None:
    w = RequirementWorkflow(four_eyes=False)
    w.propose(req(status=S.DRAFT), AGENT, t(0))
    w.transition(RID, S.REVIEWED, ALICE, t(1))
    w.transition(RID, S.APPROVED, BOB, t(2))
    assert w.history(RID)[-1].reason is None


def test_human_edit_requires_reason_and_resets_review(wf: RequirementWorkflow) -> None:
    wf.transition(RID, S.REVIEWED, ALICE, t(1))
    with pytest.raises(WorkflowError, match="reason"):
        wf.edit(RID, {"tol_plus": Decimal("0.3")}, ALICE, t(2))
    wf.edit(RID, {"tol_plus": Decimal("0.3")}, ALICE, t(2), reason="supplier clarification")
    assert wf.get(RID).status is S.DRAFT
    assert wf.history(RID)[-1].from_status is S.REVIEWED


def test_approved_is_immutable(wf: RequirementWorkflow) -> None:
    wf.transition(RID, S.REVIEWED, ALICE, t(1))
    wf.transition(RID, S.APPROVED, BOB, t(2))
    with pytest.raises(WorkflowError, match="retire"):
        wf.edit(RID, {"tol_plus": Decimal("0.3")}, BOB, t(3), reason="x")
    with pytest.raises(WorkflowError, match="reason"):
        wf.transition(RID, S.RETIRED, BOB, t(3))
    assert wf.transition(RID, S.RETIRED, BOB, t(3), reason="superseded by v3").status is (S.RETIRED)


def test_edits_are_validated(wf: RequirementWorkflow) -> None:
    with pytest.raises(ValueError):  # would create an empty interval / wrong shape
        wf.edit(RID, {"tol_plus": None}, ALICE, t(1), reason="x")
    with pytest.raises(WorkflowError, match="cannot be edited"):
        wf.edit(RID, {"status": S.APPROVED}, ALICE, t(1), reason="x")
    with pytest.raises(WorkflowError, match="changes nothing"):
        wf.edit(RID, {"tol_plus": Decimal("0.2")}, ALICE, t(1), reason="x")
    assert len(wf.history(RID)) == 1  # failed edits leave no trace and no change


def test_propose_rules(wf: RequirementWorkflow) -> None:
    with pytest.raises(WorkflowError, match="exists"):
        wf.propose(req(status=S.DRAFT), AGENT, t(1))
    with pytest.raises(WorkflowError, match="DRAFT"):
        wf.propose(req(requirement_id="REQ-2"), AGENT, t(1))  # status APPROVED
