"""Session and creature display names, kept in the session file too.

``persist_session_name`` writes a name and who gave it into the session's metadata,
where history and resume find it.
"""

from collections.abc import Mapping
from contextlib import AbstractAsyncContextManager, nullcontext
from typing import TYPE_CHECKING, Any

from kohakuterrarium.session.creature_ids import name_with_machine
from kohakuterrarium.studio._runtime import host_engine_or_none
from kohakuterrarium.studio.node.sessions.here import (
    HOST_NODE,
    ask_here,
    creatures_here,
)
from kohakuterrarium.studio.sessions.registry import meta_for, stores_for
from kohakuterrarium.studio.sessions.remote_meta import own_name
from kohakuterrarium.terrarium.creature.naming import (
    rename_creature as _rename_live_creature,
)
from kohakuterrarium.terrarium.graph.manifest import save_display_name
from kohakuterrarium.terrarium.multi_node.record import record_of
from kohakuterrarium.terrarium.service.node.registry import NodeOperationError
from kohakuterrarium.terrarium.session.joined_name import write_name
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium import Creature, Terrarium, TerrariumService

logger = get_logger(__name__)


def show_remote_session_as(
    service: "TerrariumService", session_id: str, name: str
) -> None:
    """Show a session that runs on another machine under a user-chosen name."""
    meta = meta_for(service).get(session_id)
    if meta is None or not meta.get("on_node"):
        return
    meta["creature_name"] = own_name(meta)
    write_name(meta, name, chosen=True)


def persist_session_name(
    service: "TerrariumService", session_id: str, name: str, *, chosen: bool = True
) -> None:
    """Write the display name of a session into its file.

    ``chosen`` says that a person gave it, and not KT.
    """
    engine = host_engine_or_none(service)
    store = getattr(engine, "_session_stores", {}).get(session_id)
    if store is None:
        store = stores_for(service).get(session_id)
    if store is None:
        store = getattr(engine, "_restoring_stores", {}).get(session_id)
    if store is None or getattr(store, "_readonly", False):
        return
    try:
        write_name(store.meta, name, chosen=chosen)
    except Exception as exc:  # noqa: BLE001 - the live name still applies
        logger.warning("session name persist failed", error=str(exc))


def calling(
    service: "TerrariumService", session_id: str
) -> AbstractAsyncContextManager[None]:
    """While a person calls a session something: no earlier name of its team comes after
    that."""
    names = getattr(service, "team_names", None)
    return names.calling(session_id) if names is not None else nullcontext()


async def name_team(service: "TerrariumService", session_id: str, name: str) -> None:
    """Call the other machines' parts of a session's team as a person called it."""
    names = getattr(service, "team_names", None)
    if names is not None:
        await names.give(session_id, name)


async def mark_name_chosen(
    service: "TerrariumService", session_id: str, node: str
) -> None:
    """Note on its machine that a person gave a session the name it has."""
    await _note_name(service, session_id, node)


async def keep_suggested_name(
    service: "TerrariumService", session_id: str, node: str
) -> None:
    """Write the name a session has, which nobody typed, into its file on a worker."""
    await _note_name(service, session_id, node, chosen=False)


async def _note_name(
    service: "TerrariumService", session_id: str, node: str, **said: bool
) -> None:
    args = {"session_id": session_id, **said}
    try:
        if node == HOST_NODE:
            await ask_here(service, "sessions.name_chosen", **args)
        else:
            await service.node_call("sessions.name_chosen", args, node=node)
    except Exception as exc:  # noqa: BLE001 - the session has its name without that
        logger.info("who named the session is not noted", error=str(exc))


def show_creature_as(engine: "Terrarium", creature: "Creature", name: str) -> None:
    """Rename a live creature and save the name it is shown under."""
    _rename_live_creature(engine, creature, name)
    store = getattr(engine, "_session_stores", {}).get(creature.graph_id)
    if store is None or getattr(store, "_readonly", False):
        return
    try:
        save_display_name(store, creature.creature_id, name)
    except Exception as exc:  # noqa: BLE001 - the next checkpoint saves it
        logger.warning("creature name persist failed", error=str(exc))


def _graph_of(service: "TerrariumService", creature_id: str) -> str:
    """The graph of a creature on any machine; empty where there is only this one."""
    names = getattr(service, "names", None)
    return next((place[0] for place in names.get(creature_id)), "") if names else ""


