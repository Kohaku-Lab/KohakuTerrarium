"""A creature works on a Drive while its graph is joined with another, or split."""

import asyncio

import pytest

from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.drive.config import DriveRuntimeConfig
from kohakuterrarium.terrarium.drive.delivery.held import HeldBack
from kohakuterrarium.terrarium.drive.models import ActorRef
from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest
from kohakuterrarium.testing.llm import ScriptedLLM
from tests.helpers.waiting import wait_until

USER = ActorRef("user", "me")


class Held(ScriptedLLM):
    """A model whose answer goes on until ``go`` is set."""

    def __init__(self) -> None:
        super().__init__(["At work.", "Done."])
        self.go = asyncio.Event()

    async def chat(self, *args, **kwargs):
        async for chunk in super().chat(*args, **kwargs):
            yield chunk
            await self.go.wait()


def _looked_at(manager):
    """What the dispatcher takes is looked at, as at a start, before it is given."""
    claim = manager.repository.claim_deliveries

    async def claimed(*args, **how):
        rows = await claim(*args, **how)
        for row in rows:
            await manager.reconcile(creature_id=row.assignee_creature_id)
        return rows

    return claimed


@pytest.fixture
async def team(tmp_path):
    drives = DriveRuntimeConfig(enabled=True)
    async with Terrarium(session_dir=str(tmp_path / "s"), drive_config=drives) as team:
        yield team


async def _two(team, tmp_path, llm, change):
    """The creature with ``llm`` and another one, in one graph when that ``splits``."""
    folder = tmp_path / "probe"
    folder.mkdir()
    (folder / "config.yaml").write_text(
        "name: probe\nsystem_prompt: You help.\ntools: []\n", encoding="utf-8"
    )
    worker = await team.add_creature(str(folder), name="worker", llm=llm)
    other = await team.add_creature(str(folder), name="other", llm=ScriptedLLM())
    if change == "splits":
        await team.connect(worker, other, channel="room")
    return worker, other


async def _give_work(team, worker):
    request = CreateDriveRequest(
        kind="generic",
        title="Paint",
        scope_type="graph",
        scope_id=worker.graph_id,
        owner=USER,
        owner_scope="graph",
        created_by=USER,
        assignee_creature_id=worker.creature_id,
    )
    return await team.drives.manager_for(worker.graph_id).create_drive(
        request, actor=USER, graph_id=worker.graph_id, is_privileged=True
    )


async def _change(team, worker, other, change):
    match change:
        case "joins":
            await team.connect(worker, other, channel="room")
        case "is joined":
            await team.connect(other, worker, channel="room")
        case "splits":
            await team.disconnect(worker, other, channel="room")


async def _is_done(team, worker, drive):
    """Wait until the graph the creature is in now hears that the work was done."""
    states = []
    while "acknowledged" not in states:
        manager = team.drives.manager_for(worker.graph_id)
        rows = await manager.repository.list_deliveries(drive.drive_id)
        states = [one.state for one in rows]
        await asyncio.sleep(0.01)


@pytest.mark.parametrize("disk", ["quick", "slow", "slow, and looked at"])
@pytest.mark.parametrize("change", ["joins", "is joined", "splits"])
async def test_the_work_is_given_once(team, tmp_path, monkeypatch, change, disk):
    slow = Held()
    worker, other = await _two(team, tmp_path, slow, change)
    manager = team.drives.manager_for(worker.graph_id)
    write = manager.repository.mark_delivery
    together = worker.graph_id == other.graph_id

    async def slowly(*args, **how):
        """That the work was given is written after the graph has changed."""
        await wait_until(lambda: together != (worker.graph_id == other.graph_id))
        await asyncio.sleep(0.5)
        return await write(*args, **how)

    if disk != "quick":
        monkeypatch.setattr(manager.repository, "mark_delivery", slowly)
    if disk == "slow, and looked at":
        looked = _looked_at(manager)
        monkeypatch.setattr(manager.repository, "claim_deliveries", looked)
    drive = await _give_work(team, worker)
    await wait_until(lambda: slow.call_count, what="the turn")
    await _change(team, worker, other, change)
    assert worker.agent.is_processing
    slow.go.set()
    await _is_done(team, worker, drive)
    assert slow.call_count == 1


@pytest.mark.parametrize("change", ["joins", "is joined", "splits"])
async def test_work_on_its_way_while_the_graph_changes_is_given_once(
    team, tmp_path, monkeypatch, change
):
    """The creature is being woken for it until the graph has changed."""
    model = ScriptedLLM(["Done."])
    worker, other = await _two(team, tmp_path, model, change)
    goes_on, is_held, ways = asyncio.Event(), HeldBack.is_held, []

    async def slowly(*args, **how):
        ways.append(args)
        if len(ways) == 1:
            await goes_on.wait()
        return await is_held(*args, **how)

    monkeypatch.setattr(HeldBack, "is_held", slowly)
    before = team.drives.manager_for(worker.graph_id)
    drive = await _give_work(team, worker)
    await wait_until(lambda: ways, what="the way to the creature")
    changing = asyncio.create_task(_change(team, worker, other, change))
    # Some changes end only with what the graph of before was doing.
    await wait_until(lambda: len(ways) > 1 or changing.done(), what="the change")
    goes_on.set()
    await changing
    await _is_done(team, worker, drive)
    await before.stop()
    await wait_until(lambda: not worker.agent.is_processing, what="the end of the turn")
    assert model.call_count == 1
