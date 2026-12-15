"""retrieval schema tables (docs/architecture/RETRIEVAL_STORAGE_PROPOSAL.md, ADR-026).

Revision ID: 0002
Revises: 0001
"""

from __future__ import annotations

from alembic import op

revision = "0002"
down_revision: str | None = "0001"
branch_labels = None
depends_on = None

UP = r"""
CREATE TABLE retrieval.document (
    document_key     text PRIMARY KEY,
    document_id      text NOT NULL,
    doc_type         text NOT NULL CHECK (doc_type IN ('SPEC', 'COA')),
    file_format      text NOT NULL CHECK (file_format IN ('pdf', 'xlsx')),
    file_sha256      char(64) NOT NULL,
    source_reference text NOT NULL,
    material_family  text,
    spec_id          text,
    spec_version     text,
    data_origin      text NOT NULL
                     CHECK (data_origin IN ('REAL_OBSERVED', 'PUBLIC_PROXY', 'SYNTHETIC')),
    parser_version   text NOT NULL,
    parsed_at        timestamptz NOT NULL,
    UNIQUE (document_id, file_sha256)
);

CREATE TABLE retrieval.chunk (
    chunk_id      text PRIMARY KEY,
    document_key  text NOT NULL REFERENCES retrieval.document ON DELETE RESTRICT,
    kind          text NOT NULL,
    ordinal       integer NOT NULL,
    page          integer,
    sheet         text,
    cell_range    text,
    parameter_id  text,
    text          text NOT NULL,
    text_sha256   char(64) NOT NULL,
    lexical       tsvector GENERATED ALWAYS AS (to_tsvector('simple', text)) STORED,
    UNIQUE (document_key, kind, ordinal)
);
CREATE INDEX chunk_lexical_gin ON retrieval.chunk USING gin (lexical);
CREATE INDEX chunk_parameter ON retrieval.chunk (parameter_id);

CREATE TABLE retrieval.embedding_model (
    model_key     text PRIMARY KEY,
    provider      text NOT NULL CHECK (provider IN ('local', 'openai')),
    model_name    text NOT NULL,
    revision      text NOT NULL,
    dimensions    integer NOT NULL CHECK (dimensions > 0),
    normalized    boolean NOT NULL,
    settings      jsonb NOT NULL DEFAULT '{}'::jsonb,
    registered_at timestamptz NOT NULL
);

-- One table per model version; insert-only (no UPDATE / DELETE grant).
CREATE TABLE retrieval.emb_bge_m3_v1 (
    chunk_id    text PRIMARY KEY REFERENCES retrieval.chunk ON DELETE RESTRICT,
    model_key   text NOT NULL REFERENCES retrieval.embedding_model,
    embedding   public.vector(1024) NOT NULL,
    embedded_at timestamptz NOT NULL
);
CREATE INDEX emb_bge_m3_v1_hnsw ON retrieval.emb_bge_m3_v1
    USING hnsw (embedding public.vector_cosine_ops);

CREATE TABLE retrieval.eval_run (
    run_id      text PRIMARY KEY,
    created_at  timestamptz NOT NULL,
    data_origin text NOT NULL
                CHECK (data_origin IN ('REAL_OBSERVED', 'PUBLIC_PROXY', 'SYNTHETIC')),
    dataset_ref text NOT NULL,
    method      text NOT NULL,
    config      jsonb NOT NULL,
    metrics     jsonb NOT NULL
);
"""

DOWN = r"""
DROP TABLE retrieval.eval_run;
DROP TABLE retrieval.emb_bge_m3_v1;
DROP TABLE retrieval.embedding_model;
DROP TABLE retrieval.chunk;
DROP TABLE retrieval.document;
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute(DOWN)
