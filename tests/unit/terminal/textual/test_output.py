"""What the events of creatures look like in the full-screen terminal."""

import asyncio

import pytest
from textual.widgets import Button, Label, TabbedContent
from textual.widgets._markdown import MarkdownFence

from kohakuterrarium.modules.output.event import OutputEvent, UIReply
from kohakuterrarium.terminal.textual.app import IDLE_STATUS, _safe_id
from kohakuterrarium.terminal.textual.output import TUIOutput
from kohakuterrarium.terminal.textual.session import TUISession
from kohakuterrarium.terminal.textual.widgets.blocks import SubAgentBlock, ToolBlock
from kohakuterrarium.terminal.textual.widgets.messages import StreamingText
from kohakuterrarium.terminal.textual.widgets.panels import LoadOlderButton
from tests.helpers.terminal.full_terminal import full_terminal, words
from tests.helpers.waiting import wait_until

LONG = "a-path-without-a-space/" * 10 + "picture.png"
ARGS = {"prompt": LONG, "count": 2, "content": "SECRET body", "_token": "SECRET"}


async def test_the_tabs_say_who_works_who_is_ready_and_who_asks():
    async with full_terminal("alice", "bob") as screen:
        tabs = screen.app.query_one("#chat-tabs", TabbedContent)

        def label(name):
            return tabs.get_tab(f"tab-{_safe_id(name)}").label.plain

        async def shows(title, alice, bob):
            await wait_until(
                lambda: (screen.app.title, label("alice"), label("bob"))
                == (f"KohakuTerrarium - {title}", alice, bob),
                timeout=10,
                what=title,
            )
            status = words(screen.app.query_one("#quick-status"))
            assert (IDLE_STATUS in status) is (title != "working")

        alice, bob = screen.outputs["alice"], screen.outputs["bob"]
        await alice.on_processing_start()
        await shows("working", "alice", "bob")
        await screen.pilot.press("h", "i", "enter")
        assert "hi" in words(screen.app.query_one("#queued-area"))

        # what bob does leaves the tab in view as it is
        await bob.on_processing_start()
        await bob.on_processing_end()
        await shows("working", "alice", "● bob")
        tabs.active = f"tab-{_safe_id('bob')}"
        await shows("agent", "alice", "bob")
        tabs.active = f"tab-{_safe_id('alice')}"
        await shows("working", "alice", "bob")
        question = OutputEvent(type="confirm", id="q", interactive=True)
        asked = asyncio.create_task(screen.routers["bob"].emit_and_wait(question))
        await wait_until(
            lambda: (screen.app.title, label("bob"))
            == ("KohakuTerrarium - input required", "! bob"),
            timeout=10,
            what="the question of bob",
        )
        # looking at it is not an answer
        for name in ("bob", "alice"):
            tabs.active = f"tab-{_safe_id(name)}"
            await wait_until(lambda: screen.app.get_active_tab_name() == name)
            await screen.pilot.pause()
            assert label("bob") == "! bob"
        assert screen.routers["bob"].submit_reply(
            UIReply(event_id="q", action_id="yes")
        )
        await asked
        await shows("working", "alice", "bob")
        await alice._on_stop()
        await shows("agent", "alice", "bob")


async def test_answers_of_commands_and_results_stand_in_the_tab_of_their_creature():
    async with full_terminal("alice", "bob") as screen:
        await screen.outputs["bob"].write("The answer goes on")
        tell = screen.tell
        tell("bob", "command_result", "Available", command="/help", source="tui")
        tell("bob", "command_error", "no such", command="/nope arg", source="tui")
        asked = {"job_id": "side-1", "title": "What is it?"}
        tell("bob", "btw_started", "", **asked)
        tell("bob", "btw_result", "", error="failure", **asked)
        labels = ["bash[6ebd80]", "read[fbce44]", "read[0e88b3]"]
        tell("bob", "background_result", labels=labels, count=3)
        note = {"text": "built", "level": "ok"}
        await screen.routers["bob"].emit(OutputEvent(type="notification", payload=note))
        await screen.outputs["bob"].write(" and ends")
        text = await screen.reads(
            "/help",
            "/nope",
            "btw · What is it?",
            "Failure",
            "3 results delivered · read ×2 · bash ×1",
            "built",
            "The answer goes on and ends",
            creature="bob",
        )
        assert "Available" in text and "no such" in text
        assert "side-1" not in text
        assert screen.chat("alice") == ""


