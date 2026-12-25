"""Unit tests for :mod:`kohakuterrarium.terminal.ktui.view.view`: which finished calls are kept, and
the widgets that are one line beside the conversation."""

import time
from datetime import datetime, timedelta
from types import SimpleNamespace

import pytest
from kohakutui import App

from kohakuterrarium.builtins.plugins.permgate import refusal
from kohakuterrarium.core.jobs.job import AGENT_STOPPED, USER_STOPPED
from kohakuterrarium.modules.output.event import OutputEvent
from kohakuterrarium.terminal.ktui.history.replay import replay
from kohakuterrarium.terminal.ktui.ui.block import UiContext, UiHost
from kohakuterrarium.terminal.ktui.ui.tool_widgets import ToolWidgets
from kohakuterrarium.terminal.ktui.view import state as view_state
from kohakuterrarium.terminal.ktui.view.calls.tool_bodies import tool_body
from kohakuterrarium.terminal.ktui.view.state import Job
from kohakuterrarium.terminal.ktui.view.view import KEEP_FINISHED, CreatureView

LINE = {
    "layout": "line",
    "root": {
        "type": "accordion",
        "title": "A note",
        "date": "2026-12-01",
        "children": [{"type": "code", "value": "what it holds\n  *as it is*"}],
    },
}


def test_a_sent_message_is_shown_as_a_message(app):
    app.set_mode("fullscreen")
    view = CreatureView(app, "c", "coder")
    view.focused = True
    answer = '{"channel": "review", "caller_graph_id": "g1", "note": "It waits."}'
    args = {"channel": "review", "message": "Please look at list.md"}
    view.render("tool_start", "j1", "send_channel", "review", False)
    view.render("tool_end", "j1", "send_channel", answer, "", 0.1, args)
    app.sync()
    shown = "\n".join(app.screen())
    assert "send_channel  review" in shown and "Please look at list.md" in shown
    assert "It waits." in shown and "caller_graph_id" not in shown
    opened = tool_body("send_channel", args, answer)
    assert [line.value for line in opened.children] == [args["message"], "It waits."]


def test_the_middle_of_a_long_message_is_folded(app):
    app.set_mode("fullscreen")
    view = CreatureView(app, "c", "coder")
    view.focused = True
    view.render("user_message", "\n".join(f"line {n}." for n in range(300)))
    app.sync()
    shown = "\n".join(app.screen())
    assert "line 0." in shown and "line 299." in shown
    assert "288 more lines" in shown and "line 150." not in shown


@pytest.mark.parametrize("columns", [60, 150])
def test_a_folded_call_says_as_much_as_one_line_has_room_for(columns):
    size = (columns, 24)
    app = App(backend="test", size=size, mode="fullscreen").start()
    try:
        view = CreatureView(app, "c", "coder", columns=lambda: columns)
        line = " ".join(f"word{n}" for n in range(40))
        view.render("tool_start", "j1", "bash", "", False)
        view.render("tool_end", "j1", "bash", line, "", 0.1, {})
        app.sync()
        told = [row for row in app.screen() if "word0" in row]
        assert len(told) == 1 and told[0].rstrip().endswith("…")
        assert len(told[0].rstrip()) > columns - 15
        assert not any("word39" in row for row in app.screen())
    finally:
        app.stop()


DENIED = refusal.blocked("write", "deny")


@pytest.mark.parametrize(
    "error, said",
    [
        (DENIED, "You said no to write."),
        (f"ERROR: {DENIED}", "You said no to write."),
        (refusal.unanswered("write", "30s"), "write did not run: nobody answered"),
        (AGENT_STOPPED, "Stopped together with its creature."),
        (f"INTERRUPTED: {USER_STOPPED}", "Stopped by you."),
    ],
)
@pytest.mark.parametrize("subagent", [False, True])
def test_a_refused_or_stopped_call_reads_as_one_plain_line(app, error, said, subagent):
    app.set_mode("fullscreen")
    view = CreatureView(app, "c", "coder")
    view.focused = True
    if subagent:
        view.render("subagent_start", "j1", "explore", "look", False)
        view.render("subagent_end", "j1", "explore", "", error, "")
    else:
        view.render("tool_start", "j1", "write", "list.md", False)
        view.render("tool_end", "j1", "write", "", error, 0.1, {"path": "list.md"})
    app.sync()
    shown = "\n".join(app.screen())
    assert said in shown
    assert not any(word in shown for word in ("ERROR", "permgate", "INTERRUPTED"))


