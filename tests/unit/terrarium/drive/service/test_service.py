"""Unit tests for :mod:`terrarium.drive.service` — the TerrariumService Drive surface.

Two halves:

- :class:`LocalTerrariumService` drives a REAL Drive-enabled engine through the
  full read/write DTO surface, folding records into :class:`DriveView`s with
  actor-scoped ``allowed_actions``;
- the Remote / MultiNode services must expose EVERY Drive method as a typed
  :class:`CrossNodeDriveNotSupportedError` stub (never ``AttributeError``) so
  Phase H's routing has an explicit disposition to replace.
"""

import pytest

from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.drive.config import (
    DriveRuntimeConfig,
    default_registrations,
)
from kohakuterrarium.terrarium.drive.errors import DriveError
from kohakuterrarium.terrarium.drive.models import ActorRef
from kohakuterrarium.terrarium.drive.requests import CreateDriveRequest, DrivePatch
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.terrarium import _FakeAgent

pytestmark = pytest.mark.timeout(30)

ADMIN = ActorRef("service", "ops")


def _create_req(graph_id, **over) -> CreateDriveRequest:
    base = dict(
        kind="generic",
        title="watch",
        scope_type="graph",
        scope_id=graph_id,
        owner=ADMIN,
        owner_scope="service",
        created_by=ADMIN,
        spec={"x": 1},
    )
    base.update(over)
    return CreateDriveRequest(**base)


class TestMultiGraph:
    async def test_per_drive_ops_resolve_the_owning_graph(self):
        # Phase F partitions the runtime per graph. A service that routed through
        # ``manager_for("")`` would spawn a phantom graph and miss the drive;
        # per-drive ops must resolve the OWNING graph's manager.
        engine = Terrarium(
            drive_config=DriveRuntimeConfig(enabled=True),
            drive_registrations=default_registrations(),
        )
        await engine.__aenter__()
        try:
            a = Creature(
                creature_id="a",
                name="a",
                agent=_FakeAgent(name="a"),
                is_privileged=True,
            )
            b = Creature(
                creature_id="b",
                name="b",
                agent=_FakeAgent(name="b"),
                is_privileged=True,
            )
            await engine.add_creature(a)
            await engine.add_creature(b)  # separate graph
            assert a.graph_id != b.graph_id
            svc = LocalTerrariumService(engine)
            va = await svc.create_drive(
                _create_req(a.graph_id),
                graph_id=a.graph_id,
                actor=ADMIN,
                is_privileged=True,
            )
            vb = await svc.create_drive(
                _create_req(b.graph_id, title="other"),
                graph_id=b.graph_id,
                actor=ADMIN,
                is_privileged=True,
            )
            # get resolves the right graph for each id.
            assert (
                await svc.get_drive(va.record.drive_id, actor=ADMIN)
            ).record.title == "watch"
            assert (
                await svc.get_drive(vb.record.drive_id, actor=ADMIN)
            ).record.title == "other"
            # graph-scoped list only shows that graph's drive.
            only_a = await svc.list_drives(actor=ADMIN, graph_id=a.graph_id)
            assert {v.record.drive_id for v in only_a} == {va.record.drive_id}
            # graph-less list aggregates across graphs.
            everything = await svc.list_drives(actor=ADMIN)
            assert {va.record.drive_id, vb.record.drive_id} <= {
                v.record.drive_id for v in everything
            }
            # a per-drive mutation on b's drive routes to b's manager.
            updated = await svc.update_drive(
                vb.record.drive_id,
                DrivePatch(priority=5),
                expected_revision=vb.record.revision,
                actor=ADMIN,
                is_privileged=True,
            )
            assert updated.record.priority == 5
        finally:
            await engine.shutdown()


class TestExplicitlyDisabledEngine:
    async def test_runtime_status_disabled(self):
        engine = Terrarium(drive_config=DriveRuntimeConfig(enabled=False))
        async with engine:
            svc = LocalTerrariumService(engine)
            status = await svc.drive_runtime_status()
            assert status.enabled is False
            assert await svc.list_drive_registrations() == ()
            with pytest.raises(DriveError, match="not enabled"):
                await svc.get_drive("nope", actor=ADMIN)
