"""A job somebody waits for who may leave it to go on in the background."""

import asyncio
from dataclasses import dataclass, field
from typing import Any


@dataclass(frozen=True, slots=True)
class PromotionResult:
    """What a waiter gets when the job went on in the background instead of ending."""

    job_id: str
    message: str = "Task promoted to background. Result arrives later."


@dataclass(eq=False, slots=True)
class WaitedJob:
    """The task of a job, waited for until it ends or :meth:`promote` was called."""

    job_id: str
    task: "asyncio.Task[Any]"
    _moved: asyncio.Event = field(default_factory=asyncio.Event)

    @property
    def promoted(self) -> bool:
        return self._moved.is_set()

    def promote(self) -> bool:
        """Have it go on in the background; false when it has ended or did so already."""
        if self.task.done() or self.promoted:
            return False
        self._moved.set()
        return True

    async def wait(self) -> Any:
        """The result of the job, or a :class:`PromotionResult`."""
        moved = asyncio.ensure_future(self._moved.wait())
        try:
            await asyncio.wait({self.task, moved}, return_when=asyncio.FIRST_COMPLETED)
        finally:
            moved.cancel()
        return PromotionResult(self.job_id) if self.promoted else self.task.result()


__all__ = ["PromotionResult", "WaitedJob"]
