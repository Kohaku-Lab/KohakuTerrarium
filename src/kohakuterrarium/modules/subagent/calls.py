"""The tool calls of a sub-agent, from their start to their results."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial
from typing import Any

from kohakuterrarium.core.controller.controller import Controller
from kohakuterrarium.core.jobs.executor import Executor
from kohakuterrarium.core.memory.store import notes_of
from kohakuterrarium.core.tools.dispatch import (
    ToolDispatchBlocked,
    dispatch_tool_hooks,
    failed_tool_task,
    start_tool_task,
)
from kohakuterrarium.core.tools.gate import is_tool_visible, tool_unavailable_message
from kohakuterrarium.core.tools.output import render_content_text
from kohakuterrarium.core.tools.results import call_end, put_results
from kohakuterrarium.modules.plugin.base import PluginContext
from kohakuterrarium.modules.plugin.calls import CallEnd, StopTurn
from kohakuterrarium.parsing import ToolCallEvent

_PREVIEW_CHARS = 100


@dataclass(frozen=True)
class _Call:
    event: ToolCallEvent
    # What the provider calls it; empty for one written in the text.
    call_id: str
    task: asyncio.Task


class ChildCalls:
    """Starts the calls of each answer at once and answers them together.

    ``tell`` hears how each one starts and ends, as ``(kind, tool, detail, extra)``.
    A call that has started always gets a result in the conversation.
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
        self._open: dict[str, _Call] = {}
        self._ended: list[CallEnd] = []
        # The tool of every call so far, in order.
        self.used: list[str] = []

    def __bool__(self) -> bool:
        """Whether a call waits for its result to be read."""
        return bool(self._open)

    async def start(self, event: ToolCallEvent) -> None:
        """Start one call; one that may not run is a job that has failed."""
        call_id = event.args.pop("_tool_call_id", "")
        event.args.pop("run_in_background", None)
        event, refused = await self._allowed(event)
        job_id, task, _ = (
            failed_tool_task(event.name, refused)
            if refused
            else await start_tool_task(self._executor, event, foreground=True)
        )
        self._open[job_id] = _Call(event, call_id, task)
        self.used.append(event.name)
        if (notes := notes_of(self._executor._agent)) is not None:
            notes.tool_used(event.name)
        about = " ".join(f"{k}={str(v)[:80]}" for k, v in _given(event).items())
        self._tell("tool_start", event.name, about[:120], {"call": job_id})
        task.add_done_callback(partial(self._has_ended, job_id, event))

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

    def _has_ended(self, job_id: str, event: ToolCallEvent, task: asyncio.Task) -> None:
        """Tell how a call ended, also one that nobody waits for any more."""
        result = self._result(job_id, task)
        kind, detail = "tool_done", render_content_text(result.output or "")
        if not result.success:
            kind = "tool_error"
            detail = result.error or f"exit code {result.exit_code}"
        extra = {"call": job_id}
        if change := result.metadata.get("change"):
            extra["change"] = change
        self._tell(kind, event.name, detail.strip()[:_PREVIEW_CHARS], extra)
        if (ended := call_end("tool", event.name, event.args, result)) is not None:
            self._ended.append(ended)

    def _result(self, job_id: str, task: asyncio.Task) -> Any:
        """The result of a task that is over; one cancelled early left it in the store."""
        return self._executor.get_result(job_id) if task.cancelled() else task.result()

    async def collect(self) -> None:
        """Wait for the open calls and put their results into the conversation."""
        await asyncio.wait([call.task for call in self._open.values()])
        self._answer()

    async def stop(self, reason: str) -> None:
        """Stop the open calls, wait until each has ended and keep their results.

        ``reason`` is what the results say, empty when the user stopped them. A tool
        that does not listen is waited for: it may still change something.
        """
        for job_id in self._open:
            if reason:
                self._executor.stopped_because(job_id, reason)
            await self._executor.cancel(job_id)
        while running := [c.task for c in self._open.values() if not c.task.done()]:
            try:
                await asyncio.wait(running)
            except asyncio.CancelledError:
                continue
        self._answer()

    def _answer(self) -> None:
        ended, self._open = self._open, {}
        put_results(
            self._controller.conversation,
            ended,
            {job_id: self._result(job_id, call.task) for job_id, call in ended.items()},
            {job_id: call.call_id for job_id, call in ended.items()},
            native=any(call.call_id for call in ended.values()),
        )

    async def stopped_by_plugin(self) -> StopTurn | None:
        """Report the calls that ended; a plugin may end the run."""
        ended, self._ended = self._ended, []
        stop: StopTurn | None = None
        for call in ended if self._plugins is not None else ():
            stop = await self._plugins.call_ended(call) or stop
        return stop


def _given(event: ToolCallEvent) -> dict[str, Any]:
    """The arguments that the model gave."""
    return {k: v for k, v in event.args.items() if not k.startswith("_")}


__all__ = ["ChildCalls"]
