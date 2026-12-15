"""Gateway errors. Every error raised *before* the provider call guarantees the provider was not
called."""

from __future__ import annotations


class GatewayError(Exception):
    """Base class."""


class GatewayUnavailableError(GatewayError):
    """Fail-closed: ledger, price table or control state could not be read."""


class KillSwitchActiveError(GatewayError):
    """Live LLM calls are disabled (manual switch, environment override, or auto-trip)."""


class UnknownModelError(GatewayError):
    """Model is not in the price table, so its cost cannot be bounded."""


class InvalidRequestError(GatewayError):
    """Request violates gateway rules (e.g. missing max_output_tokens, input too long)."""


class BudgetExceededError(GatewayError):
    def __init__(self, scope: str, committed_micro: int, reserve_micro: int, cap_micro: int):
        super().__init__(
            f"budget scope '{scope}' would exceed cap: committed {committed_micro / 1e6:.6f} + "
            f"reserve {reserve_micro / 1e6:.6f} > cap {cap_micro / 1e6:.6f} USD"
        )
        self.scope = scope


class ProviderBillingError(GatewayError):
    """Provider refused for billing/spend-limit reasons. Kill switch has been tripped; no retry."""


class RateLimitedError(GatewayError):
    """Provider kept rate-limiting after the allowed attempts."""


class ProviderRequestError(GatewayError):
    """Provider rejected the request (non-retryable, non-billing)."""


class ProviderOutcomeUnknownError(GatewayError):
    """Timeout or transport failure: the call may have been billed; full reservation is kept."""
