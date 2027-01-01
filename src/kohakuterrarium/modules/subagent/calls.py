"""The tool calls of a sub-agent, from their start to their results."""

import asyncio
from collections.abc import Callable
from functools import partial
from typing import Any

from kohakuterrarium.core.controller.controller import Controller
from kohakuterrarium.core.jobs.ending import Ending, ending_of
from kohakuterrarium.core.jobs.executor import Executor
from kohakuterrarium.core.loop.calls import ModelCall
from kohakuterrarium.core.memory.store import notes_of
from kohakuterrarium.core.tools.dispatch import (
    ToolDispatchBlocked,
    dispatch_tool_hooks,
    failed_tool_task,
    start_tool_task,
)
from kohakuterrarium.core.tools.gate import is_tool_visible, tool_unavailable_message
from kohakuterrarium.core.tools.results import call_end
from kohakuterrarium.modules.plugin.base import PluginContext
from kohakuterrarium.modules.plugin.calls import CallEnd, StopTurn
from kohakuterrarium.parsing import ToolCallEvent
from kohakuterrarium.utils.deferred import deferred

without_typed = deferred("kohakuterrarium.utils.steps.typed:without_typed")

_PREVIEW_CHARS = 100


class ChildCalls:
    """Starts and stops the calls of a sub-agent, and tells how they end.

    ``tell`` hears how each one starts and ends, as ``(kind, tool, detail, extra)``.
    """

    def __init__(
        self,
        controller: Controller,
        executor: Executor,
        plugins: Any,
        context: Callable[[], PluginContext],
        tell: Callable[..., None],
    ) -> None:
        self._controller = controller
        self._executor = executor
        self._plugins = plugins
        self._context = context
        self._tell = tell
        self._ended: list[CallEnd] = []
        # The tool of every call so far, in order.
        self.used: list[str] = []

    async def start(self, event: ToolCallEvent) -> ModelCall:
        """Start one call; one that may not run is a job that has failed."""
        call_id = event.args.pop("_tool_call_id", "")
        event.args.pop("run_in_background", None)
        event, refused = await self._allowed(event)
        job_id, task = (
            failed_tool_task(event.name, refused)
            if refused
            else await start_tool_task(self._executor, event)
        )
        self.used.append(event.name)
        if (notes := notes_of(self._executor._agent)) is not None:
            notes.tool_used(event.name)
        said = {"call": job_id, **({"tool_call_id": call_id} if call_id else {})}
        self._tell("tool_start", event.name, call_line(event.name, event.args), said)
        call = ModelCall(job_id, "tool", event.name, task, call_id, dict(event.args))
        task.add_done_callback(partial(self._has_ended, call))
        return call

    async def _allowed(self, event: ToolCallEvent) -> tuple[ToolCallEvent, str]:
        """The call as the plugins leave it, and why it may not run."""
        if event.fault:
            return event, event.fault
        tools = self._controller.registry.list_tools()
        try:
            event = await dispatch_tool_hooks(
                self._plugins, event, self._context(), tools
            )
        except ToolDispatchBlocked as block:
            return block.event, f"[{block.plugin_name}] {block}"
        hidden = event.name in tools and not is_tool_visible(
            event.name, self._controller.tool_visibility()
        )
        return event, tool_unavailable_message(event.name) if hidden else ""

    def _has_ended(self, call: ModelCall, task: asyncio.Task) -> None:
        """Tell how a call ended, at once and also when nobody waits for it any more."""
        ending = call.ending = self._ending(call.job_id, task)
        kind, detail = "tool_done", ending.text
        if not ending.ok:
            kind, detail = "tool_error", ending.error
        extra = {"call": call.job_id}
        if change := ending.metadata.get("change"):
            extra["change"] = change
        self._tell(kind, call.name, detail.strip()[:_PREVIEW_CHARS], extra)
        if (ended := call_end("tool", call.name, call.args, ending)) is not None:
            self._ended.append(ended)

    def _ending(self, job_id: str, task: asyncio.Task) -> Ending:
        """The end of a task that is over; one cancelled early left it in the store."""
        kept = task.cancelled()
        result = self._executor.get_result(job_id) if kept else task.result()
        return ending_of(job_id, result)

    def stop(self, call: ModelCall, reason: str) -> None:
        """Have one call end; its result says ``reason``, or that the user stopped it.

        A tool that does not listen is waited for: it may still change something.
        """
        if reason:
            self._executor.stopped_because(call.job_id, reason)
        self._executor.request_cancel(call.job_id)

    async def stopped_by_plugin(self) -> StopTurn | None:
        """Report the calls that ended; a plugin may end the run."""
        ended, self._ended = self._ended, []
        stop: StopTurn | None = None
        for call in ended if self._plugins is not None else ():
            stop = await self._plugins.call_ended(call) or stop
        return stop


def call_line(name: str, args: dict[str, Any]) -> str:
    """The line that tells with what a call was made, without what it types."""
    shown = without_typed(name, args)
    given = {k: v for k, v in shown.items() if not k.startswith("_")}
    return " ".join(f"{k}={str(v)[:80]}" for k, v in given.items())[:120]


__all__ = ["ChildCalls", "call_line"]
