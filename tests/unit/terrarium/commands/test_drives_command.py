"""``/drives`` against a service that has a Drive runtime: who may change which drive."""

import pytest

from kohakuterrarium.builtins.user_commands import get_builtin_user_command
from kohakuterrarium.modules.user_command.base import UserCommandContext
from tests.helpers.creatures.drive_graph import drive_graph


class _Drives:
    """The command in the graph of one creature, and its records."""

    def __init__(self, graph):
        self.graph = graph

    async def __call__(self, args, principal="user:ops", **extra):
        extra = {
            "service": self.graph.service,
            "creature_id": "alice",
            "principal": principal,
            **extra,
        }
        command = get_builtin_user_command("drives")
        return await command.execute(args, UserCommandContext(extra=extra))


@pytest.fixture
async def drives():
    async with drive_graph() as graph:
        yield _Drives(graph)


async def test_a_drive_is_made_listed_shown_and_paused_by_who_may(drives):
    made = await drives("create --kind generic --title watch-deploy", is_operator=True)
    assert "Drive created" in made.output
    listing = await drives("list", is_operator=True)
    assert "watch-deploy" in listing.output and listing.data["type"] == "list"
    (drive,) = await drives.graph.ids()
    assert drive in listing.output
    record = (await drives.graph.drive(drive)).record
    revision = record.revision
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
    assert (await drives.graph.drive(drive)).record == record

    paused = await drives(f"pause {drive} --revision {revision}", is_operator=True)
    fields = {field["key"]: field["value"] for field in paused.data["fields"]}
    assert fields["last change"].startswith("Paused by the user, ")
    assert (await drives.graph.drive(drive)).record.status.value == "paused"


async def test_without_a_creature_or_an_engine_it_says_so(drives):
    assert "focused creature" in (await drives("list", creature_id="")).error
    assert "terrarium" in (await drives("list", service=None)).error
