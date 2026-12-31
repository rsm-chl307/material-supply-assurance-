-- Checks that need more than one row, and which materials cannot be calculated this day.

-- 1. The key and the material of every problem so far.
UPDATE ops.problem p
SET source_key = r.source_key,
    material_id = CASE
        WHEN length(r.payload ->> 'item_no') <= 64 AND r.payload ->> 'item_no' !~ '[[:cntrl:]]'
        THEN r.payload ->> 'item_no'
    END
FROM staging.clean_row r
WHERE p.run_id = %(run_id)s
  AND r.run_id = p.run_id AND r.table_name = p.source_table AND r.row_no = p.source_row;

-- A delivery schedule has no material; its order line has. If two lines contradict each other,
-- both materials are blocked by the problems of the lines themselves.
UPDATE ops.problem p
SET material_id = l.payload ->> 'item_no'
FROM staging.clean_row s
JOIN staging.clean_row l
  ON l.run_id = s.run_id AND l.table_name = 'purchase_order_line'
 AND l.payload ->> 'po_no' = s.payload ->> 'po_no'
 AND l.payload ->> 'line_no' = s.payload ->> 'line_no'
WHERE p.run_id = %(run_id)s AND p.source_table = 'purchase_order_schedule'
  AND s.run_id = p.run_id AND s.table_name = p.source_table AND s.row_no = p.source_row
  AND length(l.payload ->> 'item_no') <= 64 AND l.payload ->> 'item_no' !~ '[[:cntrl:]]';

-- 2. A row of these four tables that is not used blocks its material. A doubled row does not: its
--    twin counts.
UPDATE ops.problem
SET blocks = true
WHERE run_id = %(run_id)s AND NOT used AND code <> 'DUPLICATE_ROW' AND material_id IS NOT NULL
  AND source_table IN
      ('work_order_material', 'purchase_order_line', 'purchase_order_schedule', 'stock');

-- What is certainly finished cannot change the calculation: all issued, or the work order closed.
-- (NaN is larger than every number, so the quantities must also be below Infinity.)
UPDATE ops.problem p
SET blocks = false
FROM staging.clean_row n
WHERE p.run_id = %(run_id)s AND p.source_table = 'work_order_material' AND p.blocks
  AND n.run_id = p.run_id AND n.table_name = p.source_table AND n.row_no = p.source_row
  AND (((n.payload ->> 'issued_qty')::numeric >= (n.payload ->> 'required_qty')::numeric
        AND (n.payload ->> 'issued_qty')::numeric < 'Infinity'
        AND (n.payload ->> 'required_qty')::numeric >= 0)
       OR EXISTS (
           SELECT FROM staging.work_order w
           WHERE w.run_id = p.run_id AND w.wo_no = n.payload ->> 'wo_no'
             AND w.status = 'CLOSED'));

-- All received: the schedule itself, or every schedule of the order line.
UPDATE ops.problem p
SET blocks = false
FROM staging.clean_row o
WHERE p.run_id = %(run_id)s AND p.blocks
  AND p.source_table IN ('purchase_order_schedule', 'purchase_order_line')
  AND o.run_id = p.run_id AND o.table_name = p.source_table AND o.row_no = p.source_row
  AND (SELECT bool_and(coalesce(
                  (s.payload ->> 'received_qty')::numeric >= (s.payload ->> 'ordered_qty')::numeric
                  AND (s.payload ->> 'received_qty')::numeric < 'Infinity'
                  AND (s.payload ->> 'ordered_qty')::numeric >= 0, false))
       FROM staging.clean_row s
       WHERE s.run_id = p.run_id AND s.table_name = 'purchase_order_schedule'
         AND (s.row_no = o.row_no OR o.table_name = 'purchase_order_line')
         AND s.payload ->> 'po_no' = o.payload ->> 'po_no'
         AND s.payload ->> 'line_no' = o.payload ->> 'line_no');

