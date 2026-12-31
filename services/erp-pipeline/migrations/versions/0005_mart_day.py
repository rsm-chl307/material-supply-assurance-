"""The mornings that a consumer can ask for, with the time of the ERP export."""

from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE VIEW mart.day AS
        SELECT d.as_of, d.run_id, r.exported_at, r.finished_at
        FROM ops.day d
        JOIN ops.run r ON r.run_id = d.run_id
    """)
    op.execute("GRANT SELECT ON mart.day TO erp_mart_ro")


def downgrade() -> None:
    op.execute("DROP VIEW mart.day")
