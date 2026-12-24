"""The inline terminal in front of an engine with several creatures.

The journey with a real prompt is in ``tests/integration/test_terminal_run.py``; here
is what two creatures do at the same time, and what comes and goes.
"""

import asyncio
from types import SimpleNamespace

import pytest
from rich.text import Text

from kohakuterrarium import Terrarium
from kohakuterrarium.builtins.cli_rich.app.app import RichCLIApp
from kohakuterrarium.builtins.cli_rich.live_region import render_to_ansi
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
STORY = ScriptEntry("Once upon a time. " * 200, match="story", delay_per_chunk=0.05)


class _Echo(BaseUserCommand):
    """Says back what it was given, and for whom."""

    name = "echo"
    aliases = ["say"]
    description = "Say it back"
    layer = CommandLayer.AGENT
    needs_engine = True

    async def _execute(self, args, context):
        who = context.extra["engine"].get_creature(context.extra["creature_id"]).name
        operator = context.extra["is_operator"] and context.extra["service"].engine
        assert operator is context.extra["engine"]
        return UserCommandResult(output=f"{who}: {args}")


class _Terminal:
    """The app, and its creatures by name."""

    def __init__(self, engine):
        self.engine = engine
        self.app = None

    async def add(self, name):
        llm = ScriptedLLM([STORY, ScriptEntry(f"{name} heard it.")])
        llm.model = f"model-of-{name}"
        return await self.engine.add_creature(
            AgentConfig(name=name, system_prompt="plain"),
            llm=llm,
            io="headless",
            start=True,
        )

    def open(self, focus):
        self.app = RichCLIApp(focus.agent)
        self.app.setup_multi_creature(self.engine, focus.creature_id)
        for creature in self.engine.list_creatures():
            self.app.mount_creature_sink(creature)
        self.app.start_engine_watch()

    def __getitem__(self, name):
        (found,) = (one for one in self.engine.list_creatures() if one.name == name)
        return found

    def look_at(self, name):
        self.app.set_focus(self[name].creature_id)

    def log(self, name):
        """What stays above the prompt while this creature is in view."""
        kept = self.app.committer.captured_for(self[name].creature_id)
        return "\n".join(
            one if isinstance(one, str) else ANSI.sub("", render_to_ansi(one, 100))
            for _, args in kept
            for one in args
        )

    def is_busy(self, name):
        return self.app.live_region_widgets[self[name].creature_id].needs_animation


@pytest.fixture
async def terminal():
    async with Terrarium() as engine:
        terminal = _Terminal(engine)
        for name in ("alice", "bob", "carol"):
            await terminal.add(name)
        terminal.open(terminal["alice"])
        yield terminal
        await terminal.app.teardown_multi_creature()


def _question(who):
    return OutputEvent(
        type="confirm",
        id=f"confirm-{who}",
        interactive=True,
        payload={"prompt": f"Deploy {who}?", "options": [{"id": who, "label": "Yes"}]},
    )


async def test_two_work_at_once_and_a_stop_is_for_the_one_in_view(terminal):
    app = terminal.app
    app._handle_submit("a story")
    app._handle_submit("@bob a story")
    heard = {
        name: terminal[name].agent.controller.llm.call_log for name in ("alice", "bob")
    }
    await wait_until(lambda: heard["alice"] and heard["bob"], timeout=10)
    assert terminal.is_busy("alice") and terminal.is_busy("bob")
    assert not terminal.is_busy("carol")

    # words for the one in view, who changes before they arrive
    app._handle_submit("and faster")
    terminal.look_at("bob")
    app._on_ctrl_c()
    await wait_until(lambda: not terminal.is_busy("bob"), timeout=10)
    assert terminal.is_busy("alice")
    terminal.look_at("alice")
    app._on_ctrl_c()
    await wait_until(lambda: "alice heard it." in terminal.log("alice"), timeout=10)
    assert "and faster" in str(heard["alice"][-1])
    assert "and faster" not in str(heard["bob"])
    assert "heard it." not in terminal.log("bob")


async def test_an_answer_goes_to_the_one_that_asked(terminal):
    asked = [
        asyncio.create_task(
            terminal[name].agent.output_router.emit_and_wait(_question(name))
        )
        for name in ("bob", "carol")
    ]
    overlay = terminal.app.bus_overlay
    await wait_until(lambda: len(overlay.pending_event_ids) == 2, timeout=10)
    assert terminal.app.roster_visible() is False
    assert overlay.handle_key("enter") and overlay.handle_key("enter")
    replies = [await asyncio.wait_for(task, 10) for task in asked]
    assert [reply.action_id for reply in replies] == ["bob", "carol"]

    # one that is answered elsewhere is no longer asked here
    router = terminal["bob"].agent.output_router
    asking = asyncio.create_task(router.emit_and_wait(_question("later")))
    await wait_until(lambda: overlay.visible, timeout=10)
    router.submit_reply(UIReply(event_id="confirm-later", action_id="later"))
    await asking
    await wait_until(lambda: not overlay.visible, timeout=10)
    assert terminal.app.roster_visible() is True


