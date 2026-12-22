"""Authenticated purchase-order proposals, approvals and audit reads."""

from __future__ import annotations

from functools import partial
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response

from kairos.api.dependencies import (
    ProposalId,
    approver_system,
    idempotent_approval,
    idempotent_write,
    on_query_pool,
    read_system,
    session_system,
)
from kairos.api.idempotency import IdempotentCall
from kairos.api.keystore import Principal
from kairos.api.schemas import DecideRequest, OutcomeRequest, ProposalRequest
from kairos.api.security import require_api_key, require_approver_key, require_planner_key
from kairos.bootstrap import System
from kairos.decisions.ledger import LedgerError
from kairos.observability import DECISION_FVA, record_chain_check

router = APIRouter()

# ------------------------------------------------------------- decisions (HITL)
# The copilot only reads the ledger. Humans write it: a planner proposes, a *different*
# approver signs off (four-eyes), outcomes feed lessons. Every event is hash-chained.
# Writes accept an ``Idempotency-Key`` so a retried request happens once.
@router.get("/v1/session", tags=["auth"])
async def session(
    response: Response, s: System = Depends(session_system),
    principal: Principal = Depends(require_api_key),
) -> dict[str, Any]:
    response.headers["Cache-Control"] = "no-store"
    settings = s.settings
    return {
        "subject": principal.subject, "tenant": principal.tenant_id, "scopes": sorted(principal.scopes),
        "workspace": ({"name": principal.workspace_name} if principal.personal_tenant else None),
        "demo": principal.demo,
        "sample_available": bool(getattr(settings, "demo_data_dir", None)),
        "account": {
            "signup": settings.oidc_signup_url,
            "reset": settings.oidc_password_reset_url,
            "manage": settings.oidc_manage_users_url if "admin" in principal.scopes else None,
        },
    }


@router.post("/v1/decisions/proposals", status_code=201, tags=["decisions"])
async def propose(
    request: Request,
    req: ProposalRequest,
    s: System = Depends(read_system),
    principal: Principal = Depends(require_planner_key),
    call: IdempotentCall = Depends(idempotent_write),
) -> Any:
    def operation() -> dict[str, Any]:
        snapshot = s.forecasts.inventory_policy(req.store_id, req.sku_id, req.service_level)
        if not snapshot["decision"]["should_order"]:
            raise HTTPException(409, f"no order recommended: {snapshot['decision']['rationale']}")
        return s.ledger.propose(snapshot, actor=principal.subject, reuse_pending=True)

    return await on_query_pool(request, call.execute, operation, 201)


@router.get("/v1/decisions/proposals", tags=["decisions"])
async def proposals(
    request: Request,
    store_id: str | None = Query(None, max_length=16),
    sku_id: str | None = Query(None, max_length=16),
    status: str | None = Query(None, pattern="^(pending|approved|rejected)$"),
    limit: int = Query(20, ge=1, le=200),
    s: System = Depends(read_system),
) -> dict[str, Any]:
    items = await on_query_pool(request, s.ledger.find, store_id, sku_id, status, limit)
    return {"count": len(items), "items": items}


@router.get("/v1/decisions/proposals/{proposal_id}", tags=["decisions"])
async def proposal(
    request: Request, proposal_id: ProposalId, s: System = Depends(read_system)
) -> dict[str, Any]:
    def operation() -> dict[str, Any]:
        try:
            return {**s.ledger.get(proposal_id), "audit": s.ledger.audit_log(proposal_id)}
        except LedgerError as e:
            raise HTTPException(404, str(e)) from e

    return await on_query_pool(request, operation)


@router.post("/v1/decisions/proposals/{proposal_id}/approve", tags=["decisions"])
async def approve(
    request: Request,
    proposal_id: ProposalId,
    req: DecideRequest,
    s: System = Depends(approver_system),
    principal: Principal = Depends(require_approver_key),
    call: IdempotentCall = Depends(idempotent_approval),
) -> Any:
    operation = partial(
        s.ledger.decide, proposal_id, True, actor=principal.subject, qty=req.qty, reason=req.reason
    )
    return await on_query_pool(request, call.execute, operation)


@router.post("/v1/decisions/proposals/{proposal_id}/reject", tags=["decisions"])
async def reject(
    request: Request,
    proposal_id: ProposalId,
    req: DecideRequest,
    s: System = Depends(approver_system),
    principal: Principal = Depends(require_approver_key),
    call: IdempotentCall = Depends(idempotent_approval),
) -> Any:
    if not req.reason or not req.reason.strip():
        raise HTTPException(422, "A rejection reason is required.")
    operation = partial(
        s.ledger.decide, proposal_id, False, actor=principal.subject, reason=req.reason
    )
    return await on_query_pool(request, call.execute, operation)


@router.post("/v1/decisions/proposals/{proposal_id}/outcome", tags=["decisions"])
async def outcome(
    request: Request,
    proposal_id: ProposalId,
    req: OutcomeRequest,
    s: System = Depends(read_system),
    principal: Principal = Depends(require_planner_key),
    call: IdempotentCall = Depends(idempotent_write),
) -> Any:
    operation = partial(
        s.ledger.record_outcome, proposal_id, req.actual_demand, actor=principal.subject
    )
    return await on_query_pool(request, call.execute, operation)


@router.post("/v1/decisions/proposals/{proposal_id}/{stage}", tags=["decisions"])
async def track_order(
    request: Request,
    proposal_id: ProposalId,
    stage: Literal["ordered", "received"],
    s: System = Depends(read_system),
    principal: Principal = Depends(require_planner_key),
    call: IdempotentCall = Depends(idempotent_write),
) -> Any:
    operation = partial(s.ledger.track_order, proposal_id, stage == "received", principal.subject)
    return await on_query_pool(request, call.execute, operation)


@router.get("/v1/decisions/lessons", tags=["decisions"])
async def lessons(
    request: Request,
    store_id: str | None = Query(None, max_length=16),
    sku_id: str | None = Query(None, max_length=16),
    s: System = Depends(read_system),
) -> dict[str, Any]:
    return {"lessons": await on_query_pool(request, s.ledger.lessons, store_id, sku_id)}


@router.get("/v1/decisions/fva", tags=["decisions"])
async def fva(request: Request, s: System = Depends(read_system)) -> dict[str, Any]:
    rows = await on_query_pool(request, s.ledger.fva)
    values = [r["fva_pct"] for r in rows if r["fva_pct"] is not None]
    if values:
        DECISION_FVA.set(sum(values) / len(values))
    return {"fva": rows}


@router.get("/v1/decisions/audit/verify", tags=["decisions"])
async def verify_audit(request: Request, s: System = Depends(read_system)) -> dict[str, Any]:
    result = await on_query_pool(request, s.ledger.verify_chain)
    record_chain_check(s.settings.tenant_id, bool(result["ok"]))
    return result


