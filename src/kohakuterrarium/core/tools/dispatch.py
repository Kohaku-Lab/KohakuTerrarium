"""What every caller of tools does before a call and to start it."""

import asyncio
from typing import Any

from kohakuterrarium.core.jobs.job import JobResult, generate_job_id
from kohakuterrarium.modules.plugin.base import PluginBlockError
from kohakuterrarium.modules.tool.base import BaseTool, ExecutionMode
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


class ToolDispatchBlocked(PluginBlockError):
    """Policy rejection with caller-neutral metadata for result delivery."""

    def __init__(self, message, plugin_name, event):
        super().__init__(message)
        self.plugin_name = plugin_name
        self.event = event


async def dispatch_tool_hooks(plugins, parse_event, context, known_tools):
    """Apply the same transforming policy chain for every tool caller."""
    if plugins is None:
        return parse_event

    current = parse_event
    for plugin in plugins.hooked("pre_tool_dispatch"):
        plugin_name = getattr(plugin, "name", "?")
        try:
            rewritten = await plugins.call(
                plugin,
                "pre_tool_dispatch",
                current,
                context.scoped(plugin_name),
                may_block=True,
            )
        except PluginBlockError as block:
            logger.info(
                "Tool call vetoed by plugin",
                plugin_name=plugin_name,
                tool_name=current.name,
            )
            raise ToolDispatchBlocked(str(block), plugin_name, current) from block
        current = current if rewritten is None else rewritten

    # Verify the (possibly renamed) tool still resolves against the
    # registry — otherwise treat it as a veto with a descriptive
    # error so the model doesn't hit a generic "unknown tool".
    if current.name != parse_event.name:
        known = known_tools
        if current.name not in known:
            logger.warning(
                "pre_tool_dispatch rewrote to unknown tool",
                original=parse_event.name,
                rewritten=current.name,
            )
            raise ToolDispatchBlocked(
                f"unknown tool after rewrite: {current.name}",
                "pre_tool_dispatch",
                parse_event,
            )
    return current


def starts_beside(tool: object) -> bool:
    """Whether a background call of ``tool`` first shows how it started."""
    return (
        isinstance(tool, BaseTool)
        and tool.moves_to_background
        and tool.execution_mode == ExecutionMode.DIRECT
    )


async def start_tool_task(
    executor: Any, tool_call: Any, *, asker: str = "", beside: bool = False
) -> "tuple[str, asyncio.Task[JobResult]]":
    """Start a call as a job of ``executor``; its id and its task.

    Its end is for whoever waits for the task. ``asker`` is the client whose call it is,
    where there are several; ``beside`` asks to go on in the background once it has
    started. A call that cannot start is a job that has failed.
    """
    try:
        job_id = await executor.submit_from_event(tool_call, asker=asker, beside=beside)
        return job_id, executor.get_task(job_id)
    except Exception as e:
        logger.error("Failed to start tool", tool_name=tool_call.name, error=str(e))
        return failed_tool_task(tool_call.name, str(e))


def failed_tool_task(name: str, error: str) -> "tuple[str, asyncio.Task[JobResult]]":
    """A job that has already failed, for a call that never ran."""
    job_id = generate_job_id(name)

    async def _error_result() -> JobResult:
        return JobResult(job_id=job_id, error=error, metadata={"refused": True})

    return job_id, asyncio.create_task(_error_result())
