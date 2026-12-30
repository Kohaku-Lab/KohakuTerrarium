"""Change who is in a running session, and how it and its members are called and look."""

import asyncio
from pathlib import Path
from typing import Any

import kohakuterrarium.studio.sessions.naming as _naming
from kohakuterrarium.core.hands import hands_of
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.hypha.saved import placed_as
from kohakuterrarium.llm.profiles.resolve import choose_login_of
from kohakuterrarium.studio.node.sessions.handles import has_session, session_handle
from kohakuterrarium.studio.node.sessions.listed import show_in_lists
from kohakuterrarium.studio.node.sessions.names import file_meta
from kohakuterrarium.studio.sessions.handles import Session
from kohakuterrarium.studio.sessions.module_defaults import session_defaults
from kohakuterrarium.studio.sessions.registry import meta_for, session_pwd
from kohakuterrarium.studio.sessions.store_attach import (
    attach_session_store_for_creature,
)
from kohakuterrarium.terrarium.config import CreatureConfig
from kohakuterrarium.terrarium.creature.looks import give_look, wear_look
from kohakuterrarium.terrarium.graph.identity import ensure_graph_name_available
from kohakuterrarium.terrarium.service.node.registry import node_op
from kohakuterrarium.terrarium.session.observers import announce_change
from kohakuterrarium.terrarium.session.own_order import write_order
from kohakuterrarium.terrarium.session.shown_name import shown_name
from kohakuterrarium.utils.deferred import deferred

_made_of = deferred("kohakuterrarium.studio.raising.faces:made_of")


async def add_creature(
    service: Any,
    session_id: str,
    config: CreatureConfig,
    *,
    llm: str | None = None,
    is_privileged: bool | None = None,
    start: bool = True,
    watched: bool = False,
    **placed: Any,
) -> str:
    """Add a creature to a session and return its id; a failure removes it again.

    ``llm`` is its model instead of the config's. ``placed`` has ``works_at`` and
    ``package_tools_here``; without them it works where all others of the session do.
    """
    if not has_session(service.engine, session_id):
        raise NotFoundError(f"session {session_id!r} not found")
    return await service.engine.arrivals.run(
        _add_creature(
            service, session_id, config, llm, is_privileged, start, watched, placed
        )
    )


def _place_of_all(engine: Any, session_id: str) -> dict[str, Any]:
    """The other place that every creature of a session works at; empty when they do not
    share one."""
    found = {
        (one.place.written, one.packages_too) if one else None
        for one in (
            hands_of(engine.get_creature(cid).agent)
            for cid in engine.get_graph(session_id).resident_ids
        )
    }
    place = found.pop() if len(found) == 1 else None
    return dict(zip(("works_at", "package_tools_here"), place)) if place else {}


async def _add_creature(
    service: Any,
    session_id: str,
    config: CreatureConfig,
    llm: str | None,
    is_privileged: bool | None,
    start: bool,
    watched: bool,
    placed: dict[str, Any],
) -> str:
    engine = service.engine
    if engine.host_resources:
        choose_login_of(llm)
    creature = await engine.add_creature(
        config,
        graph=session_id,
        llm=llm,
        is_privileged=is_privileged,
        start=False,
        pwd=session_pwd(service, session_id),
        io="hosted",
        settings={"defaults": session_defaults(watched)},
        **(placed or _place_of_all(engine, session_id)),
    )
    creature_id = creature.creature_id
    try:
        # The existing graph store is reused, and its config type must be resumable.
        await attach_session_store_for_creature(service, creature, config_type="agent")
        for direction, channels in (
            ("listen", config.listen_channels),
            ("send", config.send_channels),
        ):
            for channel in channels or ():
                await service.wire_creature(session_id, creature_id, channel, direction)
        await engine.settle(creature_id)
        if start:
            await engine.start(creature_id)
    except BaseException:
        if creature_id in engine:
            await engine.remove_creature(creature_id, split=False)
        raise
    await engine.enroll_members(session_id)
    return creature_id


