"""The simulated ERP: the source system, not a layer of the pipeline.

As in an old ERP, dates are text (YYYY/MM/DD) and nothing guards them, so a wrong date or a
doubled row can stand there. The pipeline has to notice them. Every table holds the state of one
morning; history lives in the documents with a date (receipts, production reports, shipments).
"""

from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None

TABLES = """
CREATE TABLE erp.system_state (as_of text NOT NULL, exported_at text NOT NULL);
CREATE TABLE erp.item (item_no text, item_name text, item_type text, uom text);
CREATE TABLE erp.buyer (buyer_code text, buyer_name text);
CREATE TABLE erp.supplier (supplier_no text, supplier_name text, currency text, buyer_code text);
CREATE TABLE erp.customer (customer_no text, customer_name text);
CREATE TABLE erp.bom (parent_item text, component_item text, qty_per numeric);
CREATE TABLE erp.warehouse (warehouse_code text, warehouse_name text, usage_type text);
CREATE TABLE erp.stock (item_no text, warehouse_code text, qty numeric, uom text);
CREATE TABLE erp.work_center (work_center text, work_center_name text);
CREATE TABLE erp.work_center_calendar (work_center text, work_date text, available_hours numeric);
CREATE TABLE erp.routing (item_no text, work_center text, minutes_per_unit numeric);
CREATE TABLE erp.sales_order_line (
    so_no text, line_no int, customer_no text, item_no text, order_qty numeric,
    shipped_qty numeric, uom text, order_date text, promised_date text);
CREATE TABLE erp.shipment (
    ship_no text, so_no text, line_no int, item_no text, qty numeric, ship_date text);
CREATE TABLE erp.work_order (
    wo_no text, item_no text, work_center text, so_no text, so_line_no int, plan_qty numeric,
    plan_date text, status text);
CREATE TABLE erp.work_order_material (
    wo_no text, item_no text, need_date text, required_qty numeric, issued_qty numeric, uom text);
CREATE TABLE erp.production_report (
    report_no text, wo_no text, work_center text, report_date text, good_qty numeric,
    scrap_qty numeric, run_hours numeric);
CREATE TABLE erp.purchase_order_line (
    po_no text, line_no int, supplier_no text, item_no text, uom text, unit_price numeric,
    currency text, buyer_code text, order_date text);
CREATE TABLE erp.purchase_order_schedule (
    po_no text, line_no int, schedule_no int, ordered_qty numeric, received_qty numeric,
    due_date text, first_due_date text);
CREATE TABLE erp.goods_receipt (
    receipt_no text, po_no text, line_no int, schedule_no int, item_no text, qty numeric,
    receipt_date text);
"""


def upgrade() -> None:
    op.execute("CREATE SCHEMA erp")
    op.execute(TABLES)
    op.execute("GRANT USAGE ON SCHEMA erp TO erp_sim_rw, erp_pipeline_rw")
    op.execute("GRANT SELECT, INSERT, DELETE, TRUNCATE ON ALL TABLES IN SCHEMA erp TO erp_sim_rw")
    op.execute("GRANT SELECT ON ALL TABLES IN SCHEMA erp TO erp_pipeline_rw")


def downgrade() -> None:
    op.execute("DROP SCHEMA erp CASCADE")
