"""Postgres serving warehouse (ADR-0024). Opt-in: ``KAIROS_WAREHOUSE_BACKEND=postgres``.

Reads use a connection pool (no global lock). The only writers are the train job
(``publish_forecasts``) and ``load`` (seed). The text-to-SQL tool never connects here:
after each write a read-only DuckDB snapshot is exported and the SQL tool uses that.
"""

from __future__ import annotations

import os
import re
import tempfile
from pathlib import Path
from typing import Any

import pandas as pd
import psycopg
from psycopg import errors as pg_errors
from psycopg_pool import ConnectionPool

from kairos.data.protocol import (
    FORECAST_COLS,
    HIERARCHY_COLS,
    INGEST_UPSERT_KEYS,
    check_ingest_tables,
)
from kairos.data.synthetic import SyntheticDataset
from kairos.data.warehouse import TABLES, QueryTimeout, Warehouse

SNAPSHOT_TABLES = (*TABLES, "fact_forecast", "fact_forecast_hierarchy")
_LOAD_ORDER = ("dim_supplier", "dim_store", "dim_sku", "fact_sales", "fact_inventory")
_DROP_ORDER = ("fact_inventory", "fact_sales", "dim_sku", "dim_store", "dim_supplier")
_QMARK = re.compile(r"'[^']*'|\?|%")


def _to_pg_sql(sql: str) -> str:
    """DuckDB-style `?` placeholders -> psycopg `%s`; literal `%` is escaped."""
    return _QMARK.sub(lambda m: "%s" if m.group() == "?" else "%%" if m.group() == "%"
                      else m.group().replace("%", "%%"), sql)


def _dsn(url: str) -> str:
    return url.replace("postgresql+psycopg://", "postgresql://", 1)


def _rows(df: pd.DataFrame) -> list[tuple[Any, ...]]:
    frame = df.copy()
    for col in frame.columns:
        if pd.api.types.is_datetime64_any_dtype(frame[col]):
            frame[col] = frame[col].dt.date
    obj = frame.astype(object).where(frame.notna(), None)
    return [tuple(r) for r in obj.itertuples(index=False, name=None)]


def _copy(cur: psycopg.Cursor[Any], table: str, df: pd.DataFrame) -> None:
    cols = ", ".join(df.columns)
    with cur.copy(f"COPY {table} ({cols}) FROM STDIN") as cp:
        for row in _rows(df):
            cp.write_row(row)


class PgWarehouse:
    def __init__(self, dsn: str, snapshot_path: Path | str | None = None,
                 min_size: int = 1, max_size: int = 8) -> None:
        self._pool = ConnectionPool(_dsn(dsn), min_size=min_size, max_size=max_size, open=True)
        self._pool.wait(timeout=30)
        self.snapshot_path = Path(snapshot_path) if snapshot_path else None

    # ------------------------------------------------------------------ reads
    def query(self, sql: str, params: list[object] | None = None,
              timeout_s: float | None = None) -> pd.DataFrame:
        try:
            with self._pool.connection() as con, con.cursor() as cur:
                if timeout_s is not None:
                    cur.execute("SELECT set_config('statement_timeout', %s, true)",
                                (str(int(timeout_s * 1000)),))
                cur.execute(_to_pg_sql(sql), params or None)
                cols = [d.name for d in cur.description or []]
                df = pd.DataFrame(cur.fetchall(), columns=cols)
        except pg_errors.QueryCanceled as e:
            raise QueryTimeout(f"query exceeded {timeout_s:g}s and was stopped") from e
        for c in df.columns:
            if df[c].dtype == object and len(df) and hasattr(df[c].iloc[0], "isoformat") \
                    and not hasattr(df[c].iloc[0], "hour"):
                df[c] = pd.to_datetime(df[c])
        return df

    def sales(self, store_id: str | None = None, sku_id: str | None = None) -> pd.DataFrame:
        where: list[str] = []
        params: list[object] = []
        if store_id:
            where.append("store_id = ?")
            params.append(store_id)
        if sku_id:
            where.append("sku_id = ?")
            params.append(sku_id)
        clause = f"WHERE {' AND '.join(where)}" if where else ""
        df = self.query(f"SELECT * FROM fact_sales {clause} ORDER BY store_id, sku_id, date", params)
        df["date"] = pd.to_datetime(df["date"])
        return df

    def table(self, name: str) -> pd.DataFrame:
        if name not in TABLES:
            raise ValueError(f"unknown table {name}")
        return self.query(f"SELECT * FROM {name}")

    # ----------------------------------------------------------------- writes
    def load(self, ds: SyntheticDataset) -> None:
        frames = {"dim_store": ds.stores, "dim_sku": ds.skus, "dim_supplier": ds.suppliers,
                  "fact_sales": ds.sales, "fact_inventory": ds.inventory}
        with self._pool.connection() as con, con.cursor() as cur:  # one transaction
            for name in _DROP_ORDER:
                cur.execute(f"DELETE FROM {name}")
            for name in _LOAD_ORDER:
                _copy(cur, name, frames[name])
        self.export_snapshot()

    def load_frames(self, frames: dict[str, pd.DataFrame]) -> None:
        """Ingestion writer (P0-16): upsert fact tables by key, append log tables, one transaction."""
        check_ingest_tables(frames)
        with self._pool.connection() as con, con.cursor() as cur:
            for name, df in frames.items():
                keys = INGEST_UPSERT_KEYS.get(name)
                if not keys:
                    _copy(cur, name, df)
                    continue
                cols = ", ".join(df.columns)
                cur.execute(f"CREATE TEMP TABLE _stage ON COMMIT DROP AS SELECT {cols} FROM {name} WITH NO DATA")
                _copy(cur, "_stage", df)
                on = " AND ".join(f"{name}.{k} = _stage.{k}" for k in keys)
                cur.execute(f"DELETE FROM {name} USING _stage WHERE {on}")
                cur.execute(f"INSERT INTO {name} ({cols}) SELECT {cols} FROM _stage")
                cur.execute("DROP TABLE _stage")
        if any(n in INGEST_UPSERT_KEYS for n in frames):
            self.export_snapshot()

    def publish_forecasts(self, bottom: pd.DataFrame, coherent: pd.DataFrame) -> None:
        """One transaction: readers (READ COMMITTED) see the old rows or the new rows."""
        with self._pool.connection() as con, con.cursor() as cur:
            cur.execute("DELETE FROM fact_forecast")
            cur.execute("DELETE FROM fact_forecast_hierarchy")
            _copy(cur, "fact_forecast", bottom[FORECAST_COLS])
            _copy(cur, "fact_forecast_hierarchy", coherent[HIERARCHY_COLS])
        self.export_snapshot()

    def export_snapshot(self) -> None:
        """Rewrite the read-only DuckDB file the text-to-SQL tool uses (atomic rename)."""
        if self.snapshot_path is None:
            return
        self.snapshot_path.parent.mkdir(parents=True, exist_ok=True)
        fd, tmp = tempfile.mkstemp(suffix=".duckdb", dir=self.snapshot_path.parent)
        os.close(fd)
        os.unlink(tmp)
        snap = Warehouse(tmp)
        try:
            snap.replace_tables({t: self.query(f"SELECT * FROM {t}") for t in SNAPSHOT_TABLES})
        finally:
            snap.close()
        os.replace(tmp, self.snapshot_path)

    def close(self) -> None:
        self._pool.close()
