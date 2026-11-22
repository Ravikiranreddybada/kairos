"""``kairos`` command line.

    kairos seed                 generate + load synthetic data
    kairos train [--no-promote] backtest, select, calibrate, register, promote
    kairos ask "question"       one copilot turn (prints JSON)
    kairos eval [--gate]        run the golden-set eval; --gate exits 1 on regression
    kairos serve                start the REST API
    kairos mcp                  start the MCP server on stdio
    kairos rollback             restore the previous champion
    kairos ledger-verify        check the audit hash chain; exits 1 if broken
    kairos keys create|list|revoke|rotate   manage hashed API keys (secret shown once, never listed)
    kairos ingest csv|s3 <path|prefix> [--table fact_sales|fact_inventory] [--map src=canonical ...]
                                real data in; bad rows go to `quarantine`; exits 1 if a file is rejected
    kairos doctor [--json]      pass/fail list of production hardening checks (TLS, SSE, keys); exits 1 on any FAIL
    kairos health               model drift / staleness report (JSON)
    kairos stress S01 SKU002 [--delay 7] [--shock 30]   Monte-Carlo supply-risk stress test
"""

from __future__ import annotations

import argparse
import json
import sys

from kairos.api.keystore import KeyRecord
from kairos.config import TLS_SSLMODES, Settings, dsn_sslmode, get_settings
from kairos.observability import configure_logging


