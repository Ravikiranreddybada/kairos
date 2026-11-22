"""Real-data ingestion (P0-16): connectors, contracts, quarantine, idempotency. Offline, DuckDB only."""

from __future__ import annotations

import io
import json
import shutil
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pandas as pd
import pytest

from kairos.cli import main
from kairos.config import Settings
from kairos.data.contracts import SchemaDrift, check_columns, split_rows, validate_sales
from kairos.data.warehouse import Warehouse
from kairos.ingest.base import Connector, IngestError, RawFile
from kairos.ingest.csv_connector import CsvConnector
from kairos.ingest.pipeline import build_connector, ingest
from kairos.ingest.s3_connector import S3Connector

FIX = Path(__file__).resolve().parents[1] / "fixtures"
GOOD = FIX / "sales_good.csv"
BAD = FIX / "sales_bad.csv"


@pytest.fixture()
def wh(tmp_path: Path) -> Any:
    w = Warehouse(tmp_path / "w.duckdb")
    yield w
    w.close()


def _count(wh: Warehouse, table: str) -> int:
    return int(wh.query(f"SELECT COUNT(*) n FROM {table}").n[0])


# ------------------------------------------------------------------ good file
def test_good_file_loads_all_rows_and_records_the_run(wh: Warehouse) -> None:
    (r,) = ingest(wh, CsvConnector(), str(GOOD))
    assert r.status == "loaded"
    assert (r.rows_read, r.rows_loaded, r.rows_quarantined) == (12, 12, 0)
    assert _count(wh, "fact_sales") == 12
    runs = wh.query("SELECT * FROM ingest_runs")
    assert len(runs) == 1
    row = runs.iloc[0]
    assert row.run_id == r.run_id and row.status == "loaded" and row.file_hash == r.file_hash
    assert row.rows_loaded == 12 and row.table_name == "fact_sales" and row.connector == "csv"
    assert _count(wh, "quarantine") == 0
    # loaded rows are usable by the rest of the platform
    s = wh.sales("S01", "SKU001")
    assert list(s.units_sold) == [5, 7, 6]
    assert pd.api.types.is_datetime64_any_dtype(s["date"])


def test_good_file_passes_the_existing_sales_contract(wh: Warehouse) -> None:
    (r,) = ingest(wh, CsvConnector(), str(GOOD))
    assert r.quality is not None and "checks" in r.quality
    assert validate_sales(wh.sales()).checks  # validate_sales behaviour is unchanged


# ------------------------------------------------------------------ bad rows
def test_bad_rows_are_quarantined_with_reasons_and_good_rows_load(wh: Warehouse) -> None:
    (r,) = ingest(wh, CsvConnector(), str(BAD))
    assert r.status == "loaded"
    assert (r.rows_read, r.rows_loaded, r.rows_quarantined) == (15, 8, 7)
    assert r.reasons == {
        "units_negative": 1, "price_nonpositive": 1, "bad_bool:on_promo": 1, "bad_date": 1,
        "null:store_id": 1, "bad_int:units_sold": 1, "duplicate_key": 1,
    }
    assert _count(wh, "fact_sales") == 8
    q = wh.query("SELECT * FROM quarantine ORDER BY source_row")
    assert len(q) == 7
    assert set(q.run_id) == {r.run_id} and set(q.table_name) == {"fact_sales"}
    by_row = dict(zip(q.source_row, q.reason, strict=True))
    assert by_row[3] == "units_negative"
    assert by_row[4] == "price_nonpositive"
    assert by_row[9] == "duplicate_key"  # second occurrence of the key; the first one was loaded
    raw = json.loads(q[q.source_row == 6].raw.iloc[0])
    assert raw["date"] == "not-a-date"  # the original value is kept for the data owner
    # nothing bad reached the served table
    sales = wh.sales()
    assert (sales.units_sold >= 0).all() and (sales.price > 0).all()
    assert not sales.duplicated(["date", "store_id", "sku_id"]).any()


def test_one_row_can_carry_several_reasons(wh: Warehouse) -> None:
    raw = pd.DataFrame({"date": ["2026-01-01"], "store_id": ["S01"], "sku_id": ["SKU001"], "units_sold": ["-1"],
                        "price": ["-2"], "on_promo": ["false"], "stockout": ["false"]})
    good, bad = split_rows("fact_sales", raw)
    assert good.empty
    assert set(bad.reason.iloc[0].split(";")) == {"units_negative", "price_nonpositive"}


