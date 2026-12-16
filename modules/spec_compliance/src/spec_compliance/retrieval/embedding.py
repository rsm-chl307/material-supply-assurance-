"""Embedding providers behind one interface (A3, B6 Q2, ADR-024).

* ``HashingEmbedder``: deterministic stub for offline tests (no model, no network).
* ``BgeM3Embedder``: local BAAI/bge-m3 on CPU from ``data/models/bge-m3``; needs the optional
  extra ``local-embeddings`` (PyTorch CPU, ADR-025). Never downloads: ``local_files_only``.
* ``GatewayEmbedder``: paid embeddings (e.g. ``text-embedding-3-small``) **only** through the
  LLM gateway, so the spend guard and kill switch apply. Written for V9; not called until V9 is
  authorized (HANDOFF §4).

Vectors are L2-normalised so cosine similarity is a dot product.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol, runtime_checkable

from spec_compliance.retrieval.text import tokenize


@dataclass(frozen=True, slots=True)
class ModelInfo:
    """One registry row in ``retrieval.embedding_model``."""

    model_key: str
    provider: str  # "local" | "openai"
    model_name: str
    revision: str
    dimensions: int
    normalized: bool = True
    settings: dict[str, Any] = field(default_factory=dict)


@runtime_checkable
class EmbeddingProvider(Protocol):
    @property
    def info(self) -> ModelInfo: ...

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


def l2_normalise(v: Sequence[float]) -> list[float]:
    n = math.sqrt(sum(x * x for x in v))
    if n == 0:
        raise ValueError("zero vector cannot be normalised")
    return [x / n for x in v]


class HashingEmbedder:
    """Feature hashing of tokens into ``dimensions`` buckets (signed). Test stub only."""

    def __init__(self, dimensions: int = 64) -> None:
        self._info = ModelInfo("hashing@test", "local", "hashing-stub", "1", dimensions)

    @property
    def info(self) -> ModelInfo:
        return self._info

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        out = []
        for text in texts:
            v = [0.0] * self._info.dimensions
            for tok in tokenize(text) or ["<empty>"]:
                h = hashlib.sha256(tok.encode()).digest()
                v[int.from_bytes(h[:4], "big") % len(v)] += 1.0 if h[4] & 1 else -1.0
            out.append(l2_normalise(v) if any(v) else l2_normalise([1.0] + [0.0] * (len(v) - 1)))
        return out


BGE_M3_REVISION = "5617a9f61b028005a4858fdac845db406aefb181"  # pinned in docs/data/README.md


class BgeM3Embedder:
    """Dense BGE-M3 (1024 d) on CPU, small batches (7 GB RAM host; ~2 GB peak measured)."""

    def __init__(self, model_dir: Path, *, batch_size: int = 16, max_seq_length: int = 512) -> None:
        if not (model_dir / "config.json").is_file():
            raise FileNotFoundError(f"BGE-M3 not found at {model_dir} (see docs/data/README.md)")
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:  # pragma: no cover - depends on the optional extra
            raise RuntimeError(
                "install the optional extra: uv sync --extra local-embeddings"
            ) from exc
        self._model = SentenceTransformer(str(model_dir), device="cpu", local_files_only=True)
        self._model.max_seq_length = max_seq_length
        self._batch = batch_size
        self._info = ModelInfo(
            model_key=f"bge-m3@{BGE_M3_REVISION[:12]}",
            provider="local",
            model_name="BAAI/bge-m3",
            revision=BGE_M3_REVISION,
            dimensions=1024,
            settings={"device": "cpu", "max_seq_length": max_seq_length, "pooling": "cls"},
        )

    @property
    def info(self) -> ModelInfo:
        return self._info

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        vecs = self._model.encode(
            list(texts),
            batch_size=self._batch,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return [[float(x) for x in row] for row in vecs]


class GatewayLike(Protocol):
    """The part of ``llm_gateway.LLMGateway`` this provider uses."""

    def call(self, request: Any) -> Any: ...


class GatewayEmbedder:
    """Paid embeddings through the LLM gateway (spend guard, ledger, kill switch).

    The gateway's provider client must return ``output`` as a list of vectors, one per input,
    in input order. Not used by tests against a real provider; V9 is gated.
    """

    def __init__(
        self,
        gateway: GatewayLike,
        *,
        model: str = "text-embedding-3-small",
        dimensions: int = 1536,
        user_id: str = "retrieval-indexer",
        agent: str = "retrieval",
    ) -> None:
        self._gw = gateway
        self._model = model
        self._user, self._agent = user_id, agent
        self._info = ModelInfo(f"{model}@api", "openai", model, "api", dimensions)

    @property
    def info(self) -> ModelInfo:
        return self._info

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        from llm_gateway import LLMRequest

        result = self._gw.call(
            LLMRequest(
                user_id=self._user,
                agent=self._agent,
                model=self._model,
                input_text="\n".join(texts),
                payload={"kind": "embedding", "model": self._model, "input": list(texts)},
            )
        )
        vectors = result.response.output
        if not isinstance(vectors, list) or len(vectors) != len(texts):
            raise ValueError("embedding response does not match the inputs")
        out = []
        for v in vectors:
            if len(v) != self._info.dimensions:
                raise ValueError(f"expected {self._info.dimensions} dimensions, got {len(v)}")
            out.append(l2_normalise([float(x) for x in v]))
        return out
