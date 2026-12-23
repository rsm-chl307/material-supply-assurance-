"""The single choke point for paid model calls (V10 app-level spend guard).

Order of checks for every attempt — nothing reaches the provider unless all pass:
kill switch → known model → request rules → preflight estimate → atomic reservation.

Deterministic product features must not depend on this module; when it refuses, callers fall
back to replay / non-LLM behaviour (B6 Q3 graceful degradation).
"""

from __future__ import annotations

import os
import time
import uuid
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol

from llm_gateway.budget import BudgetConfig
from llm_gateway.errors import (
    GatewayError,
    GatewayUnavailableError,
    InvalidRequestError,
    KillSwitchActiveError,
    ProviderBillingError,
    ProviderOutcomeUnknownError,
    ProviderRequestError,
    RateLimitedError,
    UnknownModelError,
)
from llm_gateway.estimator import TokenEstimator, Utf8ByteEstimator, with_safety
from llm_gateway.ledger import Caps, ReservationRequest
from llm_gateway.pricing import ModelKind, ModelPrice, PriceTable, usd_to_micro_ceil
from llm_gateway.provider import (
    ProviderClient,
    ProviderError,
    ProviderRequest,
    ProviderResponse,
    ProviderTimeoutError,
)

KILL_SWITCH_KEY = "llm_kill_switch"
KILL_SWITCH_ENV = "MSA_LLM_KILL_SWITCH"
_TRUTHY = {"1", "true", "yes", "on"}


class Ledger(Protocol):
    def reserve(self, req: ReservationRequest, caps: Caps) -> None: ...
    def settle(self, attempt_id: str, actual_micro: int, now: datetime, detail: str) -> None: ...
    def settle_unknown(self, attempt_id: str, now: datetime, detail: str) -> None: ...
    def release(self, attempt_id: str, now: datetime, detail: str) -> None: ...
    def get_control(self, key: str) -> str | None: ...
    def set_control(self, key: str, value: str, reason: str, now: datetime) -> None: ...


@dataclass(frozen=True, slots=True)
class LLMRequest:
    user_id: str
    agent: str
    model: str
    input_text: str
    payload: Mapping[str, Any]
    max_output_tokens: int | None = None
    request_id: str = field(default_factory=lambda: uuid.uuid4().hex)


@dataclass(frozen=True, slots=True)
class GatewayResult:
    request_id: str
    attempt_id: str
    response: ProviderResponse
    reserved_micro: int
    actual_micro: int


