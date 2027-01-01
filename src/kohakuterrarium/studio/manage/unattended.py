"""Sessions that nobody sits in front of: nothing in them waits for an approval."""

from collections.abc import Mapping
from typing import Any

from kohakuterrarium.external.types import is_guest
from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.terrarium.creature.modules import (
    agent_toggle_plugin,
)
from kohakuterrarium.utils.logging import get_logger

logger = get_logger(__name__)

STARTED_BY = "started_by"
GATE = "permgate"


def started_by(store: Any) -> dict[str, Any]:
    """Who started the session of ``store``: kind, id, name and call; empty for a user's."""
    if store is None:
        return {}
    try:
        mark = store.meta.get(STARTED_BY)
    except Exception:  # noqa: BLE001 - a closed store names nobody
        return {}
    return mark if isinstance(mark, dict) else {}


def asks_first(creature: Any) -> bool | None:
    """Whether the approval gate of a creature is on; ``None`` for one without a gate, and
    for a Gems, which never asks."""
    if _is_gem(creature):
        return None
    plugins = getattr(creature.agent, "plugins", None)
    if is_guest(creature) or plugins is None or plugins.get_plugin(GATE) is None:
        return None
    return bool(plugins.is_enabled(GATE))


def _is_gem(creature: Any) -> bool:
    """Whether its session is the one a Gems lives in; those a Gems started name a call."""
    mark = started_by(getattr(creature.agent, "session_store", None))
    return mark.get("kind") == "gem" and not mark.get("call")


def mark_of(kind: str, manager: str, call: str, *, name: str = "") -> dict[str, Any]:
    """What a session keeps of the manager that started it."""
    return {"kind": kind, "id": manager, "name": name, "call": call, "seen": []}


async def mark_started(
    store: Any,
    kind: str,
    manager: str,
    call: str,
    *,
    name: str = "",
    about: Mapping[str, Any] | None = None,
) -> None:
    """Write down who started the session of ``store``, and what else is ``about`` it."""
    mark = {**(about or {}), **mark_of(kind, manager, call, name=name)}
    await store.run(store.meta.__setitem__, STARTED_BY, mark)


async def clear_started(store: Any) -> None:
    """Make the session of ``store`` one of the user."""
    await store.run(store.meta.__setitem__, STARTED_BY, {})


async def ungate(service: Any, session_id: str) -> None:
    """Switch the approval gate off, once per creature of a started session.

    A creature is remembered, so a gate the user switches on again stays on.
    """
    engine = as_engine(service)
    store = engine._session_stores.get(session_id)
    mark = started_by(store) if store is not None else {}
    if not mark:
        return
    seen = list(mark.get("seen") or [])
    new = [
        creature
        for creature in engine.list_creatures()
        if creature.graph_id == session_id and creature.creature_id not in seen
    ]
    for creature in new:
        plugins = getattr(creature.agent, "plugins", None)
        if plugins is not None and plugins.is_enabled(GATE):
            try:
                await agent_toggle_plugin(creature.agent, GATE, False, by_hand=False)
            except Exception as exc:  # noqa: BLE001 - it then asks, and nobody answers
                logger.warning(
                    "Approval gate stays on in a session without a user",
                    creature=creature.name,
                    error=str(exc),
                )
        seen.append(creature.creature_id)
    if new:
        await store.run(store.meta.__setitem__, STARTED_BY, {**mark, "seen": seen})


__all__ = [
    "GATE",
    "STARTED_BY",
    "asks_first",
    "clear_started",
    "mark_of",
    "mark_started",
    "started_by",
    "ungate",
]
