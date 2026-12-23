"""A live graph with two privileged creatures and one line below the first."""

import json
from pathlib import Path

import kohakuterrarium.terrarium.graph.topology as topo
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder


def context_of(engine, creature):
    """The tool context of ``creature`` (or of the creature with that id)."""
    if isinstance(creature, str):
        creature = engine.get_creature(creature)
    return ToolContext(
        agent_name=creature.name,
        creature_id=creature.creature_id,
        session=None,
        working_dir=Path("."),
        environment=engine._environments[creature.graph_id],
    )


async def call(engine, caller, tool, **args):
    """Run ``tool`` as ``caller``; return ``(result dict, error)``."""
    result = await tool()._execute(args, context=context_of(engine, caller))
    return (None, result.error) if result.error else (json.loads(result.output), None)


async def family(start=False):
    """root -> lead -> kid, boss -> aide, and ``stranger``, all on ``shared``.

    ``root`` and ``boss`` are privileged; nobody spawned ``stranger``. ``lead``
    is not on ``shared``, nor is ``kid``.
    """
    engine = await (
        TestTerrariumBuilder()
        .with_creature("root")
        .with_creature("boss")
        .with_creature("lead")
        .with_creature("kid")
        .with_creature("aide")
        .with_creature("stranger")
        .with_channel("shared")
        .with_connection("root", "stranger", channel="shared")
        .with_connection("root", "boss", channel="shared")
        .build()
    )
    for name in ("root", "boss"):
        engine.get_creature(name).is_privileged = True
    for child, parent, generation in (
        ("lead", "root", 1),
        ("kid", "lead", 2),
        ("aide", "boss", 1),
    ):
        link(engine, child, parent)
        engine.get_creature(child).generation = generation
    if start:
        for creature in engine.list_creatures():
            await creature.agent.start()
    return engine


def link(engine, child, parent):
    """Make ``parent`` the creator of ``child``."""
    engine.get_creature(child).parent_creature_id = parent
    topo.link_parent(engine._topology, child, parent)


def graph_of(engine, name):
    return engine.get_graph(engine.get_creature(name).graph_id)
