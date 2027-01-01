-- Which rows can be used? Every problem is written down; a refused row stays out of staging.

-- 1. The same row twice counts once.
INSERT INTO ops.problem (run_id, source_table, source_row, code, found, used)
SELECT %(run_id)s, table_name, row_no, 'DUPLICATE_ROW', 'same as row ' || first_row, false
FROM (
    SELECT table_name, row_no,
           min(row_no) OVER (PARTITION BY table_name, payload) AS first_row
    FROM staging.clean_row
    WHERE run_id = %(run_id)s
) r
WHERE row_no > first_row;

UPDATE staging.clean_row r SET refused = true
FROM ops.problem p
WHERE p.run_id = %(run_id)s AND NOT p.used
  AND r.run_id = p.run_id AND r.table_name = p.source_table AND r.row_no = p.source_row;

-- 2. The value of every field. `place` is the order in which the fields are looked at: of the
--    values that make a row unusable, the first one is reported. `refuses` false: the row is used
--    without this value.
WITH rule (table_name, place, field, type, required, refuses) AS (VALUES
    ('system_state',            1, 'as_of',            'date',     true,  true),
    ('system_state',            2, 'exported_at',      'text',     true,  true),
    ('item',                    1, 'item_no',          'code',     true,  true),
    ('item',                    2, 'uom',              'unit',     true,  true),
    ('buyer',                   1, 'buyer_code',       'code',     true,  true),
    ('supplier',                1, 'supplier_no',      'code',     true,  true),
    ('supplier',                2, 'currency',         'currency', false, false),
    ('customer',                1, 'customer_no',      'code',     true,  true),
    ('bom',                     1, 'parent_item',      'code',     true,  true),
    ('bom',                     2, 'component_item',   'code',     true,  true),
    ('bom',                     3, 'qty_per',          'quantity', true,  true),
    ('warehouse',               1, 'warehouse_code',   'code',     true,  true),
    ('warehouse',               2, 'usage_type',       'usage',    true,  true),
    ('stock',                   1, 'item_no',          'code',     true,  true),
    ('stock',                   2, 'warehouse_code',   'code',     true,  true),
    ('stock',                   3, 'qty',              'balance',  true,  true),
    ('stock',                   4, 'uom',              'unit',     true,  true),
    ('work_center',             1, 'work_center',      'code',     true,  true),
    ('work_center_calendar',    1, 'work_center',      'code',     true,  true),
    ('work_center_calendar',    2, 'work_date',        'date',     true,  true),
    ('work_center_calendar',    3, 'available_hours',  'quantity', true,  true),
    ('routing',                 1, 'item_no',          'code',     true,  true),
    ('routing',                 2, 'work_center',      'code',     true,  true),
    ('routing',                 3, 'minutes_per_unit', 'quantity', true,  true),
    ('sales_order_line',        1, 'so_no',            'code',     true,  true),
    ('sales_order_line',        2, 'line_no',          'whole',    true,  true),
    ('sales_order_line',        3, 'customer_no',      'code',     true,  true),
    ('sales_order_line',        4, 'item_no',          'code',     true,  true),
    ('sales_order_line',        5, 'order_qty',        'quantity', true,  true),
    ('sales_order_line',        6, 'shipped_qty',      'quantity', true,  true),
    ('sales_order_line',        7, 'uom',              'unit',     true,  true),
    ('sales_order_line',        8, 'order_date',       'date',     false, false),
    ('sales_order_line',        9, 'promised_date',    'date',     true,  false),
    ('shipment',                1, 'ship_no',          'code',     true,  true),
    ('shipment',                2, 'so_no',            'code',     true,  true),
    ('shipment',                3, 'line_no',          'whole',    true,  true),
    ('shipment',                4, 'qty',              'quantity', true,  true),
    ('shipment',                5, 'ship_date',        'date',     true,  true),
    ('work_order',              1, 'wo_no',            'code',     true,  true),
    ('work_order',              2, 'item_no',          'code',     true,  true),
    ('work_order',              3, 'work_center',      'code',     true,  true),
    ('work_order',              4, 'plan_qty',         'quantity', true,  true),
    ('work_order',              5, 'plan_date',        'date',     true,  true),
    ('work_order',              6, 'status',           'status',   true,  true),
    ('work_order_material',     1, 'item_no',          'code',     true,  true),
    ('work_order_material',     2, 'wo_no',            'code',     true,  true),
    ('work_order_material',     3, 'need_date',        'date',     true,  true),
    ('work_order_material',     4, 'required_qty',     'quantity', true,  true),
    ('work_order_material',     5, 'issued_qty',       'quantity', true,  true),
    ('work_order_material',     6, 'uom',              'unit',     true,  true),
    ('production_report',       1, 'report_no',        'code',     true,  true),
    ('production_report',       2, 'wo_no',            'code',     true,  true),
    ('production_report',       3, 'work_center',      'code',     true,  true),
    ('production_report',       4, 'report_date',      'date',     true,  true),
    ('production_report',       5, 'good_qty',         'quantity', true,  true),
    ('production_report',       6, 'scrap_qty',        'quantity', true,  true),
    ('production_report',       7, 'run_hours',        'quantity', false, false),
    ('purchase_order_line',     1, 'item_no',          'code',     true,  true),
    ('purchase_order_line',     2, 'po_no',            'code',     true,  true),
    ('purchase_order_line',     3, 'line_no',          'whole',    true,  true),
    ('purchase_order_line',     4, 'supplier_no',      'code',     true,  true),
    ('purchase_order_line',     5, 'uom',              'unit',     true,  true),
    ('purchase_order_line',     6, 'unit_price',       'price',    false, false),
    ('purchase_order_line',     7, 'currency',         'currency', false, false),
    ('purchase_order_line',     8, 'order_date',       'date',     false, false),
    ('purchase_order_schedule', 1, 'po_no',            'code',     true,  true),
    ('purchase_order_schedule', 2, 'line_no',          'whole',    true,  true),
    ('purchase_order_schedule', 3, 'schedule_no',      'whole',    true,  true),
    ('purchase_order_schedule', 4, 'ordered_qty',      'quantity', true,  true),
    ('purchase_order_schedule', 5, 'received_qty',     'quantity', true,  true),
    ('purchase_order_schedule', 6, 'due_date',         'date',     true,  true),
    ('purchase_order_schedule', 7, 'first_due_date',   'date',     false, false),
    ('goods_receipt',           1, 'receipt_no',       'code',     true,  true),
    ('goods_receipt',           2, 'po_no',            'code',     true,  true),
    ('goods_receipt',           3, 'line_no',          'whole',    true,  true),
    ('goods_receipt',           4, 'schedule_no',      'whole',    true,  true),
    ('goods_receipt',           5, 'item_no',          'code',     true,  true),
    ('goods_receipt',           6, 'qty',              'quantity', true,  true),
    ('goods_receipt',           7, 'receipt_date',     'date',     true,  true),
    ('goods_receipt',           8, 'entry_date',       'date',     false, false),
    ('goods_receipt',           9, 'movement',         'movement', false, true),
    ('item_planning',           1, 'item_no',          'code',     true,  true),
    ('item_planning',           2, 'safety_stock',     'quantity', true,  true),
    ('item_supplier',           1, 'item_no',          'code',     true,  true),
    ('item_supplier',           2, 'supplier_no',      'code',     true,  true),
    ('item_supplier',           3, 'priority',         'whole',    true,  true),
    ('item_supplier',           4, 'lead_days',        'quantity', true,  true),
    ('item_supplier',           5, 'min_qty',          'quantity', true,  true),
    ('item_supplier',           6, 'multiple_qty',     'quantity', true,  true),
    ('item_supplier',           7, 'unit_price',       'price',    false, false),
    ('item_supplier',           8, 'currency',         'currency', false, false),
    ('item_supplier',           9, 'status',           'approval', true,  true),
    ('purchase_requisition',    1, 'pr_no',            'code',     true,  true),
    ('purchase_requisition',    2, 'item_no',          'code',     true,  true),
    ('purchase_requisition',    3, 'qty',              'quantity', true,  true),
    ('purchase_requisition',    4, 'uom',              'unit',     true,  true),
    ('purchase_requisition',    5, 'request_date',     'date',     true,  true),
    ('purchase_requisition',    6, 'need_date',        'date',     false, false),
    ('purchase_requisition',    7, 'status',           'request',  true,  true),
    ('inspection_lot',          1, 'lot_no',           'code',     true,  true),
    ('inspection_lot',          2, 'item_no',          'code',     true,  true),
    ('inspection_lot',          3, 'qty',              'quantity', true,  true),
    ('inspection_lot',          4, 'lot_date',         'date',     true,  true),
    ('inspection_lot',          5, 'result',           'result',   true,  true)
), cell AS (
    SELECT r.table_name, r.row_no, rule.place, rule.field, rule.type, rule.required, rule.refuses,
           r.payload ->> rule.field AS value
    FROM staging.clean_row r
    JOIN rule USING (table_name)
    WHERE r.run_id = %(run_id)s AND NOT r.refused
), judged AS (
    -- Numbers are numbers already in the ERP, but NaN and Infinity are numbers there too.
    SELECT cell.*,
           CASE
               WHEN value IS NULL AND required THEN 'MISSING_VALUE'
               WHEN value IS NULL THEN NULL
               WHEN type = 'code' AND (length(value) > 64 OR value ~ '[[:cntrl:]]') THEN 'BAD_ID'
               WHEN type = 'unit' AND length(value) > 20 THEN 'BAD_VALUE'
               WHEN type = 'date' AND staging.read_date(value) IS NULL THEN 'BAD_DATE'
               WHEN type = 'whole' AND value::numeric < 1 THEN 'BAD_NUMBER'
               WHEN type = 'quantity'
                    AND NOT value::numeric BETWEEN 0 AND 999999999999 THEN 'BAD_NUMBER'
               WHEN type = 'balance'
                    AND NOT value::numeric BETWEEN -999999999999 AND 999999999999
                    THEN 'BAD_NUMBER'
               WHEN type = 'price'
                    AND NOT value::numeric BETWEEN 0 AND 999999999999 THEN 'BAD_PRICE'
               WHEN type = 'currency' AND staging.read_currency(value) IS NULL THEN 'BAD_CURRENCY'
               WHEN type = 'usage'
                    AND value NOT IN ('AVAILABLE', 'INSPECTION', 'FINISHED', 'SCRAP')
                    THEN 'BAD_VALUE'
               WHEN type = 'movement' AND value NOT IN ('RECEIPT', 'REVERSAL') THEN 'BAD_VALUE'
               WHEN type = 'approval' AND value NOT IN ('APPROVED', 'BLOCKED') THEN 'BAD_VALUE'
               WHEN type = 'request' AND value NOT IN ('OPEN', 'APPROVED', 'ORDERED')
                    THEN 'BAD_VALUE'
               WHEN type = 'result' AND value NOT IN ('OPEN', 'ACCEPTED', 'REJECTED')
                    THEN 'BAD_VALUE'
               WHEN type = 'status' AND value NOT IN ('RELEASED', 'IN_PROCESS', 'CLOSED')
                    THEN 'BAD_VALUE'
           END AS code
    FROM cell
), numbered AS (
    SELECT judged.*,
           row_number() OVER (PARTITION BY table_name, row_no, refuses ORDER BY place) AS number
    FROM judged
    WHERE code IS NOT NULL
)
INSERT INTO ops.problem (run_id, source_table, source_row, code, field, found, used)
SELECT %(run_id)s, table_name, row_no, code, field, left(value, 80), NOT refuses
FROM numbered
WHERE number = 1 OR NOT refuses;

