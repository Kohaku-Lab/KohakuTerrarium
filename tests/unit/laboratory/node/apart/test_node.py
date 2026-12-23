"""The node process of :class:`ApartNode`, started for real."""

import asyncio

import pytest

from kohakuterrarium.laboratory.node.apart.node import ApartNode
from kohakuterrarium.laboratory.node.apart.order import NodeOrder
from kohakuterrarium.utils.config_dir import config_dir

pytestmark = [pytest.mark.asyncio, pytest.mark.timeout(90)]


async def test_a_process_that_is_needed_while_the_node_opens_still_connects(tmp_path):
    """Several requests of an account arrive while its node is being made."""
    node = ApartNode(tmp_path, NodeOrder(str(tmp_path)))
    try:
        opening = [asyncio.create_task(node.begin()) for _ in range(2)]
        while not all(task.done() for task in opening):
            node.wake()
            await asyncio.sleep(0)
        await asyncio.gather(*opening)
        await asyncio.wait_for(node.keeper.ready(), 45)
        assert node.laboratory.has_own_node
    finally:
        await node.stop()


async def test_a_node_that_is_stopped_while_it_opens_listens_no_more(tmp_path):
    node = ApartNode(tmp_path, NodeOrder(str(tmp_path)))
    opening = asyncio.create_task(node.open())
    await asyncio.sleep(0)
    await node.stop()
    await asyncio.gather(opening, return_exceptions=True)
    assert not [*(config_dir() / "runtime" / "host-api").glob("*-lab")]
