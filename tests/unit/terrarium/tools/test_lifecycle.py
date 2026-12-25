"""Remove, start, stop, pause, resume and kill on a live engine."""

import asyncio
from types import SimpleNamespace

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


LIFECYCLE = [(lifecycle.GroupRemoveNodeTool, {})] + [
    (lifecycle.GroupControlNodeTool, {"action": action}) for action in lifecycle.ACTIONS
]


async def _control(engine, caller, action, cid):
    return await call(
        engine,
        caller,
        lifecycle.GroupControlNodeTool,
        creature_id=cid,
        action=action,
    )


@pytest.mark.parametrize("tool, args", LIFECYCLE)
async def test_every_change_of_strangers_privileged_ones_and_the_unknown_is_refused(
    engine, tool, args
):
    before = {c.creature_id: c.status for c in engine.list_creatures()}
    for caller, target, reason in (
        ("lead", "stranger", "not in your team"),
        ("root", "boss", "is privileged"),
        ("lead", "root", "is privileged"),
        ("lead", "lead", "yourself"),
        ("root", "ghost", "there is no creature"),
    ):
        _, error = await call(engine, caller, tool, creature_id=target, **args)
        assert reason in error, (caller, target)
    assert {c.creature_id: c.status for c in engine.list_creatures()} == before


async def test_a_creator_runs_its_child_through_every_state(engine):
    kid = engine.get_creature("kid")

    async def does(action, answer):
        body, error = await _control(engine, "lead", action, "kid")
        assert (body if error is None else error) == answer

    await does("start", "creature 'kid' is already running")
    await does("resume", "creature 'kid' is not paused")
    await does("pause", {"paused": "kid"})
    assert kid.paused
    await does("pause", "creature 'kid' is already paused")
    await does(" Resume ", {"resumed": "kid"})
    assert not kid.paused
    await does("stop", {"stopped": "kid"})
    assert not kid.is_running
    for action in ("stop", "pause", "kill"):
        await does(action, "creature 'kid' is not running")
    await does("start", {"started": "kid"})
    assert kid.is_running and not kid.killed
    await does("kill", {"killed": "kid", "hard_kill_supported": False})
    assert kid.killed and not kid.is_running


@pytest.mark.parametrize("action", ["stop", "kill"])
async def test_a_child_that_does_not_get_ready_can_be_stopped(engine, action):
    kid, starting = engine.get_creature("kid"), asyncio.Event()
    await engine.stop(kid)
    ready = kid.agent.start

    async def never():
        starting.set()
        await asyncio.Event().wait()

    kid.agent.start = never
    start = asyncio.create_task(_control(engine, "lead", "start", "kid"))
    await starting.wait()
    _, error = await _control(engine, "lead", action, "kid")
    assert error is None
    await start
    assert not kid.is_running
    kid.agent.start = ready
    assert (await _control(engine, "lead", "start", "kid"))[1] is None
    assert kid.is_running


@pytest.mark.parametrize("action", [None, "remove"])
async def test_an_unknown_action_is_answered_with_the_known_ones(engine, action):
    body, error = await _control(engine, "lead", action, "kid")
    assert body is None and all(known in error for known in lifecycle.ACTIONS)
    assert engine.get_creature("kid").is_running


async def test_without_the_host_an_unknown_creature_may_be_elsewhere(engine):
    _, alone = await _control(engine, "root", "stop", "bravo")
    assert "there is no creature 'bravo'" in alone and "kid" in alone
    engine._broadcast_adapter = SimpleNamespace(
        links_of=lambda _graph: {"w2": {"x"}}, listeners_changed=lambda: None
    )
    _, member = await _control(engine, "root", "stop", "bravo")
    assert member.startswith(alone)
    assert "other machines cannot be reached" in member


async def test_an_engine_failure_is_the_tools_error(engine, monkeypatch):
    async def broken(_creature):
        raise RuntimeError("nope")

    monkeypatch.setattr(engine, "stop", broken)
    _, error = await _control(engine, "lead", "stop", "kid")
    assert error == "stop failed: nope"


async def test_children_and_channels_go_to_the_creator_of_a_removed_one(engine):
    await engine.add_channel(graph_of(engine, "lead").graph_id, "team", creator="lead")
    body, error = await call(
        engine, "root", lifecycle.GroupRemoveNodeTool, creature_id="lead"
    )
    assert error is None
    assert body == {"removed": "lead", "handed_over": ["kid"], "to": "root"}
    kid = engine.get_creature("kid")
    assert kid.parent_creature_id == "root" and kid.generation == 2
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
    for listener in ("stranger", "boss"):
        await engine.disconnect("root", listener, channel="shared")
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
