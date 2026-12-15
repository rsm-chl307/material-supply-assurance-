"""Single choke point for paid LLM / embedding calls with an app-level spend guard (V10).

No provider SDK is bundled: a concrete client is added only with the authorized V7 test.
"""

from llm_gateway.budget import BudgetConfig
from llm_gateway.errors import (
    BudgetExceededError,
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
from llm_gateway.gateway import GatewayResult, LLMGateway, LLMRequest
from llm_gateway.ledger import SqliteLedger
from llm_gateway.pricing import PriceTable

__all__ = [
    "BudgetConfig",
    "BudgetExceededError",
    "GatewayError",
    "GatewayResult",
    "GatewayUnavailableError",
    "InvalidRequestError",
    "KillSwitchActiveError",
    "LLMGateway",
    "LLMRequest",
    "PriceTable",
    "ProviderBillingError",
    "ProviderOutcomeUnknownError",
    "ProviderRequestError",
    "RateLimitedError",
    "SqliteLedger",
    "UnknownModelError",
]
