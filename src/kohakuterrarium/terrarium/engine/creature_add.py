"""Creature construction and insertion helpers for the Terrarium engine."""

import asyncio
from collections.abc import Callable, Mapping
from contextlib import AbstractAsyncContextManager, nullcontext
from functools import partial
from pathlib import Path
from typing import TYPE_CHECKING, Any

import kohakuterrarium.terrarium.session.autosession as _autosession
import kohakuterrarium.terrarium.channels.channels as _channels
import kohakuterrarium.terrarium.graph.checkpoint as _checkpoint
import kohakuterrarium.terrarium.graph.identity_engine as _identity
import kohakuterrarium.terrarium.graph.topology as _topo
import kohakuterrarium.terrarium.wiring.wiring as _wiring
from kohakuterrarium.bootstrap.ahead import looked_ahead
from kohakuterrarium.core.agent.tools.gate import one_prompt_refresh
from kohakuterrarium.core.environment import Environment
from kohakuterrarium.external.types import is_guest
from kohakuterrarium.modules.output.router.router import OutputRouter
from kohakuterrarium.packages.libraries.state import is_wanting
from kohakuterrarium.session.store import SessionStore
from kohakuterrarium.terrarium.budding.decided import tell_original
from kohakuterrarium.terrarium.creature.host import (
    Creature,
    CreatureBuildInput,
    apply_creature_name,
    build_creature,
    config_ahead,
)
from kohakuterrarium.terrarium.creature.kept_inputs import send_kept
from kohakuterrarium.terrarium.creature.looks import first_look
from kohakuterrarium.terrarium.creature.naming import claim_record_key
from kohakuterrarium.terrarium.events import EngineEvent, EventKind
from kohakuterrarium.terrarium.graph.team import share_servers
from kohakuterrarium.terrarium.spawn.budget import (
    Place,
    birth,
    privileged_by_default,
    restore,
)
from kohakuterrarium.utils.config_dir import stands_for_place
from kohakuterrarium.utils.deferred import deferred

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium
    from kohakuterrarium.terrarium.graph.topology import GraphTopology


bring_back = deferred("kohakuterrarium.packages.libraries.restore:bring_back")

# What the new creature is given, or how to tell from the one that was built.
CreatureSettings = Mapping[str, Any] | Callable[[Creature], Mapping[str, Any]]


