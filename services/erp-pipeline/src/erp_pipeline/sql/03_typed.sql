-- staging.clean_row -> one typed table per source table. The rows that are left can be converted.
-- A price, hours, currency or date that may be missing is NULL if it cannot be read (see 02).

INSERT INTO staging.system_state (
    run_id, row_no, as_of, exported_at)
SELECT
    r.run_id, r.row_no, staging.read_date(x.as_of), x.exported_at
FROM staging.clean_row r
CROSS JOIN LATERAL jsonb_to_record(r.payload) AS x (
    as_of text, exported_at text)
WHERE r.run_id = %(run_id)s AND r.table_name = 'system_state' AND NOT r.refused;

INSERT INTO staging.item (
    run_id, row_no, item_no, item_name, item_type, unit)
SELECT
    r.run_id, r.row_no, x.item_no, left(x.item_name, 200), x.item_type, staging.read_unit(x.uom)
FROM staging.clean_row r
CROSS JOIN LATERAL jsonb_to_record(r.payload) AS x (
    item_no text, item_name text, item_type text, uom text)
WHERE r.run_id = %(run_id)s AND r.table_name = 'item' AND NOT r.refused;

INSERT INTO staging.buyer (
    run_id, row_no, buyer_code, buyer_name)
SELECT
    r.run_id, r.row_no, x.buyer_code, left(x.buyer_name, 200)
FROM staging.clean_row r
CROSS JOIN LATERAL jsonb_to_record(r.payload) AS x (
    buyer_code text, buyer_name text)
WHERE r.run_id = %(run_id)s AND r.table_name = 'buyer' AND NOT r.refused;

INSERT INTO staging.supplier (
    run_id, row_no, supplier_no, supplier_name, currency, buyer_code)
SELECT
    r.run_id, r.row_no, x.supplier_no, left(x.supplier_name, 200),
    staging.read_currency(x.currency), x.buyer_code
FROM staging.clean_row r
CROSS JOIN LATERAL jsonb_to_record(r.payload) AS x (
    supplier_no text, supplier_name text, currency text, buyer_code text)
WHERE r.run_id = %(run_id)s AND r.table_name = 'supplier' AND NOT r.refused;

INSERT INTO staging.customer (
    run_id, row_no, customer_no, customer_name)
SELECT
    r.run_id, r.row_no, x.customer_no, left(x.customer_name, 200)
FROM staging.clean_row r
CROSS JOIN LATERAL jsonb_to_record(r.payload) AS x (
    customer_no text, customer_name text)
WHERE r.run_id = %(run_id)s AND r.table_name = 'customer' AND NOT r.refused;

INSERT INTO staging.bom (
    run_id, row_no, parent_item, component_item, qty_per)
SELECT
    r.run_id, r.row_no, x.parent_item, x.component_item, x.qty_per
FROM staging.clean_row r
CROSS JOIN LATERAL jsonb_to_record(r.payload) AS x (
    parent_item text, component_item text, qty_per numeric)
WHERE r.run_id = %(run_id)s AND r.table_name = 'bom' AND NOT r.refused;

INSERT INTO staging.warehouse (
    run_id, row_no, warehouse_code, warehouse_name, usage_type)
SELECT
    r.run_id, r.row_no, x.warehouse_code, left(x.warehouse_name, 200), x.usage_type
FROM staging.clean_row r
CROSS JOIN LATERAL jsonb_to_record(r.payload) AS x (
    warehouse_code text, warehouse_name text, usage_type text)
WHERE r.run_id = %(run_id)s AND r.table_name = 'warehouse' AND NOT r.refused;

INSERT INTO staging.stock (
    run_id, row_no, item_no, warehouse_code, qty, unit)
SELECT
    r.run_id, r.row_no, x.item_no, x.warehouse_code, x.qty, staging.read_unit(x.uom)
FROM staging.clean_row r
CROSS JOIN LATERAL jsonb_to_record(r.payload) AS x (
    item_no text, warehouse_code text, qty numeric, uom text)
WHERE r.run_id = %(run_id)s AND r.table_name = 'stock' AND NOT r.refused;

INSERT INTO staging.work_center (
    run_id, row_no, work_center, work_center_name)
SELECT
    r.run_id, r.row_no, x.work_center, left(x.work_center_name, 200)
FROM staging.clean_row r
CROSS JOIN LATERAL jsonb_to_record(r.payload) AS x (
    work_center text, work_center_name text)
