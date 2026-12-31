"""A channel of a team on two machines gets another name while its creatures talk."""

import asyncio
from functools import partial

import pytest

from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.errors import ChannelRenameError
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory.delivery import held
from kohakuterrarium.machines.answers.terrarium import broadcast
from kohakuterrarium.modules.tool.base import ToolContext
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.terrarium.tools.send import SendChannelTool
from tests.helpers.machines.host_and_worker import host_and_worker
from tests.helpers.machines.two_workers import read_by, team_of_two, two_workers
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)


async def _team(one):
    """``lead`` on this computer and ``far`` on the other hear each other on "talk"."""
    made = {}
    for name, where in (("lead", {}), ("far", {"on_node": "w1"})):
        config = AgentConfig(name=name)
        session = await lifecycle.start_creature(one.service, config=config, **where)
        made[name] = session.creatures[0]["creature_id"]
    for sender, hearer in (("lead", "far"), ("far", "lead")):
        await one.service.connect(made[sender], made[hearer], channel="talk")
    await one.service.list_creatures()
    engines = {"lead": one.node.engine, "far": one.engine}
    return {name: engines[name].get_creature(cid) for name, cid in made.items()}


def _room(engine, creature):
    """The one channel the creature is on, by whatever name it has now."""
    (name,) = creature.send_channels
    return engine._environments[creature.graph_id].shared_channels.get(name)


async def _names(one, team):
    rows = await one.service.list_creatures()
    found = {row.name: (row.send_channels, row.listen_channels) for row in rows}
    return [sorted({*map(tuple, found[name])}) for name in team]


async def test_nothing_said_meanwhile_is_lost_or_comes_twice(tmp_path, monkeypatch):
    monkeypatch.setattr(held, "RETRY_SECONDS", 0.2)
    async with host_and_worker(tmp_path, monkeypatch) as one:
        team = await _team(one)
        engines = {"lead": one.node.engine, "far": one.engine}
        graph = team["lead"].graph_id
        said, going = {"lead": [], "far": []}, True
        came = {
            name: _room(engines[name], team[name]).subscribe("test") for name in team
        }
        heard = {"lead": [], "far": []}

        def on_the_way(speaker):
            hearer = "far" if speaker == "lead" else "lead"
            while (message := came[hearer].try_receive()) is not None:
                if message.sender == speaker:
                    heard[hearer].append(message.content)
            return len(said[speaker]) - len(heard[hearer])

        async def talk(name):
            while going:
                if on_the_way(name) > 20:
                    await asyncio.sleep(0.01)
                    continue
                text = f"{name} {len(said[name])}"
                said[name].append(text)
                me, room = team[name], _room(engines[name], team[name])
                await room.send(ChannelMessage(name, text, sender_id=me.creature_id))
                await asyncio.sleep(0)

        def more_was_said(before):
            return all(len(said[name]) > before[name] + 5 for name in team)

        talks = [asyncio.create_task(talk(name)) for name in team]
        for old, new in (("talk", "plans"), ("plans", "hall")):
            before = {name: len(texts) for name, texts in said.items()}
            assert await one.service.rename_channel(graph, old, new) == new
            await wait_until(partial(more_was_said, before))
        going = False
        await asyncio.gather(*talks)

        for hearer, speaker in (("lead", "far"), ("far", "lead")):
            await wait_until(lambda: on_the_way(speaker) <= 0)
            assert sorted(heard[hearer]) == sorted(said[speaker])
        assert await _names(one, team) == [[("hall",)], [("hall",)]]
        assert {row.name for row in await one.service.list_channels(graph)} == {"hall"}


async def test_a_message_that_comes_in_while_its_channel_is_renamed_arrives(
    tmp_path, monkeypatch
):
    """Fault: it was looked for by the name it came with, and given up in the end."""
    monkeypatch.setattr(held, "RETRY_SECONDS", 0.2)
    came, renamed = asyncio.Event(), asyncio.Event()
    taken_in = broadcast.was_taken_in

    async def slow_file(store, message_id):
        came.set()
        await renamed.wait()
        return await taken_in(store, message_id)

    async with host_and_worker(tmp_path, monkeypatch) as one:
        team = await _team(one)
        monkeypatch.setattr(broadcast, "was_taken_in", slow_file)
        here, there = one.node.engine, one.engine
        room = _room(here, team["lead"])
        await _room(there, team["far"]).send(ChannelMessage("far", "the pier is wet"))
        await asyncio.wait_for(came.wait(), 20)
        # The other machine is late with the new name.
        graphs = [team[name].graph_id for name in ("lead", "far")]
        await here.rename_channel(graphs[0], "talk", "plans", team=graphs)
        renamed.set()
        await wait_until(
            lambda: "the pier is wet" in [m.content for m in room.history], timeout=10
        )


async def test_a_name_that_is_taken_changes_nothing(tmp_path, monkeypatch):
    async with host_and_worker(tmp_path, monkeypatch) as one:
        team = await _team(one)
        graph = team["lead"].graph_id

        async def refused(new):
            with pytest.raises(ChannelRenameError) as why:
                await one.service.rename_channel(graph, "talk", new)
            return why.value.code

        # Only the other machine has something that is called so.
        await one.engine.add_channel(team["far"].graph_id, "attic")
        assert [await refused(name) for name in ("attic", "far")] == ["name_taken"] * 2

        rename = type(one.engine).rename_channel

        async def fails_there(engine, *args, **how):
            if engine is one.engine:
                raise ChannelRenameError("mixed_node_unsupported", "an older KT")
            return await rename(engine, *args, **how)

        with monkeypatch.context() as older:
            older.setattr(type(one.engine), "rename_channel", fails_there)
            assert await refused("plans") == "mixed_node_unsupported"
        assert await _names(one, team) == [[("talk",)], [("talk",)]]
        room = _room(one.node.engine, team["lead"])
        await room.send(ChannelMessage("lead", "still here"))
        there = _room(one.engine, team["far"])
        await wait_until(lambda: "still here" in [m.content for m in there.history])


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
    await wait_until(lambda: text in read_by(creature))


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
            lambda: "w1" in record.told_teams and "w1" not in record.joining
        )
        await one.leave()
        await one.service.remove_channel(here, "ideas")
        await one.service.rename_channel(here, "plans", "ideas")
        await one.restart_host()
        assert set(one.engine.get_graph(there).channels) == {"plans", "ideas"}
        plans = one.engine.environment(there).shared_channels.get("plans")
        await one.come_back()
        await wait_until(lambda: set(one.engine.get_graph(there).channels) == {"ideas"})
        assert one.engine.environment(there).shared_channels.get("ideas") is plans
        await wait_until(lambda: not any(one.service._record.notes))
