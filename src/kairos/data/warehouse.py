"""DuckDB analytical store.

DuckDB gives us columnar, vectorised SQL in-process with zero ops. The
``Warehouse`` interface is the seam: production swaps it for Postgres /
Snowflake / BigQuery without touching callers (ADR-0003).

Hardening (the engine is reached by LLM-written SQL, see ``agent/sql_guard``):
external access is off and locked, so even a query that slips past the guard
cannot read files, attach databases or load extensions; ``query`` accepts a
timeout that interrupts runaway statements.
"""

from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd
import sqlglot
from sqlglot import exp

from kairos.data.contracts import TABLE_KEYS
from kairos.data.synthetic import SyntheticDataset
from kairos.infra.retry import retry

# pandas DataFrames passed to ``cursor.register`` still work with this config.
SANDBOX_CONFIG: dict[str, str | bool | int | float | list[str]] = {
    "enable_external_access": False,
    "lock_configuration": True,
}


class QueryTimeout(RuntimeError):
    """A query exceeded its time budget and was interrupted."""


class DuplicateIngest(RuntimeError):
    """This file content was already loaded successfully into this table."""


TABLES = ("dim_store", "dim_sku", "dim_supplier", "fact_sales", "fact_inventory", "fact_receipts")
FORECAST_COLS = ["date", "store_id", "sku_id", "yhat", "lo", "hi", "model", "run_id"]
HIERARCHY_COLS = ["date", "node", "yhat", "run_id"]
INGEST_RUN_COLS = (
    "run_id", "connector", "source", "table_name", "file_hash", "status", "rows_read",
    "rows_loaded", "rows_quarantined", "started_at", "finished_at", "error",
)
QUARANTINE_COLS = [
    "run_id", "table_name", "source_file", "row_number", "reasons", "payload", "created_at",
]
_INGEST_DDL = (
    """CREATE TABLE IF NOT EXISTS ingest_runs(
        run_id VARCHAR, connector VARCHAR, source VARCHAR, table_name VARCHAR, file_hash VARCHAR,
        status VARCHAR, rows_read BIGINT, rows_loaded BIGINT, rows_quarantined BIGINT,
        started_at DOUBLE, finished_at DOUBLE, error VARCHAR)""",
    """CREATE TABLE IF NOT EXISTS quarantine(
        run_id VARCHAR, table_name VARCHAR, source_file VARCHAR, row_number BIGINT,
        reasons VARCHAR, payload VARCHAR, created_at DOUBLE)""",
)

SCHEMA_DOC = """
dim_store(store_id TEXT PK, region TEXT, size_factor DOUBLE)
dim_sku(sku_id TEXT PK, category TEXT, supplier_id TEXT FK, base_price DOUBLE, unit_cost DOUBLE,
        holding_cost_rate_annual DOUBLE, base_demand DOUBLE, is_intermittent BOOLEAN)
dim_supplier(supplier_id TEXT PK, name TEXT, lead_time_mean_days DOUBLE, lead_time_std_days DOUBLE,
             moq_units INTEGER, on_time_rate DOUBLE)
fact_sales(date DATE, store_id TEXT, sku_id TEXT, units_sold INTEGER, price DOUBLE,
           on_promo BOOLEAN, stockout BOOLEAN)   -- grain: one row per day x store x sku
fact_inventory(store_id TEXT, sku_id TEXT, as_of DATE, on_hand_units INTEGER, on_order_units INTEGER)
""".strip()


