"""Postgres storage for model artifacts in private account workspaces."""

from collections.abc import Iterator
from contextlib import contextmanager

from kairos.infra.pg import acquire_pool, tenant_transaction


class PgArtifactStore:
    def __init__(self, dsn: str, tenant_id: str) -> None:
        self._pool = acquire_pool(dsn)
        self._tenant_id = tenant_id

    @contextmanager
    def publication(self) -> Iterator[None]:
        """Commit the champion pointer and the serving tables together."""
        with tenant_transaction(self._pool, self._tenant_id, share_connection=True):
            yield

    def put(self, key: str, content: bytes, *, immutable: bool = False) -> None:
        with tenant_transaction(self._pool, self._tenant_id) as conn:
            if immutable:
                row = conn.execute(
                    "INSERT INTO forecast_artifacts (tenant_id, object_key, content) "
                    "VALUES (%s, %s, %s) ON CONFLICT DO NOTHING RETURNING object_key",
                    [self._tenant_id, key, content],
                ).fetchone()
                if row is None:
                    raise FileExistsError(key)
            else:
                conn.execute(
                    "INSERT INTO forecast_artifacts (tenant_id, object_key, content) "
                    "VALUES (%s, %s, %s) ON CONFLICT (tenant_id, object_key) "
                    "DO UPDATE SET content = excluded.content",
                    [self._tenant_id, key, content],
                )

    def get(self, key: str) -> bytes:
        with tenant_transaction(self._pool, self._tenant_id) as conn:
            row = conn.execute(
                "SELECT content FROM forecast_artifacts WHERE tenant_id = %s AND object_key = %s",
                [self._tenant_id, key],
            ).fetchone()
        if row is None:
            raise FileNotFoundError(key)
        return bytes(row[0])

    def exists(self, key: str) -> bool:
        with tenant_transaction(self._pool, self._tenant_id) as conn:
            return conn.execute(
                "SELECT 1 FROM forecast_artifacts WHERE tenant_id = %s AND object_key = %s",
                [self._tenant_id, key],
            ).fetchone() is not None

    def list(self, prefix: str) -> list[str]:
        with tenant_transaction(self._pool, self._tenant_id) as conn:
            rows = conn.execute(
                "SELECT object_key FROM forecast_artifacts "
                "WHERE tenant_id = %s AND starts_with(object_key, %s) ORDER BY object_key",
                [self._tenant_id, prefix],
            ).fetchall()
        return [str(row[0]) for row in rows]
