"""Internal MCP-shaped tool contract; no listener, transport or public endpoint."""

from __future__ import annotations

import json
from collections.abc import Callable, Mapping
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from typing import Any

from psycopg import Connection
from pydantic import BaseModel, ConfigDict, Field

from domain_contracts.logistics import Shipment
from domain_contracts.shortage import ShortageForecast
from domain_contracts.spec import ActorKind, RequirementStatus, SpecRequirement
from msa_backend.spec_authority import AuthorityError, Principal, submit_spec_draft

DraftWriter = Callable[[SpecRequirement, Principal, int, datetime], None]


def backend_draft_writer(
    connect: Callable[[], AbstractContextManager[Connection[Any]]],
) -> DraftWriter:
    """Bind the controlled write to the existing backend validation service."""

    def write(
        requirement: SpecRequirement, principal: Principal, unresolved: int, at: datetime
    ) -> None:
        with connect() as conn:
            submit_spec_draft(
                conn, requirement, principal=principal, unresolved_rows=unresolved, at=at
            )

    return write


class ShipmentLookup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    shipment_id: str = Field(min_length=1)


class ShortageLookup(BaseModel):
    model_config = ConfigDict(extra="forbid")
    forecast_id: str = Field(min_length=1)


class DraftSubmission(BaseModel):
    model_config = ConfigDict(extra="forbid")
    requirement: SpecRequirement
    unresolved_rows: int = Field(ge=0)


class InternalMCPTools:
    """Trusted in-process host; principal and indexes never come from tool arguments."""

    def __init__(
        self,
        *,
        principal: Principal,
        shipments: Mapping[str, Shipment],
        forecasts: Mapping[str, ShortageForecast],
        draft_writer: DraftWriter | None = None,
    ) -> None:
        self._principal = principal
        self._shipments = shipments
        self._forecasts = forecasts
        self._draft_writer = draft_writer

    @staticmethod
    def list_tools() -> list[dict[str, Any]]:
        return [
            {
                "name": name,
                "description": description,
                "inputSchema": schema.model_json_schema(),
            }
            for name, description, schema in (
                ("get_shipment_status", "Read a trusted shipment snapshot", ShipmentLookup),
                (
                    "get_material_shortage_risk",
                    "Read a validated shortage forecast",
                    ShortageLookup,
                ),
                (
                    "submit_spec_draft",
                    "Submit a non-authoritative specification draft",
                    DraftSubmission,
                ),
            )
        ]

    def call_tool(self, name: str, arguments: Mapping[str, Any]) -> dict[str, Any]:
        """MCP tools/call-compatible content. Errors carry isError and no private detail."""
        try:
            if name == "get_shipment_status":
                shipment_request = ShipmentLookup.model_validate(arguments)
                shipment = self._shipments.get(shipment_request.shipment_id)
                if shipment is None:
                    raise AuthorityError("shipment unavailable")
                payload = shipment.model_dump(mode="json")
            elif name == "get_material_shortage_risk":
                shortage_request = ShortageLookup.model_validate(arguments)
                forecast = self._forecasts.get(shortage_request.forecast_id)
                if forecast is None:
                    raise AuthorityError("forecast unavailable")
                payload = forecast.model_dump(mode="json")
            elif name == "submit_spec_draft":
                draft_request = DraftSubmission.model_validate(arguments)
                if (
                    self._principal.kind is not ActorKind.AGENT
                    or "SPEC_DRAFT_WRITER" not in self._principal.roles
                ):
                    raise AuthorityError("draft writer role required")
                if draft_request.requirement.status is not RequirementStatus.DRAFT:
                    raise AuthorityError("only DRAFT may be submitted")
                if self._draft_writer is None:
                    raise AuthorityError("backend draft writer is unavailable")
                self._draft_writer(
                    draft_request.requirement,
                    self._principal,
                    draft_request.unresolved_rows,
                    datetime.now(UTC),
                )
                payload = {
                    "requirement_id": draft_request.requirement.requirement_id,
                    "status": "DRAFT",
                }
            else:
                raise AuthorityError("unknown tool")
            return {"content": [{"type": "text", "text": json.dumps(payload)}], "isError": False}
        except (AuthorityError, ValueError):
            return {
                "content": [{"type": "text", "text": "tool call rejected"}],
                "isError": True,
            }
