"""App-level budget configuration (V10). No built-in default amounts: caps must be configured."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from llm_gateway.pricing import usd_to_micro_ceil


@dataclass(frozen=True, slots=True)
class BudgetConfig:
    global_lifetime_usd: Decimal
    global_daily_usd: Decimal
    per_user_daily_usd: Decimal
    per_agent_daily_usd: Decimal
    per_request_max_usd: Decimal
    max_output_tokens_cap: int
    reservation_safety_multiplier: Decimal = Decimal("1.25")
    input_token_safety_factor: Decimal = Decimal("1.15")
    allow_long_context: bool = False
    max_attempts: int = 3

    def __post_init__(self) -> None:
        amounts = [
            self.global_lifetime_usd,
            self.global_daily_usd,
            self.per_user_daily_usd,
            self.per_agent_daily_usd,
            self.per_request_max_usd,
        ]
        if any(a <= 0 for a in amounts):
            raise ValueError("all budget caps must be positive")
        if not self.per_request_max_usd <= self.global_daily_usd <= self.global_lifetime_usd:
            raise ValueError("caps must satisfy per_request <= global_daily <= global_lifetime")
        if self.reservation_safety_multiplier < 1 or self.input_token_safety_factor < 1:
            raise ValueError("safety factors must be >= 1")
        if self.max_output_tokens_cap < 1 or self.max_attempts < 1:
            raise ValueError("max_output_tokens_cap and max_attempts must be >= 1")

    def micro(self, name: str) -> int:
        value = getattr(self, name)
        assert isinstance(value, Decimal)
        return usd_to_micro_ceil(value)

    @classmethod
    def from_toml(cls, path: Path) -> BudgetConfig:
        d = tomllib.loads(path.read_text(encoding="utf-8"))
        return cls(
            global_lifetime_usd=Decimal(str(d["global_lifetime_usd"])),
            global_daily_usd=Decimal(str(d["global_daily_usd"])),
            per_user_daily_usd=Decimal(str(d["per_user_daily_usd"])),
            per_agent_daily_usd=Decimal(str(d["per_agent_daily_usd"])),
            per_request_max_usd=Decimal(str(d["per_request_max_usd"])),
            max_output_tokens_cap=int(d["max_output_tokens_cap"]),
            reservation_safety_multiplier=Decimal(str(d["reservation_safety_multiplier"])),
            input_token_safety_factor=Decimal(str(d["input_token_safety_factor"])),
            allow_long_context=bool(d["allow_long_context"]),
            max_attempts=int(d["max_attempts"]),
        )
