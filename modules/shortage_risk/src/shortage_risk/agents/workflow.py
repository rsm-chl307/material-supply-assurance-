"""LangGraph specialist for explaining an existing, validated shortage forecast.

This graph does not run the Monte Carlo engine or change business records.
"""

from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from domain_contracts.shortage import ShortageForecast


class RiskState(TypedDict, total=False):
    forecast: dict[str, object]
    risk_summary: str


def _summarize(state: RiskState) -> RiskState:
    forecast = ShortageForecast.model_validate(state["forecast"])
    return {
        "risk_summary": (
            f"Forecast {forecast.forecast_id}: plant {forecast.plant_id}, material "
            f"{forecast.material_id}; {forecast.risk_band.value} risk, shortage probability "
            f"{forecast.shortage_probability:.1%}, optimistic bound "
            f"{forecast.shortage_probability_optimistic:.1%}; horizon "
            f"{forecast.horizon_end.isoformat()}. "
            f"Evidence is {forecast.provenance.data_origin.value}; "
            f"bands are illustrative, not calibrated."
        )
    }


def build_risk_graph() -> Any:
    """Compile the read-only specialist; parent graph owns the checkpointer."""
    builder = StateGraph(RiskState)
    builder.add_node("summarize", _summarize)
    builder.add_edge(START, "summarize")
    builder.add_edge("summarize", END)
    return builder.compile()
