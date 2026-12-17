"""LangGraph specialist for grouping existing rule-generated recommendations."""

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from domain_contracts.risk import ActionRecommendation, RecommendationStatus


class ActionState(TypedDict, total=False):
    recommendations: list[dict[str, object]]
    action_summary: str


def _summarize(state: ActionState) -> ActionState:
    records = [ActionRecommendation.model_validate(r) for r in state["recommendations"]]
    if any(
        r.status in {RecommendationStatus.APPROVED, RecommendationStatus.REJECTED} for r in records
    ):
        raise ValueError("workflow accepts advisory records only")
    ordered = sorted(records, key=lambda r: (r.priority or 999999, r.recommendation_id))
    items = [
        f"{r.recommendation_id} ({r.action_type.value}, {r.status.value}, "
        f"evidence: {', '.join(r.evidence_ids) or 'none'})"
        for r in ordered
    ]
    return {"action_summary": "Advisory recommendations: " + ("; ".join(items) or "none")}


def build_action_graph() -> Any:
    """Compile the read-only specialist; parent graph owns the checkpointer."""
    builder = StateGraph(ActionState)
    builder.add_node("summarize", _summarize)
    builder.add_edge(START, "summarize")
    builder.add_edge("summarize", END)
    return builder.compile()
