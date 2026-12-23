"""Plugin hooks that rewrite or veto a parsed call before it is started.

A veto is raised to the caller, which answers the call with the reason.
"""

from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from kohakuterrarium.builtins.tool_catalog import canonical_tool_call
from kohakuterrarium.core.tools.dispatch import dispatch_tool_hooks
from kohakuterrarium.modules.plugin.base import PluginBlockError, PluginContext
from kohakuterrarium.parsing import SubAgentCallEvent, ToolCallEvent
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.core.agent import Agent

logger = get_logger(__name__)


async def run_pre_tool_dispatch(
    agent: "Agent", parse_event: ToolCallEvent
) -> ToolCallEvent:
    """Return the call the ``pre_tool_dispatch`` plugins let through.

    Raises ``ToolDispatchBlocked`` when one of them vetoes it. A call by the
    former name of a merged tool becomes a call of that tool first.
    """
    known = agent.registry.list_tools() if agent.registry else []
    if parse_event.name not in known:
        name, args = canonical_tool_call(parse_event.name, parse_event.args)
        if name != parse_event.name:
            parse_event = replace(parse_event, name=name, args=args)
    context = PluginContext(
        agent_name=agent.config.name,
        working_dir=Path(getattr(agent.executor, "_working_dir", ".")),
        model=getattr(getattr(agent, "llm", None), "model", ""),
        _host_agent=agent,
    )
    return await dispatch_tool_hooks(
        getattr(agent, "plugins", None),
        parse_event,
        context,
        known,
    )


async def run_pre_subagent_dispatch(
    agent: "Agent", parse_event: SubAgentCallEvent
) -> SubAgentCallEvent:
    """Return the call the parent's ``pre_subagent_run`` plugins let through.

    Raises ``PluginBlockError`` when one of them vetoes it.
    """
    plugins = getattr(agent, "plugins", None)
    if plugins is None or not plugins._plugins:
        return parse_event

    task = parse_event.args.get("task", parse_event.args.get("content", ""))
    try:
        updated_task = await plugins.run_pre_hooks(
            "pre_subagent_run",
            task,
            name=parse_event.name,
            is_background=parse_event.args.get("run_in_background", True),
        )
    except PluginBlockError as block:
        logger.info(
            "Sub-agent dispatch vetoed by plugin",
            subagent_name=parse_event.name,
            error=str(block),
        )
        raise
    if updated_task is not None and updated_task != task:
        args = dict(parse_event.args)
        if "task" in args or "content" not in args:
            args["task"] = updated_task
        else:
            args["content"] = updated_task
        return SubAgentCallEvent(name=parse_event.name, args=args, raw=parse_event.raw)
    return parse_event


__all__: tuple[str, ...] = ("run_pre_subagent_dispatch", "run_pre_tool_dispatch")