def _keys(args: argparse.Namespace, settings: Settings) -> int:
    """`kairos keys ...`. Only create/rotate print a secret, once, on stdout. `list` has no secrets or hashes."""
    from kairos.api.keystore import build_keystore

    if settings.keystore_backend == "memory":
        print("keys need a persistent store: set KAIROS_KEYSTORE_BACKEND=postgres and KAIROS_PG_DSN",
              file=sys.stderr)
        return 2
    store = build_keystore(settings)

    def show(rec: KeyRecord) -> dict[str, object]:
        return {"id": rec.id, "prefix": rec.prefix, "scopes": sorted(rec.scopes), "tenant_id": rec.tenant_id,
                "subject": rec.subject, "created_at": rec.created_at, "expires_at": rec.expires_at,
                "revoked_at": rec.revoked_at, "last_used_at": rec.last_used_at}

    try:
        if args.keys_cmd == "create":
            rec, secret = store.create(scopes=set(args.scope), subject=args.subject, tenant_id=args.tenant,
                                       ttl_days=args.ttl_days)
            print(json.dumps({**show(rec), "secret": secret, "note": "store it now; it cannot be shown again"},
                             default=str, indent=2))
        elif args.keys_cmd == "list":
            print(json.dumps([show(r) for r in store.list()], default=str, indent=2))
        elif args.keys_cmd == "revoke":
            ok = store.revoke(args.key_id)
            print(json.dumps({"revoked": ok, "id": args.key_id}))
            return 0 if ok else 1
        elif args.keys_cmd == "rotate":
            rec, secret = store.rotate(args.key_id, args.overlap_days)
            print(json.dumps({**show(rec), "secret": secret, "replaces": args.key_id,
                              "old_key_valid_for_days": args.overlap_days}, default=str, indent=2))
    except (KeyError, ValueError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    return 0


def doctor_checks(settings: Settings) -> list[tuple[str, bool, str]]:
    """Offline hardening checks: (name, passed, detail). Details never contain secrets or DSNs."""
    checks: list[tuple[str, bool, str]] = []
    if settings.pg_dsn:
        mode = dsn_sslmode(settings.pg_dsn)
        checks.append(("db_tls", mode in TLS_SSLMODES, f"sslmode={mode or 'unset'}; need one of {sorted(TLS_SSLMODES)}"))
    else:
        checks.append(("db_tls", True, "no Postgres DSN (embedded stores)"))
    if settings.artifact_backend == "s3":
        checks.append(("artifact_sse", settings.s3_sse is not None,
                       f"s3_sse={settings.s3_sse or 'unset'}; need aws:kms or AES256"))
    else:
        checks.append(("artifact_sse", True, "local artifact store (use an encrypted volume)"))
    dev = {"dev-key", "dev-admin-key", "dev-approver-key"}
    used = sorted(dev & {*settings.api_keys, *settings.admin_api_keys, *settings.approver_api_keys})
    checks.append(("dev_keys", not used, f"dev keys in use: {used}" if used else "no dev keys"))
    checks.append(("cors", "*" not in settings.cors_origins, "wildcard origin" if "*" in settings.cors_origins
                   else "no wildcard origin"))
    return checks


def _ingest(args: argparse.Namespace, settings: Settings) -> int:
    """`kairos ingest`. JSON list of per-file results on stdout; exit 1 if any file was rejected or on error."""
    from kairos.bootstrap import open_warehouse
    from kairos.ingest.base import IngestError
    from kairos.ingest.pipeline import build_connector, ingest

    mapping: dict[str, str] = {}
    for item in args.map:
        src, sep, dst = item.partition("=")
        if not sep or not src or not dst:
            print(f"bad --map entry {item!r}: use SRC=CANONICAL", file=sys.stderr)
            return 1
        mapping[src] = dst
    source = args.path
    try:
        if args.connector == "s3" and source.startswith("s3://"):
            bucket, _, source = source[5:].partition("/")
            settings = settings.model_copy(update={"s3_bucket": bucket})
        wh = open_warehouse(settings)
        try:
            results = ingest(wh, build_connector(args.connector, settings), source, table=args.table,
                             mapping=mapping or None, max_quarantine_ratio=settings.ingest_max_quarantine_ratio)
        finally:
            wh.close()
    except IngestError as e:
        print(f"ingest failed: {e}", file=sys.stderr)
        return 1
    print(json.dumps([r.to_dict() for r in results], indent=2, default=str))
    return 1 if any(r.status == "rejected" for r in results) else 0


def _doctor(as_json: bool) -> int:
    from pydantic import ValidationError

    try:
        checks = doctor_checks(get_settings())
    except ValidationError as e:  # prod refuses to start on bad config: that is a FAIL, not a crash
        msgs = "; ".join(str(err["msg"]) for err in e.errors())
        checks = [("config_valid", False, msgs)]
    ok = all(c[1] for c in checks)
    if as_json:
        print(json.dumps({"ok": ok, "checks": [{"name": n, "ok": o, "detail": d} for n, o, d in checks]}))
    else:
        for n, o, d in checks:
            print(f"{'PASS' if o else 'FAIL'}  {n}: {d}")
    return 0 if ok else 1


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="kairos")
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("seed")
    t = sub.add_parser("train")
    t.add_argument("--no-promote", action="store_true")
    a = sub.add_parser("ask")
    a.add_argument("question")
    a.add_argument("--session", default="cli")
    e = sub.add_parser("eval")
    e.add_argument("--gate", action="store_true")
    e.add_argument("--out", default="var/eval_report.json")
    s = sub.add_parser("serve")
    s.add_argument("--host", default="0.0.0.0")
    s.add_argument("--port", type=int, default=8000)
    sub.add_parser("mcp")
    sub.add_parser("rollback")
    sub.add_parser("health")
    ig = sub.add_parser("ingest")
    ig.add_argument("connector", choices=["csv", "s3"])
    ig.add_argument("path", help="file or directory (csv), or key prefix / s3://bucket/prefix (s3)")
    ig.add_argument("--table", default="fact_sales", choices=["fact_sales", "fact_inventory"])
    ig.add_argument("--map", nargs="*", default=[], metavar="SRC=CANONICAL", help="rename source columns")
    dr = sub.add_parser("doctor")
    dr.add_argument("--json", action="store_true")
    sub.add_parser("ledger-verify")
    k = sub.add_parser("keys").add_subparsers(dest="keys_cmd", required=True)
    kc = k.add_parser("create")
    kc.add_argument("--scope", action="append", required=True, choices=["read", "admin", "approve"])
    kc.add_argument("--subject", required=True, help="who owns the key (used as the audit identity)")
    kc.add_argument("--tenant", default="default")
    kc.add_argument("--ttl-days", type=float, default=None)
    k.add_parser("list")
    kr = k.add_parser("revoke")
    kr.add_argument("key_id")
    kt = k.add_parser("rotate")
    kt.add_argument("key_id")
    kt.add_argument("--overlap-days", type=float, default=7.0)
    st = sub.add_parser("stress")
    st.add_argument("store_id")
    st.add_argument("sku_id")
    st.add_argument("--delay", type=float, default=0.0, help="supplier delay in days")
    st.add_argument("--shock", type=float, default=0.0, help="demand shock in percent")
    st.add_argument("--service-level", type=float, default=0.95)
    args = p.parse_args(argv)

    if args.cmd == "doctor":
        return _doctor(args.json)
    settings = get_settings()
    configure_logging("WARNING" if args.cmd in ("ask", "mcp", "eval", "health", "stress") else "INFO")

    if args.cmd == "seed":
        from kairos.bootstrap import seed

        wh = seed(settings)
        print(json.dumps({"seeded": str(settings.warehouse_path),
                          "rows": int(wh.query("SELECT COUNT(*) n FROM fact_sales").n[0])}))
    elif args.cmd == "train":
        from kairos.bootstrap import open_warehouse
        from kairos.forecasting.pipeline import train

        r = train(open_warehouse(settings), settings, promote=not args.no_promote)
        print(json.dumps({"run_id": r.run_id, "promoted": r.promoted, "spec": r.spec, "metrics": r.metrics,
                          "gates": r.gates}, indent=2))
    elif args.cmd == "ask":
        from kairos.bootstrap import build

        res = build(settings).copilot.ask(args.question, session_id=args.session)
        print(json.dumps(res.to_dict(), indent=2, default=str))
    elif args.cmd == "eval":
        from kairos.bootstrap import build
        from kairos.evals.runner import run

        report = run(build(settings, use_cache=False), out_path=args.out)
        print(json.dumps(report["summary"], indent=2))
        if args.gate and not report["summary"]["gate_passed"]:
            print("EVAL GATE FAILED", file=sys.stderr)
            return 1
    elif args.cmd == "serve":
        import uvicorn

        uvicorn.run("kairos.api.main:app", host=args.host, port=args.port, log_config=None)
    elif args.cmd == "mcp":
        from kairos.mcp_server import server

        server.mcp.run("stdio")
    elif args.cmd == "rollback":
        from kairos.bootstrap import open_warehouse
        from kairos.forecasting.pipeline import rollback

        print(json.dumps({"champion": rollback(open_warehouse(settings), settings)}))
    elif args.cmd == "ledger-verify":
        from kairos.bootstrap import open_ledger
        from kairos.observability import LEDGER_CHAIN_VALID

        led = open_ledger(settings)
        try:
            v = led.verify_chain()
        finally:
            led.close()
        LEDGER_CHAIN_VALID.set(1 if v["ok"] else 0)
        print(json.dumps(v))
        if not v["ok"]:
            print("LEDGER CHAIN BROKEN", file=sys.stderr)
            return 1
    elif args.cmd == "keys":
        return _keys(args, settings)
    elif args.cmd == "ingest":
        return _ingest(args, settings)
    elif args.cmd in ("health", "stress"):
        from typing import cast

        from kairos.bootstrap import open_warehouse
        from kairos.data.warehouse import Warehouse
        from kairos.forecasting.service import ForecastService

        svc = ForecastService(cast(Warehouse, open_warehouse(settings, read_only=True)), settings)
        out = svc.model_health() if args.cmd == "health" else svc.stress_test(
            args.store_id.upper(), args.sku_id.upper(), args.service_level, args.delay, args.shock)
        print(json.dumps(out, indent=2, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