async def add_creature(
    engine: "Terrarium",
    config: CreatureBuildInput | Creature,
    *,
    graph: "GraphTopology | str | None" = None,
    creature_id: str | None = None,
    llm: Any = None,
    fallback_llm: str | None = None,
    pwd: str | None = None,
    works_at: str | None = None,
    package_tools_here: bool | None = None,
    start: bool = True,
    is_privileged: bool | None = None,
    parent_creature_id: str | None = None,
    spawn_limit: int | None = None,
    generation: int | None = None,
    creator: Place | None = None,
    io: str | None = None,
    strict: bool = True,
    session: bool | str | Path | SessionStore | None = None,
    name: str | None = None,
    tools: list[Any] | None = None,
    plugins: list[Any] | None = None,
    builder=build_creature,
    sync_tools: Callable[[Creature], None] | None = None,
    identity_reserved: bool = False,
    admit: Callable[[], None] | None = None,
    settings: CreatureSettings | None = None,
    look: str = "",
) -> Creature:
    """Build, insert, optionally start, persist, and checkpoint one creature.

    ``admit`` raises to refuse the creature; it runs in the loop step that
    inserts it. ``creator`` stands for a parent that lives on another machine.
    ``settings`` are only recorded here. ``look`` is worn unless the config names one.
    """
    if not isinstance(config, Creature) and await asyncio.to_thread(is_wanting):
        await asyncio.to_thread(bring_back)
    async with _looked_ahead(engine, config, llm, fallback_llm, pwd):
        creature = _prepare_creature(
            engine,
            config,
            creature_id=creature_id,
            llm=llm,
            fallback_llm=fallback_llm,
            pwd=pwd,
            works_at=works_at,
            package_tools_here=package_tools_here,
            io=io,
            strict=strict,
            name=name,
            tools=tools,
            plugins=plugins,
            builder=builder,
        )
    _identity.bind_runtime_creature_id(creature)
    if settings is not None:
        expect_settings(creature, settings)
    kept = "" if creature.look else await engine.look_kept(creature)
    claimed_identity = False
    if not identity_reserved:
        claimed_identity = await engine._recipe_identities.claim_exact(
            engine, creature.creature_id
        )
        if not claimed_identity:
            raise ValueError(f"creature_id {creature.creature_id!r} already exists")
    elif creature.creature_id in engine._creatures:
        raise ValueError(f"creature_id {creature.creature_id!r} already exists")

    graph_id = engine._resolve_graph_id(graph) if graph is not None else None
    try:
        _identity.guard_add_name(engine, creature, graph_id)
        if graph_id is not None:
            await _checkpoint.preflight_add(
                engine,
                graph_id,
                creature,
                will_persist=session is not False
                and (session is not None or engine._session_dir is not None),
            )
            claim_record_key(engine, creature, graph_id)
        if admit is not None:
            admit()
        gid = _topo.add_creature(
            engine._topology,
            creature.creature_id,
            graph_id=graph_id,
            guest=is_guest(creature),
        )
    except BaseException:
        if claimed_identity:
            await engine._recipe_identities.release_exact(creature.creature_id)
        raise
    if claimed_identity:
        await engine._recipe_identities.release_exact(creature.creature_id)
    creature.graph_id = gid
    engine.arrivals.reached(gid)
    if not creature.look and not is_guest(creature):
        creature.look = first_look(engine, creature, gid, look, kept)
    if parent_creature_id is not None:
        creature.parent_creature_id = parent_creature_id
    if is_privileged is None:
        is_privileged = privileged_by_default(creature.parent_creature_id)
    if is_privileged:
        creature.is_privileged = True
    if creature.parent_creature_id is not None:
        _topo.link_parent(
            engine._topology, creature.creature_id, creature.parent_creature_id
        )
    if gid not in engine._environments:
        engine._environments[gid] = Environment(env_id=f"env_{gid}")
    graph_env = engine._environments[gid]
    _channels.bind_creature_to_environment(creature, graph_env)
    _channels.register_engine_handle(graph_env, engine)
    if generation is not None:
        restore(creature, generation)
    else:
        parent = engine._creatures.get(creature.parent_creature_id or "")
        birth(creature, parent or creator, spawn_limit)
    # Restore order is free, so children added before this parent link now.
    for other in engine._creatures.values():
        if getattr(other, "parent_creature_id", None) == creature.creature_id:
            _topo.link_parent(engine._topology, other.creature_id, creature.creature_id)
    engine._creatures[creature.creature_id] = creature
    engine.money.follow(creature)
    if (executor := getattr(creature.agent, "executor", None)) is not None:
        executor.left_running = engine.left_running
    creature.on_turn = partial(_tell_turn, engine)
    creature.agent.on_place = partial(_tell_place, engine, creature)
    share_servers(engine, creature)
    _share_attendance(engine, creature)
    _share_answerers(engine, creature)
    _take_answers(engine, creature)
    _wiring.install_output_wiring_resolver(engine)

    minted = None
    try:
        with one_prompt_refresh(creature.agent):
            if sync_tools is not None:
                sync_tools(creature)
            engine._runtime_prompt.follow(creature)
            if engine._drive_runtime is not None and not is_guest(creature):
                await engine._drive_runtime.attach_creature(creature, graph_env)
        engine._emit(
            EngineEvent(
                kind=EventKind.CREATURE_ADDED,
                creature_id=creature.creature_id,
                graph_id=gid,
            )
        )
        minted = await _autosession.mint_for_new_creature(
            engine, creature, config=config, session=session
        )
        if engine._creatures.get(creature.creature_id) is not creature:
            raise KeyError(f"creature {creature.creature_id!r} was removed")
        if start:
            await creature.start()
        minted, opened = None, minted
        await _autosession.attach_for_new_creature(
            engine, creature, session=session, minted=opened
        )
        if start:
            engine._emit(
                EngineEvent(
                    kind=EventKind.CREATURE_STARTED,
                    creature_id=creature.creature_id,
                    graph_id=creature.graph_id,
                )
            )
            if engine._drive_runtime is not None and not is_guest(creature):
                engine._drive_runtime.schedule_reconcile(creature)
        await _checkpoint.checkpoint(engine, creature.graph_id)
        return creature
    except BaseException:
        if minted is not None:
            await minted.discard()
        if engine._creatures.get(creature.creature_id) is not creature:
            raise
        cleanup = asyncio.create_task(
            engine.remove_creature(creature.creature_id, split=False)
        )
        try:
            await asyncio.shield(cleanup)
        except asyncio.CancelledError:
            await cleanup
            raise
        raise


def expect_settings(creature: Creature, settings: CreatureSettings) -> None:
    """Record with ``creature`` what it has to be given; nothing when that is empty."""
    found = settings(creature) if callable(settings) else settings
    creature.unsettled = dict(found) if any(found.values()) else None


