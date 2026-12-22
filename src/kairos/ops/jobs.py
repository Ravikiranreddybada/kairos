"""Durable-job seam; local development executes jobs in the process."""

from __future__ import annotations

import asyncio
import uuid
from collections.abc import Awaitable, Callable
from concurrent.futures import Future
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol


@dataclass
class JobRun:
    id: str
    tenant_id: str
    status: str = "queued"
    created_at: str = ""
    finished_at: str | None = None
    error: str | None = None


class JobStore:
    def __init__(self) -> None:
        self.runs: dict[str, JobRun] = {}
        self._latest: dict[str, JobRun] = {}

    def create(self, tenant_id: str) -> JobRun:
        run = JobRun(uuid.uuid4().hex, tenant_id, created_at=datetime.now(UTC).isoformat())
        self.runs[run.id] = run
        self._latest[tenant_id] = run
        return run

    def latest(self, tenant_id: str) -> JobRun | None:
        return self._latest.get(tenant_id)

    def get(self, run_id: str) -> JobRun | None:
        return self.runs.get(run_id)


class JobLauncher(Protocol):
    def launch(self, run: JobRun, work: Callable[[], Any]) -> None: ...


class InProcessLauncher:
    def __init__(self) -> None:
        self._tasks: set[asyncio.Task[None]] = set()  # the loop holds only weak references

    def launch(self, run: JobRun, work: Callable[[], Any]) -> None:
        self._start(run, lambda: asyncio.to_thread(work))

    def track(
        self, run: JobRun, future: Future[None], cleanup: Callable[[], Awaitable[None]],
    ) -> None:
        self._start(run, lambda: asyncio.wrap_future(future), cleanup)

    def _start(
        self, run: JobRun, work: Callable[[], Awaitable[Any]],
        cleanup: Callable[[], Awaitable[None]] | None = None,
    ) -> None:
        async def execute() -> None:
            run.status = "running"
            try:
                await work()
                run.status = "succeeded"
            except Exception as exc:
                run.status, run.error = "failed", str(exc)
            finally:
                if cleanup is not None:
                    await cleanup()
                run.finished_at = datetime.now(UTC).isoformat()

        task = asyncio.create_task(execute())
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)


class K8sJobLauncher:
    """Creates a bounded Kubernetes Job when the optional client is installed."""

    def launch(self, run: JobRun, work: Callable[[], Any]) -> None:
        try:
            from kubernetes import client, config
        except ImportError as exc:
            raise RuntimeError("Kubernetes launcher requires kairos[kubernetes]") from exc
        config.load_incluster_config()
        pod = client.V1PodSpec(
            restart_policy="Never",
            containers=[
                client.V1Container(
                    name="train", image="REPLACE_WITH_DEPLOYED_DIGEST", command=["kairos", "train"]
                )
            ],
        )
        spec = client.V1JobSpec(
            backoff_limit=1,
            active_deadline_seconds=3600,
            template=client.V1PodTemplateSpec(spec=pod),
        )
        body = client.V1Job(
            metadata=client.V1ObjectMeta(
                name=f"kairos-train-{run.id[:12]}", labels={"job-run": run.id}
            ),
            spec=spec,
        )
        client.BatchV1Api().create_namespaced_job("default", body)
