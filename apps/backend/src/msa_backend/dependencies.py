"""FastAPI dependencies shared by routers."""

from __future__ import annotations

from typing import Annotated

from fastapi import Depends, Request

from msa_backend.errors import ApiError
from msa_backend.probes import DatabaseProbe
from msa_backend.settings import Settings


def get_settings(request: Request) -> Settings:
    settings = request.app.state.settings
    assert isinstance(settings, Settings)
    return settings


def get_database_probe(request: Request) -> DatabaseProbe:
    probe: DatabaseProbe = request.app.state.database_probe
    return probe


SettingsDep = Annotated[Settings, Depends(get_settings)]
DatabaseProbeDep = Annotated[DatabaseProbe, Depends(get_database_probe)]


def require_live_llm(settings: SettingsDep) -> None:
    """Guard for any route that would make a live (paid) LLM / embedding call.

    Returns 503 while the kill switch is ON. Fail-closed: an unset or unrecognised
    ``MSA_LLM_KILL_SWITCH`` counts as ON. Passing this guard does not bypass the budget checks
    in ``packages/llm-gateway``; it is an additional, earlier gate.
    """
    if settings.llm_kill_switch_active:
        raise ApiError(503, "llm_kill_switch_on", "Live LLM features are disabled (kill switch)")
