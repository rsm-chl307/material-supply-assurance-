"""V10 app-level spend guard. Numbered tests map to TECHNICAL_FEASIBILITY_REPORT.md §5.2 V10."""

from __future__ import annotations

import threading
from collections.abc import Callable
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from pathlib import Path

import pytest

from conftest import NOW, MockClient, budget, ok, req
from llm_gateway.errors import (
    BudgetExceededError,
    GatewayUnavailableError,
    InvalidRequestError,
    KillSwitchActiveError,
    ProviderBillingError,
    ProviderOutcomeUnknownError,
    ProviderRequestError,
    RateLimitedError,
    UnknownModelError,
)
from llm_gateway.gateway import KILL_SWITCH_ENV, LLMGateway, ensure_available
from llm_gateway.ledger import AttemptStatus, Caps, ReservationRequest, SqliteLedger
from llm_gateway.pricing import PriceTable
from llm_gateway.provider import ProviderError, ProviderTimeoutError, ResponseStatus, Usage

GatewayFactory = Callable[..., LLMGateway]


# 1. cap breach blocks the call and the provider is never called --------------------------


@pytest.mark.parametrize(
    ("overrides", "scope"),
    [
        ({"per_request_max_usd": Decimal("0.001")}, "per_request"),
        (
            {
                "global_lifetime_usd": Decimal("0.004"),
                "global_daily_usd": Decimal("0.004"),
                "per_request_max_usd": Decimal("0.004"),
            },
            "global_lifetime",
        ),
        (
            {"global_daily_usd": Decimal("0.004"), "per_request_max_usd": Decimal("0.004")},
            "global_daily",
        ),
        ({"per_user_daily_usd": Decimal("0.004")}, "per_user_daily"),
        ({"per_agent_daily_usd": Decimal("0.004")}, "per_agent_daily"),
    ],
)
def test_01_cap_breach_blocks_without_provider_call(
    make_gateway: GatewayFactory, client: MockClient, overrides: dict[str, Decimal], scope: str
) -> None:
    client.default = lambda r: ok(input_tokens=10, output_tokens=4000)  # settles at full cost
    gw = make_gateway(**overrides)
    if scope != "per_request":
        gw.call(req())  # first call fits (~0.0025 USD reserve, ~0.002 actual)
    calls_before = len(client.calls)
    with pytest.raises(BudgetExceededError) as exc:
        gw.call(req())
    assert exc.value.scope == scope
    assert len(client.calls) == calls_before


def test_01b_daily_caps_reset_next_day(
    client: MockClient, ledger: SqliteLedger, prices: PriceTable
) -> None:
    client.default = lambda r: ok(input_tokens=10, output_tokens=4000)
    day = [NOW]
    gw = LLMGateway(
        client,
        ledger,
        prices,
        budget(per_user_daily_usd=Decimal("0.004")),
        clock=lambda: day[0],
        sleep=lambda s: None,
        environ={},
    )
    gw.call(req())
    with pytest.raises(BudgetExceededError):
        gw.call(req())
    day[0] = NOW + timedelta(days=1)
    gw.call(req())


def test_01c_other_user_not_blocked_by_user_cap(
    make_gateway: GatewayFactory, client: MockClient
) -> None:
    client.default = lambda r: ok(input_tokens=10, output_tokens=4000)
    gw = make_gateway(per_user_daily_usd=Decimal("0.004"))
    gw.call(req(user_id="u1"))
    gw.call(req(user_id="u2"))
    with pytest.raises(BudgetExceededError):
        gw.call(req(user_id="u1"))


# 2. concurrent reservations: exactly the admissible subset succeeds ----------------------


def test_02_concurrent_reservations_respect_cap(tmp_path: Path) -> None:
    ledger = SqliteLedger(tmp_path / "race.sqlite3")
    reserve = 1_000
    cap = 5 * reserve + reserve // 2
    caps = Caps(cap, cap, cap, cap, reserve)
    results: list[bool] = []
    lock = threading.Lock()
    start = threading.Barrier(20)

    def worker(i: int) -> None:
        start.wait()
        try:
            ledger.reserve(
                ReservationRequest(f"a{i}", f"r{i}", "u", "agent", "gpt-6-luna", reserve, "v", NOW),
                caps,
            )
            ok_ = True
        except BudgetExceededError:
            ok_ = False
        with lock:
            results.append(ok_)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(20)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert results.count(True) == 5
    assert ledger.committed_micro() == 5 * reserve


# 3. reconciliation from usage ----------------------------------------------------------


def test_03_settles_actual_cost_and_releases_remainder(
    make_gateway: GatewayFactory, client: MockClient, ledger: SqliteLedger
) -> None:
    client.outcomes = [ok(input_tokens=1_000, output_tokens=500, cached=200)]
    gw = make_gateway()
    result = gw.call(req())
    # (800 * 0.10 + 200 * 0.01 + 500 * 0.50) / 1e6 USD = 0.000332 USD = 332 micro
    assert result.actual_micro == 332
    assert result.reserved_micro > result.actual_micro
    assert ledger.committed_micro() == 332
    assert ledger.attempt(result.attempt_id) == (AttemptStatus.SETTLED, result.reserved_micro, 332)


