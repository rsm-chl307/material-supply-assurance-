# Retrieval storage in PostgreSQL / pgvector: PROPOSAL

> **Status: APPROVED (ADR-026, 2026-12-15) and implemented in local `msa_dev`** by `apps/backend/migrations/versions/0002_retrieval.py`. The proposal text below is unchanged.

| Item | Value |
|---|---|
| Plan | P3-WP3 retrieval baseline; P3-WP4 / V9 benchmark (gated) |
| Decisions | A3 (embedding strategy), B6 Q2 (local embedding capability), ADR-024 (local PostgreSQL + pgvector, BGE-M3) |
| Companion | `apps/backend/docs/PERSISTENCE_PROPOSAL.md`, which reserves the `retrieval` schema and defines the role conventions used here |

## 1. What is stored where

| Store | Content | Why |
|---|---|---|
| PostgreSQL tables (`retrieval` schema) | Parsed documents, chunks (text, page / sheet / cell, parameter id), chunk lexical index (`tsvector`), embedding-model registry, retrieval evaluation runs | Relational metadata with provenance; joins back to evidence locations for citations |
| pgvector columns (same schema) | One embedding per chunk **per embedding model and version** | Nearest-neighbour search inside the same database. No separate vector database; zero extra cost. |
| Not stored here | Business records, compliance verdicts, audit | Other schemas: see the persistence proposal |

## 2. Tables (DDL as proposed)

```sql
CREATE SCHEMA retrieval AUTHORIZATION msa_migrator;

-- One row per source document version (identified by file hash).
CREATE TABLE retrieval.document (
    document_key     text PRIMARY KEY,           -- document_id + ':' + sha256[:16]
    document_id      text NOT NULL,              -- from the document header ("Document No.")
    doc_type         text NOT NULL CHECK (doc_type IN ('SPEC','COA')),
    file_format      text NOT NULL CHECK (file_format IN ('pdf','xlsx')),
    file_sha256      char(64) NOT NULL,
    source_reference text NOT NULL,              -- path / URI; never file contents
    material_family  text,
    spec_id          text,
    spec_version     text,
    data_origin      text NOT NULL CHECK (data_origin IN ('REAL_OBSERVED','PUBLIC_PROXY','SYNTHETIC')),
    parser_version   text NOT NULL,
    parsed_at        timestamptz NOT NULL,
    UNIQUE (document_id, file_sha256)
);

-- Structure-aware chunks from spec_compliance.parsing (DocumentChunk).
CREATE TABLE retrieval.chunk (
    chunk_id      text PRIMARY KEY,              -- deterministic CHUNK-<sha256> from the parser
    document_key  text NOT NULL REFERENCES retrieval.document ON DELETE RESTRICT,
    kind          text NOT NULL,                 -- header / table_row / free_text
    ordinal       integer NOT NULL,
    page          integer,
    sheet         text,
    cell_range    text,
    parameter_id  text,                          -- canonical parameter when known
    text          text NOT NULL,
    text_sha256   char(64) NOT NULL,
    lexical       tsvector GENERATED ALWAYS AS (to_tsvector('simple', text)) STORED,
    UNIQUE (document_key, kind, ordinal)
);
CREATE INDEX chunk_lexical_gin ON retrieval.chunk USING gin (lexical);
CREATE INDEX chunk_parameter   ON retrieval.chunk (parameter_id);

-- Registry: one row per embedding model + revision + settings.
CREATE TABLE retrieval.embedding_model (
    model_key     text PRIMARY KEY,              -- e.g. 'bge-m3@5617a9f:dense:norm'
    provider      text NOT NULL,                 -- 'local' | 'openai'
    model_name    text NOT NULL,                 -- 'BAAI/bge-m3' | 'text-embedding-3-small'
    revision      text NOT NULL,                 -- HF commit / API model snapshot
    dimensions    integer NOT NULL,
    normalized    boolean NOT NULL,
    settings      jsonb NOT NULL DEFAULT '{}',   -- max_length, batch size, prefixes
    registered_at timestamptz NOT NULL
);

-- One table per model key (the dimension is fixed per column). Insert-only: re-embedding
-- with another model or revision means a NEW table, never an overwrite.
CREATE TABLE retrieval.emb_bge_m3_v1 (
    chunk_id    text PRIMARY KEY REFERENCES retrieval.chunk ON DELETE RESTRICT,
    model_key   text NOT NULL REFERENCES retrieval.embedding_model,
    embedding   vector(1024) NOT NULL,
    embedded_at timestamptz NOT NULL
);
CREATE INDEX emb_bge_m3_v1_hnsw ON retrieval.emb_bge_m3_v1
    USING hnsw (embedding vector_cosine_ops);

-- Created only when V9 (paid OpenAI embedding calls) is authorized:
-- retrieval.emb_openai_small_v1 (... embedding vector(1536) ...), same shape.

-- Reproducible retrieval evaluations (P3-WP3 / V9).
CREATE TABLE retrieval.eval_run (
    run_id      text PRIMARY KEY,
    created_at  timestamptz NOT NULL,
    data_origin text NOT NULL,
    dataset_ref text NOT NULL,                   -- e.g. docs set manifest sha256
    method      text NOT NULL,                   -- bm25 | dense:<model_key> | hybrid:<...>
    config      jsonb NOT NULL,
    metrics     jsonb NOT NULL                   -- Recall@k, MRR, per query type
);
```

