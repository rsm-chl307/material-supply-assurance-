"""LangGraph Postgres checkpoint tables in the existing agent_state schema.

Revision ID: 0006
Revises: 0005

Hand-written SQL matching the pinned PostgresSaver 3.3.0 table shape (ADR-026).
The application role has DML only; migrations are run by msa_migrator.
"""

from __future__ import annotations

from alembic import op

revision = "0006"
down_revision: str | None = "0005"
branch_labels = None
depends_on = None

UP = r"""
CREATE TABLE agent_state.checkpoint_migrations (v integer PRIMARY KEY);
CREATE TABLE agent_state.checkpoints (
    thread_id text NOT NULL,
    checkpoint_ns text NOT NULL DEFAULT '',
    checkpoint_id text NOT NULL,
    parent_checkpoint_id text,
    type text,
    checkpoint jsonb NOT NULL,
    metadata jsonb NOT NULL DEFAULT '{}',
    PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id)
);
CREATE TABLE agent_state.checkpoint_blobs (
    thread_id text NOT NULL,
    checkpoint_ns text NOT NULL DEFAULT '',
    channel text NOT NULL,
    version text NOT NULL,
    type text NOT NULL,
    blob bytea,
    PRIMARY KEY (thread_id, checkpoint_ns, channel, version)
);
CREATE TABLE agent_state.checkpoint_writes (
    thread_id text NOT NULL,
    checkpoint_ns text NOT NULL DEFAULT '',
    checkpoint_id text NOT NULL,
    task_id text NOT NULL,
    idx integer NOT NULL,
    channel text NOT NULL,
    type text,
    blob bytea NOT NULL,
    task_path text NOT NULL DEFAULT '',
    PRIMARY KEY (thread_id, checkpoint_ns, checkpoint_id, task_id, idx)
);
CREATE INDEX checkpoints_thread_id_idx ON agent_state.checkpoints(thread_id);
CREATE INDEX checkpoint_blobs_thread_id_idx ON agent_state.checkpoint_blobs(thread_id);
CREATE INDEX checkpoint_writes_thread_id_idx ON agent_state.checkpoint_writes(thread_id);
INSERT INTO agent_state.checkpoint_migrations(v)
SELECT generate_series(0, 9);
REVOKE ALL ON agent_state.checkpoint_migrations FROM msa_agent_rw;
GRANT SELECT, INSERT, UPDATE, DELETE ON agent_state.checkpoints,
    agent_state.checkpoint_blobs, agent_state.checkpoint_writes TO msa_agent_rw;
"""

DOWN = r"""
DROP TABLE agent_state.checkpoint_writes;
DROP TABLE agent_state.checkpoint_blobs;
DROP TABLE agent_state.checkpoints;
DROP TABLE agent_state.checkpoint_migrations;
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute(DOWN)
