"""What a node may still do by itself, or would lose, if its process ended now."""

import asyncio
import inspect
import site
import sys
import sysconfig
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import kohakuterrarium
from kohakuterrarium.external.types import is_guest
from kohakuterrarium.core.agent.turn.later import is_later
from kohakuterrarium.modules.trigger.channel import ChannelTrigger
from kohakuterrarium.studio.gems.saved import gems_folder, saved_gems
from kohakuterrarium.studio.node import browser, computer, media
from kohakuterrarium.studio.sessions.live.after_start import still_coming
from kohakuterrarium.studio.symbionts.record import present_symbionts
from kohakuterrarium.studio.symbionts.saved import symbionts_folder
from kohakuterrarium.terrarium.creature.ops import agent_live_job_ids
from kohakuterrarium.terrarium.drive.models import DriveStatus
from kohakuterrarium.terrarium.drive.requests import DriveQuery
from kohakuterrarium.terrarium.service.node.jobs import jobs_of
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

# Only a user or a creature that works moves a Drive on from any other state.
_MOVING = frozenset({DriveStatus.ACTIVE, DriveStatus.WAITING, DriveStatus.BLOCKED})
_KT = Path(kohakuterrarium.__file__).resolve().parent
_LIBRARIES = {
    Path(folder).resolve()
    for folder in (
        sys.prefix,
        sys.base_prefix,
        site.getusersitepackages(),
        *sysconfig.get_paths().values(),
    )
}


@node_op("node.stays_for")
async def stays_for(service: Any) -> list[str]:
    """Why the process of this node has to go on; empty when nothing would be missed."""
    engine = service.engine
    found = await asyncio.to_thread(_managers, engine.session_dir)
    if still_coming():
        found.append("sessions that come back")
    if computer.is_setting_up():
        found.append("a place for computers that is set up")
    if browser.is_setting_up():
        found.append("a browser that is fetched")
    if media.is_setting_up():
        found.append("what opens sounds and videos is fetched")
    if any(job.finished_at is None for job in jobs_of(engine).list()):
        found.append("a job")
    if await _moving_drives(engine):
        found.append("a drive")
    for creature in engine.list_creatures():
        try:
            whys = list(_of_creature(engine, creature))
        except Exception as exc:
            logger.warning("a creature cannot be judged", error=str(exc))
            whys = ["nobody can tell"]
        found += (f"{creature.name}: {why}" for why in whys)
    return found + _tasks_of_others()


def _managers(session_dir: str | Path | None) -> list[str]:
    """Gems, also resting ones, and Symbionts, also away (requires blocking)."""
    if not session_dir:
        return []
    folder = Path(session_dir)
    found = ["a Gems"] if saved_gems(gems_folder(folder)) else []
    if present_symbionts(symbionts_folder(folder)):
        found.append("a Symbiont")
    return found


async def _moving_drives(engine: Any) -> bool:
    runtime = engine._drive_runtime
    if runtime is None:
        return False
    query = DriveQuery(statuses=_MOVING, limit=1)
    for manager in runtime._registry.all_managers():
        if await manager.list_drives(query):
            return True
    return False


def _of_creature(engine: Any, creature: Any) -> Iterator[str]:
    agent = creature.agent
    if is_guest(agent):
        yield "a guest"
        return
    if agent.is_processing or agent_live_job_ids(agent):
        yield "work"
    inbox = agent._event_inbox
    if inbox or agent.reads_later.will_read or not all(map(_is_for_later, inbox.aside)):
        yield "a message that waits"
    if (compact := agent.compact_manager) is not None and compact.is_compacting:
        yield "compaction"
    if creature.graph_id not in engine._session_stores:
        yield "a session that is not saved"
    # A channel only brings what another creature sends.
    if any(
        not isinstance(one, ChannelTrigger) for one in agent.trigger_manager.sources()
    ):
        yield "a trigger"
    if not _is_ours(inspect.getfile(type(agent.input))):
        yield "an input of its own"
    if (mcp := getattr(agent, "_mcp_manager", None)) is not None and mcp.servers:
        yield "an MCP server"
    if agent.plugins is not None:
        yield from (f"the plugin {name}" for name in agent.plugins.awake())


def _is_for_later(envelope: Any) -> bool:
    return is_later(envelope.event)


def _tasks_of_others() -> list[str]:
    """Tasks that still run and are neither of KT nor of a library: those of packages."""
    others = asyncio.all_tasks() - {asyncio.current_task()}
    codes = (getattr(one.get_coro(), "cr_code", None) for one in others)
    files = {code.co_filename for code in codes if code is not None}
    return [
        f"a task of {Path(file).name}"
        for file in sorted(files)
        if not _is_ours(file) and not _is_library(file)
    ]


def _is_ours(file: str) -> bool:
    return Path(file).resolve().is_relative_to(_KT)


def _is_library(file: str) -> bool:
    path = Path(file).resolve()
    return file.startswith("<") or any(path.is_relative_to(one) for one in _LIBRARIES)


__all__ = ["stays_for"]
