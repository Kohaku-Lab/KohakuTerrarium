"""Task-scoped observers for transient model recovery state."""

import asyncio
import time
from contextvars import ContextVar
from typing import Awaitable, Callable
from uuid import uuid4

from kohakuterrarium.utils.async_utils import Bound, Setting
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)
_observer: ContextVar[tuple | None] = ContextVar(
    "model_recovery_observer", default=None
)


def recovery_observer(callback: Callable[[dict], Awaitable[None]]) -> Setting:
    """Has ``callback`` hear of recovery in the calling task, not in its children."""
    return _observer, (asyncio.current_task(), callback)


def observe_model_recovery(callback: Callable[[dict], Awaitable[None]]) -> Bound:
    """Observe recovery only in the calling task, excluding inherited child tasks."""
    return Bound(recovery_observer(callback))


async def notify_model_recovery(payload: dict) -> None:
    """Publish a transient state without putting it in generated model text."""
    observer = _observer.get()
    if observer is None or observer[0] is not asyncio.current_task():
        return
    try:
        await observer[1](payload)
    except Exception:
        logger.warning("Model recovery observer failed", exc_info=True)


class RecoveryPhase:
    """What one request waits for, told to its observer whenever it changes."""

    def __init__(self) -> None:
        self._phase: str | None = None
        self.request_id = uuid4().hex
        self._started_at = time.time()
        self._sequence = 0

    async def show(self, phase: str | None) -> bool:
        """Tell ``phase``, None once it is over; whether it is a new one."""
        if phase == self._phase:
            return False
        self._phase = phase
        self._sequence += 1
        await notify_model_recovery(
            {
                "request_id": self.request_id,
                "request_started_at": self._started_at,
                "sequence": self._sequence,
                "phase": phase,
            }
        )
        return True
