"""One call of a model, from its start until somebody has heard its end."""

import asyncio
import time
from dataclasses import dataclass, field
from typing import Any

from kohakuterrarium.core.jobs.ending import Ending


@dataclass(eq=False, slots=True)
class ModelCall:
    """A call that has been started as a job.

    ``call_id`` is what the model's service calls it, empty for one written in the text.
    ``reports``: its end comes back to the model when it went on in the background.
    ``number`` is what the loop calls it, 0 when an agent outside KT made the call.
    """

    job_id: str
    kind: str
    name: str
    task: "asyncio.Task[Any]"
    call_id: str = ""
    args: dict[str, Any] = field(default_factory=dict)
    reports: bool = True
    background: bool = False
    # Whether the turn waited for it first, and what the model is told of it then.
    was_moved: bool = False
    word: str = ""
    # Whether anybody waits for it once it went on in the background.
    waited: bool = True
    # Whether it was stopped with its turn, not by itself.
    stopped_with_turn: bool = False
    # Whether a stop waits for its end however long that takes.
    is_waited_out: bool = False
    number: int = 0
    # The request in whose answer it stands.
    request: int = 0
    # The turn that made it.
    turn_index: int | None = None
    ending: Ending | None = None
    # The task that sees it to its end and tells of that.
    follower: "asyncio.Task[None] | None" = None
    # When it was first asked to stop, on a clock that nobody sets.
    stopped_at: float | None = None
    _stopping: asyncio.Event = field(default_factory=asyncio.Event)

    def __content__(self) -> dict[str, Any]:
        """What a session keeps of it: its job and the arguments it runs with."""
        return {"job_id": self.job_id, "args": self.args}

    @property
    def runs(self) -> bool:
        return not self.task.done()

    @property
    def is_owed(self) -> bool:
        """Whether it is in the background and its end brings the model to go on."""
        return self.background and self.reports and self.waited and self.ending is None

    @property
    def is_awaited(self) -> bool:
        """Whether a turn waits for its end, or did when it was stopped."""
        return not self.background and self.ending is None

    def stop(self) -> None:
        """Note that it was asked to stop."""
        if self.stopped_at is None:
            self.stopped_at = time.monotonic()
        self._stopping.set()

    async def has_ended(self, patience: float | None) -> bool:
        """Wait for its end; false when it goes on ``patience`` seconds after a stop.

        One in the background has all the time it needs.
        """
        if patience is None or self.task.done():
            await asyncio.wait({self.task})
            return True
        stopping = asyncio.ensure_future(self._stopping.wait())
        try:
            await asyncio.wait(
                {self.task, stopping}, return_when=asyncio.FIRST_COMPLETED
            )
        finally:
            stopping.cancel()
        if self.background or self.is_waited_out:
            await asyncio.wait({self.task})
        elif not self.task.done():
            left = self.stopped_at + patience - time.monotonic()
            await asyncio.wait({self.task}, timeout=max(0.0, left))
        return self.task.done()


__all__ = ["ModelCall"]
