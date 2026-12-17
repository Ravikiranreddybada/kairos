"""``kairos`` command line.

kairos seed                 generate + load synthetic data
kairos train [--no-promote] backtest, select, calibrate, register, promote
kairos ask "question"       one copilot turn (prints JSON)
kairos eval [--gate]        run the golden-set eval; --gate exits 1 on regression
kairos serve                start the REST API
kairos mcp                  start the MCP server on stdio
kairos rollback             restore the previous champion
kairos health               model drift / staleness report (JSON)
kairos stress S01 SKU002 [--delay 7] [--shock 30]   Monte-Carlo supply-risk stress test
kairos ingest csv|s3 PATH [--table T] [--mapping FILE] [--force]   load real data, quarantine bad rows
kairos ledger-verify        verify every tenant's audit chain; exits 1 on a broken chain
kairos backup --out DIR     copy local warehouse, ledger, memory and models with a sha256 manifest
kairos restore DIR          restore a backup into an empty KAIROS_DATA_DIR
kairos doctor               check the configuration; exits 1 on any failure
kairos keys ...             manage database API keys
kairos index-docs           load the bundled RAG corpus into pgvector
kairos lineage RUN_ID       print immutable model lineage

``kairos --tenant acme <command>`` acts for another tenant (default: KAIROS_TENANT_ID).
"""

from __future__ import annotations

import argparse
import json
import sys
from dataclasses import asdict
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any, cast

from kairos.config import Settings, get_settings
from kairos.observability import configure_logging
from kairos.tenancy import InvalidTenant

QUIET = ("ask", "mcp", "eval", "health", "stress", "doctor", "ledger-verify", "ingest")


def _doctor() -> int:
    from kairos.ops.doctor import doctor

    code, checks = doctor()
    for check in checks:
        print(f"{check.status.upper():4}  {check.name}: {check.detail}")
    return code


def _drift_check(settings: Settings) -> dict[str, Any]:
    from kairos.bootstrap import build_registry, build_warehouse
    from kairos.data.warehouse import Warehouse
    from kairos.forecasting import drift
    from kairos.forecasting.accuracy import refresh
    from kairos.forecasting.pipeline import train
    from kairos.forecasting.service import ForecastService

    wh = build_warehouse(settings)
    registry = build_registry(settings)
    health = ForecastService(cast("Warehouse", wh), settings, registry=registry).model_health()
    reasons = drift.breaches(health, drift.ks_drift_share(wh.sales()), refresh(wh), settings)
    return drift.check(
        registry.store, settings, reasons, lambda: train(wh, settings, registry=registry)
    )


