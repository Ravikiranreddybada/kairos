"""PostgreSQL decision ledger with a transactionally serialized hash chain.

Concurrent writers: every write transaction takes one advisory lock **before its
first read** and runs at READ COMMITTED, so the "last hash" it reads is the one
the previous writer committed. (SERIALIZABLE was wrong here: its snapshot is
taken by the first statement, which is older than the lock wait; ADR-0031.)

Tenancy: each tenant has its own chain; row-level security limits every read and
write to the bound tenant (ADR-0029).
"""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from typing import Any, cast

from psycopg import Connection, errors
from psycopg.rows import dict_row

from kairos.decisions.ledger import (
    GENESIS,
    LedgerError,
    UnknownProposal,
    _canon,
    _confidence,
    _hindsight,
    _missing_events,
    _order_transition,
)
from kairos.infra.pg import acquire_pool, release_pool, tenant_transaction
from kairos.infra.retry import retry
from kairos.tenancy import DEFAULT_TENANT

_CHAIN_LOCK = 0x4B4149524F53


class PgDecisionLedger:
    def __init__(self, dsn: str, tenant_id: str = DEFAULT_TENANT) -> None:
        self.tenant_id = tenant_id
        self._pool = acquire_pool(dsn)

    def _tx(self, isolation: str | None = None) -> Any:
        return tenant_transaction(
            self._pool, self.tenant_id, row_factory=dict_row, isolation=isolation
        )

    @staticmethod
    def _append(
        conn: Connection[Any], proposal_id: str, action: str, actor: str, data: dict[str, Any]
    ) -> None:
        """Caller already holds the chain lock (``_write``)."""
        row = conn.execute("SELECT hash FROM audit ORDER BY seq DESC LIMIT 1").fetchone()
        prev = row["hash"] if row else GENESIS
        ts = time.time()
        event = {
            "ts": ts,
            "proposal_id": proposal_id,
            "action": action,
            "actor": actor,
            "data": data,
        }
        digest = hashlib.sha256((prev + _canon(event)).encode()).hexdigest()
        conn.execute(
            "INSERT INTO audit(ts, proposal_id, action, actor, data, prev_hash, hash) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s)",
            [ts, proposal_id, action, actor, _canon(data), prev, digest],
        )

    def _write(self, operation: Any) -> Any:
        def run() -> Any:
            with self._tx(isolation="read committed") as conn:
                conn.execute("SELECT pg_advisory_xact_lock(%s)", [_CHAIN_LOCK])
                return operation(conn)

        return retry(run, transient=(errors.SerializationFailure, errors.DeadlockDetected))

    def propose(self, snapshot: dict[str, Any], actor: str, *, reuse_pending: bool = False) -> dict[str, Any]:
        decision = snapshot["decision"]
        proposal_id = f"PO-{uuid.uuid4().hex[:10]}"

        def operation(conn: Connection[Any]) -> str:
            if reuse_pending:
                pending = conn.execute(
                    "SELECT id FROM proposals WHERE store_id=%s AND sku_id=%s AND status='pending' "
                    "ORDER BY created_at DESC LIMIT 1", [decision["store_id"], decision["sku_id"]],
                ).fetchone()
                if pending is not None:
                    return str(pending["id"])
            conn.execute(
                "INSERT INTO proposals(id, created_at, store_id, sku_id, run_id, proposed_by, "
                "recommended_qty, snapshot, status) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,'pending')",
                [
                    proposal_id,
                    time.time(),
                    decision["store_id"],
                    decision["sku_id"],
                    snapshot.get("run_id"),
                    actor,
                    float(decision["order_qty"]),
                    _canon(snapshot),
                ],
            )
            self._append(
                conn,
                proposal_id,
                "proposed",
                actor,
                {"recommended_qty": decision["order_qty"], "run_id": snapshot.get("run_id")},
            )

            return proposal_id

        return self.get(self._write(operation))

    def decide(
        self,
        proposal_id: str,
        approve: bool,
        actor: str,
        qty: float | None = None,
        reason: str | None = None,
    ) -> dict[str, Any]:
        def operation(conn: Connection[Any]) -> None:
            proposal = self._row(conn, proposal_id, lock=True)
            if proposal["status"] != "pending":
                raise LedgerError(f"{proposal_id} is already {proposal['status']}")
            if proposal["proposed_by"] == actor:
                raise LedgerError(
                    "four-eyes rule: the proposer cannot approve or reject their own proposal"
                )
            final = (
                (float(qty) if qty is not None else float(proposal["recommended_qty"]))
                if approve
                else 0.0
            )
            if (
                approve
                and qty is not None
                and float(qty) != float(proposal["recommended_qty"])
                and not reason
            ):
                raise LedgerError("an override quantity needs a reason")
            status = "approved" if approve else "rejected"
            conn.execute(
                "UPDATE proposals SET status=%s, final_qty=%s, decided_by=%s, reason=%s, decided_at=%s "
                "WHERE id=%s",
                [status, final, actor, reason, time.time(), proposal_id],
            )
            self._append(conn, proposal_id, status, actor, {"final_qty": final, "reason": reason})

        self._write(operation)
        return self.get(proposal_id)

    def record_outcome(self, proposal_id: str, actual_demand: float, actor: str) -> dict[str, Any]:
        if actual_demand < 0:
            raise LedgerError("actual_demand must be >= 0")

        def operation(conn: Connection[Any]) -> None:
            proposal = self._row(conn, proposal_id, lock=True)
            if proposal["status"] != "approved":
                raise LedgerError("outcomes can only be recorded for approved proposals")
            if proposal["actual_demand"] is not None:
                raise LedgerError(f"{proposal_id} already has an outcome")
            conn.execute(
                "UPDATE proposals SET actual_demand=%s, outcome_at=%s WHERE id=%s",
                [float(actual_demand), time.time(), proposal_id],
            )
            self._append(conn, proposal_id, "outcome", actor, {"actual_demand": actual_demand})

        self._write(operation)
        return self.get(proposal_id)

    def track_order(self, proposal_id: str, received: bool, actor: str) -> dict[str, Any]:
        def operation(conn: Connection[Any]) -> None:
            column, action = _order_transition(self._row(conn, proposal_id, lock=True), received)
            stamp = time.time()
            conn.execute(f"UPDATE proposals SET {column}=%s WHERE id=%s", [stamp, proposal_id])
            self._append(conn, proposal_id, action, actor, {column: stamp})

        self._write(operation)
        return self.get(proposal_id)

    @staticmethod
    def _row(conn: Connection[Any], proposal_id: str, lock: bool = False) -> dict[str, Any]:
        suffix = " FOR UPDATE" if lock else ""
        row = conn.execute(f"SELECT * FROM proposals WHERE id=%s{suffix}", [proposal_id]).fetchone()
        if row is None:
            raise UnknownProposal(f"unknown proposal {proposal_id}")
        return dict(row)

    @staticmethod
    def _public(row: dict[str, Any]) -> dict[str, Any]:
        out = dict(row)
        out.pop("tenant_id", None)
        snapshot = json.loads(out.pop("snapshot"))
        decision = snapshot["decision"]
        out["recommendation"] = {
            key: decision.get(key)
            for key in (
                "reorder_point",
                "safety_stock",
                "inventory_position",
                "stockout_probability",
                "service_level",
                "rationale",
            )
        }
        out.update(_hindsight(out, snapshot.get("policy_snapshot")))
        return out

    def get(self, proposal_id: str) -> dict[str, Any]:
        with self._tx() as conn:
            return self._public(self._row(conn, proposal_id))

    def find(
        self,
        store_id: str | None = None,
        sku_id: str | None = None,
        status: str | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]:
        where: list[str] = []
        params: list[Any] = []
        for column, value in (("store_id", store_id), ("sku_id", sku_id), ("status", status)):
            if value:
                where.append(f"{column}=%s")
                params.append(value)
        clause = f"WHERE {' AND '.join(where)}" if where else ""
        with self._tx() as conn:
            rows = conn.execute(
                f"SELECT * FROM proposals {clause} ORDER BY created_at DESC LIMIT %s",
                [*params, limit],
            ).fetchall()
        return [self._public(dict(row)) for row in rows]

    def lessons(
        self, store_id: str | None = None, sku_id: str | None = None
    ) -> list[dict[str, Any]]:
        decided = [
            p for p in self.find(store_id, sku_id, limit=10_000) if p["status"] == "approved"
        ]
        groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for proposal in decided:
            groups.setdefault((proposal["store_id"], proposal["sku_id"]), []).append(proposal)
        result = []
        for (store, sku), proposals in sorted(groups.items()):
            overrides = [p for p in proposals if p["final_qty"] != p["recommended_qty"]]
            percentages = [
                100 * (p["final_qty"] / p["recommended_qty"] - 1)
                for p in overrides
                if p["recommended_qty"]
            ]
            scored = [p for p in proposals if p.get("model_error") is not None]
            model_error = sum(p["model_error"] for p in scored)
            planner_error = sum(p["planner_error"] for p in scored)
            value_add = (
                round(100 * (model_error - planner_error) / model_error, 1)
                if scored and model_error > 0
                else None
            )
            direction = (
                ("raise" if sum(x > 0 for x in percentages) > len(percentages) / 2 else "cut")
                if percentages
                else None
            )
            mean = round(sum(percentages) / len(percentages), 1) if percentages else 0.0
            result.append(
                {
                    "store_id": store,
                    "sku_id": sku,
                    "decisions": len(proposals),
                    "overrides": len(overrides),
                    "mean_override_pct": mean,
                    "override_direction": direction,
                    "outcomes": len(scored),
                    "override_value_add_pct": value_add,
                    "confidence": _confidence(len(scored) or len(proposals)),
                    "evidence": [p["id"] for p in proposals][:10],
                    "observation": f"{store}/{sku}: {len(overrides)} of {len(proposals)} approved orders were overridden.",
                }
            )
        return result

    def fva(self) -> list[dict[str, Any]]:
        from kairos.decisions.fva import aggregate
        return aggregate(self.find(status="approved", limit=100_000))

    def verify_chain(self) -> dict[str, Any]:
        with self._tx() as conn:
            # Proposals first: under concurrent writes the later audit read is never behind them.
            proposals = conn.execute(
                "SELECT * FROM proposals WHERE tenant_id=%s", [self.tenant_id]
            ).fetchall()
            rows = cast(
                list[dict[str, Any]],
                conn.execute(
                    "SELECT * FROM audit WHERE tenant_id=%s ORDER BY seq", [self.tenant_id]
                ).fetchall(),
            )
        previous = GENESIS
        for row in rows:
            try:
                data = json.loads(row["data"])
            except (TypeError, json.JSONDecodeError):
                return {"ok": False, "entries": len(rows), "broken_at_seq": row["seq"]}
            event = {
                "ts": row["ts"],
                "proposal_id": row["proposal_id"],
                "action": row["action"],
                "actor": row["actor"],
                "data": data,
            }
            expected = hashlib.sha256((previous + _canon(event)).encode()).hexdigest()
            if row["prev_hash"] != previous or row["hash"] != expected:
                return {"ok": False, "entries": len(rows), "broken_at_seq": row["seq"]}
            previous = row["hash"]
        if missing := _missing_events(proposals, rows):
            return {"ok": False, "entries": len(rows), "broken_at_seq": (rows[-1]["seq"] if rows else 0) + 1,
                    "missing_events": missing[:20]}
        return {"ok": True, "entries": len(rows), "head": previous}

    def audit_log(self, proposal_id: str) -> list[dict[str, Any]]:
        with self._tx() as conn:
            rows = cast(
                list[dict[str, Any]],
                conn.execute(
                    "SELECT seq, ts, action, actor, data, hash FROM audit "
                    "WHERE proposal_id=%s ORDER BY seq",
                    [proposal_id],
                ).fetchall(),
            )
        return [{**dict(row), "data": json.loads(row["data"])} for row in rows]

    def clear(self) -> None:
        """Test helper: remove this tenant's rows only."""
        with self._tx() as conn:
            conn.execute("DELETE FROM audit WHERE tenant_id=%s", [self.tenant_id])
            conn.execute("DELETE FROM proposals WHERE tenant_id=%s", [self.tenant_id])

    def close(self) -> None:
        release_pool(self._pool)
