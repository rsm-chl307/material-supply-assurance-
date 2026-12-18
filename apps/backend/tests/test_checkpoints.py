"""Durable checkpoint resume across independent saver instances (local DB opt-in)."""

from __future__ import annotations

import os
from uuid import uuid4

import psycopg
import pytest
from test_workflows import forecast, recommendation

from msa_backend.checkpoints import persistent_saver
from msa_backend.workflows import WorkflowRequest, WorkflowRunner

LOCAL_URL = os.environ.get("MSA_MIGRATOR_DATABASE_URL")


@pytest.mark.localdb
@pytest.mark.skipif(not LOCAL_URL, reason="MSA_MIGRATOR_DATABASE_URL not set (local DB opt-in)")
def test_checkpoint_resume_after_new_runner() -> None:
    assert LOCAL_URL is not None
    thread_id = f"checkpoint-test-{uuid4().hex}"
    request = WorkflowRequest(
        task="cross_module",
        forecast=forecast(),
        recommendations=(recommendation(),),
        review_required=True,
    )
    try:
        with persistent_saver(LOCAL_URL) as saver:
            first = WorkflowRunner(
                narrator=lambda _risk, _actions: "Synthetic review", checkpointer=saver
            )
            assert first.start(request, thread_id=thread_id).status == "PENDING_REVIEW"
        with persistent_saver(LOCAL_URL) as saver:
            second = WorkflowRunner(
                narrator=lambda _risk, _actions: "Synthetic review", checkpointer=saver
            )
            resumed = second.resume(thread_id=thread_id, accepted=True)
            assert resumed.status == "COMPLETE"
            assert resumed.commentary == "Synthetic review"
        with psycopg.connect(LOCAL_URL, autocommit=True) as conn:
            assert conn.execute(
                "SELECT has_table_privilege('msa_agent_rw', 'agent_state.checkpoints', 'INSERT')"
            ).fetchone() == (True,)
            assert conn.execute(
                "SELECT has_table_privilege('msa_agent_rw', "
                "'agent_state.checkpoint_migrations', 'INSERT')"
            ).fetchone() == (False,)
            assert conn.execute(
                "SELECT has_table_privilege('msa_backend_rw', 'agent_state.checkpoints', 'INSERT')"
            ).fetchone() == (False,)
    finally:
        with psycopg.connect(LOCAL_URL, autocommit=True) as conn:
            for table in ("checkpoint_writes", "checkpoints", "checkpoint_blobs"):
                conn.execute(f"DELETE FROM agent_state.{table} WHERE thread_id=%s", (thread_id,))