async def test_what_one_does_stays_with_it(terminal):
    router = terminal["bob"].agent.output_router
    note = {"title": "Build", "text": "is complete", "level": "success"}
    await router.emit(OutputEvent(type="notification", payload=note))
    router.notify_activity("command_error", "Unknown", metadata={"command": "/nope"})
    router.notify_activity(
        "tool_start", "[bash] pwd", metadata={"job_id": "job-1", "args": {"cmd": "pwd"}}
    )
    await wait_until(lambda: terminal.is_busy("bob"), timeout=10)
    assert "is complete" in terminal.log("bob") and "Unknown" in terminal.log("bob")
    assert terminal.log("alice") == "" and not terminal.is_busy("alice")
    # Only an answer is news, and once, in however many pieces it comes.
    assert "●" not in terminal.app.roster_ansi(150)
    for count in ("●1", "●2"):
        for piece in ("Half of it", " and the rest"):
            await router.emit(OutputEvent(type="text", content=piece))
        await wait_until(lambda: count in terminal.app.roster_ansi(150), timeout=10)
        await router.emit(OutputEvent(type="processing_end"))
    terminal.look_at("bob")
    assert "●" not in terminal.app.roster_ansi(150)
    assert "bash" in terminal.app.live_region.to_ansi(100)
    for name in ("alice", "bob", "carol"):
        terminal.look_at(name)
        assert f"model-of-{name}" in terminal.app.live_region.footer_to_ansi(100)


async def test_what_waits_to_be_written_does_not_follow_to_the_next_page(
    terminal, capsys
):
    """Output waits until the terminal is free; the user may have gone on by then."""
    app, written = terminal.app, []

    def seen(words):
        written.append(capsys.readouterr().out)
        return words in "".join(written)

    app.committer.remember(terminal["bob"].creature_id, "text", "bob's reply")
    app.app = SimpleNamespace(invalidate=lambda: None)
    app.committer.text("alice's answer")
    terminal.look_at("bob")
    await wait_until(lambda: seen("bob's reply"), timeout=10)
    _, cleared, page = "".join(written).partition("\x1b[2J")
    assert cleared and page.index("bob") < page.index("bob's reply")
    assert "alice's answer" not in "".join(written)
    terminal.look_at("alice")
    await wait_until(lambda: seen("alice's answer"), timeout=10)


async def test_a_command_is_for_the_one_in_view_and_says_plain_text(terminal):
    app = terminal.app
    app._wire_command_registry()
    bob = terminal["bob"].agent
    bob._extra_user_commands = {"echo": _Echo()}
    bob.refresh_user_commands()
    await app._handle_slash("/say hello")
    assert "Unknown command" in terminal.log("alice")
    terminal.look_at("bob")
    await app._handle_slash(f"/say {HOSTILE}")
    said = terminal.log("bob").splitlines()[-1]
    assert Text.from_markup(said).plain == f"bob: {HOSTILE}"


async def test_only_a_privileged_one_speaks_to_all(terminal):
    def heard(name):
        return str(terminal[name].agent.controller.llm.call_log)

    terminal["bob"].is_privileged = False
    terminal.look_at("bob")
    await terminal.app.broadcast_to_all("hello everyone")
    assert "requires a privileged focused creature" in terminal.log("bob")
    terminal["alice"].is_privileged = True
    terminal.look_at("alice")
    # the first to hear it takes long to answer, the others do not wait for that
    saying = asyncio.create_task(terminal.app.broadcast_to_all("tell a story"))
    names = ("alice", "bob", "carol")
    await wait_until(
        lambda: all("tell a story" in heard(name) for name in names), timeout=10
    )
    assert "hello everyone" not in "".join(map(heard, names))
    for name in names:
        terminal[name].agent.interrupt()
    await saying


async def test_creatures_come_and_go_while_it_is_open(terminal):
    app = terminal.app
    before = app.focus_controller.count
    dave = await terminal.add("dave")
    await wait_until(lambda: app.focus_controller.count == before + 1, timeout=10)
    assert "dave" in app.roster_ansi(150)
    app._handle_submit("@dave hello")
    await wait_until(lambda: "dave heard it." in terminal.log("dave"), timeout=10)

    # the one in view goes: the next one is in view
    alice, bob = terminal["alice"], terminal["bob"]
    await terminal.engine.remove_creature(alice)
    await wait_until(lambda: app.agent is bob.agent, timeout=10)
    assert "alice" not in app.roster_ansi(150)

    shown = bob.agent.output_router.default_output
    await app.teardown_multi_creature()
    assert bob.agent.output_router.default_output is not shown
    assert dave.agent.output_router.default_output is not None
