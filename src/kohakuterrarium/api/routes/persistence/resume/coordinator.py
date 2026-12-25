"""Per-session coordination for idempotent resume requests."""

import asyncio
import functools
import inspect
import os
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TypeVar
from uuid import uuid4

from fastapi import HTTPException
from fastapi.responses import JSONResponse

from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.session.readonly.target import resolve_resume_path
from kohakuterrarium.errors import SessionNotResumableError
from kohakuterrarium.utils.progress import progress_sink

T = TypeVar("T")
CONFLICT = "conflicting resume request is already in progress"


def conversation_coordination_key(
    conversation_id: str,
    session_dir: str | Path,
) -> str:
    """Return a request-scope key for a known stable conversation identity."""
    namespace = os.path.normcase(
        str(Path(session_dir).expanduser().resolve(strict=False))
    )
    return f"{namespace}:conversation:{conversation_id}"


def session_coordination_key(path: str | Path, session_dir: str | Path) -> str:
    """Return one request-scope key for every file in a persisted conversation."""
    namespace = os.path.normcase(
        str(Path(session_dir).expanduser().resolve(strict=False))
    )
    resolved = os.path.normcase(str(Path(path).expanduser().resolve(strict=False)))
    candidate = Path(path)
    if candidate.is_file():
        try:
            candidate = resolve_resume_path(candidate, session_dir=session_dir)
        except SessionNotResumableError:
            raise
        except Exception:
            pass  # Corrupt stores retain the historical path-key fallback.
        resolved = os.path.normcase(str(candidate))
    try:
        if not candidate.is_file():
            raise FileNotFoundError(candidate)
        store = SessionStore.open_readonly(candidate)
        try:
            conversation_id = str(store.meta.get("conversation_id") or "")
        finally:
            store.close(update_status=False)
    except Exception:  # noqa: BLE001 - corrupt stores fall back to path identity
        conversation_id = ""
    if conversation_id:
        return conversation_coordination_key(conversation_id, session_dir)
    return f"{namespace}:path:{resolved}"


@dataclass
class ResumeFlight:
    """One resume operation: its task and how far it has come."""

    operation: str
    intent: str
    in_turn: bool = False
    task: asyncio.Task[object] | None = None
    phase: str = "starting"
    done: int | None = None
    total: int | None = None
    finished_at: float | None = None

    def report(self, phase: str, done: int | None, total: int | None) -> None:
        """Record progress; callable from any thread."""
        self.phase, self.done, self.total = phase, done, total

    def status(self) -> dict[str, object]:
        """The running operation as a client sees it."""
        return {
            "status": "running",
            "operation": self.operation,
            "phase": self.phase,
            "done": self.done,
            "total": self.total,
        }