def _ingest(args: argparse.Namespace, settings: Settings) -> int:
    from kairos.bootstrap import build_warehouse
    from kairos.ingest.base import Connector, IngestError
    from kairos.ingest.csv_connector import CsvConnector
    from kairos.ingest.pipeline import ingest
    from kairos.ingest.s3_connector import S3Connector

    try:
        mapping = json.loads(Path(args.mapping).read_text()) if args.mapping else None
        connector: Connector = (
            CsvConnector(args.path)
            if args.connector == "csv"
            else S3Connector(args.path, settings)
        )
        results = ingest(
            build_warehouse(settings),
            connector,
            mapping=mapping,
            table=args.table,
            force=args.force,
            max_file_bytes=settings.ingest_max_file_bytes,
        )
    except (IngestError, OSError, json.JSONDecodeError) as exc:
        print(f"ingest failed: {exc}", file=sys.stderr)
        return 2
    print(json.dumps([asdict(r) for r in results], indent=2))
    return 1 if any(r.status == "rejected" for r in results) else 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="kairos")
    p.add_argument("--tenant", dest="as_tenant", help="act for this tenant")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("seed")
    t = sub.add_parser("train")
    t.add_argument("--no-promote", action="store_true")
    t.add_argument("--as-of", help="record an historical backfill cutoff (YYYY-MM-DD)")
    t.add_argument("--tune", action="store_true", help="search leakage-safe inner CV folds (requires tune extra)")
    t.add_argument("--trials", type=int, default=20, help="Optuna trial budget when --tune is set")
    a = sub.add_parser("ask")
    a.add_argument("question")
    a.add_argument("--session", default="cli")
    e = sub.add_parser("eval")
    e.add_argument("--gate", action="store_true")
    e.add_argument("--require-real", action="store_true", help="require a configured live provider and reject degraded runs")
    e.add_argument("--out", type=Path, help="report path (defaults to the configured data directory)")
    s = sub.add_parser("serve")
    s.add_argument("--host", default="0.0.0.0")
    s.add_argument("--port", type=int, default=8000)
    sub.add_parser("mcp")
    sub.add_parser("rollback")
    sub.add_parser("health")
    sub.add_parser("accuracy-refresh")
    sub.add_parser("drift-check")
    alerts = sub.add_parser("alerts", help="print or email a stockout risk digest")
    alerts.add_argument("store_id")
    alerts.add_argument("--threshold", type=float, default=0.5)
    alerts.add_argument("--send", action="store_true", help="send to configured recipients over SMTP")

    rep = sub.add_parser("reproduce")
    rep.add_argument("run_id")
    rep.add_argument("--tolerance", type=float, default=0.01)
    st = sub.add_parser("stress")
    st.add_argument("store_id")
    st.add_argument("sku_id")
    st.add_argument("--delay", type=float, default=0.0, help="supplier delay in days")
    st.add_argument("--shock", type=float, default=0.0, help="demand shock in percent")
    st.add_argument("--service-level", type=float, default=None)
    ing = sub.add_parser("ingest")
    ing.add_argument("connector", choices=("csv", "s3"))
    ing.add_argument("path", help="file or directory, or s3://bucket/prefix")
    ing.add_argument("--table", help="load every file into this table")
    ing.add_argument("--mapping", help="JSON file: {table: {source_column: canonical_column}}")
    ing.add_argument("--force", action="store_true", help="reload content that was already loaded")
    sub.add_parser("ledger-verify")
    ae = sub.add_parser("audit-export")
    ae.add_argument("--out", required=True)
    ae.add_argument("--from", dest="start")
    ae.add_argument("--to", dest="end")
    bk = sub.add_parser("backup")
    bk.add_argument("--out", required=True)
    rs = sub.add_parser("restore")
    rs.add_argument("source")
    sub.add_parser("doctor")
    sub.add_parser("index-docs")
    lineage = sub.add_parser("lineage")
    lineage.add_argument("run_id")
    keys = sub.add_parser("keys")
    key_sub = keys.add_subparsers(dest="key_cmd", required=True)
    create = key_sub.add_parser("create")
    create.add_argument("--tenant", required=True)
    create.add_argument(
        "--scope", action="append", required=True, choices=("read", "plan", "admin", "approve")
    )
    create.add_argument("--expires-in-hours", type=float)
    revoke = key_sub.add_parser("revoke")
    revoke.add_argument("id")
    rotate = key_sub.add_parser("rotate")
    rotate.add_argument("id")
    rotate.add_argument("--overlap-seconds", type=int, default=0)
    key_sub.add_parser("list")
    args = p.parse_args(argv)

    configure_logging("WARNING" if args.cmd in QUIET else "INFO")
    if args.cmd == "doctor":
        return _doctor()  # before settings load: an invalid configuration is a finding
    settings = base_settings = get_settings()
    if args.as_tenant:
        try:
            settings = base_settings.for_tenant(args.as_tenant)
        except InvalidTenant as exc:
            p.error(str(exc))

    if args.cmd == "seed":
        from kairos.bootstrap import seed

        wh = seed(settings)
        print(
            json.dumps(
                {
                    "seeded": str(settings.warehouse_path),
                    "rows": int(wh.query("SELECT COUNT(*) n FROM fact_sales").n[0]),
                }
            )
        )
    elif args.cmd == "train":
        from kairos.bootstrap import build_registry, build_warehouse
        from kairos.forecasting.pipeline import train

        r = train(
            build_warehouse(settings),
            settings,
            promote=not args.no_promote,
            registry=build_registry(settings),
            tune=args.tune,
            trials=args.trials,
        )
        print(
            json.dumps(
                {
                    "run_id": r.run_id,
                    "promoted": r.promoted,
                    "spec": r.spec,
                    "metrics": r.metrics,
                    "gates": r.gates,
                },
                indent=2,
            )
        )
    elif args.cmd == "accuracy-refresh":
        from kairos.bootstrap import build_warehouse
        from kairos.forecasting.accuracy import refresh
        print(json.dumps({"rows": len(refresh(build_warehouse(settings))) }))
    elif args.cmd == "drift-check":
        print(json.dumps(_drift_check(settings), indent=2))
    elif args.cmd == "reproduce":
        from kairos.bootstrap import build_registry
        from kairos.forecasting.reproduce import reproduce

        report = reproduce(build_registry(settings), settings, args.run_id, args.tolerance)
        print(json.dumps(report, indent=2))
        return 0 if report["matches"] else 1
    elif args.cmd == "ask":
        from kairos.bootstrap import build

        res = build(settings).copilot.ask(args.question, session_id=args.session)
        print(json.dumps(res.to_dict(), indent=2, default=str))
    elif args.cmd == "eval":
        from kairos.bootstrap import build
        from kairos.evals.runner import run

        if args.require_real:
            key = {"anthropic": settings.anthropic_api_key, "gemini": settings.gemini_api_key}.get(settings.llm_provider)
            if not key or settings.llm_daily_budget_usd is None or settings.llm_daily_budget_usd <= 0:
                print("Real eval requires a provider credential and a positive daily spend limit.", file=sys.stderr)
                return 2
        report = run(build(settings, use_cache=False), out_path=args.out or settings.data_dir / "eval_report.json",
                     require_real=args.require_real)
        print(json.dumps(report["summary"], indent=2))
        if (args.gate or args.require_real) and not report["summary"]["gate_passed"]:
            print("EVAL GATE FAILED", file=sys.stderr)
            return 1
    elif args.cmd == "serve":
        import uvicorn

        # h11 so the server itself bounds header bytes; the app enforces body and header limits too.
        uvicorn.run(
            "kairos.api.main:app",
            host=args.host,
            port=args.port,
            log_config=None,
            http="h11",
            h11_max_incomplete_event_size=settings.max_header_bytes,
        )
    elif args.cmd == "mcp":
        from kairos.mcp_server import server

        if args.as_tenant:
            server.use_tenant(args.as_tenant)
        server.mcp.run("stdio")
    elif args.cmd == "alerts":
        import smtplib

        from kairos.bootstrap import build
        from kairos.forecasting.service import NotFound, NotReady
        from kairos.ops.alerts import send_digest, stockout_digest

        if not 0 <= args.threshold <= 1:
            p.error("alert threshold must be between 0 and 1")
        system = build(settings, use_cache=False)
        store = args.store_id.upper()
        try:
            body = stockout_digest(system, store, args.threshold)
            if args.send:
                send_digest(system, f"Kairos stockout digest for {store}", body)
            else:
                print(body)
        except (OSError, ValueError, NotFound, NotReady, smtplib.SMTPException) as exc:
            print(f"Alert delivery failed ({type(exc).__name__}).", file=sys.stderr)
            return 1
    elif args.cmd == "rollback":
        from kairos.bootstrap import build_registry, build_warehouse
        from kairos.forecasting.pipeline import rollback

        try:
            champion = rollback(
                build_warehouse(settings), settings, registry=build_registry(settings)
            )
        except (RuntimeError, FileNotFoundError) as exc:
            print(f"rollback failed: {exc}", file=sys.stderr)
            return 1
        print(json.dumps({"champion": champion}))
    elif args.cmd == "ingest":
        return _ingest(args, settings)
    elif args.cmd == "ledger-verify":
        from kairos.ops.audit import verify_ledgers

        report = verify_ledgers(base_settings, args.as_tenant)
        print(json.dumps(report, indent=2))
        return 0 if report["ok"] else 1
    elif args.cmd == "audit-export":
        from kairos.bootstrap import build_ledger
        from kairos.ops.audit_export import export_audit
        if not settings.audit_export_key:
            print("audit-export needs KAIROS_AUDIT_EXPORT_KEY (or _FILE) to sign with.", file=sys.stderr)
            return 1
        print(json.dumps(export_audit(build_ledger(settings), Path(args.out), settings.audit_export_key,
                                      args.start, args.end), indent=2))
    elif args.cmd in ("backup", "restore"):
        from kairos.ops.backup import BackupError, backup, restore

        try:
            if args.cmd == "backup":
                out = backup(base_settings, Path(args.out))
            else:
                out = restore(Path(args.source), base_settings)
        except BackupError as exc:
            print(f"{args.cmd} failed: {exc}", file=sys.stderr)
            return 1
        print(json.dumps(out, indent=2))
        return 0 if out.get("ok", True) else 1
    elif args.cmd == "keys":
        from kairos.api.keystore import KeyStore

        if not settings.pg_dsn:
            p.error("KAIROS_PG_DSN is required for key management")
        store = KeyStore.postgres(settings.pg_dsn)
        if args.key_cmd == "create":
            expires = (
                datetime.now(UTC) + timedelta(hours=args.expires_in_hours)
                if args.expires_in_hours is not None
                else None
            )
            created = store.create(args.tenant, set(args.scope), expires)
            from kairos.infra.pg import register_tenant

            register_tenant(settings.pg_dsn, created.tenant_id)
            print(json.dumps({**created.__dict__, "scopes": sorted(created.scopes)}))
        elif args.key_cmd == "revoke":
            store.revoke(args.id)
            print(json.dumps({"revoked": args.id}))
        elif args.key_cmd == "rotate":
            created = store.rotate(args.id, args.overlap_seconds)
            print(json.dumps({**created.__dict__, "scopes": sorted(created.scopes)}))
        else:
            print(json.dumps(store.list(), indent=2))
    elif args.cmd == "index-docs":
        if settings.index_backend != "postgres":
            p.error("KAIROS_INDEX_BACKEND=postgres is required for index-docs")
        if not settings.pg_dsn:
            p.error("KAIROS_PG_DSN is required for index-docs")
        from kairos.llm.embeddings import HashingEmbedder
        from kairos.rag.index import CORPUS_DIR, chunk_markdown
        from kairos.rag.pg_index import PgIndex
        chunks = [chunk for file in sorted(CORPUS_DIR.glob("*.md")) for chunk in chunk_markdown(file.stem, file.read_text())]
        print(json.dumps({"chunks": PgIndex(settings.pg_dsn, settings.tenant_id, HashingEmbedder()).load(chunks)}))
    elif args.cmd == "lineage":
        from kairos.bootstrap import build_registry
        manifest = build_registry(settings).load_manifest(args.run_id)
        print(json.dumps({"run_id": args.run_id, "lineage": manifest.get("lineage", {}), "data": manifest.get("data", {})}, indent=2))
    elif args.cmd in ("health", "stress"):
        from kairos.bootstrap import build_registry
        from kairos.data.warehouse import Warehouse
        from kairos.forecasting.service import ForecastService

        svc = ForecastService(
            Warehouse(settings.warehouse_path, read_only=True),
            settings,
            registry=build_registry(settings),
        )
        out = (
            svc.model_health()
            if args.cmd == "health"
            else svc.stress_test(
                args.store_id.upper(),
                args.sku_id.upper(),
                args.service_level,
                args.delay,
                args.shock,
            )
        )
        print(json.dumps(out, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
