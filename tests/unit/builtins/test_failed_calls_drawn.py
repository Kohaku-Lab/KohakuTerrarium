"""A failed call in the three terminals, live and out of the saved session.

Fault: a terminal that shows only the reason hides what the command printed, and one that
reads the saved event by itself says something else after a restart.
"""

import io
from types import SimpleNamespace

import pytest
from kohakutui import App
from rich.console import Console

from kohakuterrarium.core.jobs.ending import ending_of
from kohakuterrarium.core.jobs.job import JobResult
from kohakuterrarium.terminal.ktui.history.replay import replay
from kohakuterrarium.terminal.ktui.output import KtuiOutput
from kohakuterrarium.terminal.ktui.view.view import CreatureView
from kohakuterrarium.terminal.rich.commit import ScrollbackCommitter, SessionReplay
from kohakuterrarium.terminal.rich.live_region import LiveRegion
from kohakuterrarium.terminal.rich.output import RichCLIOutput
from kohakuterrarium.terminal.textual.output import TUIOutput
from kohakuterrarium.terminal.textual.session import TUISession
from kohakuterrarium.terminal.textual.widgets import ToolBlock
from tests.helpers.waiting import wait_until

JOB = "bash_6ebd80aa"
FAILED = JobResult(JOB, output="1 test failed", exit_code=2)
KIND, LINE, DATA = ending_of(JOB, FAILED).activity(subagent=False)
REASON, PRINTED = "Tool exited with code 2", "1 test failed"
SAVED = [
    {"type": "user_input", "content": "go"},
    {"type": "tool_call", "name": "bash", "call_id": JOB, "args": {}},
    {
        "type": "tool_result",
        "name": "bash",
        "call_id": JOB,
        "output": [{"type": "text", "text": PRINTED}],
        "exit_code": 2,
    },
    {"type": "processing_end"},
]


def _rows(shown):
    """The lines of a screen about the end of the call."""
    return [row for row in shown.splitlines() if REASON in row or PRINTED in row]


async def test_in_ktui():
    screens = []
    for saved in (False, True):
        app = App(backend="test", size=(80, 24), mode="fullscreen").start()
        try:
            view = CreatureView(app, "c", "coder")
            view.focused = True
            if saved:
                replay(view, SAVED)
            else:
                view.render("tool_start", JOB, "bash", "", False)
                KtuiOutput(SimpleNamespace(), view).on_activity_with_metadata(
                    KIND, LINE, {**DATA, "args": {}}
                )
            app.sync()
            app.inject({"key": "ctrl+o"})
            await wait_until(lambda: PRINTED in "\n".join(app.screen()), timeout=5)
            screens.append(_rows("\n".join(app.screen())))
        finally:
            app.stop()
    assert "Ended with code 2" in "".join(screens[0])
    assert screens[0] == screens[1]


def test_in_the_rich_cli(capsys):
    committed = []
    region = LiveRegion()
    region.add_tool(JOB, "bash", "")

    def on_tool_error(**told):
        committed.append(region.update_tool_error(**told))

    app = SimpleNamespace(on_tool_error=on_tool_error)
    output = RichCLIOutput(app)
    output.on_activity_with_metadata(KIND, LINE, DATA)
    console = Console(file=io.StringIO(), width=80)
    console.print(committed[0])
    live = console.file.getvalue()
    assert REASON in live and PRINTED in live

    stub = SimpleNamespace(app=None, _terminal_width=lambda: 80)
    stub.committer = ScrollbackCommitter(stub)
    SessionReplay(stub).replay(SAVED)
    assert len(_rows(capsys.readouterr().out)) == len(_rows(live)) == 2


@pytest.mark.parametrize("saved", [False, True])
async def test_in_the_tui(saved):
    session = TUISession()
    await session.start()
    output = TUIOutput()
    output._tui = session
    async with session._app.run_test(size=(80, 24)) as pilot:
        if saved:
            await output.on_resume(SAVED)
        else:
            output.on_activity_with_metadata(
                "tool_start", f"[{JOB}] ", {"job_id": JOB, "args": {}}
            )
            await pilot.pause()
            output.on_activity_with_metadata(KIND, LINE, DATA)
        await pilot.pause()
        block = session._app.query_one(ToolBlock)
        assert block.state == "error"
        assert block._output_widget.render().plain == f"{REASON}\n{PRINTED}"
