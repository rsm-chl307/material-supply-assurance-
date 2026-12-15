"""Alembic environment (ADR-026): hand-written SQL, no autogenerate, no ORM metadata.

Connects as the schema owner ``msa_migrator`` via ``MSA_MIGRATOR_DATABASE_URL``. The version
table lives in ``core`` so this environment never writes to ``public``.
"""

from __future__ import annotations

import os

from alembic import context
from sqlalchemy import create_engine, pool

VERSION_TABLE = "alembic_version_backend"
VERSION_SCHEMA = "core"


def _url() -> str:
    url = os.environ.get("MSA_MIGRATOR_DATABASE_URL", "").strip()
    if not url:
        if context.is_offline_mode():
            return "postgresql+psycopg://offline/render-only"
        raise SystemExit("MSA_MIGRATOR_DATABASE_URL is not set (see .env.example)")
    if url.startswith("postgresql://"):
        url = "postgresql+psycopg://" + url[len("postgresql://") :]
    return url


def run_offline() -> None:
    context.configure(
        url=_url(),
        literal_binds=True,
        version_table=VERSION_TABLE,
        version_table_schema=VERSION_SCHEMA,
        transaction_per_migration=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_online() -> None:
    engine = create_engine(_url(), poolclass=pool.NullPool)
    with engine.connect() as conn:
        context.configure(
            connection=conn,
            version_table=VERSION_TABLE,
            version_table_schema=VERSION_SCHEMA,
            transaction_per_migration=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_offline()
else:
    run_online()
