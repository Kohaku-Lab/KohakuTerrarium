"""A channel deleted while a worker is away, when that or the host comes back."""

import asyncio

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.studio.persistence.resume.resume import resume_session
from kohakuterrarium.studio.sessions import lifecycle
from kohakuterrarium.studio.sessions.rejoined import learn_sessions
from kohakuterrarium.terrarium.multi_node import late
from kohakuterrarium.terrarium.multi_node.channels import edits
from tests.helpers.machines.host_and_worker import host_and_worker
from tests.helpers.machines.two_workers import two_workers
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)


async def _team(one, *channels):
    """``ann`` on the host and ``bob`` on the worker, both talking on each channel."""
    sessions = [
        await lifecycle.start_creature(
            one.service, config=AgentConfig(name=name), on_node=node
        )
        for name, node in (("ann", "_host"), ("bob", "w1"))
    ]
    ann, bob = (session.creatures[0]["creature_id"] for session in sessions)
    for channel in channels:
        await one.service.connect(ann, bob, channel=channel)
        await one.service.connect(bob, ann, channel=channel)
    return [session.session_id for session in sessions]


async def _joined(one):
    """Wait until the host has taken in what the worker runs."""
    record = one.service._record
    await wait_until(
        lambda: "w1" in record.told_teams and "w1" not in record.joining, timeout=10
    )


@pytest.mark.parametrize("others", [(), ("team",)])
async def test_a_host_started_again_still_has_the_worker_delete_it(
    tmp_path, monkeypatch, others
):
    """The channels that stay still make one team, and without any there is none."""
    async with host_and_worker(tmp_path, monkeypatch) as one:
        here, there = await _team(one, "aside", *others)
        await _joined(one)
        await one.leave()
        await one.service.remove_channel(here, "aside")
        await one.restart_host()
        assert "aside" in one.engine.get_graph(there).channels
        await one.come_back()
        await _joined(one)
        assert set(one.engine.get_graph(there).channels) == set(others)
        record = one.service._record
        assert not record.deleted_channels
        assert {key[3] for key in record.subscriptions} == set(others)
        assert len(record.links) == len(others)


async def test_a_team_is_apart_for_whoever_asks_while_it_is_deleted(
    tmp_path, monkeypatch
):
    """Two take the worker in at once; the one that comes second waits for the first."""
    begun, settle = asyncio.Event(), edits.settle

    async def slowly(*args, **options):
        begun.set()
        await asyncio.sleep(0.3)
        return await settle(*args, **options)

    async with host_and_worker(tmp_path, monkeypatch) as one:
        here, there = await _team(one, "aside")
        await _joined(one)
        await one.leave()
        await one.service.remove_channel(here, "aside")
        monkeypatch.setattr(edits, "settle", slowly)
        await one.come_back()
        await asyncio.wait_for(begun.wait(), 10)
        await learn_sessions(one.service, "w1")
        assert "aside" not in one.engine.get_graph(there).channels
        assert one.service._record.team_of(one.service, here) == {here}


async def test_a_new_channel_of_that_name_is_left_alone(tmp_path, monkeypatch):
    """The host started again asks the rest of the team that runs by then."""
    async with host_and_worker(tmp_path, monkeypatch) as one:
        here, there = await _team(one, "aside")
        await _joined(one)
        saved = one.node.engine._session_stores[here].path
        await one.leave()
        await one.service.remove_channel(here, "aside")
        await one.service.add_channel(here, "aside")
        await one.restart_host()
        await resume_session(one.service, saved)
        await one.come_back()
        await _joined(one)
        assert "aside" in one.engine.get_graph(there).channels
        assert not one.service._record.deleted_channels


async def test_it_stays_deleted_when_another_machine_answers_late(monkeypatch):
    """What the late one said before the channel was deleted does not bring it back."""
    monkeypatch.setattr(late, "SOON_SECONDS", 0.1)
    monkeypatch.setattr(late, "AGAIN_SECONDS", 0.02)
    async with two_workers() as (service, engines, _w1, w2):
        ids = {}
        for name, node in (("ann", "_host"), ("bob", "w1"), ("cat", "w2")):
            config = AgentConfig(name=name)
            info = await service.add_creature(config, on_node=node)
            ids[name] = info.creature_id
        for channel in ("keep", "aside"):
            for name in ("bob", "cat"):
                await service.connect(ids["ann"], ids[name], channel=channel)
        team = (await service.get_creature_info(ids["ann"])).graph_id
        assert {one.name for one in await service.list_channels(team)} == {
            "keep",
            "aside",
        }
        await service.leave()
        await service.remove_channel(team, "aside")

        for name, handler in list(w2._app_extensions.items()):

            async def held(message, handler=handler):
                await asyncio.sleep(0.3)
                return await handler(message)

            w2._app_extensions[name] = held
        await service.come_back()
        await learn_sessions(service, "w1")
        await wait_until(lambda: not service._record.deleted_channels, timeout=20)
        [there] = engines["w1"].list_graphs()
        assert set(there.channels) == {"keep"}