@pytest.mark.parametrize("kind", ["tool_start", "subagent_start"])
def test_a_call_that_runs_is_no_longer_being_written(app, kind):
    app.set_mode("fullscreen")
    view = CreatureView(app, "c", "coder")
    view.set_focused(True)
    view.render("status_on")
    view.render("args_progress", "explore", 66)
    app.sync()
    assert "writing explore" in "\n".join(app.screen())
    view.render(kind, "j1", "explore", "the tides", False)
    app.sync()
    shown = "\n".join(app.screen())
    assert "explore" in shown and "writing" not in shown


@pytest.mark.parametrize(
    "error, user, said",
    [
        (DENIED, "", "You said no to write."),
        # In a copy that somebody gave.
        (DENIED, "mia", "mia said no to write."),
        (USER_STOPPED, "mia", "Stopped by mia."),
        (AGENT_STOPPED, "mia", "Stopped together with its creature."),
    ],
)
@pytest.mark.parametrize("subagent", [False, True])
def test_a_refusal_of_a_saved_session_reads_the_same(app, error, user, said, subagent):
    app.set_mode("fullscreen")
    view = CreatureView(app, "c", "coder")
    view.focused = True
    kind, id = ("subagent", "job_id") if subagent else ("tool", "call_id")
    call = {id: "j1", "name": "write"}
    ended = {"output": "", "error": error, "final_state": "error"}
    if user:
        ended["written_by"] = user
    replay(
        view,
        [
            {"type": f"{kind}_call", **call, "args": {"path": "list.md"}},
            {"type": f"{kind}_result", **call, **ended},
        ],
    )
    app.sync()
    shown = "\n".join(app.screen())
    assert said in shown and "permgate" not in shown


def test_a_real_error_is_shown_as_it_is(app):
    app.set_mode("fullscreen")
    view = CreatureView(app, "c", "coder")
    view.focused = True
    view.render("tool_start", "j1", "read", "a.md", False)
    view.render("tool_end", "j1", "read", "", f"Not text: {DENIED}", 0.1, {})
    app.sync()
    assert "permgate" in "\n".join(app.screen())


@pytest.mark.parametrize("mode", ["inline", "fullscreen"])
@pytest.mark.parametrize(
    ("then", "stays"),
    [
        (("user_message", "Never mind"), False),
        (("text", "Here it is."), False),
        (("user_message", "/model"), True),
        (("notice", "a note"), True),
    ],
    ids=["a message", "an answer", "a command", "a notice"],
)
def test_the_line_of_an_open_question_goes_when_something_is_said(
    app, mode, then, stays
):
    app.set_mode(mode)
    view = CreatureView(app, "c", "coder")
    view.render("user_message", "And now?")
    view.render("open_question", "desk was answering")
    app.sync()
    assert "desk was answering" in "\n".join(app.screen())
    view.render(*then)
    app.sync()
    shown = "\n".join(app.screen())
    assert ("desk was answering" in shown) == stays and "And now?" in shown


