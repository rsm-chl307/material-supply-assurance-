-- staging -> core: one shared model. Joined by code; what has no partner keeps NULL.

INSERT INTO core.item (run_id, item_no, item_name, item_type, unit)
SELECT run_id, item_no, item_name, item_type, unit
FROM staging.item
WHERE run_id = %(run_id)s;

-- A need whose work order is unknown stays open: to hide it would be dangerous.
INSERT INTO core.material_need (
    run_id, source_row, wo_no, material_id, product_no, work_center, need_date,
    required_qty, issued_qty, unit, is_open)
SELECT n.run_id, n.row_no, n.wo_no, n.item_no, w.item_no, w.work_center, n.need_date,
       n.required_qty, n.issued_qty, n.unit,
       n.required_qty > n.issued_qty AND coalesce(w.status, 'RELEASED') <> 'CLOSED'
FROM staging.work_order_material n
LEFT JOIN staging.work_order w ON w.run_id = n.run_id AND w.wo_no = n.wo_no
WHERE n.run_id = %(run_id)s;

INSERT INTO core.purchase_order (
    run_id, source_row, line_source_row, po_no, line_no, schedule_no, material_id,
    supplier_no, supplier_name, buyer_code, buyer_name, ordered_qty, received_qty, unit,
    unit_price, currency, order_date, due_date, first_due_date, is_open,
    confirmed_date, shipped_date)
SELECT s.run_id, s.row_no, l.row_no, s.po_no, s.line_no, s.schedule_no, l.item_no,
       l.supplier_no, v.supplier_name, l.buyer_code, b.buyer_name, s.ordered_qty, s.received_qty,
       l.unit, l.unit_price, l.currency, l.order_date, s.due_date, s.first_due_date,
       s.ordered_qty > s.received_qty, s.confirmed_date, s.shipped_date
FROM staging.purchase_order_schedule s
JOIN staging.purchase_order_line l
  ON l.run_id = s.run_id AND l.po_no = s.po_no AND l.line_no = s.line_no
LEFT JOIN staging.supplier v ON v.run_id = l.run_id AND v.supplier_no = l.supplier_no
LEFT JOIN staging.buyer b ON b.run_id = l.run_id AND b.buyer_code = l.buyer_code
WHERE s.run_id = %(run_id)s;

-- A receipt that was reversed did not happen, and neither did the reversal.
INSERT INTO core.goods_receipt (
    run_id, source_row, receipt_no, po_no, line_no, schedule_no, material_id, qty, receipt_date,
    entry_date)
SELECT run_id, row_no, receipt_no, po_no, line_no, schedule_no, item_no, qty, receipt_date,
       entry_date
FROM staging.goods_receipt g
WHERE run_id = %(run_id)s AND g.movement IS DISTINCT FROM 'REVERSAL'
  AND NOT EXISTS (
      SELECT FROM staging.goods_receipt x
      WHERE x.run_id = g.run_id AND x.movement = 'REVERSAL' AND x.reverses = g.receipt_no);

INSERT INTO core.stock (
    run_id, source_row, material_id, warehouse_code, usage_type, qty, unit)
SELECT s.run_id, s.row_no, s.item_no, s.warehouse_code, w.usage_type, s.qty, s.unit
FROM staging.stock s
JOIN staging.warehouse w ON w.run_id = s.run_id AND w.warehouse_code = s.warehouse_code
WHERE s.run_id = %(run_id)s;

-- What is done of a work order is what its own work center reported; a second center that reports
-- the same pieces must not count them again.
INSERT INTO core.work_order (
    run_id, source_row, wo_no, item_no, work_center, so_no, so_line_no, plan_qty, good_qty,
    plan_date, is_open)
SELECT w.run_id, w.row_no, w.wo_no, w.item_no, w.work_center, w.so_no, w.so_line_no, w.plan_qty,
       coalesce((SELECT sum(p.good_qty) FROM staging.production_report p
                 WHERE p.run_id = w.run_id AND p.wo_no = w.wo_no
                   AND p.work_center = w.work_center), 0),
       w.plan_date, w.status <> 'CLOSED'
FROM staging.work_order w
WHERE w.run_id = %(run_id)s;

INSERT INTO core.production_report (
    run_id, source_row, report_no, wo_no, work_center, report_date, good_qty, scrap_qty, run_hours)
SELECT run_id, row_no, report_no, wo_no, work_center, report_date, good_qty, scrap_qty, run_hours
FROM staging.production_report
WHERE run_id = %(run_id)s;

INSERT INTO core.work_center (run_id, work_center, work_center_name)
SELECT run_id, work_center, work_center_name
FROM staging.work_center
WHERE run_id = %(run_id)s;

INSERT INTO core.work_center_day (run_id, work_center, work_date, available_hours)
SELECT run_id, work_center, work_date, available_hours
FROM staging.work_center_calendar
WHERE run_id = %(run_id)s;

INSERT INTO core.routing (run_id, item_no, work_center, minutes_per_unit)
SELECT run_id, item_no, work_center, minutes_per_unit
FROM staging.routing
WHERE run_id = %(run_id)s;

INSERT INTO core.sales_order (
    run_id, source_row, so_no, line_no, customer_no, customer_name, item_no, order_qty,
    shipped_qty, unit, order_date, promised_date, last_ship_date)
SELECT s.run_id, s.row_no, s.so_no, s.line_no, s.customer_no, c.customer_name, s.item_no,
       s.order_qty, s.shipped_qty, s.unit, s.order_date, s.promised_date,
       (SELECT max(h.ship_date) FROM staging.shipment h
        WHERE h.run_id = s.run_id AND h.so_no = s.so_no AND h.line_no = s.line_no)
FROM staging.sales_order_line s
LEFT JOIN staging.customer c ON c.run_id = s.run_id AND c.customer_no = s.customer_no
WHERE s.run_id = %(run_id)s;
