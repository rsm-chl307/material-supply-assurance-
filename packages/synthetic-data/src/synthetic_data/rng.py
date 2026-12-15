"""Deterministic, order-independent randomness.

Every random draw is keyed by (seed, purpose, entity id). A draw for one entity therefore does
not depend on how many other entities exist or in which order they were generated: changing
volumes or enabling a scenario never silently reshuffles unrelated records, and generation can
be parallelised later without changing output.
"""

from __future__ import annotations

import hashlib
import random
from collections.abc import Sequence


def derive_seed(seed: int, *keys: str) -> int:
    material = "\x1f".join([str(seed), *keys]).encode("utf-8")
    return int.from_bytes(hashlib.sha256(material).digest()[:8], "big")


def rng_for(seed: int, *keys: str) -> random.Random:
    """A private ``random.Random`` stream for one (purpose, entity) pair."""
    return random.Random(derive_seed(seed, *keys))


def select_ids(seed: int, purpose: str, eligible: Sequence[str], rate: float) -> frozenset[str]:
    """Pick exactly ``round(rate * n)`` ids (at least one when ``rate > 0``), order-independently.

    Using a fixed count instead of per-entity coin flips makes scenario volumes exact and
    reproducible, so every enabled scenario is guaranteed to appear in non-empty data.
    """
    if not 0 <= rate <= 1:
        raise ValueError("rate must be within [0, 1]")
    if rate == 0 or not eligible:
        return frozenset()
    count = min(len(eligible), max(1, round(rate * len(eligible))))
    ranked = sorted(set(eligible), key=lambda i: (derive_seed(seed, "select", purpose, i), i))
    return frozenset(ranked[:count])