class Lines:
    """A view on a screen that is inline or not, with what presses its lines."""

    def __init__(self, app: App, inline: bool):
        self.inline = inline
        self.app = app
        if not inline:
            self.app.set_mode("fullscreen")
        self.host = UiHost()
        ctx = UiContext(self.host, lambda _: None, lambda: self.inline, lambda: None)
        self.view = CreatureView(self.app, "c", "coder", ui=ctx)

    def live(self) -> None:
        """A plugin opens the line and closes it at once."""
        widgets = ToolWidgets(self.app)
        source = SimpleNamespace(view=self.view)
        payload = {"renderer": "kt.ui", "spec": LINE}
        for event in (
            OutputEvent(type="widget", id="w", payload=payload, interactive=False),
            OutputEvent(type="widget_close", id="w", update_target="w"),
        ):
            widgets.handle(event, SimpleNamespace(), self.view.ui, source)
        assert not widgets.open

    def recorded(self) -> None:
        widget = {"type": "widget", "event_id": 2, "turn_index": 1, "renderer": "kt.ui"}
        framed = {**LINE, "layout": "inline"}
        events = [
            {"type": "user_input", "event_id": 1, "turn_index": 1, "content": "hi"},
            {**widget, "spec": LINE},
            {**widget, "event_id": 3, "spec": framed},
            {**widget, "event_id": 4, "spec": {**LINE, "root": {"type": "nope"}}},
        ]
        replay(self.view, events, dividers=False)

    def screen(self) -> str:
        self.app.sync()
        return "\n".join(self.app.screen())

    def press(self) -> None:
        control = list(self.host.controls.values())[-1]
        control.acts["select"](None)


@pytest.mark.parametrize(
    "kind, background, seconds, kept",
    [
        ("tool", False, 0.0, False),
        ("tool", False, 5.0, True),
        ("tool", True, 0.0, True),
        # its trace is kept instead
        ("subagent", True, 5.0, False),
    ],
)
def test_calls_worth_a_look_are_kept_when_they_end(kind, background, seconds, kept):
    view = CreatureView(App(backend="test", size=(80, 24)), "c", "coder")
    job = Job(job_id="a", name="bash", kind=kind, background=background)
    job.started = time.monotonic() - seconds
    view.jobs["a"] = job
    assert view.job("a") is job
    assert view.end_job("a", "ok", "printed") is job and not view.jobs
    assert (view.job("a") is job) == kept
    assert (job.status, job.output) == ("ok", "printed")
    assert view.end_job("a", "error") is None and job.status == "ok", "it ends once"


def test_the_time_of_a_call_leaves_out_what_it_waited(monkeypatch):
    now = SimpleNamespace(at=100.0)
    monkeypatch.setattr(view_state.time, "monotonic", lambda: now.at)
    job = Job("a", "edit", kind="tool", started=now.at)

    def after(seconds: float, **waits) -> tuple[float, float]:
        now.at += seconds
        if waits:
            job.now(**waits)
        return job.took(), job.so_far()

    assert after(2, waiting_for="bash") == (2, 0)
    # from one wait into the other
    assert after(10, asks=True, waiting_for="") == (2, 10)
    assert after(20) == (2, 30)
    assert after(0, asks=False) == (2, 2)
    assert after(3) == (5, 5)
    # refused: it ends while it asks
    assert after(0, asks=True) == (5, 0)
    now.at += 60
    job.ended = now.at
    assert job.took() == 5


FOUND = ("a.py: notify\nb.py: notify", "")
FAILED = ("", "No such folder.\nLook at src instead.")


@pytest.mark.parametrize("kind", ["tool", "subagent"])
@pytest.mark.parametrize("ended", [FOUND, FAILED], ids=["its output", "its reason"])
def test_a_call_that_ends_in_the_background_looks_like_one_of_the_turn(kind, ended):
    output, error = ended

    def shown(background):
        app = App(backend="test", size=(80, 24)).start()
        view = CreatureView(app, "c", "coder", collapse_tools=False)
        view.jobs["j1"] = Job("j1", "grep", kind, "notify")
        view.render(f"{kind}_start", "j1", "grep", "notify", False)
        if background:
            view.render("promote", "j1", "grep")
        if kind == "tool":
            args = {"pattern": "notify"}
            view.render("tool_end", "j1", "grep", output, error, 0.1, args)
        else:
            view.render("subagent_end", "j1", "grep", output, error, "3 calls")
        app.sync()
        rows = [row.rstrip() for row in app.screen()]
        app.stop()
        last = max(i for i, row in enumerate(rows) if "grep" in row)
        return "\n".join(rows[last:]).strip()

    said = shown(background=True)
    assert "notify" in said.splitlines()[0]
    for line in (output or error).splitlines():
        assert line in said
    assert said == shown(background=False)


