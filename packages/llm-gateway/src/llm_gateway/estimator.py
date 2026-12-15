"""Conservative local input-token estimate. No network call (the provider's token-counting
endpoint is itself an API call and is not used without authorization)."""

from __future__ import annotations

import math
from decimal import Decimal
from typing import Protocol


class TokenEstimator(Protocol):
    def estimate(self, text: str) -> int: ...


class Utf8ByteEstimator:
    """Upper-bound heuristic: one token per 3 UTF-8 bytes, minimum one token per non-ASCII char.

    English averages ~4 bytes/token, so this over-estimates; CJK characters are 3 bytes each and
    are counted as at least one token. Replace with the model tokenizer once it is verified.
    """

    def estimate(self, text: str) -> int:
        by_bytes = math.ceil(len(text.encode("utf-8")) / 3)
        non_ascii = sum(1 for ch in text if ord(ch) > 127)
        return max(by_bytes, non_ascii, 1 if text else 0)


def with_safety(tokens: int, factor: Decimal) -> int:
    return math.ceil(Decimal(tokens) * factor)
