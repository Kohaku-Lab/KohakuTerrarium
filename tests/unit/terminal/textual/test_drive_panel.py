"""The drives in the full-screen terminal, on the drives of a real engine."""

import asyncio

import pytest
from textual.app import App
from textual.widgets import Button

from kohakuterrarium.studio.identity.drive_settings.settings import DriveSettings
from kohakuterrarium.terminal.textual.widgets.drive_panel import DriveScreen
from kohakuterrarium.terminal.textual.widgets.drive_settings_pane import (
    build_settings_from_values,
)
from tests.helpers.creatures.drive_graph import drive_graph
from tests.helpers.terminal.full_terminal import HOSTILE, words
from tests.helpers.waiting import wait_until


class _Panel:
    """The panel, and what a person presses and reads."""

    def __init__(self, graph, pilot):
        self.graph, self.pilot, self.screen = graph, pilot, pilot.app.screen

    def titles(self):
        table = self.screen.query_one("#drive-list")
        rows = [table.get_row_at(n)[1].plain for n in range(table.row_count)]
        return [title.split()[0] for title in rows]

    def actions(self):
        return {button.name for button in self.screen.query("#drive-actions Button")}

    async def shows(self, *titles, status=""):
        await wait_until(
            lambda: self.titles() == list(titles)
            and status in words(self.screen.query_one("#drive-status-line")),
            timeout=10,
            what=lambda: f"{titles} {status}, not {self.titles()}",
        )

    async def detail(self, text):
        await wait_until(
            lambda: text in words(self.screen.query_one("#drive-detail")),
            timeout=10,
            what=text,
        )

    async def press(self, action):
        await wait_until(
            lambda: action in self.actions(), timeout=10, what=f"the button {action}"
        )
        (button,) = (b for b in self.screen.query(Button) if b.name == action)
        button.press()
        await self.pilot.pause()


@pytest.fixture
async def panel():
    async with drive_graph() as graph:
        await graph.add_drive("drive-low", "alice", priority=1)
        await graph.add_drive("drive-high", "alice", priority=9)
        await graph.add_drive("drive-bob", "bob")
        await graph.add_drive("drive-zed", "zed")
        app = App()
        async with app.run_test(size=(120, 45)) as pilot:
            await app.push_screen(
                DriveScreen(graph.service, graph.engine, creature_id="alice")
            )
            yield _Panel(graph, pilot)


async def test_the_list_by_creature_graph_and_status(panel):
    await panel.shows("drive-high", "drive-low", status="creature: alice")
    await panel.press("cancel")
    await panel.pilot.press("y")
    # what is over stands at the end
    await panel.shows("drive-low", "drive-high")
    await panel.pilot.press("f")
    await panel.shows("drive-low", status="filter: active")
    await panel.pilot.press("f", "f", "f", "m")
    await panel.shows("drive-bob", status="creature: bob")
    await panel.pilot.press("m", "v")
    await panel.shows("drive-low", "drive-bob", "drive-high", status="whole graph")
    # one that is made elsewhere appears by itself
    await panel.graph.add_drive("drive-new", "alice", priority=5)
    await panel.shows("drive-new", "drive-low", "drive-bob", "drive-high")


async def test_a_drive_is_paused_and_reported_on(panel):
    drive = await panel.graph.add_drive(HOSTILE, "alice", priority=99)
    await panel.detail(HOSTILE)
    assert (await panel.graph.drive(drive)).record.status.value == "active"
    await panel.press("pause")
    await panel.pilot.press("n")
    await panel.press("pause")
    await panel.pilot.press("y")
    await panel.detail("Paused by the user")
    await wait_until(
        lambda: panel.actions() == {"resume", "cancel", "progress"},
        timeout=10,
        what="the buttons of a paused drive",
    )
    assert len(panel.screen.query("#drive-actions Button")) == 3
    await panel.press("progress")
    await wait_until(
        lambda: panel.pilot.app.focused is not None
        and panel.pilot.app.focused.id == "drive-progress-input",
        timeout=10,
        what="the field for the report",
    )
    await panel.pilot.press(*"did", "enter")
    await panel.detail("did")
    assert await panel.graph.notes(drive) == ["did"]
    assert (await panel.graph.drive(drive)).record.status.value == "paused"


@pytest.mark.parametrize("turns", range(4))
async def test_the_panel_goes_on_when_one_drive_after_another_is_chosen(panel, turns):
    """Fault: the buttons of a drive went while the next one was chosen, and the whole
    terminal stood still."""
    await panel.shows("drive-high", "drive-low")
    await panel.press("pause")
    await panel.pilot.press("n")
    table = panel.screen.query_one("#drive-list")
    for row in (1, 0, 1, 0):
        table.move_cursor(row=row)
        for _ in range(turns):
            await asyncio.sleep(0)
    await panel.pilot.press("f")
    await panel.shows("drive-high", "drive-low", status="filter: active")
    await wait_until(lambda: panel.actions() == {"pause", "cancel", "progress"})


async def test_a_new_goal_is_for_the_creature_in_view(panel):
    await panel.pilot.press("m")
    await panel.shows("drive-bob")
    await panel.pilot.press("n", *"ship", "enter")
    await wait_until(lambda: len(panel.titles()) == 2, timeout=10, what="the goal")
    assert "ship" in panel.titles()
    goals = [await panel.graph.drive(one) for one in await panel.graph.ids()]
    (goal,) = (one for one in goals if one.record.kind == "goal")
    assert goal.assignee_creature_id == "bob"


async def test_details_that_come_as_it_closes_do_not_end_the_terminal(panel):
    """Fault: its parts are gone a moment before what still reads for it is ended."""
    asked, go_on = asyncio.Event(), asyncio.Event()
    read = panel.graph.service.list_drive_progress

    async def slowly(drive_id):
        asked.set()
        await go_on.wait()
        return await read(drive_id)

    panel.graph.service.list_drive_progress = slowly
    await panel.pilot.press("f5")
    await asyncio.wait_for(asked.wait(), 10)
    await panel.screen.query_one("#drive-actions").remove()
    go_on.set()
    await panel.pilot.pause()
    assert panel.pilot.app.is_running


async def test_without_an_engine_it_says_so():
    app = App()
    async with app.run_test(size=(120, 45)) as pilot:
        await app.push_screen(DriveScreen(None, None, creature_id="alice"))
        await pilot.pause()
        assert "no drive runtime" in words(app.screen.query_one("#drive-status-line"))


def test_saved_settings_keep_what_the_pane_does_not_show():
    old = DriveSettings(revision="r1")
    values = {"enabled": True, "retry.max_attempts": 9, "registrations": {"goal": True}}
    new = build_settings_from_values(old, values)
    assert new.revision == "r1", "a change made elsewhere meanwhile is noticed"
    assert new.runtime.enabled and new.registrations["goal"].enabled
    assert new.runtime.retry.max_attempts == 9
    assert new.runtime.retry.initial_backoff_s == old.runtime.retry.initial_backoff_s
    assert new.runtime.spec_max_bytes == old.runtime.spec_max_bytes
