"""Public API contracts. Versioned under /v1; breaking changes go to /v2."""

from __future__ import annotations

from datetime import date
from typing import Any

from pydantic import BaseModel, Field


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=2000)
    session_id: str = Field("default", pattern=r"^[A-Za-z0-9_\-]{1,64}$")


class ChatResponse(BaseModel):
    answer: str
    status: str
    tier: str
    tool_calls: list[dict[str, Any]]
    citations: list[str]
    grounding: dict[str, Any]
    usage: dict[str, int]
    cost_usd: float
    latency_ms: float
    trace_id: str | None
    data_version: str


class PolicyRequest(BaseModel):
    store_id: str = Field(..., pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,15}$")
    sku_id: str = Field(..., pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,15}$")
    service_level: float | None = Field(None, ge=0.5, lt=1.0)
    lead_time_override_days: float | None = Field(None, gt=0, le=60)


class WhatIfRequest(BaseModel):
    store_id: str = Field(..., pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,15}$")
    sku_id: str = Field(..., pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,15}$")
    start_date: date | None = None
    days: int = Field(7, ge=1, le=14)


class TrainResponse(BaseModel):
    accepted: bool
    detail: str
    job_id: str | None = None


class StressRequest(BaseModel):
    store_id: str = Field(..., pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,15}$")
    sku_id: str = Field(..., pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,15}$")
    service_level: float | None = Field(None, ge=0.5, lt=1.0)
    lead_time_delay_days: float = Field(0, ge=0, le=60)
    demand_shock_pct: float = Field(0, ge=-90, le=300)


class ProposalRequest(BaseModel):
    store_id: str = Field(..., pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,15}$")
    sku_id: str = Field(..., pattern=r"^[A-Za-z0-9][A-Za-z0-9_.-]{0,15}$")
    service_level: float | None = Field(None, ge=0.5, lt=1.0)


class DecideRequest(BaseModel):
    qty: float | None = Field(None, ge=0, le=1_000_000, description="Override quantity (needs a reason)")
    reason: str | None = Field(None, max_length=500)


class OutcomeRequest(BaseModel):
    actual_demand: float = Field(..., ge=0, le=10_000_000,
                                 description="Realised demand over the decision's lead time + review period")


class TenantCreateRequest(BaseModel):
    tenant_id: str = Field(..., pattern=r"^[a-z0-9][a-z0-9_-]{0,62}$")
    region: str | None = Field(None, pattern=r"^[a-z0-9-]+$")


class ConnectorCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=100)
    kind: str = Field(..., pattern=r"^(csv|s3)$")
    location: str = Field(..., min_length=1, max_length=1000)
    secret_ref: str | None = Field(None, pattern=r"^[A-Za-z0-9_./:-]+$")


class DryRunRequest(BaseModel):
    tenant_id: str | None = Field(None, pattern=r"^[a-z0-9][a-z0-9_-]{0,62}$")
