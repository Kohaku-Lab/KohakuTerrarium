"""What waits for a creature in ktui, and where it shows once a turn took it."""

import time
from types import SimpleNamespace

import pytest
from kohakutui import App

from kohakuterrarium.builtins.ktui.output import KtuiOutput
from kohakuterrarium.builtins.ktui.replay import replay
from kohakuterrarium.builtins.ktui.view import CreatureView
from kohakuterrarium.builtins.ktui.view_inbound import WAITING_ROWS, Inbound
from kohakuterrarium.core.jobs.job import USER_STOPPED
from kohakuterrarium.session.history.inbound import CRASHED, RESTARTED


@pytest.fixture
def app():
    app = App(backend="test", size=(90, 30), interrupt="event").start()
    yield app
    app.stop()


def _until(read, wanted, budget: float = 5.0) -> str:
    deadline = time.monotonic() + budget
    while True:
        seen = "\n".join(read())
        if wanted(seen):
            return seen
        assert time.monotonic() < deadline, seen
        time.sleep(0.02)


def _order(seen: str, *words: str) -> list[str]:
    assert all(word in seen for word in words), seen
    return sorted(words, key=seen.index)


def _waiting(kind: str, wid: str, preview: str, **more) -> dict:
    return {"id": wid, "kind": kind, "preview": preview, **more}


TAKEN = [
    ("wire_inbound", {"from": "alice", "content_preview": "look here"}),
    ("trigger_fired", {"channel": "team", "sender": "carol", "content": "news"}),
]

# What a page of the canvas sent, and the line that tells of it.
SENT = {"page": "Trip costs · numbers", "content": "people: 2, hotel: 90"}
LINE = "Trip costs · numbers: people: 2, hotel: 90"


def test_what_a_page_sends_is_a_line_between_the_replies(app):
    view = CreatureView(app, "bob", "bob")
    output = KtuiOutput(SimpleNamespace(refresh=lambda: None), view)
    view.render("text", "first reply")
    view.render("assistant_end")
    output.on_activity_with_metadata("page_message", SENT["page"], SENT)
    view.render("text", "second reply")
    view.render("assistant_end")
    seen = _until(app.history, lambda s: "second reply" in s)
    order = ["first reply", LINE, "second reply"]
    assert _order(seen, *order) == order


def test_waiting_events_stand_in_the_live_region_and_not_in_the_reply(app):
    view = CreatureView(app, "bob", "bob")
    output = KtuiOutput(SimpleNamespace(refresh=lambda: None), view)
    view.render("queue_add", "mine", "typed here")
    view.render("text", "half of ")
    output.on_activity_with_metadata(
        "event_queue",
        "",
        {
            "waiting": [
                _waiting("message", "e1", "look here", **{"from": "alice"}),
                _waiting("user", "mine", "typed here"),
                _waiting("channel", "e2", "news", channel="team", **{"from": "carol"}),
                _waiting("job", "e3", "bash[1]"),
            ]
        },
    )
    seen = _until(app.screen, lambda s: "bash[1]" in s)
    assert "2 messages · alice ×1, carol ×1  queued" in seen
    assert "queued · result of bash[1]" in seen
    assert seen.count("typed here") == 1, "a message of one's own has one row"
    assert view.queued_count == 4

    output.on_activity_with_metadata("event_queue", "", {"waiting": []})
    view.render("text", "a sentence")
    view.render("assistant_end")
    for kind, metadata in TAKEN:
        output.on_activity_with_metadata(kind, "", metadata)
    view.render("text", "the answer")
    view.render("assistant_end")
    _until(app.screen, lambda s: "result of" not in s)
    seen = _until(app.history, lambda s: "the answer" in s)
    words = ("half of a sentence", "← 2 messages · alice ×1, carol ×1", "news")
    assert _order(seen, "the answer", *words) == [*words, "the answer"]


def _direct(text: str, sender: str = "alice") -> Inbound:
    return Inbound(sender, "", text)


THREE = [
    _direct("The notes are written."),
    Inbound("alice", "team", "Carol is away."),
    _direct("Can it move to Tuesday?\nOr Friday."),
]


def _opened(app: App) -> str:
    app.inject({"key": "ctrl+o"})
    return _until(app.screen, lambda s: "The notes are written." in s)


