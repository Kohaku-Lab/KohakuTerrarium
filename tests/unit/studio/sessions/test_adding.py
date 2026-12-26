"""Creatures come into a session whole or not at all, and leave only their own."""

from pathlib import Path

import pytest

from kohakuterrarium.errors import InvalidRequestError
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium.config import CreatureConfig
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.graph.identity import GraphNameConflictError
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.terrarium import TestTerrariumBuilder
from tests.helpers.machines.node_link import remote_service


def _config(listens=(), **data) -> CreatureConfig:
    data = {"name": "new", **data}
    return CreatureConfig(
        name="new",
        config_data=data,
        base_dir=Path("."),
        listen_channels=list(listens),
    )


@pytest.fixture
async def two():
    """A service with alice and bob, each in a session of its own."""
    builder = TestTerrariumBuilder().with_creature("alice").with_creature("bob")
    engine = await builder.with_separate_graphs().build()
    yield LocalTerrariumService(engine)
    await engine.shutdown()


@pytest.mark.parametrize("why", ["no start", "no such channel"])
async def test_one_that_cannot_join_leaves_the_session_as_it_was(two, monkeypatch, why):
    async def no_start(_creature):
        raise KeyError(why)

    monkeypatch.setattr(Creature, "start", no_start)
    listens = [why] if why == "no such channel" else []
    graph = two.engine.get_graph(two.engine.get_creature("alice").graph_id)
    with pytest.raises(KeyError, match=why):
        await lifecycle.add_creature(two, graph.graph_id, _config(listens))
    assert {c.name for c in two.engine.list_creatures()} == {"alice", "bob"}
    assert graph.member_groups == {}, "nobody is held in it who was not before"


@pytest.mark.parametrize(
    "config",
    [
        _config(system_prompt="hi"),
        _config(["team"], base_config="/abs/new"),
    ],
)
async def test_what_a_worker_would_not_get_is_refused(config):
    service = remote_service()
    lifecycle.meta_for(service)["far"] = {"on_node": "worker-1"}
    with pytest.raises(InvalidRequestError, match="config path only"):
        await lifecycle.add_creature(service, "far", config)


async def test_one_of_another_session_is_not_removed(two):
    here = two.engine.get_creature("alice").graph_id
    assert await lifecycle.remove_creature(two, here, "bob") is None
    assert len(two.engine.list_creatures()) == 2


async def test_two_of_a_session_are_not_called_the_same(two):
    await two.engine.connect("alice", "bob", channel="link")
    with pytest.raises(GraphNameConflictError):
        await lifecycle.rename_creature(two, "bob", "alice")
    assert two.engine.get_creature("bob").name == "bob"
