"""Journey: two sessions are connected and parted again, on the host and on a worker.

What a session says of itself goes along: whose it is, which sessions it came from, who
left it, how the user arranged it, and that one of them is from elsewhere. What cannot be written is told in it.
"""

import json

import pytest

from kohakuterrarium.core.config.types import AgentConfig, InputConfig, OutputConfig
from kohakuterrarium.session.own.parts import comes_from_elsewhere, is_from_here
from kohakuterrarium.session.store.owners import add_owners, owners_of
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.cluster import order
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.machines.host_and_worker import host_and_worker
from tests.helpers.waiting import wait_for_answer

pytestmark = pytest.mark.timeout(120)


def _config(name: str) -> AgentConfig:
    quiet = {"input": InputConfig(type="none"), "output": OutputConfig(type="none")}
    return AgentConfig(name=name, tool_format="bracket", **quiet)


def _missing(creature) -> list[str]:
    """What the session of ``creature`` was told that it lost."""
    events = creature.agent.session_store.get_events(creature.name)
    lost = [event for event in events if event.get("kind") == "facts_missing"]
    return [one for note in lost for one in note["missing"]]


async def _arranged(service, creature) -> dict:
    """How the lists of the session of ``creature`` stand, as the host tells it."""
    return (await lifecycle.get_session_async(service, creature.graph_id)).order


@pytest.fixture(params=["_host", "w1"], ids=["on the host", "on a worker"])
async def two(request, tmp_path, monkeypatch):
    """The service, and ann and bo in two sessions on one machine."""
    async with host_and_worker(tmp_path, monkeypatch) as one:
        engine = one.engine if request.param == "w1" else one.node.engine
        found = []
        for name in ("ann", "bo"):
            started = await lifecycle.start_creature(
                one.service, config=_config(name), on_node=request.param
            )
            creature = engine.get_creature(started.creatures[0]["creature_id"])
            creature.agent.llm = ScriptedLLM(["Yes."])
            add_owners(creature.agent.session_store, [f"{name}'s user"])
            found.append(creature)
        yield one.service, engine, *found


async def test_what_a_session_says_of_itself_goes_along(two):
    service, engine, ann, bo = two
    helper = await engine.add_creature(_config("cleo"), graph=ann.graph_id)
    await engine.remove_creature(helper)
    comes_from_elsewhere(bo.agent.session_store)
    ids = [bo.creature_id, ann.creature_id]
    for one in (ann, bo):
        await order.set_order(service, one.graph_id, {"creatures": [one.creature_id]})
    before = {one.agent.session_store.meta["session_id"] for one in (ann, bo)}

    await service.connect(ann.creature_id, bo.creature_id, channel="talk")
    joined = ann.agent.session_store
    assert joined is bo.agent.session_store
    own = str(joined.path), joined.meta["session_id"]
    said = joined.load_meta()
    assert owners_of(said) == ["ann's user", "bo's user"]
    assert set(said["parent_session_ids"]) == before and said["merged_at"]
    assert "cleo" in json.dumps(said["left_creatures"])
    assert not is_from_here(joined)
    assert _missing(ann) == [] and _missing(bo) == []
    await wait_for_answer(
        lambda: _arranged(service, ann),
        lambda now: sorted(now["creatures"]) == sorted(ids),
        what="both in the list of the team",
    )
    await service.add_channel(ann.graph_id, "aside")
    await order.set_order(service, ann.graph_id, {"creatures": ids})
    await order.set_order(service, ann.graph_id, {"channels": ["talk", "gone"]})
    now = {"creatures": ids, "channels": ["talk"]}
    assert await _arranged(service, ann) == now

    await service.disconnect(ann.creature_id, bo.creature_id, channel="talk")
    parted = [one.agent.session_store for one in (ann, bo)]
    assert parted[0].path != parted[1].path
    for store in parted:
        said = store.load_meta()
        assert owners_of(said) == ["ann's user", "bo's user"]
        assert said["parent_session_ids"] == [own[1]] and said["split_at"], own
        assert not is_from_here(store)
    assert _missing(ann) == [] and _missing(bo) == []
    for one in (ann, bo):
        # The host hears of the two teams a moment after they parted.
        own = [one.creature_id]
        await wait_for_answer(
            lambda: _arranged(service, one), lambda now: now["creatures"] == own
        )
    await service.connect(bo.creature_id, ann.creature_id, channel="talk")
    await wait_for_answer(
        lambda: _arranged(service, ann), lambda now: now["creatures"] == ids
    )


async def test_what_cannot_be_written_is_told_and_keeps_nothing_else_back(two):
    service, _, ann, bo = two
    for one in (ann, bo):
        # A row that a version of KT with a fault left there.
        one.agent.session_store.meta["started_by"] = {"kind": "gems"}
    await service.connect(ann.creature_id, bo.creature_id, channel="talk")
    joined = ann.agent.session_store
    assert owners_of(joined.meta) == ["ann's user", "bo's user"]
    assert len(joined.meta["parent_session_ids"]) == 2
    assert is_from_here(joined)
    assert {*_missing(ann), *_missing(bo)} == {"starter"}