def rename_creature(
    service: Any, creature_id: str, name: str, *, in_team: bool = False
) -> dict[str, Any]:
    """Rename a creature and return its status.

    A session it is alone in follows while that is called like it, but not one with a
    name of its own; one without a name stays without. With ``in_team`` it has teammates
    on other machines.
    """
    name = (name or "").strip()
    if not name:
        raise ValueError("name must not be empty")
    engine = service.engine
    creature = engine.get_creature(creature_id)
    session_id = creature.graph_id
    ensure_graph_name_available(
        engine._topology,
        engine._creatures,
        graph_id=session_id,
        name=name,
        exclude_id=creature.creature_id,
    )
    meta = meta_for(engine).get(session_id)
    called = shown_name(engine, session_id, (meta or {}).get("name") or "")
    alike = called == creature.name
    _naming.show_creature_as(engine, creature, name)
    alone = not in_team and len(engine.get_graph(session_id).resident_ids) == 1
    if alone and alike:
        if meta is not None:
            meta["name"] = name
        saved = file_meta(service, session_id)
        if saved is None or saved.get("name"):
            _naming.persist_session_name(service, session_id, name)
    return creature.get_status()


def rename_session(service: Any, session_id: str, name: str) -> Session:
    """Show a session under ``name``; its creatures keep theirs."""
    engine = service.engine
    if not has_session(engine, session_id):
        raise KeyError(f"session {session_id!r} not found")
    meta_for(engine).setdefault(session_id, {})["name"] = name
    _naming.persist_session_name(service, session_id, name)
    return session_handle(engine, session_id)


@node_op("sessions.add_creature")
async def add_creature_op(
    service: Any,
    *,
    session_id: str,
    config: CreatureConfig | dict[str, Any],
    llm: str | None = None,
    is_privileged: bool | None = None,
    start: bool = True,
    watched: bool = False,
    works_at: str | None = None,
    package_tools_here: bool | None = None,
) -> str:
    """``config`` is a :class:`CreatureConfig` or holds its fields."""
    if isinstance(config, dict):
        config = CreatureConfig(**{**config, "base_dir": Path(config["base_dir"])})
    return await add_creature(
        service,
        session_id,
        config,
        llm=llm,
        is_privileged=is_privileged,
        start=start,
        watched=watched,
        **await asyncio.to_thread(placed_as, works_at, package_tools_here),
    )


@node_op("sessions.rename")
async def rename_session_op(
    service: Any, *, session_id: str, name: str, in_team: bool = False
) -> dict[str, Any]:
    """Rename a session; ``in_team`` is what a host with an older KT may add."""
    renamed = await asyncio.to_thread(rename_session, service, session_id, name)
    service.engine._runtime_prompt.name_changed(session_id)
    await show_in_lists(service.engine, session_id)
    return renamed.to_dict()


@node_op("sessions.set_order")
async def set_order_op(
    service: Any, *, session_id: str, changes: dict[str, list[str]]
) -> dict[str, list[str]]:
    """Keep the order the user gave the creatures or the channels of a session.

    One without a file has it for as long as it runs.
    """
    engine = service.engine
    if not has_session(engine, session_id):
        raise KeyError(f"session {session_id!r} not found")
    meta = file_meta(service, session_id)
    if meta is None:
        meta = meta_for(engine).setdefault(session_id, {})
    now = await asyncio.to_thread(write_order, meta, changes)
    announce_change(engine, session_id)
    return now


@node_op("sessions.rename_creature")
async def rename_creature_op(
    service: Any, *, creature_id: str, name: str, in_team: bool = False
) -> dict[str, Any]:
    status = await asyncio.to_thread(
        rename_creature, service, creature_id, name, in_team=in_team
    )
    engine = service.engine
    graph_id = engine.get_creature(creature_id).graph_id
    engine._runtime_prompt.name_changed(graph_id)
    await show_in_lists(engine, graph_id)
    return status


@node_op("sessions.set_look")
async def set_look_op(
    service: Any, *, creature_id: str, look: str, chosen: bool = True
) -> dict[str, str]:
    """Show a creature with another look; ``look`` is the id of one there is, and
    ``chosen`` says that the user did that. ``made_of`` is for the host, which may keep the
    picture for that too."""
    creature = service.engine.get_creature(creature_id)
    await (give_look if chosen else wear_look)(service.engine, creature, look)
    return {
        "creature_id": creature.creature_id,
        "graph_id": creature.graph_id,
        "look": creature.look,
        "name": creature.name,
        "made_of": await asyncio.to_thread(_made_of, creature),
    }
