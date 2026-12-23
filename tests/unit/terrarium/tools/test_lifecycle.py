"""Remove, start, stop, pause, resume and kill on a live engine."""

import pytest

from kohakuterrarium.terrarium.tools import lifecycle
from tests.unit.terrarium.tools.team import call, family, graph_of, link


@pytest.fixture
async def engine():
    engine = await family(start=True)
    for creature in engine.list_creatures():
        agent = creature.agent
        agent._paused = False
        agent.pause = lambda agent=agent: setattr(agent, "_paused", True)
        agent.resume = lambda agent=agent: setattr(agent, "_paused", False)
    yield engine
    await engine.shutdown()


def _names(engine):
    return {c.creature_id for c in engine.list_creatures()}


LIFECYCLE = [
    lifecycle.GroupRemoveNodeTool,
    lifecycle.GroupStartNodeTool,
    lifecycle.GroupStopNodeTool,
    lifecycle.GroupPauseNodeTool,
    lifecycle.GroupResumeNodeTool,
    lifecycle.GroupKillNodeTool,
]


@pytest.mark.parametrize("tool", LIFECYCLE)
async def test_every_tool_refuses_strangers_privileged_ones_and_the_unknown(
    engine, tool
):
    before = {c.creature_id: c.status for c in engine.list_creatures()}
    for caller, target, reason in (
        ("lead", "stranger", "not in your team"),
        ("root", "boss", "is privileged"),
        ("lead", "root", "is privileged"),
        ("lead", "lead", "yourself"),
        ("root", "ghost", "not a creature in caller"),
    ):
        _, error = await call(engine, caller, tool, creature_id=target)
        assert reason in error, (caller, target)
    assert {c.creature_id: c.status for c in engine.list_creatures()} == before


async def test_a_creator_runs_its_child_through_every_state(engine):
    kid = engine.get_creature("kid")
    args = {"creature_id": "kid"}

    assert (
        "already running"
        in (await call(engine, "lead", lifecycle.GroupStartNodeTool, **args))[1]
    )
    assert (
        "is not paused"
        in (await call(engine, "lead", lifecycle.GroupResumeNodeTool, **args))[1]
    )
    body, _ = await call(engine, "lead", lifecycle.GroupPauseNodeTool, **args)
    assert body == {"paused": "kid"} and kid.paused
    assert (
        "already paused"
        in (await call(engine, "lead", lifecycle.GroupPauseNodeTool, **args))[1]
    )
    body, _ = await call(engine, "lead", lifecycle.GroupResumeNodeTool, **args)
    assert body == {"resumed": "kid"} and not kid.paused

    body, _ = await call(engine, "lead", lifecycle.GroupStopNodeTool, **args)
    assert body == {"stopped": "kid"} and not kid.is_running
    for tool in (
        lifecycle.GroupStopNodeTool,
        lifecycle.GroupPauseNodeTool,
        lifecycle.GroupKillNodeTool,
    ):
        assert "is not running" in (await call(engine, "lead", tool, **args))[1]
    body, _ = await call(engine, "lead", lifecycle.GroupStartNodeTool, **args)
    assert body == {"started": "kid"} and kid.is_running

    body, _ = await call(engine, "lead", lifecycle.GroupKillNodeTool, **args)
    assert body == {"killed": "kid", "hard_kill_supported": False}
    assert kid.killed and not kid.is_running


async def test_a_cluster_member_says_where_an_unknown_creature_may_be(engine):
    args = {"creature_id": "bravo"}
    _, alone = await call(engine, "root", lifecycle.GroupStopNodeTool, **args)
    assert "'bravo' is not a creature in caller 'root'" in alone
    engine._broadcast_adapter = object()
    _, member = await call(engine, "root", lifecycle.GroupStopNodeTool, **args)
    assert member.startswith(alone)
    assert "another worker" in member and "another worker" not in alone


async def test_an_engine_failure_is_the_tools_error(engine, monkeypatch):
    async def broken(_creature):
        raise RuntimeError("nope")

    monkeypatch.setattr(engine, "stop", broken)
    _, error = await call(
        engine, "lead", lifecycle.GroupStopNodeTool, creature_id="kid"
    )
    assert error == "stop failed: nope"


async def test_children_and_channels_go_to_the_creator_of_a_removed_one(engine):
    await engine.add_channel(graph_of(engine, "lead").graph_id, "team", creator="lead")
    body, error = await call(
        engine, "root", lifecycle.GroupRemoveNodeTool, creature_id="lead"
    )
    assert error is None
    assert body == {"removed": "lead", "handed_over": ["kid"], "to": "root"}
    kid = engine.get_creature("kid")
    assert kid.parent_creature_id == "root" and kid.generations == 1
    graph = graph_of(engine, "kid")
    assert graph.parent_links["kid"] == "root"
    assert graph.channels["team"].creator == "root"
    assert len(engine.list_graphs()) == 1


async def test_subtree_takes_the_whole_line(engine):
    body, _ = await call(
        engine, "root", lifecycle.GroupRemoveNodeTool, creature_id="lead", subtree=True
    )
    assert body == {"removed": ["kid", "lead"]}
    assert _names(engine) == {"root", "boss", "aide", "stranger"}


async def test_a_privileged_creature_inside_a_subtree_stops_the_removal(engine):
    engine.get_creature("kid").is_privileged = True
    _, error = await call(
        engine, "root", lifecycle.GroupRemoveNodeTool, creature_id="lead", subtree=True
    )
    assert "`kid` below it is privileged" in error
    assert {"lead", "kid"} <= _names(engine)


async def test_only_a_privileged_one_may_cut_the_group_by_a_removal(engine):
    """``kid`` is all that holds ``far`` in the group."""
    graph_id = graph_of(engine, "root").graph_id
    await engine.add_channel(graph_id, "bridge")
    link(engine, "stranger", "kid")
    await engine.connect("kid", "aide", channel="bridge")
    await engine.disconnect("root", "stranger", channel="shared")
    graph = graph_of(engine, "root")
    del graph.parent_links["stranger"]
    engine.get_creature("stranger").parent_creature_id = None
    await engine.connect("kid", "stranger", channel="bridge")

    args = {"creature_id": "kid"}
    _, error = await call(engine, "lead", lifecycle.GroupRemoveNodeTool, **args)
    assert "would cut the group in two" in error
    assert "kid" in _names(engine)
    _, error = await call(engine, "root", lifecycle.GroupRemoveNodeTool, **args)
    assert error is None
    assert len(engine.list_graphs()) == 2


@pytest.mark.parametrize("tool", LIFECYCLE)
def test_metadata(tool):
    instance = tool()
    assert instance.tool_name.startswith("group_")
    assert instance.execution_mode.name == "DIRECT"
    assert "creature_id" in instance.get_parameters_schema()["properties"]
