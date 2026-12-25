"""A channel renamed while its team runs on several machines, one of them away or not."""

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.errors import ChannelRenameError
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium.tools.send import SendChannelTool
from tests.helpers.host_and_worker import host_and_worker
from tests.helpers.two_workers import read_by, team_of_two, two_workers
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)


async def _say(creature, channel, text):
    context = ToolContext(
        agent_name=creature.name,
        creature_id=creature.creature_id,
        session=None,
        working_dir=None,
        environment=creature.agent.environment,
    )
    said = await SendChannelTool()._execute(
        {"channel": channel, "message": text}, context=context
    )
    assert said.error is None, said.error


async def _hears(creature, text):
    await wait_until(lambda: text in read_by(creature), timeout=15)


def _channels(engine, creature):
    return set(engine.get_graph(creature.graph_id).channels)


async def test_every_machine_has_the_new_name_and_no_message_is_lost():
    async with two_workers() as (service, engines, _w1, _w2):
        a, b = await team_of_two(service, engines)
        await service.connect(a.creature_id, b.creature_id, channel="news")
        w1, w2 = engines["w1"], engines["w2"]
        assert await service.rename_channel(a.graph_id, "news", " crew ") == "crew"
        assert _channels(w1, a) == _channels(w2, b) == {"crew"}
        await _say(b, "crew", "the pier is wet")
        await _hears(a, "the pier is wet")
        await _say(a, "crew", "the boat is dry")
        await _hears(b, "the boat is dry")

        # While one is away it is renamed twice, and both go on talking.
        await service.list_creatures()
        await service.leave()
        await _say(a, "crew", "said by the old name")
        assert await service.rename_channel(b.graph_id, "crew", "deck") == "deck"
        assert await service.rename_channel(b.graph_id, "deck", "quay") == "quay"
        await _say(b, "quay", "said by the new name")
        [known] = service._record.creatures["w1"]
        assert set(known.listen_channels) == {"quay"}
        assert _channels(w1, a) == {"crew"}
        await service.come_back()
        await _hears(a, "said by the new name")
        await _hears(b, "said by the old name")
        assert _channels(w1, a) == _channels(w2, b) == {"quay"}
        assert not service._record.renamed_channels
        for one, name in ((a, "quay"), (b, "quay")):
            await _say(one, name, f"at last, {one.name}")
        await _hears(a, "at last, b")
        await _hears(b, "at last, a")


async def test_a_name_that_one_machine_refuses_changes_none():
    async with two_workers() as (service, engines, _w1, _w2):
        a, b = await team_of_two(service, engines)
        for taken in ("a", "b"):
            with pytest.raises(ChannelRenameError) as refused:
                await service.rename_channel(b.graph_id, "news", taken)
            assert refused.value.code == "name_taken"

        # Made at that moment, so that only the machine itself knows of it.
        real = engines["w2"].rename_channel

        async def taken_there(*_args, **_how):
            raise ChannelRenameError("name_taken", "Name 'crew' is already in use")

        engines["w2"].rename_channel = taken_there
        with pytest.raises(ChannelRenameError):
            await service.rename_channel(a.graph_id, "news", "crew")
        engines["w2"].rename_channel = real
        assert _channels(engines["w1"], a) == _channels(engines["w2"], b) == {"news"}
        await _say(b, "news", "still here")
        await _hears(a, "still here")


async def test_a_host_started_again_still_has_the_worker_rename_it(
    tmp_path, monkeypatch
):
    """Another channel that had the name there, and was deleted meanwhile, goes."""
    async with host_and_worker(tmp_path, monkeypatch) as one:
        started = [
            await lifecycle.start_creature(
                one.service, config=AgentConfig(name=name), on_node=node
            )
            for name, node in (("ann", "_host"), ("bob", "w1"))
        ]
        ann, bob = (session.creatures[0]["creature_id"] for session in started)
        here, there = (session.session_id for session in started)
        for channel in ("plans", "ideas"):
            await one.service.connect(ann, bob, channel=channel)
        record = one.service._record
        await wait_until(
            lambda: "w1" in record.told_teams and "w1" not in record.joining, timeout=10
        )
        await one.leave()
        await one.service.remove_channel(here, "ideas")
        await one.service.rename_channel(here, "plans", "ideas")
        await one.restart_host()
        assert set(one.engine.get_graph(there).channels) == {"plans", "ideas"}
        plans = one.engine.environment(there).shared_channels.get("plans")
        await one.come_back()
        await wait_until(
            lambda: set(one.engine.get_graph(there).channels) == {"ideas"}, timeout=15
        )
        assert one.engine.environment(there).shared_channels.get("ideas") is plans
        await wait_until(lambda: not any(one.service._record.notes), timeout=10)