class Warehouse:
    def __init__(self, path: Path | str = ":memory:", read_only: bool = False) -> None:
        self.path = str(path)
        if self.path != ":memory:":
            Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        self._con = duckdb.connect(self.path, read_only=read_only, config=SANDBOX_CONFIG)
        self._lock = threading.Lock()  # DuckDB connections are not thread-safe

    @contextmanager
    def cursor(self) -> Iterator[duckdb.DuckDBPyConnection]:
        with self._lock:
            cur = self._con.cursor()
            try:
                yield cur
            finally:
                cur.close()

    def load(self, ds: SyntheticDataset) -> None:
        frames = {
            "dim_store": ds.stores,
            "dim_sku": ds.skus,
            "dim_supplier": ds.suppliers,
            "fact_sales": ds.sales,
            "fact_inventory": ds.inventory,
            "fact_receipts": ds.receipts,
        }
        with self.cursor() as cur:
            for name, df in frames.items():
                cur.register("_tmp", df)
                cur.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM _tmp")
                cur.unregister("_tmp")
            cur.execute("CREATE OR REPLACE VIEW v_sales AS SELECT * FROM fact_sales")

    def query(
        self, sql: str, params: list[object] | None = None, timeout_s: float | None = None
    ) -> pd.DataFrame:
        # Retry only a single read-only SELECT, never a mutating statement.
        try:
            parsed = sqlglot.parse(sql, read="duckdb")
            read_only = (
                len(parsed) == 1
                and isinstance(parsed[0], exp.Select)
                and not any(parsed[0].find_all(exp.DML, exp.DDL))
            )
        except sqlglot.errors.ParseError:
            read_only = False

        def operation() -> pd.DataFrame:
            return self._query_once(sql, params, timeout_s)

        if read_only:
            return retry(operation, transient=(duckdb.SerializationException,))
        return operation()

    def _query_once(
        self, sql: str, params: list[object] | None, timeout_s: float | None
    ) -> pd.DataFrame:
        with self.cursor() as cur:
            if timeout_s is None:
                return cur.execute(sql, params or []).df()
            timer = threading.Timer(timeout_s, cur.interrupt)
            timer.start()
            try:
                return cur.execute(sql, params or []).df()
            except duckdb.InterruptException as e:
                raise QueryTimeout(f"query exceeded {timeout_s:g}s and was stopped") from e
            finally:
                timer.cancel()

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
        df = self.query(
            f"SELECT * FROM fact_sales {clause} ORDER BY store_id, sku_id, date", params
        )
        df["date"] = pd.to_datetime(df["date"])
        return df

    def table(self, name: str) -> pd.DataFrame:
        if name not in TABLES:
            raise ValueError(f"unknown table {name}")
        return self.query(f"SELECT * FROM {name}")

    def publish_forecasts(self, bottom: pd.DataFrame, coherent: pd.DataFrame) -> None:
        """Replace both served forecast tables in one transaction."""
        with self.cursor() as cur:
            cur.register("_fc", bottom[FORECAST_COLS])
            cur.register("_node", coherent[HIERARCHY_COLS])
            try:
                cur.execute("BEGIN TRANSACTION")
                # Retain the previous served view before replacement.  This is
                # intentionally adjacent to the sole forecast writer.
                cur.execute("CREATE TABLE IF NOT EXISTS fact_forecast_history AS SELECT *, CAST(NULL AS DOUBLE) made_at FROM _fc WHERE FALSE")
                existing = cur.execute("SELECT COUNT(*) FROM information_schema.tables WHERE table_name = 'fact_forecast'").fetchone()
                if existing and existing[0]:
                    cur.execute("INSERT INTO fact_forecast_history SELECT *, epoch(current_timestamp) AS made_at FROM fact_forecast")
                cur.execute("CREATE OR REPLACE TABLE fact_forecast AS SELECT * FROM _fc")
                cur.execute(
                    "CREATE OR REPLACE TABLE fact_forecast_hierarchy AS SELECT * FROM _node"
                )
                cur.execute("COMMIT")
            except Exception:
                cur.execute("ROLLBACK")
                raise
            finally:
                cur.unregister("_fc")
                cur.unregister("_node")

    # -- ingestion (ADR-0030) --------------------------------------------------
    def has_table(self, name: str) -> bool:
        found = self.query(
            "SELECT COUNT(*) AS n FROM information_schema.tables WHERE table_name = ?", [name]
        )
        return bool(found.n.iloc[0])

    def distinct(self, table: str, column: str) -> set[str]:
        if table not in TABLES or column not in TABLE_KEYS[table]:
            raise ValueError(f"unknown key column {table}.{column}")
        if not self.has_table(table):
            return set()
        return set(self.query(f"SELECT DISTINCT {column} AS v FROM {table}").v.astype(str))

    def ingest_run_exists(self, table: str, file_hash: str) -> bool:
        if not self.has_table("ingest_runs"):
            return False
        found = self.query(
            "SELECT COUNT(*) AS n FROM ingest_runs "
            "WHERE table_name = ? AND file_hash = ? AND status = 'succeeded'",
            [table, file_hash],
        )
        return bool(found.n.iloc[0])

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
        with self.cursor() as cur:
            cur.execute("BEGIN TRANSACTION")
            try:
                for statement in _INGEST_DDL:
                    cur.execute(statement)
                if run is not None and run["status"] == "succeeded":
                    previous = [run["table_name"], run["file_hash"]]
                    where = "table_name = ? AND file_hash = ? AND status = 'succeeded'"
                    if supersede:
                        cur.execute(
                            f"UPDATE ingest_runs SET status = 'superseded' WHERE {where}", previous
                        )
                    elif cur.execute(
                        f"SELECT 1 FROM ingest_runs WHERE {where}", previous
                    ).fetchone():
                        raise DuplicateIngest(run["file_hash"])
                for name, frame in frames.items():
                    if frame.empty:
                        continue
                    cur.register("_incoming", frame)
                    cur.execute(
                        f"CREATE TABLE IF NOT EXISTS {name} AS SELECT * FROM _incoming LIMIT 0"
                    )
                    match = " AND ".join(f"{name}.{k} = _incoming.{k}" for k in TABLE_KEYS[name])
                    cur.execute(f"DELETE FROM {name} USING _incoming WHERE {match}")
                    cur.execute(f"INSERT INTO {name} BY NAME SELECT * FROM _incoming")
                    cur.unregister("_incoming")
                if run is not None:
                    cur.execute(
                        f"INSERT INTO ingest_runs({', '.join(INGEST_RUN_COLS)}) "
                        f"VALUES ({', '.join('?' for _ in INGEST_RUN_COLS)})",
                        [run.get(column) for column in INGEST_RUN_COLS],
                    )
                if quarantine is not None and not quarantine.empty:
                    cur.register("_rejects", quarantine[QUARANTINE_COLS])
                    cur.execute("INSERT INTO quarantine BY NAME SELECT * FROM _rejects")
                    cur.unregister("_rejects")
                if cur.execute(
                    "SELECT 1 FROM information_schema.tables WHERE table_name = 'fact_sales'"
                ).fetchone():
                    cur.execute("CREATE OR REPLACE VIEW v_sales AS SELECT * FROM fact_sales")
                cur.execute("COMMIT")
            except Exception:
                cur.execute("ROLLBACK")
                raise

    def replace_tables(self, frames: dict[str, pd.DataFrame]) -> None:
        """Mirror whole tables from the primary store (the read-only SQL snapshot)."""
        allowed = {*TABLES, "fact_forecast", "fact_forecast_hierarchy"}
        unknown = sorted(set(frames) - allowed)
        if unknown:
            raise ValueError(f"unknown tables {unknown}")
        with self.cursor() as cur:
            cur.execute("BEGIN TRANSACTION")
            try:
                for name, frame in frames.items():
                    cur.register("_tmp", frame)
                    cur.execute(f"CREATE OR REPLACE TABLE {name} AS SELECT * FROM _tmp")
                    cur.unregister("_tmp")
                if "fact_sales" in frames:
                    cur.execute("CREATE OR REPLACE VIEW v_sales AS SELECT * FROM fact_sales")
                cur.execute("COMMIT")
            except Exception:
                cur.execute("ROLLBACK")
                raise

    def data_revision(self) -> str:
        """Changes when ingested data changes; cached answers are keyed on it."""
        if not self.has_table("ingest_runs"):
            return ""
        found = self.query(
            "SELECT run_id FROM ingest_runs WHERE status = 'succeeded' "
            "ORDER BY finished_at DESC LIMIT 1"
        )
        return "" if found.empty else str(found.run_id.iloc[0])

    def close(self) -> None:
        self._con.close()
