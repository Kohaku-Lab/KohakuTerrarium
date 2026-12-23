"""Change who is in a running session, and what it and its members are called."""

import asyncio
from pathlib import Path
from typing import Any

import kohakuterrarium.studio.sessions.naming as _naming
from kohakuterrarium.errors import NotFoundError
from kohakuterrarium.studio.node.sessions.handles import has_session, session_handle
from kohakuterrarium.studio.sessions.handles import Session
from kohakuterrarium.studio.sessions.module_defaults import initialize_modules
from kohakuterrarium.studio.sessions.registry import meta_for, session_pwd
from kohakuterrarium.studio.sessions.store_attach import (
    attach_session_store_for_creature,
)
from kohakuterrarium.studio.setup.approvals import gate_defaults
from kohakuterrarium.terrarium.config import CreatureConfig
from kohakuterrarium.terrarium.graph.identity import ensure_graph_name_available
from kohakuterrarium.terrarium.service.node.registry import node_op


async def add_creature(
    service: Any,
    session_id: str,
    config: CreatureConfig,
    *,
    is_privileged: bool | None = None,
    start: bool = True,
    watched: bool = False,
) -> str:
    """Add a creature to a session and return its id; a failure removes it again."""
    engine = service.engine
    if not has_session(engine, session_id):
        raise NotFoundError(f"session {session_id!r} not found")
    creature = await engine.add_creature(
        config,
        graph=session_id,
        is_privileged=is_privileged,
        start=False,
        pwd=session_pwd(service, session_id),
        io="none",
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
        if watched:
            await initialize_modules(service, creature_id, gate_defaults())
        if start:
            await engine.start(creature_id)
    except BaseException:
        await engine.remove_creature(creature_id, split=False)
        raise
    await engine.enroll_members(session_id)
    return creature_id


async def remove_creature(
    service: Any, session_id: str, creature_id: str, *, subtree: bool = False
) -> bool:
    """Remove a creature; False when it is not in the session."""
    engine = service.engine
    if not has_session(engine, session_id):
        raise KeyError(f"session {session_id!r} not found")
    if (
        creature_id not in engine
        or engine.get_creature(creature_id).graph_id != session_id
    ):
        return False
    await engine.remove_creature(creature_id, subtree=subtree)
    return True


def rename_creature(
    service: Any, creature_id: str, name: str, *, in_team: bool = False
) -> dict[str, Any]:
    """Rename a creature and return its status; alone in its session, that too.

    With ``in_team`` it has teammates on other machines, so it is not alone.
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
    _naming.show_creature_as(engine, creature, name)
    if not in_team and len(engine.get_graph(session_id).resident_ids) == 1:
        meta = meta_for(engine).get(session_id)
        if meta is not None:
            meta["name"] = name
        _naming.persist_session_name(service, session_id, name)
    return creature.get_status()


def rename_session(
    service: Any, session_id: str, name: str, *, in_team: bool = False
) -> Session:
    """Show a session under ``name``; a creature alone in it takes the name too.

    With ``in_team`` there are more creatures of it on other machines.
    """
    engine = service.engine
    if not has_session(engine, session_id):
        raise KeyError(f"session {session_id!r} not found")
    meta_for(engine).setdefault(session_id, {})["name"] = name
    creature_ids = list(engine.get_graph(session_id).resident_ids)
    if not in_team and len(creature_ids) == 1 and creature_ids[0] in engine:
        _naming.show_creature_as(engine, engine.get_creature(creature_ids[0]), name)
    _naming.persist_session_name(service, session_id, name)
    return session_handle(engine, session_id)


@node_op("sessions.add_creature")
async def add_creature_op(
    service: Any,
    *,
    session_id: str,
    config: CreatureConfig | dict[str, Any],
    is_privileged: bool | None = None,
    start: bool = True,
    watched: bool = False,
) -> str:
    """``config`` is a :class:`CreatureConfig` or holds its fields."""
    if isinstance(config, dict):
        config = CreatureConfig(**{**config, "base_dir": Path(config["base_dir"])})
    return await add_creature(
        service,
        session_id,
        config,
        is_privileged=is_privileged,
        start=start,
        watched=watched,
    )


@node_op("sessions.remove_creature")
async def remove_creature_op(
    service: Any, *, session_id: str, creature_id: str, subtree: bool = False
) -> bool:
    return await remove_creature(service, session_id, creature_id, subtree=subtree)


@node_op("sessions.rename")
async def rename_session_op(
    service: Any, *, session_id: str, name: str, in_team: bool = False
) -> dict[str, Any]:
    renamed = await asyncio.to_thread(
        rename_session, service, session_id, name, in_team=in_team
    )
    return renamed.to_dict()


@node_op("sessions.rename_creature")
async def rename_creature_op(
    service: Any, *, creature_id: str, name: str, in_team: bool = False
) -> dict[str, Any]:
    return await asyncio.to_thread(
        rename_creature, service, creature_id, name, in_team=in_team
    )
