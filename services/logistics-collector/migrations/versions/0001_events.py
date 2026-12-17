"""Append-only collector snapshots and event revisions (ADR-026, P5-WP3)."""

from __future__ import annotations

from alembic import op

revision = "0001"
down_revision: str | None = None
branch_labels = None
depends_on = None

UP = r"""
CREATE TABLE logistics.snapshot (
    snapshot_id      bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    provider_id      text NOT NULL,
    dataset_id       text NOT NULL,
    source_version   char(64) NOT NULL,
    observed_at      timestamptz NOT NULL,
    data_origin      text NOT NULL
                     CHECK (data_origin IN ('REAL_OBSERVED', 'PUBLIC_PROXY', 'SYNTHETIC')),
    event_count      integer NOT NULL CHECK (event_count >= 0),
    issue_count      integer NOT NULL CHECK (issue_count >= 0),
    UNIQUE (provider_id, dataset_id, observed_at, source_version)
);
CREATE INDEX snapshot_latest ON logistics.snapshot (provider_id, dataset_id, observed_at DESC);

CREATE TABLE logistics.event_revision (
    idempotency_key  char(64) NOT NULL,
    revision         integer NOT NULL CHECK (revision >= 1),
    content_hash     char(64) NOT NULL,
    snapshot_id      bigint NOT NULL REFERENCES logistics.snapshot,
    data_origin      text NOT NULL
                     CHECK (data_origin IN ('REAL_OBSERVED', 'PUBLIC_PROXY', 'SYNTHETIC')),
    recorded_at      timestamptz NOT NULL,
    event_json       jsonb NOT NULL,
    PRIMARY KEY (idempotency_key, revision)
);
CREATE INDEX event_revision_snapshot ON logistics.event_revision (snapshot_id);

CREATE VIEW logistics_api.vessel_event_latest AS
SELECT DISTINCT ON (idempotency_key) idempotency_key, revision, data_origin, recorded_at,
       event_json
FROM logistics.event_revision
WHERE event_json #>> '{subject,scope}' = 'VESSEL_CALL'
ORDER BY idempotency_key, revision DESC;

-- Records are immutable; new source values create a new revision.
REVOKE UPDATE, DELETE, TRUNCATE ON logistics.snapshot, logistics.event_revision
  FROM msa_collector_rw;
REVOKE INSERT, UPDATE, DELETE ON logistics.alembic_version_collector FROM msa_collector_rw;
GRANT SELECT ON logistics_api.vessel_event_latest TO msa_backend_rw, msa_backend_ro;
"""

DOWN = r"""
DROP VIEW logistics_api.vessel_event_latest;
DROP TABLE logistics.event_revision;
DROP TABLE logistics.snapshot;
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute(DOWN)
