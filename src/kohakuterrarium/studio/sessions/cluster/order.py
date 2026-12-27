"""The order the user gives the creatures and the channels of a session.

Every part of a team on several machines keeps the whole of it, so that it stays with
whichever of them goes on alone.
"""

from collections.abc import Mapping, Sequence
from typing import Any

from kohakuterrarium.studio.node.sessions.here import (
    ask_here,
    is_session_here,
    order_here,
)
from kohakuterrarium.studio.sessions.cluster.fold import home_member, sid_to_primary
from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.studio.sessions.remote_meta import is_away
from kohakuterrarium.terrarium.multi_node.cluster import session_scope
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.terrarium.session.own_order import (
    Order,
    joined_order,
    order_in,
    write_order,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


def order_of(service: Any, session_id: str) -> Order:
    """The order of a session with its team, as it was written."""
    return joined_order(
        (
            order_here(service, part)
            if is_session_here(service, part)
            else order_in(meta_for(service).get(part) or {})
        )
        for part in _parts(service, session_id)
    )


async def set_order(
    service: Any, session_id: str, changes: Mapping[str, Sequence[str]]
) -> Order:
    """Keep the order of the creatures or the channels, or of both; the order it has now.

    ``KeyError`` when no part of the session runs on a machine that is there.
    """
    known = meta_for(service)
    kept = False
    for part in _parts(service, session_id):
        args = {"session_id": part, "changes": dict(changes)}
        if is_session_here(service, part):
            await ask_here(service, "sessions.set_order", **args)
        elif (meta := known.get(part)) is None or not meta.get("on_node"):
            continue
        elif is_away(service, meta):
            continue
        else:
            try:
                await service.node_call(
                    "sessions.set_order", args, node=meta["on_node"]
                )
            except NodeOperationError:
                logger.info("the machine keeps no order", node=meta["on_node"])
            write_order(meta, changes)
        kept = True
    if not kept:
        raise KeyError(f"session {session_id!r} not found")
    return order_of(service, session_id)


def _parts(service: Any, session_id: str) -> list[str]:
    """The sessions that are one team with ``session_id``, first the one whose order counts."""
    first = home_member(service, sid_to_primary(service).get(session_id, session_id))
    return sorted(
        session_scope(service, session_id), key=lambda one: (one != first, one)
    )


__all__ = ["order_of", "set_order"]
