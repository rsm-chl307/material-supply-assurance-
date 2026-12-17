"""Separate specification drafts and authoritative records (P8-WP2).

Revision ID: 0004
Revises: 0003
"""

from __future__ import annotations

from alembic import op

revision = "0004"
down_revision: str | None = "0003"
branch_labels = None
depends_on = None

UP = r"""
CREATE TABLE work.spec_requirement_draft (
    requirement_id text PRIMARY KEY,
    payload jsonb NOT NULL CHECK (payload->>'status' = 'DRAFT'),
    data_origin text NOT NULL CHECK (data_origin IN ('REAL_OBSERVED','PUBLIC_PROXY','SYNTHETIC')),
    unresolved_rows integer NOT NULL DEFAULT 0 CHECK (unresolved_rows >= 0),
    created_by text NOT NULL CHECK (created_by <> ''),
    created_kind text NOT NULL DEFAULT 'AGENT' CHECK (created_kind IN ('HUMAN','AGENT')),
    created_at timestamptz NOT NULL DEFAULT now(),
    reviewed_by text,
    reviewed_at timestamptz,
    reviewed_payload_hash char(64),
    approved_at timestamptz,
    CHECK ((reviewed_by IS NULL) = (reviewed_at IS NULL)),
    CHECK ((reviewed_by IS NULL) = (reviewed_payload_hash IS NULL))
);
-- The agent role can only submit DRAFT payloads. It cannot mark a draft reviewed,
-- edit an already reviewed payload, approve, or access core/audit base tables.
REVOKE ALL ON work.spec_requirement_draft FROM msa_agent_rw;
GRANT INSERT (requirement_id, payload, data_origin, unresolved_rows, created_by)
  ON work.spec_requirement_draft TO msa_agent_rw;
GRANT SELECT ON work.spec_requirement_draft TO msa_agent_rw;

CREATE TABLE core.spec_requirement (
    requirement_id text PRIMARY KEY,
    payload jsonb NOT NULL CHECK (payload->>'status' = 'APPROVED'),
    data_origin text NOT NULL CHECK (data_origin IN ('REAL_OBSERVED','PUBLIC_PROXY','SYNTHETIC')),
    source_draft_id text NOT NULL REFERENCES work.spec_requirement_draft(requirement_id),
    unresolved_rows integer NOT NULL CHECK (unresolved_rows >= 0),
    approved_by text NOT NULL CHECK (approved_by <> ''),
    approved_at timestamptz NOT NULL
);
REVOKE UPDATE, DELETE ON core.spec_requirement FROM msa_backend_rw;
CREATE TRIGGER spec_requirement_no_change BEFORE UPDATE OR DELETE ON core.spec_requirement
  FOR EACH ROW EXECUTE FUNCTION audit.reject_change();

CREATE TABLE core.compliance_verdict (
    verdict_id text PRIMARY KEY,
    payload jsonb NOT NULL,
    checks jsonb NOT NULL,
    outcome text NOT NULL CHECK (outcome IN ('PASS','FAIL','NEEDS_REVIEW','UNKNOWN')),
    data_origin text NOT NULL CHECK (data_origin IN ('REAL_OBSERVED','PUBLIC_PROXY','SYNTHETIC')),
    incomplete_source boolean NOT NULL,
    decided_by text NOT NULL CHECK (decided_by <> ''),
    decided_at timestamptz NOT NULL,
    CHECK (payload->>'outcome' = outcome),
    CHECK (NOT (outcome = 'PASS' AND incomplete_source))
);
REVOKE UPDATE, DELETE ON core.compliance_verdict FROM msa_backend_rw;
CREATE TRIGGER compliance_verdict_no_change BEFORE UPDATE OR DELETE ON core.compliance_verdict
  FOR EACH ROW EXECUTE FUNCTION audit.reject_change();
"""

DOWN = r"""
DROP TABLE core.compliance_verdict;
DROP TABLE core.spec_requirement;
DROP TABLE work.spec_requirement_draft;
"""


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute(DOWN)
