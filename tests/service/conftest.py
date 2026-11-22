from __future__ import annotations

import os

import pytest


@pytest.fixture(scope="session")
def pg_dsn() -> str:
    dsn = os.environ.get("KAIROS_TEST_PG_URL")
    if not dsn:
        pytest.fail("KAIROS_TEST_PG_URL is not set. Run `make services-up` and export it, e.g. "
                    "postgresql+psycopg://kairos:kairos@localhost:54329/kairos_test")
    return dsn