def test_first_valid_row_wins_a_duplicate_key() -> None:
    raw = pd.DataFrame({"date": ["2026-01-01"] * 3, "store_id": ["S01"] * 3, "sku_id": ["SKU001"] * 3,
                        "units_sold": ["-5", "4", "9"], "price": ["1"] * 3,
                        "on_promo": ["0"] * 3, "stockout": ["0"] * 3})
    good, bad = split_rows("fact_sales", raw)
    assert list(good.units_sold) == [4]  # row 1 invalid (not the key owner); row 2 owns the key
    assert dict(zip(bad.source_row, bad.reason, strict=True)) == {1: "units_negative", 3: "duplicate_key"}


def test_too_many_bad_rows_rejects_the_whole_file(wh: Warehouse) -> None:
    (r,) = ingest(wh, CsvConnector(), str(BAD), max_quarantine_ratio=0.2)
    assert r.status == "rejected"
    assert r.rows_loaded == 0 and r.rows_quarantined == 7
    assert r.error is not None and "quarantine" in r.error
    assert wh.query("SELECT COUNT(*) n FROM information_schema.tables WHERE table_name = 'fact_sales'").n[0] == 0
    assert _count(wh, "quarantine") == 7  # kept so the owner can inspect them
    assert wh.query("SELECT status FROM ingest_runs").status.tolist() == ["rejected"]


def test_inventory_table_has_its_own_row_rules(wh: Warehouse, tmp_path: Path) -> None:
    f = tmp_path / "inv.csv"
    f.write_text("store_id,sku_id,as_of,on_hand_units,on_order_units\n"
                 "S01,SKU001,2026-01-03,10,5\nS01,SKU002,2026-01-03,-4,0\nS02,SKU001,2026-01-03,7,x\n")
    (r,) = ingest(wh, CsvConnector(), str(f), table="fact_inventory", max_quarantine_ratio=0.9)
    assert (r.rows_loaded, r.rows_quarantined) == (1, 2)
    assert r.reasons == {"negative_on_hand": 1, "bad_int:on_order_units": 1}
    assert _count(wh, "fact_inventory") == 1


# ------------------------------------------------------------------ idempotency
def test_rerun_of_the_same_file_does_nothing(wh: Warehouse) -> None:
    (first,) = ingest(wh, CsvConnector(), str(BAD))
    before = (_count(wh, "fact_sales"), _count(wh, "quarantine"), _count(wh, "ingest_runs"))
    (second,) = ingest(wh, CsvConnector(), str(BAD))
    assert second.status == "skipped_duplicate"
    assert second.file_hash == first.file_hash and second.run_id == first.run_id
    assert (_count(wh, "fact_sales"), _count(wh, "quarantine"), _count(wh, "ingest_runs")) == before


def test_same_content_under_another_name_is_still_a_duplicate(wh: Warehouse, tmp_path: Path) -> None:
    ingest(wh, CsvConnector(), str(GOOD))
    copy = tmp_path / "renamed.csv"
    shutil.copy(GOOD, copy)
    (r,) = ingest(wh, CsvConnector(), str(copy))
    assert r.status == "skipped_duplicate"
    assert _count(wh, "fact_sales") == 12


def test_corrected_file_upserts_by_key_without_duplicates(wh: Warehouse, tmp_path: Path) -> None:
    ingest(wh, CsvConnector(), str(GOOD))
    fixed = tmp_path / "fix.csv"
    fixed.write_text("date,store_id,sku_id,units_sold,price,on_promo,stockout\n"
                     "2026-01-01,S01,SKU001,50,9.99,false,false\n"   # existing key: replaced
                     "2026-01-04,S01,SKU001,6,9.99,false,false\n")  # new key: added
    (r,) = ingest(wh, CsvConnector(), str(fixed))
    assert r.status == "loaded" and r.rows_loaded == 2
    assert _count(wh, "fact_sales") == 13
    assert int(wh.query("SELECT units_sold u FROM fact_sales WHERE date = '2026-01-01' AND store_id = 'S01' "
                        "AND sku_id = 'SKU001'").u[0]) == 50


def test_a_rejected_file_can_be_retried_after_it_is_fixed(wh: Warehouse, tmp_path: Path) -> None:
    f = tmp_path / "s.csv"
    f.write_text("date,store_id,sku_id,units_sold,price,on_promo,stockout,extra\n2026-01-01,S01,SKU001,1,1,0,0,z\n")
    assert ingest(wh, CsvConnector(), str(f))[0].status == "rejected"
    f.write_text("date,store_id,sku_id,units_sold,price,on_promo,stockout\n2026-01-01,S01,SKU001,1,1,0,0\n")
    assert ingest(wh, CsvConnector(), str(f))[0].status == "loaded"


