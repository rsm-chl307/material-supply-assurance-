"""Applications must not write Alembic's version table (default privileges on core grant it).

Revision ID: 0003
Revises: 0002
"""

from __future__ import annotations

from alembic import op

revision = "0003"
down_revision: str | None = "0002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute(
        "REVOKE INSERT, UPDATE, DELETE ON core.alembic_version_backend "
        "FROM msa_backend_rw, msa_backend_ro"
    )


def downgrade() -> None:
    op.execute("GRANT INSERT, UPDATE ON core.alembic_version_backend TO msa_backend_rw")
