"""What a session is called, wherever it is shown."""

from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any

from kohakuterrarium.terrarium.creature.naming import graph_members
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium

logger = get_logger(__name__)

_NAMES = ("name", "terrarium_name", "agents")


def name_in_meta(
    meta: Mapping[str, Any], fallback: str, *, creatures: Sequence[Mapping] = ()
) -> str:
    """The display name of a saved session.

    That is its chosen name, else the name of its team, of its only creature in
    ``creatures`` or of its first agent.
    """
    only = str(creatures[0].get("name") or "") if len(creatures) == 1 else ""
    agents = meta.get("agents") or [""]
    return (
        meta.get("name")
        or meta.get("terrarium_name")
        or only
        or str(agents[0] or "")
        or fallback
    )


def shown_name(engine: "Terrarium", graph_id: str, chosen: str = "") -> str:
    """The display name of a running session, also while it starts.

    ``chosen`` is the name it is registered under, if it is.
    """
    if chosen:
        return chosen
    saved = {}
    store = engine._session_stores.get(graph_id)
    if store is None:
        store = engine._restoring_stores.get(graph_id)
    try:
        if store is not None:
            saved = {key: store.meta.get(key) for key in _NAMES}
    except Exception as exc:  # noqa: BLE001 - its creatures have names too
        logger.debug("session name unreadable", session_id=graph_id, error=str(exc))
    names = [creature.name for creature in graph_members(engine, graph_id)]
    return name_in_meta(
        saved,
        next((name for name in names if name), graph_id),
        creatures=[{"name": name} for name in names],
    )


__all__ = ["name_in_meta", "shown_name"]
