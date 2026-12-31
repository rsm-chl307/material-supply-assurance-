"""The marts: views, the only contract to the outside.

Every view starts at ops.day, so only the good run of each morning is seen. The reader has rights
on these views and on nothing below them.
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

FOLLOWUP = """
-- Open needs. Two rows with the same work order and material are two operations: add them up.
CREATE VIEW mart.followup_need AS
SELECT d.as_of,
       n.wo_no        AS work_order_id,
       n.material_id,
       m.item_name    AS material_name,
       n.product_no,
       p.item_name    AS product_name,
       n.work_center,
       n.need_date,
       n.required_qty,
       n.issued_qty,
       n.required_qty - n.issued_qty AS open_qty,
       n.unit,
       n.source_row
FROM ops.day d
JOIN core.material_need n ON n.run_id = d.run_id
LEFT JOIN core.item m ON m.run_id = n.run_id AND m.item_no = n.material_id
LEFT JOIN core.item p ON p.run_id = n.run_id AND p.item_no = n.product_no
WHERE n.is_open;

CREATE VIEW mart.followup_order AS
SELECT d.as_of,
       o.po_no        AS po_id,
       o.line_no,
       o.schedule_no,
       o.material_id,
       m.item_name    AS material_name,
       o.supplier_no  AS supplier_id,
       o.supplier_name,                     -- NULL: the supplier is not in the ERP's list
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
       o.line_source_row
FROM ops.day d
JOIN core.purchase_order o ON o.run_id = d.run_id
LEFT JOIN core.item m ON m.run_id = o.run_id AND m.item_no = o.material_id
WHERE o.is_open;

-- Warehouses of a material together. Scrap adds nothing, but a material that lies only there is
-- known and has 0. The warehouse for finished goods holds no material. A material with an
-- unusable stock row gets no stock at all: a part of it would look like all of it.
CREATE VIEW mart.followup_stock AS
SELECT d.as_of,
       s.material_id,
       m.item_name    AS material_name,
       coalesce(sum(s.qty) FILTER (WHERE s.usage_type = 'AVAILABLE'), 0) AS on_hand_qty,
       greatest(coalesce(sum(s.qty) FILTER (WHERE s.usage_type = 'INSPECTION'), 0), 0)
                      AS in_inspection_qty,
       coalesce(min(s.unit) FILTER (WHERE s.usage_type <> 'SCRAP'), min(s.unit)) AS unit,
       array_agg(s.source_row ORDER BY s.source_row) AS source_rows
FROM ops.day d
JOIN core.stock s ON s.run_id = d.run_id
LEFT JOIN core.item m ON m.run_id = s.run_id AND m.item_no = s.material_id
WHERE s.usage_type <> 'FINISHED'
  AND NOT EXISTS (
      SELECT FROM ops.problem p
      WHERE p.run_id = s.run_id AND p.source_table = 'stock'
        AND p.material_id = s.material_id AND p.blocks)
GROUP BY d.as_of, s.material_id, m.item_name;

CREATE VIEW mart.followup_problem AS
SELECT d.as_of,
       p.material_id,                       -- NULL: the row does not say whose it is
       CASE p.source_table
           WHEN 'work_order_material' THEN 'needs'
           WHEN 'purchase_order_line' THEN 'orders'
           WHEN 'purchase_order_schedule' THEN 'orders'
           ELSE p.source_table              -- stock, item
       END            AS file,
       p.code,
       p.field,
       p.found,
       p.used,
       p.blocks,                            -- true: the material cannot be calculated this day
       p.source_table,
       p.source_row,
       p.source_key,
       concat_ws(': ', p.material_id, p.field, p.found) AS detail
FROM ops.day d
JOIN ops.problem p ON p.run_id = d.run_id
WHERE p.blocks
   OR p.source_table IN
      ('work_order_material', 'purchase_order_line', 'purchase_order_schedule', 'stock');
"""

MEETING = """
-- All receipts as known on a morning. Days late below zero: early. NULL: the date is not known.
CREATE VIEW mart.supplier_delivery AS
SELECT d.as_of,
       r.receipt_no,
       r.po_no,
       r.line_no,
       r.schedule_no,
       o.supplier_no,
       o.supplier_name,
       r.material_id,
       m.item_name    AS material_name,
       r.qty,
       o.unit,
       o.first_due_date,
       o.due_date,
       r.receipt_date,
       r.receipt_date - o.first_due_date AS days_late_first,
       r.receipt_date - o.due_date       AS days_late_present,
       r.source_row
FROM ops.day d
JOIN core.goods_receipt r ON r.run_id = d.run_id
LEFT JOIN core.purchase_order o
       ON o.run_id = r.run_id AND o.po_no = r.po_no
      AND o.line_no = r.line_no AND o.schedule_no = r.schedule_no
LEFT JOIN core.item m ON m.run_id = r.run_id AND m.item_no = r.material_id;

-- Planned and reported per day and work center. NULL: nothing planned or nothing reported,
-- which is not the same as zero pieces.
CREATE VIEW mart.production_day AS
WITH planned AS (
    SELECT run_id, work_center, plan_date AS work_date, sum(plan_qty) AS planned_qty
    FROM core.work_order
    GROUP BY run_id, work_center, plan_date
), reported AS (
    SELECT run_id, work_center, report_date AS work_date,
           sum(good_qty) AS good_qty, sum(scrap_qty) AS scrap_qty, sum(run_hours) AS run_hours
    FROM core.production_report
    GROUP BY run_id, work_center, report_date
)
SELECT d.as_of,
       work_date,
       work_center,
       c.work_center_name,
       planned.planned_qty,
       reported.good_qty,
       reported.scrap_qty,
       reported.run_hours
