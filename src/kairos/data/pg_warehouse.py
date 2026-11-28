"""PostgreSQL serving warehouse with pooled, transactionally consistent access."""

from __future__ import annotations

from collections.abc import Iterable

import pandas as pd
from psycopg import Connection, sql
from psycopg_pool import ConnectionPool

from kairos.data.synthetic import SyntheticDataset
from kairos.data.warehouse import FORECAST_COLS, HIERARCHY_COLS, TABLES, Warehouse


class PgWarehouse:
    def __init__(self, dsn: str, snapshot: Warehouse | None = None) -> None:
        psycopg_dsn = dsn.replace("postgresql+psycopg://", "postgresql://", 1)
        self._pool = ConnectionPool(psycopg_dsn, min_size=1, max_size=12, open=True)
        self.snapshot = snapshot

    @staticmethod
    def _rows(frame: pd.DataFrame) -> Iterable[tuple[object, ...]]:
        normalized = frame.astype(object).where(pd.notna(frame), None)
        return (tuple(row) for row in normalized.itertuples(index=False, name=None))

    def _replace(self, name: str, frame: pd.DataFrame, connection: Connection[object]) -> None:
        columns = list(frame.columns)
        statement = sql.SQL("INSERT INTO {} ({}) VALUES ({})").format(
            sql.Identifier(name),
            sql.SQL(", ").join(map(sql.Identifier, columns)),
            sql.SQL(", ").join(sql.Placeholder() for _ in columns),
        )
        cursor = connection.cursor()
        cursor.execute(sql.SQL("DELETE FROM {}").format(sql.Identifier(name)))
        if len(frame):
            cursor.executemany(statement, self._rows(frame))

    def load(self, ds: SyntheticDataset) -> None:
        frames = {
            "dim_store": ds.stores,
            "dim_sku": ds.skus,
            "dim_supplier": ds.suppliers,
            "fact_sales": ds.sales,
            "fact_inventory": ds.inventory,
        }
        with self._pool.connection() as connection, connection.transaction():
            for name, frame in frames.items():
                self._replace(name, frame, connection)
        if self.snapshot is not None:
            self.snapshot.load(ds)

    def query(
        self, query: str, params: list[object] | None = None, timeout_s: float | None = None
    ) -> pd.DataFrame:
        postgres_query = query.replace("?", "%s")
        with self._pool.connection() as connection, connection.cursor() as cursor:
            if timeout_s is not None:
                cursor.execute("SET LOCAL statement_timeout = %s", (int(timeout_s * 1000),))
            cursor.execute(postgres_query, params or [])
            rows = cursor.fetchall()
            columns = [column.name for column in cursor.description or ()]
        return pd.DataFrame(rows, columns=columns)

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
        with self._pool.connection() as connection, connection.cursor() as cursor:
            cursor.execute(sql.SQL("SELECT * FROM {}").format(sql.Identifier(name)))
            return pd.DataFrame(
                cursor.fetchall(), columns=[column.name for column in cursor.description or ()]
            )

    def publish_forecasts(self, bottom: pd.DataFrame, coherent: pd.DataFrame) -> None:
        with self._pool.connection() as connection, connection.transaction():
            self._replace("fact_forecast", bottom[FORECAST_COLS], connection)
            self._replace("fact_forecast_hierarchy", coherent[HIERARCHY_COLS], connection)
        if self.snapshot is not None:
            self.snapshot.publish_forecasts(bottom, coherent)

    def close(self) -> None:
        self._pool.close()
        if self.snapshot is not None:
            self.snapshot.close()
