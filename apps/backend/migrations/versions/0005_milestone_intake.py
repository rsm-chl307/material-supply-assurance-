"""Persist backend-validated shipment milestones (P5-WP4).

Revision ID: 0005
Revises: 0004
"""

from __future__ import annotations

from alembic import op

revision = "0005"
down_revision: str | None = "0004"
branch_labels = None
depends_on = None

UP = r"""
CREATE TABLE core.milestone_event (
    idempotency_key char(64) NOT NULL,
    revision integer NOT NULL CHECK (revision >= 1),
    shipment_id text NOT NULL CHECK (shipment_id <> ''),
    shipment_line_id text,
    payload jsonb NOT NULL,
    data_origin text NOT NULL CHECK (data_origin IN ('REAL_OBSERVED','PUBLIC_PROXY','SYNTHETIC')),
    received_at timestamptz NOT NULL,
    accepted_by text NOT NULL CHECK (accepted_by <> ''),
    PRIMARY KEY (idempotency_key, revision),
    CHECK (payload->>'revision' = revision::text),
    CHECK (payload->'subject'->>'shipment_id' = shipment_id),
    CHECK (payload->'provenance'->>'data_origin' = data_origin)
);
CREATE INDEX milestone_event_shipment_latest
  ON core.milestone_event (shipment_id, idempotency_key, revision DESC);
REVOKE UPDATE, DELETE ON core.milestone_event FROM msa_backend_rw;
CREATE TRIGGER milestone_event_no_change BEFORE UPDATE OR DELETE ON core.milestone_event
  FOR EACH ROW EXECUTE FUNCTION audit.reject_change();
"""

DOWN = r"""
DROP TABLE core.milestone_event;
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute(DOWN)