-- 3. One material has one unit in the item list, open needs, open orders and stock. There are no
--    conversions, so another unit blocks the material.
WITH place AS (
    SELECT 'work_order_material' AS source_table, material_id, unit, source_row
    FROM core.material_need WHERE run_id = %(run_id)s AND is_open
    UNION ALL
    SELECT 'purchase_order_line', material_id, unit, line_source_row
    FROM core.purchase_order WHERE run_id = %(run_id)s AND is_open
    UNION ALL
    SELECT 'stock', material_id, unit, source_row
    FROM core.stock WHERE run_id = %(run_id)s AND usage_type NOT IN ('FINISHED', 'SCRAP')
), with_item AS (
    SELECT * FROM place
    UNION ALL
    SELECT 'item', item_no, unit, row_no
    FROM staging.item
    WHERE run_id = %(run_id)s AND item_no IN (SELECT material_id FROM place)
), different AS (
    SELECT material_id FROM with_item GROUP BY material_id HAVING count(DISTINCT unit) > 1
)
INSERT INTO ops.problem (
    run_id, source_table, source_row, source_key, material_id, code, field, found, used, blocks)
SELECT %(run_id)s, u.source_table, u.source_row, r.source_key, u.material_id,
       'DIFFERENT_UNITS', 'uom', u.unit, false, true
FROM (
    SELECT source_table, material_id, unit, min(source_row) AS source_row
    FROM with_item
    WHERE material_id IN (SELECT material_id FROM different)
    GROUP BY source_table, material_id, unit
) u
JOIN staging.clean_row r
  ON r.run_id = %(run_id)s AND r.table_name = u.source_table AND r.row_no = u.source_row
ORDER BY u.material_id, u.source_table, u.unit;

-- 4. A needed material without a stock row: missing is not the same as zero. Not said again if the
--    material is blocked already.
INSERT INTO ops.problem (run_id, source_table, material_id, code, used, blocks)
SELECT DISTINCT %(run_id)s, 'stock', n.material_id, 'NO_STOCK_ROW', false, true
FROM core.material_need n
WHERE n.run_id = %(run_id)s AND n.is_open
  AND NOT EXISTS (
      SELECT FROM core.stock s
      WHERE s.run_id = n.run_id AND s.material_id = n.material_id AND s.usage_type <> 'FINISHED')
  AND NOT EXISTS (
      SELECT FROM ops.problem p
      WHERE p.run_id = n.run_id AND p.material_id = n.material_id AND p.blocks)
ORDER BY n.material_id;

-- 5. Used, but strange: stock below zero.
INSERT INTO ops.problem (
    run_id, source_table, source_row, source_key, material_id, code, field, found, used)
SELECT run_id, 'stock', source_row, material_id || ' / ' || warehouse_code, material_id,
       'NEGATIVE_STOCK', 'qty', trim_scale(qty)::text, true
FROM core.stock
WHERE run_id = %(run_id)s AND qty < 0
ORDER BY source_row;

-- 6. An order line without any delivery schedule has no quantity and no date, so it is in no mart.
INSERT INTO ops.problem (run_id, source_table, source_row, source_key, material_id, code, used)
SELECT l.run_id, 'purchase_order_line', l.row_no, l.po_no || ' / ' || l.line_no, l.item_no,
       'NO_SCHEDULE', false
FROM staging.purchase_order_line l
WHERE l.run_id = %(run_id)s
  AND NOT EXISTS (
      SELECT FROM staging.clean_row s
      WHERE s.run_id = l.run_id AND s.table_name = 'purchase_order_schedule'
        AND s.payload ->> 'po_no' = l.po_no AND s.payload ->> 'line_no' = l.line_no::text)
ORDER BY l.row_no;

-- 7. An open work order of a product without routing is missing in the capacity.
INSERT INTO ops.problem (run_id, source_table, source_row, source_key, material_id, code, used)
SELECT w.run_id, 'work_order', w.source_row, w.wo_no, w.item_no, 'NO_ROUTING', true
FROM core.work_order w
WHERE w.run_id = %(run_id)s AND w.is_open
  AND NOT EXISTS (
      SELECT FROM core.routing r WHERE r.run_id = w.run_id AND r.item_no = w.item_no)
ORDER BY w.source_row;

-- 8. A table with less than half the rows of the good morning before is probably incomplete.
--    Compared with an earlier day, not with the last run, so that a repeated day gives the same.
INSERT INTO ops.problem (run_id, source_table, code, found, used)
SELECT %(run_id)s, today.table_name, 'ROWS_FELL',
       today.raw_rows || ' (before: ' || before.raw_rows || ')', true
FROM ops.table_count today
JOIN ops.table_count before USING (table_name)
WHERE today.run_id = %(run_id)s
  AND before.run_id = (
      SELECT run_id FROM ops.day WHERE as_of < %(as_of)s ORDER BY as_of DESC LIMIT 1)
  AND today.raw_rows * 2 < before.raw_rows
ORDER BY today.table_name;
