"""A creator removed while its child's machine is away, and a host started again."""

import pytest

from kohakuterrarium.core.config.types import AgentConfig
from tests.helpers.host_and_worker import host_and_worker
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
    await one.service.list_creatures()
    await one.service.group.kin.settled()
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
