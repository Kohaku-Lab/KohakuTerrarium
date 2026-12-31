"""Transactional mechanics for applying a resolved terrarium recipe."""

from collections.abc import Awaitable, Callable
from functools import partial
from typing import TYPE_CHECKING, Any

import kohakuterrarium.terrarium.channels.channels as _channels
import kohakuterrarium.terrarium.graph.topology as _topo
import kohakuterrarium.terrarium.wiring.wiring as _wiring
from kohakuterrarium.bootstrap.ahead import looked_ahead
from kohakuterrarium.core.config.attention import members_called
from kohakuterrarium.core.environment import Environment
from kohakuterrarium.errors import EndedMeanwhileError
from kohakuterrarium.terrarium.config import CreatureConfig, TerrariumConfig
from kohakuterrarium.terrarium.creature.host import Creature, config_ahead
from kohakuterrarium.terrarium.creature.naming import record_key
from kohakuterrarium.terrarium.graph.ownership import ancestors
from kohakuterrarium.terrarium.recipe.lineage import generations_of
from kohakuterrarium.terrarium.recipe.transaction import (
    RecipeApplyTransaction,
    rollback_shielded,
)
from kohakuterrarium.terrarium.graph.topology import GraphTopology
from kohakuterrarium.terrarium.spawn.budget import follow_line
from kohakuterrarium.utils.deferred import deferred
from kohakuterrarium.utils.logging import get_logger

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium

note_gaps = deferred("kohakuterrarium.terrarium.recipe.notes:note_gaps")

CreatureBuilder = Callable[..., Creature]
logger = get_logger(__name__)


async def apply_resolved_recipe(
    engine: "Terrarium",
    config: TerrariumConfig,
    *,
    runtime_ids: dict[str, str],
    graph: GraphTopology | str | None,
    pwd: str | None,
    llm: Any,
    strict: bool,
    start: bool,
    builder: CreatureBuilder,
    use_default_builder: bool,
    created_ids: list[str] | None,
    transaction: RecipeApplyTransaction | None = None,
    before_start: Callable[[GraphTopology], Awaitable[None]] | None = None,
) -> GraphTopology:
    """Apply a validated recipe and roll back every owned mutation on failure."""
    transaction = transaction or RecipeApplyTransaction(engine)
    try:
        result = await _apply(
            engine,
            config,
            runtime_ids=runtime_ids,
            graph=graph,
            pwd=pwd,
            llm=llm,
            strict=strict,
            start=start,
            builder=builder,
            use_default_builder=use_default_builder,
            transaction=transaction,
            before_start=before_start,
        )
    except BaseException:
        await rollback_shielded(transaction)
        raise

    if created_ids is not None:
        created_ids.extend(transaction.created_creature_ids)
    return result


async def _apply(
    engine: "Terrarium",
    config: TerrariumConfig,
    *,
    runtime_ids: dict[str, str],
    graph: GraphTopology | str | None,
    pwd: str | None,
    llm: Any,
    strict: bool,
    start: bool,
    builder: CreatureBuilder,
    use_default_builder: bool,
    transaction: RecipeApplyTransaction,
    before_start: Callable[[GraphTopology], Awaitable[None]] | None,
) -> GraphTopology:
    graph_id, graph_obj = _prepare_graph(engine, graph, transaction)
    transaction.snapshot_existing_members(graph_id)
    environment = engine._environments[graph_id]
    _channels.register_engine_handle(environment, engine)
    await _declare_channels(engine, config, runtime_ids, graph_id, transaction)

    root_creature = await _add_members(
        engine,
        config,
        runtime_ids=runtime_ids,
        graph_id=graph_id,
        pwd=pwd,
        llm=llm,
        strict=strict,
        builder=builder,
        use_default_builder=use_default_builder,
        transaction=transaction,
        environment=environment,
    )
    _follow_lines(engine, graph_id, transaction.created_creature_ids)
    await _wire_members(engine, config, runtime_ids, root_creature, environment)

    if config.max_creatures:
        graph_obj.max_creatures = config.max_creatures
    if before_start is not None:
        await before_start(graph_obj)
    if start:
        for creature_id in transaction.created_creature_ids:
            creature = engine._creatures.get(creature_id)
            if creature is None:
                continue
            try:
                await creature.start()
            except EndedMeanwhileError:
                # Who stops it takes it away in this moment.
                continue
            if engine._drive_runtime is not None:
                engine._drive_runtime.schedule_reconcile(creature)

    logger.info(
        "Applied recipe '%s': %d creatures, %d channels",
        config.name,
        len(config.creatures) + (1 if config.root else 0),
        len(config.channels) + (1 if config.root else 0),
    )
    return graph_obj


