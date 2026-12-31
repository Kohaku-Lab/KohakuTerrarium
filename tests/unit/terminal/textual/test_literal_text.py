"""What others wrote is shown as they wrote it, in every part of the full-screen terminal."""

import pytest
from textual.app import App

from kohakuterrarium.terminal.textual.widgets.blocks import (
    CompactSummaryBlock,
    SubAgentBlock,
    ToolBlock,
)
from kohakuterrarium.terminal.textual.widgets.bus_blocks import CardBlock, ProgressBlock
from kohakuterrarium.terminal.textual.widgets.messages import (
    QueuedMessage,
    StreamingText,
    SystemNotice,
    TriggerMessage,
    UserMessage,
)
from kohakuterrarium.terminal.textual.widgets.panels import (
    RunningPanel,
    ScratchpadPanel,
    SessionInfoPanel,
    TerrariumPanel,
)
from kohakuterrarium.terminal.textual.widgets.ui_event_modals import BusConfirmModal
from tests.helpers.terminal.full_terminal import HOSTILE, words
from tests.helpers.waiting import wait_until

CARD = {
    **{key: HOSTILE for key in ("title", "subtitle", "footer")},
    "fields": [{"label": HOSTILE, "value": HOSTILE}],
    "actions": [{"id": "safe", "label": HOSTILE}],
}


def _finished_subagent(block):
    block.add_tool_line(HOSTILE, HOSTILE)
    block.mark_done(HOSTILE)


PARTS = [
    # the part, what happens to it, how often the text stands in it
    (lambda: UserMessage(HOSTILE), None, 1),
    (lambda: QueuedMessage(HOSTILE), None, 1),
    (lambda: SystemNotice(HOSTILE, command=HOSTILE, error=True), None, 2),
    (lambda: TriggerMessage(HOSTILE, HOSTILE), None, 3),
    (StreamingText, lambda text: text.append(HOSTILE), 1),
    (
        lambda: ToolBlock(HOSTILE, HOSTILE, args_detail=HOSTILE),
        lambda block: block.mark_done(HOSTILE, HOSTILE),
        4,
    ),
    (lambda: SubAgentBlock(HOSTILE, HOSTILE), _finished_subagent, 3),
    (
        lambda: CompactSummaryBlock(HOSTILE),
        lambda block: block.mark_done(HOSTILE),
        1,
    ),
    (lambda: CardBlock(CARD, on_action=lambda *_: None, event_id="event"), None, 6),
    (
        lambda: ProgressBlock("safe", HOSTILE),
        lambda block: block.update_progress(HOSTILE, 1, 1, False, True),
        1,
    ),
    (RunningPanel, lambda panel: panel.add_item("job", HOSTILE), 1),
    (ScratchpadPanel, lambda panel: panel.update_data({HOSTILE: HOSTILE}), 1),
    (
        SessionInfoPanel,
        lambda panel: panel.set_info(
            session_id=HOSTILE, model=HOSTILE, agent_name=HOSTILE
        ),
        2,
    ),
    (
        TerrariumPanel,
        lambda panel: panel.set_topology(
            [{"name": HOSTILE, "running": True}], [{"name": HOSTILE, "type": HOSTILE}]
        ),
        3,
    ),
]


async def test_brackets_are_text_in_every_part():
    app = App()
    async with app.run_test(size=(120, 60)) as pilot:
        for make, then, times in PARTS:
            part = make()
            await app.mount(part)
            if then:
                then(part)
            await pilot.pause()
            assert words(part).count(HOSTILE) >= times, type(part).__name__


@pytest.mark.parametrize("lines", [1, 100])
async def test_a_long_question_scrolls_and_its_buttons_stay(lines):
    answers = []
    detail = "\n".join(f"step {i} {HOSTILE}" for i in range(lines))
    options = [{"id": "allow_once", "label": "Allow"}, {"id": "deny", "label": "Deny"}]
    app = App()
    async with app.run_test(size=(80, 30)) as pilot:
        await app.push_screen(
            BusConfirmModal("Allow tool: bash?", detail, options), answers.append
        )
        await pilot.pause()
        screen = app.screen
        assert words(screen).count(HOSTILE) == lines
        button = screen.query_one("#act-allow_once")
        assert app.focused is button and screen.region.contains_region(button.region)
        scroll = screen.query_one("#bus-confirm-scroll")
        for _ in range(12):
            await pilot.press("pagedown")
        await wait_until(lambda: scroll.scroll_y == scroll.max_scroll_y)
        assert (scroll.max_scroll_y > 50) is (lines > 1)
        hint = screen.query_one("#bus-confirm-container").border_subtitle
        assert bool(hint) is (lines > 1)
        await pilot.click("#act-allow_once")
        await pilot.pause()
    assert answers == [{"action_id": "allow_once"}]


async def test_a_click_on_a_running_job_stops_that_one():
    stopped = []

    class Host(App):
        def compose(self):
            yield RunningPanel()

        def on_running_panel_cancel_requested(self, event):
            stopped.append(event.job_id)

    async with Host().run_test() as pilot:
        panel = pilot.app.query_one(RunningPanel)
        panel.add_item("first", "First")
        panel.add_item("second", "Second")
        await pilot.pause()
        await pilot.click(panel, offset=(4, 0))
        assert stopped == []
        await pilot.click(panel, offset=(4, 2))
        await pilot.pause()
    assert stopped == ["second"]


async def test_every_answer_can_be_read_when_they_do_not_fit_beside_each_other():
    words = ["Allow once", "Always allow bash in this session", "Deny"]
    words.append("Never ask again, in any of my conversations")
    options = [{"id": f"o{n}", "label": word} for n, word in enumerate(words)]
    app = App()
    async with app.run_test(size=(80, 30)) as pilot:
        await app.push_screen(BusConfirmModal("Allow?", "ls", options))
        await pilot.pause()
        for n, word in enumerate(words):
            button = app.screen.query_one(f"#act-o{n}")
            assert app.screen.region.contains_region(button.region)
            assert button.content_size.width >= len(word)