class LLMGateway:
    def __init__(
        self,
        client: ProviderClient,
        ledger: Ledger,
        prices: PriceTable,
        budget: BudgetConfig,
        *,
        estimator: TokenEstimator | None = None,
        clock: Callable[[], datetime] = lambda: datetime.now(UTC),
        sleep: Callable[[float], None] = time.sleep,
        environ: Mapping[str, str] | None = None,
    ) -> None:
        self._client = client
        self._ledger = ledger
        self._prices = prices
        self._budget = budget
        self._estimator = estimator or Utf8ByteEstimator()
        self._clock = clock
        self._sleep = sleep
        self._environ = os.environ if environ is None else environ
        self._caps = Caps(
            global_lifetime=budget.micro("global_lifetime_usd"),
            global_daily=budget.micro("global_daily_usd"),
            per_user_daily=budget.micro("per_user_daily_usd"),
            per_agent_daily=budget.micro("per_agent_daily_usd"),
            per_request=budget.micro("per_request_max_usd"),
        )

    # --- kill switch ---------------------------------------------------------------

    def kill_switch_active(self) -> bool:
        """Fail-closed: any failure to read the switch counts as active."""
        if self._environ.get(KILL_SWITCH_ENV, "").strip().lower() in _TRUTHY:
            return True
        try:
            value = self._ledger.get_control(KILL_SWITCH_KEY)
        except Exception:
            return True
        return value is not None and value.strip().lower() in _TRUTHY

    def set_kill_switch(self, active: bool, reason: str) -> None:
        self._ledger.set_control(KILL_SWITCH_KEY, "1" if active else "0", reason, self._clock())

    # --- preflight -------------------------------------------------------------------

    def _price_for(self, model: str) -> ModelPrice:
        price = self._prices.get(model)
        if price is None:
            raise UnknownModelError(f"model '{model}' is not in price table {self._prices.version}")
        return price

    def preflight_reserve_micro(self, request: LLMRequest) -> int:
        """Worst-case cost estimate for one attempt (raises if the request breaks a rule)."""
        price = self._price_for(request.model)
        max_out = request.max_output_tokens
        if price.kind is ModelKind.TEXT:
            if max_out is None or max_out < 1:
                raise InvalidRequestError("max_output_tokens is required for text models")
            if max_out > min(self._budget.max_output_tokens_cap, price.max_output_tokens):
                raise InvalidRequestError(f"max_output_tokens {max_out} exceeds the allowed cap")
        elif max_out not in (None, 0):
            raise InvalidRequestError("embedding requests must not set max_output_tokens")
        est_in = with_safety(
            self._estimator.estimate(request.input_text), self._budget.input_token_safety_factor
        )
        if est_in > price.max_input_tokens:
            raise InvalidRequestError(f"estimated input {est_in} exceeds model limit")
        if price.is_long_context(est_in) and not self._budget.allow_long_context:
            raise InvalidRequestError("long-context requests are disabled by budget policy")
        # Worst case: the provider writes the whole input to its cache, at a higher price.
        base = price.cost_micro(est_in, max_out or 0, cache_write_input_tokens=est_in)
        return usd_to_micro_ceil((base * self._budget.reservation_safety_multiplier) / 1_000_000)

    # --- call ----------------------------------------------------------------------------

    def call(self, request: LLMRequest) -> GatewayResult:
        last_rate_error: ProviderError | None = None
        for attempt in range(1, self._budget.max_attempts + 1):
            if self.kill_switch_active():
                raise KillSwitchActiveError("live LLM calls are disabled")
            reserve = self.preflight_reserve_micro(request)
            attempt_id = f"{request.request_id}#{attempt}"
            now = self._clock()
            self._ledger.reserve(
                ReservationRequest(
                    attempt_id=attempt_id,
                    request_id=request.request_id,
                    user_id=request.user_id,
                    agent=request.agent,
                    model=request.model,
                    reserve_micro=reserve,
                    price_table_version=self._prices.version,
                    now=now,
                ),
                self._caps,
            )
            try:
                response = self._client.send(
                    ProviderRequest(
                        attempt_id=attempt_id,
                        model=request.model,
                        max_output_tokens=request.max_output_tokens,
                        payload=request.payload,
                    )
                )
            except ProviderError as err:
                self._ledger.release(attempt_id, self._clock(), f"provider error {err.code}")
                if err.is_billing:
                    self.set_kill_switch(True, f"auto-trip: provider billing error {err.code}")
                    raise ProviderBillingError(err.code) from err
                if err.is_retryable:
                    last_rate_error = err
                    if attempt < self._budget.max_attempts:
                        self._sleep(err.retry_after_s if err.retry_after_s else 2.0**attempt)
                    continue
                raise ProviderRequestError(f"{err.http_status} {err.code}") from err
            except ProviderTimeoutError as err:
                self._ledger.settle_unknown(attempt_id, self._clock(), "timeout/unknown outcome")
                raise ProviderOutcomeUnknownError(str(err)) from err
            except GatewayError:
                raise
            except Exception as err:
                self._ledger.settle_unknown(attempt_id, self._clock(), f"client failure: {err!r}")
                raise ProviderOutcomeUnknownError(repr(err)) from err

            price = self._price_for(request.model)
            usage = response.usage
            try:
                actual = price.cost_micro(
                    usage.input_tokens,
                    usage.output_tokens,
                    usage.cached_input_tokens,
                    usage.cache_write_input_tokens,
                )
            except ValueError as err:
                self._ledger.settle_unknown(attempt_id, self._clock(), f"bad usage: {err}")
                raise ProviderOutcomeUnknownError(f"invalid usage metadata: {err}") from err
            detail = f"status={response.status.value}"
            if actual > reserve:
                detail += f"; OVERRUN reserve={reserve}"
            self._ledger.settle(attempt_id, actual, self._clock(), detail)
            return GatewayResult(request.request_id, attempt_id, response, reserve, actual)

        assert last_rate_error is not None
        raise RateLimitedError(
            f"still rate limited after {self._budget.max_attempts} attempts"
        ) from last_rate_error


def ensure_available(gateway: LLMGateway) -> None:
    """Cheap readiness probe for callers deciding between live LLM and replay."""
    if gateway.kill_switch_active():
        raise KillSwitchActiveError("live LLM calls are disabled")


__all__ = [
    "GatewayResult",
    "GatewayUnavailableError",
    "LLMGateway",
    "LLMRequest",
    "Ledger",
    "ensure_available",
]
