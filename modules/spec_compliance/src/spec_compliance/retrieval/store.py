"""PostgreSQL / pgvector storage in the ``retrieval`` schema (ADR-026, revision 0002).

Insert-only, as the ``msa_indexer`` login (member of ``msa_indexer_rw``: INSERT / SELECT only).
Re-running is idempotent: a document version (same id and file hash) is indexed once, and a
chunk already embedded for a model is skipped. The caller owns the transaction (``commit`` or
``rollback`` on the connection); tests always roll back.

Chunk ids in storage are derived from the **document version** (``document_key``), because the
parser's ids depend only on the document id and would collide between two versions of a file.
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import psycopg

from spec_compliance.parsing import DocumentChunk
from spec_compliance.retrieval.embedding import ModelInfo

#: One table per model and version (proposal §4); only names listed here are ever queried.
EMBEDDING_TABLES: dict[str, str] = {"BAAI/bge-m3": "retrieval.emb_bge_m3_v1"}
TABLE_DIMENSIONS: dict[str, int] = {"retrieval.emb_bge_m3_v1": 1024}


@dataclass(frozen=True, slots=True)
class IndexedDocument:
    document_id: str
    doc_type: str  # SPEC | COA
    file_format: str  # pdf | xlsx
    file_sha256: str
    source_reference: str
    data_origin: str
    parser_version: str
    parsed_at: datetime
    material_family: str | None = None
    spec_id: str | None = None
    spec_version: str | None = None

    @property
    def document_key(self) -> str:
        return f"{self.document_id}:{self.file_sha256[:16]}"


@dataclass(frozen=True, slots=True)
class StoredChunk:
    chunk_id: str
    document_key: str
    document_id: str
    doc_type: str
    material_family: str | None
    kind: str
    ordinal: int
    parameter_id: str | None
    text: str


def storage_chunk_id(document_key: str, kind: str, ordinal: int) -> str:
    return "CHUNK-" + hashlib.sha256(f"{document_key}|{kind}|{ordinal}".encode()).hexdigest()[:24]


def vector_literal(v: Sequence[float]) -> str:
    return "[" + ",".join(repr(float(x)) for x in v) + "]"


def _table_for(info: ModelInfo) -> str:
    table = EMBEDDING_TABLES.get(info.model_name)
    if table is None:
        raise ValueError(f"no embedding table for {info.model_name}; add a migration first")
    if TABLE_DIMENSIONS[table] != info.dimensions:
        raise ValueError(
            f"{table} holds {TABLE_DIMENSIONS[table]}-d vectors, not {info.dimensions}"
        )
    return table


class RetrievalStore:
    def __init__(self, conn: psycopg.Connection[Any]) -> None:
        self.conn = conn

    # ---------------------------------------------------------------- indexing

    def index_document(self, doc: IndexedDocument, chunks: Sequence[DocumentChunk]) -> bool:
        """Insert the document version and its chunks. False if it was already indexed."""
        if doc.data_origin != "SYNTHETIC":
            # ADR-026: msa_dev holds SYNTHETIC data only; real/public data needs its own DB.
            raise ValueError("msa_dev accepts SYNTHETIC documents only (ADR-026)")
        key = doc.document_key
        cur = self.conn.execute(
            "INSERT INTO retrieval.document (document_key, document_id, doc_type, file_format, "
            "file_sha256, source_reference, material_family, spec_id, spec_version, data_origin, "
            "parser_version, parsed_at) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) "
            "ON CONFLICT DO NOTHING",
            (
                key,
                doc.document_id,
                doc.doc_type,
                doc.file_format,
                doc.file_sha256,
                doc.source_reference,
                doc.material_family,
                doc.spec_id,
                doc.spec_version,
                doc.data_origin,
                doc.parser_version,
                doc.parsed_at,
            ),
        )
        if cur.rowcount == 0:
            return False
        with self.conn.cursor() as c:
            c.executemany(
                "INSERT INTO retrieval.chunk (chunk_id, document_key, kind, ordinal, page, sheet, "
                "cell_range, parameter_id, text, text_sha256) "
                "VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)",
                [
                    (
                        storage_chunk_id(key, str(ch.kind), ch.ordinal),
                        key,
                        str(ch.kind),
                        ch.ordinal,
                        ch.locator.page,
                        ch.locator.sheet,
                        ch.locator.cell,
                        ch.parameter,
                        ch.text,
                        hashlib.sha256(ch.text.encode()).hexdigest(),
                    )
                    for ch in chunks
                ],
            )
        return True

    def register_model(self, info: ModelInfo, at: datetime) -> None:
        self.conn.execute(
            "INSERT INTO retrieval.embedding_model VALUES (%s,%s,%s,%s,%s,%s,%s,%s) "
            "ON CONFLICT DO NOTHING",
            (
                info.model_key,
                info.provider,
                info.model_name,
                info.revision,
                info.dimensions,
                info.normalized,
                json.dumps(info.settings, sort_keys=True),
                at,
            ),
        )
        row = self.conn.execute(
            "SELECT revision, dimensions FROM retrieval.embedding_model WHERE model_key = %s",
            (info.model_key,),
        ).fetchone()
        if row != (info.revision, info.dimensions):
            raise ValueError(f"model {info.model_key} is registered with different settings")

    def missing_embeddings(
        self, info: ModelInfo, limit: int | None = None
    ) -> list[tuple[str, str]]:
        table = _table_for(info)
        sql = (
            f"SELECT c.chunk_id, c.text FROM retrieval.chunk c "
            f"WHERE NOT EXISTS (SELECT 1 FROM {table} e WHERE e.chunk_id = c.chunk_id) "
            "ORDER BY c.chunk_id"
        )
        if limit is not None:
            sql += f" LIMIT {int(limit)}"
        return [(r[0], r[1]) for r in self.conn.execute(sql).fetchall()]

    def insert_embeddings(
        self, info: ModelInfo, rows: Iterable[tuple[str, Sequence[float]]], at: datetime
    ) -> int:
        table = _table_for(info)
        data = []
        for chunk_id, vec in rows:
            if len(vec) != info.dimensions:
                raise ValueError(f"{chunk_id}: {len(vec)} dimensions, expected {info.dimensions}")
            data.append((chunk_id, info.model_key, vector_literal(vec), at))
        with self.conn.cursor() as c:
            c.executemany(
                f"INSERT INTO {table} (chunk_id, model_key, embedding, embedded_at) "
                "VALUES (%s, %s, %s::vector, %s) ON CONFLICT DO NOTHING",
                data,
            )
        return len(data)

    # ---------------------------------------------------------------- reading

    def chunks(self, *, material_family: str | None = None) -> list[StoredChunk]:
        rows = self.conn.execute(
            "SELECT c.chunk_id, c.document_key, d.document_id, d.doc_type, d.material_family, "
            "c.kind, c.ordinal, c.parameter_id, c.text FROM retrieval.chunk c "
            "JOIN retrieval.document d USING (document_key) "
            "WHERE %s::text IS NULL OR d.material_family = %s "
            "ORDER BY c.document_key, c.ordinal",
            (material_family, material_family),
        ).fetchall()
        return [StoredChunk(*r) for r in rows]

    def embeddings(self, info: ModelInfo, chunk_ids: Sequence[str]) -> dict[str, list[float]]:
        table = _table_for(info)
        rows = self.conn.execute(
            f"SELECT chunk_id, embedding::text FROM {table} "
            "WHERE model_key = %s AND chunk_id = ANY(%s)",
            (info.model_key, list(chunk_ids)),
        ).fetchall()
        return {r[0]: [float(x) for x in r[1].strip("[]").split(",")] for r in rows}

    def dense_search(
        self,
        info: ModelInfo,
        query: Sequence[float],
        k: int,
        *,
        material_family: str | None = None,
        document_key: str | None = None,
    ) -> list[tuple[str, float]]:
        """Approximate nearest neighbours on the HNSW index (cosine distance ``<=>``).

        Filtered queries use pgvector's iterative index scan so a filter cannot starve the
        result list. Returns (chunk_id, cosine similarity).
        """
        table = _table_for(info)
        self.conn.execute("SET LOCAL hnsw.iterative_scan = relaxed_order")
        rows = self.conn.execute(
            f"SELECT e.chunk_id, 1 - (e.embedding <=> %s::vector) AS sim "
            f"FROM {table} e JOIN retrieval.chunk c USING (chunk_id) "
            "JOIN retrieval.document d USING (document_key) "
            "WHERE e.model_key = %s AND (%s::text IS NULL OR d.material_family = %s) "
            "AND (%s::text IS NULL OR c.document_key = %s) "
            "ORDER BY e.embedding <=> %s::vector LIMIT %s",
            (
                vector_literal(query),
                info.model_key,
                material_family,
                material_family,
                document_key,
                document_key,
                vector_literal(query),
                k,
            ),
        ).fetchall()
        return [(r[0], float(r[1])) for r in rows]

    def record_eval_run(
        self,
        run_id: str,
        at: datetime,
        dataset_ref: str,
        method: str,
        config: dict[str, Any],
        metrics: dict[str, Any],
    ) -> None:
        self.conn.execute(
            "INSERT INTO retrieval.eval_run VALUES (%s,%s,'SYNTHETIC',%s,%s,%s,%s)",
            (run_id, at, dataset_ref, method, json.dumps(config), json.dumps(metrics)),
        )
