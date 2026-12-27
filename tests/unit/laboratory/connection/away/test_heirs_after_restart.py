"""A creator removed whose child is on another machine, there or away."""

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.studio.sessions import lifecycle
from tests.helpers.machines.host_and_worker import host_and_worker
from tests.helpers.machines.two_workers import know_all
from tests.helpers.waiting import wait_until

pytestmark = pytest.mark.timeout(60)


async def _line(one):
    """``lead`` and its child ``middle`` on the host, whose child ``last`` is on w1."""
    lead = await one.service.add_creature(AgentConfig(name="lead"), is_privileged=True)
    here = one.node.engine
    middle = await here.add_creature(
        AgentConfig(name="middle"),
        graph=lead.graph_id,
        parent_creature_id=lead.creature_id,
    )
    last = await one.engine.add_creature(
        AgentConfig(name="last"), parent_creature_id=middle.creature_id
    )
    await know_all(one.service)
    assert one.service._cluster_links
    return lead.creature_id, middle.creature_id, last


@pytest.mark.parametrize("lead_goes_too", [False, True])
async def test_the_child_goes_to_the_creator_above(
    tmp_path, monkeypatch, lead_goes_too
):
    async with host_and_worker(tmp_path, monkeypatch) as one:
        lead, middle, last = await _line(one)
        await one.leave()
        await one.service.remove_creature(middle)
        if lead_goes_too:
            await one.service.remove_creature(lead)
        await one.restart_host()
        assert one.service._record.heirs
        assert last.parent_creature_id == middle
        await one.come_back()
        expected = None if lead_goes_too else lead
        await wait_until(lambda: last.parent_creature_id == expected, timeout=10)
        await wait_until(lambda: not one.service._record.heirs, timeout=10)
        assert last.is_running


@pytest.mark.parametrize("away", [False, True], ids=["there", "away"])
async def test_a_removal_on_the_session_page_reaches_the_child(
    tmp_path, monkeypatch, away
):
    async with host_and_worker(tmp_path, monkeypatch) as one:
        lead, middle, last = await _line(one)
        session = one.node.engine.get_creature(lead).graph_id
        if away:
            await one.leave()
        assert await lifecycle.remove_creature(one.service, session, middle) == []
        assert await lifecycle.remove_creature(one.service, session, middle) is None
        if away:
            await one.come_back()
        await wait_until(lambda: last.parent_creature_id == lead, timeout=10)


async def test_a_removal_with_everything_below_reaches_the_child(tmp_path, monkeypatch):
    async with host_and_worker(tmp_path, monkeypatch) as one:
        lead, middle, last = await _line(one)
        session = one.node.engine.get_creature(lead).graph_id
        waiting = await lifecycle.remove_creature(
            one.service, session, middle, subtree=True
        )
        assert waiting == []
        assert last.creature_id not in one.engine
        assert lead in one.node.engine and middle not in one.node.engine