# ------------------------------------------------------------------ schema drift
def test_extra_column_is_rejected_with_a_clear_error(wh: Warehouse, tmp_path: Path) -> None:
    f = tmp_path / "drift.csv"
    f.write_text("date,store_id,sku_id,units_sold,price,on_promo,stockout,promo_code\n"
                 "2026-01-01,S01,SKU001,1,1,0,0,X\n")
    (r,) = ingest(wh, CsvConnector(), str(f))
    assert r.status == "rejected" and r.rows_loaded == 0
    assert r.error is not None and "unexpected columns" in r.error and "promo_code" in r.error
    assert wh.query("SELECT COUNT(*) n FROM information_schema.tables WHERE table_name = 'fact_sales'").n[0] == 0
    runs = wh.query("SELECT status, error FROM ingest_runs")
    assert runs.status.tolist() == ["rejected"] and "promo_code" in runs.error.iloc[0]


def test_missing_column_is_rejected_with_a_clear_error(wh: Warehouse, tmp_path: Path) -> None:
    f = tmp_path / "drift.csv"
    f.write_text("date,store_id,sku_id,units_sold,price,on_promo\n2026-01-01,S01,SKU001,1,1,0\n")
    (r,) = ingest(wh, CsvConnector(), str(f))
    assert r.status == "rejected"
    assert r.error is not None and "missing columns" in r.error and "stockout" in r.error


def test_check_columns_reports_both_directions() -> None:
    with pytest.raises(SchemaDrift, match=r"missing columns.*stockout.*unexpected columns.*zzz"):
        check_columns("fact_sales", ["date", "store_id", "sku_id", "units_sold", "price", "on_promo", "zzz"])
    check_columns("fact_sales", ["stockout", "on_promo", "price", "units_sold", "sku_id", "store_id", "date"])


def test_column_mapping_renames_source_columns(wh: Warehouse, tmp_path: Path) -> None:
    f = tmp_path / "erp.csv"
    f.write_text("day,shop,item,qty,unit_price,promo,oos\n2026-01-01,S01,SKU001,5,9.99,0,0\n")
    mapping = {"day": "date", "shop": "store_id", "item": "sku_id", "qty": "units_sold",
               "unit_price": "price", "promo": "on_promo", "oos": "stockout"}
    (r,) = ingest(wh, CsvConnector(), str(f), mapping=mapping)
    assert r.status == "loaded" and _count(wh, "fact_sales") == 1


def test_empty_file_is_rejected(wh: Warehouse, tmp_path: Path) -> None:
    f = tmp_path / "e.csv"
    f.write_text("date,store_id,sku_id,units_sold,price,on_promo,stockout\n")
    (r,) = ingest(wh, CsvConnector(), str(f))
    assert r.status == "rejected" and r.error is not None and "no rows" in r.error


def test_unknown_table_is_refused(wh: Warehouse) -> None:
    with pytest.raises(IngestError, match="unsupported table"):
        ingest(wh, CsvConnector(), str(GOOD), table="dim_sku")


# ------------------------------------------------------------------ connectors
def test_csv_connector_reads_a_directory_in_name_order(tmp_path: Path) -> None:
    (tmp_path / "b.csv").write_text("x\n")
    (tmp_path / "a.csv").write_text("y\n")
    (tmp_path / "notes.txt").write_text("ignore me")
    files = list(CsvConnector().fetch(str(tmp_path)))
    assert [f.name for f in files] == ["a.csv", "b.csv"]


def test_csv_connector_missing_path_is_a_clear_error(tmp_path: Path) -> None:
    with pytest.raises(IngestError, match="not found"):
        list(CsvConnector().fetch(str(tmp_path / "nope.csv")))


class _FakeS3:
    def __init__(self, objects: dict[str, bytes]) -> None:
        self.objects = objects

    def get_paginator(self, name: str) -> Any:
        assert name == "list_objects_v2"
        objs = self.objects

        class P:
            def paginate(self, Bucket: str, Prefix: str) -> Any:
                yield {"Contents": [{"Key": k} for k in sorted(objs) if k.startswith(Prefix)]}

        return P()

    def get_object(self, Bucket: str, Key: str) -> Any:
        return {"Body": io.BytesIO(self.objects[Key])}


def test_s3_connector_reads_a_prefix_and_ingests(wh: Warehouse) -> None:
    objs = {"in/2026/sales_good.csv": GOOD.read_bytes(), "in/2026/readme.md": b"skip",
            "other/x.csv": b"nope"}
    conn = S3Connector(_FakeS3(objs), bucket="b")
    assert [f.name for f in conn.fetch("in/2026/")] == ["in/2026/sales_good.csv"]
    (r,) = ingest(wh, conn, "in/2026/")
    assert r.status == "loaded" and r.rows_loaded == 12
    assert wh.query("SELECT connector, source FROM ingest_runs").iloc[0].tolist() == ["s3", "in/2026/"]