def _prepare_graph(
    engine: "Terrarium",
    graph: GraphTopology | str | None,
    transaction: RecipeApplyTransaction,
) -> tuple[str, GraphTopology]:
    if graph is not None:
        graph_id = engine._resolve_graph_id(graph)
        engine.arrivals.reached(graph_id)
        return graph_id, engine.get_graph(graph_id)

    graph_id = _topo.new_graph_id()
    graph_obj = _topo.GraphTopology(graph_id=graph_id)
    engine._topology.graphs[graph_id] = graph_obj
    engine._environments[graph_id] = Environment(env_id=f"env_{graph_id}")
    transaction.record_graph(graph_id)
    engine.arrivals.reached(graph_id)
    return graph_id, graph_obj


async def _declare_channels(
    engine: "Terrarium",
    config: TerrariumConfig,
    runtime_ids: dict[str, str],
    graph_id: str,
    transaction: RecipeApplyTransaction,
) -> None:
    graph = engine.get_graph(graph_id)
    for channel in config.channels:
        if channel.name not in graph.channels:
            await engine.add_channel(
                graph_id,
                channel.name,
                description=channel.description,
                creator=runtime_ids.get(channel.creator),
                closed=channel.closed,
                attention=members_called(channel.attention, runtime_ids),
            )
            transaction.record_channel(graph_id, channel.name)

    for creature in config.creatures:
        if creature.name not in engine.get_graph(graph_id).channels:
            await engine.add_channel(
                graph_id,
                creature.name,
                description=_topo.direct_channel_description(creature.name),
                direct=True,
                creator=runtime_ids[creature.name],
            )
            transaction.record_channel(graph_id, creature.name)

    if (
        config.root is not None
        and "report_to_root" not in engine.get_graph(graph_id).channels
    ):
        await engine.add_channel(
            graph_id,
            "report_to_root",
            description="Reports to the privileged creature",
        )
        transaction.record_channel(graph_id, "report_to_root")


async def _add_members(
    engine: "Terrarium",
    config: TerrariumConfig,
    *,
    runtime_ids: dict[str, str],
    graph_id: str,
    pwd: str | None,
    llm: Any,
    strict: bool,
    builder: CreatureBuilder,
    use_default_builder: bool,
    transaction: RecipeApplyTransaction,
    environment: Environment,
) -> Creature | None:
    generations = generations_of(config.creatures)
    for creature_config in config.creatures:
        creature = await _build_recipe_creature(
            builder,
            creature_config,
            creature_id=runtime_ids[creature_config.name],
            graph_id=graph_id,
            pwd=pwd,
            llm=llm,
            strict=strict,
            use_default_builder=use_default_builder,
            environment=environment,
        )
        if creature.creature_id != runtime_ids[creature_config.name]:
            raise ValueError(
                f"recipe builder returned creature_id {creature.creature_id!r}; "
                f"reserved {runtime_ids[creature_config.name]!r}"
            )
        transaction.record_creature(creature.creature_id)
        parent_id = runtime_ids.get(creature_config.parent)
        in_line = parent_id is not None or creature_config.generation is not None
        await engine.add_creature(
            creature,
            graph=graph_id,
            is_privileged=creature_config.is_privileged,
            parent_creature_id=parent_id,
            _generation=generations[creature_config.name] if in_line else None,
            start=False,
            session=False,
            _identity_reserved=True,
        )

    if config.root is None:
        return None

    root_data = dict(config.root.config_data)
    root_data["name"] = "root"
    root_config = CreatureConfig(
        name="root",
        config_data=root_data,
        base_dir=config.root.base_dir,
        output_log=config.root.output_log,
        output_log_size=config.root.output_log_size,
        place=config.root.place,
    )
    root = await _build_recipe_creature(
        builder,
        root_config,
        creature_id=runtime_ids["root"],
        graph_id=graph_id,
        pwd=pwd,
        llm=llm,
        strict=strict,
        use_default_builder=use_default_builder,
        environment=environment,
    )
    if root.creature_id != runtime_ids["root"]:
        raise ValueError(
            f"recipe builder returned creature_id {root.creature_id!r}; "
            f"reserved {runtime_ids['root']!r}"
        )
    transaction.record_creature(root.creature_id)
    return await engine.add_creature(
        root,
        graph=graph_id,
        is_privileged=True,
        start=False,
        session=False,
        _identity_reserved=True,
    )


