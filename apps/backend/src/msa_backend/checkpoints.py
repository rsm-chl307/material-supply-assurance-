"""Durable LangGraph saver binding for the existing agent_state schema."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

import psycopg
from langgraph.checkpoint.postgres import PostgresSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer
from psycopg.rows import dict_row


@contextmanager
def persistent_saver(database_url: str) -> Iterator[PostgresSaver]:
    """Open DML-only saver after reviewed Alembic migration 0006 is applied.

    The URL must belong to a login with the existing msa_agent_rw role. This
    function never calls PostgresSaver.setup(), which would bypass ADR-026 DDL.
    """
    with psycopg.connect(
        database_url,
        autocommit=True,
        row_factory=dict_row,
        prepare_threshold=0,
        options="-c search_path=agent_state",
    ) as conn:
        yield PostgresSaver(conn, serde=JsonPlusSerializer(allowed_msgpack_modules=None))
