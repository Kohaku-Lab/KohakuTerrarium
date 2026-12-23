"""The setup of a fixed address, step by step, as the pages show it."""

import asyncio
from collections.abc import Callable, Coroutine
from typing import Any

from kohakuterrarium.api.remote_access.ways.base import WayError
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class WaySetup:
    """What the user has to do once. Subclasses say which step is next."""

    def __init__(self) -> None:
        self.on_change: Callable[[], None] = lambda: None
        self._problem: WayError | None = None
        self._work: asyncio.Task[None] | None = None

    @property
    def busy(self) -> bool:
        return self._work is not None and not self._work.done()

    def step(self) -> str | None:
        """The next step, or None when everything is set up."""
        raise NotImplementedError

    def address(self) -> str | None:
        """The fixed address, as far as it is known."""
        raise NotImplementedError

    def link(self) -> str | None:
        """A page the user has to open for this step."""
        return None

    def log_in(self) -> None:
        """Start the login step."""
        raise WayError("wrong_step")

    def submit(self, values: dict[str, str]) -> None:
        """Take what the user typed for this step."""
        raise WayError("wrong_step")

    def forget(self) -> None:
        """Start over; what exists at the company stays there."""
        raise NotImplementedError

    def status(self) -> dict[str, Any] | None:
        """The open step, or None when everything is set up."""
        step = self.step()
        if step is None:
            return None
        return {
            "step": step,
            "busy": self.busy,
            "link": self.link(),
            "reason": self._problem.reason if self._problem else None,
            "detail": self._problem.shown if self._problem else "",
        }

    async def stop(self) -> None:
        """End what still runs."""
        if self._work is not None:
            self._work.cancel()
            await asyncio.gather(self._work, return_exceptions=True)

    def _start(self, work: Coroutine[Any, Any, None]) -> None:
        self._problem = None
        self._work = asyncio.create_task(self._run(work))
        self._work.add_done_callback(lambda _: self.on_change())
        self.on_change()

    async def _run(self, work: Coroutine[Any, Any, None]) -> None:
        try:
            await work
        except WayError as exc:
            logger.warning("Setup step failed", reason=exc.reason, error=str(exc))
            self._problem = exc
        except Exception:
            logger.exception("Setup step failed")
            self._problem = WayError("setup_failed")


__all__ = ["WaySetup"]
