"""The shared model: one table per business object, joined and without the codes of the ERP tables.

`source_row` is the row number in raw.source_row of the table that gave the row its grain.
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

CORE = """
CREATE SCHEMA core;

CREATE TABLE core.item (
    run_id     bigint NOT NULL REFERENCES ops.day (run_id) ON DELETE CASCADE,
    item_no    text NOT NULL,
    item_name  text,
    item_type  text,
    unit       text NOT NULL,
    PRIMARY KEY (run_id, item_no)
);

-- One row of the material list of a work order. A material can stand there twice.
CREATE TABLE core.material_need (
    run_id        bigint NOT NULL REFERENCES ops.day (run_id) ON DELETE CASCADE,
    source_row    int NOT NULL,             -- work_order_material
    wo_no         text NOT NULL,
    material_id   text NOT NULL,
    product_no    text,
    work_center   text,
    need_date     date NOT NULL,
    required_qty  numeric(18,6) NOT NULL,
    issued_qty    numeric(18,6) NOT NULL,
    unit          text NOT NULL,
    is_open       boolean NOT NULL,         -- not all issued and the work order is not closed
    PRIMARY KEY (run_id, source_row)
);

-- One delivery schedule of a purchase order line.
CREATE TABLE core.purchase_order (
    run_id           bigint NOT NULL REFERENCES ops.day (run_id) ON DELETE CASCADE,
    source_row       int NOT NULL,          -- purchase_order_schedule
    line_source_row  int NOT NULL,          -- purchase_order_line
    po_no            text NOT NULL,
    line_no          int NOT NULL,
    schedule_no      int NOT NULL,
    material_id      text NOT NULL,
    supplier_no      text NOT NULL,
    supplier_name    text,
    buyer_code       text,
    buyer_name       text,
    ordered_qty      numeric(18,6) NOT NULL,
    received_qty     numeric(18,6) NOT NULL,
    unit             text NOT NULL,
    unit_price       numeric(18,6),
    currency         text,
    order_date       date,
    due_date         date NOT NULL,
    first_due_date   date,
    is_open          boolean NOT NULL,
    PRIMARY KEY (run_id, po_no, line_no, schedule_no)
);

CREATE TABLE core.goods_receipt (
    run_id        bigint NOT NULL REFERENCES ops.day (run_id) ON DELETE CASCADE,
    source_row    int NOT NULL,             -- goods_receipt
    receipt_no    text NOT NULL,
    po_no         text NOT NULL,
    line_no       int NOT NULL,
    schedule_no   int NOT NULL,
    material_id   text NOT NULL,
    qty           numeric(18,6) NOT NULL,
    receipt_date  date NOT NULL,
    PRIMARY KEY (run_id, source_row)
);

CREATE TABLE core.stock (
    run_id          bigint NOT NULL REFERENCES ops.day (run_id) ON DELETE CASCADE,
    source_row      int NOT NULL,           -- stock
    material_id     text NOT NULL,
    warehouse_code  text NOT NULL,
    usage_type      text NOT NULL,          -- AVAILABLE, INSPECTION, FINISHED or SCRAP
    qty             numeric(18,6) NOT NULL,
    unit            text NOT NULL,
    PRIMARY KEY (run_id, material_id, warehouse_code)
);

CREATE TABLE core.work_order (
    run_id       bigint NOT NULL REFERENCES ops.day (run_id) ON DELETE CASCADE,
    source_row   int NOT NULL,              -- work_order
    wo_no        text NOT NULL,
    item_no      text NOT NULL,
    work_center  text NOT NULL,
    so_no        text,
    so_line_no   int,
    plan_qty     numeric(18,6) NOT NULL,
    good_qty     numeric(18,6) NOT NULL,    -- reported so far by its own work center
    plan_date    date NOT NULL,
    is_open      boolean NOT NULL,
    PRIMARY KEY (run_id, wo_no)
);

CREATE TABLE core.production_report (
    run_id       bigint NOT NULL REFERENCES ops.day (run_id) ON DELETE CASCADE,
    source_row   int NOT NULL,              -- production_report
    report_no    text NOT NULL,
    wo_no        text NOT NULL,
    work_center  text NOT NULL,
    report_date  date NOT NULL,
    good_qty     numeric(18,6) NOT NULL,
    scrap_qty    numeric(18,6) NOT NULL,
    run_hours    numeric(18,6),
    PRIMARY KEY (run_id, report_no)
);

CREATE TABLE core.work_center (
    run_id            bigint NOT NULL REFERENCES ops.day (run_id) ON DELETE CASCADE,
    work_center       text NOT NULL,
    work_center_name  text,
    PRIMARY KEY (run_id, work_center)
);

CREATE TABLE core.work_center_day (
    run_id           bigint NOT NULL REFERENCES ops.day (run_id) ON DELETE CASCADE,
    work_center      text NOT NULL,
    work_date        date NOT NULL,
    available_hours  numeric(18,6) NOT NULL,
    PRIMARY KEY (run_id, work_center, work_date)
);

-- The steps of a product: every row is one work center it passes.
CREATE TABLE core.routing (
    run_id            bigint NOT NULL REFERENCES ops.day (run_id) ON DELETE CASCADE,
    item_no           text NOT NULL,
    work_center       text NOT NULL,
    minutes_per_unit  numeric(18,6) NOT NULL,
    PRIMARY KEY (run_id, item_no, work_center)
);

CREATE TABLE core.sales_order (
    run_id          bigint NOT NULL REFERENCES ops.day (run_id) ON DELETE CASCADE,
    source_row      int NOT NULL,           -- sales_order_line
    so_no           text NOT NULL,
    line_no         int NOT NULL,
    customer_no     text NOT NULL,
    customer_name   text,
    item_no         text NOT NULL,
    order_qty       numeric(18,6) NOT NULL,
    shipped_qty     numeric(18,6) NOT NULL,
    unit            text NOT NULL,
    order_date      date,
    promised_date   date,
    last_ship_date  date,
    PRIMARY KEY (run_id, so_no, line_no)
);
"""


def upgrade() -> None:
    op.execute(CORE)
    op.execute("GRANT USAGE ON SCHEMA core TO erp_pipeline_rw")
    op.execute("GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA core TO erp_pipeline_rw")


def downgrade() -> None:
    op.execute("DROP SCHEMA core CASCADE")
