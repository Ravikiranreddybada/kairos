"""Persistent series-level planner settings for the inventory policy."""
from __future__ import annotations

import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from kairos.config import Settings


class PlanningSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lead_time_days: float | None = Field(None, gt=0, le=60)
    minimum_order: int | None = Field(None, ge=0, le=1_000_000)
    pack_size: int | None = Field(None, ge=1, le=1_000_000)
    capacity_units: int | None = Field(None, ge=0, le=10_000_000)
    service_level: float | None = Field(None, ge=0.5, lt=1)
    expiry_date: date | None = None
    expiring_units: int | None = Field(None, ge=1, le=10_000_000)

    @model_validator(mode="after")
    def validate_expiry(self) -> PlanningSettings:
        if (self.expiry_date is None) != (self.expiring_units is None):
            raise ValueError("Enter both the expiry date and the expiring quantity.")
        return self


class PolicySettingsStore:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self.path = settings.policy_path
        self.dsn = settings.pg_dsn if settings.ledger_backend == "postgres" else None

    @contextmanager
    def _connection(self) -> Iterator[Any]:
        if self.dsn:
            from kairos.infra.pg import acquire_pool, release_pool, tenant_transaction

            pool = acquire_pool(self.dsn)
            try:
                with tenant_transaction(pool, self.settings.tenant_id) as postgres:
                    yield postgres
            finally:
                release_pool(pool)
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.path)
        try:
            with conn:
                conn.execute(
                    "CREATE TABLE IF NOT EXISTS policy_overrides (tenant_id TEXT, store_id TEXT, "
                    "sku_id TEXT, payload TEXT NOT NULL, PRIMARY KEY(tenant_id,store_id,sku_id))"
                )
                yield conn
        finally:
            conn.close()

    def _sql(self, sql: str) -> str:
        return sql.replace("?", "%s") if self.dsn else sql

    def list(self, store_id: str | None = None) -> dict[tuple[str, str], PlanningSettings]:
        if not self.dsn and not self.path.exists():
            return {}
        params = [self.settings.tenant_id]
        clause = ""
        if store_id:
            clause = " AND store_id=?"
            params.append(store_id)
        with self._connection() as conn:
            rows = conn.execute(self._sql(
                f"SELECT store_id,sku_id,payload FROM policy_overrides WHERE tenant_id=?{clause}"
            ), params).fetchall()
        return {(s, k): PlanningSettings.model_validate_json(data) for s, k, data in rows}

    def save(self, store_id: str, sku_id: str, value: PlanningSettings) -> PlanningSettings:
        with self._connection() as conn:
            conn.execute(self._sql(
                "INSERT INTO policy_overrides(tenant_id,store_id,sku_id,payload) VALUES(?,?,?,?) "
                "ON CONFLICT(tenant_id,store_id,sku_id) DO UPDATE SET payload=excluded.payload"
            ), [self.settings.tenant_id, store_id, sku_id, value.model_dump_json()])
        return value

