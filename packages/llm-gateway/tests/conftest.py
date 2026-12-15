"""Mock provider and fixtures. No network access; no provider SDK is installed."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pytest

from llm_gateway.budget import BudgetConfig
from llm_gateway.gateway import LLMGateway, LLMRequest
from llm_gateway.ledger import SqliteLedger
from llm_gateway.pricing import PriceTable, default_price_table_path
from llm_gateway.provider import ProviderRequest, ProviderResponse, ResponseStatus, Usage

NOW = datetime(2026, 12, 15, 9, 0, tzinfo=UTC)


@dataclass
class MockClient:
    """Returns queued outcomes in order; an Exception instance is raised instead of returned."""

    outcomes: list[ProviderResponse | Exception] = field(default_factory=list)
    calls: list[ProviderRequest] = field(default_factory=list)
    default: Callable[[ProviderRequest], ProviderResponse] | None = None

    def send(self, request: ProviderRequest) -> ProviderResponse:
        self.calls.append(request)
        if self.outcomes:
            outcome = self.outcomes.pop(0)
        elif self.default is not None:
            outcome = self.default(request)
        else:
            raise AssertionError("unexpected provider call")
        if isinstance(outcome, Exception):
            raise outcome
        return outcome


def ok(input_tokens: int = 1000, output_tokens: int = 500, cached: int = 0) -> ProviderResponse:
    return ProviderResponse(ResponseStatus.COMPLETED, Usage(input_tokens, output_tokens, cached))


def budget(**overrides: object) -> BudgetConfig:
    values: dict[str, object] = dict(
        global_lifetime_usd=Decimal("4.50"),
        global_daily_usd=Decimal("1.00"),
        per_user_daily_usd=Decimal("0.20"),
        per_agent_daily_usd=Decimal("0.50"),
        per_request_max_usd=Decimal("0.05"),
        max_output_tokens_cap=25_000,
        reservation_safety_multiplier=Decimal("1.25"),
        input_token_safety_factor=Decimal("1.15"),
        allow_long_context=False,
        max_attempts=3,
    )
    values.update(overrides)
    return BudgetConfig(**values)  # type: ignore[arg-type]


def req(text: str = "Extract COA fields.", max_out: int | None = 4000, **kw: str) -> LLMRequest:
    fields: dict[str, str] = {"user_id": "u1", "agent": "spec_compliance", "model": "gpt-6-luna"}
    fields.update(kw)
    return LLMRequest(input_text=text, payload={"input": text}, max_output_tokens=max_out, **fields)


@pytest.fixture
def prices() -> PriceTable:
    return PriceTable.from_toml(default_price_table_path())


@pytest.fixture
def ledger(tmp_path: Path) -> SqliteLedger:
    return SqliteLedger(tmp_path / "ledger.sqlite3")


@pytest.fixture
def client() -> MockClient:
    return MockClient()


@pytest.fixture
def sleeps() -> list[float]:
    return []


@pytest.fixture
def make_gateway(
    client: MockClient, ledger: SqliteLedger, prices: PriceTable, sleeps: list[float]
) -> Callable[..., LLMGateway]:
    def factory(**overrides: object) -> LLMGateway:
        return LLMGateway(
            client,
            ledger,
            prices,
            budget(**overrides),
            clock=lambda: NOW,
            sleep=sleeps.append,
            environ={},
        )

    return factory
