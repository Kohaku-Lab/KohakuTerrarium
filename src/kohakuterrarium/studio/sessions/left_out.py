"""Use what was left out of a session from elsewhere, on whichever machines it runs."""

import asyncio
from collections.abc import Collection, Mapping
from pathlib import Path
from typing import Any

from kohakuterrarium.session.machines.holder import TEAM_KEY
from kohakuterrarium.session.own.parts import OWN_PARTS
from kohakuterrarium.session.readonly.metadata import read_session_meta
from kohakuterrarium.studio.node.sessions.here import ask_here, is_session_here
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.multi_node.routing import graph_homes
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


async def use_all_parts(service: Any, session_id: str, open_saved: Any) -> str:
    """Load a session again with all that its file names, and give its id.

    ``open_saved`` resumes a file on a machine, or where its team was. Raises
    :class:`ConflictError` while one of its creatures works, before anything stops.
    """
    team = _team_of(service, session_id)
    homes = graph_homes(service) if len(team) > 1 or not _here(service, team) else {}
    if not homes:
        answer = await ask_here(
            service, "sessions.use_all_parts", session_id=session_id
        )
        return answer["session_id"]
    for graph in sorted(team):
        if _here(service, {graph}):
            await ask_here(service, "sessions.allow_parts", session_id=graph)
        elif node := homes.get(graph):
            asked = {"session_id": graph}
            await service.node_call("sessions.allow_parts", asked, node=node)
    path = service.mirror.path_of(session_id)
    meta = await asyncio.to_thread(read_session_meta, path, keys=(TEAM_KEY,))
    node = homes.get(session_id)
    await lifecycle.stop_session(service, session_id)
    await open_saved(service, path, None if meta.get(TEAM_KEY) else node)
    return session_id


async def known_there(service: Any, path: Path) -> list[str]:
    """The parts of a saved session that the connected workers which ran it know."""
    if not (nodes := getattr(service, "connected_nodes", tuple)()):
        return []
    meta = await asyncio.to_thread(read_session_meta, path, keys=(OWN_PARTS,))
    said = meta.get(OWN_PARTS)
    if not isinstance(said, Mapping) or not said:
        return []
    known: set[str] = set()
    asked = [asyncio.ensure_future(_sealed_by(service, one, said)) for one in nodes]
    try:
        for answer in asyncio.as_completed(asked):
            known |= set(await answer)
            if known >= set(said):
                break  # nothing is left that a slower one could know
    finally:
        for task in asked:
            task.cancel()
    return sorted(known)


async def _sealed_by(
    service: Any, node: str, said: Mapping[str, Any]
) -> Collection[str]:
    try:
        asked = {"said": dict(said)}
        return await service.node_call("sessions.sealed_parts", asked, node=node)
    except Exception as exc:
        # An older worker does not say; the user can.
        logger.info("A worker does not say what it knows", node=node, error=str(exc))
        return ()


def _team_of(service: Any, session_id: str) -> set[str]:
    return record_of(service).team_of(service, session_id)


def _here(service: Any, graphs: Collection[str]) -> bool:
    return all(is_session_here(service, graph) for graph in graphs)


__all__ = ["known_there", "use_all_parts"]
