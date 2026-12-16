"""Retrieval baseline over parsed SPEC / COA chunks (P3-WP3, ADR-024 / ADR-026).

* ``bm25``: lexical baseline, exact and reproducible, in Python.
* ``embedding``: ``EmbeddingProvider`` interface; a deterministic stub for tests, local BGE-M3
  (optional extra ``local-embeddings``) and an OpenAI provider that goes through the LLM
  gateway (written, **not called**: V9 is gated).
* ``fusion``: reciprocal-rank fusion for hybrid retrieval.
* ``store``: PostgreSQL / pgvector storage in the ``retrieval`` schema (insert-only).
* ``evaluation``: query set and Recall@k / MRR on SYNTHETIC documents.

Retrieval finds evidence; it never decides compliance (deterministic rule engine does).
"""
