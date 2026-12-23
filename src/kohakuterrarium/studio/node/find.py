"""Resolve the creature a client addresses by engine id or by name."""

from typing import TYPE_CHECKING

from kohakuterrarium.studio._runtime import as_engine
from kohakuterrarium.terrarium.creature.naming import graph_members
from kohakuterrarium.terrarium.graph.identity import creature_name_aliases

if TYPE_CHECKING:
    from kohakuterrarium.terrarium import TerrariumService


def find_addressed(service: "TerrariumService", session_id: str, name: str):
    """Resolve what a conversation client calls ``name``.

    Such a client keys its tabs by shown names, so the creature shown as
    ``name`` comes before one that has it as its id and was once called that.
    """
    engine = as_engine(service)
    topology = getattr(engine, "_topology", None)
    if topology is not None:
        members = graph_members(engine, session_id)
        shown = [c for c in members if c.name == name]
        gave_up = any(
            c.creature_id == name
            and c.name != name
            and name in creature_name_aliases(c)
            for c in members
        )
        if gave_up and len(shown) == 1:
            return shown[0]
    return find_creature(engine, session_id, name)


def find_creature(service: "TerrariumService", session_id: str, name_or_id: str):
    """Resolve a creature by either its ``creature_id`` *or* its display name.

    The engine's namespace is creature_id (``alice_abc12345``), but the
    frontend often sends display names (``alice``, ``root``) because
    those are what users + tab labels see.  This helper tries the
    engine's exact-id lookup first, then matches ``creature.name`` within the
    given session, then a name or id the creature had earlier, and finally — when the
    caller asks for the literal string ``"root"`` — falls back to the
    creature flagged ``is_privileged=True`` in the target session.

    ``session_id == "_"`` means "any session" — the resolver scans every
    creature in the engine.  Used by the standalone-agent WS path
    (``/ws/sessions/_/creatures/{cid}/chat``) where the frontend
    doesn't track a session_id.

    Raises :class:`KeyError` if no creature matches.
    """
    engine = as_engine(service)
    try:
        c = engine.get_creature(name_or_id)
    except KeyError:
        c = None
    if c is not None and (
        session_id == "_" or getattr(c, "graph_id", session_id) == session_id
    ):
        return c

    if session_id == "_":
        list_all = getattr(engine, "list_creatures", None)
        candidates = [cc.creature_id for cc in list_all()] if callable(list_all) else []
    else:
        candidates = []
        list_graphs = getattr(engine, "list_graphs", None)
        if callable(list_graphs):
            for graph in list_graphs():
                if graph.graph_id == session_id:
                    candidates = list(graph.creature_ids)
                    break
    earlier = []
    for cid in candidates:
        try:
            cand = engine.get_creature(cid)
        except KeyError:
            continue
        if cand.name == name_or_id:
            return cand
        if name_or_id in creature_name_aliases(cand):
            earlier.append(cand)
    # A client that has not seen a rename still addresses the earlier name.
    if len(earlier) == 1:
        return earlier[0]
    # An id of an earlier run means a creature only within its own session.
    if not earlier and session_id != "_":
        members = [c for c in engine.list_creatures() if c.creature_id in candidates]
        had = [c for c in members if name_or_id in getattr(c, "former_ids", ())]
        if len(had) == 1:
            return had[0]

    # The UI uses ``root`` as a stable alias. If several privileged creatures
    # share a graph, prefer the conventional ID, then the display name, then ID order.
    if name_or_id == "root":
        privileged: list = []
        for cid in candidates:
            try:
                cand = engine.get_creature(cid)
            except KeyError:
                continue
            if getattr(cand, "is_privileged", False):
                privileged.append(cand)
        for cand in privileged:
            if getattr(cand, "creature_id", "") == "root":
                return cand
        for cand in privileged:
            if getattr(cand, "name", "") == "root":
                return cand
        if privileged:
            return sorted(privileged, key=lambda c: c.creature_id)[0]

    raise KeyError(f"creature {name_or_id!r} not found in session {session_id!r}")