WHERE r.run_id = %(run_id)s AND r.table_name = 'work_center' AND NOT r.refused;

INSERT INTO staging.work_center_calendar (
    run_id, row_no, work_center, work_date, available_hours)
SELECT
    r.run_id, r.row_no, x.work_center, staging.read_date(x.work_date), x.available_hours
FROM staging.clean_row r
CROSS JOIN LATERAL jsonb_to_record(r.payload) AS x (
    work_center text, work_date text, available_hours numeric)
WHERE r.run_id = %(run_id)s AND r.table_name = 'work_center_calendar' AND NOT r.refused;

INSERT INTO staging.routing (
    run_id, row_no, item_no, work_center, minutes_per_unit)
SELECT
    r.run_id, r.row_no, x.item_no, x.work_center, x.minutes_per_unit
FROM staging.clean_row r
CROSS JOIN LATERAL jsonb_to_record(r.payload) AS x (
    item_no text, work_center text, minutes_per_unit numeric)
WHERE r.run_id = %(run_id)s AND r.table_name = 'routing' AND NOT r.refused;

INSERT INTO staging.sales_order_line (
    run_id, row_no, so_no, line_no, customer_no, item_no, order_qty, shipped_qty, unit,
    order_date, promised_date)
SELECT
    r.run_id, r.row_no, x.so_no, x.line_no, x.customer_no, x.item_no, x.order_qty, x.shipped_qty,
    staging.read_unit(x.uom), staging.read_date(x.order_date), staging.read_date(x.promised_date)
FROM staging.clean_row r
CROSS JOIN LATERAL jsonb_to_record(r.payload) AS x (
    so_no text, line_no int, customer_no text, item_no text, order_qty numeric,
    shipped_qty numeric, uom text, order_date text, promised_date text)
WHERE r.run_id = %(run_id)s AND r.table_name = 'sales_order_line' AND NOT r.refused;

INSERT INTO staging.shipment (
    run_id, row_no, ship_no, so_no, line_no, item_no, qty, ship_date)
SELECT
    r.run_id, r.row_no, x.ship_no, x.so_no, x.line_no, x.item_no, x.qty,
    staging.read_date(x.ship_date)
FROM staging.clean_row r
CROSS JOIN LATERAL jsonb_to_record(r.payload) AS x (
    ship_no text, so_no text, line_no int, item_no text, qty numeric, ship_date text)
WHERE r.run_id = %(run_id)s AND r.table_name = 'shipment' AND NOT r.refused;

INSERT INTO staging.work_order (
    run_id, row_no, wo_no, item_no, work_center, so_no, so_line_no, plan_qty, plan_date, status)
SELECT
    r.run_id, r.row_no, x.wo_no, x.item_no, x.work_center, x.so_no, x.so_line_no, x.plan_qty,
    staging.read_date(x.plan_date), x.status
FROM staging.clean_row r
CROSS JOIN LATERAL jsonb_to_record(r.payload) AS x (
    wo_no text, item_no text, work_center text, so_no text, so_line_no int, plan_qty numeric,
    plan_date text, status text)
WHERE r.run_id = %(run_id)s AND r.table_name = 'work_order' AND NOT r.refused;

INSERT INTO staging.work_order_material (
    run_id, row_no, wo_no, item_no, need_date, required_qty, issued_qty, unit)
SELECT
    r.run_id, r.row_no, x.wo_no, x.item_no, staging.read_date(x.need_date), x.required_qty,
    x.issued_qty, staging.read_unit(x.uom)
FROM staging.clean_row r
CROSS JOIN LATERAL jsonb_to_record(r.payload) AS x (
    wo_no text, item_no text, need_date text, required_qty numeric, issued_qty numeric, uom text)
WHERE r.run_id = %(run_id)s AND r.table_name = 'work_order_material' AND NOT r.refused;

INSERT INTO staging.production_report (
    run_id, row_no, report_no, wo_no, work_center, report_date, good_qty, scrap_qty, run_hours)
SELECT
    r.run_id, r.row_no, x.report_no, x.wo_no, x.work_center, staging.read_date(x.report_date),
    x.good_qty, x.scrap_qty,
    CASE WHEN x.run_hours BETWEEN 0 AND 999999999999 THEN x.run_hours END
FROM staging.clean_row r
CROSS JOIN LATERAL jsonb_to_record(r.payload) AS x (
    report_no text, wo_no text, work_center text, report_date text, good_qty numeric,
    scrap_qty numeric, run_hours numeric)
