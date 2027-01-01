"""Planning data, approved suppliers, requisitions and inspection lots (ADR-073), and a log of
every change in the ERP, so that a run reads only what has changed.
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

TABLES = """
CREATE TABLE erp.item_planning (
    item_no text, safety_stock numeric, receiving_days int, planner text);
CREATE TABLE erp.item_supplier (
    item_no text, supplier_no text, priority int, lead_days int, min_qty numeric,
    multiple_qty numeric, unit_price numeric, currency text, status text);
CREATE TABLE erp.purchase_requisition (
    pr_no text, item_no text, qty numeric, uom text, request_date text, need_date text,
    status text, po_no text);
CREATE TABLE erp.inspection_lot (
    lot_no text, receipt_no text, item_no text, qty numeric, lot_date text, result text);
ALTER TABLE erp.purchase_order_schedule ADD confirmed_date text, ADD shipped_date text;
ALTER TABLE erp.goods_receipt ADD entry_date text, ADD movement text, ADD reverses text;
GRANT SELECT, INSERT, DELETE, TRUNCATE
    ON erp.item_planning, erp.item_supplier, erp.purchase_requisition, erp.inspection_lot
    TO erp_sim_rw;
GRANT SELECT
    ON erp.item_planning, erp.item_supplier, erp.purchase_requisition, erp.inspection_lot
    TO erp_pipeline_rw;
"""

# A queue: a run takes the changes out in its own transaction. If the run fails, they stay.
CHANGES = """
CREATE TABLE erp.change_log (
    change_no   bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    table_name  text NOT NULL,
    op          text NOT NULL CHECK (op IN ('ADDED', 'REMOVED', 'EMPTIED')),
    payload     jsonb
);
GRANT SELECT, DELETE ON erp.change_log TO erp_pipeline_rw;

CREATE FUNCTION erp.log_added() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog AS $$
BEGIN
    INSERT INTO erp.change_log (table_name, op, payload)
    SELECT TG_TABLE_NAME, 'ADDED', to_jsonb(r) FROM new_rows r;
    RETURN NULL;
END $$;
CREATE FUNCTION erp.log_removed() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog AS $$
BEGIN
    INSERT INTO erp.change_log (table_name, op, payload)
    SELECT TG_TABLE_NAME, 'REMOVED', to_jsonb(r) FROM old_rows r;
    RETURN NULL;
END $$;
CREATE FUNCTION erp.log_emptied() RETURNS trigger LANGUAGE plpgsql SECURITY DEFINER
SET search_path = pg_catalog AS $$
BEGIN
    INSERT INTO erp.change_log (table_name, op) VALUES (TG_TABLE_NAME, 'EMPTIED');
    RETURN NULL;
END $$;

-- The ERP as the pipeline knows it: the changes are applied to this copy.
CREATE TABLE raw.image (
    image_id    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    table_name  text NOT NULL,
    payload     jsonb NOT NULL
);
CREATE INDEX image_row ON raw.image (table_name, md5(payload::text));
GRANT SELECT, INSERT, DELETE ON raw.image TO erp_pipeline_rw;

