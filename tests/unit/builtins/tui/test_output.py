import asyncio

import pytest
from textual.widgets import Label, TabbedContent
from textual.widgets._markdown import MarkdownFence

from kohakuterrarium.builtins.tui import attention
from kohakuterrarium.builtins.tui.output import TUIOutput
from kohakuterrarium.builtins.tui.app import _safe_id
from kohakuterrarium.builtins.tui.session import TUISession
from kohakuterrarium.builtins.tui.widgets import ChatInput, UserMessage
from kohakuterrarium.builtins.tui.widgets.blocks import SubAgentBlock, ToolBlock
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.modules.output.router.router import OutputRouter


async def test_processing_tracks_active_tab_during_overlapping_turns():
    session = TUISession()
    session.set_terrarium_tabs(["alice", "bob"])
    await session.start()
    alice, bob = TUIOutput(), TUIOutput()
    alice._tui = bob._tui = session
    alice._default_target, bob._default_target = "alice", "bob"
    app = session._app
    async with app.run_test() as pilot:
        await alice.on_processing_start()
        await pilot.pause()
        timer = app._thinking_timer
        app.on_chat_input_submitted(ChatInput.Submitted("queued for alice"))
        await pilot.pause()
        await bob.on_processing_start()
        await pilot.pause()
        assert app._thinking_timer is timer
        assert len(app._queued_widgets) == 1
        await bob.on_processing_end()
        await pilot.pause()
        assert app._is_processing
        assert app._thinking_active
        tabs = app.query_one("#chat-tabs", TabbedContent)
        tabs.active = f"tab-{_safe_id('bob')}"
        await pilot.pause()
        assert not app._is_processing
        assert not app._thinking_active
        tabs.active = f"tab-{_safe_id('alice')}"
        await pilot.pause()
        assert app._is_processing
        assert app._thinking_active
        await alice._on_stop()
        await pilot.pause()
        assert not app._is_processing
        assert not app._thinking_active


async def test_single_creature_processing_lifecycle():
    session = TUISession()
    await session.start()
    output = TUIOutput()
    output._tui = session
    async with session._app.run_test() as pilot:
        await output.on_processing_start()
        await pilot.pause()
        assert session._app._is_processing
        await output.on_processing_end()
        await pilot.pause()
        assert not session._app._is_processing


class FakeTUI:
    def __init__(self):
        self.notices = []

    def add_system_notice(
        self, text: str, command: str = "", error: bool = False, target: str = ""
    ) -> None:
        self.notices.append(
            {
                "text": text,
                "command": command,
                "error": error,
                "target": target,
            }
        )


@pytest.mark.parametrize("kind", ["btw_started", "btw_result"])
def test_btw_activity_keeps_parent_stream_state(kind):
    tui = FakeTUI()
    output = TUIOutput()
    output._tui = tui
    output._default_target = "alice"
    output._turn_started = True
    output.on_activity_with_metadata(
        kind, "side answer", {"job_id": "side-1", "error": "failure"}
    )
    assert output._turn_started
    assert tui.notices == [
        {
            "text": "side answer",
            "command": "btw · side conversation side-1",
            "error": True,
            "target": "alice",
        }
    ]


def test_command_result_activity_renders_notice():
    tui = FakeTUI()
    output = TUIOutput()
    output._tui = tui
    output._default_target = "general"

    output.on_activity_with_metadata(
        "command_result",
        "Available commands:",
        {"command": "/help", "source": "tui"},
    )

    assert tui.notices == [
        {
            "text": "Available commands:",
            "command": "help",
            "error": False,
            "target": "general",
        }
    ]


def test_command_error_activity_renders_error_notice():
    tui = FakeTUI()
    output = TUIOutput()
    output._tui = tui
    output._default_target = "general"

    output.on_activity_with_metadata(
        "command_error",
        "bad command",
        {"command": "/nope arg", "source": "tui"},
    )

    assert tui.notices == [
        {
            "text": "bad command",
            "command": "nope",
            "error": True,
            "target": "general",
        }
    ]


