"""An engine with a Drive runtime: alice and bob in one graph, zed in another."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.drive.config import (
    DriveRuntimeConfig,
    default_registrations,
)
from kohakuterrarium.terrarium.drive.models import ActorRef
from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest
from kohakuterrarium.terrarium.drive.service.wire import DriveView
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.terrarium import _FakeAgent

USER = ActorRef("user", "local")


class DriveGraph:
    """The engine, and what a user does to its drives without a surface."""

    def __init__(self, engine: Terrarium) -> None:
        self.engine = engine
        self.service = LocalTerrariumService(engine)

    async def add_drive(self, title: str, for_whom: str, priority: int = 0) -> str:
        """The id of a new drive that ``for_whom`` is to follow."""
        graph = self.engine.get_creature(for_whom).graph_id
        request = CreateDriveRequest(
            kind="generic",
            title=title,
            scope_type="graph",
            scope_id=graph,
            owner=USER,
            owner_scope="actor",
            created_by=USER,
            assignee_creature_id=for_whom,
            priority=priority,
        )
        view = await self.service.create_drive(
            request, graph_id=graph, actor=USER, operator=True
        )
        return view.record.drive_id

    async def drive(self, drive_id: str) -> DriveView:
        return await self.service.get_drive(drive_id, actor=USER, is_privileged=True)

    async def ids(self) -> list[str]:
        found = await self.service.list_drives(actor=USER, is_privileged=True)
        return [view.record.drive_id for view in found]

    async def notes(self, drive_id: str) -> list[str]:
        """What was reported as progress."""
        found = await self.service.list_drive_progress(
            drive_id, actor=USER, is_privileged=True
        )
        return [progress.summary for progress in found]


@asynccontextmanager
async def drive_graph() -> AsyncIterator[DriveGraph]:
    async with Terrarium(
        drive_config=DriveRuntimeConfig(enabled=True),
        drive_registrations=default_registrations(),
    ) as engine:
        for name in ("alice", "bob", "zed"):
            creature = Creature(
                creature_id=name,
                name=name,
                agent=_FakeAgent(name=name),
                is_privileged=name != "bob",
            )
            graph = engine.get_creature("alice").graph_id if name == "bob" else None
            await engine.add_creature(creature, graph=graph)
        yield DriveGraph(engine)


__all__ = ["USER", "DriveGraph", "drive_graph"]
