"""Fail-closed manual/CSV milestone intake endpoint (P5-WP4)."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import AbstractContextManager
from datetime import UTC, datetime
from typing import Annotated, Any

import psycopg
from fastapi import APIRouter, Depends, Request
from psycopg import Connection
from pydantic import BaseModel, Field, model_validator

from domain_contracts.provenance import DataOrigin
from msa_backend.dependencies import SettingsDep
from msa_backend.errors import ApiError
from msa_backend.milestone_authority import TrustedMilestoneContext, persist_milestones
from msa_backend.milestones import read_milestone_csv
from msa_backend.spec_authority import AuthorityError, Principal

router = APIRouter(prefix="/milestones", tags=["milestones"])
ContextProvider = Callable[[], TrustedMilestoneContext]
PrincipalProvider = Callable[[], Principal]
ConnectionFactory = Callable[[str], AbstractContextManager[Connection[Any]]]


class MilestoneIntakeRequest(BaseModel):
    rows: list[dict[str, str]] | None = Field(default=None, max_length=1000)
    csv_text: str | None = Field(default=None, max_length=1_000_000)
    data_origin: DataOrigin
    generated_by: str | None = None
    generator_version: str | None = None

    @model_validator(mode="after")
    def _one_input(self) -> MilestoneIntakeRequest:
        if (self.rows is None) == (self.csv_text is None):
            raise ValueError("provide exactly one of rows or csv_text")
        return self


class IntakeIssueResponse(BaseModel):
    row_number: int
    code: str


class MilestoneIntakeResponse(BaseModel):
    accepted: int
    issues: list[IntakeIssueResponse]


def _trusted_runtime(
    request: Request,
) -> tuple[Principal, TrustedMilestoneContext, ConnectionFactory]:
    principal_provider: PrincipalProvider | None = request.app.state.milestone_principal_provider
    context_provider: ContextProvider | None = request.app.state.milestone_context_provider
    if principal_provider is None or context_provider is None:
        raise ApiError(503, "milestone_intake_unavailable", "Milestone intake is not configured")
    return (
        principal_provider(),
        context_provider(),
        request.app.state.milestone_connection_factory,
    )


RuntimeDep = Annotated[
    tuple[Principal, TrustedMilestoneContext, ConnectionFactory], Depends(_trusted_runtime)
]


@router.post("/intake", response_model=MilestoneIntakeResponse)
def intake(
    body: MilestoneIntakeRequest, settings: SettingsDep, runtime: RuntimeDep
) -> MilestoneIntakeResponse:
    """Accept documented candidates only after server-side identity/context validation."""

    principal, context, connect = runtime
    if settings.database_url is None:
        raise ApiError(503, "database_unavailable", "Database is not configured")
    try:
        rows = body.rows if body.rows is not None else read_milestone_csv(body.csv_text or "")
        with connect(settings.database_url.get_secret_value()) as conn:
            result = persist_milestones(
                conn,
                rows,
                context=context,
                principal=principal,
                data_origin=body.data_origin,
                received_at=datetime.now(UTC),
                generated_by=body.generated_by,
                generator_version=body.generator_version,
            )
    except (AuthorityError, ValueError) as exc:
        raise ApiError(422, "milestone_intake_rejected", str(exc)) from exc
    return MilestoneIntakeResponse(
        accepted=len(result.candidates),
        issues=[IntakeIssueResponse(row_number=i.row_number, code=i.code) for i in result.issues],
    )


def default_connection_factory(url: str) -> AbstractContextManager[Connection[Any]]:
    return psycopg.connect(url, connect_timeout=3)
