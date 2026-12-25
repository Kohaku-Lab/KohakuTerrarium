"""A channel deleted while a worker is away, and the host that is started again."""

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.studio.persistence.resume.resume import resume_session
from kohakuterrarium.studio.sessions import lifecycle
from tests.helpers.machines.host_and_worker import host_and_worker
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
