"""Alembic environment. The DSN is read only through Settings (KAIROS_PG_DSN)."""

from __future__ import annotations

from alembic import context
from sqlalchemy import create_engine

from kairos.config import Settings

config = context.config


def _url() -> str:
    url = config.get_main_option("sqlalchemy.url") or Settings().pg_dsn
    if not url:
        raise RuntimeError("Set KAIROS_PG_DSN to run migrations")
    return url


def run_migrations_offline() -> None:
    context.configure(url=_url(), literal_binds=True)
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(_url())
    with engine.connect() as con:
        context.configure(connection=con)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