def test_messages_taken_together_are_one_cell_that_opens_in_their_order():
    app = App(backend="test", size=(90, 30), mode="fullscreen").start()
    try:
        view = CreatureView(app, "bob", "bob")
        view.render("inbound", THREE[0])
        _until(app.screen, lambda s: "← alice: The notes are written." in s)
        for message in THREE[1:]:
            view.render("inbound", message)
        seen = _until(app.screen, lambda s: "alice · 3 messages" in s)
        assert "Can it move to Tuesday?" in seen
        assert "The notes are written." not in seen
        rows = _opened(app).splitlines()
        [first] = [i for i, row in enumerate(rows) if "The notes" in row]
        assert [row.split() for row in rows[first : first + 4]] == [
            "direct The notes are written.".split(),
            "#team Carol is away.".split(),
            "direct Can it move to Tuesday?".split(),
            "Or Friday.".split(),
        ]
        assert rows[first].index("The") == rows[first + 3].index("Or")

        # Words of the creature or a trigger between them part two groups.
        view.render("text", "I see.")
        view.render("inbound", _direct("one more"))
        view.render("notice", "⚡ clock: tick", "attention", None)
        view.render("inbound", _direct("the last"))
        view.render("assistant_end")
        seen = _until(app.screen, lambda s: "alice: the last" in s)
        words = ("3 messages", "I see.", "alice: one more", "clock: tick")
        assert _order(seen, "alice: the last", *words) == [*words, "alice: the last"]
    finally:
        app.stop()


def test_a_long_message_alone_is_folded_without_a_count(app):
    view = CreatureView(app, "bob", "bob")
    view.render("inbound", Inbound("alice", "team", "The plan.\nMonday: freeze."))
    view.render("assistant_end")
    seen = _until(app.history, lambda s: "The plan." in s)
    assert "← #team · alice" in seen
    assert "message" not in seen and "Monday" not in seen


def test_a_message_says_whom_it_answers_alone_and_in_a_group():
    app = App(backend="test", size=(90, 30), mode="fullscreen").start()
    try:
        view = CreatureView(app, "bob", "bob")
        answer = {
            "channel": "team",
            "sender": "human",
            "content": "Yes, do.",
            "quote": {"sender": "bob", "text": "Shall I start?"},
        }
        waits = _waiting("channel", "e1", "Yes, do.", channel="team", **{"from": "you"})
        view.wait_for([waits | {"quote": answer["quote"]}])
        _until(app.screen, lambda s: "you ↳ bob" in s)
        view.wait_for([])
        output = KtuiOutput(SimpleNamespace(refresh=lambda: None), view)
        output.on_activity_with_metadata("trigger_fired", "", answer)
        seen = _until(app.screen, lambda s: "Yes, do." in s and "queued" not in s)
        [quote] = [row for row in seen.splitlines() if "↳ bob: Shall I start?" in row]
        assert _order(seen, quote, "Yes, do.") == [quote, "Yes, do."]
        output.on_activity_with_metadata("trigger_fired", "", answer)
        _until(app.screen, lambda s: "2 messages" in s and "↳ bob · Yes, do." in s)
        app.inject({"key": "ctrl+o"})
        _until(app.screen, lambda s: s.count("↳ bob: Shall I start?") == 2)
    finally:
        app.stop()


def test_messages_that_wait_together_share_a_row_that_stays_open():
    app = App(backend="test", size=(90, 30), mode="fullscreen").start()
    try:
        view = CreatureView(app, "bob", "bob")
        alice = {"from": "alice"}
        waits = [
            _waiting("trigger", "t1", "tick"),
            _waiting("message", "e1", "one", **alice),
            _waiting("channel", "e2", "two", channel="team", **alice),
        ]
        view.wait_for(waits)
        seen = _until(app.screen, lambda s: "alice · 2 messages" in s)
        assert "queued · trigger: tick" in seen
        cell = view._waiting_rows[1].node
        view.wait_for([*waits, _waiting("wire", "e3", "three", **alice)])
        seen = _until(app.screen, lambda s: "alice · 3 messages" in s)
        assert "three" in seen
        assert view._waiting_rows[1].node is cell
        assert view.queued_count == 4
        view.wait_for(waits[:2])
        seen = _until(app.screen, lambda s: "queued · alice: one" in s)
        assert "messages" not in seen
        view.wait_for([])
        _until(app.screen, lambda s: "tick" not in s and "alice" not in s)
    finally:
        app.stop()