class ResumeCoordinator:
    """Share one in-flight resume operation for each session key.

    Waiters are shielded from the shared task so cancelling one request does
    not cancel the underlying resume or affect other waiters. A finished
    operation stays readable by its id for ``RETAIN_SECONDS``.
    """

    RETAIN_SECONDS = 600.0

    def __init__(self) -> None:
        self._in_flight: dict[tuple[asyncio.AbstractEventLoop, str], ResumeFlight] = {}
        self._operations: dict[str, ResumeFlight] = {}

    def start(
        self,
        session_key: str,
        resume: Callable[[], Awaitable[T]],
        *,
        intent: str = "",
        in_turn: bool = False,
        ends: bool = False,
    ) -> ResumeFlight:
        """Return the session's running operation, starting it when there is none.

        One with another ``intent`` is refused, unless both are ``in_turn``: such
        operations wait for each other themselves. What ``ends`` the session starts at
        once, for a resume gives way to it; no resume starts before it is over.
        """
        loop = asyncio.get_running_loop()
        key = (loop, f"{session_key}:end")
        if not ends:
            if key in self._in_flight:
                raise RuntimeError(CONFLICT)
            key = (loop, session_key)
        current = self._in_flight.get(key)
        if in_turn and current is not None and current.in_turn:
            if current.intent != intent:
                key = (loop, f"{session_key}:{intent}")
                current = self._in_flight.get(key)
        if current is not None:
            if current.intent != intent:
                raise RuntimeError(CONFLICT)
            return current
        self._forget_expired()
        flight = ResumeFlight(operation=uuid4().hex, intent=intent, in_turn=in_turn)
        with progress_sink(flight.report):
            flight.task = asyncio.create_task(resume())
        self._in_flight[key] = flight
        self._operations[flight.operation] = flight
        flight.task.add_done_callback(
            lambda completed, flight_key=key: self._discard(flight_key, completed)
        )
        return flight

    def find(self, operation: str) -> ResumeFlight | None:
        """The running or recently finished operation with this id."""
        self._forget_expired()
        return self._operations.get(operation)

    async def run(
        self,
        session_key: str,
        resume: Callable[[], Awaitable[T]],
        *,
        intent: str = "",
        ends: bool = False,
    ) -> T:
        """Return the shared result, rejecting a conflicting in-flight intent."""
        flight = self.start(session_key, resume, intent=intent, ends=ends)
        return await asyncio.shield(flight.task)  # type: ignore[return-value,arg-type]

    def _discard(
        self,
        key: tuple[asyncio.AbstractEventLoop, str],
        completed: asyncio.Task[object],
    ) -> None:
        """Remove ``completed`` without deleting a newer task for the key."""
        current = self._in_flight.get(key)
        if current is not None and current.task is completed:
            self._in_flight.pop(key, None)
            current.finished_at = time.monotonic()
        # A failure nobody waits for is read later through its operation id.
        if not completed.cancelled():
            completed.exception()

    def _forget_expired(self) -> None:
        cutoff = time.monotonic() - self.RETAIN_SECONDS
        for operation, flight in list(self._operations.items()):
            if flight.finished_at is not None and flight.finished_at < cutoff:
                del self._operations[operation]


resume_coordinator = ResumeCoordinator()

# How long a non-waiting request holds on for an operation about to finish.
GRACE_SECONDS = 1.0


async def answer_operation(flight: ResumeFlight) -> object:
    """The operation's result once it has one, else a 202 with its progress."""
    await asyncio.wait({flight.task}, timeout=GRACE_SECONDS)
    if not flight.task.done():
        return JSONResponse(status_code=202, content=flight.status())
    return flight.task.result()


def read_operation(operation: str) -> ResumeFlight:
    """The operation a client is following; 404 when it is not known here."""
    flight = resume_coordinator.find(operation)
    if flight is None:
        raise HTTPException(status_code=404, detail="Unknown operation")
    return flight


def detachable(handler: Callable[..., Awaitable[T]]) -> Callable[..., Awaitable[T]]:
    """Let a client start ``handler`` without waiting for it to finish.

    The route gains two query parameters. ``wait=false`` runs the handler on
    after the response: a 202 carries an operation id, and the same request
    with ``operation=<id>`` reads on until it returns the handler's result or
    raises its failure. Without either, the handler runs as before.
    """
    signature = inspect.signature(handler)
    extra = [
        inspect.Parameter(
            "wait", inspect.Parameter.KEYWORD_ONLY, default=True, annotation=bool
        ),
        inspect.Parameter(
            "operation",
            inspect.Parameter.KEYWORD_ONLY,
            default=None,
            annotation=str | None,
        ),
    ]

    @functools.wraps(handler)
    async def route(*args, wait: bool = True, operation: str | None = None, **kwargs):
        if operation is not None:
            return await answer_operation(read_operation(operation))
        if wait:
            return await handler(*args, **kwargs)
        flight = resume_coordinator.start(
            f"detached:{uuid4().hex}", lambda: handler(*args, **kwargs)
        )
        return await answer_operation(flight)

    route.__signature__ = signature.replace(  # type: ignore[attr-defined]
        parameters=[*signature.parameters.values(), *extra]
    )
    return route