UPDATE staging.clean_row r SET refused = true
FROM ops.problem p
WHERE p.run_id = %(run_id)s AND NOT p.used
  AND r.run_id = p.run_id AND r.table_name = p.source_table AND r.row_no = p.source_row;

-- 3. The same key with other content: nobody knows which row is right, so none is used.
--    A work order can take a material twice, for two operations; those rows are added up.
INSERT INTO ops.problem (run_id, source_table, source_row, code, found, used)
SELECT %(run_id)s, r.table_name, r.row_no, 'CONFLICTING_ROWS', 'rows ' || k.row_numbers, false
FROM staging.clean_row r
JOIN (
    SELECT table_name, source_key, string_agg(row_no::text, ', ' ORDER BY row_no) AS row_numbers
    FROM staging.clean_row
    WHERE run_id = %(run_id)s AND NOT refused AND table_name <> 'work_order_material'
    GROUP BY table_name, source_key
    HAVING count(*) > 1
) k USING (table_name, source_key)
WHERE r.run_id = %(run_id)s AND NOT r.refused;

UPDATE staging.clean_row r SET refused = true
FROM ops.problem p
WHERE p.run_id = %(run_id)s AND NOT p.used
  AND r.run_id = p.run_id AND r.table_name = p.source_table AND r.row_no = p.source_row;

