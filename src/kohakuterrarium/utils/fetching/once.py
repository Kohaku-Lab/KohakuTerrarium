"""Setting a program up: once at a time, with its stage and its last failure."""

import asyncio
from collections.abc import Awaitable, Callable

# Called with what is being done now.
Report = Callable[[str], None]


class SetUp:
    """One piece of work that goes on when its caller leaves; others wait for it."""

    def __init__(self) -> None:
        self._task: asyncio.Task | None = None
        self.stage = ""
        # What went wrong the last time, until the next try.
        self.fault = ""

    @property
    def running(self) -> bool:
        return self._task is not None and not self._task.done()

    async def run(
        self, work: Callable[[Report], Awaitable[None]], report: Report
    ) -> None:
        """Do ``work``, or wait for the one that runs."""
        if not self.running:
            self._task = asyncio.create_task(self._do(work, report))
            # nobody may be left to hear of a failure; ``fault`` keeps it
            self._task.add_done_callback(
                lambda done: done.cancelled() or done.exception()
            )
        await asyncio.shield(self._task)

    def stop(self) -> None:
        """Break off the work that runs; who waits for it is cancelled too."""
        if self.running:
            self._task.cancel()

    def forget(self) -> None:
        """Drop the last failure, as what it was about is deleted."""
        self.fault = ""

    async def _do(
        self, work: Callable[[Report], Awaitable[None]], report: Report
    ) -> None:
        def note(stage: str) -> None:
            self.stage = stage
            report(stage)

        self.fault = ""
        try:
            await work(note)
        except Exception as exc:
            self.fault = str(exc).rstrip(".")
            raise
        finally:
            self.stage = ""
