"""Start a creature here for a creator that lives on another machine."""

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from typing import TYPE_CHECKING, Any

from kohakuterrarium.core.config.load import load_agent_config
from kohakuterrarium.errors import ClosedPathError
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.spawn.budget import Place
from kohakuterrarium.terrarium.tools.inherit import take_options
from kohakuterrarium.utils.limits import current_limits

if TYPE_CHECKING:
    from kohakuterrarium.terrarium.engine.engine import Terrarium

# Prepares an added creature before it starts.
Prepare = Callable[[Creature], Awaitable[None]]


async def spawn_creature(
    engine: "Terrarium",
    body: Mapping[str, Any],
    *,
    prepare_model: Callable[[str], Awaitable[None]],
    prewarm: Callable[[Any], Awaitable[None]],
    start: Callable[[Creature, Prepare], Awaitable[None]],
) -> Creature:
    """Build, add and start the creature that ``body`` describes, or leave nothing.

    It gets a graph of its own; the host links that to its creator's. Until it runs
    under the plugin options its creator passes on, it does not start.
    """
    config: Any = body["config"]
    if not body["own_model"]:
        config = await asyncio.to_thread(load_agent_config, config)
        config.llm_profile = config.model = ""
    pwd, limits = body.get("pwd"), current_limits()
    if pwd and limits is not None and limits.refusal(pwd, "write"):
        raise ClosedPathError(f"This folder is not open to your account: {pwd}")
    await prewarm(config)
    for selector in (body.get("llm"), body.get("fallback_llm")):
        if selector:
            await prepare_model(selector)
    graph_id = body["graph_id"]
    engine._create_restore_graph(graph_id)
    try:
        creature = await engine.add_creature(
            config,
            graph=graph_id,
            llm=body.get("llm"),
            fallback_llm=body.get("fallback_llm"),
            pwd=pwd,
            name=body["name"],
            is_privileged=False,
            parent_creature_id=body["parent_creature_id"],
            spawn_limit=body.get("spawn_limit"),
            start=False,
            io="hosted",
            strict=True,
            session=False,
            _creator=Place.from_dict(body["creator"]),
        )
    except BaseException:
        _drop_empty(engine, graph_id)
        raise

    async def take_policies(child: Creature) -> None:
        await take_options(child.agent, body["plugins"])

    await start(creature, take_policies)
    return creature


def _drop_empty(engine: "Terrarium", graph_id: str) -> None:
    """Remove the graph made for a creature that could not be added."""
    graph = engine._topology.graphs.get(graph_id)
    if graph is not None and not graph.creature_ids:
        del engine._topology.graphs[graph_id]
        engine._environments.pop(graph_id, None)


__all__ = ["Prepare", "spawn_creature"]