def test_only_the_last_finished_calls_are_kept():
    view = CreatureView(App(backend="test", size=(80, 24)), "c", "coder")
    for i in range(KEEP_FINISHED + 5):
        view.jobs[str(i)] = Job(str(i), "bash", kind="tool", background=True)
        view.end_job(str(i), "ok")
    assert len(view.finished) == KEEP_FINISHED and view.job("4") is None


@pytest.fixture
def app():
    app = App(backend="test", size=(80, 24)).start()
    yield app
    app.stop()


@pytest.mark.parametrize(
    "how, lang, day",
    [("live", "en_US", "Dec 1, 2026"), ("recorded", "zh_TW", "2026年12月1日")],
)
def test_a_line_can_be_opened_and_closed_in_full_screen(
    app, how, lang, day, monkeypatch
):
    monkeypatch.setenv("LC_ALL", lang)
    lines = Lines(app, inline=False)
    getattr(lines, how)()
    shown = lines.screen()
    assert shown.count(f"▸ A note · {day}") == 1 and "what it holds" not in shown
    lines.press()
    assert "▾ A note" in lines.screen() and "what it holds" in lines.screen()
    assert "  *as it is*" in lines.screen()
    lines.press()
    assert "what it holds" not in lines.screen()


def test_going_inline_closes_a_line_for_good(app):
    lines = Lines(app, inline=False)
    lines.live()
    lines.press()
    assert "what it holds" in lines.screen()
    lines.inline = True
    lines.view.mode_changed(True)
    shown = lines.screen()
    assert "A note" in shown and "▾" not in shown and "what it holds" not in shown
    assert not lines.host.controls


@pytest.mark.parametrize("skipped", ["", "nothing to summarize yet"])
def test_a_compaction_never_stands_inside_a_running_reply(app, skipped):
    view = Lines(app, inline=False).view
    view.render("compact_start", 1)
    view.render("text", "The answer ")
    view.render("compact_end", 1, "" if skipped else "THE-SUMMARY", skipped)
    view.render("text", "is whole.")
    view.render("assistant_end")
    app.sync()
    shown = "\n".join(app.screen())
    said = f"compaction skipped: {skipped}" if skipped else "context compacted"
    assert "The answer is whole." in shown
    assert shown.index("The answer is whole.") < shown.index(said)
    assert "compacting context" not in shown


@pytest.mark.parametrize("waits", [False, True])
def test_a_no_to_what_nobody_waits_for_stands_in_the_history(app, waits):
    lines = Lines(app, inline=False)
    spec = {"question_id": "q_1", "title": "Take the lamp?", "wait": waits}
    asked = {"type": "widget", "widget_id": "q_1-1", "interactive": True, "spec": spec}
    closed = {"type": "widget_close", "widget_id": "q_1-1", "reason": "replied"}
    closed |= {"action_id": "no", "values": {}}
    said = {"type": "text_chunk", "content": "It is there."}
    replay(lines.view, [said, asked, closed], dividers=False)
    # one that its creature waited for is the result of its call
    assert ("Take the lamp? · not now" in lines.screen()) is not waits


def test_a_recorded_compaction_stands_behind_the_reply_it_ended_in(app):
    lines = Lines(app, inline=False)
    events = [
        {"type": "text_chunk", "content": "The answer "},
        {"type": "compact_complete", "round": 1, "summary": "THE-SUMMARY"},
        {"type": "text_chunk", "content": "is whole."},
        {"type": "processing_end"},
        {
            "type": "compact_complete",
            "round": 2,
            "because": "idle",
            "summary": "### Current Goal\nMend the lamp.",
        },
    ]
    replay(lines.view, events, dividers=False)
    shown = lines.screen()
    # Folded, it says why it happened and shows words of the summary, not its headings.
    assert "round 2 · while you were away" in shown
    assert "Mend the lamp." in shown and "Current Goal" not in shown
    places = ["The answer is whole.", "compacted · round 1", "compacted · round 2"]
    assert [shown.count(place) for place in places] == [1, 1, 1]
    assert sorted(places, key=shown.index) == places


