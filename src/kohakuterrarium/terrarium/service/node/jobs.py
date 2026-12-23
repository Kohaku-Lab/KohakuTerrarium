"""Long operations of a node: numbered, watched in short waits, finished without a viewer."""

import asyncio
import threading
import time
import uuid
from collections.abc import Callable
from typing import Any

from kohakuterrarium.errors import ConflictError, NotFoundError
from kohakuterrarium.terrarium.service.node.link import pack_error, unpack_error
from kohakuterrarium.terrarium.service.node.registry import NodeOperation
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# How long, and how many, finished jobs stay readable.
KEEP_SECONDS = 600.0
KEEP_FINISHED = 64
# One wait stays well below the time a request may take on a link.
MAX_WAIT_SECONDS = 20.0


class JobCancelledError(ConflictError):
    """The job was stopped before it had a result."""


class NodeJob:
    """One running or finished operation. ``version`` grows with every change."""

    def __init__(self, job_id: str, name: str, about: dict[str, str]) -> None:
        self.job_id = job_id
        self.name = name
        self.about = about
        self.state = "running"
        self.version = 1
        self.started_at = time.time()
        self.finished_at: float | None = None
        self.progress: dict[str, Any] = {}
        self.result: Any = None
        self.error: dict[str, Any] | None = None
        self.task: asyncio.Task | None = None
        self._loop = asyncio.get_running_loop()
        self._changed = asyncio.Event()
        self._lock = threading.Lock()

    def report(self, **fields: Any) -> None:
        """Merge ``fields`` into the progress; safe from any thread."""
        with self._lock:
            self.progress = {**self.progress, **fields}
        try:
            self._loop.call_soon_threadsafe(self._bump)
        except RuntimeError:
            logger.debug("job progress after its loop ended", job_id=self.job_id)

    def _bump(self) -> None:
        self.version += 1
        changed, self._changed = self._changed, asyncio.Event()
        changed.set()

    def finish(self, state: str, *, result: Any = None, error: Any = None) -> None:
        self.state, self.result, self.error = state, result, error
        self.finished_at = time.time()
        self._bump()

    async def wait(self, seen: int, seconds: float) -> None:
        """Return when the job is finished or newer than ``seen``, or after ``seconds``."""
        if self.finished_at is not None or self.version > seen:
            return
        try:
            await asyncio.wait_for(self._changed.wait(), max(0.0, seconds))
        except asyncio.TimeoutError:
            return

    def snapshot(self, *, with_result: bool = True) -> dict[str, Any]:
        found = {
            "job_id": self.job_id,
            "operation": self.name,
            **self.about,
            "state": self.state,
            "version": self.version,
            "progress": self.progress,
            "started_at": self.started_at,
            "finished_at": self.finished_at,
            "error": self.error,
        }
        if with_result and self.state == "done":
            found["result"] = self.result
        return found


class NodeJobs:
    """The jobs of one engine."""

    def __init__(self) -> None:
        self._jobs: dict[str, NodeJob] = {}

    def start(
        self,
        service: Any,
        operation: NodeOperation,
        args: dict[str, Any],
        about: dict[str, str] | None = None,
    ) -> NodeJob:
        """Run ``operation`` in a task of its own; the caller may leave at any time."""
        self._forget_old()
        job = NodeJob(uuid.uuid4().hex, operation.name, dict(about or {}))
        self._jobs[job.job_id] = job
        job.task = asyncio.create_task(
            self._run(service, operation, args, job), name=f"node_job_{operation.name}"
        )
        return job

    async def _run(
        self, service: Any, operation: NodeOperation, args: dict[str, Any], job: NodeJob
    ) -> None:
        progress: Callable[..., None] = job.report
        try:
            result = await operation.run(service, progress=progress, **args)
        except asyncio.CancelledError:
            job.finish("cancelled")
            raise
        except Exception as exc:
            logger.warning(
                "Node job failed",
                operation=operation.name,
                error=str(exc),
                exc_info=True,
            )
            job.finish("failed", error=pack_error(exc))
        else:
            job.finish("done", result=result)

    def get(self, job_id: str) -> NodeJob:
        job = self._jobs.get(job_id)
        if job is None:
            raise NotFoundError(f"job {job_id!r} not found")
        return job

    def list(self) -> list[NodeJob]:
        return list(self._jobs.values())

    async def cancel(self, job_id: str) -> NodeJob:
        """Stop a running job and wait until it has ended."""
        job = self.get(job_id)
        if job.task is not None and not job.task.done():
            job.task.cancel()
            await asyncio.wait({job.task})
            if job.finished_at is None:
                job.finish("cancelled")
        return job

    async def cancel_all(self) -> None:
        for job_id in list(self._jobs):
            await self.cancel(job_id)

    def _forget_old(self) -> None:
        done = sorted(
            (j for j in self._jobs.values() if j.finished_at is not None),
            key=lambda j: j.finished_at,
        )
        limit = time.time() - KEEP_SECONDS
        excess = len(done) - KEEP_FINISHED
        for index, job in enumerate(done):
            if index < excess or job.finished_at < limit:
                self._jobs.pop(job.job_id, None)


def jobs_of(engine: Any) -> NodeJobs:
    """The jobs of ``engine``, which outlive the services made for single requests."""
    found = getattr(engine, "_node_jobs", None)
    if not isinstance(found, NodeJobs):
        found = engine._node_jobs = NodeJobs()
    return found


def job_result(snapshot: dict[str, Any]) -> Any:
    """The result of a finished job, or its error raised."""
    match snapshot["state"]:
        case "done":
            return snapshot.get("result")
        case "failed":
            raise unpack_error(snapshot.get("error"))
        case _:
            raise JobCancelledError("The work was cancelled.")


__all__ = [
    "JobCancelledError",
    "MAX_WAIT_SECONDS",
    "NodeJob",
    "NodeJobs",
    "job_result",
    "jobs_of",
]
