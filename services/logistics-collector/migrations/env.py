"""Collector migrations; independent of the backend version table."""

from __future__ import annotations

import os

from alembic import context
from sqlalchemy import create_engine, pool


def _url() -> str:
    url = os.environ.get("MSA_MIGRATOR_DATABASE_URL", "").strip()
    if not url:
        if context.is_offline_mode():
            return "postgresql+psycopg://offline/render-only"
        raise SystemExit("MSA_MIGRATOR_DATABASE_URL is not set")
    if url.startswith("postgresql://"):
        return "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


def run_offline() -> None:
    context.configure(
        url=_url(),
        literal_binds=True,
        version_table="alembic_version_collector",
        version_table_schema="logistics",
        transaction_per_migration=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_online() -> None:
    engine = create_engine(_url(), poolclass=pool.NullPool)
    with engine.connect() as conn:
        context.configure(
            connection=conn,
            version_table="alembic_version_collector",
            version_table_schema="logistics",
            transaction_per_migration=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_offline()
else:
    run_online()
