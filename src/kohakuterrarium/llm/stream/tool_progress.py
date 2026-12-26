"""Task-scoped observers for tool-call arguments while they stream.

A provider that streams native tool calls creates one :class:`ToolCallProgress`
per request and feeds it every argument delta; the controller observes it to
show "writing app… 12 KB", and what is being written for tools that show it,
before the call is complete.
"""

import asyncio
import time
from contextvars import ContextVar
from typing import Any, Awaitable, Callable

from kohakuterrarium.utils.async_utils import Bound, Setting
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

REPORT_STEP_CHARS = 2048
REPORT_TEXT_SECONDS = 0.15

_observer: ContextVar[tuple | None] = ContextVar(
    "tool_call_progress_observer", default=None
)


def _never(name: str) -> bool:
    return False


def progress_observer(
    callback: Callable[[dict], Awaitable[None]],
    wants_text: Callable[[str], bool] = _never,
) -> Setting:
    """What :func:`observe_tool_call_progress` sets."""
    return _observer, (asyncio.current_task(), callback, wants_text)


def observe_tool_call_progress(
    callback: Callable[[dict], Awaitable[None]],
    wants_text: Callable[[str], bool] = _never,
) -> Bound:
    """Observe argument progress only in the calling task.

    Reports of the tools ``wants_text`` names come more often and carry the
    ``arguments`` written so far.
    """
    return Bound(progress_observer(callback, wants_text))


class ToolCallProgress:
    """Throttled reports of one response's streamed tool-call arguments."""

    def __init__(
        self,
        step: int = REPORT_STEP_CHARS,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.step = step
        self._clock = clock
        self._reported: dict[int, tuple[str, int, float]] = {}

    async def update(
        self,
        slot: int,
        name: str,
        chars: int,
        read: Callable[[], Any] | None = None,
    ) -> None:
        """Report when a call gets its name, grows by ``step`` or starts again.

        ``read`` returns the arguments so far: their JSON text, or a mapping.
        """
        observer = _observer.get()
        if not name or observer is None or observer[0] is not asyncio.current_task():
            return
        _, callback, wants_text = observer
        try:
            shown = read is not None and wants_text(name)
            now = self._clock()
            last_name, last_chars, last_time = self._reported.get(slot, ("", 0, 0.0))
            grown = chars - last_chars
            due = shown and grown > 0 and now - last_time >= REPORT_TEXT_SECONDS
            if last_name == name and 0 <= grown < self.step and not due:
                return
            self._reported[slot] = (name, chars, now)
            report = {"index": slot, "name": name, "chars": chars}
            if shown:
                report["arguments"] = read()
            await callback(report)
        except Exception:
            logger.warning("Tool-call progress observer failed", exc_info=True)
