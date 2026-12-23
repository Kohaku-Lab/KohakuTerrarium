"""Leave a session that runs already as it is when it is asked to resume."""

import asyncio
from collections.abc import Mapping
from dataclasses import asdict
from pathlib import Path
from typing import Any

from kohakuterrarium.api.routes.persistence.resume.cluster import (
    ClusterMember,
    workers_of,
)
from kohakuterrarium.studio.persistence.running import (
    ask_workers,
    running_session,
    where_running,
)
from kohakuterrarium.studio.persistence.store import resolve_session_path_in
from kohakuterrarium.terrarium.multi_node.cluster import session_scope
from kohakuterrarium.terrarium.multi_node.service import HOST_NODE

# Member -> the session id and the node it runs as.
Running = Mapping[str, tuple[str, str]]


async def running_members(
    service: Any, members: list[ClusterMember], session_dir: Path
) -> dict[str, tuple[str, str]]:
    """The members of a saved team that run already."""
    await ask_workers(service)
    found: dict[str, tuple[str, str]] = {}
    for member in members:
        path = await asyncio.to_thread(
            resolve_session_path_in, member.file or member.sid, session_dir
        )
        place = await where_running(service, path) if path is not None else None
        if place is not None:
            found[member.sid] = place
    return found


def still_to_resume(
    service: Any, members: list[ClusterMember], running: Running, primary_sid: str
) -> list[ClusterMember]:
    """The members to bring together, each with the node it runs on or resumes on.

    Those whose machine is away are left out while the primary one runs.
    """
    placed = [
        (
            one.model_copy(update={"on_node": running[one.sid][1]})
            if one.sid in running
            else one
        )
        for one in members
    ]
    if primary_sid not in running:
        return placed
    connected = {HOST_NODE, *workers_of(service)}
    return [one for one in placed if one.on_node in connected]


def is_together(
    service: Any, members: list[ClusterMember] | None, running: Running
) -> bool:
    """Whether nothing is left to resume or to join, a session without a team included."""
    if len(members or ()) < 2:
        return True
    if any(one.sid not in running for one in members):
        return False
    team = session_scope(service, running[members[0].sid][0])
    return all(running[one.sid][0] in team for one in members)


async def answer_running(service: Any, path: Path) -> dict[str, Any] | None:
    """The answer to a resume of a session that runs, ``None`` when it does not."""
    session = await running_session(service, path)
    if session is None:
        return None
    is_team = session.has_root or len(session.creatures) > 1
    return {
        "instance_id": session.session_id,
        "type": "terrarium" if is_team else "agent",
        "session_name": session.name,
        "session": asdict(session),
        "on_node": session.home_node,
        "already_running": True,
    }


__all__ = [
    "Running",
    "answer_running",
    "is_together",
    "running_members",
    "still_to_resume",
]