-- How the run read the ERP: only the changes, or everything.
ALTER TABLE ops.run ADD read_mode text CHECK (read_mode IN ('CHANGES', 'FULL'));
ALTER TABLE ops.run ADD changed_rows int;
"""

SOURCE_TABLES = (
    "system_state item buyer supplier customer bom warehouse stock work_center"
    " work_center_calendar routing sales_order_line shipment work_order work_order_material"
    " production_report purchase_order_line purchase_order_schedule goods_receipt item_planning"
    " item_supplier purchase_requisition inspection_lot"
)

TYPED = {
    "item_planning": "item_no text NOT NULL, safety_stock numeric(18,6) NOT NULL, "
    "receiving_days int, planner text",
    "item_supplier": "item_no text NOT NULL, supplier_no text NOT NULL, priority int NOT NULL, "
    "lead_days int NOT NULL, min_qty numeric(18,6) NOT NULL, multiple_qty numeric(18,6) NOT NULL, "
    "unit_price numeric(18,6), currency text, status text NOT NULL",
    "purchase_requisition": "pr_no text NOT NULL, item_no text NOT NULL, "
    "qty numeric(18,6) NOT NULL, unit text NOT NULL, request_date date NOT NULL, need_date date, "
    "status text NOT NULL, po_no text",
    "inspection_lot": "lot_no text NOT NULL, receipt_no text, item_no text NOT NULL, "
    "qty numeric(18,6) NOT NULL, lot_date date NOT NULL, result text NOT NULL",
}

COLUMNS = """
ALTER TABLE staging.purchase_order_schedule ADD confirmed_date date, ADD shipped_date date;
ALTER TABLE staging.goods_receipt ADD entry_date date, ADD movement text, ADD reverses text;
ALTER TABLE core.purchase_order ADD confirmed_date date, ADD shipped_date date;
ALTER TABLE core.goods_receipt ADD entry_date date;
"""

MARTS = """
-- Like 0004, with the two dates that say how far an order is.
CREATE OR REPLACE VIEW mart.followup_order AS
SELECT d.as_of,
       o.po_no        AS po_id,
       o.line_no,
       o.schedule_no,
       o.material_id,
       m.item_name    AS material_name,
       o.supplier_no  AS supplier_id,
       o.supplier_name,
       o.buyer_code,
       o.buyer_name,
       o.ordered_qty,
       o.received_qty,
       o.ordered_qty - o.received_qty AS open_qty,
       o.unit,
       o.unit_price,
       o.currency,
       o.order_date,
       o.due_date,
       o.first_due_date,
       o.source_row,
       o.line_source_row,
       o.confirmed_date,                    -- NULL: the supplier has not confirmed
       o.shipped_date                       -- NULL: not on its way yet
FROM ops.day d
JOIN core.purchase_order o ON o.run_id = d.run_id
LEFT JOIN core.item m ON m.run_id = o.run_id AND m.item_no = o.material_id
WHERE o.is_open;

-- These three tables need no joining of sources, so the views read staging directly.
CREATE VIEW mart.material_planning AS
SELECT d.as_of, p.item_no AS material_id, p.safety_stock, p.receiving_days, p.planner
FROM ops.day d
JOIN staging.item_planning p ON p.run_id = d.run_id;

-- Who may deliver a material. usual_days_late: the average of this supplier's deliveries of the
-- last 90 days against the first date; the ERP's lead time alone is often out of date.
CREATE VIEW mart.material_supplier AS
SELECT d.as_of,
       s.item_no      AS material_id,
       s.supplier_no  AS supplier_id,
       v.supplier_name,
       s.priority,
       s.lead_days,
       s.min_qty,
       s.multiple_qty,
       s.unit_price,
       s.currency,
       late.usual_days_late,                -- NULL: no delivery yet
       late.deliveries
FROM ops.day d
JOIN staging.item_supplier s ON s.run_id = d.run_id AND s.status = 'APPROVED'
LEFT JOIN staging.supplier v ON v.run_id = s.run_id AND v.supplier_no = s.supplier_no
LEFT JOIN (
    SELECT r.as_of, r.supplier_no,
           round(avg(greatest(r.days_late_first, 0)), 1) AS usual_days_late,
           count(*) AS deliveries
    FROM mart.supplier_delivery r
    WHERE r.days_late_first IS NOT NULL AND r.receipt_date >= r.as_of - 90
    GROUP BY r.as_of, r.supplier_no
) late ON late.as_of = d.as_of AND late.supplier_no = s.supplier_no;

-- Requisitions that are not an order yet: somebody has asked already.
CREATE VIEW mart.open_requisition AS
SELECT d.as_of, q.pr_no, q.item_no AS material_id, q.qty, q.unit, q.request_date, q.need_date,
       q.status
FROM ops.day d
JOIN staging.purchase_requisition q ON q.run_id = d.run_id AND q.status IN ('OPEN', 'APPROVED');