def test_a_recorded_stop_of_the_user_stands_behind_what_was_done_until_then(app):
    lines = Lines(app, inline=False)
    events = [
        {"type": "user_input", "content": "first"},
        {"type": "text_chunk", "content": "Half an ans"},
        {"type": "activity:interrupt", "stopped_by": "user"},
        {"type": "processing_end"},
        {"type": "user_input", "content": "second"},
        {"type": "text_chunk", "content": "Cut by a machine"},
        {"type": "activity:interrupt"},
        {"type": "processing_end"},
        {"type": "user_input", "content": "third"},
        {
            "type": "tool_call",
            "name": "bash",
            "call_id": "c",
            "args": {"command": "ls"},
        },
        {"type": "activity:interrupt", "stopped_by": "user"},
        {"type": "tool_result", "name": "bash", "call_id": "c", "output": "a.txt"},
        {"type": "processing_end"},
        {"type": "user_input", "content": "fourth"},
        {
            "type": "tool_call",
            "name": "bash",
            "call_id": "d",
            "args": {"command": "pwd"},
        },
        {"type": "activity:interrupt", "stopped_by": "user"},
        {"type": "processing_end"},
        {"type": "tool_result", "name": "bash", "call_id": "d", "output": "/late"},
    ]
    replay(lines.view, events, dividers=False)
    first, _, rest = lines.screen().partition("second")
    second, _, third = rest.partition("third")
    assert "Stopped by you" in first.partition("Half an ans")[2]
    assert "Cut by a machine" in second and "Stopped by you" not in second
    stopped, _, after = third.partition("Stopped by you")
    assert "a.txt" in stopped and "fourth" in after
    # A call may end after the turn that it belonged to.
    late, _, _ = after.partition("Stopped by you")
    assert "/late" in late and "Stopped by you" in after


def test_a_limit_can_be_raised_until_the_creature_goes_on(app):
    """A goal is given turns meanwhile, which the limit lets do nothing."""
    parts = {"code": "cost_reached", "limit": "1.00", "used": "1.20", "more": "1.00"}
    begins, ends = {"type": "processing_start"}, {"type": "processing_end"}
    told = {"error_type": "Stopped", "error": "the money limit", "stop_parts": parts}
    events = [
        begins,
        {"type": "text_chunk", "content": "Half the wall"},
        {"type": "processing_error", **told},
        ends,
        begins,
        ends,
    ]
    lines = Lines(app, inline=False)
    replay(lines.view, events)
    assert lines.view.may_allow_more
    lines.view.processing = True
    assert not lines.view.may_allow_more
    lines.view.processing = False
    replay(lines.view, [begins, {"type": "text_chunk", "content": "It stands"}, ends])
    assert not lines.view.may_allow_more


def test_a_told_line_stays_in_the_chat_and_never_cuts_a_running_reply(app):
    view = CreatureView(app, "c", "coder")
    view.set_focused(True)
    said = []
    app.notify = lambda text, level="info", ttl=3.0: said.append(text)
    view.tell("ann left for another session")
    assert said == []
    view._text("one ")
    view.tell("bob left for another session")
    assert said == ["bob left for another session"], "seen at once"
    view._text("two")
    view._assistant_end()
    app.sync()
    shown = "\n".join(app.screen())
    order = [shown.index(part) for part in ("ann left", "one two", "bob left")]
    assert order == sorted(order), shown


REPLY = """First words.

{block}

Last words."""
BLOCKS = [
    "```python\ndef one(text):\n\n    return text\n```",
    "| a | b |\n| --- | --- |\n| one | two |",
    '<ui title="Cost">\n<stat label="Seats">8</stat>\n</ui>',
]


