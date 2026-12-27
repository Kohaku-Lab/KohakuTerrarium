"""Say in the chat whom a call waits for: the user, or another machine."""

import asyncio
from collections.abc import Awaitable, Callable
from typing import TypeVar

from kohakuterrarium.modules.tool.base import ToolContext

T = TypeVar("T")

# A machine that has not answered for so long is named.
SAY_AFTER_SECONDS = 3.0


def tell_waiting(
    tool_name: str, context: ToolContext | None, about: str, window: str = ""
) -> None:
    """Show what the call waits for, on its card; an empty ``about`` says it goes on."""
    whom = ("user", "you") if about else ("", "")
    _tell(tool_name, context, *whom, about=about, window=window)


async def naming_the_machine(
    tool_name: str,
    context: ToolContext | None,
    answer: Awaitable[T],
    machine: Callable[[], str],
) -> T:
    """Await the ``answer`` of another machine. When that takes long, the card of the call
    says which ``machine`` has not answered."""
    asking = asyncio.ensure_future(answer)
    named = ""
    try:
        await asyncio.wait({asking}, timeout=SAY_AFTER_SECONDS)
        if not asking.done() and (named := machine()):
            _tell(tool_name, context, f"machine:{named}", named)
        return await asking
    finally:
        asking.cancel()
        if named:
            _tell(tool_name, context, "", "")


def _tell(
    tool_name: str,
    context: ToolContext | None,
    whom: str,
    name: str,
    *,
    about: str = "",
    window: str = "",
) -> None:
    router = getattr(getattr(context, "agent", None), "output_router", None)
    if router is None:
        return
    router.notify_activity(
        "tool_waiting",
        f"[{tool_name}] {about or (f'waits for {name}' if name else 'goes on')}",
        metadata={
            "job_id": context.job_id,
            "waiting_for": whom,
            "waiting_for_tool": name,
            "waiting_for_about": about,
            "waiting_for_window": window,
        },
    )
