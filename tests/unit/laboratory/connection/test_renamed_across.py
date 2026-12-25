"""A channel of a team on two machines gets another name while its creatures talk."""

import asyncio
from functools import partial

import pytest

from kohakuterrarium.core.channel import ChannelMessage
from kohakuterrarium.errors import ChannelRenameError
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.laboratory.delivery import held
from kohakuterrarium.studio.sessions import lifecycle
from tests.helpers.host_and_worker import host_and_worker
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

        async def talk(name):
            while going:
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
            await wait_until(partial(more_was_said, before), timeout=10)
        going = False
        await asyncio.gather(*talks)

        def all_came(hearer, speaker):
            while (message := came[hearer].try_receive()) is not None:
                if message.sender == speaker:
                    heard[hearer].append(message.content)
            return len(heard[hearer]) >= len(said[speaker])

        for hearer, speaker in (("lead", "far"), ("far", "lead")):
            await wait_until(partial(all_came, hearer, speaker), timeout=10)
            assert sorted(heard[hearer]) == sorted(said[speaker])
        assert await _names(one, team) == [[("hall",)], [("hall",)]]
        assert {row.name for row in await one.service.list_channels(graph)} == {"hall"}


async def test_a_name_that_is_taken_or_a_machine_that_is_away_changes_nothing(
    tmp_path, monkeypatch
):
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
        await wait_until(
            lambda: "still here" in [m.content for m in there.history], timeout=10
        )

        await one.leave()
        assert await refused("plans") == "machine_away"