@pytest.mark.parametrize("block", BLOCKS)
def test_a_typed_command_leaves_every_block_of_a_running_reply_whole(app, block):
    app.set_mode("fullscreen")
    ui = UiContext(UiHost(), lambda _: None, lambda: False, lambda: None)

    def shown() -> list[str]:
        app.sync()
        return [row.rstrip() for row in app.screen() if row.strip()]

    def parts(told: list[str]) -> list[str]:
        """Without the command; a reply that goes on below it has its mark again."""
        return [row.lstrip(" ●") for row in told if "jobs" not in row.lower()]

    reply = REPLY.format(block=block)
    whole = CreatureView(app, "a", "whole", ui=ui)
    whole.render("text", reply)
    whole.render("status_off")
    rows = shown()
    for cut in range(len(reply)):
        view = CreatureView(app, "c", "coder", ui=ui)
        view.render("text", reply[:cut])
        view.aside("user_message", "/jobs", None)
        view.aside("markdown_notice", "/jobs", "No jobs run", False)
        view.render("text", reply[cut:])
        view.render("status_off")
        assert parts(shown()) == parts(rows), cut
        # and so it is when the session is read again
        answer = {"command": "/jobs", "detail": "No jobs run"}
        events = [
            {"type": "text", "content": reply[:cut]},
            {"type": "activity:command_result", **answer},
            {"type": "text", "content": reply[cut:]},
            {"type": "processing_end"},
        ]
        replay(CreatureView(app, "r", "read", ui=ui), events, dividers=False)
        assert parts(shown()) == parts(rows), cut


def test_an_older_reply_with_a_form_is_drawn_to_its_end(app):
    app.set_mode("fullscreen")
    ui = UiContext(UiHost(), lambda _: None, lambda: False, lambda: None)
    view = CreatureView(app, "c", "coder", ui=ui)
    view.render("older", 1)
    view.render("text", "The newest reply")
    above = view.above()
    above.view.render("text", REPLY.format(block=BLOCKS[2]))
    above.done(0, False)
    app.sync()
    shown = "\n".join(app.screen())
    order = [shown.index(part) for part in ("First words", "Last words", "The newest")]
    assert order == sorted(order), shown


def test_a_time_stands_only_where_the_conversation_paused_and_after_a_long_turn(app):
    """The same for what is read from the history and for what is said now."""
    app.inject({"resize": (80, 60)})
    lines = Lines(app, inline=False)
    noon = datetime.now().replace(hour=12, minute=0, second=0, microsecond=0)
    noon -= timedelta(days=2)
    turns = [
        (noon, 95, "first"),
        (noon + timedelta(minutes=3), 10, "soon"),
        (noon + timedelta(minutes=40), 10, "paused"),
        (noon + timedelta(days=1), 29, "next-day"),
    ]
    events = []
    for number, (at, seconds, said) in enumerate(turns, 1):
        for kind, after in (
            ("user_input", 0),
            ("processing_start", 0),
            ("text", seconds),
            ("processing_end", seconds),
        ):
            events.append(
                {
                    "type": kind,
                    "event_id": len(events) + 1,
                    "turn_index": number,
                    "ts": at.timestamp() + after,
                    "content": f"{said}{'-reply' if kind == 'text' else ''}",
                }
            )
    replay(lines.view, events, dividers=False)
    lines.view.render("user_message", "/status")
    lines.view.render("user_message", "now")
    lines.view.render("user_message", "and-now")
    shown = " ".join(line for line in lines.screen().split("\n")).split()
    days = [f"{at:%Y-%m-%d}" for at in (noon, noon + timedelta(days=1), datetime.now())]
    words = [word for word in shown if word not in ("›", "●", "·", "│")]
    assert words[:16] == [
        *(days[0], "12:00", "first", "first-reply", "took", "1m35s"),
        *("soon", "soon-reply", "12:40", "paused", "paused-reply"),
        *(days[1], "12:00", "next-day", "next-day-reply", "/status"),
    ]
    assert words[16] == days[2] and words[18:20] == ["now", "and-now"]


def test_a_rerun_shows_the_last_turns_before_its_message(app):
    lines = Lines(app, inline=False)
    events = [
        {"type": kind, "event_id": 2 * t + n, "turn_index": t, "content": f"{word}-{t}"}
        for t in range(1, 7)
        for n, (kind, word) in enumerate((("user_input", "ask"), ("text", "say")))
    ]
    replay(lines.view, events, until=(5, True), dividers=False, last_turns=2)
    shown = lines.screen()
    assert [word for word in shown.split() if word[:4] in ("ask-", "say-")] == [
        "ask-4",
        "say-4",
        "ask-5",
    ]
    assert "3 " in shown.partition("ask-4")[0]
