"""Sessions that a worker is starting, which the host has no metadata of yet.

Whoever wants to stop or rename one does not have to wait until its start is over.
"""

from typing import TYPE_CHECKING, Any

from kohakuterrarium.errors import EndedMeanwhileError
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.terrarium.multi_node.names import is_here
from kohakuterrarium.terrarium.multi_node.routing import resolve_graph_home
from kohakuterrarium.terrarium.multi_node.service import MultiNodeTerrariumService
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.service.service import TerrariumService

logger = get_logger(__name__)

# Sessions that were stopped after their start and before the host heard of its end.
_stopped: set[str] = set()


async def learn_start(service: "TerrariumService", session_id: str) -> None:
    """Have metadata of ``session_id`` if a connected worker has it and is starting it."""
    metas = meta_for(service)
    if session_id in metas or not isinstance(service, MultiNodeTerrariumService):
        return
    if is_here(service, graph_id=session_id):
        return
    try:
        node = await resolve_graph_home(service, session_id)
        graph = await service.service_for(node).get_graph(session_id)
    except (KeyError, TimeoutError):
        return
    if graph is None:
        return
    path, conversation_id = await saved_there(service, node, session_id)
    metas.setdefault(
        session_id,
        {
            "name": "",
            "on_node": node,
            "creature_ids": sorted(graph.creature_ids),
            "remote_session_path": path,
            "conversation_id": conversation_id,
            "starting": True,
        },
    )


async def saved_there(
    service: "TerrariumService", node: str, session_id: str
) -> tuple[str, str]:
    """The session file that ``node`` has open for a session, and its conversation id.

    Both are empty when that cannot be known.
    """
    if (host := getattr(service, "_host", None)) is None:
        return "", ""
    try:
        response = await host.request(
            to_node=node,
            namespace="terrarium.session",
            type="stores",
            body={"session_id": session_id},
            timeout=30.0,
        )
    except Exception as exc:  # noqa: BLE001 - the session runs without it
        logger.warning(
            "Failed to discover remote session store",
            session_id=session_id,
            error=str(exc),
        )
        return "", ""
    stores = response.get("stores") if isinstance(response, dict) else None
    if not isinstance(stores, list) or not stores:
        return "", ""
    one = stores[0]
    return str(one.get("path") or ""), str(one.get("conversation_id") or "")


def stopped_there(session_id: str, entry: dict[str, Any], removed: set[str]) -> None:
    """Note that a session was stopped, if whoever starts it does not know of it."""
    if entry.get("starting") and removed:
        _stopped.add(session_id)


def started_as(service: "TerrariumService", session_id: str, name: str) -> str:
    """What a session is called whose start is over: ``name`` unless it was renamed.

    Raises :class:`EndedMeanwhileError` when it was stopped meanwhile.
    """
    if session_id in _stopped:
        _stopped.discard(session_id)
        raise EndedMeanwhileError("stopped")
    return (meta_for(service).get(session_id) or {}).get("name") or name


__all__ = ["learn_start", "saved_there", "started_as", "stopped_there"]