async def test_a_button_of_a_widget_changes_it():
    spec = {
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
    async with full_terminal("alice") as screen:
        router = screen.routers["alice"]
        assert router.ui_renderers() == {"kt.ui": 1}
        handle = await router.widgets.open("kt.ui", spec, state={"n": 1}, title="Count")
        await screen.reads("n: 1", creature="alice")
        screen.app.query_one(Button).press()
        await screen.reads("n: 2", creature="alice")
        assert handle.state == {"n": 2}


async def test_history_and_live_tools_show_all_arguments_but_not_the_content():
    history = [
        {"type": "user_input", "content": [{"text": "from the web", "type": "text"}]},
        {"type": "text", "content": f"```text\n{LONG}\n```"},
        {"type": "tool_call", "name": "custom", "call_id": "c1", "args": ARGS},
        {"type": "tool_result", "name": "custom", "call_id": "c1", "output": "OK"},
        {"type": "text", "content": 'Here:\n<ui><stat label="Each">40</stat></ui>'},
        {
            "type": "trigger_fired",
            "channel": "tasks",
            "sender": "bot",
            "content": [{"text": "channel work", "type": "text"}],
        },
        {"type": "text", "content": "trying"},
        {
            "type": "processing_error",
            "error_type": "Stopped",
            "error": "refused [10] times",
        },
        {"type": "processing_end"},
        {"type": "user_input", "content": "plain"},
    ]
    shown = f"Arguments:\nprompt={LONG}\ncount=2"
    async with full_terminal(size=(60, 20)) as screen:
        await screen.outputs[""].on_resume(history)
        said = ["from the web", LONG, shown, "Each: 40", "channel work", "trying"]
        said += ["Stopped: refused [10] times", "plain"]
        text = await screen.reads(*said)
        assert [text.index(one) for one in said] == sorted(map(text.index, said))
        assert "<ui" not in text and "SECRET" not in text

        screen.tell("", "tool_start", "[live] x", job_id="job-1", args=ARGS)
        await wait_until(
            lambda: screen.chat().count(shown) == 2, timeout=10, what="the live tool"
        )
        assert "SECRET" not in screen.chat()


async def test_history_that_came_before_the_screen_stands_above_what_is_new():
    async with full_terminal() as screen:
        output = TUIOutput()
        history = [{"type": "user_input", "content": "early history"}]
        await output.on_resume(history)
        output._tui = screen.session
        await output.emit(OutputEvent(type="text", content="live words"))
        text = await screen.reads("early history", "live words")
        assert text.index("early history") < text.index("live words")


async def test_a_screen_that_does_not_draw_does_not_hold_the_creature(monkeypatch):
    monkeypatch.setattr(
        "kohakuterrarium.terminal.textual.output.RESUME_MOUNT_TIMEOUT", 0.01
    )
    async with full_terminal() as screen:
        with monkeypatch.context() as stuck:
            stuck.setattr(screen.app, "call_later", lambda *a, **k: None)
            await screen.outputs[""].on_resume([{"type": "user_input", "content": "x"}])


async def test_an_answer_being_written_and_when_it_is_whole():
    async with full_terminal(size=(60, 20)) as screen:
        session = screen.session
        session.begin_streaming()
        session.append_stream('Here:\n<ui><state n={3}/><stat label="Each">{120 / n}')
        text = await screen.reads("building UI")
        assert "<stat" not in text
        session.append_stream(f"</stat></ui>\n```text\n{LONG}\n```")
        await screen.reads("Each: 40")
        session.end_streaming()
        await wait_until(
            lambda: not screen.app.query(StreamingText)
            and len(screen.app.query("MarkdownFence #code-content")) == 2,
            timeout=10,
            what="the whole answer",
        )
        widget, fence = screen.app.query(MarkdownFence)
        assert "Each: 40" in widget.query_one("#code-content", Label).render().plain
        assert LONG in fence.query_one("#code-content", Label).render().plain
        await wait_until(lambda: fence.max_scroll_x > 0, timeout=10, what="its width")
        assert fence.horizontal_scrollbar.region.height == 1


async def test_only_the_last_messages_are_kept_on_the_screen():
    async with full_terminal("alice", "bob", max_chat_widgets=3, cull_keep=2) as screen:
        for index in range(8):
            screen.session.add_system_notice(f"note-{index}", target="bob")
        # Those that leave are on the screen a moment longer.
        await wait_until(
            lambda: "note-7" in (said := screen.chat("bob")) and "note-5" not in said
        )
        text = screen.chat("bob")
        kept = [index for index in range(8) if f"note-{index}" in text]
        assert kept == list(range(kept[0], 8)) and len(kept) <= 3
        assert text.count("earlier line") == 1
        assert f"{kept[0]} earlier lines" in text


async def test_older_history_comes_back_in_its_order(monkeypatch):
    monkeypatch.setattr("kohakuterrarium.terminal.textual.output.CULL_KEEP", 2)
    history = [{"type": "user_input", "content": f"note-{n}"} for n in range(8)]
    async with full_terminal(load_batch=4) as screen:
        await screen.outputs[""].on_resume(history)
        await screen.reads("note-6", "note-7")
        for hidden in (6, 2, 0):
            text = await screen.reads(f"note-{hidden}")
            kept = [f"note-{n}" for n in range(hidden, 8)]
            assert [n for n in text.split() if n.startswith("note-")] == kept
            if hidden:
                screen.app.query_one("#chat-scroll").scroll_home(animate=False)
                await screen.pilot.pause()
                assert f"({hidden} more)" in text
                await screen.pilot.click(LoadOlderButton)
        assert "show older" not in screen.chat()


def _calls_side_by_side():
    """Two sub-agents and the creature use the same tool at the same time."""
    one, two = ({"job_id": f"agent_look_{n}", "subagent": "look"} for n in (1, 2))
    grep = {"tool": "grep"}
    yield "subagent_start", {**one, "task": "first"}
    yield "subagent_start", {**two, "task": "second"}
    yield "tool_start", {"job_id": "grep_9", "args": {"pattern": "own"}}
    for call, about in (("c1", "alpha"), ("c2", "beta")):
        yield "subagent_tool_start", {**one, **grep, "call": call, "detail": about}
    yield "subagent_tool_start", {**two, **grep, "call": "c3", "detail": "gamma"}
    yield "subagent_tool_error", {**one, **grep, "call": "c2", "detail": "no"}
    yield "subagent_tool_done", {**two, **grep, "call": "c3", "detail": "yes"}
    yield "tool_done", {"job_id": "grep_9", "output": "found"}


def _as_logged(kind, metadata):
    if kind.startswith("subagent_tool"):
        activity = kind.removeprefix("subagent_")
        return {
            **metadata,
            "type": "subagent_tool",
            "tool_name": metadata["tool"],
            "activity": activity,
        }
    logged = {"tool_start": "tool_call", "tool_done": "tool_result"}
    name = "look" if kind.startswith("subagent") else "grep"
    event = {**metadata, "name": name, "type": logged.get(kind, "subagent_call")}
    return {**event, "call_id": metadata["job_id"]}


@pytest.mark.parametrize("resumed", [False, True])
async def test_calls_side_by_side_end_where_they_began(resumed):
    session = TUISession()
    await session.start()
    output = TUIOutput()
    output._tui = session
    async with session._app.run_test() as pilot:
        if resumed:
            asked = {"type": "user_input", "content": "look"}
            await output.on_resume(
                [asked, *(_as_logged(*one) for one in _calls_side_by_side())]
            )
        else:
            for kind, metadata in _calls_side_by_side():
                name = "look" if kind.startswith("subagent") else "grep"
                output.on_activity_with_metadata(kind, f"[{name}] ", metadata)
                await pilot.pause()
        await pilot.pause()
        lines = [
            [str(line.render()).split() for line in block.query(".sa-tool-line")]
            for block in session._app.query(SubAgentBlock)
        ]
        assert lines == [
            [["○", "grep", "alpha"], ["✗", "grep", "beta"]],
            [["●", "grep", "gamma"]],
        ]
        (own,) = session._app.query(ToolBlock)
        assert own.state == "done"
