"""Structural contracts for durable decision and conversation state."""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable


@runtime_checkable
class LedgerStore(Protocol):
    def propose(self, snapshot: dict[str, Any], actor: str, *, reuse_pending: bool = False) -> dict[str, Any]: ...

    def decide(
        self,
        proposal_id: str,
        approve: bool,
        actor: str,
        qty: float | None = None,
        reason: str | None = None,
    ) -> dict[str, Any]: ...

    def record_outcome(
        self, proposal_id: str, actual_demand: float, actor: str
    ) -> dict[str, Any]: ...

    def get(self, proposal_id: str) -> dict[str, Any]: ...

    def find(
        self,
        store_id: str | None = None,
        sku_id: str | None = None,
        status: str | None = None,
        limit: int = 20,
    ) -> list[dict[str, Any]]: ...

    def lessons(
        self, store_id: str | None = None, sku_id: str | None = None
    ) -> list[dict[str, Any]]: ...

    def verify_chain(self) -> dict[str, Any]: ...

    def audit_log(self, proposal_id: str) -> list[dict[str, Any]]: ...


@runtime_checkable
class MemoryStore(Protocol):
    max_turns: int

    def history(self, session_id: str) -> list[dict[str, Any]]: ...

    def append(self, session_id: str, question: str, answer: str) -> None: ...

    def learn(self, session_id: str, question: str) -> dict[str, str]: ...

    def prefs(self, session_id: str) -> dict[str, str]: ...