WHERE r.run_id = %(run_id)s AND r.table_name = 'production_report' AND NOT r.refused;

INSERT INTO staging.purchase_order_line (
    run_id, row_no, po_no, line_no, supplier_no, item_no, unit, unit_price, currency, buyer_code,
    order_date)
SELECT
    r.run_id, r.row_no, x.po_no, x.line_no, x.supplier_no, x.item_no, staging.read_unit(x.uom),
    CASE WHEN x.unit_price BETWEEN 0 AND 999999999999 THEN x.unit_price END,
    staging.read_currency(x.currency), x.buyer_code, staging.read_date(x.order_date)
FROM staging.clean_row r
CROSS JOIN LATERAL jsonb_to_record(r.payload) AS x (
    po_no text, line_no int, supplier_no text, item_no text, uom text, unit_price numeric,
    currency text, buyer_code text, order_date text)
WHERE r.run_id = %(run_id)s AND r.table_name = 'purchase_order_line' AND NOT r.refused;

INSERT INTO staging.purchase_order_schedule (
    run_id, row_no, po_no, line_no, schedule_no, ordered_qty, received_qty, due_date,
    first_due_date, confirmed_date, shipped_date)
SELECT
    r.run_id, r.row_no, x.po_no, x.line_no, x.schedule_no, x.ordered_qty, x.received_qty,
    staging.read_date(x.due_date), staging.read_date(x.first_due_date),
    staging.read_date(x.confirmed_date), staging.read_date(x.shipped_date)
FROM staging.clean_row r
CROSS JOIN LATERAL jsonb_to_record(r.payload) AS x (
    po_no text, line_no int, schedule_no int, ordered_qty numeric, received_qty numeric,
    due_date text, first_due_date text, confirmed_date text, shipped_date text)
WHERE r.run_id = %(run_id)s AND r.table_name = 'purchase_order_schedule' AND NOT r.refused;

INSERT INTO staging.goods_receipt (
    run_id, row_no, receipt_no, po_no, line_no, schedule_no, item_no, qty, receipt_date,
    entry_date, movement, reverses)
SELECT
    r.run_id, r.row_no, x.receipt_no, x.po_no, x.line_no, x.schedule_no, x.item_no, x.qty,
    staging.read_date(x.receipt_date), staging.read_date(x.entry_date), x.movement, x.reverses
FROM staging.clean_row r
CROSS JOIN LATERAL jsonb_to_record(r.payload) AS x (
    receipt_no text, po_no text, line_no int, schedule_no int, item_no text, qty numeric,
    receipt_date text, entry_date text, movement text, reverses text)
WHERE r.run_id = %(run_id)s AND r.table_name = 'goods_receipt' AND NOT r.refused;

INSERT INTO staging.item_planning (
    run_id, row_no, item_no, safety_stock, receiving_days, planner)
SELECT
    r.run_id, r.row_no, x.item_no, x.safety_stock, x.receiving_days, x.planner
FROM staging.clean_row r
CROSS JOIN LATERAL jsonb_to_record(r.payload) AS x (
    item_no text, safety_stock numeric, receiving_days int, planner text)
WHERE r.run_id = %(run_id)s AND r.table_name = 'item_planning' AND NOT r.refused;

INSERT INTO staging.item_supplier (
    run_id, row_no, item_no, supplier_no, priority, lead_days, min_qty, multiple_qty,
    unit_price, currency, status)
SELECT
    r.run_id, r.row_no, x.item_no, x.supplier_no, x.priority, x.lead_days, x.min_qty,
    x.multiple_qty, CASE WHEN x.unit_price BETWEEN 0 AND 999999999999 THEN x.unit_price END,
    staging.read_currency(x.currency), x.status
FROM staging.clean_row r
CROSS JOIN LATERAL jsonb_to_record(r.payload) AS x (
    item_no text, supplier_no text, priority int, lead_days int, min_qty numeric,
    multiple_qty numeric, unit_price numeric, currency text, status text)
WHERE r.run_id = %(run_id)s AND r.table_name = 'item_supplier' AND NOT r.refused;

INSERT INTO staging.purchase_requisition (
    run_id, row_no, pr_no, item_no, qty, unit, request_date, need_date, status, po_no)
SELECT
    r.run_id, r.row_no, x.pr_no, x.item_no, x.qty, staging.read_unit(x.uom),
    staging.read_date(x.request_date), staging.read_date(x.need_date), x.status, x.po_no
