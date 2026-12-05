"""Explicit configuration for destructive service integration tests."""
import os

import pytest


@pytest.fixture
def pg_dsn(monkeypatch):
    from alembic import command
    from alembic.config import Config
    from sqlalchemy.engine import make_url

    dsn = os.environ.get("KAIROS_TEST_PG_URL")
    if not dsn:
        pytest.fail("KAIROS_TEST_PG_URL must identify an isolated kairos_test PostgreSQL database")
    if make_url(dsn).database != "kairos_test":
        pytest.fail("Migration tests require an isolated database named kairos_test")
    monkeypatch.setenv("KAIROS_PG_DSN", dsn)
    command.upgrade(Config("alembic.ini"), "head")  # no test may depend on run order
    return dsn
