"""Migrations of msa_erp_demo (SYNTHETIC only, ADR-072): hand-written SQL, no autogenerate."""

from __future__ import annotations

import os

from alembic import context
from sqlalchemy import create_engine, pool


def _url() -> str:
    url = os.environ.get("MSA_ERP_DEMO_MIGRATOR_URL", "").strip()
    if not url:
        if context.is_offline_mode():
            return "postgresql+psycopg://offline/render-only"
        raise SystemExit("MSA_ERP_DEMO_MIGRATOR_URL is not set")
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


def run_offline() -> None:
    context.configure(
        url=_url(),
        literal_binds=True,
        version_table="alembic_version",
        version_table_schema="ops",
        transaction_per_migration=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_online() -> None:
    engine = create_engine(_url(), poolclass=pool.NullPool)
    with engine.begin() as conn:
        conn.exec_driver_sql("CREATE SCHEMA IF NOT EXISTS ops")
    with engine.connect() as conn:
        context.configure(
            connection=conn,
            version_table="alembic_version",
            version_table_schema="ops",
            transaction_per_migration=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_offline()
else:
    run_online()
