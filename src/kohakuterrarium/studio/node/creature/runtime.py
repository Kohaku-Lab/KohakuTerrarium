"""Small questions about the running creatures of a node, and the reload of keys."""

from typing import Any

from kohakuterrarium.core.jobs.job import running_jobs
from kohakuterrarium.modules.user_command.base import UserCommandResult
from kohakuterrarium.session.command_answers import keep_answer
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.terrarium.spawn.cut_off import take_back
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


@node_op("creatures.require_input")
async def require_input(service: Any, *, creature_id: str) -> None:
    """Raise while the creature takes no input because its workspace moves."""
    workspace = getattr(
        service.engine.get_creature(creature_id).agent, "workspace", None
    )
    if workspace is not None:
        workspace.require_input_available()


@node_op("creatures.go_on")
async def go_on(service: Any, *, creature_id: str, more: bool = False) -> bool:
    """Have a creature go on with a turn that a restart or its service cut off, or with
    ``more`` beyond the limit that ended it."""
    engine = service.engine
    creature = engine.get_creature(creature_id)
    if more:
        return creature.agent.allow_more()
    stood = creature.cut_off is not None
    goes = creature.go_on()
    if goes and stood:
        await take_back(engine, creature)
    return goes


@node_op("creatures.outage")
async def outage(service: Any, *, creature_id: str, stop: bool = False) -> bool:
    """Ask a silent service again now, or with ``stop`` not at all."""
    desk = service.engine.get_creature(creature_id).agent.outage
    return desk.stop_trying() if stop else desk.try_now()


@node_op("creatures.event")
async def creature_event(
    service: Any, *, creature_id: str, event_id: int
) -> dict[str, Any]:
    """One saved event in full; ``KeyError`` when there is none."""
    return await service.chat_event(creature_id, event_id)


@node_op("creatures.read_subagent")
async def read_subagent(
    service: Any, *, creature_id: str, **which: Any
) -> dict[str, Any]:
    """The conversation of one sub-agent run (``job_id``, ``name``, ``run``)."""
    return await service.read_subagent_conversation(creature_id, **which)


@node_op("creatures.message_subagent")
async def message_subagent(
    service: Any, *, creature_id: str, name: str, content: str, job_id: str | None
) -> dict[str, Any]:
    """Message a running sub-agent or continue a user-side thread."""
    return await service.send_to_subagent(creature_id, name, content, job_id=job_id)


@node_op("creatures.keep_answer")
async def keep_command_answer(
    service: Any, *, creature_id: str, line: str, output: str, error: str | None
) -> str:
    """Record what a command typed at a creature was answered elsewhere; its id."""
    agent = service.engine.get_creature(creature_id).agent
    return keep_answer(agent, line, UserCommandResult(output=output, error=error))


@node_op("creatures.mcp_connections")
async def mcp_connections(service: Any) -> int:
    """How many MCP servers the creatures of this node are connected to."""
    managers = (
        getattr(creature.agent, "_mcp_manager", None)
        for creature in service.engine.list_creatures()
    )
    return sum(len(getattr(manager, "_sessions", None) or ()) for manager in managers)


@node_op("creatures.running_jobs")
async def count_running_jobs(service: Any) -> int:
    """How many tools and sub-agents the creatures of this node run now."""
    creatures = service.engine.list_creatures()
    return sum(len(running_jobs(creature.agent)) for creature in creatures)


@node_op("creatures.reload_credentials")
async def reload_credentials(service: Any) -> int:
    """Let the creatures of this node read their keys again; how many got another."""
    rotated = 0
    for creature in service.engine.list_creatures():
        try:
            rotated += creature.agent.reload_credentials()
        except Exception as exc:  # noqa: BLE001 - the others still reload
            logger.exception(
                "model did not reload its credentials",
                creature_id=creature.creature_id,
                error=str(exc),
            )
    return rotated