def test_s3_connector_uses_credentials_from_settings_only(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    def client(service: str, **kw: Any) -> object:
        seen.update(kw, service=service)
        return _FakeS3({})

    monkeypatch.setitem(sys.modules, "boto3", SimpleNamespace(client=client))
    s = Settings(env="dev", s3_bucket="bkt", s3_access_key="AK", s3_secret_key="SK",
                 s3_endpoint_url="http://minio:9000", s3_region="eu-west-1")
    conn = build_connector("s3", s)
    assert isinstance(conn, S3Connector) and conn.bucket == "bkt"
    assert seen["aws_access_key_id"] == "AK" and seen["aws_secret_access_key"] == "SK"
    assert seen["endpoint_url"] == "http://minio:9000" and seen["region_name"] == "eu-west-1"


def test_s3_connector_without_bucket_is_a_clear_error() -> None:
    with pytest.raises(IngestError, match="bucket"):
        build_connector("s3", Settings(env="dev"))


def test_parquet_without_pyarrow_is_a_clear_error(wh: Warehouse, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setitem(sys.modules, "pyarrow", None)
    monkeypatch.setitem(sys.modules, "fastparquet", None)

    class One:
        name = "s3"

        def fetch(self, source: str) -> Any:
            yield RawFile("a.parquet", b"PAR1")

    (r,) = ingest(wh, One(), "x")
    assert r.status == "rejected" and r.error is not None and "parquet" in r.error.lower()


def test_connectors_satisfy_the_protocol() -> None:
    c: Connector = CsvConnector()
    assert c.name == "csv"
    assert S3Connector(_FakeS3({}), bucket="b").name == "s3"


def test_unknown_connector_name_is_refused() -> None:
    with pytest.raises(IngestError, match="unknown connector"):
        build_connector("sap", Settings(env="dev"))


# ------------------------------------------------------------------ warehouse writer
def test_load_frames_only_writes_allowed_tables(wh: Warehouse) -> None:
    with pytest.raises(ValueError, match="not writable"):
        wh.load_frames({"dim_sku": pd.DataFrame({"sku_id": ["x"]})})
    with pytest.raises(ValueError, match="not writable"):
        wh.load_frames({"fact_forecast": pd.DataFrame({"a": [1]})})


def test_synthetic_load_path_still_works(tmp_path: Path) -> None:
    from kairos.data.synthetic import generate

    w = Warehouse(tmp_path / "s.duckdb")
    try:
        w.load(generate(n_stores=1, n_skus=2, days=120, seed=1))
        assert _count(w, "fact_sales") > 0
    finally:
        w.close()


# ------------------------------------------------------------------ CLI
def test_cli_ingest_prints_json_and_exit_codes(monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
                                               capsys: pytest.CaptureFixture[str]) -> None:
    s = Settings(env="dev", data_dir=tmp_path)
    monkeypatch.setattr("kairos.cli.get_settings", lambda: s)
    assert main(["ingest", "csv", str(GOOD)]) == 0
    out = json.loads(capsys.readouterr().out)
    assert out[0]["status"] == "loaded" and out[0]["rows_loaded"] == 12
    assert main(["ingest", "csv", str(GOOD)]) == 0  # duplicate is not a failure
    assert json.loads(capsys.readouterr().out)[0]["status"] == "skipped_duplicate"
    drift = tmp_path / "d.csv"
    drift.write_text("a,b\n1,2\n")
    assert main(["ingest", "csv", str(drift)]) == 1  # rejected -> exit 1
    assert json.loads(capsys.readouterr().out)[0]["status"] == "rejected"


def test_cli_ingest_map_option(monkeypatch: pytest.MonkeyPatch, tmp_path: Path,
                               capsys: pytest.CaptureFixture[str]) -> None:
    s = Settings(env="dev", data_dir=tmp_path)
    monkeypatch.setattr("kairos.cli.get_settings", lambda: s)
    f = tmp_path / "erp.csv"
    f.write_text("day,shop,item,qty,unit_price,promo,oos\n2026-01-01,S01,SKU001,5,9.99,0,0\n")
    cols = "day=date shop=store_id item=sku_id qty=units_sold unit_price=price promo=on_promo oos=stockout"
    assert main(["ingest", "csv", str(f), "--map", *cols.split()]) == 0
    assert json.loads(capsys.readouterr().out)[0]["rows_loaded"] == 1


def test_cli_ingest_reports_a_missing_path_without_a_traceback(
        monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    s = Settings(env="dev", data_dir=tmp_path)
    monkeypatch.setattr("kairos.cli.get_settings", lambda: s)
    assert main(["ingest", "csv", str(tmp_path / "missing.csv")]) == 1
    assert "not found" in capsys.readouterr().err