FROM planned
FULL JOIN reported USING (run_id, work_center, work_date)
JOIN ops.day d USING (run_id)
LEFT JOIN core.work_center c USING (run_id, work_center);

-- Hours that the open work orders still need, against the hours of the calendar from this morning
-- on. Work that should be done already is still to do, so it stands in the present week and is
-- also shown alone. The week is named by its Monday.
CREATE VIEW mart.capacity_week AS
WITH needed AS (
    SELECT w.run_id,
           r.work_center,
           date_trunc('week', greatest(w.plan_date, d.as_of)::timestamp)::date AS week_start,
           sum(greatest(w.plan_qty - w.good_qty, 0) * r.minutes_per_unit / 60) AS needed_hours,
           sum(greatest(w.plan_qty - w.good_qty, 0) * r.minutes_per_unit / 60)
               FILTER (WHERE w.plan_date < d.as_of) AS overdue_hours
    FROM ops.day d
    JOIN core.work_order w ON w.run_id = d.run_id AND w.is_open
    JOIN core.routing r ON r.run_id = w.run_id AND r.item_no = w.item_no
    GROUP BY w.run_id, r.work_center, week_start
), available AS (
    SELECT c.run_id,
           c.work_center,
           date_trunc('week', c.work_date::timestamp)::date AS week_start,
           sum(c.available_hours) AS available_hours
    FROM ops.day d
    JOIN core.work_center_day c ON c.run_id = d.run_id AND c.work_date >= d.as_of
    GROUP BY c.run_id, c.work_center, week_start
)
SELECT d.as_of,
       week_start,
       work_center,
       c.work_center_name,
       round(coalesce(needed.needed_hours, 0), 2)  AS needed_hours,
       round(coalesce(needed.overdue_hours, 0), 2) AS overdue_hours,
       available.available_hours            -- NULL: the calendar does not reach this week
FROM needed
FULL JOIN available USING (run_id, work_center, week_start)
JOIN ops.day d USING (run_id)
LEFT JOIN core.work_center c USING (run_id, work_center);

-- All lines; open_qty 0 means that everything is shipped.
CREATE VIEW mart.customer_order AS
SELECT d.as_of,
       s.so_no,
       s.line_no,
       s.customer_no,
       s.customer_name,
       s.item_no,
       i.item_name,
       s.order_qty,
       s.shipped_qty,
       greatest(s.order_qty - s.shipped_qty, 0) AS open_qty,
       s.unit,
       s.order_date,
       s.promised_date,                     -- NULL: missing or not a date
       s.last_ship_date,
       w.work_orders,                       -- NULL: none is linked
       w.open_work_orders,
       w.last_plan_date,                    -- of the open ones
       s.source_row
FROM ops.day d
JOIN core.sales_order s ON s.run_id = d.run_id
LEFT JOIN core.item i ON i.run_id = s.run_id AND i.item_no = s.item_no
LEFT JOIN (
    SELECT run_id, so_no, so_line_no,
           array_agg(wo_no ORDER BY wo_no) AS work_orders,
           array_agg(wo_no ORDER BY wo_no) FILTER (WHERE is_open) AS open_work_orders,
           max(plan_date) FILTER (WHERE is_open) AS last_plan_date
    FROM core.work_order
    GROUP BY run_id, so_no, so_line_no
) w ON w.run_id = s.run_id AND w.so_no = s.so_no AND w.so_line_no = s.line_no;

-- One row: the latest morning with a good run, its problems, and how the newest attempt ended.
CREATE VIEW mart.freshness AS
SELECT d.as_of,
       r.run_id,
       r.exported_at,                       -- text, as the ERP wrote it
       r.finished_at,
       (SELECT count(*) FROM ops.problem p WHERE p.run_id = d.run_id) AS problems,
       (SELECT count(DISTINCT p.material_id) FROM ops.problem p
        WHERE p.run_id = d.run_id AND p.blocks) AS blocked_materials,
       (SELECT jsonb_object_agg(code, number) FROM (
            SELECT p.code, count(*) AS number FROM ops.problem p
            WHERE p.run_id = d.run_id GROUP BY p.code) c) AS problems_by_code,
       a.status       AS last_attempt_status,
       a.started_at   AS last_attempt_at,
       a.as_of        AS last_attempt_as_of
FROM ops.day d
JOIN ops.run r ON r.run_id = d.run_id
CROSS JOIN (SELECT * FROM ops.run ORDER BY run_id DESC LIMIT 1) a
ORDER BY d.as_of DESC
LIMIT 1;
"""


def upgrade() -> None:
    op.execute("CREATE SCHEMA mart")
    op.execute(FOLLOWUP)
    op.execute(MEETING)
    op.execute("GRANT USAGE ON SCHEMA mart TO erp_mart_ro")
    op.execute("GRANT SELECT ON ALL TABLES IN SCHEMA mart TO erp_mart_ro")


def downgrade() -> None:
    op.execute("DROP SCHEMA mart CASCADE")
