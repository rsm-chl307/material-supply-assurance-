"""Liveness, readiness and version endpoints."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Response
from pydantic import BaseModel

from msa_backend import __version__
from msa_backend.dependencies import DatabaseProbeDep, SettingsDep
from msa_backend.versions import component_versions

router = APIRouter(tags=["system"])


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


class DatabaseCheck(BaseModel):
    configured: bool
    reachable: bool | None
    url: str | None  # masked: the password is never returned
    detail: str | None = None


class KillSwitchCheck(BaseModel):
    active: bool


class ReadinessChecks(BaseModel):
    database: DatabaseCheck
    llm_kill_switch: KillSwitchCheck


class ReadinessResponse(BaseModel):
    status: Literal["ready", "not_ready"]
    env: str
    checks: ReadinessChecks
    versions: dict[str, str]


class VersionResponse(BaseModel):
    name: str
    version: str
    env: str


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    """Liveness: the process is up. Touches no dependency."""
    return HealthResponse()


@router.get("/ready", response_model=ReadinessResponse)
def ready(settings: SettingsDep, probe: DatabaseProbeDep, response: Response) -> ReadinessResponse:
    """Readiness. Without a configured database the app is ready (database reported as not
    configured). With one configured, an unreachable database makes the app not ready (503).
    The kill switch state is reported but does not affect readiness: deterministic endpoints
    keep working while live LLM is off.
    """
    if settings.database_url is None:
        db = DatabaseCheck(configured=False, reachable=None, url=None)
    else:
        result = probe(settings.database_url.get_secret_value(), settings.db_connect_timeout_s)
        db = DatabaseCheck(
            configured=True,
            reachable=result.reachable,
            url=settings.masked_database_url,
            detail=result.detail,
        )
    is_ready = db.reachable is not False
    if not is_ready:
        response.status_code = 503
    return ReadinessResponse(
        status="ready" if is_ready else "not_ready",
        env=settings.env.value,
        checks=ReadinessChecks(
            database=db,
            llm_kill_switch=KillSwitchCheck(active=settings.llm_kill_switch_active),
        ),
        versions=component_versions(),
    )


@router.get("/version", response_model=VersionResponse)
def get_version(settings: SettingsDep) -> VersionResponse:
    return VersionResponse(name="msa-backend", version=__version__, env=settings.env.value)
