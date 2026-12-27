"""Which creature a bud comes from, and the folder it was given (requires blocking)."""

import os
from dataclasses import asdict, dataclass, replace
from typing import Any

from kohakuterrarium.core.host_resources import engine_of
from kohakuterrarium.terrarium.budding.folder import OwnFolder
from kohakuterrarium.terrarium.budding.words import SOURCE, copy_gone
from kohakuterrarium.terrarium.creature.naming import graph_members, record_key


@dataclass(frozen=True)
class Descent:
    """The original of a bud: its record key, what it was called, and since when.

    ``own`` is the copy of the project that the bud works in, if it has one; it belongs
    to the bud of the session ``session``, and not to one of a copy of that session.
    """

    of: str
    name: str
    at: float
    session: str = ""
    own: OwnFolder | None = None


def _key(bud: str) -> str:
    return f"{bud}:bud"


def keep_descent(store: Any, bud: str, descent: Descent) -> None:
    """Write down where the creature recorded as ``bud`` comes from."""
    store.state[_key(bud)] = asdict(descent)


async def tell_copy_gone(
    creature: Any, store: Any, new: OwnFolder | None, folder: str
) -> None:
    """Tell a bud that came back and whose copy was deleted where it works now: in the
    ``new`` copy, or without one in ``folder``."""
    descent = creature.descent
    if descent is None or descent.own is None:
        return
    if new is None and os.path.isdir(descent.own.root):
        return
    text = copy_gone(descent.own, new, folder)
    creature.agent.add_slip(
        text, source=SOURCE, key="copy", in_summary=True, any_branch=True
    )
    creature.descent = replace(descent, own=new)
    await store.run(keep_descent, store, record_key(creature), creature.descent)


def graph_original(creature: Any) -> Any | None:
    """The creature that ``creature`` is a bud of, while it is in the same graph."""
    engine, descent = engine_of(creature), creature.descent
    if descent is None or engine is None:
        return None
    for one in graph_members(engine, creature.graph_id):
        if one is not creature and record_key(one) == descent.of:
            return one
    return None


def bud_of(creature: Any) -> dict[str, str] | None:
    """For a client: the ``creature_id`` (empty when gone) and ``name`` of the original."""
    if getattr(creature, "descent", None) is None:
        return None
    original = graph_original(creature)
    if original is None:
        return {"creature_id": "", "name": creature.descent.name}
    return {"creature_id": original.creature_id, "name": original.name}


def read_descent(store: Any, bud: str) -> Descent | None:
    """Where the creature recorded as ``bud`` comes from; None when it is no bud."""
    begun = store.beginning_of(bud)
    raw = store.state.get(_key(bud))
    if not isinstance(raw, dict):
        return None if begun is None else Descent(begun.of, begun.of, 0.0)
    own = raw.get("own")
    return Descent(
        # A copy of the session may have the original under another name.
        begun.of if begun is not None else str(raw.get("of") or ""),
        str(raw.get("name") or ""),
        float(raw.get("at") or 0.0),
        str(raw.get("session") or ""),
        OwnFolder(**own) if isinstance(own, dict) else None,
    )


__all__ = [
    "Descent",
    "bud_of",
    "graph_original",
    "keep_descent",
    "read_descent",
    "tell_copy_gone",
]
