"""Goods that wait for quality, with their arrival (ADR-077)."""

from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE VIEW mart.open_inspection_lot AS
        SELECT d.as_of, l.lot_no, l.item_no AS material_id, l.qty, l.lot_date AS arrived_on
        FROM ops.day d
        JOIN staging.inspection_lot l ON l.run_id = d.run_id AND l.result = 'OPEN';
        GRANT SELECT ON mart.open_inspection_lot TO erp_mart_ro;
    """)


def downgrade() -> None:
    op.execute("DROP VIEW mart.open_inspection_lot")
