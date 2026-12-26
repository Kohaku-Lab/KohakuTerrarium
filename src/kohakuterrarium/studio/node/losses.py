"""What would be lost if the process of the creatures ended now, though its sessions come
back at once: the reason why it does not restart by itself, and what a user is told."""

import asyncio
import time
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from typing import Any

from kohakuterrarium.core.agent.turn.later import is_later
from kohakuterrarium.external.types import is_guest
from kohakuterrarium.modules.trigger.scheduler import SchedulerTrigger
from kohakuterrarium.packages.in_use import old_code
from kohakuterrarium.studio.node import browser, computer, media
from kohakuterrarium.studio.node.attach.terminal import open_terminals
from kohakuterrarium.studio.node.attach.user_lines import running_lines
from kohakuterrarium.studio.sessions.live.after_start import still_coming
from kohakuterrarium.terrarium.creature.ops import agent_live_job_ids
from kohakuterrarium.terrarium.service.node.jobs import jobs_of
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

TURN = "turn"
COMMAND = "command"
TERMINAL = "terminal"
LINE = "line"
BROWSER = "browser"
COMPUTER = "computer"
MCP = "mcp"
PLUGIN = "plugin"
UNSAVED = "unsaved"
TIME = "time"
JOB = "job"
UNKNOWN = "unknown"

# A time of day that comes while nothing runs is left out.
_SOON_SECONDS = 60.0


@dataclass(frozen=True)
class Loss:
    """One thing that ends: its ``kind``, whose it is, and which one where that has a name.

    ``why`` says it for the log.
    """

    kind: str
    creature: str = ""
    name: str = ""
    why: str = ""

    def __str__(self) -> str:
        return f"{self.creature}: {self.why}" if self.creature else self.why


@node_op("node.losses")
async def tell_losses(service: Any) -> list[dict[str, Any]]:
    """What a restart of this node's process ends for good, one row each."""
    return [asdict(one) for one in losses(service.engine)]


@node_op("node.old_code")
async def tell_old_code(service: Any) -> dict[str, list[str]]:
    """The ``packages`` and ``libraries`` whose former code this process still runs."""
    return await asyncio.to_thread(old_code)


def losses(engine: Any) -> list[Loss]:
    """What would be lost with the process of ``engine``."""
    found = [Loss(JOB, why=why) for why in _under_way(engine)]
    for creature in engine.list_creatures():
        try:
            found += _of_creature(engine, creature)
        except Exception as exc:
            logger.warning("a creature cannot be judged", error=str(exc))
            found.append(Loss(UNKNOWN, creature.name, why="nobody can tell"))
    found += (
        Loss(TERMINAL, name, why="an open terminal") for name in open_terminals(engine)
    )
    found += (
        Loss(LINE, name, line, "a command of the user")
        for name, line in running_lines(engine)
    )
    return found


def _under_way(engine: Any) -> Iterator[str]:
    if still_coming():
        yield "sessions that come back"
    if computer.is_setting_up():
        yield "a place for computers that is set up"
    if browser.is_setting_up():
        yield "a browser that is fetched"
    if media.is_setting_up():
        yield "what opens sounds and videos is fetched"
    if any(job.finished_at is None for job in jobs_of(engine).list()):
        yield "a job"


def _of_creature(engine: Any, creature: Any) -> Iterator[Loss]:
    agent, name = creature.agent, creature.name
    if is_guest(agent):
        # Its program runs outside KT, waits for it and takes its seat again.
        return
    works = agent.is_processing
    if works:
        yield Loss(TURN, name, why="work")
    elif agent_live_job_ids(agent):
        yield Loss(COMMAND, name, why="work")
    inbox = agent._event_inbox
    if inbox or agent.reads_later.will_read or not all(map(_is_for_later, inbox.aside)):
        yield Loss(TURN, name, why="a message that waits")
    if (compact := agent.compact_manager) is not None and compact.is_compacting:
        yield Loss(TURN, name, why="compaction")
    if creature.graph_id not in engine._session_stores:
        yield Loss(UNSAVED, name, why="a session that is not saved")
    if any(map(_comes_soon, agent.trigger_manager.sources())):
        yield Loss(TIME, name, why="a time that comes in a moment")
    if (mcp := getattr(agent, "_mcp_manager", None)) is not None:
        for server in sorted(mcp.used_programs):
            yield Loss(MCP, name, server, "an MCP server that was used")
    if agent.plugins is not None:
        for plugin in agent.plugins.awake():
            kind = plugin if plugin in (BROWSER, COMPUTER) else PLUGIN
            yield Loss(kind, name, plugin, f"the plugin {plugin}")


def _is_for_later(envelope: Any) -> bool:
    return is_later(envelope.event)


def _comes_soon(trigger: Any) -> bool:
    at = trigger.next_at() if isinstance(trigger, SchedulerTrigger) else None
    return at is not None and at - time.time() < _SOON_SECONDS


__all__ = ["Loss", "losses", "tell_losses", "tell_old_code"]
