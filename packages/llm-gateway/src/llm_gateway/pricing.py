"""Versioned price table and deterministic cost calculation in integer micro-USD."""

from __future__ import annotations

import math
import tomllib
from dataclasses import dataclass
from decimal import Decimal
from enum import StrEnum
from pathlib import Path

MICRO = Decimal(1_000_000)
MTOK = Decimal(1_000_000)


class ModelKind(StrEnum):
    TEXT = "text"
    EMBEDDING = "embedding"


def usd_to_micro_ceil(usd: Decimal) -> int:
    """Round up to whole micro-USD so the ledger never under-counts."""
    return math.ceil(usd * MICRO)


@dataclass(frozen=True, slots=True)
class ModelPrice:
    model_id: str
    kind: ModelKind
    input_per_mtok: Decimal
    max_input_tokens: int
    source: str
    cached_input_per_mtok: Decimal | None = None
    output_per_mtok: Decimal = Decimal(0)
    max_output_tokens: int = 0
    long_context_threshold_tokens: int | None = None
    long_input_per_mtok: Decimal | None = None
    long_cached_input_per_mtok: Decimal | None = None
    long_output_per_mtok: Decimal | None = None
    cache_write_per_mtok: Decimal | None = None  # None: writes cost the same as other input
    long_cache_write_per_mtok: Decimal | None = None

    def is_long_context(self, input_tokens: int) -> bool:
        t = self.long_context_threshold_tokens
        return t is not None and input_tokens > t

    def rates(self, input_tokens: int) -> tuple[Decimal, Decimal, Decimal]:
        """(input, cached_input, output) USD per 1M tokens for a request of this input size."""
        cached = self.cached_input_per_mtok if self.cached_input_per_mtok is not None else None
        if self.is_long_context(input_tokens):
            if self.long_input_per_mtok is None or self.long_output_per_mtok is None:
                raise ValueError(f"{self.model_id}: long-context prices missing")
            long_cached = self.long_cached_input_per_mtok
            return (
                self.long_input_per_mtok,
                long_cached if long_cached is not None else self.long_input_per_mtok,
                self.long_output_per_mtok,
            )
        return (
            self.input_per_mtok,
            cached if cached is not None else self.input_per_mtok,
            self.output_per_mtok,
        )

    def cost_micro(
        self,
        input_tokens: int,
        output_tokens: int,
        cached_input_tokens: int = 0,
        cache_write_input_tokens: int = 0,
    ) -> int:
        """Cost of a call. ``input_tokens`` includes cache reads and writes; output includes
        reasoning."""
        if min(input_tokens, output_tokens, cached_input_tokens, cache_write_input_tokens) < 0:
            raise ValueError("token counts must be non-negative")
        plain = input_tokens - cached_input_tokens - cache_write_input_tokens
        if plain < 0:
            raise ValueError("cached and written tokens cannot exceed input_tokens")
        p_in, p_cached, p_out = self.rates(input_tokens)
        p_write = (
            self.long_cache_write_per_mtok
            if self.is_long_context(input_tokens)
            else self.cache_write_per_mtok
        )
        usd = (
            Decimal(plain) * p_in
            + Decimal(cache_write_input_tokens) * (p_in if p_write is None else p_write)
            + Decimal(cached_input_tokens) * p_cached
            + Decimal(output_tokens) * p_out
        ) / MTOK
        return usd_to_micro_ceil(usd)


@dataclass(frozen=True, slots=True)
class PriceTable:
    version: str
    currency: str
    models: dict[str, ModelPrice]

    def get(self, model_id: str) -> ModelPrice | None:
        return self.models.get(model_id)

    @classmethod
    def from_toml(cls, path: Path) -> PriceTable:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        if data.get("currency") != "USD":
            raise ValueError("price table currency must be USD")
        models: dict[str, ModelPrice] = {}
        for raw in data["models"]:
            kind = ModelKind(raw["kind"])

            def dec(key: str, raw: dict[str, object] = raw) -> Decimal | None:
                value = raw.get(key)
                return None if value is None else Decimal(str(value))

            price = ModelPrice(
                model_id=raw["id"],
                kind=kind,
                input_per_mtok=Decimal(str(raw["input_per_mtok"])),
                cached_input_per_mtok=dec("cached_input_per_mtok"),
                output_per_mtok=dec("output_per_mtok") or Decimal(0),
                max_input_tokens=int(raw["max_input_tokens"]),
                max_output_tokens=int(raw.get("max_output_tokens", 0)),
                long_context_threshold_tokens=raw.get("long_context_threshold_tokens"),
                long_input_per_mtok=dec("long_input_per_mtok"),
                long_cached_input_per_mtok=dec("long_cached_input_per_mtok"),
                long_output_per_mtok=dec("long_output_per_mtok"),
                cache_write_per_mtok=dec("cache_write_per_mtok"),
                long_cache_write_per_mtok=dec("long_cache_write_per_mtok"),
                source=raw["source"],
            )
            if kind is ModelKind.TEXT and (
                price.output_per_mtok <= 0 or price.max_output_tokens < 1
            ):
                raise ValueError(f"{price.model_id}: text model needs output price and max output")
            if price.model_id in models:
                raise ValueError(f"duplicate model {price.model_id}")
            models[price.model_id] = price
        return cls(version=str(data["version"]), currency="USD", models=models)


def default_price_table_path() -> Path:
    return Path(__file__).resolve().parents[2] / "config" / "price_table.toml"
