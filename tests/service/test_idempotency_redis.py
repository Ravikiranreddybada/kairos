"""The Idempotency-Key contract on Redis and Postgres stores (needs `make services-up`)."""

from __future__ import annotations

import importlib.util
import os
from collections.abc import Callable, Iterator
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from kairos.api.idempotency import PgIdempotencyStore, RedisIdempotencyStore
from kairos.infra.redis import make_redis

pytestmark = pytest.mark.service

ROOT = Path(__file__).parents[2]
_spec = importlib.util.spec_from_file_location(
    "idem_contract", ROOT / "tests" / "integration" / "test_idempotency.py")
assert _spec and _spec.loader
_mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_mod)
IdempotencyContract = _mod.IdempotencyContract


@pytest.fixture(scope="session")
def redis_url() -> str:
    url = os.environ.get("KAIROS_TEST_REDIS_URL")
    if not url:
        pytest.fail("KAIROS_TEST_REDIS_URL is not set. Run `make services-up` and export it, "
                    "e.g. redis://localhost:56379/0")
    return url


class TestRedisIdempotency(IdempotencyContract):
    @pytest.fixture()
    def store(self, redis_url: str) -> Iterator[Callable[..., RedisIdempotencyStore]]:
        make_redis(redis_url).flushdb()
        yield lambda ttl_s=86400.0: RedisIdempotencyStore(make_redis(redis_url), ttl_s)
        make_redis(redis_url).flushdb()


class TestPgIdempotency(IdempotencyContract):
    @pytest.fixture()
    def store(self, pg_dsn: str) -> Iterator[Callable[..., PgIdempotencyStore]]:
        cfg = Config(str(ROOT / "alembic.ini"))
        cfg.set_main_option("script_location", str(ROOT / "migrations"))
        cfg.set_main_option("sqlalchemy.url", pg_dsn.replace("%", "%%"))
        command.downgrade(cfg, "base")
        command.upgrade(cfg, "head")
        made: list[PgIdempotencyStore] = []

        def factory(ttl_s: float = 86400.0) -> PgIdempotencyStore:
            s = PgIdempotencyStore(pg_dsn, ttl_s)
            made.append(s)
            return s

        yield factory
        for s in made:
            s.close()


def test_redis_down_runs_unprotected() -> None:
    dead = RedisIdempotencyStore(make_redis("redis://127.0.0.1:1/0"))
    assert dead.begin("s", "k", "fp") == ("new", None)  # fail open, no exception