async def test_resume_restores_complete_markdown_and_safe_tool_arguments():
    long_path = "/" + "restored-path-segment/" * 10 + "artifact.png"
    long_prompt = "restored-prompt-" * 8
    events = [
        {"type": "user_input", "content": "restore this turn"},
        {"type": "text", "content": f"```text\n{long_path}\n```"},
        {
            "type": "tool_call",
            "name": "custom_tool",
            "call_id": "call-1",
            "args": {
                "prompt": long_prompt,
                "count": 2,
                "content": "hidden content",
                "_internal": "hidden internal",
            },
        },
        {
            "type": "tool_result",
            "name": "custom_tool",
            "call_id": "call-1",
            "output": "OK",
        },
    ]
    session = TUISession()
    await session.start()
    assert session._app is not None
    output = TUIOutput()
    output._tui = session

    async with session._app.run_test(size=(60, 20)) as pilot:
        await output.on_resume(events)
        await pilot.pause()

        fence = session._app.query_one(MarkdownFence)
        assert fence.code == long_path
        assert long_path in fence.query_one("#code-content", Label).render().plain

        tool = session._app.query_one(ToolBlock)
        assert tool._args_widget.render().plain == (
            f"Arguments:\nprompt={long_prompt}\ncount=2"
        )
        assert "hidden content" not in tool._args_widget.render().plain
        assert "hidden internal" not in tool._args_widget.render().plain


async def test_live_tool_start_mounts_complete_safe_arguments():
    long_prompt = "live-prompt-" * 12
    session = TUISession()
    await session.start()
    assert session._app is not None
    output = TUIOutput()
    output._tui = session

    async with session._app.run_test(size=(60, 20)) as pilot:
        output.on_activity_with_metadata(
            "tool_start",
            "[custom_tool] fallback",
            {
                "job_id": "job-1",
                "args": {
                    "prompt": long_prompt,
                    "count": 2,
                    "content": "hidden content",
                    "_internal": "hidden internal",
                },
            },
        )
        await pilot.pause()

        tool = session._app.query_one(ToolBlock)
        assert tool._args_widget.render().plain == (
            f"Arguments:\nprompt={long_prompt}\ncount=2"
        )
        assert "hidden content" not in tool._args_widget.render().plain
        assert "hidden internal" not in tool._args_widget.render().plain


async def test_resume_renders_multimodal_user_input_as_text():
    session = TUISession()
    await session.start()
    assert session._app is not None
    output = TUIOutput()
    output._tui = session

    events = [
        {
            "type": "user_input",
            "content": [{"text": "hello from web", "type": "text"}],
        },
        {"type": "text", "content": "hi there"},
    ]

    async with session._app.run_test(size=(60, 20)) as pilot:
        await output.on_resume(events)
        await pilot.pause()

        user = session._app.query_one(UserMessage)
        assert "hello from web" in user.render().plain


async def test_resume_buffers_events_until_tui_session_wired():
    session = TUISession()
    await session.start()
    assert session._app is not None
    output = TUIOutput()
    events = [{"type": "user_input", "content": "early history"}]

    async with session._app.run_test(size=(60, 20)) as pilot:
        # The resume_batch arrives before the TUI session is wired; the
        # agent clears its pending copy right after emitting, so losing
        # the buffer here loses the history permanently.
        await output.on_resume(events)
        await pilot.pause()
        assert not list(session._app.query(UserMessage))

        output._tui = session
        for _ in range(3):
            await pilot.pause()

        user = session._app.query_one(UserMessage)
        assert "early history" in user.render().plain


