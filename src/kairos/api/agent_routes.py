"""Copilot request execution and server-sent events."""

from __future__ import annotations

import asyncio
import hashlib
import json
import threading
from collections.abc import AsyncIterator, Callable
from contextlib import suppress
from functools import partial
from typing import Any, TypeVar

from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, StreamingResponse

from kairos.api.dependencies import (
    executors,
    read_system,
)
from kairos.api.keystore import Principal
from kairos.api.schemas import ChatRequest, ChatResponse
from kairos.api.security import require_api_key
from kairos.bootstrap import System
from kairos.observability import current_trace_id, get_logger

log = get_logger(__name__)

router = APIRouter()
T = TypeVar("T")

# --------------------------------------------------------------------- agent
async def _agent_turn(app: FastAPI, fn: Callable[[], T]) -> asyncio.Future[T]:
    """Start ``fn`` on an agent worker. The concurrency slot is freed when it really ends."""
    semaphore: asyncio.Semaphore = app.state.llm_semaphore
    if semaphore.locked():
        raise HTTPException(
            status_code=429, detail="LLM concurrency limit reached", headers={"Retry-After": "1"}
        )
    await semaphore.acquire()
    try:
        work = executors(app).agent.submit(fn)
    except BaseException:
        semaphore.release()
        raise
    future = asyncio.wrap_future(work)

    def finished(done: asyncio.Future[T]) -> None:
        semaphore.release()
        if not done.cancelled():
            done.exception()  # mark retrieved: after a timeout nobody else will

    future.add_done_callback(finished)
    return future


def _chat_session(req: ChatRequest, principal: Principal) -> str:
    return hashlib.sha256(json.dumps([principal.subject, req.session_id]).encode()).hexdigest()


@router.post("/v1/agent/chat", response_model=ChatResponse, tags=["agent"])
async def chat(
    req: ChatRequest, request: Request, s: System = Depends(read_system),
    principal: Principal = Depends(require_api_key),
) -> Any:
    turn = await _agent_turn(request.app, partial(s.copilot.ask, req.message, _chat_session(req, principal)))
    try:
        async with asyncio.timeout(s.settings.request_timeout_s):
            res = await asyncio.shield(turn)  # the worker cannot be interrupted, only abandoned
    except TimeoutError:
        return JSONResponse(
            {
                "type": "about:blank",
                "title": "Chat request timed out",
                "status": 504,
                "detail": "The chat request exceeded its deadline.",
            },
            status_code=504,
        )
    return ChatResponse(
        **{k: v for k, v in res.to_dict().items() if k in ChatResponse.model_fields}
    )


def _sse(event: dict[str, Any]) -> str:
    return f"event: {event['event']}\ndata: {json.dumps(event, default=str)}\n\n"


@router.post("/v1/agent/chat/stream", tags=["agent"])
async def chat_stream(
    req: ChatRequest, request: Request, s: System = Depends(read_system),
    principal: Principal = Depends(require_api_key),
) -> StreamingResponse:
    """Server-sent events: one event per graph step, then the final result."""
    loop = asyncio.get_running_loop()
    queue: asyncio.Queue[str | None] = asyncio.Queue()
    gone = threading.Event()

    def emit(item: str | None) -> None:
        with suppress(RuntimeError):  # the loop closed while we were still working
            loop.call_soon_threadsafe(queue.put_nowait, item)

    def produce() -> None:
        try:
            for event in s.copilot.stream(req.message, _chat_session(req, principal)):
                if gone.is_set():
                    return
                emit(_sse(event))
        except Exception:
            log.exception("chat stream failed")
            emit(
                _sse({"event": "error", "detail": "internal error", "trace_id": current_trace_id()})
            )
        finally:
            emit(None)

    turn = await _agent_turn(request.app, produce)
    turn.add_done_callback(lambda done: queue.put_nowait(None) if done.cancelled() else None)

    async def events() -> AsyncIterator[str]:
        try:
            while (item := await queue.get()) is not None:
                yield item
        finally:
            gone.set()

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