def test_many_waiting_events_take_few_rows_and_leave_with_the_creature(app):
    view = CreatureView(app, "bob", "bob")
    view.wait_for([_waiting("trigger", f"e{i}", f"tick {i}") for i in range(20)])
    seen = _until(app.screen, lambda s: "more queued" in s)
    assert seen.count("queued · trigger: tick") == WAITING_ROWS
    assert f"{20 - WAITING_ROWS} more queued" in seen
    view.set_focused(False)
    _until(app.screen, lambda s: "tick" not in s)
    view.set_focused(True)
    _until(app.screen, lambda s: "tick 0" in s)


def test_background_work_that_ends_while_a_reply_is_written_follows_it(app):
    view = CreatureView(app, "bob", "bob")
    view.render("text", "first half ")
    view.render("tool_end", "bg_1", "build", "built well", "", 2.0)
    view.render("text", "second half")
    view.render("assistant_end")
    view.render("divider", "end")
    seen = _until(app.history, lambda s: "end" in s and "build" in s)
    assert _order(seen, "build", "first half second half") == [
        "first half second half",
        "build",
    ]


@pytest.mark.parametrize("order", [1, -1], ids=["stop first", "end first"])
def test_a_stopped_call_says_who_stopped_it_whenever_its_end_is_told(app, order):
    view = CreatureView(app, "bob", "bob")
    output = KtuiOutput(SimpleNamespace(refresh=lambda: None), view)
    ended = {"job_id": "bash_1", "error": USER_STOPPED, "final_state": "interrupted"}
    output.on_activity_with_metadata("tool_start", "[bash] ls", {"job_id": "bash_1"})
    for told in (
        ("interrupt", "", {"stopped_by": "user"}),
        ("tool_error", "[bash]", ended),
    )[::order]:
        output.on_activity_with_metadata(*told)
    view.render("divider", "end")
    seen = _until(app.history, lambda s: "end" in s)
    assert "⎿  Stopped by you." in seen and "interrupted" not in seen


def test_a_resumed_history_shows_taken_events_at_the_same_place(app):
    view = CreatureView(app, "bob", "bob")
    rows = [
        {"type": "user_input", "content": "go"},
        {"type": "text_chunk", "content": "round one"},
        {"type": "activity:wire_inbound", **TAKEN[0][1]},
        {
            "type": "inbound_message",
            "content": "[team] carol: news",
            "notice": {"activity": "trigger_fired", **TAKEN[1][1]},
        },
        {
            "type": "inbound_message",
            "content": "<widget_event>...</widget_event>",
            "notice": {"activity": "page_message", **SENT},
        },
        {"type": "background_result", "job_id": "b", "label": "bash[1]"},
        {"type": "text_chunk", "content": "round two"},
    ]
    replay(view, [{**row, "event_id": i} for i, row in enumerate(rows, 1)])
    seen = _until(app.history, lambda s: "resume complete" in s)
    words = ("round one", "2 messages · alice ×1, carol ×1", "news", LINE, "delivered")
    assert _order(seen, "round two", *words) == [*words, "round two"]


def test_a_message_that_was_not_sent_says_so_and_can_be_taken_back(app, monkeypatch):
    monkeypatch.setenv("LC_ALL", "en_US.UTF-8")
    view = CreatureView(app, "bob", "bob")
    view.wait_for(
        [
            _waiting("user", "p1", "are you there", unsent=True),
            _waiting("trigger", "e1", "[The server ...]", **{"from": RESTARTED}),
            _waiting("trigger", "e2", "[The server ...]", **{"from": CRASHED}),
        ]
    )
    seen = _until(app.screen, lambda s: "The server restarted" in s)
    assert "not sent · are you there" in seen and "[The server" not in seen
    assert "The creatures' process ended" in seen
    assert view.cancellable == 1
    assert view.take_unsent()["id"] == "p1" and view.take_unsent() is None
    _until(app.screen, lambda s: "are you there" not in s)
    assert view.cancellable == 0 and view.queued_count == 2
