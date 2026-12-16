"""Reciprocal-rank fusion (Cormack et al., 2009): score = sum over lists of 1 / (k0 + rank)."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence

RRF_K0 = 60


def rrf(rankings: Sequence[Sequence[str]], k0: int = RRF_K0) -> list[str]:
    score: dict[str, float] = defaultdict(float)
    for ranking in rankings:
        for rank, key in enumerate(ranking, start=1):
            score[key] += 1.0 / (k0 + rank)
    return sorted(score, key=lambda key: (-score[key], key))
