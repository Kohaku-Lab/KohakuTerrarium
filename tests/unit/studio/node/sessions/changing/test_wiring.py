"""Whom a name means when the end of a turn is sent on."""

import pytest

from kohakuterrarium.studio.node.sessions.changing.wiring import (
    list_output_wiring,
    wire_output,
)
from kohakuterrarium.terrarium.graph.identity import (
    AmbiguousTargetError,
    TargetNotFoundError,
)
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder


@pytest.mark.parametrize("target", ["worker", {"to": "worker"}])
async def test_a_name_means_the_one_of_that_name_in_the_same_graph(target):
    builder = TestTerrariumBuilder()
    for name in ("source", "first", "second"):
        builder = builder.with_creature(name)
    engine = await builder.build()
    try:
        first, second = engine.get_creature("first"), engine.get_creature("second")
        first.name = "worker"
        await wire_output(engine, "source", target)
        [edge] = list_output_wiring(engine, "source")
        assert edge["to"] == first.creature_id
        # Two of that name: nobody is chosen.
        second.name = "worker"
        with pytest.raises(AmbiguousTargetError):
            await wire_output(engine, "source", target)
        assert list_output_wiring(engine, "source") == [edge]
    finally:
        await engine.shutdown()


async def test_a_name_in_another_graph_is_not_found_and_joins_nothing():
    builder = TestTerrariumBuilder().with_creature("source").with_creature("worker")
    engine = await builder.with_separate_graphs().build()
    try:
        with pytest.raises(TargetNotFoundError):
            await wire_output(engine, "source", "worker")
        assert list_output_wiring(engine, "source") == []
        assert len(engine.list_graphs()) == 2
    finally:
        await engine.shutdown()
