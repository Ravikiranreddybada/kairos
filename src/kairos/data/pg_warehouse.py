"""PostgreSQL serving warehouse with pooled, transactionally consistent access.

One instance serves one tenant: every statement runs in a transaction bound to
that tenant, and row-level security limits what it can read or write (ADR-0029).
The DuckDB ``snapshot`` is what LLM-written SQL queries; that SQL never reaches
Postgres.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

import pandas as pd
from psycopg import Connection, errors, sql
from psycopg.rows import tuple_row

from kairos.data.contracts import TABLE_KEYS
from kairos.data.synthetic import SyntheticDataset
from kairos.data.warehouse import (
    FORECAST_COLS,
    HIERARCHY_COLS,
    INGEST_RUN_COLS,
    QUARANTINE_COLS,
    TABLES,
    DuplicateIngest,
    Warehouse,
)
from kairos.infra.pg import acquire_pool, release_pool, tenant_transaction
from kairos.tenancy import DEFAULT_TENANT

_SNAPSHOT_TABLES = (*TABLES, "fact_forecast", "fact_forecast_hierarchy")
_THIS_TENANT = sql.SQL("current_setting('kairos.tenant_id', true)")


class PgWarehouse:
    def __init__(
        self, dsn: str, snapshot: Warehouse | None = None, tenant_id: str = DEFAULT_TENANT
    ) -> None:
        self.tenant_id = tenant_id
        self._pool = acquire_pool(dsn)
        self.snapshot = snapshot
        self._snapshot_revision: str | None = None

    def _tx(self) -> Any:
        return tenant_transaction(self._pool, self.tenant_id, row_factory=tuple_row)

    @staticmethod
    def _rows(frame: pd.DataFrame) -> Iterable[tuple[object, ...]]:
        normalized = frame.astype(object).where(pd.notna(frame), None)
        return (tuple(row) for row in normalized.itertuples(index=False, name=None))

    @staticmethod
    def _insert(name: str, columns: list[str]) -> sql.Composed:
        return sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
            sql.Identifier(name),
            sql.SQL(", ").join(map(sql.Identifier, columns)),
            sql.SQL(", ").join(sql.Placeholder() for _ in columns),
        )

    def _replace(self, name: str, frame: pd.DataFrame, connection: Connection[Any]) -> None:
        cursor = connection.cursor()
        # Explicit tenant filter as well as RLS: a delete must never reach another tenant.
        cursor.execute(
            sql.SQL("DELETE FROM {} WHERE tenant_id = {}").format(
                sql.Identifier(name), _THIS_TENANT
            )
        )
        if len(frame):
            cursor.executemany(self._insert(name, list(frame.columns)), self._rows(frame))

    def load(self, ds: SyntheticDataset) -> None:
        frames = {
            "dim_store": ds.stores,
            "dim_sku": ds.skus,
            "dim_supplier": ds.suppliers,
            "fact_sales": ds.sales,
            "fact_inventory": ds.inventory,
            "fact_receipts": ds.receipts,
        }
        with self._tx() as connection:
            for name, frame in frames.items():
                self._replace(name, frame, connection)
        if self.snapshot is not None:
            self.snapshot.load(ds)

    def query(
        self, query: str, params: list[object] | None = None, timeout_s: float | None = None
    ) -> pd.DataFrame:
        postgres_query = query.replace("?", "%s")
        with self._tx() as connection, connection.cursor() as cursor:
            if timeout_s is not None:
                cursor.execute(
                    "SELECT set_config('statement_timeout', %s, true)", [str(int(timeout_s * 1000))]
                )
            cursor.execute(postgres_query, params or [])
            rows = cursor.fetchall()
            columns = [column.name for column in cursor.description or ()]
        # Callers see the same shape as the DuckDB backend, which has no tenant column.
        return pd.DataFrame(rows, columns=columns).drop(columns="tenant_id", errors="ignore")

    def sales(self, store_id: str | None = None, sku_id: str | None = None) -> pd.DataFrame:
        where: list[str] = []
        params: list[object] = []
        if store_id:
            where.append("store_id = %s")
            params.append(store_id)
        if sku_id:
            where.append("sku_id = %s")
            params.append(sku_id)
        clause = f"WHERE {' AND '.join(where)}" if where else ""
        frame = self.query(
            f"SELECT * FROM fact_sales {clause} ORDER BY store_id, sku_id, date", params
        )
        frame["date"] = pd.to_datetime(frame["date"])
        return frame

    def table(self, name: str) -> pd.DataFrame:
        if name not in TABLES:
            raise ValueError(f"unknown table {name}")
        return self.query(f"SELECT * FROM {name}")

    def publish_forecasts(self, bottom: pd.DataFrame, coherent: pd.DataFrame) -> None:
        with self._tx() as connection:
            self._replace("fact_forecast", bottom[FORECAST_COLS], connection)
            self._replace("fact_forecast_hierarchy", coherent[HIERARCHY_COLS], connection)
        if self.snapshot is not None:
            self.snapshot.publish_forecasts(bottom, coherent)

    # -- ingestion (ADR-0030) --------------------------------------------------
    def has_table(self, name: str) -> bool:
        found = self.query("SELECT to_regclass(?) IS NOT NULL AS present", [name])
        return bool(found.present.iloc[0])

    def distinct(self, table: str, column: str) -> set[str]:
        if table not in TABLES or column not in TABLE_KEYS[table]:
            raise ValueError(f"unknown key column {table}.{column}")
        return set(self.query(f"SELECT DISTINCT {column} AS v FROM {table}").v.astype(str))

    def ingest_run_exists(self, table: str, file_hash: str) -> bool:
        found = self.query(
            "SELECT COUNT(*) AS n FROM ingest_runs "
            "WHERE table_name = ? AND file_hash = ? AND status = 'succeeded'",
            [table, file_hash],
        )
        return bool(found.n.iloc[0])

    def _upsert(self, name: str, frame: pd.DataFrame, connection: Connection[Any]) -> None:
        target = sql.Identifier(name)
        incoming = sql.Identifier(f"_incoming_{name}")
        columns = sql.SQL(", ").join(map(sql.Identifier, frame.columns))
        match = sql.SQL(" AND ").join(
            sql.SQL("t.{0} = i.{0}").format(sql.Identifier(k)) for k in TABLE_KEYS[name]
        )
        with connection.cursor() as cursor:
            cursor.execute(
                sql.SQL("CREATE TEMP TABLE {} (LIKE {} INCLUDING DEFAULTS) ON COMMIT DROP").format(
                    incoming, target
                )
            )
            with cursor.copy(sql.SQL("COPY {} ({}) FROM STDIN").format(incoming, columns)) as copy:
                for row in self._rows(frame):
                    copy.write_row(row)
            cursor.execute(
                sql.SQL("DELETE FROM {} t USING {} i WHERE t.tenant_id = {} AND {}").format(
                    target, incoming, _THIS_TENANT, match
                )
            )
            cursor.execute(
                sql.SQL("INSERT INTO {} ({}) SELECT {} FROM {}").format(
                    target, columns, columns, incoming
                )
            )

    def load_frames(
        self,
        frames: dict[str, pd.DataFrame],
        run: dict[str, Any] | None = None,
        quarantine: pd.DataFrame | None = None,
        supersede: bool = False,
    ) -> None:
        """Upsert rows by natural key, with the run record and rejects, in one transaction."""
        unknown = sorted(set(frames) - set(TABLES))
        if unknown:
            raise ValueError(f"ingestion may not write {unknown}")
        try:
            with self._tx() as connection:
                if run is not None and run["status"] == "succeeded" and supersede:
                    connection.execute(
                        "UPDATE ingest_runs SET status = 'superseded' WHERE tenant_id = %s "
                        "AND table_name = %s AND file_hash = %s AND status = 'succeeded'",
                        [self.tenant_id, run["table_name"], run["file_hash"]],
                    )
                if run is not None:  # first, so a concurrent duplicate fails before loading
                    connection.execute(
                        self._insert("ingest_runs", list(INGEST_RUN_COLS)),
                        [run.get(column) for column in INGEST_RUN_COLS],
                    )
                for name, frame in frames.items():
                    if not frame.empty:
                        self._upsert(name, frame, connection)
                if quarantine is not None and not quarantine.empty:
                    connection.cursor().executemany(
                        self._insert("quarantine", QUARANTINE_COLS),
                        self._rows(quarantine[QUARANTINE_COLS]),
                    )
        except errors.UniqueViolation as exc:
            if run is None:
                raise
            raise DuplicateIngest(run["file_hash"]) from exc
        if any(not frame.empty for frame in frames.values()):
            self.hydrate_snapshot()

    # -- read-only SQL snapshot -------------------------------------------------
    def hydrate_snapshot(self) -> None:
        """Copy this tenant's rows into the DuckDB snapshot that ``run_sql`` reads."""
        if self.snapshot is None:
            return
        frames = {name: self.query(f"SELECT * FROM {name}") for name in _SNAPSHOT_TABLES}
        self.snapshot.replace_tables({n: f for n, f in frames.items() if len(f)})

    def data_revision(self) -> str:
        """Latest ingest and published run. A change also refreshes the snapshot."""
        found = self.query(
            "SELECT coalesce((SELECT run_id FROM ingest_runs WHERE status = 'succeeded' "
            "ORDER BY finished_at DESC LIMIT 1), '') || '|' || "
            "coalesce((SELECT run_id FROM fact_forecast LIMIT 1), '') AS revision"
        )
        revision = str(found.revision.iloc[0])
        if revision != self._snapshot_revision:
            self.hydrate_snapshot()
            self._snapshot_revision = revision
        return revision

    def close(self) -> None:
        release_pool(self._pool)
        if self.snapshot is not None:
            self.snapshot.close()
