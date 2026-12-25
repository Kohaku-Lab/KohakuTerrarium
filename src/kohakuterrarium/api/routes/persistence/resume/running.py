"""Leave a session that runs already as it is when it is asked to resume."""

import asyncio
from collections.abc import Callable, Mapping
from dataclasses import asdict
from pathlib import Path
from typing import Any

from kohakuterrarium.api.routes.persistence.lists.kept import raised_now
from kohakuterrarium.api.routes.persistence.resume.cluster import ClusterMember
from kohakuterrarium.studio.node.sessions.here import ask_here
from kohakuterrarium.studio.persistence.resume.running import (
    ask_workers,
    running_session,
    where_running,
)
from kohakuterrarium.studio.persistence.store import resolve_session_path_in
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.terrarium.multi_node.cluster import session_scope

# Member -> the session id and the node it runs as.
Running = Mapping[str, tuple[str, str]]


async def running_members(
    service: Any, members: list[ClusterMember], session_dir: Path
) -> dict[str, tuple[str, str]]:
    """The members of a saved team that run already."""
    paths: dict[str, Path] = {}
    for member in members:
        path = await asyncio.to_thread(
            resolve_session_path_in, member.file or member.sid, session_dir
        )
        if path is not None:
            paths[member.sid] = path
    await ask_workers(service, paths.values())
    places = {sid: await where_running(service, path) for sid, path in paths.items()}
    return {sid: place for sid, place in places.items() if place is not None}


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


async def answer_raised(
    service_factory: Callable[[], Any], path: Path, session_dir: Path
) -> dict[str, Any] | None:
    """The answer to a resume of a trial or a keeper of Studio, which loads its own.

    ``None`` for every other session.
    """
    raised = await asyncio.to_thread(raised_now, session_dir)
    if normalize_session_stem(path) not in raised:
        return None
    service = service_factory()
    if (answer := await answer_running(service, path)) is not None:
        return answer
    await ask_here(service, "raising.load_saved", path=str(path))
    return await answer_running(service, path)


__all__ = [
    "Running",
    "answer_raised",
    "answer_running",
    "is_together",
    "running_members",
]
