"""Offline, read-only LangGraph routing for P8-WP3.

The graph receives validated contract snapshots. It cannot write formal business state.
An injected language function is used only for cross-module commentary; no provider is wired here.
"""

from collections.abc import Callable
from typing import Any, Literal, Self, TypedDict

from action_recommendation.agents import build_action_graph
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.graph import END, START, StateGraph
from langgraph.types import Command, interrupt
from pydantic import BaseModel, ConfigDict, model_validator
from shortage_risk.agents import build_risk_graph

from domain_contracts.risk import ActionRecommendation, RecommendationStatus
from domain_contracts.shortage import ShortageForecast

TaskKind = Literal["risk", "actions", "cross_module"]
Narrator = Callable[[str, str], str]


class WorkflowRequest(BaseModel):
    """Typed boundary: existing records only, with evidence for every selected task."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    task: TaskKind
    forecast: ShortageForecast | None = None
    recommendations: tuple[ActionRecommendation, ...] = ()
    review_required: bool = False

    @model_validator(mode="after")
    def _validate_route(self) -> Self:
        if self.task in {"risk", "cross_module"} and self.forecast is None:
            raise ValueError("risk and cross-module tasks require a forecast")
        if self.task == "risk" and self.recommendations:
            raise ValueError("risk-only task cannot silently include recommendations")
        if self.task == "actions" and self.forecast is not None:
            raise ValueError("actions-only task cannot silently include a forecast")
        if self.task == "cross_module" and not self.recommendations:
            raise ValueError("cross-module task requires recommendations")
        if (
            self.task == "cross_module"
            and self.forecast is not None
            and any(self.forecast.forecast_id not in r.evidence_ids for r in self.recommendations)
        ):
            raise ValueError("cross-module recommendations must cite the supplied forecast")
        if self.review_required and self.task != "cross_module":
            raise ValueError("review is only available for cross-module commentary")
        if any(
            r.status in {RecommendationStatus.APPROVED, RecommendationStatus.REJECTED}
            for r in self.recommendations
        ):
            raise ValueError("workflow accepts advisory recommendations only")
        return self


class WorkflowState(TypedDict, total=False):
    task: TaskKind
    forecast: dict[str, object]
    recommendations: list[dict[str, object]]
    review_required: bool
    risk_summary: str
    action_summary: str
    commentary: str
    review_status: Literal["ACCEPTED", "REJECTED"]


def build_workflow_graph(
    *, narrator: Narrator | None = None, checkpointer: BaseCheckpointSaver[Any] | None = None
) -> Any:
    """Build direct specialist routes and a cross-module Supervisor.

    The default checkpointer is process-local. A durable saver can be injected later.
    Each invocation must use a unique ``thread_id`` supplied by its trusted caller.
    """
    risk_graph = build_risk_graph()
    action_graph = build_action_graph()

    def risk(state: WorkflowState) -> WorkflowState:
        result = risk_graph.invoke({"forecast": state["forecast"]})
        return {"risk_summary": result["risk_summary"]}

    def actions(state: WorkflowState) -> WorkflowState:
        result = action_graph.invoke({"recommendations": state["recommendations"]})
        return {"action_summary": result["action_summary"]}

    def supervisor(state: WorkflowState) -> WorkflowState:
        if narrator is None:
            raise RuntimeError("cross-module commentary requires an injected language function")
        commentary = narrator(state["risk_summary"], state["action_summary"])
        if not commentary.strip():
            raise ValueError("language function returned empty commentary")
        return {"commentary": commentary}

    def review(state: WorkflowState) -> WorkflowState:
        response = interrupt({"kind": "analysis_review", "commentary": state["commentary"]})
        if not isinstance(response, dict) or type(response.get("accepted")) is not bool:
            raise ValueError("review response requires a boolean accepted field")
        return {"review_status": "ACCEPTED" if response["accepted"] else "REJECTED"}

    def route(state: WorkflowState) -> str:
        return "actions" if state["task"] == "actions" else "risk"

    def after_risk(state: WorkflowState) -> str:
        return "actions" if state["task"] == "cross_module" else END

    def after_actions(state: WorkflowState) -> str:
        return "supervisor" if state["task"] == "cross_module" else END

    def after_supervisor(state: WorkflowState) -> str:
        return "review" if state.get("review_required", False) else END

    builder = StateGraph(WorkflowState)
    builder.add_node("risk", risk)
    builder.add_node("actions", actions)
    builder.add_node("supervisor", supervisor)
    builder.add_node("review", review)
    builder.add_conditional_edges(START, route)
    builder.add_conditional_edges("risk", after_risk)
    builder.add_conditional_edges("actions", after_actions)
    builder.add_conditional_edges("supervisor", after_supervisor)
    builder.add_edge("review", END)
    return builder.compile(checkpointer=checkpointer or InMemorySaver())


def initial_state(request: WorkflowRequest) -> WorkflowState:
    """Serialize validated contracts to checkpoint-safe plain data."""
    state: WorkflowState = {
        "task": request.task,
        "recommendations": [r.model_dump(mode="json") for r in request.recommendations],
        "review_required": request.review_required,
    }
    if request.forecast is not None:
        state["forecast"] = request.forecast.model_dump(mode="json")
    return state


class WorkflowOutcome(BaseModel):
    """Safe advisory response; pending and rejected language is withheld."""

    model_config = ConfigDict(frozen=True, extra="forbid")
    status: Literal["COMPLETE", "PENDING_REVIEW", "REJECTED"]
    risk_summary: str | None = None
    action_summary: str | None = None
    commentary: str | None = None


class WorkflowRunner:
    """Trusted in-process entry; no HTTP or LLM provider is exposed."""

    def __init__(
        self,
        *,
        narrator: Narrator | None = None,
        checkpointer: BaseCheckpointSaver[Any] | None = None,
    ) -> None:
        self._graph = build_workflow_graph(narrator=narrator, checkpointer=checkpointer)

    @staticmethod
    def _config(thread_id: str) -> dict[str, dict[str, str]]:
        if (
            not thread_id
            or len(thread_id) > 128
            or not all(char.isalnum() or char in "._-" for char in thread_id)
        ):
            raise ValueError(
                "thread_id must be 1-128 alphanumeric, dot, underscore or dash characters"
            )
        return {"configurable": {"thread_id": thread_id}}

    @staticmethod
    def _outcome(result: dict[str, Any]) -> WorkflowOutcome:
        if result.get("__interrupt__"):
            return WorkflowOutcome(status="PENDING_REVIEW")
        if result.get("review_status") == "REJECTED":
            return WorkflowOutcome(status="REJECTED")
        return WorkflowOutcome(
            status="COMPLETE",
            risk_summary=result.get("risk_summary"),
            action_summary=result.get("action_summary"),
            commentary=result.get("commentary"),
        )

    def start(self, request: WorkflowRequest, *, thread_id: str) -> WorkflowOutcome:
        config = self._config(thread_id)
        if self._graph.get_state(config).values:
            raise ValueError("thread_id already exists")
        return self._outcome(self._graph.invoke(initial_state(request), config))

    def resume(self, *, thread_id: str, accepted: bool) -> WorkflowOutcome:
        if type(accepted) is not bool:
            raise ValueError("accepted must be boolean")
        config = self._config(thread_id)
        if self._graph.get_state(config).next != ("review",):
            raise ValueError("thread has no pending review")
        return self._outcome(self._graph.invoke(Command(resume={"accepted": accepted}), config))