def _teammates(service: "TerrariumService", graph_id: str) -> set[str]:
    """The graphs on other machines that make a team with this one."""
    if not graph_id or getattr(service, "names", None) is None:
        return set()
    return record_of(service).team_of(service, graph_id) - {graph_id}


def of_team(service: "TerrariumService", *, creature_id: str) -> dict[str, bool]:
    """What a rename tells a machine about a team that goes on on other ones."""
    graph_id = _graph_of(service, creature_id)
    return {"in_team": True} if _teammates(service, graph_id) else {}


def names_elsewhere(service: "TerrariumService", creature_id: str) -> list[str]:
    """How the teammates of a creature on other machines are called."""
    graphs = _teammates(service, _graph_of(service, creature_id))
    if not graphs:
        return []
    found = {one["name"] for one in creatures_here(service, graphs)}
    for infos in record_of(service).creatures.values():
        found |= {info.name for info in infos if info.graph_id in graphs}
    return sorted(found)


def free_in_team(service: "TerrariumService", creature_id: str, name: str) -> str:
    """``name``, with its machine when a teammate on another one is called that already.

    A number follows when that is taken too.
    """
    graph_id = _graph_of(service, creature_id)
    teammates = _teammates(service, graph_id)
    if not teammates:
        return name
    names, record = service.names, record_of(service)

    def is_taken(called: str) -> bool:
        places = {*names.get(called), *record.names.get(called, ())}
        return any(place[0] in teammates for place in places)

    if not is_taken(name):
        return name
    node = next(place[1] for place in names.get(creature_id) if place[0] == graph_id)
    name = free = name_with_machine(name, node)
    number = 2
    while is_taken(free):
        free, number = f"{name}_{number}", number + 1
    return free


async def rename_remote_creature(
    service: "TerrariumService", creature_id: str, name: str
) -> dict:
    """Rename a creature on its machine and return its status, with the name it got.

    A machine with an older KohakuTerrarium keeps the name; there only the session
    is shown under the new one.
    """
    name = (name or "").strip()
    if not name:
        raise ValueError("name must not be empty")
    meta_registry = meta_for(service)
    home_lookup = getattr(service, "_home", None)
    if not isinstance(home_lookup, dict) or creature_id not in home_lookup:
        raise KeyError(f"creature {creature_id!r} not found")
    name = free_in_team(service, creature_id, name)
    team = of_team(service, creature_id=creature_id)
    args = {"creature_id": creature_id, "name": name, **team}
    try:
        status = await service.node_call(
            "sessions.rename_creature", args, creature=creature_id
        )
    except NodeOperationError:
        return _shown_as(meta_registry, home_lookup, creature_id, name)
    # The host finds creatures by name too.
    known = await service.list_creatures(nodes={home_lookup.get(creature_id)})
    session_id = status["graph_id"]
    alone = not team and sum(info.graph_id == session_id for info in known) == 1
    if (meta := meta_registry.get(session_id)) is not None:
        alike = meta.get("name") in (None, "", own_name(meta))
        if meta.get("creature_id") == creature_id:
            meta["creature_name"] = name
        if alone and alike:
            meta["name"] = name
    return {**status, "home_node": home_lookup.get(creature_id, "")}


async def rename_remote_session(
    service: "TerrariumService", session_id: str, name: str
) -> None:
    """Rename a session on its machine; its creatures keep their names."""
    meta = meta_for(service).get(session_id)
    if meta is None:
        raise KeyError(f"session {session_id!r} not found")
    node = meta["on_node"]
    if node in service.connected_nodes():
        # On an older KT the creature keeps its name only with ``in_team``.
        args = {"session_id": session_id, "name": name, "in_team": True}
        try:
            await service.node_call("sessions.rename", args, node=node)
        except NodeOperationError:
            logger.info("the machine keeps the session's name", node=node)
    meta["creature_name"] = own_name(meta)
    write_name(meta, name, chosen=True)


def _shown_as(
    meta_registry: Any, home_lookup: Mapping[str, str], creature_id: str, name: str
) -> dict:
    """Show the session of ``creature_id`` under ``name``; the creature keeps its own."""
    sid = None
    for candidate_sid, meta in meta_registry.items():
        if meta.get("creature_id") == creature_id:
            sid = candidate_sid
            break
    if sid is not None:
        meta_registry[sid]["name"] = name
    return {
        "creature_id": creature_id,
        "name": own_name(meta_registry[sid]) if sid is not None else name,
        "graph_id": sid or "",
        "home_node": home_lookup.get(creature_id, ""),
    }
