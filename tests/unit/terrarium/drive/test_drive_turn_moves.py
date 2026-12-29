"""A creature works on a Drive while its graph is joined with another, or split."""

import asyncio

import pytest

from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.drive.config import DriveRuntimeConfig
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


@pytest.mark.parametrize("disk", ["quick", "slow"])
@pytest.mark.parametrize("change", ["joins", "is joined", "splits"])
async def test_the_work_is_given_once(tmp_path, monkeypatch, change, disk):
    folder = tmp_path / "probe"
    folder.mkdir()
    (folder / "config.yaml").write_text(
        "name: probe\nsystem_prompt: You help.\ntools: []\n", encoding="utf-8"
    )
    slow = Held()
    drives = DriveRuntimeConfig(enabled=True)
    async with Terrarium(session_dir=str(tmp_path / "s"), drive_config=drives) as team:
        worker = await team.add_creature(str(folder), name="worker", llm=slow)
        other = await team.add_creature(str(folder), name="other", llm=ScriptedLLM())
        if change == "splits":
            await team.connect(worker, other, channel="room")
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
        manager = team.drives.manager_for(worker.graph_id)
        write = manager.repository.mark_delivery
        together = worker.graph_id == other.graph_id

        async def slowly(*args, **how):
            """That the work was given is written after the graph has changed."""
            await wait_until(lambda: together != (worker.graph_id == other.graph_id))
            await asyncio.sleep(0.5)
            return await write(*args, **how)

        if disk == "slow":
            monkeypatch.setattr(manager.repository, "mark_delivery", slowly)
        drive = await manager.create_drive(
            request, actor=USER, graph_id=worker.graph_id, is_privileged=True
        )
        await wait_until(lambda: slow.call_count, what="the turn")
        match change:
            case "joins":
                await team.connect(worker, other, channel="room")
            case "is joined":
                await team.connect(other, worker, channel="room")
            case "splits":
                await team.disconnect(worker, other, channel="room")
        assert worker.agent.is_processing
        slow.go.set()

        # The graph it is in now hears that the work was done.
        repository = team.drives.manager_for(worker.graph_id).repository
        while not any(
            one.state == "acknowledged"
            for one in await repository.list_deliveries(drive.drive_id)
        ):
            await team.drives.manager_for(worker.graph_id).dispatcher.drain()
        assert slow.call_count == 1
