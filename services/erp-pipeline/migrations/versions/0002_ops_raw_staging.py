"""Records of the runs, the unchanged rows, and the typed rows.

Everything a run writes hangs on `ops.day`, which names the one run that is shown for a morning.
Repeating a day deletes its row there, and the cascade removes what the older run had written.
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

OPS = """
CREATE TABLE ops.run (
    run_id       bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    as_of        date,                      -- NULL: failed before the day was known
    exported_at  text,                      -- as the ERP wrote it
    status       text NOT NULL CHECK (status IN ('RUNNING', 'SUCCEEDED', 'FAILED')),
    started_at   timestamptz NOT NULL DEFAULT clock_timestamp(),
    finished_at  timestamptz,
    error        text
);

CREATE TABLE ops.day (
    as_of   date PRIMARY KEY,
    run_id  bigint NOT NULL UNIQUE REFERENCES ops.run
);

CREATE TABLE ops.table_count (
    run_id        bigint NOT NULL REFERENCES ops.day (run_id) ON DELETE CASCADE,
    table_name    text NOT NULL,
    raw_rows      int NOT NULL,
    good_rows     int NOT NULL,             -- counted in the typed table of staging
    refused_rows  int NOT NULL,
    PRIMARY KEY (run_id, table_name),
    CONSTRAINT every_raw_row_is_good_or_refused CHECK (raw_rows = good_rows + refused_rows)
);

CREATE TABLE ops.problem (
    problem_id    bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    run_id        bigint NOT NULL REFERENCES ops.day (run_id) ON DELETE CASCADE,
    source_table  text NOT NULL,
    source_row    int,                      -- row_no in raw.source_row; NULL: no single row
    source_key    text,
    material_id   text,
    code          text NOT NULL,
    field         text,
    found         text,                     -- the value as it was found
    used          boolean NOT NULL,         -- true: the row counts in spite of the problem
    blocks        boolean NOT NULL DEFAULT false  -- true: the material cannot be calculated
);
CREATE INDEX problem_run ON ops.problem (run_id, source_table, source_row);
"""

RAW = """
CREATE SCHEMA raw;

-- One row per row of the ERP. An ERP table has no row numbers, so the rows are numbered in the
-- order of their content: the same export gives the same numbers.
CREATE TABLE raw.source_row (
    run_id      bigint NOT NULL REFERENCES ops.day (run_id) ON DELETE CASCADE,
    table_name  text NOT NULL,
    row_no      int NOT NULL,
    payload     jsonb NOT NULL,
    PRIMARY KEY (run_id, table_name, row_no)
);
"""

STAGING = """
CREATE SCHEMA staging;

-- YYYY/MM/DD. NULL: not a date of the calendar, or a year that stands for "no date".
CREATE FUNCTION staging.read_date(value text) RETURNS date LANGUAGE sql STABLE AS $$
    SELECT CASE
        WHEN value !~ '^20[0-9]{2}/[0-9]{1,2}/[0-9]{1,2}$' THEN NULL
        WHEN NOT pg_input_is_valid(replace(value, '/', '-'), 'date') THEN NULL
        ELSE replace(value, '/', '-')::date
    END
$$;

