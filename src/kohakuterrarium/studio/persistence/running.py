"""Find a saved session among those that run, so that it is not resumed twice."""

from pathlib import Path
from typing import Any

from kohakuterrarium.session.files import same_session
from kohakuterrarium.studio.node.sessions.here import running_here
from kohakuterrarium.studio.persistence.viewer.paths import normalize_session_stem
from kohakuterrarium.studio.sessions.handles import Session
from kohakuterrarium.studio.sessions.lifecycle import get_session_async
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.studio.sessions.rejoined import learn_sessions
from kohakuterrarium.terrarium.multi_node.routing import graph_homes
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


async def ask_workers(service: Any) -> None:
    """Read again what the connected workers run; without an answer the last one holds."""
    if not getattr(service, "connected_nodes", tuple)():
        return
    try:
        await service.list_creatures()
    except Exception as exc:  # noqa: BLE001 - the resume itself tells what is wrong
        logger.warning("sessions on workers not read", error=str(exc))


async def where_running(service: Any, path: Path) -> tuple[str, str] | None:
    """The session id and the node of the saved session ``path`` when it runs.

    Goes by the last answer of the workers. One that is away does not count.
    """
    here = running_here(service, path)
    if here is not None:
        return here
    workers = getattr(service, "connected_nodes", tuple)()
    if not workers:
        return None
    known = meta_for(service)
    names = [normalize_session_stem(path)]
    names += [
        one
        for one in known
        if (source := known[one].get("resumed_from")) and same_session(source, path)
    ]
    homes = graph_homes(service)
    for graph_id in names:
        node = homes.get(graph_id)
        if node in workers:
            if graph_id not in known:
                await learn_sessions(service, node)
            return graph_id, node
    return None


async def running_session(service: Any, path: Path) -> Session | None:
    """The running session of a saved file, here or on a worker; ``None`` for none.

    For a member of a team it is the session of the team.
    """
    await ask_workers(service)
    found = await where_running(service, path)
    if found is None or found[0] not in meta_for(service):
        return None
    return await get_session_async(service, found[0])


__all__ = ["ask_workers", "running_session", "where_running"]