def _tell_turn(engine: "Terrarium", creature: Creature, is_processing: bool) -> None:
    """Emit that a turn of ``creature`` began, waits for the user, goes on or ended."""
    engine._emit(
        EngineEvent(
            kind=EventKind.CREATURE_TURN,
            creature_id=creature.creature_id,
            graph_id=creature.graph_id,
            payload={"is_processing": is_processing, "turn": creature.turn_status()},
        )
    )


def _tell_place(engine: "Terrarium", creature: Creature) -> None:
    """Emit that ``creature`` works at another place or has another line there."""
    engine._emit(
        EngineEvent(
            kind=EventKind.CREATURE_PLACE,
            creature_id=creature.creature_id,
            graph_id=creature.graph_id,
        )
    )


def _share_attendance(engine: "Terrarium", creature: Creature) -> None:
    """A creature in a graph where a person watches any member is watched too."""
    router = getattr(creature.agent, "output_router", None)
    if not isinstance(router, OutputRouter):
        return

    def watched() -> bool:
        graph = engine._topology.graphs.get(creature.graph_id)
        routers = [
            getattr(engine._creatures[member].agent, "output_router", None)
            for member in (graph.creature_ids if graph is not None else ())
            if member in engine._creatures
        ]
        return any(isinstance(r, OutputRouter) and r.attended_directly for r in routers)

    if watched():
        router.note_answer()
    else:
        router.look_nearby(watched)


def _share_answerers(engine: "Terrarium", creature: Creature) -> None:
    """Whoever answers for the engine's creatures takes the questions of this one."""
    router = getattr(creature.agent, "output_router", None)
    if isinstance(router, OutputRouter):
        router.ask_from_afar(
            lambda: any(answers(creature) for answers in tuple(engine._answerers))
        )


def _take_answers(engine: "Terrarium", creature: Creature) -> None:
    """An answer nobody waits for is a message, which also wakes the creature."""
    router = getattr(creature.agent, "output_router", None)
    if not isinstance(router, OutputRouter):
        return

    def deliver(message: str, input_id: str) -> None:
        entry = {"id": input_id, "content": message}
        send_kept(creature, [entry], partial(engine.wake, creature))

    router.widgets.questions.deliver = deliver
    router.widgets.questions.on_answer = partial(tell_original, creature)


def _looked_ahead(
    engine: "Terrarium",
    config: CreatureBuildInput | Creature,
    llm: Any,
    fallback_llm: str | None,
    pwd: str | None,
) -> AbstractAsyncContextManager[None]:
    """What the building of ``config`` reads, read before it; nothing for a creature that
    is built already."""
    if isinstance(config, Creature):
        return nullcontext()
    return looked_ahead(
        partial(config_ahead, config),
        model=llm,
        fallback=fallback_llm,
        pwd=pwd or engine._pwd,
    )


def _prepare_creature(
    engine: "Terrarium",
    config: CreatureBuildInput | Creature,
    *,
    creature_id: str | None,
    llm: Any,
    pwd: str | None,
    works_at: str | None,
    package_tools_here: bool | None,
    io: str | None,
    strict: bool,
    name: str | None,
    tools: list[Any] | None,
    plugins: list[Any] | None,
    builder,
    fallback_llm: str | None = None,
) -> Creature:
    if isinstance(config, Creature):
        ignored = [
            key
            for key, value in (
                ("llm", llm),
                ("fallback_llm", fallback_llm),
                ("pwd", pwd),
                ("works_at", works_at),
                ("package_tools_here", package_tools_here),
                ("io", io),
                ("tools", tools),
                ("plugins", plugins),
            )
            if value not in (None, "config")
        ]
        if ignored:
            raise ValueError(
                "add_creature received a pre-built Creature; build-time "
                f"argument(s) {', '.join(ignored)} cannot be applied. Pass them "
                "to build_creature / the config-based overload."
            )
        creature = config
    else:
        # A builder of a program need not know what it is not asked for.
        placed = {"works_at": works_at, "package_tools_here": package_tools_here}
        if pwd is None or stands_for_place(pwd):
            pwd = engine._pwd
        creature = builder(
            config,
            creature_id=creature_id,
            pwd=pwd,
            llm=llm,
            io=io,
            strict=strict,
            tools=tools,
            plugins=plugins,
            fallback_llm=fallback_llm,
            **{key: value for key, value in placed.items() if value is not None},
        )
    if creature_id and creature.creature_id != creature_id:
        creature.creature_id = creature_id
    if name and name.strip():
        apply_creature_name(creature, name.strip())
    return creature
