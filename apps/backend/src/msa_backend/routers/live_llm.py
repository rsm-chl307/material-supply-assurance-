"""Placeholder for future live-LLM routes.

It only demonstrates the ``require_live_llm`` guard: no LLM client, no provider SDK, no call.
Real live-LLM routes must also go through ``packages/llm-gateway`` (budget, quotas, ledger) and
need authentication / per-invite quotas (PROJECT_SCOPE.md §11.3) before they are exposed.
"""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from msa_backend.dependencies import require_live_llm

router = APIRouter(prefix="/live-llm", tags=["live-llm"])


class LiveLlmProbeResponse(BaseModel):
    live_llm: Literal["enabled"] = "enabled"
    note: str = "placeholder: no LLM call is made"


@router.get(
    "/probe",
    response_model=LiveLlmProbeResponse,
    dependencies=[Depends(require_live_llm)],
)
def probe() -> LiveLlmProbeResponse:
    return LiveLlmProbeResponse()