FROM staging.clean_row r
CROSS JOIN LATERAL jsonb_to_record(r.payload) AS x (
    pr_no text, item_no text, qty numeric, uom text, request_date text, need_date text,
    status text, po_no text)
WHERE r.run_id = %(run_id)s AND r.table_name = 'purchase_requisition' AND NOT r.refused;

INSERT INTO staging.inspection_lot (
    run_id, row_no, lot_no, receipt_no, item_no, qty, lot_date, result)
SELECT
    r.run_id, r.row_no, x.lot_no, x.receipt_no, x.item_no, x.qty, staging.read_date(x.lot_date),
    x.result
FROM staging.clean_row r
CROSS JOIN LATERAL jsonb_to_record(r.payload) AS x (
    lot_no text, receipt_no text, item_no text, qty numeric, lot_date text, result text)
WHERE r.run_id = %(run_id)s AND r.table_name = 'inspection_lot' AND NOT r.refused;

-- Every raw row is in staging or refused. A CHECK of this table stops the run if not.
INSERT INTO ops.table_count (run_id, table_name, raw_rows, good_rows, refused_rows)
SELECT %(run_id)s, name.table_name,
       (SELECT count(*) FROM raw.source_row r
        WHERE r.run_id = %(run_id)s AND r.table_name = name.table_name),
       name.good_rows,
       (SELECT count(*) FROM staging.clean_row c
        WHERE c.run_id = %(run_id)s AND c.table_name = name.table_name AND c.refused)
FROM (
    SELECT 'system_state' AS table_name, count(*) AS good_rows
    FROM staging.system_state WHERE run_id = %(run_id)s
    UNION ALL
    SELECT 'item', count(*)
    FROM staging.item WHERE run_id = %(run_id)s
    UNION ALL
    SELECT 'buyer', count(*)
    FROM staging.buyer WHERE run_id = %(run_id)s
    UNION ALL
    SELECT 'supplier', count(*)
    FROM staging.supplier WHERE run_id = %(run_id)s
    UNION ALL
    SELECT 'customer', count(*)
    FROM staging.customer WHERE run_id = %(run_id)s
    UNION ALL
    SELECT 'bom', count(*)
    FROM staging.bom WHERE run_id = %(run_id)s
    UNION ALL
    SELECT 'warehouse', count(*)
    FROM staging.warehouse WHERE run_id = %(run_id)s
    UNION ALL
    SELECT 'stock', count(*)
    FROM staging.stock WHERE run_id = %(run_id)s
    UNION ALL
    SELECT 'work_center', count(*)
    FROM staging.work_center WHERE run_id = %(run_id)s
    UNION ALL
    SELECT 'work_center_calendar', count(*)
    FROM staging.work_center_calendar WHERE run_id = %(run_id)s
    UNION ALL
    SELECT 'routing', count(*)
    FROM staging.routing WHERE run_id = %(run_id)s
    UNION ALL
    SELECT 'sales_order_line', count(*)
    FROM staging.sales_order_line WHERE run_id = %(run_id)s
    UNION ALL
    SELECT 'shipment', count(*)
    FROM staging.shipment WHERE run_id = %(run_id)s
    UNION ALL
    SELECT 'work_order', count(*)
    FROM staging.work_order WHERE run_id = %(run_id)s
    UNION ALL
    SELECT 'work_order_material', count(*)
    FROM staging.work_order_material WHERE run_id = %(run_id)s
    UNION ALL
    SELECT 'production_report', count(*)
    FROM staging.production_report WHERE run_id = %(run_id)s
    UNION ALL
    SELECT 'purchase_order_line', count(*)
    FROM staging.purchase_order_line WHERE run_id = %(run_id)s
    UNION ALL
    SELECT 'purchase_order_schedule', count(*)
    FROM staging.purchase_order_schedule WHERE run_id = %(run_id)s
    UNION ALL
    SELECT 'goods_receipt', count(*)
    FROM staging.goods_receipt WHERE run_id = %(run_id)s
    UNION ALL
    SELECT 'item_planning', count(*)
    FROM staging.item_planning WHERE run_id = %(run_id)s
    UNION ALL
    SELECT 'item_supplier', count(*)
    FROM staging.item_supplier WHERE run_id = %(run_id)s
    UNION ALL
    SELECT 'purchase_requisition', count(*)
    FROM staging.purchase_requisition WHERE run_id = %(run_id)s
    UNION ALL
    SELECT 'inspection_lot', count(*)
    FROM staging.inspection_lot WHERE run_id = %(run_id)s
) AS name;
