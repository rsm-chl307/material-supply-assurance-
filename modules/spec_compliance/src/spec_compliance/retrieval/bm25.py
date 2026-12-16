"""Okapi BM25 over an in-memory corpus (the measured lexical baseline)."""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass

from spec_compliance.retrieval.text import tokenize


@dataclass(frozen=True, slots=True)
class Scored:
    key: str
    score: float


class Bm25Index:
    def __init__(
        self, docs: Sequence[tuple[str, str]], *, k1: float = 1.5, b: float = 0.75
    ) -> None:
        if not docs:
            raise ValueError("empty corpus")
        keys = [k for k, _ in docs]
        if len(set(keys)) != len(keys):
            raise ValueError("duplicate document keys")
        self.k1, self.b = k1, b
        self._keys = keys
        self._tf = [Counter(tokenize(t)) for _, t in docs]
        self._len = [sum(tf.values()) for tf in self._tf]
        self._avg = sum(self._len) / len(self._len) or 1.0
        df: Counter[str] = Counter()
        for tf in self._tf:
            df.update(tf.keys())
        n = len(docs)
        self._idf = {t: math.log(1 + (n - f + 0.5) / (f + 0.5)) for t, f in df.items()}

    def search(self, query: str, k: int | None = None) -> list[Scored]:
        """All documents with a positive score, best first; ties broken by key (stable)."""
        q = Counter(tokenize(query))
        out = []
        for key, tf, dl in zip(self._keys, self._tf, self._len, strict=True):
            s = 0.0
            for term, qf in q.items():
                f = tf.get(term)
                if not f:
                    continue
                norm = f + self.k1 * (1 - self.b + self.b * dl / self._avg)
                s += qf * self._idf[term] * f * (self.k1 + 1) / norm
            if s > 0:
                out.append(Scored(key, s))
        out.sort(key=lambda x: (-x.score, x.key))
        return out if k is None else out[:k]
