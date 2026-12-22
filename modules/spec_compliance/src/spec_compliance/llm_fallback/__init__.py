"""LLM fallback for items the extraction rules could not read (ADR-034 step 5, offline part).

rules -> open item -> model proposes value + quote + row -> program checks -> rule engine.
The model never decides PASS or FAIL. Every call goes through ``llm_gateway.LLMGateway``;
this package contains no provider adapter, command or route.
"""

from spec_compliance.llm_fallback.request import PROMPT_VERSION, SCHEMA_VERSION, ModelConfig
from spec_compliance.llm_fallback.runner import (
    Audit,
    DryRun,
    FallbackResult,
    ItemOutcome,
    Job,
    dry_run,
    run_fallback,
)
from spec_compliance.llm_fallback.store import ReplyStore

__all__ = [
    "PROMPT_VERSION",
    "SCHEMA_VERSION",
    "Audit",
    "DryRun",
    "FallbackResult",
    "ItemOutcome",
    "Job",
    "ModelConfig",
    "ReplyStore",
    "dry_run",
    "run_fallback",
]
