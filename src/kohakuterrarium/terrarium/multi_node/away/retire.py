"""Stop the copy of a session on a worker that was away while it was resumed."""

import asyncio
from typing import TYPE_CHECKING

from kohakuterrarium.laboratory._internal.client import OperationUnknownError
from kohakuterrarium.terrarium.multi_node.record import record_of, resumed_on
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.multi_node.service import (
        MultiNodeTerrariumService,
    )

logger = get_logger(__name__)

_STOP_SECONDS = 60.0
# How long a copy that could not be stopped is left alone before the next try.
_AGAIN_SECONDS = 60.0


def retire_taken(
    service: "MultiNodeTerrariumService", node_id: str, graph_id: str
) -> bool:
    """Retire a copy whose session was taken without this host: before it started, or by
    another process of this computer. Returns whether that is so."""
    record = record_of(service)
    owner = record.saved_owner(graph_id)
    if owner in ("", node_id) or record.saved_ends(graph_id, node_id) is None:
        return False
    resumed_on(service, graph_id, owner)
    retire_copy(service, node_id, graph_id)
    return True


def retire_copy(
    service: "MultiNodeTerrariumService", node_id: str, graph_id: str
) -> None:
    """Have ``node_id`` stop its copy of a graph another worker goes on with.

    What the copy recorded alone becomes a branch of the session.
    """
    key = (node_id, graph_id)
    if service._host is None or key in service._retiring:
        return
    task = asyncio.get_running_loop().create_task(_retire(service, node_id, graph_id))
    service._retiring[key] = task
    task.add_done_callback(lambda _: service._retiring.pop(key, None))


async def _retire(
    service: "MultiNodeTerrariumService", node_id: str, graph_id: str
) -> None:
    resumed = service._record.resumed[graph_id]
    known = service._record.saved_ends(graph_id, node_id) or resumed.known
    body = {
        "graph_id": graph_id,
        "known": None if known is None else dict(known),
        "label": node_id,
        "title": service._record.saved_title(graph_id),
        "resumed_on": resumed.node,
        "as_part": True,
    }
    try:
        try:
            answer = await _ask(service, node_id, "set_aside", body)
        except OperationUnknownError:
            # A worker before that stops it, and what it recorded stays in its file.
            answer = await _ask(service, node_id, "unload", {"graph_id": graph_id})
    except Exception as exc:
        answer = {"error": str(exc)}
    if "error" in answer:
        logger.warning(
            "a session runs on two workers; the older copy was not stopped",
            session_id=graph_id,
            older=node_id,
            resumed_on=resumed.node,
            reason=str(answer["error"]),
        )
        await asyncio.sleep(_AGAIN_SECONDS)
        return
    logger.info(
        "stopped the older copy of a resumed session",
        session_id=graph_id,
        older=node_id,
        resumed_on=resumed.node,
        saved_as=answer.get("saved_as") or "",
    )


async def _ask(
    service: "MultiNodeTerrariumService", node_id: str, kind: str, body: dict
) -> dict:
    return await service._host.request(
        to_node=node_id,
        namespace="terrarium.session",
        type=kind,
        body=body,
        timeout=_STOP_SECONDS,
    )


__all__ = ["retire_copy", "retire_taken"]
