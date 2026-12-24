"""Versions of the material settings of the SPEC review (ADR-046).

Revision ID: 0007
Revises: 0006

Append-only: the highest version of a material is the one in use, and going back stores the
old content again as a new version. ``payload`` is json, not jsonb, because the order of items
and variants is shown to the user.
"""

from __future__ import annotations

from alembic import op

revision = "0007"
down_revision: str | None = "0006"
branch_labels = None
depends_on = None

UP = r"""
CREATE TABLE core.material_setting_version (
    material_code text NOT NULL CHECK (material_code ~ '^[A-Z][A-Z0-9_]{1,39}$'),
    version integer NOT NULL CHECK (version > 0),
    payload json NOT NULL,
    payload_sha256 char(64) NOT NULL,
    restored_from integer,
    reason text NOT NULL CHECK (reason <> ''),
    changed_by text NOT NULL CHECK (changed_by <> ''),
    changed_at timestamptz NOT NULL DEFAULT now(),
    data_origin text NOT NULL CHECK (data_origin IN ('REAL_OBSERVED','PUBLIC_PROXY','SYNTHETIC')),
    PRIMARY KEY (material_code, version),
    FOREIGN KEY (material_code, restored_from)
      REFERENCES core.material_setting_version (material_code, version),
    CHECK (restored_from < version)
);
REVOKE UPDATE, DELETE ON core.material_setting_version FROM msa_backend_rw;
CREATE TRIGGER material_setting_version_no_change
  BEFORE UPDATE OR DELETE ON core.material_setting_version
  FOR EACH ROW EXECUTE FUNCTION audit.reject_change();
"""

DOWN = "DROP TABLE core.material_setting_version;"


def upgrade() -> None:
    op.execute(UP)


def downgrade() -> None:
    op.execute(DOWN)
