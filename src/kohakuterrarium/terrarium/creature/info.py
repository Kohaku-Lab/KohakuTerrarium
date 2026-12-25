"""Describe the creature that an agent of an engine runs, and what it may ask of KT."""

import asyncio
import os
from pathlib import Path
from typing import Any

from kohakuterrarium.modules.plugin.creature import (
    UNKNOWN,
    CreatureInfo,
    DriveInfo,
    SessionInfo,
)
from kohakuterrarium.terrarium.creature.naming import first_name
from kohakuterrarium.terrarium.drive.models import (
    ActorRef,
    DriveAssignment,
    DriveRecord,
)
from kohakuterrarium.terrarium.drive.requests import DriveQuery
from kohakuterrarium.terrarium.drive.standing import stop_text
from kohakuterrarium.terrarium.tools.hooks import known_sessions
from kohakuterrarium.utils.config_dir import MIRRORED_SESSIONS, saved_sessions_dir
from kohakuterrarium.utils.moved import first_at
from kohakuterrarium.utils.project_key import project_key


def creature_info(engine: Any, agent: Any, working_dir: Path) -> CreatureInfo | None:
    """The creature of ``engine`` that ``agent`` runs, if it is one (blocking)."""
    creature = _creature_of(engine, agent)
    if creature is None:
        return None
    name, called = first_name(creature), creature.name
    built_from = creature.config_ref or creature.source_ref
    ref = _whole(built_from) if built_from else creature.config_name or name
    return CreatureInfo(name, ref, project_key(working_dir), working_dir, called)


def _creature_of(engine: Any, agent: Any) -> Any | None:
    return next((c for c in engine.list_creatures() if c.agent is agent), None)


async def sessions_known(
    engine: Any, agent: Any, session_ids: list[str]
) -> dict[str, SessionInfo]:
    """What became of these sessions; the host of a laboratory answers when there is one."""
    link = getattr(engine, "_sessions_link", None)
    if link is not None:
        rows = await link.known(session_ids)
    else:
        rows = await asyncio.to_thread(
            known_sessions, _session_folders(engine, agent), session_ids
        )
    return {
        one: SessionInfo(
            one,
            str(row.get("state") or UNKNOWN),
            bool(row.get("hidden")),
            str(row.get("given_by") or ""),
        )
        for one, row in rows.items()
    }


def _session_folders(engine: Any, agent: Any) -> list[Path]:
    """The folder of the agent's own session, that of its engine and that of KT."""
    folders = [saved_sessions_dir()]
    if engine.session_dir:
        folders.insert(0, Path(engine.session_dir))
    if (store := getattr(agent, "session_store", None)) is not None:
        own = Path(store.path).parent
        folders.insert(0, own.parent if own.name == MIRRORED_SESSIONS else own)
    return list(dict.fromkeys(Path(os.path.realpath(one)) for one in folders))


async def drives_known(engine: Any, agent: Any) -> list[DriveInfo]:
    """The Drives that the creature of ``agent`` works on, oldest first."""
    creature, runtime = _creature_of(engine, agent), engine.drives
    if creature is None or runtime is None:
        return []
    manager = runtime.peek_manager(creature.graph_id)
    if manager is None:
        return []
    found = []
    for record in await manager.list_drives(DriveQuery()):
        assignment = await manager.get_assignment(record.drive_id)
        if _works_on(creature.creature_id, record, assignment):
            stop = (await manager.standing(record)).stopped
            found.append(_told(record, stop_text(stop.to_dict() if stop else None)))
    return sorted(found, key=lambda one: one.created)


def _works_on(
    creature_id: str, record: DriveRecord, assignment: DriveAssignment | None
) -> bool:
    """Whether a Drive is the creature's: given to it, or its own and nobody's work."""
    if assignment is not None and assignment.assignee_creature_id:
        return assignment.assignee_creature_id == creature_id
    return record.owner == ActorRef("creature", creature_id)


def _told(record: DriveRecord, stopped: str) -> DriveInfo:
    return DriveInfo(
        drive_id=record.drive_id,
        kind=record.kind,
        title=record.title,
        status=record.status.value,
        objective=str(record.spec.get("objective") or ""),
        stopped=stopped,
        created=record.created_at.timestamp(),
        changed=record.updated_at.timestamp(),
    )


def _whole(ref: str) -> str:
    """``ref``, a path in it as the same one from every folder and after a move."""
    if ref.startswith("@") or not os.path.exists(ref):
        return ref
    return str(first_at(os.path.abspath(ref)))


__all__ = ["creature_info", "drives_known", "sessions_known"]
