"""Alembic environment using the application's typed settings."""
from alembic import context
from sqlalchemy import create_engine, pool

from kairos.config import Settings


def database_url() -> str:
    dsn = Settings().pg_dsn
    if not dsn:
        raise RuntimeError("KAIROS_PG_DSN is required to run migrations")
    return dsn


def run_migrations_offline() -> None:
    context.configure(url=database_url(), literal_binds=True, dialect_opts={"paramstyle": "named"})
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    engine = create_engine(database_url(), poolclass=pool.NullPool)
    with engine.connect() as connection:
        context.configure(connection=connection)
        with context.begin_transaction():
            context.run_migrations()
    engine.dispose()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
