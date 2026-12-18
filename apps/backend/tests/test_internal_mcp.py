"""Internal MCP-shaped tool contracts and backend write boundary."""

import json
from datetime import UTC, datetime
from decimal import Decimal

from domain_contracts.logistics import Shipment, ShipmentStatus, TransportMode
from domain_contracts.master import MaterialFamily
from domain_contracts.provenance import DataOrigin, Provenance
from domain_contracts.spec import ActorKind, MeasureUnit, SpecRequirement, ValueKind
from msa_backend.internal_mcp import InternalMCPTools
from msa_backend.spec_authority import Principal

NOW = datetime(2026, 12, 18, tzinfo=UTC)
PROVENANCE = Provenance(
    data_origin=DataOrigin.SYNTHETIC,
    generated_by="internal-mcp-test",
    generator_version="1",
    recorded_at=NOW,
)


def requirement() -> SpecRequirement:
    return SpecRequirement(
        requirement_id="REQ-1",
        spec_id="SPEC-1",
        spec_version="1",
        family=MaterialFamily.SOLAR_GLASS,
        parameter="glass.thickness",
        value_kind=ValueKind.MIN,
        unit=MeasureUnit.MILLIMETER,
        lower=Decimal("3"),
        is_critical=True,
        clause_ref="SPEC-1 v1 §1",
        provenance=PROVENANCE,
    )


def test_tool_discovery_and_trusted_read() -> None:
    shipment = Shipment(
        shipment_id="S-1",
        supplier_id="SUP-1",
        destination_plant_id="P-1",
        mode=TransportMode.OCEAN,
        status=ShipmentStatus.BOOKED,
        provenance=PROVENANCE,
    )
    host = InternalMCPTools(
        principal=Principal("agent", ActorKind.AGENT), shipments={"S-1": shipment}, forecasts={}
    )
    tools = host.list_tools()
    assert {tool["name"] for tool in tools} == {
        "get_shipment_status",
        "get_material_shortage_risk",
        "submit_spec_draft",
    }
    assert all("inputSchema" in tool for tool in tools)
    found = host.call_tool("get_shipment_status", {"shipment_id": "S-1"})
    assert not found["isError"]
    assert json.loads(found["content"][0]["text"])["shipment_id"] == "S-1"
    assert host.call_tool("get_shipment_status", {"shipment_id": "missing"})["isError"]
    assert host.call_tool("get_shipment_status", {"shipment_id": "S-1", "admin": True})["isError"]


def test_controlled_write_is_draft_only_and_requires_trusted_agent_role() -> None:
    calls: list[str] = []

    def backend_write(
        req: SpecRequirement, principal: Principal, unresolved: int, at: datetime
    ) -> None:
        assert principal.actor_id == "agent-1"
        assert unresolved == 0 and at.tzinfo is not None
        calls.append(req.requirement_id)

    payload = {"requirement": requirement().model_dump(mode="json"), "unresolved_rows": 0}
    no_role = InternalMCPTools(
        principal=Principal("agent-1", ActorKind.AGENT),
        shipments={},
        forecasts={},
        draft_writer=backend_write,
    )
    assert no_role.call_tool("submit_spec_draft", payload)["isError"]
    assert calls == []
    host = InternalMCPTools(
        principal=Principal("agent-1", ActorKind.AGENT, frozenset({"SPEC_DRAFT_WRITER"})),
        shipments={},
        forecasts={},
        draft_writer=backend_write,
    )
    assert not host.call_tool("submit_spec_draft", payload)["isError"]
    assert calls == ["REQ-1"]
    assert host.call_tool("submit_spec_draft", {**payload, "unresolved_rows": -1})["isError"]
    assert host.call_tool("submit_spec_draft", {**payload, "principal": "admin"})["isError"]
    assert calls == ["REQ-1"]
    unavailable = InternalMCPTools(
        principal=Principal("agent-1", ActorKind.AGENT, frozenset({"SPEC_DRAFT_WRITER"})),
        shipments={},
        forecasts={},
    )
    assert unavailable.call_tool("submit_spec_draft", payload)["isError"]
