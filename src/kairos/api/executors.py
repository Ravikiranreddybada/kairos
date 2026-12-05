"""Bounded worker pools, one per kind of blocking work.

Agent turns, database queries and training each get their own threads, so a
burst of slow chats cannot starve lookups and neither can starve the event loop.
A pool refuses work when full (``Saturated`` -> 503) instead of queueing without
limit. A slot is held until the thread really finishes, even if the request
that asked for it timed out or disconnected.
"""

from __future__ import annotations

import asyncio
import contextvars
import threading
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any, TypeVar

T = TypeVar("T")


class Saturated(RuntimeError):
    """Every worker and queue slot of a pool is taken."""

    def __init__(self, pool: str) -> None:
        super().__init__(f"{pool} workers are busy")
        self.pool = pool


class BoundedPool:
    def __init__(self, name: str, workers: int, queue: int = 0) -> None:
        self.name = name
        self._slots = threading.BoundedSemaphore(workers + queue)
        self._executor = ThreadPoolExecutor(max_workers=workers, thread_name_prefix=f"kairos-{name}")

    def submit(self, fn: Callable[..., T], *args: Any) -> Future[T]:
        if not self._slots.acquire(blocking=False):
            raise Saturated(self.name)
        context = contextvars.copy_context()  # keep trace and span ids in the worker thread
        try:
            future: Future[T] = self._executor.submit(context.run, fn, *args)
        except BaseException:
            self._slots.release()
            raise
        future.add_done_callback(lambda _: self._slots.release())
        return future

    async def run(self, fn: Callable[..., T], *args: Any) -> T:
        return await asyncio.wrap_future(self.submit(fn, *args))

    def shutdown(self) -> None:
        self._executor.shutdown(wait=False, cancel_futures=True)


class Executors:
    def __init__(
        self,
        agent_workers: int = 8,
        query_workers: int = 8,
        query_queue: int = 32,
        training_queue: int = 4,
    ) -> None:
        self.agent = BoundedPool("agent", agent_workers)
        self.query = BoundedPool("query", query_workers, query_queue)
        # One training thread: runs are heavy, and DuckDB has a single writer.
        self.training = BoundedPool("training", 1, training_queue)
        self.closed = False

    @classmethod
    def from_settings(cls, settings: Any) -> Executors:
        agent = getattr(settings, "agent_workers", None) or getattr(
            settings, "llm_max_concurrency", 8
        )
        return cls(
            int(agent or 8),
            getattr(settings, "query_workers", 8),
            getattr(settings, "query_queue", 32),
            getattr(settings, "training_queue", 4),
        )

    def shutdown(self) -> None:
        self.closed = True
        for pool in (self.agent, self.query, self.training):
            pool.shutdown()
