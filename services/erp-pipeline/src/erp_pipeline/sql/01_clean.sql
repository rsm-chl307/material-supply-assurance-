-- raw -> staging.clean_row: the same rows without spaces around the values and with their key.
-- Full-width letters and digits become normal ones (NFKC); an empty value becomes NULL.
WITH key_of (table_name, fields) AS (VALUES
    ('system_state',            ARRAY['as_of']),
    ('item',                    ARRAY['item_no']),
    ('buyer',                   ARRAY['buyer_code']),
    ('supplier',                ARRAY['supplier_no']),
    ('customer',                ARRAY['customer_no']),
    ('bom',                     ARRAY['parent_item', 'component_item']),
    ('warehouse',               ARRAY['warehouse_code']),
    ('stock',                   ARRAY['item_no', 'warehouse_code']),
    ('work_center',             ARRAY['work_center']),
    ('work_center_calendar',    ARRAY['work_center', 'work_date']),
    ('routing',                 ARRAY['item_no', 'work_center']),
    ('sales_order_line',        ARRAY['so_no', 'line_no']),
    ('shipment',                ARRAY['ship_no', 'so_no', 'line_no']),
    ('work_order',              ARRAY['wo_no']),
    ('work_order_material',     ARRAY['wo_no', 'item_no']),
    ('production_report',       ARRAY['report_no']),
    ('purchase_order_line',     ARRAY['po_no', 'line_no']),
    ('purchase_order_schedule', ARRAY['po_no', 'line_no', 'schedule_no']),
    ('goods_receipt',           ARRAY['receipt_no', 'po_no', 'line_no', 'schedule_no']),
    ('item_planning',           ARRAY['item_no']),
    ('item_supplier',           ARRAY['item_no', 'supplier_no']),
    ('purchase_requisition',    ARRAY['pr_no']),
    ('inspection_lot',          ARRAY['lot_no'])
), cleaned AS (
    SELECT r.table_name, r.row_no, c.payload
    FROM raw.source_row r
    CROSS JOIN LATERAL (
        SELECT jsonb_object_agg(
                   cell.key,
                   nullif(btrim(normalize(cell.value, NFKC), E' \t\r\n'), '')) AS payload
        FROM jsonb_each_text(r.payload) AS cell
    ) c
    WHERE r.run_id = %(run_id)s
)
INSERT INTO staging.clean_row (run_id, table_name, row_no, source_key, payload)
SELECT %(run_id)s, c.table_name, c.row_no, k.source_key, c.payload
FROM cleaned c
JOIN key_of USING (table_name)
CROSS JOIN LATERAL (
    SELECT string_agg(coalesce(c.payload ->> f.name, '?'), ' / ' ORDER BY f.place) AS source_key
    FROM unnest(key_of.fields) WITH ORDINALITY AS f (name, place)
) k;

-- The planner knows nothing about the rows of a new run and would compare every row with every
-- other one: 11 seconds instead of half a second.
ANALYZE staging.clean_row;
