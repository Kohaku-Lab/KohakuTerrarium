"""The list of drives in the inline terminal, on the drives of a real engine."""

import re

import pytest

from kohakuterrarium.terminal.rich.dialogs.drive import format as fmt
from kohakuterrarium.terminal.rich.dialogs.drive.overlay import DriveOverlay
from kohakuterrarium.terrarium.drive.models import DriveStatus
from tests.helpers.creatures.drive_graph import USER, drive_graph
from tests.helpers.terminal.screens import ANSI


class _Panel:
    """The overlay, and what a person presses and reads."""

    def __init__(self, graph, **options):
        self.graph = graph
        self.pending = []
        options = {"get_engine": lambda: graph and graph.engine, **options}
        self.overlay = DriveOverlay(
            get_creature_id=lambda: "alice",
            schedule=self.pending.append,
            on_invalidate=lambda: None,
            **options,
        )
        self.overlay.open()

    async def press(self, *keys):
        for key in keys:
            if len(key) == 1:
                self.overlay.handle_text(key)
            else:
                self.overlay.handle_key(key)
            await self.settle()

    async def settle(self):
        while self.pending:
            await self.pending.pop(0)

    def text(self):
        return " ".join(ANSI.sub("", self.overlay.render(140)).split())

    def titles(self):
        """The drives of the list, without the one that was just acted on."""
        listed = re.sub(r"✓ \w+ · drive-\w+", "", self.text())
        return re.findall(r"drive-\w+", listed)


@pytest.fixture
async def graph():
    async with drive_graph() as graph:
        yield graph


async def test_the_list_by_creature_graph_and_status(graph):
    await graph.add_drive("drive-low", "alice", priority=1)
    done = await graph.add_drive("drive-done", "alice", priority=99)
    await graph.add_drive("drive-high", "alice", priority=9)
    await graph.add_drive("drive-bob", "bob")
    await graph.add_drive("drive-zed", "zed")
    panel = _Panel(graph)
    await panel.settle()
    drives = ["drive-done", "drive-high", "drive-low"]
    assert panel.titles() == drives and "alice" in panel.text()
    await panel.press("enter", "c", "y", "escape")
    assert (await graph.drive(done)).record.status.value == "cancelled"
    # what is over stands at the end, and "s" leaves it out
    assert panel.titles() == ["drive-high", "drive-low", "drive-done"]
    await panel.press("s")
    assert panel.titles() == ["drive-high", "drive-low"]
    await panel.press("s", "s", "s")

    # "m" goes through the creatures of this graph only, Tab shows all of it
    await panel.press("m")
    assert panel.titles() == ["drive-bob"] and "bob" in panel.text()
    await panel.press("m")
    assert "drive-high" in panel.titles()
    await panel.press("tab")
    assert set(panel.titles()) == {*drives, "drive-bob"}

    # one that is made elsewhere appears when the engine says so
    await graph.add_drive("drive-new", "alice")
    panel.overlay.note_event()
    await panel.settle()
    assert "drive-new" in panel.titles()


async def test_a_drive_is_paused_reported_on_and_started_again(graph):
    drive = await graph.add_drive("drive-one", "alice")

    async def status():
        return (await graph.drive(drive)).record.status.value

    panel = _Panel(graph)
    await panel.settle()
    await panel.press("enter", "p", "n")
    assert await status() == "active"
    await panel.press("p", "y")
    assert await status() == "paused"
    assert "Paused by the user" in panel.text()
    await panel.press("p")
    assert "not possible for this drive now" in panel.text()
    assert await status() == "paused"

    await panel.press("g", *"did itt", "backspace", "enter")
    assert await graph.notes(drive) == ["did it"]
    assert "did it" in panel.text()
    await panel.press("c", "y")
    assert await status() == "cancelled"
    await panel.press("r", "enter")
    assert await status() == "active"


async def test_a_new_goal_is_for_the_creature_in_view(graph):
    panel = _Panel(graph)
    await panel.settle()
    await panel.press("n", "x", "escape", "n", "enter", "escape")
    assert panel.overlay._rows == []
    await panel.press("m", "n", *"ship itt", "backspace", "enter")
    assert "new drive: ship it" in panel.text()
    (row,) = panel.overlay._rows
    goal = await graph.drive(row["drive_id"])
    assert (goal.record.kind, goal.assignee_creature_id) == ("goal", "bob")
    assert goal.record.spec["objective"] == "ship it"
    assert goal.record.spec["autonomy"] == "continue_when_ready"


async def test_a_refusal_and_a_missing_engine_are_said(graph):
    drive = await graph.add_drive("drive-one", "alice")
    panel = _Panel(graph)
    await panel.settle()
    await panel.press("enter")
    # somebody else ends it meanwhile
    record = (await graph.drive(drive)).record
    await graph.service.transition_drive(
        drive,
        DriveStatus.CANCELLED,
        expected_revision=record.revision,
        actor=USER,
        is_privileged=True,
    )
    await panel.press("p", "y")
    assert "changed meanwhile" in panel.text()
    assert (await graph.drive(drive)).record.status is DriveStatus.CANCELLED

    nowhere = _Panel(None)
    await nowhere.settle()
    assert "no drive runtime" in nowhere.text()


@pytest.mark.parametrize(
    "status, allowed, offered",
    [
        ("active", ("report_progress",), {"progress"}),
        ("active", ("transition", "report_progress"), {"pause", "cancel", "progress"}),
        ("paused", ("transition",), {"resume", "cancel"}),
        ("cancelled", ("transition",), {"restart"}),
        ("active", (), set()),
    ],
)
def test_only_what_the_server_allows_now_is_offered(status, allowed, offered):
    row = {"status": status, "allowed_actions": allowed}
    assert {action["id"] for action in fmt.enabled_actions(row)} == offered


def test_what_needs_attention_is_written_not_only_coloured():
    row = {
        "status": "blocked",
        "availability": "registration_disabled",
        "assignment_state": "orphaned",
    }
    badges = {text for text, _ in fmt.warning_badges(row)}
    assert {"its kind is switched off", "nobody has it", "needs you"} <= badges
    assert fmt.status_meta("blocked")[1] == "blocked"
