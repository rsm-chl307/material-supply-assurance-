"""The one place where the assistant asks a model (ADR-076): a fixed form, never a free text.

Off unless MSA_FOLLOWUP_AI=1, a key is set and the kill switch is off. Without it, or when a call
fails, the assistant goes on by rules. Every call passes the spending limits of the gateway.
"""

from __future__ import annotations

import json
import logging
from collections.abc import Mapping
from decimal import Decimal
from pathlib import Path
from typing import Any

from llm_gateway import GatewayError, LLMGateway, LLMRequest, PriceTable
from llm_gateway.budget import BudgetConfig
from llm_gateway.ledger import SqliteLedger
from llm_gateway.pricing import default_price_table_path
from llm_gateway.provider import ResponseStatus
from llm_gateway.providers.openai_responses import OPENAI_URL, OpenAIResponsesClient

MODEL = "gpt-6-luna"
MAX_OUTPUT_TOKENS = 1500  # with the hidden reasoning
LONG_FORM_TOKENS = 5000  # a message with several order lines


class AssistantAI:
    def __init__(self, gateway: LLMGateway) -> None:
        self.gateway = gateway

    def available(self) -> bool:
        return not self.gateway.kill_switch_active()

    def fill_form(
        self,
        name: str,
        instructions: str,
        data: str,
        schema: dict[str, Any],
        limit: int = MAX_OUTPUT_TOKENS,
    ) -> dict[str, Any] | None:
        """The filled form. None: no answer, and the caller goes on without the model."""
        payload: dict[str, Any] = {
            "model": MODEL,
            "instructions": instructions,
            "input": [{"role": "user", "content": [{"type": "input_text", "text": data}]}],
            "text": {
                "format": {"type": "json_schema", "name": name, "strict": True, "schema": schema}
            },
            "reasoning": {"effort": "low"},
            "max_output_tokens": limit,
            "store": False,
        }
        request = LLMRequest(
            user_id="followup-local",
            agent=name,
            model=MODEL,
            input_text="\n".join((instructions, json.dumps(schema), data)),
            payload=payload,
            max_output_tokens=limit,
        )
        try:
            response = self.gateway.call(request).response
            if response.status is not ResponseStatus.COMPLETED:
                return None
            filled = json.loads(response.output)
        except (GatewayError, ValueError, TypeError) as why:
            logging.getLogger(__name__).warning("the model gave no answer: %s", type(why).__name__)
            return None
        return filled if isinstance(filled, dict) else None


def from_environment(environ: Mapping[str, str], root: Path) -> AssistantAI | None:
    key = environ.get("OPENAI_API_KEY", "")
    if environ.get("MSA_FOLLOWUP_AI") != "1" or not key:
        return None
    total = Decimal(environ.get("MSA_FOLLOWUP_AI_TOTAL_USD", "0.10"))
    ledger = root / "ai-ledger.sqlite3"
    ledger.parent.mkdir(parents=True, exist_ok=True)
    return AssistantAI(
        LLMGateway(
            OpenAIResponsesClient(
                key, environ.get("OPENAI_PROJECT") or None, timeout_s=30, base_url=OPENAI_URL
            ),
            SqliteLedger(ledger),
            PriceTable.from_toml(default_price_table_path()),
            BudgetConfig(
                global_lifetime_usd=total,
                global_daily_usd=total,
                per_user_daily_usd=total,
                per_agent_daily_usd=total,
                per_request_max_usd=Decimal("0.005"),
                max_output_tokens_cap=LONG_FORM_TOKENS,
                max_attempts=1,
            ),
            environ=environ,
        )
    )