-- 4. A row that names something which does not exist. The row stays in staging. If the other row
--    exists but was refused, that is reported there and not again for every row that names it.
--    `needed` true: core cannot use the row without the other one, so then it is reported too.
WITH reference (table_name, fields, target, needed) AS (VALUES
    ('supplier',                ARRAY['buyer_code'],            'buyer',            false),
    ('bom',                     ARRAY['parent_item'],           'item',             false),
    ('bom',                     ARRAY['component_item'],        'item',             false),
    ('stock',                   ARRAY['item_no'],               'item',             false),
    ('stock',                   ARRAY['warehouse_code'],        'warehouse',        true),
    ('work_center_calendar',    ARRAY['work_center'],           'work_center',      false),
    ('routing',                 ARRAY['item_no'],               'item',             false),
    ('routing',                 ARRAY['work_center'],           'work_center',      false),
    ('sales_order_line',        ARRAY['customer_no'],           'customer',         false),
    ('sales_order_line',        ARRAY['item_no'],               'item',             false),
    ('shipment',                ARRAY['so_no', 'line_no'],      'sales_order_line', false),
    ('work_order',              ARRAY['item_no'],               'item',             false),
    ('work_order',              ARRAY['work_center'],           'work_center',      false),
    ('work_order',              ARRAY['so_no', 'so_line_no'],   'sales_order_line', false),
    ('work_order_material',     ARRAY['wo_no'],                 'work_order',       false),
    ('work_order_material',     ARRAY['item_no'],               'item',             false),
    ('production_report',       ARRAY['wo_no'],                 'work_order',       false),
    ('production_report',       ARRAY['work_center'],           'work_center',      false),
    ('purchase_order_line',     ARRAY['supplier_no'],           'supplier',         false),
    ('purchase_order_line',     ARRAY['item_no'],               'item',             false),
    ('purchase_order_line',     ARRAY['buyer_code'],            'buyer',            false),
    ('purchase_order_schedule', ARRAY['po_no', 'line_no'],      'purchase_order_line', true),
    ('goods_receipt', ARRAY['po_no', 'line_no', 'schedule_no'], 'purchase_order_schedule', false),
    ('item_planning',           ARRAY['item_no'],               'item',             false),
    ('item_supplier',           ARRAY['item_no'],               'item',             false),
    ('item_supplier',           ARRAY['supplier_no'],           'supplier',         false),
    ('purchase_requisition',    ARRAY['item_no'],               'item',             false),
    ('inspection_lot',          ARRAY['item_no'],               'item',             false)
), named AS (
    SELECT r.table_name, r.row_no, reference.fields, reference.target, reference.needed,
           k.target_key
    FROM staging.clean_row r
    JOIN reference USING (table_name)
    CROSS JOIN LATERAL (
        SELECT string_agg(r.payload ->> f.name, ' / ' ORDER BY f.place) AS target_key
        FROM unnest(reference.fields) WITH ORDINALITY AS f (name, place)
    ) k
    WHERE r.run_id = %(run_id)s AND NOT r.refused
      AND k.target_key IS NOT NULL          -- an empty field names nothing
)
INSERT INTO ops.problem (run_id, source_table, source_row, code, field, found, used)
SELECT %(run_id)s, n.table_name, n.row_no, 'UNKNOWN_REFERENCE',
       array_to_string(n.fields, ', '), n.target_key, NOT n.needed
FROM named n
LEFT JOIN staging.clean_row t
       ON t.run_id = %(run_id)s AND t.table_name = n.target
      AND t.source_key = n.target_key AND NOT (n.needed AND t.refused)
WHERE t.row_no IS NULL;