**Roles** (same conventions as the persistence proposal):
- `msa_migrator` owns the schema and runs DDL through migrations only.
- `msa_indexer_rw` may INSERT into `document`, `chunk`, `emb_*` and `eval_run`. It has no UPDATE or DELETE on embeddings.
- `msa_backend_ro` may SELECT.

## 3. How data gets in

1. **Parse.** `spec_compliance.parsing.parse_document` → `DocumentChunk`s (deterministic ids, evidence locations).
2. **Index.** An indexer validates the chunks and inserts `document` + `chunk` in one transaction. The same file hash means a no-op, so re-runs are idempotent.
3. **Embed.** An embedder behind an `EmbeddingProvider` interface writes `emb_<model>` rows:
   - local BGE-M3 on CPU, in small batches;
   - OpenAI only after V9 authorization.

   A chunk already embedded for that model is skipped.
4. **Query.**
   - **Lexical baseline:** BM25, computed in Python over the chunk texts for exact, reproducible scoring. The `tsvector` index serves fast production lexical search.
   - **Dense:** cosine distance `<=>` on the HNSW index.
   - **Hybrid:** reciprocal-rank fusion.

   Results carry `chunk_id → page / sheet / cell` for citations.

## 4. Choices and reasons

| Choice | Reason |
|---|---|
| One embedding table per model version | pgvector columns have a fixed dimension. Insert-only tables keep every benchmark reproducible, and comparing BGE-M3 with OpenAI small needs both side by side. |
| `simple` text-search configuration | Documents are English and queries may be Traditional Chinese. Language-specific stemming is not assumed; BM25 in Python is the measured baseline. |
| HNSW, cosine | A good default for under ~100k chunks. The standard synthetic set is about 4–5k chunks, roughly 20 MB of vectors. |
| CPU embedding | Measured 2026-12-15: BGE-M3 on CPU embeds about 5.9 chunks/s with about 2 GB peak RSS, so a full standard set takes about 15 minutes. Embedding is incremental: chunks already embedded are skipped. |
| Store paths and hashes, not file contents | The files stay in `data/` (git-ignored). The database holds evidence locations and text chunks only. |
| `data_origin` on every document | Keeps SYNTHETIC and real documents apart. Whether real data gets a separate database is persistence decision 3. |

## 5. Owner decisions requested

1. Approve this schema (tables, one-table-per-model rule, roles) for local `msa_dev`.
2. Approve creating these tables in `msa_dev` with **plain SQL migrations for now** (`retrieval/migrations/0001_*.sql`, applied by a small runner), or wait for the persistence-proposal decision on Alembic.
3. Confirm that `msa_dev` holds SYNTHETIC data only. Real or public documents would go to a separate database (persistence decision 3).
