"""The whole status of creatures on workers, of which a host itself knows only a part."""

from collections.abc import Collection, Mapping
from functools import partial
from typing import Any

from kohakuterrarium.studio.sessions.registry import meta_for
from kohakuterrarium.terrarium.multi_node.routing import graph_homes
from kohakuterrarium.terrarium.multi_node.soon import ask_soon
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)


async def statuses_elsewhere(
    service: Any, session_ids: Collection[str]
) -> dict[str, dict[str, Any]]:
    """By creature id, what the workers of these sessions say of their creatures now.

    A late worker says what it said last; those of one that never did are missing. The folder of a
    session whose first creature works elsewhere now is noted.
    """
    workers = set(getattr(service, "connected_nodes", tuple)())
    homes = graph_homes(service) if workers else {}
    asked = [(one, homes[one]) for one in session_ids if homes.get(one) in workers]
    answers = await ask_soon(
        service,
        [
            (
                node,
                ("sessions.get", one),
                partial(
                    service.node_call, "sessions.get", {"session_id": one}, node=node
                ),
            )
            for one, node in asked
        ],
    )
    known = meta_for(service)
    found: dict[str, dict[str, Any]] = {}
    for (session_id, node), (_node, answer) in zip(asked, answers):
        if isinstance(answer, BaseException):
            logger.debug("no whole status", node=node, error=str(answer))
            continue
        for status in answer["creatures"]:
            found[status["creature_id"]] = {**status, "home_node": node}
        if (meta := known.get(session_id)) is not None:
            lead = found.get(meta.get("creature_id")) or {}
            meta["pwd"] = lead.get("pwd") or meta.get("pwd", "")
    return found


def filled(row: dict[str, Any], status: Mapping[str, Any] | None) -> dict[str, Any]:
    """``row`` with everything ``status`` says; a model it does not name stays."""
    if status is None:
        return row
    models = {
        key: row[key]
        for key in ("model", "llm_name")
        if row.get(key) and not status.get(key)
    }
    return {**row, **status, **models}


__all__ = ["filled", "statuses_elsewhere"]
