"""What the inline terminal writes of the events of a creature."""

import asyncio

import pytest
from rich.text import Text

from kohakuterrarium.builtins.cli_rich.app.app import RichCLIApp
from kohakuterrarium.builtins.cli_rich.live_region import render_to_ansi
from kohakuterrarium.builtins.cli_rich.output import RichCLIOutput
from kohakuterrarium.core.agent import Agent
from kohakuterrarium.core.config.types import AgentConfig
from kohakuterrarium.modules.output.event import OutputEvent, UIReply
from kohakuterrarium.modules.user_command.base import (
    BaseUserCommand,
    CommandLayer,
    UserCommandResult,
)
from kohakuterrarium.testing.llm import ScriptedLLM, ScriptEntry
from tests.helpers.screens import ANSI
from tests.helpers.waiting import wait_until

HOSTILE = "[/red] [done] [/etc/passwd] [] [b]x"
UI_SPEC = {
    "title": "Count",
    "state": {"n": 1},
    "root": {
        "type": "stack",
        "children": [
            {"type": "stat", "label": "n", "value": "{{ n }}"},
            {"type": "button", "label": "Add", "set": {"n": "n + 1"}},
        ],
    },
}


class _Aside(BaseUserCommand):
    name = "aside"
    aliases = ["by-the-way"]
    description = "A question beside the work"
    layer = CommandLayer.AGENT
    safe_while_busy = True

    async def _execute(self, args, context):
        return UserCommandResult(
            output=f"beside: {args} {HOSTILE}",
            data={"type": "side_conversation", "job_id": "side-1"},
        )


class _Terminal:
    def __init__(self, agent):
        self.agent = agent
        self.app = RichCLIApp(agent)
        self.app._wire_command_registry()
        self.router = agent.output_router
        self.router.default_output = RichCLIOutput(self.app)
        self.app.committer.set_capture_target("here")

    def lines(self):
        """What was written above the prompt, as a person reads it."""
        written = []
        for _, args in self.app.committer.captured_for("here"):
            for one in args:
                rich = Text.from_markup(one) if isinstance(one, str) else one
                written.append(ANSI.sub("", render_to_ansi(rich, 200)).strip())
        return written

    def tell(self, kind, detail, **metadata):
        self.router.notify_activity(kind, detail, metadata=metadata)


@pytest.fixture
async def terminal():
    llm = ScriptedLLM(
        [ScriptEntry("A long answer. " * 100, delay_per_chunk=0.05), "Later."]
    )
    config = AgentConfig(name="alice", system_prompt="plain")
    agent = await Agent.build(config, llm=llm, user_commands={"aside": _Aside()})
    async with agent:
        yield _Terminal(agent)


async def test_what_others_wrote_is_shown_as_they_wrote_it(terminal):
    terminal.tell("command_result", HOSTILE, command="/help", source="cli")
    terminal.tell("command_error", HOSTILE, command="/nope arg", source="cli")
    terminal.tell("btw_started", HOSTILE, job_id="job")
    terminal.tell("btw_result", HOSTILE, job_id="job", error="oops")
    await terminal.router.emit(
        OutputEvent(type="notification", payload={"title": HOSTILE, "text": HOSTILE})
    )
    await terminal.router.emit(OutputEvent(type="progress", payload={"label": HOSTILE}))
    lines = terminal.lines()
    assert len(lines) == 6 and all(HOSTILE in line for line in lines)
    assert "help" in lines[0] and "nope" in lines[1]
    assert all("side conversation job" in line for line in lines[2:4])

    fields = {name: HOSTILE for name in ("title", "subtitle", "body", "footer")}
    fields["fields"] = [{"label": HOSTILE, "value": HOSTILE}]
    fields["actions"] = [{"style": "link", "label": HOSTILE, "url": "https://x.test"}]
    await terminal.router.emit(OutputEvent(type="card", payload=fields))
    assert terminal.lines()[-1].count(HOSTILE) == 7


async def test_results_that_arrive_together_are_counted_by_tool(terminal):
    labels = ["bash[6ebd80]", "read[fbce44]", "read[0e88b3]"]
    terminal.tell("background_result", "", labels=labels, count=3)
    assert "3 results delivered: read ×2 · bash ×1" in terminal.lines()[-1]


async def test_a_compaction_is_told_only_when_no_answer_is_being_written(terminal):
    app = terminal.app
    app.on_compact_end(3)
    assert "3 messages summarized" in terminal.lines()[-1]

    app.live_region.start_message()
    app.on_text_chunk("The answer is")
    app.on_compact_skipped("too_short")
    assert len(terminal.lines()) == 1
    app.on_processing_end()
    answer, told = terminal.lines()[1:]
    assert answer.endswith("The answer is") and "nothing to summarize yet" in told


async def test_a_command_beside_the_work_leaves_the_turn_alone(terminal):
    app = terminal.app
    app._handle_submit("think long")
    turn = app._pending_task
    await wait_until(lambda: terminal.agent.is_processing, timeout=10)
    app._handle_submit("/by-the-way why?")
    await wait_until(lambda: "beside: why?" in terminal.lines()[-1], timeout=10)
    assert "side conversation side-1" in terminal.lines()[-1]
    assert HOSTILE in terminal.lines()[-1]
    assert terminal.agent.is_processing and not turn.done()
    app._on_ctrl_c()
    await asyncio.wait_for(turn, 10)


async def test_a_widget_is_a_card_whose_buttons_change_it(terminal):
    overlay, router = terminal.app.bus_overlay, terminal.router
    assert router.ui_renderers() == {"kt.ui": 1}
    handle = await router.widgets.open(
        "kt.ui", UI_SPEC, state={"n": 1}, title="Count", interactive=False
    )
    assert "n: 1" in ANSI.sub("", overlay.render(100, 30))
    overlay.handle_key("enter")
    assert handle.state == {"n": 2}
    assert "n: 2" in ANSI.sub("", overlay.render(100, 30))
    await handle.close()
    assert overlay.visible is False
    assert "closed" in terminal.lines()[-1]


async def test_a_question_answered_elsewhere_goes_away(terminal):
    question = OutputEvent(type="confirm", id="q", interactive=True)
    asked = asyncio.create_task(terminal.router.emit_and_wait(question))
    await wait_until(lambda: terminal.app.bus_overlay.visible, timeout=10)
    assert terminal.router.submit_reply(UIReply(event_id="q", action_id="yes"))
    await asked
    assert terminal.app.bus_overlay.visible is False