def test_03b_incomplete_response_settles_actual_usage(
    make_gateway: GatewayFactory, client: MockClient, ledger: SqliteLedger
) -> None:
    client.outcomes = [
        replace(ok(input_tokens=100, output_tokens=4000), status=ResponseStatus.INCOMPLETE)
    ]
    result = make_gateway().call(req())
    assert result.response.status is ResponseStatus.INCOMPLETE
    assert ledger.committed_micro() == result.actual_micro == 2010


def test_03c_overrun_is_recorded_not_hidden(
    make_gateway: GatewayFactory, client: MockClient, ledger: SqliteLedger
) -> None:
    client.outcomes = [ok(input_tokens=60_000, output_tokens=4000)]  # far above the estimate
    result = make_gateway().call(req())
    assert result.actual_micro > result.reserved_micro
    assert ledger.committed_micro() == result.actual_micro


# 4. timeout keeps the full reservation --------------------------------------------------


def test_04_timeout_settles_full_reservation(
    make_gateway: GatewayFactory, client: MockClient, ledger: SqliteLedger
) -> None:
    client.outcomes = [ProviderTimeoutError("read timeout")]
    gw = make_gateway()
    reserve = gw.preflight_reserve_micro(req())
    with pytest.raises(ProviderOutcomeUnknownError):
        gw.call(req(request_id="r-timeout"))
    assert ledger.attempt("r-timeout#1") == (AttemptStatus.UNKNOWN, reserve, reserve)
    assert ledger.committed_micro() == reserve


def test_04b_unexpected_client_exception_treated_as_unknown(
    make_gateway: GatewayFactory, client: MockClient, ledger: SqliteLedger
) -> None:
    client.outcomes = [ConnectionResetError("reset")]
    with pytest.raises(ProviderOutcomeUnknownError):
        make_gateway().call(req(request_id="r-reset"))
    status = ledger.attempt("r-reset#1")
    assert status is not None and status[0] is AttemptStatus.UNKNOWN


# 5. billing errors trip the kill switch, no retry ---------------------------------------


@pytest.mark.parametrize(
    "code",
    ["project_spend_limit_exceeded", "credit_balance_exhausted", "insufficient_quota"],
)
def test_05_billing_error_trips_kill_switch(
    make_gateway: GatewayFactory, client: MockClient, ledger: SqliteLedger, code: str
) -> None:
    client.outcomes = [ProviderError(code, 429)]
    gw = make_gateway()
    with pytest.raises(ProviderBillingError):
        gw.call(req())
    assert len(client.calls) == 1  # no retry
    assert gw.kill_switch_active()
    assert ledger.committed_micro() == 0  # rejected request released
    with pytest.raises(KillSwitchActiveError):
        gw.call(req())
    assert len(client.calls) == 1


# 6. rate limits retry with Retry-After, each attempt reserved separately ---------------


def test_06_rate_limit_retries_with_new_reservation(
    make_gateway: GatewayFactory, client: MockClient, ledger: SqliteLedger, sleeps: list[float]
) -> None:
    client.outcomes = [ProviderError("rate_limit_exceeded", 429, retry_after_s=1.5), ok()]
    result = make_gateway().call(req(request_id="r-rl"))
    assert sleeps == [1.5]
    assert [c.attempt_id for c in client.calls] == ["r-rl#1", "r-rl#2"]
    first = ledger.attempt("r-rl#1")
    assert first is not None and first[0] is AttemptStatus.RELEASED
    assert result.attempt_id == "r-rl#2"
    assert [e[1] for e in ledger.events()] == ["RESERVE", "RELEASED", "RESERVE", "SETTLED"]


def test_06b_rate_limit_gives_up_after_max_attempts(
    make_gateway: GatewayFactory, client: MockClient, ledger: SqliteLedger, sleeps: list[float]
) -> None:
    client.outcomes = [ProviderError("rate_limit_exceeded", 429) for _ in range(3)]
    with pytest.raises(RateLimitedError):
        make_gateway(max_attempts=3).call(req())
    assert len(client.calls) == 3
    assert sleeps == [2.0, 4.0]  # exponential backoff when no Retry-After
    assert ledger.committed_micro() == 0


def test_06c_non_retryable_request_error(make_gateway: GatewayFactory, client: MockClient) -> None:
    client.outcomes = [ProviderError("invalid_request_error", 400)]
    with pytest.raises(ProviderRequestError):
        make_gateway().call(req())
    assert len(client.calls) == 1


# 7. kill switch -------------------------------------------------------------------------


def test_07_manual_kill_switch_blocks_calls(
    make_gateway: GatewayFactory, client: MockClient
) -> None:
    gw = make_gateway()
    gw.set_kill_switch(True, "owner: demo paused")
    with pytest.raises(KillSwitchActiveError):
        gw.call(req())
    with pytest.raises(KillSwitchActiveError):
        ensure_available(gw)
    assert client.calls == []
    gw.set_kill_switch(False, "owner: resumed")
    client.outcomes = [ok()]
    gw.call(req())