async def test_emit_serializes_live_output_behind_a_buffered_resume_replay():
    session = TUISession()
    await session.start()
    assert session._app is not None
    output = TUIOutput()
    order: list[str] = []

    async with session._app.run_test(size=(60, 20)):

        async def slow_replay(events):
            order.append("resume-start")
            await asyncio.sleep(0.05)
            order.append("resume-end")

        output.on_resume = slow_replay  # type: ignore[method-assign]
        original_write_stream = output.write_stream

        async def recording_write_stream(chunk: str) -> None:
            order.append("text")
            await original_write_stream(chunk)

        output.write_stream = recording_write_stream  # type: ignore[method-assign]
        output._buffered_resume_events = [
            {"type": "user_input", "content": "early history"}
        ]
        output._tui = session  # wiring flush schedules the replay as a task

        await output.emit(OutputEvent(type="text", content="live"))
        await asyncio.sleep(0.1)

        # Live output must wait for the in-flight replay; rendering it while
        # the history is still mounting would order the transcript wrong.
        assert order == ["resume-start", "resume-end", "text"]


async def test_resume_survives_slow_mount_without_raising(
    monkeypatch: pytest.MonkeyPatch,
):
    session = TUISession()
    await session.start()
    assert session._app is not None
    output = TUIOutput()
    output._tui = session

    monkeypatch.setattr(
        "kohakuterrarium.builtins.tui.output.RESUME_MOUNT_TIMEOUT", 0.05
    )

    async with session._app.run_test(size=(60, 20)) as pilot:
        original_call_later = session._app.call_later
        # A mount task that never signals completion must not propagate a
        # timeout into the agent's input loop.
        monkeypatch.setattr(session._app, "call_later", lambda *a, **k: None)
        await output.on_resume([{"type": "user_input", "content": "turn"}])
        monkeypatch.setattr(session._app, "call_later", original_call_later)
        await pilot.pause()


async def test_router_delivers_legacy_kinds_to_the_tui_through_on_widget():
    tui = FakeTUI()
    output = TUIOutput()
    output._tui = tui
    output._default_target = "alice"
    router = OutputRouter(output)

    await router.emit(
        OutputEvent(type="notification", payload={"text": "built", "level": "ok"})
    )
    await router.emit(
        OutputEvent(type="widget", id="w1", payload={"renderer": "kt.ui"})
    )

    assert tui.notices == [
        {"text": "built", "command": "ok", "error": False, "target": "alice"}
    ]


class CardTUI(FakeTUI):
    def __init__(self):
        super().__init__()
        self.cards = []

    def add_card_block(self, payload, *, event_id, on_action, target):
        self.cards.append((payload, event_id, on_action))


async def test_tui_reports_kt_ui_and_draws_it_as_card_blocks(monkeypatch):
    monkeypatch.setattr(attention, "add_pending", lambda *a: None)
    monkeypatch.setattr(attention, "clear", lambda *a: None)
    tui = CardTUI()
    output = TUIOutput()
    output._tui = tui
    router = OutputRouter(output)
    assert router.ui_renderers() == {"kt.ui": 1}
    spec = {
        "title": "Count",
        "state": {"n": 1},
        "root": {"type": "button", "label": "Add", "set": {"n": "n + 1"}},
    }
    handle = await router.widgets.open("kt.ui", spec, state={"n": 1}, title="Count")
    payload, event_id, on_action = tui.cards[-1]
    assert payload["actions"] == [{"id": "c0", "label": "Add"}]
    on_action(event_id, "c0")
    assert handle.state == {"n": 2}
    assert len(tui.cards) == 2


class TriggerTUI(FakeTUI):
    def __init__(self):
        super().__init__()
        self.triggers = []

    def add_trigger_message(self, text: str, content: str, target: str = "") -> None:
        self.triggers.append((text, target))


def test_background_results_are_summarised_by_tool_count():
    tui = TriggerTUI()
    output = TUIOutput()
    output._tui = tui
    output._default_target = "alice"
    labels = ["bash[6ebd80]", "read[fbce44]", "read[0e88b3]"]
    output.on_activity_with_metadata(
        "background_result",
        "",
        {"labels": labels, "label": ", ".join(labels), "kind": "mixed", "count": 3},
    )
    output.on_activity_with_metadata(
        "background_result", "", {"label": "bash[6ebd80]", "kind": "tool"}
    )
    assert tui.triggers == [
        ("background results (3) delivered: read ×2 · bash ×1", "alice"),
        ("background tool result delivered: bash[6ebd80]", "alice"),
    ]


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
