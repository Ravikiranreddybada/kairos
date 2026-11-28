"""PostgreSQL decision ledger with a transactionally serialized hash chain."""

from __future__ import annotations

import hashlib
import json
import time
import uuid
from typing import Any, cast

from psycopg import Connection, errors
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

from kairos.decisions.ledger import GENESIS, LedgerError, _canon, _confidence, _hindsight
from kairos.infra.retry import retry


def _dsn(value: str) -> str:
    return value.replace("postgresql+psycopg://", "postgresql://", 1)


class PgDecisionLedger:
    def __init__(self, dsn: str) -> None:
        self._pool = ConnectionPool(
            _dsn(dsn), min_size=1, max_size=8, kwargs={"row_factory": dict_row}
        )

    @staticmethod
    def _append(
        conn: Connection[Any], proposal_id: str, action: str, actor: str, data: dict[str, Any]
    ) -> None:
        conn.execute("SELECT pg_advisory_xact_lock(%s)", [0x4B4149524F53])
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
            with self._pool.connection() as conn, conn.transaction():
                conn.execute("SET TRANSACTION ISOLATION LEVEL SERIALIZABLE")
                return operation(conn)

        return retry(run, transient=(errors.SerializationFailure, errors.DeadlockDetected))

    def propose(self, snapshot: dict[str, Any], actor: str) -> dict[str, Any]:
        decision = snapshot["decision"]
        proposal_id = f"PO-{uuid.uuid4().hex[:10]}"

        def operation(conn: Connection[Any]) -> None:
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

        self._write(operation)
        return self.get(proposal_id)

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

    @staticmethod
    def _row(conn: Connection[Any], proposal_id: str, lock: bool = False) -> dict[str, Any]:
        suffix = " FOR UPDATE" if lock else ""
        row = conn.execute(f"SELECT * FROM proposals WHERE id=%s{suffix}", [proposal_id]).fetchone()
        if row is None:
            raise LedgerError(f"unknown proposal {proposal_id}")
        return dict(row)

    @staticmethod
    def _public(row: dict[str, Any]) -> dict[str, Any]:
        out = dict(row)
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
        out.update(_hindsight(out, decision))
        return out

    def get(self, proposal_id: str) -> dict[str, Any]:
        with self._pool.connection() as conn:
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
        with self._pool.connection() as conn:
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

    def verify_chain(self) -> dict[str, Any]:
        with self._pool.connection() as conn:
            rows = cast(
                list[dict[str, Any]], conn.execute("SELECT * FROM audit ORDER BY seq").fetchall()
            )
        previous = GENESIS
        for row in rows:
            event = {
                "ts": row["ts"],
                "proposal_id": row["proposal_id"],
                "action": row["action"],
                "actor": row["actor"],
                "data": json.loads(row["data"]),
            }
            expected = hashlib.sha256((previous + _canon(event)).encode()).hexdigest()
            if row["prev_hash"] != previous or row["hash"] != expected:
                return {"ok": False, "entries": len(rows), "broken_at_seq": row["seq"]}
            previous = row["hash"]
        return {"ok": True, "entries": len(rows), "head": previous}

    def audit_log(self, proposal_id: str) -> list[dict[str, Any]]:
        with self._pool.connection() as conn:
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
        with self._pool.connection() as conn:
            conn.execute("TRUNCATE audit, proposals RESTART IDENTITY")

    def close(self) -> None:
        self._pool.close()
