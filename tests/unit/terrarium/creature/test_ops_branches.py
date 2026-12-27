"""Which creature of a graph the runtime graph calls its root."""

import pytest

from kohakuterrarium.terrarium.creature import ops
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.testing.terrarium import _FakeAgent


@pytest.mark.parametrize(
    ("members", "root"),
    [
        ([("zzz", "beta"), ("root", "alpha")], "root"),
        ([("cid-b", "beta"), ("cid-a", "root")], "cid-a"),
        ([("cid-b", "beta"), ("cid-a", "alpha")], "cid-b"),
    ],
    ids=["by id", "by name", "the first privileged"],
)
async def test_the_root_of_a_graph_and_the_wires_to_it(members, root):
    engine, graph = Terrarium(), None
    try:
        for cid, name in members:
            made = await engine.add_creature(
                Creature(creature_id=cid, name=name, agent=_FakeAgent(name=name)),
                graph=graph,
                start=False,
                is_privileged=True,
            )
            graph = made.graph_id
        source = next(cid for cid, _ in members if cid != root)
        edge_id = await engine.wire_output(source, {"to": "root"})
        (shown,) = ops.build_runtime_graph_snapshot_for(engine)["graphs"]
        found = [c["creature_id"] for c in shown["creatures"] if c["is_root"]]
        assert found == [root]
        (edge,) = shown["output_edges"]
        assert (edge["from"], edge["to_creature_id"]) == (source, root)
        assert (edge["edge_id"], edge["graph_id"]) == (edge_id, graph)
        assert edge["from_name"] == dict(members)[source]
        # By the name of its target too.
        await engine.wire_output(source, {"to": dict(members)[root]})
        (shown,) = ops.build_runtime_graph_snapshot_for(engine)["graphs"]
        assert {one["to_creature_id"] for one in shown["output_edges"]} == {root}
    finally:
        await engine.shutdown()
