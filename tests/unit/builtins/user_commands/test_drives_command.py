"""``/drives`` against a service that has a Drive runtime: who may change which drive."""

import pytest

from kohakuterrarium.builtins.user_commands import get_builtin_user_command
from kohakuterrarium.modules.user_command.base import UserCommandContext
from kohakuterrarium.studio.sessions.drives import drives as facade
from kohakuterrarium.terrarium import Terrarium
from kohakuterrarium.terrarium.creature.host import Creature
from kohakuterrarium.terrarium.drive.config import (
    DriveRuntimeConfig,
    default_registrations,
)
from kohakuterrarium.terrarium.drive.models import ActorRef
from kohakuterrarium.terrarium.service.service import LocalTerrariumService
from kohakuterrarium.testing.terrarium import _FakeAgent


class _Drives:
    """The command in the graph of one creature, and its records."""

    def __init__(self, engine, root):
        self.service = LocalTerrariumService(engine)
        self.root = root

    async def __call__(self, args, principal="user:ops", **extra):
        extra = {
            "service": self.service,
            "creature_id": self.root.creature_id,
            "principal": principal,
            **extra,
        }
        command = get_builtin_user_command("drives")
        return await command.execute(args, UserCommandContext(extra=extra))

    async def records(self):
        return await facade.list_records(
            self.service,
            graph_id=self.root.graph_id,
            actor=ActorRef("user", "ops"),
            is_privileged=True,
        )


@pytest.fixture
async def drives():
    async with Terrarium(
        drive_config=DriveRuntimeConfig(enabled=True),
        drive_registrations=default_registrations(),
    ) as engine:
        root = await engine.add_creature(
            Creature(
                creature_id="root",
                name="root",
                agent=_FakeAgent(name="root"),
                is_privileged=True,
            )
        )
        yield _Drives(engine, root)


async def test_a_drive_is_made_listed_shown_and_paused_by_who_may(drives):
    made = await drives("create --kind generic --title watch-deploy", is_operator=True)
    assert "Drive created" in made.output
    listing = await drives("list", is_operator=True)
    assert "watch-deploy" in listing.output and listing.data["type"] == "list"
    (record,) = await drives.records()
    drive, revision = record["drive_id"], record["revision"]
    shown = await drives(f"show {drive}", is_operator=True)
    assert drive in shown.output and shown.data["type"] == "info_panel"

    # without the revision it saw, and without the right (not said counts as not given)
    refused = await drives(f"pause {drive}", is_operator=True)
    assert "--revision" in refused.error
    for right in ({"is_operator": False}, {}):
        refused = await drives(
            f"pause {drive} --revision {revision}", principal="user:bob", **right
        )
        assert "permission" in refused.error.lower()
    assert (await drives.records())[0]["status"] == record["status"]

    paused = await drives(f"pause {drive} --revision {revision}", is_operator=True)
    fields = {field["key"]: field["value"] for field in paused.data["fields"]}
    assert fields["last change"].startswith("Paused by the user, ")
    assert (await drives.records())[0]["status"] == "paused"


async def test_without_a_creature_or_an_engine_it_says_so(drives):
    assert "focused creature" in (await drives("list", creature_id="")).error
    assert "terrarium" in (await drives("list", service=None)).error