def test_07b_environment_override_blocks_calls(
    client: MockClient, ledger: SqliteLedger, prices: PriceTable
) -> None:
    gw = LLMGateway(client, ledger, prices, budget(), environ={KILL_SWITCH_ENV: "true"})
    with pytest.raises(KillSwitchActiveError):
        gw.call(req())
    assert client.calls == []


# 8. unknown model ------------------------------------------------------------------------


def test_08_unknown_model_rejected(make_gateway: GatewayFactory, client: MockClient) -> None:
    with pytest.raises(UnknownModelError):
        make_gateway().call(req(model="gpt-6-sol"))
    assert client.calls == []


# 9. fail closed when the ledger / control state is unavailable --------------------------


class BrokenLedger:
    def reserve(self, req: object, caps: object) -> None:
        raise GatewayUnavailableError("db down")

    def settle(self, *a: object) -> None:
        raise GatewayUnavailableError("db down")

    def settle_unknown(self, *a: object) -> None:
        raise GatewayUnavailableError("db down")

    def release(self, *a: object) -> None:
        raise GatewayUnavailableError("db down")

    def get_control(self, key: str) -> str | None:
        return None

    def set_control(self, *a: object) -> None:
        raise GatewayUnavailableError("db down")


class UnreadableControls(BrokenLedger):
    def get_control(self, key: str) -> str | None:
        raise RuntimeError("cannot read")


def test_09_ledger_down_fails_closed(client: MockClient, prices: PriceTable) -> None:
    gw = LLMGateway(client, BrokenLedger(), prices, budget(), environ={})
    with pytest.raises(GatewayUnavailableError):
        gw.call(req())
    assert client.calls == []


def test_09b_unreadable_kill_switch_counts_as_active(
    client: MockClient, prices: PriceTable
) -> None:
    gw = LLMGateway(client, UnreadableControls(), prices, budget(), environ={})
    with pytest.raises(KillSwitchActiveError):
        gw.call(req())
    assert client.calls == []


def test_09c_unopenable_ledger_path_fails_closed(tmp_path: Path) -> None:
    with pytest.raises(GatewayUnavailableError):
        SqliteLedger(tmp_path / "missing-dir" / "ledger.sqlite3")


# 10. max_output_tokens rules ---------------------------------------------------------------


@pytest.mark.parametrize("max_out", [None, 0, 25_001])
def test_10_text_request_needs_bounded_max_output_tokens(
    make_gateway: GatewayFactory, client: MockClient, max_out: int | None
) -> None:
    with pytest.raises(InvalidRequestError):
        make_gateway().call(req(max_out=max_out))
    assert client.calls == []


def test_10b_embedding_request_must_not_set_output(
    make_gateway: GatewayFactory, client: MockClient
) -> None:
    with pytest.raises(InvalidRequestError):
        make_gateway().call(req(model="text-embedding-3-small", max_out=10))
    client.outcomes = [ok(input_tokens=1_000, output_tokens=0)]
    result = make_gateway().call(req(model="text-embedding-3-small", max_out=None))
    assert result.actual_micro == 20  # 1000 tokens * $0.02 / 1M


# 11. long context ----------------------------------------------------------------------


def test_11_long_context_rejected_by_default(
    make_gateway: GatewayFactory, client: MockClient
) -> None:
    with pytest.raises(InvalidRequestError, match="long-context"):
        make_gateway().call(req(text="a" * 900_000, max_out=1000))
    assert client.calls == []


def test_11b_long_context_priced_at_long_rates_when_allowed(
    make_gateway: GatewayFactory, prices: PriceTable
) -> None:
    gw = make_gateway(
        allow_long_context=True,
        per_request_max_usd=Decimal("0.20"),
        per_user_daily_usd=Decimal("0.20"),
    )
    reserve = gw.preflight_reserve_micro(req(text="a" * 900_000, max_out=1000))
    # est 300,000 * 1.15 = 345,000 tokens > 272,000 → long rates 0.25 (cache write) / 0.75
    expected_base = (Decimal(345_000) * Decimal("0.25") + Decimal(1000) * Decimal("0.75")) / 10**6
    assert reserve == int(
        (expected_base * Decimal("1.25") * 10**6).to_integral_value("ROUND_CEILING")
    )
    luna = prices.get("gpt-6-luna")
    assert luna is not None
    assert luna.cost_micro(300_000, 0) == 60_000  # long rate applies to actual usage too
    assert luna.cost_micro(272_000, 0) == 27_200  # at threshold: standard rate


def test_usage_validation() -> None:
    from llm_gateway.pricing import default_price_table_path

    luna = PriceTable.from_toml(default_price_table_path()).get("gpt-6-luna")
    assert luna is not None
    with pytest.raises(ValueError):
        luna.cost_micro(10, 0, cached_input_tokens=11)
    assert Usage(1, 1).cached_input_tokens == 0