-- Other spellings of the same unit, never a conversion.
CREATE FUNCTION staging.read_unit(value text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
    SELECT CASE upper(value)
        WHEN 'PC' THEN 'PCS'
        WHEN 'PCE' THEN 'PCS'
        WHEN 'KGS' THEN 'KG'
        ELSE upper(value)
    END
$$;

-- NULL: not a currency code.
CREATE FUNCTION staging.read_currency(value text) RETURNS text LANGUAGE sql IMMUTABLE AS $$
    SELECT CASE
        WHEN upper(value) IN ('NTD', 'NT$', 'NT') THEN 'TWD'
        WHEN upper(value) = 'RMB' THEN 'CNY'
        WHEN upper(value) ~ '^[A-Z]{3}$' THEN upper(value)
    END
$$;

-- Every raw row once more, still text, without spaces around the values. The checks work here.
CREATE TABLE staging.clean_row (
    run_id      bigint NOT NULL REFERENCES ops.day (run_id) ON DELETE CASCADE,
    table_name  text NOT NULL,
    row_no      int NOT NULL,
    source_key  text NOT NULL,
    payload     jsonb NOT NULL,
    refused     boolean NOT NULL DEFAULT false,
    PRIMARY KEY (run_id, table_name, row_no)
);
CREATE INDEX clean_row_key ON staging.clean_row (run_id, table_name, source_key);
"""

# The typed tables: name and columns. Each also has run_id and row_no, the way back to raw.
TYPED = {
    "system_state": "as_of date NOT NULL, exported_at text NOT NULL",
    "item": "item_no text NOT NULL, item_name text, item_type text, unit text NOT NULL",
    "buyer": "buyer_code text NOT NULL, buyer_name text",
    "supplier": "supplier_no text NOT NULL, supplier_name text, currency text, buyer_code text",
    "customer": "customer_no text NOT NULL, customer_name text",
    "bom": "parent_item text NOT NULL, component_item text NOT NULL, "
    "qty_per numeric(18,6) NOT NULL",
    "warehouse": "warehouse_code text NOT NULL, warehouse_name text, usage_type text NOT NULL",
    "stock": "item_no text NOT NULL, warehouse_code text NOT NULL, qty numeric(18,6) NOT NULL, "
    "unit text NOT NULL",
    "work_center": "work_center text NOT NULL, work_center_name text",
    "work_center_calendar": "work_center text NOT NULL, work_date date NOT NULL, "
    "available_hours numeric(18,6) NOT NULL",
    "routing": "item_no text NOT NULL, work_center text NOT NULL, "
    "minutes_per_unit numeric(18,6) NOT NULL",
    "sales_order_line": "so_no text NOT NULL, line_no int NOT NULL, customer_no text NOT NULL, "
    "item_no text NOT NULL, order_qty numeric(18,6) NOT NULL, shipped_qty numeric(18,6) NOT NULL, "
    "unit text NOT NULL, order_date date, promised_date date",
    "shipment": "ship_no text NOT NULL, so_no text NOT NULL, line_no int NOT NULL, item_no text, "
    "qty numeric(18,6) NOT NULL, ship_date date NOT NULL",
    "work_order": "wo_no text NOT NULL, item_no text NOT NULL, work_center text NOT NULL, "
    "so_no text, so_line_no int, plan_qty numeric(18,6) NOT NULL, plan_date date NOT NULL, "
    "status text NOT NULL",
    "work_order_material": "wo_no text NOT NULL, item_no text NOT NULL, need_date date NOT NULL, "
    "required_qty numeric(18,6) NOT NULL, issued_qty numeric(18,6) NOT NULL, unit text NOT NULL",
    "production_report": "report_no text NOT NULL, wo_no text NOT NULL, work_center text NOT NULL, "
    "report_date date NOT NULL, good_qty numeric(18,6) NOT NULL, scrap_qty numeric(18,6) NOT NULL, "
    "run_hours numeric(18,6)",
    "purchase_order_line": "po_no text NOT NULL, line_no int NOT NULL, supplier_no text NOT NULL, "
    "item_no text NOT NULL, unit text NOT NULL, unit_price numeric(18,6), currency text, "
    "buyer_code text, order_date date",
    "purchase_order_schedule": "po_no text NOT NULL, line_no int NOT NULL, "
    "schedule_no int NOT NULL, ordered_qty numeric(18,6) NOT NULL, "
    "received_qty numeric(18,6) NOT NULL, due_date date NOT NULL, first_due_date date",
    "goods_receipt": "receipt_no text NOT NULL, po_no text NOT NULL, line_no int NOT NULL, "
    "schedule_no int NOT NULL, item_no text NOT NULL, qty numeric(18,6) NOT NULL, "
    "receipt_date date NOT NULL",
}


def upgrade() -> None:
    op.execute(OPS)
    op.execute(RAW)
    op.execute(STAGING)
    for name, columns in TYPED.items():
        op.execute(
            f"CREATE TABLE staging.{name} ("
            "run_id bigint NOT NULL REFERENCES ops.day (run_id) ON DELETE CASCADE, "
            f"row_no int NOT NULL, {columns}, PRIMARY KEY (run_id, row_no))"
        )
    op.execute("""
        GRANT USAGE ON SCHEMA ops, raw, staging TO erp_pipeline_rw;
        GRANT SELECT, INSERT, UPDATE ON ops.run, ops.problem TO erp_pipeline_rw;
        GRANT SELECT, INSERT ON ops.table_count TO erp_pipeline_rw;
        GRANT SELECT, INSERT, DELETE ON ops.day TO erp_pipeline_rw;
        GRANT SELECT, INSERT ON ALL TABLES IN SCHEMA raw, staging TO erp_pipeline_rw;
        -- MAINTAIN: the run refreshes the statistics of this table with ANALYZE.
        GRANT UPDATE, MAINTAIN ON staging.clean_row TO erp_pipeline_rw;
    """)


def downgrade() -> None:
    op.execute("DROP SCHEMA staging CASCADE")
    op.execute("DROP SCHEMA raw CASCADE")
    op.execute("DROP TABLE ops.problem, ops.table_count, ops.day, ops.run")
