"""Shared-contract metadata."""

from __future__ import annotations

from fastapi import APIRouter
from pydantic import BaseModel

from msa_backend.versions import contracts_schema_version

router = APIRouter(prefix="/contracts", tags=["contracts"])


class SchemaVersionResponse(BaseModel):
    package: str
    schema_version: str


@router.get("/schema-version", response_model=SchemaVersionResponse)
def schema_version() -> SchemaVersionResponse:
    return SchemaVersionResponse(
        package="msa-domain-contracts", schema_version=contracts_schema_version()
    )