-- The last runs, also the failed ones. The text of an error stays inside.
CREATE VIEW mart.recent_run AS
SELECT r.run_id, r.as_of, r.exported_at, r.status, r.started_at, r.finished_at, r.read_mode,
       r.changed_rows,
       (SELECT sum(c.raw_rows) FROM ops.table_count c WHERE c.run_id = r.run_id) AS rows_total
FROM ops.run r
ORDER BY r.run_id DESC
LIMIT 60;

GRANT SELECT ON mart.material_planning, mart.material_supplier, mart.open_requisition,
    mart.recent_run TO erp_mart_ro;
"""


def upgrade() -> None:
    op.execute(TABLES)
    op.execute(CHANGES)
    for name in SOURCE_TABLES.split():
        op.execute(
            f"CREATE TRIGGER log_added AFTER INSERT ON erp.{name} REFERENCING NEW TABLE AS new_rows"
            " FOR EACH STATEMENT EXECUTE FUNCTION erp.log_added();"
            f"CREATE TRIGGER log_removed AFTER DELETE ON erp.{name}"
            " REFERENCING OLD TABLE AS old_rows"
            " FOR EACH STATEMENT EXECUTE FUNCTION erp.log_removed();"
            f"CREATE TRIGGER log_changed_from AFTER UPDATE ON erp.{name}"
            " REFERENCING OLD TABLE AS old_rows"
            " FOR EACH STATEMENT EXECUTE FUNCTION erp.log_removed();"
            f"CREATE TRIGGER log_changed_to AFTER UPDATE ON erp.{name}"
            " REFERENCING NEW TABLE AS new_rows"
            " FOR EACH STATEMENT EXECUTE FUNCTION erp.log_added();"
            f"CREATE TRIGGER log_emptied AFTER TRUNCATE ON erp.{name}"
            " FOR EACH STATEMENT EXECUTE FUNCTION erp.log_emptied();"
        )
    for name, columns in TYPED.items():
        op.execute(
            f"CREATE TABLE staging.{name} ("
            "run_id bigint NOT NULL REFERENCES ops.day (run_id) ON DELETE CASCADE, "
            f"row_no int NOT NULL, {columns}, PRIMARY KEY (run_id, row_no));"
            f"GRANT SELECT, INSERT ON staging.{name} TO erp_pipeline_rw"
        )
    op.execute(COLUMNS)
    op.execute(MARTS)
    # Both roles compare the old and the new rows in temporary tables.
    op.execute(
        "DO $$ BEGIN EXECUTE format('GRANT TEMPORARY ON DATABASE %I"
        " TO erp_sim_rw, erp_pipeline_rw', current_database()); END $$"
    )


def downgrade() -> None:
    op.execute("""
        DROP VIEW mart.recent_run, mart.open_requisition, mart.material_supplier,
            mart.material_planning;
        DROP TABLE staging.item_planning, staging.item_supplier, staging.purchase_requisition,
            staging.inspection_lot;
        DROP TABLE raw.image;
        DROP FUNCTION erp.log_added() CASCADE;
        DROP FUNCTION erp.log_removed() CASCADE;
        DROP FUNCTION erp.log_emptied() CASCADE;
        DROP TABLE erp.change_log, erp.item_planning, erp.item_supplier,
            erp.purchase_requisition, erp.inspection_lot;
        ALTER TABLE ops.run DROP read_mode, DROP changed_rows;
        ALTER TABLE erp.goods_receipt DROP entry_date, DROP movement, DROP reverses;
        ALTER TABLE erp.purchase_order_schedule DROP confirmed_date, DROP shipped_date;
        ALTER TABLE staging.goods_receipt DROP entry_date, DROP movement, DROP reverses;
        ALTER TABLE staging.purchase_order_schedule DROP confirmed_date, DROP shipped_date;
        ALTER TABLE core.goods_receipt DROP entry_date;
    """)
    # mart.followup_order and the two columns of core.purchase_order that it shows stay: a view
    # cannot lose columns, and nothing of 0005 is disturbed by them.