def _follow_lines(engine: "Terrarium", graph_id: str, creature_ids: list[str]) -> None:
    """Give each member what its config leaves open of its creator's spawn rule."""
    graph = engine.get_graph(graph_id)
    changed = []
    for creature_id in sorted(creature_ids, key=lambda one: len(ancestors(graph, one))):
        creature = engine.get_creature(creature_id)
        parent = engine._creatures.get(creature.parent_creature_id or "")
        if parent is not None and follow_line(creature, parent.spawn):
            changed.append(creature)
    if changed:
        engine._spawn_limits_changed(changed)


async def _wire_members(
    engine: "Terrarium",
    config: TerrariumConfig,
    runtime_ids: dict[str, str],
    root_creature: Creature | None,
    environment: Environment,
) -> None:
    for creature_config in config.creatures:
        creature = engine.get_creature(runtime_ids[creature_config.name])
        listen_channels = list(
            dict.fromkeys([creature_config.name, *creature_config.listen_channels])
        )
        for channel_name in listen_channels:
            channel = environment.shared_channels.get(channel_name)
            if channel is None:
                continue
            _channels.inject_channel_trigger(
                creature.agent,
                subscriber_id=record_key(creature),
                channel_name=channel_name,
                registry=environment.shared_channels,
                ignore_sender_id=creature.creature_id,
            )
            if channel_name not in creature.listen_channels:
                creature.listen_channels.append(channel_name)
            graph = engine._topology.graphs[creature.graph_id]
            graph.listen_edges.setdefault(creature.creature_id, set()).add(channel_name)

        for channel_name in creature_config.send_channels:
            graph = engine._topology.graphs[creature.graph_id]
            if channel_name not in graph.channels:
                continue
            if channel_name not in creature.send_channels:
                creature.send_channels.append(channel_name)
            graph.send_edges.setdefault(creature.creature_id, set()).add(channel_name)

    if root_creature is not None:
        await engine.assign_root(root_creature)
        for creature_config in config.creatures:
            member = engine.get_creature(runtime_ids[creature_config.name])
            member.recipe_root_id = root_creature.creature_id

    resolver = _wiring.install_output_wiring_resolver(engine)
    added = [engine.get_creature(creature_id) for creature_id in runtime_ids.values()]
    if added:
        graph = engine.get_graph(added[0].graph_id)
        note_gaps(config, graph, engine._creatures, added, resolver)


async def _build_recipe_creature(
    builder: CreatureBuilder,
    config: CreatureConfig,
    *,
    creature_id: str,
    graph_id: str,
    pwd: str | None,
    llm: Any,
    strict: bool,
    use_default_builder: bool,
    environment: Environment,
) -> Creature:
    kwargs: dict[str, Any] = {"creature_id": creature_id, "pwd": pwd}
    if use_default_builder:
        kwargs.update(
            graph_id=graph_id,
            llm=llm,
            strict=strict,
            environment=environment,
        )
        async with looked_ahead(partial(config_ahead, config), model=llm, pwd=pwd):
            return builder(config, **kwargs)
    creature = builder(config, **kwargs)
    creature.agent.environment = environment
    executor = getattr(creature.agent, "executor", None)
    if executor is not None:
        executor._environment = environment
    return creature
