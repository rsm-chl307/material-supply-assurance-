"""P8-WP3 graph tests. All records and language responses are synthetic/offline."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from langgraph.types import Command
from pydantic import ValidationError

from domain_contracts.provenance import DataOrigin, Provenance
from domain_contracts.risk import ActionRecommendation, ActionType, RecommendationStatus
from domain_contracts.shortage import RiskBand, ShortageForecast
from msa_backend.workflows import (
    WorkflowRequest,
    WorkflowRunner,
    build_workflow_graph,
    initial_state,
)

NOW = datetime(2026, 12, 1, tzinfo=UTC)
PROVENANCE = Provenance(
    data_origin=DataOrigin.SYNTHETIC,
    generated_by="test",
    generator_version="1",
    recorded_at=NOW,
)


def forecast() -> ShortageForecast:
    return ShortageForecast(
        forecast_id="F1",
        plant_id="P1",
        material_id="M1",
        unit=None,
        as_of=NOW,
        horizon_end=(NOW + timedelta(days=2)).date(),
        shortage_probability=0.5,
        expected_max_shortfall=2.0,
        expected_shortage_days=1.0,
        first_shortage_p50=(NOW + timedelta(days=1)).date(),
        first_shortage_p10=(NOW + timedelta(days=1)).date(),
        daily_probability=(0.5, 0.5),
        risk_band=RiskBand.HIGH,
        shortage_probability_optimistic=0.2,
        expected_max_shortfall_optimistic=1.0,
        first_shortage_p50_optimistic=(NOW + timedelta(days=1)).date(),
        risk_band_optimistic=RiskBand.LOW,
        is_critical_material=False,
        starting_available=Decimal(0),
        horizon_demand=Decimal(10),
        known_supply=Decimal(0),
        unknown_supply_qty=Decimal(0),
        unknown_supply_lines=0,
        simulations=100,
        random_seed=1,
        model_version="test",
        config_version="test",
        input_version="test",
        provenance=PROVENANCE,
    )


def recommendation() -> ActionRecommendation:
    return ActionRecommendation(
        recommendation_id="R1",
        action_type=ActionType.SUPPLIER_FOLLOW_UP,
        status=RecommendationStatus.DRAFT,
        rationale="Synthetic test rationale",
        evidence_ids=("F1",),
        requires_human_approval=False,
        provenance=PROVENANCE,
    )


def config(thread_id: str) -> dict[str, dict[str, str]]:
    return {"configurable": {"thread_id": thread_id}}


def test_direct_risk_skips_supervisor_and_language() -> None:
    calls: list[str] = []

    def narrator(_risk: str, _actions: str) -> str:
        calls.append("called")
        return "unwanted"

    graph = build_workflow_graph(narrator=narrator)
    result = graph.invoke(
        initial_state(WorkflowRequest(task="risk", forecast=forecast())), config("risk")
    )
    assert "50.0%" in result["risk_summary"]
    assert "commentary" not in result
    assert not calls


def test_direct_actions_skips_supervisor() -> None:
    graph = build_workflow_graph()
    result = graph.invoke(
        initial_state(WorkflowRequest(task="actions", recommendations=(recommendation(),))),
        config("actions"),
    )
    assert "R1" in result["action_summary"]
    assert "risk_summary" not in result


def test_cross_module_supervisor_and_checkpoint_resume() -> None:
    calls: list[tuple[str, str]] = []

    def mock_language(risk: str, actions: str) -> str:
        calls.append((risk, actions))
        return "Mock commentary for review"

    graph = build_workflow_graph(narrator=mock_language)
    request = WorkflowRequest(
        task="cross_module",
        forecast=forecast(),
        recommendations=(recommendation(),),
        review_required=True,
    )
    pending = graph.invoke(initial_state(request), config("cross"))
    assert pending["__interrupt__"]
    assert graph.get_state(config("cross")).next == ("review",)
    assert len(calls) == 1
    accepted = graph.invoke(Command(resume={"accepted": True}), config("cross"))
    assert accepted["review_status"] == "ACCEPTED"
    assert accepted["commentary"] == "Mock commentary for review"
    assert len(calls) == 1  # Supervisor is not rerun on resume.


def test_review_rejection_and_invalid_resume() -> None:
    graph = build_workflow_graph(narrator=lambda _r, _a: "Mock")
    request = WorkflowRequest(
        task="cross_module",
        forecast=forecast(),
        recommendations=(recommendation(),),
        review_required=True,
    )
    graph.invoke(initial_state(request), config("reject"))
    result = graph.invoke(Command(resume={"accepted": False}), config("reject"))
    assert result["review_status"] == "REJECTED"
    graph.invoke(initial_state(request), config("invalid"))
    with pytest.raises(ValueError, match="boolean accepted"):
        graph.invoke(Command(resume={"accepted": "yes"}), config("invalid"))


def test_fail_closed_missing_evidence_and_language() -> None:
    with pytest.raises(ValidationError, match="require a forecast"):
        WorkflowRequest(task="cross_module")
    with pytest.raises(ValidationError, match="cannot silently include"):
        WorkflowRequest(task="risk", forecast=forecast(), recommendations=(recommendation(),))
    with pytest.raises(ValidationError, match="requires recommendations"):
        WorkflowRequest(task="cross_module", forecast=forecast())
    with pytest.raises(ValidationError, match="must cite"):
        WorkflowRequest(
            task="cross_module",
            forecast=forecast(),
            recommendations=(recommendation().model_copy(update={"evidence_ids": ("OTHER",)}),),
        )
    graph = build_workflow_graph()
    with pytest.raises(RuntimeError, match="injected language"):
        graph.invoke(
            initial_state(
                WorkflowRequest(
                    task="cross_module", forecast=forecast(), recommendations=(recommendation(),)
                )
            ),
            config("no-llm"),
        )


def test_runner_withholds_pending_and_rejected_language() -> None:
    runner = WorkflowRunner(narrator=lambda _risk, _actions: "Mock private analysis")
    request = WorkflowRequest(
        task="cross_module",
        forecast=forecast(),
        recommendations=(recommendation(),),
        review_required=True,
    )
    pending = runner.start(request, thread_id="case-1")
    assert pending.status == "PENDING_REVIEW" and pending.commentary is None
    with pytest.raises(ValueError, match="already exists"):
        runner.start(request, thread_id="case-1")
    rejected = runner.resume(thread_id="case-1", accepted=False)
    assert rejected.status == "REJECTED" and rejected.commentary is None
    with pytest.raises(ValueError, match="no pending review"):
        runner.resume(thread_id="case-1", accepted=True)
    runner.start(request, thread_id="case-2")
    accepted = runner.resume(thread_id="case-2", accepted=True)
    assert accepted.status == "COMPLETE" and accepted.commentary == "Mock private analysis"


def test_runner_rejects_invalid_thread_and_nonboolean_review() -> None:
    runner = WorkflowRunner(narrator=lambda _risk, _actions: "Mock")
    request = WorkflowRequest(
        task="cross_module",
        forecast=forecast(),
        recommendations=(recommendation(),),
        review_required=True,
    )
    with pytest.raises(ValueError, match="thread_id"):
        runner.start(request, thread_id="bad/thread")
    runner.start(request, thread_id="valid")
    with pytest.raises(ValueError, match="boolean"):
        runner.resume(thread_id="valid", accepted=1)  # type: ignore[arg-type]
