"""A command run through the service knows the Drives and has no rights by itself."""

import pytest

from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.creature.ops import agent_execute_command
from kohakuterrarium.terrarium.drive.config import (
    DriveRuntimeConfig,
    default_registrations,
)
from kohakuterrarium.terrarium.drive.models import ActorRef
from kohakuterrarium.terrarium.drive.service import calls as facade
from kohakuterrarium.terrarium.engine.engine import Terrarium
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.terrarium import _FakeAgent

pytestmark = pytest.mark.timeout(30)

OPS = ActorRef("service", "ops")


class _Result:
    output = "ran"
    error = None
    success = True
    data = None


class _LiveCmd:
    """A plugin-contributed command that lives only in the agent registry."""

    seen: dict | None = None

    async def execute(self, args, context):
        type(self).seen = dict(context.extra or {})
        return _Result()


class _StubAgent:
    session = None
    name = "stub"

    def list_user_commands(self):
        return {"mycmd": _LiveCmd()}


async def _service_with_drive():
    engine = Terrarium(
        drive_config=DriveRuntimeConfig(enabled=True),
        drive_registrations=default_registrations(),
    )
    await engine.__aenter__()
    root = Creature(
        creature_id="root",
        name="root",
        agent=_FakeAgent(name="root"),
        is_privileged=True,
    )
    await engine.add_creature(root)
    svc = LocalTerrariumService(engine)
    await facade.create_record(
        svc,
        graph_id=root.graph_id,
        actor=OPS,
        body={"kind": "generic", "title": "watch-me"},
        is_privileged=True,
        operator=True,
    )
    return svc, engine


async def test_service_execute_command_supplies_drive_context():
    svc, engine = await _service_with_drive()
    try:
        resp = await svc.execute_command("root", "drives", "list")
        assert resp["success"] is True, resp
        assert "watch-me" in (resp["output"] or "")
    finally:
        await engine.shutdown()


async def test_missing_operator_context_defaults_unprivileged():
    _LiveCmd.seen = None
    await agent_execute_command(_StubAgent(), "mycmd", "")
    assert _LiveCmd.seen["is_operator"] is False
