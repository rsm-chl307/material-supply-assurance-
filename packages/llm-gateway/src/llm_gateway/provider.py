"""Provider client interface. No concrete provider (e.g. OpenAI SDK) is implemented here yet:
a real adapter is added only with the authorized V7 access test."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Protocol

# Error codes per provider documentation (TECHNICAL_FEASIBILITY_REPORT.md §5.2 V7).
BILLING_ERROR_CODES: frozenset[str] = frozenset(
    {
        "credit_balance_exhausted",
        "project_spend_limit_exceeded",
        "organization_spend_limit_exceeded",
        "api_key_spend_limit_exceeded",
        "organization_usage_limit_exceeded",
        # Ambiguous error *type* in the docs; treated as billing (fail-safe: trip, no retry).
        "insufficient_quota",
    }
)
RETRYABLE_ERROR_CODES: frozenset[str] = frozenset(
    {"rate_limit_exceeded", "slow_down", "server_is_overloaded"}
)


class ResponseStatus(StrEnum):
    COMPLETED = "completed"
    INCOMPLETE = "incomplete"


@dataclass(frozen=True, slots=True)
class ProviderRequest:
    attempt_id: str
    model: str
    max_output_tokens: int | None
    payload: Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class Usage:
    input_tokens: int
    output_tokens: int
    cached_input_tokens: int = 0


@dataclass(frozen=True, slots=True)
class ProviderResponse:
    status: ResponseStatus
    usage: Usage
    output: Any = None
    raw_meta: Mapping[str, Any] = field(default_factory=dict)


class ProviderError(Exception):
    """A definite provider rejection (HTTP error with an error code)."""

    def __init__(self, code: str, http_status: int, retry_after_s: float | None = None):
        super().__init__(f"provider error {http_status} {code}")
        self.code = code
        self.http_status = http_status
        self.retry_after_s = retry_after_s

    @property
    def is_billing(self) -> bool:
        return self.code in BILLING_ERROR_CODES

    @property
    def is_retryable(self) -> bool:
        return self.code in RETRYABLE_ERROR_CODES


class ProviderTimeoutError(Exception):
    """No definite outcome (timeout / connection reset): the call may have been billed."""


class ProviderClient(Protocol):
    def send(self, request: ProviderRequest) -> ProviderResponse: ...
