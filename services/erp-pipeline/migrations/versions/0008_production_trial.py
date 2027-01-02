"""What the production trial needs: open work orders, hours per step, hours per day (ADR-076)."""

from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.execute("""
        CREATE VIEW mart.open_work_order AS
        SELECT d.as_of, w.wo_no, w.item_no, w.work_center, w.so_no, w.so_line_no,
               w.plan_qty, w.good_qty, w.plan_date
        FROM ops.day d
        JOIN core.work_order w ON w.run_id = d.run_id AND w.is_open;

        CREATE VIEW mart.routing_step AS
        SELECT d.as_of, r.item_no, r.work_center, r.minutes_per_unit
        FROM ops.day d
        JOIN core.routing r ON r.run_id = d.run_id;

        CREATE VIEW mart.work_center_hours AS
        SELECT d.as_of, h.work_center, c.work_center_name, h.work_date, h.available_hours
        FROM ops.day d
        JOIN core.work_center_day h ON h.run_id = d.run_id AND h.work_date >= d.as_of
        LEFT JOIN core.work_center c ON c.run_id = h.run_id AND c.work_center = h.work_center;

        GRANT SELECT ON mart.open_work_order, mart.routing_step, mart.work_center_hours
            TO erp_mart_ro;
    """)


def downgrade() -> None:
    op.execute("DROP VIEW mart.open_work_order, mart.routing_step, mart.work_center_hours")
